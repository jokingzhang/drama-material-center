"""Optional Metal opener for the first kinetic cue. No generated media is cached in the project."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Iterator

from PIL import Image, ImageDraw, ImageFont

SOURCE = Path(__file__).resolve().parent
SIZE = (1920, 1080)
FPS = 30
DISSOLVE_FRAME = 8 * FPS
FRAME_COUNT = DISSOLVE_FRAME + 12
TITLE_FRAME = DISSOLVE_FRAME + 7  # Let the workshop title clear before bringing up the episode title.


def transition_weight(frame: int) -> float:
    """Dissolve on the iris flare over exactly twelve frames."""
    x = max(0.0, min(1.0, (frame - DISSOLVE_FRAME) / (FRAME_COUNT - DISSOLVE_FRAME)))
    return x * x * (3 - 2 * x)


def _film_atlas(reel) -> Image.Image:
    """Sample the supplied reel in order, then rewind its sequential decoders."""
    atlas = Image.new("RGBA", (2560, 720))
    for i, shot in enumerate(reel.clips[:8]):
        source = shot["frames"]
        try:
            still = source[min(len(source) - 1, 36)].resize((640, 360), Image.Resampling.LANCZOS)
        finally:
            source.close()
        for j in range(i, 8, len(reel.clips)):
            atlas.paste(still, (j % 4 * 640, j // 4 * 360))
    return atlas


def _lettering() -> Image.Image:
    """Two independent masks for the beveled Songti face and the brass lettering."""
    # Coverage must land in RGB (the shader does not read alpha).
    plate = Image.new("RGBA", SIZE, "black")
    draw = ImageDraw.Draw(plate)
    title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Songti.ttc", 147, index=0)
    mono = ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", 25, index=1)
    for i, char in enumerate("兜导拉片工坊"):
        draw.text((220 + 160 * i, 480), char, font=title, fill="#FF0000", anchor="mm")
    text = "DOUDAO   /   FILM STUDY WORKSHOP"
    for i, char in enumerate(text):
        draw.text((620 + 21 * (i - (len(text) - 1) / 2), 625), char,
                  font=mono, fill="#00FF00", anchor="mm")
    for x in (157, 982):
        draw.line((x, 625, x + 101, 625), fill="#00FF00", width=2)
    return plate


def render_frames(reel, signature: Image.Image) -> Iterator[Image.Image]:
    """Stream 8.4 seconds of RGB, bounding live memory to a few frames."""
    with tempfile.TemporaryDirectory(prefix="doudao-fx-") as temp:
        path = Path(temp)
        binary, atlas, title = path / "render", path / "atlas.raw", path / "type.raw"
        subprocess.run([
            "clang++", "-std=c++17", "-O3", "-fobjc-arc", SOURCE / "render.mm",
            "-framework", "Metal", "-framework", "Foundation", "-framework", "MetalPerformanceShaders",
            "-o", binary,
        ], check=True)
        atlas.write_bytes(_film_atlas(reel).tobytes())
        title.write_bytes(_lettering().tobytes())
        cmd = [binary, SOURCE, atlas, title, "0", str(FRAME_COUNT)]
        stride = SIZE[0] * SIZE[1] * 4
        with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
            try:
                for index in range(FRAME_COUNT):
                    data = proc.stdout.read(stride)
                    if len(data) != stride:
                        raise RuntimeError(f"Metal opener stopped at frame {index} (exit {proc.wait()})")
                    if index == FRAME_COUNT - 1 and proc.wait():
                        raise RuntimeError(f"Metal opener returned {proc.returncode}")
                    frame = Image.frombytes("RGBA", SIZE, data)
                    yield Image.alpha_composite(frame, signature).convert("RGB")
            finally:
                if proc.poll() is None:
                    proc.kill()
