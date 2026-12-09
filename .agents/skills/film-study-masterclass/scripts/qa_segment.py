#!/usr/bin/env python3
"""All-in-one per-segment QA packager for film-study-masterclass.

Given a rendered segment MP4 + its script JSON + TTS manifest:
1. Runs ffprobe stream & A/V duration sync checks (1920x1080, 30fps, h264, yuv420p, aac 48kHz stereo).
2. Runs volumedetect clipping check (max_volume <= -1.0 dBFS).
3. Runs `scripts/video-format-gate.py media` if available in the repository.
4. Samples one representative frame per teaching layout (plus raw & final states of audio_lab) into `<scene>_qa_sheet.jpg`.
5. Extracts 15-second transition MP3 clips covering every `audio_lab` live showcase for human/reviewer listening.
6. Writes structured `qa.json` with explicit PASS/FAIL status.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

PINGFANG_CANDIDATES = [
    "/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def load_label_font(size: int = 20) -> ImageFont.FreeTypeFont:
    for p in PINGFANG_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size, index=11)
    for p in ["/System/Library/Fonts/STHeiti Medium.ttc", "/Library/Fonts/Arial Unicode.ttf"]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def probe_streams(mp4: Path) -> dict:
    raw = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels,duration,nb_frames",
            "-of", "json", str(mp4),
        ],
        text=True,
    )
    info = json.loads(raw)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    return {"format": info["format"], "video": v, "audio": a}


def measure_volume(mp4: Path) -> dict:
    r = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(mp4), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", r.stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", r.stderr)
    return {
        "meanDb": float(mean_m.group(1)) if mean_m else None,
        "maxDb": float(max_m.group(1)) if max_m else None,
    }


def compute_segment_windows(spec: dict, manifest: dict) -> list[dict]:
    fps = int(spec.get("fps", 30))
    windows = []
    t = 0.0
    for s_idx, seg in enumerate(spec.get("segments", [])):
        seg_start = t
        cue_windows = []
        for c_idx, cue in enumerate(seg.get("cues", [])):
            lid = f"S{s_idx+1:02d}_C{c_idx+1:02d}"
            narr = (cue.get("narration") or "").strip()
            pause = float(cue.get("pauseAfter", 0.3))
            if narr:
                dur = float(manifest["lines"][lid]["duration"]) + pause
            else:
                dur = float(cue.get("pureWatchDuration", 3.0)) + pause
            real_dur = max(1, int(round(dur * fps))) / fps
            cue_windows.append({
                "cueIndex": c_idx,
                "start": t,
                "end": t + real_dur,
                "dur": real_dur,
                "pure": bool(cue.get("pureWatchDuration")),
                "activeTrack": cue.get("activeTrack"),
            })
            t += real_dur
        windows.append({
            "id": seg["id"],
            "layout": seg["layout"],
            "start": seg_start,
            "end": t,
            "cues": cue_windows,
        })
    return windows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mp4", required=True, help="Rendered segment MP4 path")
    ap.add_argument("--script", required=True, help="Segment study-script JSON")
    ap.add_argument("--manifest", required=True, help="Segment tts_manifest.json")
    ap.add_argument("--out-dir", required=True, help="Output directory for qa_sheet.jpg, audio_lab MP3s, and qa.json")
    ap.add_argument("--scene-tag", required=True, help="Short tag prefix, e.g. S02")
    ap.add_argument("--project-dir", default="workspace/film-study", help="Project dir for video-format-gate.py media check")
    args = ap.parse_args()

    mp4 = Path(args.mp4).resolve()
    spec = json.loads(Path(args.script).read_text(encoding="utf-8"))
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    probe = probe_streams(mp4)
    vol = measure_volume(mp4)
    v, a = probe["video"], probe["audio"]

    failures = []
    if not v or (v["width"], v["height"], v["codec_name"], v["pix_fmt"], v["r_frame_rate"]) != (1920, 1080, "h264", "yuv420p", "30/1"):
        failures.append(f"Video stream spec mismatch: {v}")
    if not a or (a["codec_name"], int(a["sample_rate"]), int(a["channels"])) != ("aac", 48000, 2):
        failures.append(f"Audio stream spec mismatch: {a}")
    if v and a and abs(float(v["duration"]) - float(a["duration"])) > 0.15:
        failures.append(f"A/V duration drift > 0.15s: v={v['duration']} a={a['duration']}")
    if vol["maxDb"] is not None and vol["maxDb"] > -1.0:
        failures.append(f"Audio peak exceeds -1.0 dBFS clipping guard: {vol['maxDb']} dB")

    # Optional repo format gate check
    format_gate = None
    repo_root = Path(__file__).resolve().parents[4]
    gate_script = repo_root / "scripts/video-format-gate.py"
    proj_dir = (repo_root / args.project_dir).resolve()
    if gate_script.exists() and proj_dir.exists():
        try:
            rel_file = mp4.relative_to(proj_dir)
            r = subprocess.run(
                ["python3", str(gate_script), "media", "--project-dir", str(proj_dir), "--file", str(rel_file)],
                capture_output=True,
                text=True,
            )
            format_gate = {"exitCode": r.returncode, "output": (r.stdout or r.stderr).strip()}
            if r.returncode != 0:
                failures.append(f"video-format-gate failed: {format_gate['output']}")
        except ValueError:
            format_gate = {"skipped": "mp4 outside project-dir"}

    # Build representative frame sample list
    windows = compute_segment_windows(spec, manifest)
    samples: list[tuple[float, str]] = []
    audio_lab_clips: list[str] = []
    lab_idx = 0

    for w in windows:
        layout = w["layout"]
        if layout == "cinema_watch":
            pure_cues = [c for c in w["cues"] if c["pure"]]
            target = pure_cues[0] if pure_cues else w["cues"][0]
            t_pick = target["start"] + min(target["dur"] * 0.45, 12.0)
            samples.append((t_pick, f"{w['id']} {layout}"))
        elif layout == "audio_lab":
            pure_cues = [c for c in w["cues"] if c["pure"]]
            if pure_cues:
                samples.append((pure_cues[0]["start"] + pure_cues[0]["dur"] * 0.5, f"{w['id']} audio_lab RAW"))
                if len(pure_cues) > 1:
                    samples.append((pure_cues[-1]["start"] + pure_cues[-1]["dur"] * 0.5, f"{w['id']} audio_lab FINAL"))
                lab_idx += 1
                # Extract 15s listening snippet covering narration -> pure switch -> narration
                clip_start = max(0.0, pure_cues[0]["start"] - 3.5)
                clip_mp3 = out_dir / f"{args.scene_tag}_audio_lab_{lab_idx}_15s.mp3"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error", "-ss", f"{clip_start:.3f}", "-t", "15",
                        "-i", str(mp4), "-vn", "-c:a", "libmp3lame", "-b:a", "192k", str(clip_mp3),
                    ],
                    check=True,
                )
                audio_lab_clips.append(str(clip_mp3))
            else:
                samples.append((w["start"] + min(2.0, (w["end"] - w["start"]) * 0.5), f"{w['id']} audio_lab"))
        else:
            t_pick = w["start"] + min(3.5, (w["end"] - w["start"]) * 0.35)
            samples.append((t_pick, f"{w['id']} {layout}"))

    # Stitch QA contact sheet (3 columns, crisp 640x360 cells)
    cw, ch, footer_h = 640, 360, 32
    cols = 3
    rows = max(1, (len(samples) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cw, rows * (ch + footer_h)), (10, 12, 18))
    draw = ImageDraw.Draw(sheet)
    font = load_label_font(18)

    with tempfile.TemporaryDirectory(prefix="film_study_qa_") as td:
        for idx, (sec, lbl) in enumerate(samples):
            tmp_jpg = Path(td) / f"f_{idx:02d}.jpg"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-ss", f"{sec:.3f}", "-i", str(mp4),
                    "-frames:v", "1", "-vf", f"scale={cw}:{ch}", str(tmp_jpg),
                ],
                check=True,
            )
            im = Image.open(tmp_jpg).convert("RGB")
            r_i, c_i = divmod(idx, cols)
            x0, y0 = c_i * cw, r_i * (ch + footer_h)
            sheet.paste(im, (x0, y0))
            draw.rectangle((x0, y0 + ch, x0 + cw, y0 + ch + footer_h), fill=(16, 20, 30))
            draw.text((x0 + 10, y0 + ch + 5), f"{sec:6.2f}s | {lbl}", fill=(244, 247, 252), font=font)

    sheet_path = out_dir / f"{args.scene_tag}_qa_sheet.jpg"
    sheet.save(sheet_path, quality=88)

    report = {
        "scene": args.scene_tag,
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "mp4": str(mp4),
        "bytes": int(probe["format"]["size"]),
        "durationSec": round(float(probe["format"]["duration"]), 3),
        "video": v,
        "audio": a,
        "volume": vol,
        "formatGate": format_gate,
        "qaSheet": str(sheet_path),
        "sampledFrames": len(samples),
        "audioLabSamples": audio_lab_clips,
    }
    qa_json_path = out_dir / f"{args.scene_tag}_qa.json"
    qa_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[QA {report['status']}] {args.scene_tag} | dur={report['durationSec']}s | peak={vol['maxDb']}dB | sheet={sheet_path} | audio={len(audio_lab_clips)}")
    if failures:
        for f in failures:
            print(f"  [FAIL] {f}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
