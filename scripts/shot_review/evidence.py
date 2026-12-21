"""Time-ordered action stills. All timestamps refer to actual source frames."""
from bisect import bisect_left
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

from media import ffmpeg, ffmpeg_log, probe

PIXELS = 80 * 45


def sample(source, out, start, end):
    # Select the first real frame of each time bin. An fps filter would invent
    # regular timestamps and could duplicate a paused frame in a VFR recording.
    rate = min(10, 2400 / (end - start))
    step = f"gt(floor((t-{start:.6f})*{rate}),floor((prev_selected_t-{start:.6f})*{rate}))"
    vf = (f"settb=AVTB,trim=start={start:.6f}:end={end:.6f},select='isnan(prev_selected_t)+{step}',"
          "scale=80:45:flags=fast_bilinear,format=gray,showinfo=checksum=0")
    raw = out / "samples.gray"
    log = ffmpeg_log(*source, "-vf", vf, "-fps_mode", "passthrough", "-f", "rawvideo", raw)
    pts = [int(t) for t in re.findall(r"\[Parsed_showinfo[^\]]*\]\s+n:\s*\d+\s+pts:\s*(-?\d+)", log)]
    if not pts or raw.stat().st_size != len(pts) * PIXELS:
        raise ValueError("区间内没有可取证的视频帧，或灰度帧与时间戳不符")
    changes = []
    with raw.open("rb") as stream:
        last = stream.read(PIXELS)
        while frame := stream.read(PIXELS):
            changes.append(sum(abs(a - b) for a, b in zip(last, frame)) / PIXELS)
            last = frame
    raw.unlink()
    return [t / 1_000_000 for t in pts], changes


def _triplet(times, changes):
    """Find sustained motion, with time-spread fallback in still shots."""
    last = len(times) - 1
    middle = (times[0] + times[-1]) / 2

    def rank(i):
        # A cut creates one large difference, a flash creates two. Drop
        # both, and break ties away from isolated transitions.
        window = sorted(changes[max(i - 3, 0):i + 3])[:-2]
        score = sum(window) / max(1, len(window))
        return score, -max(changes[i - 1:i + 1]), -abs(times[i] - middle)

    peak = max(range(1, last), key=rank) if last > 1 else 0
    score = rank(peak)[0] if last > 1 else 0
    span = times[last] - times[0]
    offset = min(span / 3, max(0.35, span / 10))
    picks = {peak: "peak"}
    if peak:
        before = min(range(peak), key=lambda i: abs(times[i] - (times[peak] - offset)))
        picks[before] = "before"
    if peak < last:
        after = min(range(peak + 1, last + 1), key=lambda i: abs(times[i] - (times[peak] + offset)))
        picks[after] = "after"
    picks.setdefault(0, "fill")
    picks.setdefault(last, "fill")
    for quarter in (1, 2, 3):
        target = times[0] + span * quarter / 4
        if min(abs(times[i] - target) for i in picks) > span / 8:
            nearest = min(range(len(times)), key=lambda i: abs(times[i] - target))
            picks.setdefault(nearest, "fill")
    return picks, round(score, 4)


def plan(times, changes):
    duration = times[-1] - times[0]
    count = max(1, min(60, math.ceil(duration / 4), len(times) // 4))
    groups, frames = [], []
    lo = 0
    for part in range(1, count + 1):
        hi = len(times) if part == count else bisect_left(times, times[0] + part * duration / count)
        if hi == lo:
            continue
        picks, score = _triplet(times[lo:hi], changes[lo:hi - 1])
        group = dict(before=None, peak=None, after=None, score=score)
        groups.append(group)
        for index, role in sorted(picks.items()):
            seconds = times[lo + index]
            if role != "fill":
                group[role] = seconds
            frames.append(dict(file=f"frame-{len(frames) + 1:04}.jpg", seconds=seconds,
                               group=len(groups), role=role))
        lo = hi
    return groups, frames


def stills(source, out, frames):
    # Match the exact integer PTS in a second pass, scaling only selected frames.
    terms = [f"eq(pts,{round(f['seconds'] * 1_000_000)})" for f in frames]
    select = "+".join("(" + "+".join(terms[i:i + 16]) + ")" for i in range(0, len(terms), 16))
    # Make display aspect explicit in square-pixel JPEGs, including anamorphic inputs.
    vf = (f"settb=AVTB,select='{select}',"
          "scale='min(iw*sar,min(1280,1280*dar))':'min(ih,min(1280,1280/dar))',setsar=1")
    pattern = str(out).replace("%", "%%") + "/frame-%04d.jpg"
    ffmpeg(*source, "-vf", vf, "-fps_mode", "passthrough", "-q:v", "2", pattern)
    if len(list(out.glob("frame-*.jpg"))) != len(frames):
        raise ValueError("取证帧数量与时间戳不符")
    image = probe(out / frames[0]["file"])["streams"][0]
    w, h = (144, 256) if image["height"] > image["width"] else (256, 144)
    cols = max(1, round(math.sqrt(len(frames) * h / w)))
    rows = math.ceil(len(frames) / cols)
    tile = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,tile={cols}x{rows}:padding=2")
    ffmpeg("-i", pattern, "-vf", tile, "-frames:v", "1", "-q:v", "2", "-update", "1",
           out / "contact-sheet.jpg")


def deduplicate(frames, lines):
    captions = []
    previous = ""
    for frame, line in zip(frames, lines, strict=True):
        text = " ".join(line.split())
        key = "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())
        if key and key != previous:
            captions.append(dict(seconds=frame["seconds"], text=text))
        previous = key
    return captions


def recognize(out, frames):
    if sys.platform != "darwin":
        return "unavailable", []
    script = Path(__file__).with_name("vision.js")
    lines = []
    try:
        for i in range(0, len(frames), 32):
            paths = [out / f["file"] for f in frames[i:i + 32]]
            result = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", script, *paths],
                                    capture_output=True, timeout=60, check=True)
            lines.extend(json.loads(result.stdout))
        return "ok", deduplicate(frames, lines)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError):
        return "unavailable", []


def extract(path: Path, out: Path, start: float, end: float | None, ocr: bool) -> None:
    info = probe(path)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError("输入中没有视频轨道")
    duration = float(video.get("duration") or info["format"].get("duration") or 0)
    if not duration and end is None:
        # A locally saved live WebM may have no duration in its header.
        progress = ffmpeg("-i", path, "-map", "0:V:0", "-fps_mode", "passthrough",
                          "-progress", "pipe:1", "-f", "null", "-")
        clock = re.findall(rb"out_time_us=(\d+)", progress)
        if not clock:
            raise ValueError("无法取得视频时长，请显式指定 --end")
        duration = int(clock[-1]) / 1_000_000
    end = duration if end is None else end
    if 0 < duration < end <= duration + 0.05:
        end = duration
    if not (0 <= start < end and math.isfinite(end)) or (duration and end > duration):
        raise ValueError("请指定原片内有效的时间区间，起点须早于终点")
    out = out.resolve()
    # MPEG transport streams can seek past the only decodable keyframe.
    # Let the trim filter skip their preroll instead.
    seek = () if info["format"].get("format_name") == "mpegts" else ("-ss", f"{start:.6f}")
    source = ("-copyts", "-start_at_zero", *seek, "-to", f"{end:.6f}",
              "-i", path, "-map", "0:V:0")
    times, changes = sample(source, out, start, end)
    groups, frames = plan(times, changes)
    stills(source, out, frames)
    status, captions = recognize(out, frames) if ocr else ("disabled", [])
    data = dict(source=path.name, start=start, end=end, groups=groups, frames=frames,
                ocrStatus=status, captions=captions)
    (out / "evidence.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
