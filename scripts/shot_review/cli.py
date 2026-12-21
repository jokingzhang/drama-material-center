#!/usr/bin/env python3
"""Offline review copies only. No project discovery, index updates or network."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile

import edit
import evidence


def options():
    parser = argparse.ArgumentParser(description="本地审片与取证 · 仅输出预览副本")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (("window", "相邻 2–3 段的接镜与密集帧"),
                            ("roughcut", "按序拼接带单元角标的粗剪"),
                            ("evidence", "抽取持续动作三联帧与字幕证据")):
        cmd = commands.add_parser(name, help=help_text, description=help_text)
        cmd.add_argument("--out", required=True, type=Path, help="本次输出目录")
        cmd.add_argument("--overwrite", action="store_true", help="允许替换同名输出，保留其他文件")
        if name == "evidence":
            cmd.add_argument("video", type=Path)
            cmd.add_argument("--start", type=float, default=0, help="原片起点（秒）")
            cmd.add_argument("--end", type=float, help="原片终点（秒，不含）")
            cmd.add_argument("--ocr", action="store_true", help="尝试 macOS Vision 字幕识别")
        else:
            cmd.add_argument("videos", type=Path, nargs="*", help="按播放顺序列出本地视频")
            cmd.add_argument("--manifest", type=Path, help="替代视频列表的 JSON 清单")
            if name == "window":
                cmd.add_argument("--range", dest="ranges", action="append", metavar="区间",
                                 help="配合视频列表，依次指定 开始:结束、head=N、tail=N 或 :（全段）")
    return parser.parse_args()


def local_file(path):
    if not path.is_file():
        raise ValueError(f"找不到本地文件 {path}")
    return path.resolve()


def seconds(value):
    if isinstance(value, bool) or not isinstance(value, (str, float, int)):
        raise ValueError("时间应为非负秒数")
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("时间应为有限非负秒数")
    return number


def parse_range(value):
    if value.startswith(("head=", "tail=")):
        key, number = value.split("=", 1)
        return {"tail" if key == "tail" else "trimEnd": seconds(number)}
    start, sep, end = value.partition(":")
    if not sep:
        raise ValueError("--range 须为 开始:结束、head=N 或 tail=N")
    return {"trimStart": seconds(start or 0), "trimEnd": seconds(end) if end else None}


def read_clips(args):
    if bool(args.manifest) == bool(args.videos):
        raise ValueError("请指定视频列表或 --manifest，二选一")
    ranges = getattr(args, "ranges", None)
    if ranges and len(ranges) != len(args.videos):
        raise ValueError("--range 必须与位置参数中的视频逐一对应")
    base = Path.cwd()
    if args.manifest:
        file = local_file(args.manifest)
        base = file.parent
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        rows = data.get("clips") if isinstance(data, dict) else data
    else:
        rows = [{"path": str(path), **(parse_range(ranges[i]) if ranges else {})}
                for i, path in enumerate(args.videos)]
    if not isinstance(rows, list) or not rows:
        raise ValueError("清单须为非空数组或包含 clips 数组的对象")
    if args.command == "window" and len(rows) not in (2, 3):
        raise ValueError("window 需要 2–3 段视频")

    clips = []
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise ValueError(f"第 {i} 段缺少 path")
        path = local_file(base / row["path"])
        unit = row.get("unitId", path.stem)
        version = row.get("version", "")
        if not isinstance(unit, str) or not unit.strip() or not isinstance(version, str):
            raise ValueError(f"第 {i} 段 unitId 和 version 应为文本，unitId 不能为空")
        if ("start" in row and "trimStart" in row) or ("end" in row and "trimEnd" in row):
            raise ValueError(f"第 {i} 段重复指定了时间区间")
        start = seconds(row.get("trimStart", row.get("start", 0)))
        end = row.get("trimEnd", row.get("end"))
        end = seconds(end) if end is not None else None
        tail = seconds(row["tail"]) if row.get("tail") is not None else None
        if tail is not None and (tail == 0 or start or end is not None):
            raise ValueError("tail 须大于 0，且不能与裁切区间混用")
        if end is not None and end <= start:
            raise ValueError("trimEnd 必须晚于 trimStart")
        clips.append(dict(path=str(path), unitId=unit.strip(), version=version,
                          trimStart=start, trimEnd=end, tail=tail))
    return clips


def check_target(dst, inputs, overwrite):
    if dst.is_symlink() or (dst.exists() and not dst.is_file()):
        raise ValueError(f"拒绝替换目录或符号链接 {dst}")
    if dst.exists():
        if not overwrite:
            raise FileExistsError(f"输出已存在 {dst}，请换目录或显式指定 --overwrite")
        if any(dst.samefile(path) for path in inputs):
            raise ValueError(f"禁止覆盖输入文件 {dst}")


def publish(tmp, out, inputs, overwrite):
    # Recheck the complete set (including numbered JPEGs) before publishing any file.
    outputs = [(p, out / p.name) for p in tmp.iterdir()]
    for src, dst in outputs:
        if not src.is_file() or src.is_symlink() or not src.stat().st_size:
            raise ValueError(f"异常输出 {src.name}")
        check_target(dst, inputs, overwrite)
    for src, dst in outputs:
        if overwrite:
            src.replace(dst)
        else:
            os.link(src, dst)  # Exclusive creation even if another run just wrote it.


def main():
    args = options()
    if args.command == "evidence":
        inputs = [local_file(args.video)]
        start = seconds(args.start)
        end = seconds(args.end) if args.end is not None else None
    else:
        clips = read_clips(args)
        inputs = [Path(clip["path"]) for clip in clips]
        if args.manifest:
            inputs.append(args.manifest.resolve())

    out = args.out
    if out.is_symlink():
        raise ValueError(f"拒绝向符号链接输出 {out}")
    expected = {
        "window": ("window-review.mp4", "cut-contact-sheet.jpg", "report.json"),
        "roughcut": ("roughcut.mp4", "manifest.json"),
        "evidence": ("contact-sheet.jpg", "evidence.json"),
    }
    for name in expected[args.command]:
        check_target(out / name, inputs, args.overwrite)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out, prefix=".review-") as folder:
        tmp = Path(folder)
        if args.command == "evidence":
            evidence.extract(inputs[0], tmp, start, end, args.ocr)
        else:
            edit.render(clips, tmp, args.command == "window")
        publish(tmp, out, inputs, args.overwrite)
    print(f"审片副本已保存到 {out}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, OverflowError, RuntimeError) as error:
        sys.exit(f"审片失败 · {error}")
