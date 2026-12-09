#!/usr/bin/env python3
"""Verify stream compatibility across segment MP4s, concatenate losslessly into final episode MP4,
verify post-concat frame-count parity, and emit exact HH:MM:SS.mmm chapter timestamps."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def probe_video(path: Path) -> dict:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels,nb_frames",
            "-of", "json", str(path),
        ],
        text=True,
    )
    info = json.loads(raw)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    fps_num, fps_den = map(int, v["r_frame_rate"].split("/"))
    nb_frames = int(v["nb_frames"]) if v and v.get("nb_frames") else int(round(float(info["format"]["duration"]) * fps_num / fps_den))
    return {
        "path": str(path),
        "duration": float(info["format"]["duration"]),
        "nbFrames": nb_frames,
        "fps": fps_num / fps_den,
        "video": v,
        "audio": a,
    }


def fmt_tc_ms(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, frac = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{frac:03d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", nargs="+", required=True, help="Ordered list of segment MP4 paths (e.g. S01..S09)")
    ap.add_argument("--out-mp4", required=True, help="Final concatenated MP4 path")
    ap.add_argument("--chapters-md", required=True, help="Output chapter timestamps Markdown path")
    ap.add_argument("--scripts", nargs="*", help="Optional ordered study-script JSON paths matching --inputs for sub-chapter outline")
    ap.add_argument("--manifests", nargs="*", help="Optional ordered tts_manifest JSON paths matching --inputs for exact sub-chapter timestamps")
    args = ap.parse_args()

    paths = [Path(p).resolve() for p in args.inputs]
    for p in paths:
        if not p.exists():
            print(f"[ERROR] Missing input: {p}", file=sys.stderr)
            sys.exit(1)

    metas = [probe_video(p) for p in paths]
    ref_v = metas[0]["video"]
    ref_a = metas[0]["audio"]
    for m in metas[1:]:
        v, a = m["video"], m["audio"]
        if (v["width"], v["height"], v["codec_name"], v["r_frame_rate"], v["pix_fmt"]) != (
            ref_v["width"], ref_v["height"], ref_v["codec_name"], ref_v["r_frame_rate"], ref_v["pix_fmt"]
        ):
            print(f"[ERROR] Video stream mismatch in {m['path']}: {v} vs {ref_v}", file=sys.stderr)
            sys.exit(1)
        if (a["codec_name"], a["sample_rate"], a["channels"]) != (
            ref_a["codec_name"], ref_a["sample_rate"], ref_a["channels"]
        ):
            print(f"[ERROR] Audio stream mismatch in {m['path']}: {a} vs {ref_a}", file=sys.stderr)
            sys.exit(1)

    out_mp4 = Path(args.out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    list_file = out_mp4.with_suffix(".concat.txt")
    list_file.write_text("\n".join(f"file '{p}'" for p in paths) + "\n", encoding="utf-8")

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c", "copy", "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
    )
    list_file.unlink(missing_ok=True)

    # Verify exact lossless frame-count parity
    out_meta = probe_video(out_mp4)
    expected_frames = sum(m["nbFrames"] for m in metas)
    if out_meta["nbFrames"] != expected_frames:
        print(
            f"[ERROR] Lossless frame parity mismatch: sum(inputs)={expected_frames} vs output={out_meta['nbFrames']}",
            file=sys.stderr,
        )
        sys.exit(1)

    # Emit exact frame-accumulated HH:MM:SS.mmm chapters markdown
    lines = [
        "# 全集拉片时间码章节目录",
        "",
        f"- **总时长**：`{fmt_tc_ms(out_meta['duration'])}`（{len(metas)} 幕无损拼接，累计 `{expected_frames}` 帧，`{ref_v['width']}×{ref_v['height']} @ {metas[0]['fps']:.0f}fps`）",
        "",
        "| 幕次 | 课程起点 | 本幕时长 | 独立成片 |",
        "| :--- | :--- | :--- | :--- |",
    ]
    frame_cursor = 0
    act_starts: list[float] = []
    for idx, m in enumerate(metas, 1):
        start_s = frame_cursor / m["fps"]
        act_starts.append(start_s)
        name = Path(m["path"]).stem
        lines.append(f"| S{idx:02d} | `{fmt_tc_ms(start_s)}` | `{fmt_tc_ms(m['nbFrames'] / m['fps'])}` | `{name}` |")
        frame_cursor += m["nbFrames"]

    # Optional sub-chapter breakdown when matching scripts & manifests are supplied
    if args.scripts and args.manifests and len(args.scripts) == len(paths) and len(args.manifests) == len(paths):
        lines.extend(["", "## 教学段落精确时间码", ""])
        for idx, (sp, mp, act_t0) in enumerate(zip(args.scripts, args.manifests, act_starts), 1):
            spec = json.loads(Path(sp).read_text(encoding="utf-8"))
            man = json.loads(Path(mp).read_text(encoding="utf-8"))
            fps = int(spec.get("fps", 30))
            lines.append(f"### S{idx:02d} · {spec.get('title', '')}")
            lines.append("")
            sub_t = act_t0
            for s_i, seg in enumerate(spec.get("segments", [])):
                lines.append(f"- `{fmt_tc_ms(sub_t)}`　{seg.get('chapterLabel', seg['id'])}")
                for c_i, cue in enumerate(seg.get("cues", [])):
                    lid = f"S{s_i+1:02d}_C{c_i+1:02d}"
                    narr = (cue.get("narration") or "").strip()
                    pause = float(cue.get("pauseAfter", 0.3))
                    dur = (float(man["lines"][lid]["duration"]) + pause) if narr else (float(cue.get("pureWatchDuration", 3.0)) + pause)
                    sub_t += max(1, int(round(dur * fps))) / fps
            lines.append("")

    chap_path = Path(args.chapters_md)
    chap_path.parent.mkdir(parents=True, exist_ok=True)
    chap_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"[DONE] Losslessly concatenated {len(paths)} clips ({expected_frames} frames, {fmt_tc_ms(out_meta['duration'])}) "
        f"-> {out_mp4} ({out_mp4.stat().st_size/1024/1024:.2f} MB)"
    )
    print(f"[CHAPTERS] {chap_path}")


if __name__ == "__main__":
    main()
