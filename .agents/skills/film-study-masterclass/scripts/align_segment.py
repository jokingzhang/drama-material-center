#!/usr/bin/env python3
"""Download video nodes for one or more canvas groups and visually align a final MP4 time range to exact canvas nodes.

Upgrades from EP01 full-episode retrospective:
- Supports multi-group (`--groups A B`) or `--all-groups` cross-group forensic matching (keeps `--group` compatible).
- Auto-detects letterbox black bars via ffmpeg `cropdetect` (eliminates hardcoded 1024x436 crop for future episodes).
- Computes SHA-256 for every candidate MP4 and flags `duplicateFileGroups` / `aliasNodeKeys` when distinct prompt nodes share one identical video file.
- Optional `--audio-check` computes raw-vs-final audio RMS and normalized cross-correlation for top matched runs.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import re
import struct
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from PIL import Image


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_letterbox_crop(video_path: Path, sample_start: float = 0.0) -> str | None:
    """Detect persistent black letterbox bars via ffmpeg cropdetect. Returns 'w:h:x:y' or None if full-frame."""
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height:format=duration",
                "-of", "json", str(video_path),
            ],
            text=True,
        )
    )
    stream = (probe.get("streams") or [{}])[0]
    src_w, src_h = int(stream.get("width", 0)), int(stream.get("height", 0))
    if not src_w or not src_h:
        return None
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "info", "-ss", f"{max(0.0, sample_start):.2f}", "-t", "10",
            "-i", str(video_path), "-vf", "fps=1,cropdetect=24:2:0", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    crops = re.findall(r"crop=(\d+:\d+:\d+:\d+)", proc.stderr)
    if not crops:
        return None
    # Take the widest/tallest detected active crop box to avoid over-cropping dark scenes
    best_crop = max(crops, key=lambda c: int(c.split(":")[0]) * int(c.split(":")[1]))
    cw, ch, cx, cy = map(int, best_crop.split(":"))
    if cw >= src_w - 8 and ch >= src_h - 12:
        return None
    if cw < src_w // 2 or ch < src_h // 2:
        return None
    return f"{cw}:{ch}:{cx}:{cy}"


def download_video(url: str, dest: Path) -> tuple[bool, str]:
    if dest.exists() and dest.stat().st_size > 10000:
        return True, "cached"
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            data = urllib.request.urlopen(req, timeout=90).read()
            tmp = dest.with_suffix(".mp4.tmp")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return True, f"{len(data)//1024}KB"
        except Exception as e:
            if attempt == 2:
                return False, str(e)
    return False, "error"


def extract_vecs(
    video_path: Path,
    fps: float = 2.0,
    start_s: float = 0.0,
    duration_s: float | None = None,
    crop_expr: str | None = None,
) -> list[list[tuple[int, int, int]]]:
    vf_parts = [f"fps={fps}"]
    if crop_expr:
        vf_parts.append(f"crop={crop_expr}")
    vf_parts.append("scale=32:16:flags=area")
    with tempfile.TemporaryDirectory(prefix="film_study_align_") as td:
        tmp = Path(td)
        cmd = ["ffmpeg", "-y", "-v", "error"]
        if start_s > 0:
            cmd += ["-ss", f"{start_s:.3f}"]
        cmd += ["-i", str(video_path)]
        if duration_s is not None:
            cmd += ["-t", f"{duration_s:.3f}"]
        cmd += ["-vf", ",".join(vf_parts), str(tmp / "f_%05d.png")]
        subprocess.run(cmd, check=True)
        vecs = []
        for fp in sorted(tmp.glob("*.png")):
            im = Image.open(fp).convert("RGB")
            vecs.append(list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata()))
        return vecs


def frame_dist(v1, v2) -> float:
    s = 0
    for (r1, g1, b1), (r2, g2, b2) in zip(v1, v2):
        s += abs(r1 - r2) + abs(g1 - g2) + abs(b1 - b2)
    return s / (len(v1) * 3)


def extract_mono_8k(video_path: Path, start_s: float, dur_s: float) -> list[float]:
    cmd = [
        "ffmpeg", "-v", "error", "-ss", f"{max(0.0, start_s):.3f}", "-t", f"{max(0.2, dur_s):.3f}",
        "-i", str(video_path), "-vn", "-ac", "1", "-ar", "8000", "-f", "f32le", "-",
    ]
    try:
        raw = subprocess.check_output(cmd)
    except Exception:
        return []
    n = len(raw) // 4
    return list(struct.unpack(f"<{n}f", raw[:n * 4]))


def audio_rms_db(samples: list[float]) -> float | None:
    if not samples:
        return None
    rms = math.sqrt(sum(x * x for x in samples) / len(samples))
    return round(20.0 * math.log10(max(rms, 1e-6)), 2)


def audio_best_corr(s1: list[float], s2: list[float], max_lag_sec: float = 0.6) -> tuple[float, float]:
    if not s1 or not s2:
        return 0.0, 0.0
    sr = 8000
    step = 2  # 4kHz effective
    a, b = s1[::step], s2[::step]
    max_lag = int(max_lag_sec * (sr // step))
    best = (-1.0, 0.0)
    for lag in range(-max_lag, max_lag + 1, 20):
        x, y = (a[lag:], b) if lag >= 0 else (a, b[-lag:])
        L = min(len(x), len(y))
        if L < 1600:
            continue
        dot = sum(u * v for u, v in zip(x[:L], y[:L]))
        na = math.sqrt(sum(u * u for u in x[:L])) + 1e-9
        nb = math.sqrt(sum(v * v for v in y[:L])) + 1e-9
        c = dot / (na * nb)
        if c > best[0]:
            best = (c, lag / (sr // step))
    return round(best[0], 4), round(best[1], 3)


def find_duplicate_hashes(file_map: dict[str, Path]) -> dict[str, list[str]]:
    """Return {sha256: [nodeKey1, nodeKey2, ...]} for files shared by multiple nodes."""
    by_hash: dict[str, list[str]] = {}
    for nk, p in sorted(file_map.items()):
        if p.exists():
            h = sha256_file(p)
            by_hash.setdefault(h, []).append(nk)
    return {h: nks for h, nks in by_hash.items() if len(nks) > 1}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nodes-json", required=True)
    ap.add_argument("--group", help="Single canvas group name (backward compatible)")
    ap.add_argument("--groups", nargs="+", help="One or more canvas group names for cross-group alignment")
    ap.add_argument("--all-groups", action="store_true", help="Align against all video nodes across the entire canvas")
    ap.add_argument("--final-mp4", required=True)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=30.0)
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--mad-threshold", type=float, default=16.0)
    ap.add_argument("--crop-filter", default="auto", help="'auto' (cropdetect), 'none', or explicit 'w:h:x:y'")
    ap.add_argument("--audio-check", action="store_true", help="Compute raw-vs-final audio RMS and correlation on matched runs >= 2s")
    ap.add_argument("--clips-dir", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    target_groups: list[str] = []
    if args.groups:
        target_groups.extend(args.groups)
    if args.group and args.group not in target_groups:
        target_groups.append(args.group)
    if not args.all_groups and not target_groups:
        ap.error("Provide --group, --groups, or --all-groups")

    all_nodes = json.loads(Path(args.nodes_json).read_text(encoding="utf-8"))["nodes"]
    if args.all_groups:
        group_vids = [n for n in all_nodes if n["type"] == "video" and n.get("urls")]
        scope_label = "ALL_GROUPS"
    else:
        gset = set(target_groups)
        group_vids = [n for n in all_nodes if n["group"] in gset and n["type"] == "video" and n.get("urls")]
        scope_label = ", ".join(target_groups)

    clips_dir = Path(args.clips_dir)
    clips_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = Path(args.final_mp4)

    print(f"Downloading {len(group_vids)} candidate videos for scope [{scope_label}]...", flush=True)

    def dl_task(n):
        ok, st = download_video(n["urls"][0], clips_dir / f"{n['nodeKey']}.mp4")
        return n["nodeKey"], ok, st

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for nk, ok, st in pool.map(dl_task, group_vids):
            print(f"  {nk}: {st}", flush=True)

    # Detect identical MP4s shared across distinct nodeKeys (prevents single-prompt misattribution)
    file_map = {n["nodeKey"]: clips_dir / f"{n['nodeKey']}.mp4" for n in group_vids}
    dup_groups = find_duplicate_hashes(file_map)
    alias_lookup: dict[str, list[str]] = {}
    unique_reps: list[str] = []
    seen_hashes: set[str] = set()
    node_group_map = {n["nodeKey"]: n["group"] for n in group_vids}

    for n in group_vids:
        nk = n["nodeKey"]
        p = file_map[nk]
        if not p.exists():
            continue
        h = sha256_file(p)
        if h in dup_groups:
            alias_lookup[nk] = dup_groups[h]
        if h not in seen_hashes:
            seen_hashes.add(h)
            unique_reps.append(nk)

    if dup_groups:
        print(f"[NOTICE] Found {len(dup_groups)} identical-SHA256 multi-node video group(s):", flush=True)
        for h, nks in dup_groups.items():
            print(f"  sha256={h[:12]} -> {nks} (check ALL prompts before attributing!)", flush=True)

    # Resolve crop filter dynamically
    if args.crop_filter == "none":
        crop_expr = None
    elif args.crop_filter == "auto":
        crop_expr = detect_letterbox_crop(final_mp4, sample_start=args.start)
        print(f"[CROP] Auto-detected letterbox crop on final MP4: {crop_expr or 'none (full-frame)'}", flush=True)
    else:
        crop_expr = args.crop_filter

    print(f"Extracting {args.fps}fps feature vectors for final MP4 + {len(unique_reps)} unique candidates...", flush=True)
    final_vecs = extract_vecs(final_mp4, fps=args.fps, start_s=args.start, duration_s=args.duration, crop_expr=crop_expr)
    cand_vecs = {nk: extract_vecs(file_map[nk], fps=args.fps, crop_expr=None) for nk in unique_reps}

    matches = []
    for idx, fv in enumerate(final_vecs):
        t_final = round(args.start + idx / args.fps, 2)
        best = None
        for nk, cvs in cand_vecs.items():
            for c_idx, cv in enumerate(cvs):
                d = frame_dist(fv, cv)
                if best is None or d < best[0]:
                    best = (d, nk, round(c_idx / args.fps, 2))
        d, nk, t_src = best
        matches.append({
            "finalSec": t_final,
            "nodeKey": nk,
            "group": node_group_map.get(nk, ""),
            "aliasNodeKeys": alias_lookup.get(nk, [nk]),
            "sourceSec": t_src,
            "mad": round(d, 2),
            "confident": d < args.mad_threshold,
        })

    runs = []
    for m in matches:
        tag = m["nodeKey"] if m["confident"] else "UNMATCHED"
        if runs and runs[-1]["tag"] == tag and (
            tag == "UNMATCHED" or abs((m["sourceSec"] - runs[-1]["srcEnd"]) - (m["finalSec"] - runs[-1]["finalEnd"])) < 1.5
        ):
            runs[-1]["finalEnd"] = m["finalSec"]
            runs[-1]["srcEnd"] = m["sourceSec"]
            runs[-1]["mads"].append(m["mad"])
        else:
            runs.append({
                "tag": tag,
                "group": m["group"] if tag != "UNMATCHED" else "",
                "aliasNodeKeys": m["aliasNodeKeys"] if tag != "UNMATCHED" else [],
                "finalStart": m["finalSec"],
                "finalEnd": m["finalSec"],
                "srcStart": m["sourceSec"],
                "srcEnd": m["sourceSec"],
                "mads": [m["mad"]],
            })
    for r in runs:
        r["avgMad"] = round(sum(r["mads"]) / len(r["mads"]), 2)
        del r["mads"]
        if args.audio_check and r["tag"] != "UNMATCHED" and (r["finalEnd"] - r["finalStart"]) >= 2.0:
            dur = (r["finalEnd"] - r["finalStart"]) + (1.0 / args.fps)
            s_fin = extract_mono_8k(final_mp4, r["finalStart"], dur)
            s_raw = extract_mono_8k(file_map[r["tag"]], r["srcStart"], dur)
            corr, lag = audio_best_corr(s_fin, s_raw)
            r["audioCheck"] = {
                "finalRmsDb": audio_rms_db(s_fin),
                "rawRmsDb": audio_rms_db(s_raw),
                "corr": corr,
                "lagSec": lag,
            }

    out = {
        "groups": target_groups if not args.all_groups else ["ALL_GROUPS"],
        "cropFilter": crop_expr,
        "finalRange": [args.start, args.start + args.duration],
        "duplicateFileGroups": dup_groups,
        "runs": runs,
        "frames": matches,
    }
    Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_json).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== COLLAPSED ALIGNMENT RUNS ===", flush=True)
    for r in runs:
        alias_note = f" [SHARED WITH {r['aliasNodeKeys']}]" if len(r.get("aliasNodeKeys", [])) > 1 else ""
        aud_note = ""
        if "audioCheck" in r:
            ac = r["audioCheck"]
            aud_note = f" | audio corr={ac['corr']} (fin {ac['finalRmsDb']}dB vs raw {ac['rawRmsDb']}dB)"
        print(
            f"  Final {r['finalStart']:6.1f}s - {r['finalEnd']:6.1f}s  <--  {r['tag']:14s} ({r['group']}) "
            f"@ {r['srcStart']:5.1f}s - {r['srcEnd']:5.1f}s  (MAD={r['avgMad']}){alias_note}{aud_note}",
            flush=True,
        )


if __name__ == "__main__":
    main()
