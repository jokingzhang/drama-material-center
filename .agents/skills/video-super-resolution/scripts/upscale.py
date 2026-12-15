#!/usr/bin/env python3
"""Batch local 2x super-resolution for project footage. No network or remote jobs."""
import argparse
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
import sr_media as media

ROOT = Path(__file__).resolve().parents[4]
EXTENSIONS = {".mp4", ".mov", ".m4v"}


def workspace():
    config = ROOT / ".env.local"
    value = os.environ.get("MATERIAL_CENTER_WORKSPACE", "")
    if config.is_file():
        for line in config.read_text(encoding="utf-8-sig").splitlines():
            match = re.fullmatch(r"\s*(?:export\s+)?MATERIAL_CENTER_WORKSPACE\s*=(.*)", line)
            if match:
                value = " ".join(shlex.split(match[1], comments=True))
    return (ROOT / (value or "workspace")).resolve(strict=True)


def inside(root, name):
    relative = Path(name)
    if not relative.parts or relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"需要项目内相对路径，收到 {name}")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"拒绝符号链接 {name}")
    return path


def inputs(project, names):
    def natural(path):
        return [int(x) if x.isdigit() else x.casefold() for x in re.split(r"(\d+)", path.name)]

    seen = set()
    for name in names:
        path = inside(project, name)
        files = [path]
        if path.is_dir():
            files = sorted((p for p in path.iterdir()
                            if not p.name.startswith(".") and p.suffix.lower() in EXTENSIONS), key=natural)
        if not files:
            raise ValueError(f"目录内无可用视频 {name}")
        for src in files:
            if src.is_symlink() or src.suffix.lower() not in EXTENSIONS or not src.is_file():
                raise ValueError(f"输入需为项目内 MP4、MOV 或 M4V 文件 {src.name}")
            identity = (src.stat().st_dev, src.stat().st_ino)
            if identity in seen:
                raise ValueError(f"输入重复 {src.name}")
            seen.add(identity)
            yield src


def plan(project, args):
    items = []
    seconds = 0
    for src in inputs(project, args.input):
        try:
            info = media.inspect(project, src)
        except (ValueError, KeyError, ZeroDivisionError) as exc:
            raise ValueError(f"{src.name} 预检失败，{exc}") from exc
        w, h = info["size"]
        if sorted([w, h]) != [720, 1280]:
            raise ValueError(f"{src.name} 为 {w}×{h}，此工作流只接收横竖屏 720p 原片")
        size = [2560, 1440] if args.target == "2k" else [1920, 1080]
        seconds += info["frames"] / float(Fraction(info["fps"]))
        items.append(dict(source=str(src.relative_to(project)), original=info,
                          target=size if w > h else size[::-1], status="PLANNED"))
    # A rough planning estimate only. Actual CRF size depends on motion and texture.
    mbps = (40 if args.quality == "master" else 16) + (32 if args.compare else 0)
    return dict(materialType="record.production", subject=args.scope, project=args.project,
                engine="VideoToolbox LowLatencySuperResolutionScaler 2x", strength=0.40, mix=0.80,
                quality=args.quality, crf=11 if args.quality == "master" else 17,
                comparison="left Lanczos / right local SR, centre crops" if args.compare else None,
                target=args.target, status="PLANNED", estimatedBytes=int(seconds * mbps * 125000),
                freeBytes=shutil.disk_usage(project).free, items=items)


def allocate(project, scope, target):
    parent = inside(project, Path("生产记录/postprod") / scope)
    parent.mkdir(parents=True, exist_ok=True)
    for n in range(1, 10000):
        version = f"v{n:02}"
        folder = parent / f"local-sr-{target}-{version}"
        try:
            folder.mkdir()
            return folder, version
        except FileExistsError:
            continue
    raise ValueError("没有空闲版本号")


def save(project, report):
    path = project / report["manifest"]
    tmp = path.with_suffix(".tmp")
    with tmp.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")
    tmp.replace(path)


def build(binary):
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise ValueError("本机超分需要原生 Apple Silicon macOS 环境")
    source = Path(__file__).with_suffix(".mm")
    media.capture(["clang++", "-std=c++17", "-O3", "-fobjc-arc", source, "-framework",
                   "Foundation", "-framework", "CoreMedia", "-framework", "CoreVideo",
                   "-framework", "VideoToolbox", "-o", binary])


def process(project, report, binary, folder, item, index):
    source = project / item["source"]
    stem = f"{index}-{source.stem}-SR-{report['target']}"
    version = report["version"]
    start = time.monotonic()
    log_file = folder / f"{index}-render-{version}.log"
    item["log"] = str(log_file.relative_to(project))
    info, size = item["original"], item["target"]
    with log_file.open("xb") as log, tempfile.TemporaryDirectory(dir=folder, prefix=".sr-") as tmp:
        video = Path(tmp) / "master.mp4"
        media.render(binary, source, video, info, size, report["crf"], log)
        verified = media.verify(project, video, info, size)
        if report["comparison"]:
            ab = Path(tmp) / "ab.mp4"
            media.compare(source, video, ab, info, size, log)
            item["comparisonCheck"] = media.verify(project, ab, info, size)
        if media.sha256(source) != info["sha256"]:
            raise ValueError("处理期间原片发生变化")
        # Link only fully verified files into the new job folder. Never replace an existing name.
        dest = folder / f"{stem}-{version}.mp4"
        os.link(video, dest)
        item.update(output=str(dest.relative_to(project)), verified=verified)
        if report["comparison"]:
            dest = folder / f"{stem}-AB-{version}.mp4"
            os.link(ab, dest)
            item["comparison"] = str(dest.relative_to(project))
    item.update(status="VERIFIED", elapsedSeconds=round(time.monotonic() - start, 2))


def run(project, report):
    with tempfile.TemporaryDirectory(prefix="local-sr-") as build_dir:
        binary = Path(build_dir) / "sr"
        build(binary)
        folder, version = allocate(project, report["subject"], report["target"])
        report.update(status="RUNNING", version=version,
                      manifest=str((folder / f"manifest-{version}.json").relative_to(project)))
        print(report["manifest"], file=sys.stderr)
        save(project, report)
        for n, item in enumerate(report["items"], 1):
            print(f"[{n}/{len(report['items'])}] {item['source']}", file=sys.stderr)
            try:
                process(project, report, binary, folder, item, n)
            except (Exception, KeyboardInterrupt) as exc:
                item.update(status="FAILED", error=str(exc).replace(str(project) + "/", ""))
                report["status"] = "INCOMPLETE"
                save(project, report)
                raise
            save(project, report)
        report.update(status="VERIFIED", review="HUMAN_ACCEPTANCE_PENDING")
        save(project, report)


def main():
    parser = argparse.ArgumentParser(description="720p 本机超分，逐条校验并写入新版本生产记录")
    parser.add_argument("--project", required=True, help="工作区项目 ID")
    parser.add_argument("--scope", required=True, help="分集或镜头 ID，如 EP01-S01-U02")
    parser.add_argument("--input", required=True, action="append", help="项目内相对文件或目录，可重复")
    parser.add_argument("--target", choices=["2k", "1080p"], default="2k")
    parser.add_argument("--quality", choices=["master", "compact"], default="master")
    parser.add_argument("--compare", action="store_true", help="追加左普通放大、右本机超分的中心对比视频")
    parser.add_argument("--dry-run", action="store_true", help="只预检，输出 JSON，不编码或创建项目文件")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", args.project):
        parser.error("无效项目 ID")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", args.scope):
        parser.error("无效业务主体 ID")
    project = inside(workspace(), args.project)
    data = json.loads(inside(project, "project.json").read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1 or not data.get("name"):
        raise ValueError("无效 project.json")
    report = plan(project, args)
    if not args.dry_run:
        if report["freeBytes"] < report["estimatedBytes"]:
            raise ValueError("可用空间低于预估，请减小批次或使用 --quality compact")
        run(project, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ZeroDivisionError, subprocess.SubprocessError) as err:
        sys.exit(f"本机超分未完成，{err}")
