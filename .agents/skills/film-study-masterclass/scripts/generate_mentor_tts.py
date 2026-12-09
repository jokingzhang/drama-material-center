#!/usr/bin/env python3
"""Generate calm mentor TTS lines from a study-script JSON using SAMI, trimmed & -16 LUFS normalized."""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

def _find_jy_scripts() -> Path:
    here = Path(__file__).resolve()
    for p in here.parents:
        cand = p / ".agents/skills/jianying-editor/scripts"
        if cand.exists():
            return cand
    raise RuntimeError("Could not locate .agents/skills/jianying-editor/scripts")


sys.path.insert(0, str(_find_jy_scripts()))
from universal_tts import generate_voice_with_meta  # noqa: E402


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


async def synth_one(line_id: str, text: str, speaker: str, out_dir: Path, cache_map: dict) -> dict:
    h = hashlib.sha256(f"{speaker}|{text}".encode("utf-8")).hexdigest()[:16]
    wav_path = out_dir / f"{line_id}_{h}.wav"
    if wav_path.exists() and wav_path.stat().st_size > 1000:
        return {"id": line_id, "text": text, "speaker": speaker, "path": str(wav_path), "duration": probe_duration(wav_path), "cached": True}

    raw_ogg = out_dir / f"_raw_{line_id}.ogg"
    actual, backend = await generate_voice_with_meta(
        text, str(raw_ogg), speaker=speaker, backend="sami", allow_fallback=False, sami_retries=4
    )
    # Trim leading/trailing silence gently + normalize to -16 LUFS + 48kHz stereo PCM WAV
    af = (
        "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,"
        "areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-45dB,areverse,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", actual, "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True,
    )
    if raw_ogg.exists():
        raw_ogg.unlink()
    dur = probe_duration(wav_path)
    return {"id": line_id, "text": text, "speaker": speaker, "path": str(wav_path), "duration": dur, "cached": False, "backend": backend}


async def run_all(script_path: Path, out_dir: Path, manifest_path: Path):
    spec = json.loads(script_path.read_text(encoding="utf-8"))
    speaker = spec.get("speaker", "ICL_zh_male_momodianying")
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks = []
    for seg_idx, seg in enumerate(spec["segments"]):
        for cue_idx, cue in enumerate(seg.get("cues", [])):
            text = (cue.get("narration") or "").strip()
            if text:
                lid = f"S{seg_idx+1:02d}_C{cue_idx+1:02d}"
                tasks.append((lid, text))

    results = {}
    for i, (lid, text) in enumerate(tasks, 1):
        res = await synth_one(lid, text, speaker, out_dir, {})
        results[lid] = res
        tag = "CACHE" if res["cached"] else "SYNTH"
        print(f"  [{i:02d}/{len(tasks):02d}] {tag} {lid} -> {res['duration']:.2f}s | {text[:28]}", flush=True)

    manifest = {"speaker": speaker, "script": str(script_path), "lines": results}
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total_speech = sum(v["duration"] for v in results.values())
    print(f"[DONE] {len(results)} narration lines ready (total speech {total_speech:.1f}s) -> {manifest_path}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()
    asyncio.run(run_all(Path(args.script), Path(args.out_dir), Path(args.manifest)))


if __name__ == "__main__":
    main()
