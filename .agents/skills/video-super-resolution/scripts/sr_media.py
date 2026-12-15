"""Local-only media checks and the VideoToolbox/FFmpeg pipeline."""
import hashlib
import json
import subprocess as sp
import sys
from fractions import Fraction
from pathlib import Path

GATE = Path(__file__).resolve().parents[4] / "scripts/video-format-gate.py"
FF = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-xerror", "-n"]
INPUT = ["-protocol_whitelist", "file", "-i"]


def capture(args):
    result = sp.run(args, capture_output=True, text=True)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or f"exit {result.returncode}").strip()[-900:])
    return result.stdout


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect(project, path):
    gate = json.loads(capture([sys.executable, "-B", GATE, "media", "--project-dir",
                               project, "--file", path.relative_to(project)]))
    if gate["status"] != "PASS":
        raise ValueError("画幅校验未通过")
    probe = ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-of", "json"]
    streams = json.loads(capture([*probe, "-show_streams", path]))["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(video) != 1 or len(streams) != 1 + len(audio):
        raise ValueError("仅接收一路画面及可选音轨，不能静默丢弃其他流")
    v = video[0]
    if (v["pix_fmt"] != "yuv420p" or v.get("field_order", "unknown") not in ("unknown", "progressive")
            or v.get("sample_aspect_ratio", "1:1") not in ("1:1", "N/A")
            or float(v.get("tags", {}).get("rotate", 0)) != 0
            or any(s.get("rotation", 0) for s in v.get("side_data_list", []))):
        raise ValueError("需要未旋转、方像素、逐行的 8 位 yuv420p 素材")
    for tag, choices in (("color_space", ["bt709"]), ("color_primaries", ["bt709"]),
                         ("color_range", ["tv"]), ("color_transfer", ["bt709", "iec61966-2-1"])):
        if v.get(tag, "unknown") not in [*choices, "unknown"]:
            raise ValueError(f"暂不支持 {tag}={v[tag]}，请先确认调色方案")
    rate = Fraction(v["avg_frame_rate"])
    if rate <= 0 or rate > 120:
        raise ValueError("无效帧率")
    # Sorting PTS accounts for B-frames. Permit only timestamp quantization, never VFR rounding.
    packets = json.loads(capture([*probe, "-select_streams", "v:0", "-show_entries",
                                  "packet=pts", path]))["packets"]
    ticks = sorted(int(p["pts"]) for p in packets)
    step = 1 / (rate * Fraction(v["time_base"]))
    if not ticks or ticks[0] != 0 or any(abs(t - i * step) >= 1 for i, t in enumerate(ticks)):
        raise ValueError("视频起点非零或帧间隔不恒定，不自动丢帧或补帧")
    tracks = []
    for i, stream in enumerate(audio):
        if stream["codec_name"] != "aac" or abs(float(stream.get("start_time", 0))) > 1e-6:
            raise ValueError("需要从零起始的 AAC 音轨或无声片，避免转码或音画错位")
        digest = capture([*FF, *INPUT, path, "-map", f"0:a:{i}", "-c:a", "copy", "-f", "hash", "-"])
        tracks.append(digest.strip().split("=")[-1])
    color = {k: v.get(k, "unknown") for k in
             ("color_primaries", "color_space", "color_range", "color_transfer")}
    return dict(size=[v["width"], v["height"]], fps=str(rate), frames=len(ticks),
                audioSha256=tracks, color=color, sha256=sha256(path))


def tags(info):
    transfer = info["color"]["color_transfer"]
    if transfer == "unknown":
        transfer = "bt709"
    return f"setparams=range=limited:color_primaries=bt709:color_trc={transfer}:colorspace=bt709"


def encode(info, audio_index, dest, crf):
    rate = Fraction(info["fps"])
    timescale = rate.numerator * max(1, round(12288 / rate.numerator))
    return ["-map", f"{audio_index}:a?", "-c:a", "copy", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", str(crf), "-pix_fmt", "yuv420p", "-fps_mode", "passthrough",
            "-movflags", "+faststart", "-video_track_timescale", str(timescale), dest]


def pipe(commands, log):
    """Close parent pipe ends promptly so a failed stage cannot strand its producer."""
    processes = []
    try:
        for i, cmd in enumerate(commands):
            previous = processes[-1].stdout if processes else None
            out = sp.PIPE if i + 1 < len(commands) else sp.DEVNULL
            processes.append(sp.Popen(cmd, stdin=previous, stdout=out, stderr=log))
            if previous is not None:
                previous.close()
        codes = [p.wait() for p in reversed(processes)][::-1]
        if any(codes):
            raise ValueError(f"解码/超分/编码失败 {codes}，详见本次日志")
    finally:
        for p in processes:
            if p.poll() is None:
                p.kill()
            p.wait()


def render(binary, source, dest, info, size, crf, log):
    w, h = info["size"]
    rate = Fraction(info["fps"])
    vf = [tags(info)]
    if size != [w * 2, h * 2]:
        vf.append(f"scale={size[0]}:{size[1]}:flags=lanczos")
    vf.append("setsar=1")
    pipe([
        [*FF, *INPUT, source, "-map", "0:v:0", "-vf", "format=nv12",
         "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
        [binary, "0.40", "0.80", str(w), str(h), str(rate.numerator), str(rate.denominator)],
        [*FF, "-f", "rawvideo", "-s", f"{w*2}x{h*2}", "-pix_fmt", "yuv420p",
         "-framerate", str(rate), "-i", "-", *INPUT, source, "-map", "0:v:0",
         "-vf", ",".join(vf), *encode(info, 1, dest, crf)],
    ], log)


def compare(source, result, dest, info, size, log):
    # Same centre crops at the output pixel scale. The master remains full frame.
    w, h = size
    crop = f"crop={w//2}:{h},setsar=1"
    graph = (f"[0:v]{tags(info)},scale={w}:{h}:flags=lanczos,{crop}[l];"
             f"[1:v]{crop}[r];[l][r]hstack=inputs=2:shortest=1,"
             f"drawbox=x=iw/2-1:y=0:w=2:h=ih:c=white@0.7:t=fill,{tags(info)}[ab]")
    pipe([[*FF, *INPUT, source, *INPUT, result, "-filter_complex", graph,
           "-map", "[ab]", *encode(info, 0, dest, 12)]], log)


def verify(project, dest, original, size):
    result = inspect(project, dest)
    capture([*FF, *INPUT, dest, "-map", "0:v", "-map", "0:a?", "-f", "null", "-"])
    for key in ("frames", "fps", "audioSha256"):
        if result[key] != original[key]:
            raise ValueError(f"输出校验失败，{key} 与原片不一致")
    if result["size"] != size or tags(result) != tags(original) or "unknown" in result["color"].values():
        raise ValueError("尺寸或色彩标记校验失败")
    return result
