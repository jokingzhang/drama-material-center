"""Small, local-only FFmpeg helpers shared by the review commands."""
import json
import subprocess


def _run(command):
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode:
        message = result.stderr.decode(errors="replace").strip()
        raise ValueError(f"{command[0]} 失败：{message[-1800:]}")
    return result


def probe(path):
    result = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                   "-protocol_whitelist", "file", "-i", path])
    return json.loads(result.stdout)


def _ffmpeg(args, level):
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-n", "-v", level]
    for arg in args:
        # Protocol restrictions apply per input, including nested playlist URLs.
        if arg == "-i":
            command += ["-protocol_whitelist", "file,pipe"]
        command.append(arg)
    return _run(command)


def ffmpeg(*args) -> bytes:
    return _ffmpeg(args, "error").stdout


def ffmpeg_log(*args) -> str:
    return _ffmpeg(args, "info").stderr.decode(errors="replace")
