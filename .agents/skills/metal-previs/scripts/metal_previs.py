#!/usr/bin/env python3
"""Build a project-local Metal scene, preview a range, or export motion references."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import runpy
import shutil
import subprocess as sp
import sys
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]
GATE = REPO / "scripts/video-format-gate.py"
FORMAT = runpy.run_path(str(GATE))
FILES = ("render.mm", "stage.metal", "geometry.h", "scene.h", "timeline.json", "player.html")
BUILD = ["clang++", "-std=c++17", "-fobjc-arc", "-O3", "render.mm",
         "-framework", "Foundation", "-framework", "Metal", "-o", "render"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def name(value):
    require(re.fullmatch(r"[\w-]+", value) and not value.startswith("-"), f"非法名称 {value}")
    return value


def project_root(project):
    workspace = "workspace"
    env = REPO / ".env.local"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "MATERIAL_CENTER_WORKSPACE":
                workspace = value.strip().strip("'\"")
                require(workspace, "MATERIAL_CENTER_WORKSPACE 为空")
                break
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", project), "无效项目 ID")
    root = (REPO / workspace).expanduser().resolve() / project
    require(not root.is_symlink(), "项目目录不能是符号链接")
    meta = FORMAT["read_json"](FORMAT["project_file"](root, "project.json").read_text())
    require(meta["schemaVersion"] == 1 and meta["name"], "无效 project.json")
    return root


def inside(root, relative):
    path = Path(relative)
    require(not path.is_absolute() and ".." not in path.parts, "使用项目内相对路径")
    result = root
    for part in path.parts:
        result = result / part
        require(not result.is_symlink(), f"禁止符号链接 {result}")
    return result


def write_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def snapshot(src, dest):
    require(not dest.exists() and not dest.is_symlink(), f"已有同名目录，请换一个新的 run 或 take {dest}")
    extras = sorted(p.name for p in src.glob("*.h") if p.name not in (*FILES, "timeline.h"))
    files = [inside(src, item) for item in (*FILES, *extras)]
    for path in files:
        require(path.is_file(), f"缺少工程文件 {path}")
    dest.mkdir(parents=True, exist_ok=False)
    for path in files:
        shutil.copyfile(path, dest / path.name)
    return [p.name for p in files]


def timeline(path):
    plan = FORMAT["read_json"](path.read_text(encoding="utf-8"))
    require(isinstance(plan, dict) and FORMAT["nonempty_string"](plan["title"]), "缺少标题")
    for k in ("fps", "frames"):
        require(type(plan[k]) is int and plan[k] > 0, f"{k} 必须为正整数")
    require(isinstance(plan["shots"], list) and plan["shots"], "需要至少一个镜头")
    prev = -1
    for shot in plan["shots"]:
        require(isinstance(shot, dict), "每镜应使用包含 start 和 title 的对象")
        f = shot["start"]
        require(type(f) is int and prev < f < plan["frames"] and (prev != -1 or f == 0),
                "入点须从第 0 帧起严格递增，且小于总帧数")
        require(FORMAT["nonempty_string"](shot["title"]) and isinstance(shot.get("note", ""), str),
                "分镜名称或说明无效")
        shot.setdefault("note", "")
        prev = f
    return plan


def schedule(plan):
    starts = [s["start"] for s in plan["shots"]] + [plan["frames"]]
    return """#pragma once
constexpr int FPS = %d, FRAMES = %d, SHOTS = %d;
constexpr int CUT[] = {%s}; // Inclusive in, exclusive out
inline int shotAt(int frame) {
    return int(std::upper_bound(CUT, CUT + SHOTS, frame) - CUT) - 1;
}
""" % (plan["fps"], plan["frames"], len(starts) - 1, ", ".join(map(str, starts)))


def window(plan, span):
    first, stop = 0, plan["frames"]
    if span:
        first, stop = map(int, span.split(":"))
        require(0 <= first < stop <= plan["frames"], "预览范围须为 [起帧, 终帧)，且不能越界")
    shots = []
    for i, shot in enumerate(plan["shots"]):
        end = plan["shots"][i+1]["start"] if i+1 < len(plan["shots"]) else plan["frames"]
        if end > first and shot["start"] < stop:
            shots.append(dict(shot, start=max(0, shot["start"] - first)))
    return first, stop, shots


def probe(path):
    data = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path]))
    return data["streams"]


def input_track(root, relative, kind, plan, size):
    if not relative:
        return None
    path = FORMAT["project_file"](root, relative)
    streams = [s for s in probe(path) if s["codec_type"] == kind]
    require(streams, f"文件缺少 {kind} 轨道")
    track = streams[0]
    fps = plan["fps"]
    require(abs(float(track["duration"]) * fps - plan["frames"]) <= 1, "时长不匹配，先单独整理对拍素材")
    if kind == "video":
        require(Fraction(track["avg_frame_rate"]) == fps and int(track["nb_frames"]) == plan["frames"]
                and (track["width"], track["height"]) == size, "原版对照需匹配尺寸、帧率、总帧数")
    return path, track["codec_name"]


def encode(folder, size, first, stop, fps, shots, sound, preview):
    width, height = size
    sp.run(BUILD, cwd=folder, check=True)
    cmd = ["./render", str(width), str(height), str(fps), str(first), str(stop), "1" if preview else "4"]
    motion = folder / "motion.mp4"
    files = [motion]
    cut_times = ",".join(f"{s['start']/fps:.9f}" for s in shots)
    common = ["-map_metadata", "-1", "-c:v", "libx264", "-threads", "4", "-preset",
              "veryfast" if preview else "fast", "-g", str(fps), "-force_key_frames", cut_times,
              "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
              "-movflags", "+faststart"]
    ff = ["ffmpeg", "-n", "-nostdin", "-v", "error", "-xerror", "-f", "rawvideo", "-pix_fmt", "rgba",
          "-s", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0"]
    scale = "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p"
    if sound:
        ff += ["-i", sound[0], "-filter_complex", f"[0:v]{scale},split=2[v][h]", "-map", "[v]"]
    else:
        ff += ["-vf", scale]
    ff += [*common, "-an", "-crf", "20" if preview else "17", motion]
    if sound:
        files.append(folder / "sound.mp4")
        audio = ["-c:a", "copy"] if sound[1] == "aac" else ["-c:a", "aac", "-b:a", "192k"]
        ff += ["-map", "[h]", "-map", "1:a:0", *common, "-crf", "15", *audio, files[-1]]
    with (folder / "render.log").open("xb") as log:
        with sp.Popen(cmd, cwd=folder, stdout=sp.PIPE, stderr=log) as gpu:
            try:
                sp.run(ff, stdin=gpu.stdout, check=True)
            finally:
                gpu.stdout.close()
            require(gpu.wait() == 0, f"Metal 渲染失败，查看 {folder}/render.log")
    return files


def check_clip(root, movie, frames, fps, audio, preview):
    streams = probe(movie)
    require([s["codec_type"] for s in streams] == (["video", "audio"] if audio else ["video"]),
            "音视频轨道不匹配")
    video = streams[0]
    require(int(video["nb_frames"]) == frames and Fraction(video["avg_frame_rate"]) == fps
            and video["pix_fmt"] == "yuv420p" and video["codec_name"] == "h264", "输出帧数或编码错误")
    if audio:
        require(abs(float(streams[1]["duration"]) * fps - frames) <= 1, "输出音轨时长错误")
    sp.run(["ffmpeg", "-v", "error", "-xerror", "-i", movie, "-map", "0", "-f", "null", "-"], check=True)
    gate = [sys.executable, GATE, "media", "--project-dir", root, "--file", movie.relative_to(root)]
    result = json.loads(sp.check_output(gate + ([] if preview else ["--final"])))
    require(result["status"] == "PASS", "画幅校验失败")
    return result["dimensions"]


def player(folder, config, movie, sources):
    shots, frames = config["shots"], config["frames"]
    cuts = [s["start"] for s in shots] + [frames]
    thumbs = [(start + end - 1) // 2 for start, end in zip(cuts, cuts[1:])]
    select = "+".join(f"eq(n,{n})" for n in thumbs)
    side = min(384, 60000 // len(shots)) // 2 * 2
    filt = f"select='{select}',scale={side}:-2,tile={len(shots)}x1"
    sp.run(["ffmpeg", "-v", "error", "-n", "-i", movie, "-vf", filt, "-frames:v", "1",
            "-q:v", "2", folder / "shots.jpg"], check=True)
    config = dict(config, strip="shots.jpg", sources=[
        dict(label=label, src=quote(os.path.relpath(path, folder)), download=download)
        for label, path, download in sources])
    template = (folder / "player.html").read_text(encoding="utf-8")
    require(template.count("__PREVIS_CONFIG__") == 1, "播放器缺少配置入口")
    embedded = json.dumps(config, ensure_ascii=False).replace("<", r"\u003c")
    (folder / "index.html").write_text(template.replace("__PREVIS_CONFIG__", embedded), encoding="utf-8")


def run(args):
    root = project_root(args.project)
    lock = FORMAT["load_lock"](root)
    size = (lock["timelineWidth"], lock["timelineHeight"])
    require(all(n % 2 == 0 for n in size), "H.264 4:2:0 要求画幅锁宽高为偶数")
    run_dir = inside(root, Path("生产记录/metal-previs") / name(args.scope) / name(args.run))
    src = inside(run_dir, "source")
    if args.action == "init":
        template = inside(root, args.base) if args.base else SKILL / "assets/metal"
        require(not run_dir.exists(), "本次 run 已存在，请使用新版本")
        snapshot(template, src)
        print(src)
        return
    preview = args.action == "preview"
    plan = timeline(inside(src, "timeline.json"))
    first, stop, shots = window(plan, args.span if preview else None)
    folder = run_dir / name(args.take)
    paths = []
    audio = compare = None
    if preview:
        fraction = math.gcd(*size)
        units = min(fraction, max(2, 768 // (max(size) // fraction))) // 2 * 2
        size = tuple(n // fraction * units for n in size)
    else:
        require(re.fullmatch(r"v\d{2}", args.version), "版本号应为 vNN")
        stem = name(args.stem)
        audio = input_track(root, args.audio, "audio", plan, size)
        compare = input_track(root, args.compare, "video", plan, size)
        dest = inside(root, "library/视频/参考")
        paths = [dest / f"{stem}-MOTION-{args.version}.mp4"]
        if audio:
            paths.append(dest / f"{stem}-{args.version}.mp4")
        require(not any(p.exists() or p.is_symlink() for p in paths), "目标视频已存在，请另选版本")
    captured = snapshot(src, folder)
    (folder / "timeline.h").write_text(schedule(plan), encoding="utf-8")
    files = encode(folder, size, first, stop, plan["fps"], shots, audio, preview)
    config = dict(title=plan["title"], width=size[0], height=size[1], fps=plan["fps"],
                  frames=stop - first, shots=shots)
    records, sources = [], []
    for i, movie in enumerate(files):
        dims = check_clip(root, movie, config["frames"], plan["fps"], i == 1, preview)
        require((dims["width"], dims["height"]) == size, "实测像素与渲染尺寸不符")
        path = movie if preview else paths[i]
        records.append(dict(path=str(path.relative_to(root)), sha256=sha(movie), audio=i == 1))
        label = "预览" if preview else ("带声版" if i else "无声参考")
        sources.insert(0, (label, path, True))
    if compare:
        sources.append(("原版对照", compare[0], False))
    player(folder, config, files[0], sources)
    if not preview:
        dest.mkdir(parents=True, exist_ok=True)
        for movie, target, record in zip(files, paths, records):
            # Publish only fully checked files. Exclusive create never replaces an earlier take.
            with movie.open("rb") as inp, target.open("xb") as out:
                shutil.copyfileobj(inp, out)
            require(sha(target) == record["sha256"], "发布副本校验失败")
            movie.unlink()  # Only the just-generated staging file inside this new take.
    report = dict(config, scope=args.scope, first=first, stop=stop, outputs=records,
                  materialType="record.production" if preview else "media.reference",
                  status="INTERNAL", playback="PENDING", humanReview="PENDING",
                  sourceHashes={f: sha(folder / f) for f in (*captured, "timeline.h")},
                  inputs={str(s[0].relative_to(root)): sha(s[0]) for s in (audio, compare) if s})
    write_json(folder / "report.json", report)
    print(folder / "index.html", *(root / r["path"] for r in records), sep="\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for action in ("init", "preview", "export"):
        p = commands.add_parser(action)
        for field in ("project", "scope", "run"):
            p.add_argument("--" + field, required=True)
        if action == "init":
            p.add_argument("--base", help="同一项目中上一版 source 或已核对的 take 相对目录")
            continue
        p.add_argument("--take", required=True, help="新的编译和复核子目录")
        if action == "preview":
            p.add_argument("--range", dest="span", help="起帧:终帧，含起点不含终点")
        else:
            p.add_argument("--stem", required=True, help="含稳定主体和用途的文件名前缀")
            p.add_argument("--version", required=True)
            p.add_argument("--audio", help="项目内等长对拍音频或带声视频")
            p.add_argument("--compare", help="项目内同时间线的原版 MP4")
    run(cli.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, sp.CalledProcessError) as exc:
        sys.exit(f"预演中止 · {exc}")
