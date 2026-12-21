"""Build local, labelled edit previews. No project/index access."""
from fractions import Fraction
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from badge import write_badge
from media import ffmpeg, probe


def describe(path):
    info = probe(path)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video:
        raise ValueError(f"没有可用视频轨 {Path(path).name}")
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    duration = float(video.get("duration") or info["format"].get("duration", 0))
    rate = video.get("avg_frame_rate")
    if rate in (None, "0/0", "0/1"):
        rate = video.get("r_frame_rate", "0/1")
    try:
        fps = Fraction(rate)
    except (ZeroDivisionError, ValueError):
        raise ValueError("无法获取帧率") from None
    if not math.isfinite(duration) or duration <= 0 or fps <= 0:
        raise ValueError("无法获取有效视频时长或帧率")
    rotation = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    return dict(container=info["format"]["format_name"],
                width=video["width"], height=video["height"], rotation=rotation,
                fps=str(fps), duration=duration, codec=video.get("codec_name"),
                pixelFormat=video.get("pix_fmt"), index=video["index"],
                audioCodec=audio and audio.get("codec_name"), sampleRate=audio and audio.get("sample_rate"),
                channels=audio and audio.get("channels"))


def prepare(clip, out):
    source = describe(clip["path"])
    duration = source["duration"]
    start = max(0, duration - clip["tail"]) if clip["tail"] is not None else clip["trimStart"]
    end = duration if clip["trimEnd"] is None else clip["trimEnd"]
    if duration < end <= duration + 0.05:
        end = duration
    if not 0 <= start < end <= duration:
        raise ValueError(f'{clip["unitId"]} 裁切区间超出视频时长 {duration:g} 秒')
    # The report doubles as the next run's input. Preserve the exact source range.
    return dict(unitId=clip["unitId"], version=clip["version"],
                path=os.path.relpath(clip["path"], out.resolve()), source=source,
                trimStart=start, trimEnd=end)


def encode(path, row, work, index, width, height, fps, window):
    # One segment at a time bounds open decoders. PCM intermediates avoid an
    # AAC encoder delay accumulating at every boundary in a long edit.
    segment = work / f"part{index}.mov"
    badge = work / f"tag{index}.gray"
    start, count = row["trimStart"], row["frames"]
    label = f'{row["unitId"]} {row["version"]}'.strip()
    row["label"], bw, bh = write_badge(badge, label, index, count, fps, start if window else None)
    inset = max(2, round(min(width, height) / 70))
    size = min((width - 2 * inset) / bw, max(1, height / 500))
    tw, th = max(2, round(bw * size)), max(2, round(bh * size))
    samples = round(count * 48000 / fps)
    fade = min(240, samples // 2)  # 5 ms per edge, without crossfading dialogue
    # MPEG-TS often lacks a seek index. Decode its preroll so a seek does not
    # skip the only keyframe. Shift both streams by the same amount.
    seek = 0 if row["source"]["container"] in ("mpegts", "mpeg") else start
    offset = f"{start - seek:.6f}"
    audio = (f"[0:a:0]atrim=start={offset},asetpts=PTS-{offset}/TB,aresample=48000:async=1:first_pts=0"
             if row["source"]["audioCodec"] else "anullsrc=r=48000:cl=stereo")
    fmt = "yuv420p" if width % 2 == height % 2 == 0 else "yuv444p"
    graph = (
        f'[0:{row["source"]["index"]}]trim=start={offset},setpts=PTS-{offset}/TB,'
        f"fps={fps}:start_time=0:eof_action=pass,"
        f"scale=w='min({width},{height}*dar)':h='min({height},{width}/dar)',format={fmt},setsar=1,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,tpad=stop_mode=clone:stop=1,"
        f"trim=end_frame={count}[base];"
        f"[1:v]scale={tw}:{th}[tag];[base][tag]overlay={inset}:{inset}:format=auto[v];"
        f"{audio},aformat=sample_fmts=s16:channel_layouts=stereo,apad,atrim=end_sample={samples},"
        f"afade=t=in:ss=0:ns={fade},afade=t=out:ss={samples - fade}:ns={fade}[a]"
    )
    ffmpeg("-ss", f"{seek:.6f}", "-t", f"{row['trimEnd'] - seek:.6f}", "-i", path,
           "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{bw}x{bh}", "-r", str(fps), "-i", badge,
           "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-pix_fmt", fmt,
           "-c:v", "libx264", "-preset", "veryfast", "-bf", "0", "-crf", "19", "-c:a", "pcm_s16le", segment)
    badge.unlink()
    if int(probe(segment)["streams"][0].get("nb_frames", 0)) != count:
        raise ValueError(f'{row["unitId"]} 裁切后帧数不足，请核对源视频和区间')
    return segment.name


def cut_sheet(video, rows, work, fps):
    # Each row shows the incoming and outgoing side including the two frames
    # immediately next to the edit. Short segments may share an edge frame.
    cuts, indices = [], []
    boundary = 0
    for left, right in zip(rows, rows[1:]):
        boundary += left["frames"]
        before = min(left["frames"], max(1, int(fps / 2)))
        after = min(right["frames"] - 1, int(fps / 2))
        sample = [boundary - before, boundary - (before + 1) // 2, boundary - 1,
                  boundary, boundary + (after + 1) // 2, boundary + after]
        indices.extend(sample)
        cuts.append(dict(time=float(boundary / fps), frameTimes=[float(n / fps) for n in sample]))
    frames = sorted(set(indices))
    expr = "+".join(f"eq(n,{n})" for n in frames)
    prefix = str(work).replace("%", "%%")
    ffmpeg("-i", video, "-vf", f"select='{expr}',scale=320:320:force_original_aspect_ratio=decrease",
           "-fps_mode", "vfr", "-q:v", "2", prefix + "/still%02d.jpg")
    # Keep repeated samples in the intended row, even for a very short middle clip.
    for position, frame in enumerate(indices, 1):
        os.link(work / f"still{frames.index(frame) + 1:02}.jpg", work / f"tile{position:02}.jpg")
    ffmpeg("-i", prefix + "/tile%02d.jpg", "-vf", f"tile=6x{len(cuts)}:padding=2",
           "-frames:v", "1", "-q:v", "2", "-update", "1", video.parent / "cut-contact-sheet.jpg")
    return cuts


def render(clips: list[dict], out: Path, window: bool) -> None:
    rows = [prepare(clip, out.parent) for clip in clips]
    master = rows[0]["source"]
    fps = Fraction(master["fps"])
    width, height = master["width"], master["height"]
    if master["rotation"] % 180 == 90:
        width, height = height, width  # FFmpeg decodes with display rotation applied.
    video = out / ("window-review.mp4" if window else "roughcut.mp4")
    with TemporaryDirectory(dir=out) as temp:
        work = Path(temp)
        total, playlist = 0, []
        for index, (clip, row) in enumerate(zip(clips, rows), 1):
            row["timelineStart"] = float(total / fps)
            row["frames"] = max(1, round((row["trimEnd"] - row["trimStart"]) * fps))
            total += row["frames"]
            row["timelineEnd"] = float(total / fps)
            name = encode(clip["path"], row, work, index, width, height, fps, window)
            playlist.append(f"file {name}\n")
        concat = work / "input.ffconcat"
        concat.write_text("".join(playlist), encoding="ascii")
        ffmpeg("-f", "concat", "-safe", "1", "-i", concat,
               "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", video)
        report = dict(clips=rows, output=describe(video))
        if window:
            report["cuts"] = cut_sheet(video, rows, work, fps)
    target = out / ("report.json" if window else "manifest.json")
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
