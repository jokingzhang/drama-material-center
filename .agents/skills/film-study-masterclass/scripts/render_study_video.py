#!/usr/bin/env python3
"""Data-driven 16:9 (1920x1080 @ 30fps) Dual-Mode Film Study Breakdown Video Renderer.

Features:
- Persistent top-right brand identity badge (e.g. 「兜导AIGC」 + circular logo) across all 7 layouts.
- Public-information disclaimer block on `title_overview` opening screens.
- 100% data-driven layouts (title_overview, cinema_watch, split_prompt, asset_board, ab_compare, audio_lab, takeaway_card).
- Static per-cue background caching for fast 1080P rendering + built-in `--validate-only` lint gate.
"""
from __future__ import annotations

import argparse
import array
import json
import math
import os
import re
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

W, H, FPS = 1920, 1080, 30

PINGFANG_CANDIDATES = [
    "/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
FONT_PATH = next((p for p in PINGFANG_CANDIDATES if os.path.exists(p)), "/System/Library/Fonts/STHeiti Medium.ttc")
IS_PINGFANG = "PingFang" in FONT_PATH

DEFAULT_BRAND_TEXT = "兜导AIGC"
DEFAULT_BRAND_LOGO = "ops-workspace/brand/capybara-director.png"
DEFAULT_DISCLAIMER = "本拉片基于原作者公开分享的作品成片与公开画布信息制作，仅用于 AI 影视创作技法交流与个人学习；原片及画布素材版权归原作者所有。"

VALID_LAYOUTS = {
    "title_overview",
    "cinema_watch",
    "split_prompt",
    "asset_board",
    "ab_compare",
    "audio_lab",
    "takeaway_card",
}

_FONT_CACHE: dict[tuple[int, str], ImageFont.FreeTypeFont] = {}
_LOGO_CACHE: dict[tuple[str, int], Image.Image] = {}


def get_font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    key = (size, weight)
    if key not in _FONT_CACHE:
        if IS_PINGFANG:
            idx = {"regular": 3, "medium": 7, "semibold": 11, "bold": 11}.get(weight, 3)
            _FONT_CACHE[key] = ImageFont.truetype(FONT_PATH, size, index=idx)
        else:
            fp = "/System/Library/Fonts/STHeiti Medium.ttc" if weight in ("medium", "semibold", "bold") else "/System/Library/Fonts/STHeiti Light.ttc"
            _FONT_CACHE[key] = ImageFont.truetype(fp, size)
    return _FONT_CACHE[key]


BG_DARK = (10, 13, 20)
PANEL_BG = (17, 22, 34)
PANEL_ALT = (22, 29, 44)
BORDER_SUBTLE = (42, 53, 76)
TEXT_PRI = (244, 247, 252)
TEXT_SEC = (178, 190, 210)
TEXT_DIM = (118, 132, 158)

ACCENTS = {
    "amber": (251, 191, 36),
    "cyan": (56, 189, 248),
    "emerald": (52, 211, 153),
    "rose": (251, 113, 133),
    "blue": (96, 165, 250),
}


def text_w(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> float:
    return draw.textlength(text, font=font)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            cand = cur + ch
            if text_w(draw, cand, font) <= max_w or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    max_w: int,
    line_gap: int = 8,
    max_lines: int | None = None,
) -> int:
    lines = wrap_text(draw, text, font, max_w)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines[-1]:
            lines[-1] = lines[-1][:-1] + "…"
    bbox = font.getbbox("测试Ag")
    lh = (bbox[3] - bbox[1]) + line_gap
    cy = y
    for ln in lines:
        if ln:
            draw.text((x, cy), ln, fill=fill, font=font)
        cy += lh
    return cy


def split_subtitle_chunks(text: str, max_chars: int = 26) -> list[str]:
    if not text.strip():
        return []
    parts = re.split(r"(——|[。！？；，：—])", text.strip())
    merged: list[str] = []
    i = 0
    while i < len(parts):
        seg = parts[i]
        punc = parts[i + 1] if i + 1 < len(parts) else ""
        piece = (seg + punc).strip()
        if piece:
            if merged and len(merged[-1]) + len(piece) <= max_chars and not merged[-1].endswith(("。", "！", "？")):
                merged[-1] += piece
            else:
                merged.append(piece)
        i += 2
    out: list[str] = []
    for m in merged:
        while len(m.rstrip("—")) > max_chars + 4:
            out.append(m[:max_chars])
            m = m[max_chars:]
        if m:
            out.append(m)
    return out


def chunk_for_progress(chunks: list[str], frac: float) -> str:
    if not chunks:
        return ""
    weights = [max(4, len(c)) for c in chunks]
    total = sum(weights)
    target = frac * total
    acc = 0.0
    for c, wt in zip(chunks, weights):
        acc += wt
        if target <= acc:
            return c
    return chunks[-1]


def get_brand_config(spec: dict) -> tuple[str, str]:
    bb = spec.get("brandBadge") or {}
    text = bb.get("text") or DEFAULT_BRAND_TEXT
    logo_path = bb.get("logoPath") or DEFAULT_BRAND_LOGO
    return text, logo_path


def get_rounded_logo(logo_path: str, size: int) -> Image.Image | None:
    key = (logo_path, size)
    if key in _LOGO_CACHE:
        return _LOGO_CACHE[key]
    if not logo_path or not os.path.exists(logo_path):
        return None
    im = Image.open(logo_path).convert("RGBA")
    im = ImageOps.fit(im, (size, size), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    _LOGO_CACHE[key] = out
    return out


def draw_brand_badge(canvas: Image.Image, spec: dict, compact: bool = True) -> int:
    """Draw persistent top-right brand identity badge ('兜导AIGC' + mini circular logo). Returns left x of badge."""
    brand_text, logo_path = get_brand_config(spec)
    if not brand_text:
        return W - 24
    draw = ImageDraw.Draw(canvas, "RGBA")
    if compact:
        logo_sz = 30
        font_sz = 18
        pad_x = 12
        bh = 38
        by0 = 9
        right_margin = 24
    else:
        logo_sz = 36
        font_sz = 20
        pad_x = 14
        bh = 48
        by0 = 22
        right_margin = 28

    f = get_font(font_sz, "semibold")
    tw = int(text_w(draw, brand_text, f))
    bw = pad_x + logo_sz + 9 + tw + pad_x
    bx1 = W - right_margin
    bx0 = bx1 - bw
    by1 = by0 + bh

    draw.rounded_rectangle(
        (bx0, by0, bx1, by1),
        radius=bh // 2,
        fill=(20, 26, 40, 238),
        outline=(*ACCENTS["amber"], 175),
        width=1,
    )

    lx = bx0 + pad_x - 2
    ly = by0 + (bh - logo_sz) // 2
    logo_im = get_rounded_logo(logo_path, logo_sz)
    if logo_im is not None:
        canvas.paste(logo_im, (lx, ly), logo_im)
        draw.ellipse((lx, ly, lx + logo_sz - 1, ly + logo_sz - 1), outline=(*ACCENTS["amber"], 200), width=1)
    else:
        draw.ellipse((lx, ly, lx + logo_sz - 1, ly + logo_sz - 1), fill=ACCENTS["amber"])
        draw.text((lx + 7, ly + 4), brand_text[0], fill=(12, 16, 24), font=get_font(font_sz - 2, "semibold"))

    tx = lx + logo_sz + 9
    ty = by0 + (bh - font_sz) // 2 - 3
    draw.text((tx, ty), brand_text, fill=TEXT_PRI, font=f)
    return bx0


class VideoFrames:
    """Sequential decoder with a one-frame cache. Small monitor loops rewind on demand."""

    def __init__(self, command, size, count):
        self.command = command
        self.size = size
        self.count = max(1, count)
        self.proc = None
        self.index = -1
        self.frame = None

    def __len__(self):
        return self.count

    def close(self):
        if self.proc is not None:
            # A frozen cue can finish while the decoder is blocked writing its next frame.
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait()
            self.proc.stdout.close()
            self.proc = None

    def __del__(self):
        self.close()

    def __getitem__(self, index):
        if index == self.index and self.frame is not None:
            return self.frame
        if self.proc is None or index < self.index:
            self.close()
            self.proc = subprocess.Popen(self.command, stdout=subprocess.PIPE)
            self.index = -1
        stride = self.size[0] * self.size[1] * 3
        while self.index < index:
            data = self.proc.stdout.read(stride)
            if len(data) != stride:
                if self.frame is None:
                    raise RuntimeError("Could not decode the selected video range")
                self.count = self.index + 1
                return self.frame
            self.frame = Image.frombytes("RGB", self.size, data)
            self.index += 1
        return self.frame


class VideoClipCache:
    def __init__(self, letterbox_crop: str | None = "auto"):
        self.letterbox_crop = letterbox_crop
        self._crop_cache: dict[str, str | None] = {}

    def _resolve_crop(self, video_path: str) -> str | None:
        if not self.letterbox_crop or self.letterbox_crop == "none":
            return None
        if self.letterbox_crop != "auto":
            return self.letterbox_crop
        if video_path in self._crop_cache:
            return self._crop_cache[video_path]
        crop_expr = None
        try:
            probe = json.loads(
                subprocess.check_output(
                    [
                        "ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "json", video_path,
                    ],
                    text=True,
                )
            )
            st = (probe.get("streams") or [{}])[0]
            sw, sh = int(st.get("width", 0)), int(st.get("height", 0))
            if sw and sh:
                r = subprocess.run(
                    ["ffmpeg", "-v", "info", "-ss", "2", "-t", "8", "-i", video_path, "-vf", "fps=1,cropdetect=24:2:0", "-f", "null", "-"],
                    capture_output=True,
                    text=True,
                )
                crops = re.findall(r"crop=(\d+:\d+:\d+:\d+)", r.stderr)
                if crops:
                    best = max(crops, key=lambda c: int(c.split(":")[0]) * int(c.split(":")[1]))
                    cw, ch, cx, cy = map(int, best.split(":"))
                    if not (cw >= sw - 8 and ch >= sh - 12) and cw >= sw // 2 and ch >= sh // 2:
                        crop_expr = f"{cw}:{ch}:{cx}:{cy}"
        except Exception:
            crop_expr = None
        self._crop_cache[video_path] = crop_expr
        return crop_expr

    def get_frames(self, video_path, start_s, dur_s, out_w, out_h,
                   crop_letterbox=False, fit_mode="contain"):
        filters = []
        if crop_letterbox:
            crop_expr = self._resolve_crop(video_path)
            if crop_expr:
                filters.append(f"crop={crop_expr}")
        if fit_mode == "cover":
            filters.append(f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}")
        else:
            filters.append(f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:color=#080a0f")
        filters.append(f"fps={FPS}")
        duration = max(0.15, dur_s)
        cmd = ["ffmpeg", "-v", "error", "-threads", "2", "-filter_threads", "2",
               "-ss", f"{max(0.0, start_s):.6f}", "-t", f"{duration:.6f}",
               "-i", video_path, "-an", "-vf", ",".join(filters),
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        return VideoFrames(cmd, (out_w, out_h), round(duration * FPS))


class ImageCache:
    def __init__(self):
        self._raw: dict[str, Image.Image] = {}
        self._sized: dict[tuple[str, int, int, str], Image.Image] = {}

    def get(self, path: str, w: int, h: int, mode: str = "contain", bg=(14, 18, 28)) -> Image.Image:
        key = (path, w, h, mode)
        if key in self._sized:
            return self._sized[key]
        if path not in self._raw:
            self._raw[path] = Image.open(path).convert("RGB")
        im = self._raw[path]
        if mode == "cover":
            res = ImageOps.fit(im, (w, h), method=Image.Resampling.LANCZOS)
        else:
            res = ImageOps.pad(im, (w, h), method=Image.Resampling.LANCZOS, color=bg)
        self._sized[key] = res
        return res


def extract_pcm_f32(video_path: str, start_s: float, dur_s: float) -> list[float]:
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, start_s):.3f}",
        "-t", f"{max(0.05, dur_s):.3f}",
        "-i", video_path,
        "-vn", "-ar", "48000", "-ac", "2", "-f", "f32le", "-",
    ]
    try:
        raw = subprocess.check_output(cmd)
    except Exception:
        return []
    n = len(raw) // 4
    return list(struct.unpack(f"<{n}f", raw[:n * 4]))


def read_wav_f32(wav_path: str) -> list[float]:
    with wave.open(wav_path, "rb") as w:
        assert w.getframerate() == 48000 and w.getnchannels() == 2 and w.getsampwidth() == 2
        raw = w.readframes(w.getnframes())
    ints = struct.unpack(f"<{len(raw)//2}h", raw)
    return [x / 32768.0 for x in ints]


def compute_waveform_bins(video_path: str, start_s: float, dur_s: float, n_bins: int = 92) -> list[float]:
    samples = extract_pcm_f32(video_path, start_s, dur_s)
    if not samples:
        return [0.15] * n_bins
    mono = samples[::2]
    step = max(1, len(mono) // n_bins)
    bins = []
    for i in range(n_bins):
        chunk = mono[i * step:(i + 1) * step]
        if not chunk:
            bins.append(0.05)
        else:
            rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
            bins.append(min(1.0, rms * 3.8))
    return bins


def draw_header(canvas: Image.Image, spec: dict, chapter: str, cur_s: float, total_s: float):
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rectangle((0, 0, W, 56), fill=(13, 17, 26))
    draw.line((0, 56, W, 56), fill=(36, 46, 68), width=1)
    f_code = get_font(18, "semibold")
    f_ch = get_font(22, "semibold")
    f_tc = get_font(18, "medium")

    code = spec["episodeCode"]
    code_w = max(106, int(text_w(draw, code, f_code)) + 28)
    draw.rounded_rectangle((28, 13, 28 + code_w, 43), radius=6, fill=(251, 191, 36, 36), outline=ACCENTS["amber"], width=1)
    draw.text((42, 16), code, fill=ACCENTS["amber"], font=f_code)
    draw.text((28 + code_w + 18, 14), chapter, fill=TEXT_PRI, font=f_ch)

    # Far top-right persistent brand identity badge
    badge_x0 = draw_brand_badge(canvas, spec, compact=True)

    # Progress bar & timecode positioned cleanly to the left of brand badge
    tc = f"{int(cur_s//60):02d}:{int(cur_s%60):02d} / {int(total_s//60):02d}:{int(total_s%60):02d}"
    tc_w = int(text_w(draw, tc, f_tc))
    tc_x = badge_x0 - 20 - tc_w
    bar_w, bar_h = 180, 8
    bar_x = tc_x - 18 - bar_w
    bar_y = 24
    draw.rounded_rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), radius=4, fill=(32, 41, 60))
    fill_w = int(bar_w * min(1.0, max(0.0, cur_s / max(1e-3, total_s))))
    if fill_w > 0:
        draw.rounded_rectangle((bar_x, bar_y, bar_x + fill_w, bar_y + bar_h), radius=4, fill=ACCENTS["amber"])
    draw.text((tc_x, 16), tc, fill=TEXT_SEC, font=f_tc)


def draw_subtitle(canvas: Image.Image, text: str):
    if not text.strip():
        return
    draw = ImageDraw.Draw(canvas, "RGBA")
    f = get_font(31, "medium")
    tw = int(text_w(draw, text, f))
    pad_x, pad_y = 28, 12
    bx0 = (W - tw) // 2 - pad_x
    bx1 = (W + tw) // 2 + pad_x
    by0 = H - 72
    by1 = H - 16
    draw.rounded_rectangle((bx0, by0, bx1, by1), radius=12, fill=(8, 11, 18, 224), outline=(72, 88, 118, 160), width=1)
    draw.text(((W - tw) // 2, by0 + pad_y - 2), text, fill=(250, 252, 255), font=f)


def draw_pill(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, accent: tuple[int, int, int], font_size: int = 18) -> int:
    f = get_font(font_size, "semibold")
    tw = int(text_w(draw, label, f))
    w = tw + 24
    h = font_size + 14
    draw.rounded_rectangle((x, y, x + w, y + h), radius=7, fill=(*accent, 34), outline=(*accent, 210), width=1)
    draw.text((x + 12, y + 5), label, fill=accent, font=f)
    return x + w


def render_title_overview(seg: dict, cue_idx: int, local_t: float, cur_s: float, total_s: float, spec: dict, imgs: ImageCache) -> Image.Image:
    bg_key = seg.get("bgAssetKey")
    bg_path = spec["assets"].get(bg_key) if bg_key else None
    if not bg_path:
        for k, p in spec["assets"].items():
            if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and os.path.exists(p):
                bg_path = p
                break
    if bg_path and os.path.exists(bg_path):
        bg = imgs.get(bg_path, W, H, mode="cover").filter(ImageFilter.GaussianBlur(radius=4))
        bg = ImageEnhance.Brightness(bg).enhance(0.32)
        canvas = bg.copy()
    else:
        canvas = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    for gx in range(120, W, 120):
        draw.line((gx, 0, gx, H), fill=(255, 255, 255, 10), width=1)
    for gy in range(120, H, 120):
        draw.line((0, gy, W, gy), fill=(255, 255, 255, 10), width=1)
    draw_header(canvas, spec, seg["chapterLabel"], cur_s, total_s)

    draw_pill(draw, 110, 126, seg.get("badge", "FILM STUDY LAB"), ACCENTS["amber"], 22)
    draw.text((108, 184), seg["headline"], fill=TEXT_PRI, font=get_font(74, "semibold"))
    draw.text((112, 286), seg["subheadline"], fill=TEXT_SEC, font=get_font(29, "medium"))
    draw.line((112, 348, 1180, 348), fill=(*ACCENTS["amber"], 170), width=2)

    metrics = seg.get("metrics", [])
    if metrics:
        n_m = len(metrics)
        gap = 34
        card_w = (W - 224 - (n_m - 1) * gap) // n_m
        card_h = 196
        start_x, start_y = 112, 386
        for idx, m in enumerate(metrics):
            x0 = start_x + idx * (card_w + gap)
            acc = ACCENTS.get(m.get("accent", "amber"), ACCENTS["amber"])
            draw.rounded_rectangle((x0, start_y, x0 + card_w, start_y + card_h), radius=16, fill=(16, 22, 34, 222), outline=(52, 65, 92, 200), width=1)
            draw.rounded_rectangle((x0 + 24, start_y + 18, x0 + 92, start_y + 24), radius=3, fill=acc)
            draw.text((x0 + 28, start_y + 40), m["value"], fill=acc, font=get_font(64, "semibold"))
            draw.text((x0 + 28, start_y + 132), m["label"], fill=TEXT_SEC, font=get_font(23, "medium"))

    fn = seg.get("footnote", "")
    next_y = 636
    if fn:
        f_fn = get_font(23, "regular")
        fn_lines = wrap_text(draw, fn, f_fn, W - 380)
        fn_h = max(76, 36 + len(fn_lines) * 32)
        draw.rounded_rectangle((112, next_y, W - 112, next_y + fn_h), radius=14, fill=(22, 30, 46, 215), outline=(*ACCENTS["cyan"], 145), width=1)
        draw_pill(draw, 136, next_y + (fn_h - 32) // 2, "工程发现", ACCENTS["cyan"], 18)
        text_y = next_y + (fn_h - len(fn_lines) * 30) // 2 - 2
        draw_wrapped(draw, 256, text_y, fn, f_fn, TEXT_PRI, W - 380, line_gap=8, max_lines=3)
        next_y += fn_h + 22

    disclaimer = seg.get("disclaimer")
    if disclaimer is None and seg.get("showDisclaimer", True):
        disclaimer = DEFAULT_DISCLAIMER
    if disclaimer:
        f_dc = get_font(21, "regular")
        dc_lines = wrap_text(draw, disclaimer, f_dc, W - 420)
        dc_h = max(72, 34 + len(dc_lines) * 30)
        draw.rounded_rectangle((112, next_y, W - 112, next_y + dc_h), radius=12, fill=(14, 19, 30, 225), outline=(*ACCENTS["amber"], 145), width=1)
        draw_pill(draw, 136, next_y + (dc_h - 31) // 2, "公开信息声明", ACCENTS["amber"], 17)
        dc_y = next_y + (dc_h - len(dc_lines) * 28) // 2 - 2
        draw_wrapped(draw, 294, dc_y, disclaimer, f_dc, TEXT_SEC, W - 420, line_gap=7, max_lines=2)

    return canvas


def render_cinema_watch(
    seg: dict,
    cue: dict,
    local_t: float,
    cur_s: float,
    total_s: float,
    spec: dict,
    frame_img: Image.Image,
) -> Image.Image:
    canvas = frame_img.copy()
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rectangle((0, 0, W, 92), fill=(8, 10, 15, 255))
    draw.line((0, 92, W, 92), fill=(48, 58, 80, 180), width=1)

    prog_w = int(W * min(1.0, max(0.0, cur_s / max(1e-3, total_s))))
    draw.rectangle((0, 0, prog_w, 4), fill=ACCENTS["amber"])

    badge_x0 = draw_brand_badge(canvas, spec, compact=False)

    vid_t = cue.get("videoStart", 0.0) + local_t * cue.get("videoSpeed", 1.0)
    active_ann = None
    for ann in seg.get("liveAnnotations", []):
        if ann["from"] <= vid_t <= ann["to"]:
            active_ann = ann
            break

    if active_ann and cue.get("pureWatchDuration"):
        acc = ACCENTS.get(active_ann.get("color", "amber"), ACCENTS["amber"])
        x_next = draw_pill(draw, 32, 26, f"透视标注 · {vid_t:04.1f}s", acc, 20)
        avail = badge_x0 - (x_next + 20) - 18
        lf = get_font(23, "semibold")
        if text_w(draw, active_ann["badge"], lf) > avail:
            lf = get_font(20, "semibold")
        draw.text((x_next + 18, 29), active_ann["badge"], fill=TEXT_PRI, font=lf)
    else:
        x_next = draw_pill(draw, 32, 26, seg["chapterLabel"], ACCENTS["amber"], 19)
        q = seg.get("questionBanner", "")
        if q:
            avail = badge_x0 - (x_next + 20) - 18
            lf = get_font(20, "medium")
            if text_w(draw, q, lf) > avail:
                lf = get_font(18, "medium")
            draw.text((x_next + 18, 31), q, fill=TEXT_SEC, font=lf)

    return canvas


def render_split_prompt(
    seg: dict,
    cue: dict,
    cur_s: float,
    total_s: float,
    spec: dict,
    frame_img: Image.Image,
    imgs: ImageCache,
) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_header(canvas, spec, seg["chapterLabel"], cur_s, total_s)

    vx, vy, vw, vh = 32, 76, 1016, 436
    draw.rounded_rectangle((vx - 2, vy - 2, vx + vw + 2, vy + vh + 2), radius=14, fill=(24, 30, 44), outline=(58, 72, 102), width=2)
    canvas.paste(frame_img, (vx, vy))
    sb = cue.get("shotBadge")
    if sb:
        draw_pill(draw, vx + 16, vy + 14, sb, ACCENTS["amber"], 18)

    my = vy + vh + 18
    draw.rounded_rectangle((vx, my, vx + vw, my + 50), radius=10, fill=PANEL_BG, outline=BORDER_SUBTLE, width=1)
    draw_pill(draw, vx + 10, my + 9, "节点参数", ACCENTS["cyan"], 16)
    draw.text((vx + 114, my + 12), seg.get("modelPill", ""), fill=TEXT_PRI, font=get_font(21, "medium"))

    ry = my + 66
    rh = H - ry - 92
    draw.rounded_rectangle((vx, ry, vx + vw, ry + rh), radius=14, fill=PANEL_BG, outline=BORDER_SUBTLE, width=1)
    draw.text((vx + 18, ry + 12), "当前节点连线参考图（画布实图）", fill=TEXT_SEC, font=get_font(19, "semibold"))
    thumbs = seg.get("refThumbs", [])
    if thumbs:
        n = len(thumbs)
        cols = min(n, 4 if n <= 4 else 6)
        gap = 12
        tw = (vw - 36 - (cols - 1) * gap) // cols
        th = rh - 82
        for idx, t in enumerate(thumbs[:cols]):
            tx = vx + 18 + idx * (tw + gap)
            ty = ry + 46
            p = spec["assets"].get(t["assetKey"], "")
            if p and os.path.exists(p):
                im = imgs.get(p, tw, th, mode="contain", bg=(12, 16, 24))
                canvas.paste(im, (tx, ty))
                draw.rectangle((tx, ty, tx + tw, ty + th), outline=(56, 68, 94), width=1)
            lbl = t.get("tag", "")
            lw = text_w(draw, lbl, get_font(17, "medium"))
            draw.text((tx + max(0, (tw - lw) // 2), ty + th + 6), lbl, fill=TEXT_SEC, font=get_font(17, "medium"))

    px, py, pw, ph = 1072, 76, 816, H - 76 - 92
    draw.rounded_rectangle((px, py, px + pw, py + ph), radius=14, fill=PANEL_BG, outline=BORDER_SUBTLE, width=1)
    draw.rectangle((px + 1, py + 1, px + pw - 1, py + 52), fill=PANEL_ALT)
    draw.line((px, py + 52, px + pw, py + 52), fill=BORDER_SUBTLE, width=1)
    draw.text((px + 20, py + 13), seg.get("promptTitle", "分镜提示词解剖"), fill=TEXT_PRI, font=get_font(22, "semibold"))

    active_id = cue.get("highlightBlock")
    blocks = seg.get("promptBlocks", [])
    cur_y = py + 66
    avail_h = ph - 80
    block_gap = 12
    f_body = get_font(20, "regular")
    f_tag = get_font(18, "semibold")

    for blk in blocks:
        is_act = (active_id is None) or (blk["id"] == active_id)
        acc = ACCENTS.get(blk.get("color", "blue"), ACCENTS["blue"])
        wrapped = wrap_text(draw, blk["text"], f_body, pw - 58)
        body_h = len(wrapped) * 28 + 12
        bh = min(body_h + 44, max(120, avail_h // max(1, len(blocks)) + 48))
        if cur_y + bh > py + ph - 10:
            bh = max(84, py + ph - 10 - cur_y)

        bg_fill = (24, 33, 52, 255) if is_act else (14, 18, 28, 255)
        out_col = (*acc, 230) if is_act else (38, 46, 66, 180)
        draw.rounded_rectangle((px + 14, cur_y, px + pw - 14, cur_y + bh), radius=10, fill=bg_fill, outline=out_col, width=2 if is_act else 1)
        bar_col = acc if is_act else (55, 65, 85)
        draw.rounded_rectangle((px + 14, cur_y, px + 21, cur_y + bh), radius=3, fill=bar_col)

        tag_col = acc if is_act else TEXT_DIM
        draw.text((px + 34, cur_y + 10), blk["tag"], fill=tag_col, font=f_tag)
        txt_col = TEXT_PRI if is_act else (106, 118, 140)
        max_ln = max(2, (bh - 42) // 27)
        draw_wrapped(draw, px + 34, cur_y + 39, blk["text"], f_body, txt_col, pw - 60, line_gap=7, max_lines=max_ln)
        cur_y += bh + block_gap

    return canvas


def render_asset_board(
    seg: dict,
    cue: dict,
    cur_s: float,
    total_s: float,
    spec: dict,
    frame_img: Image.Image,
    imgs: ImageCache,
) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_header(canvas, spec, seg["chapterLabel"], cur_s, total_s)

    lx, ly, lw = 32, 76, 680
    vh = 294
    draw.rounded_rectangle((lx - 2, ly - 2, lx + lw + 2, ly + vh + 2), radius=12, fill=PANEL_ALT, outline=BORDER_SUBTLE, width=2)
    canvas.paste(frame_img, (lx, ly))
    draw_pill(draw, lx + 14, ly + 12, "成片实景对照", ACCENTS["amber"], 17)

    focus_id = cue.get("focusCard")
    cards = seg.get("cards", [])
    active_card = next((c for c in cards if c["id"] == focus_id), cards[0] if cards else None)

    dy = ly + vh + 22
    dh = H - dy - 92
    draw.rounded_rectangle((lx, dy, lx + lw, dy + dh), radius=14, fill=PANEL_BG, outline=(*ACCENTS["amber"], 170), width=2)
    if active_card:
        draw_pill(draw, lx + 22, dy + 22, "当前拆解资产组", ACCENTS["amber"], 18)
        cy = draw_wrapped(draw, lx + 22, dy + 72, active_card["title"], get_font(28, "semibold"), TEXT_PRI, lw - 44, line_gap=10)
        draw.line((lx + 22, cy + 12, lx + lw - 22, cy + 12), fill=BORDER_SUBTLE, width=1)
        draw.text((lx + 22, cy + 28), "核心分工（它在锁什么）", fill=ACCENTS["cyan"], font=get_font(20, "semibold"))
        cy2 = draw_wrapped(draw, lx + 22, cy + 62, active_card["role"], get_font(23, "medium"), TEXT_PRI, lw - 44, line_gap=10)
        draw.text((lx + 22, cy2 + 24), "实战细节与避坑", fill=ACCENTS["emerald"], font=get_font(20, "semibold"))
        draw_wrapped(draw, lx + 22, cy2 + 58, active_card["detail"], get_font(22, "regular"), TEXT_SEC, lw - 44, line_gap=10)

    gx, gy, gw, gh = 738, 76, 1150, H - 76 - 92
    gap = 18
    cw = (gw - gap) // 2
    ch = (gh - gap) // 2
    for idx, card in enumerate(cards[:4]):
        r, c = divmod(idx, 2)
        x0 = gx + c * (cw + gap)
        y0 = gy + r * (ch + gap)
        is_act = (card["id"] == focus_id)
        outline = (*ACCENTS["amber"], 240) if is_act else BORDER_SUBTLE
        bg = (22, 30, 48) if is_act else (14, 18, 28)
        draw.rounded_rectangle((x0, y0, x0 + cw, y0 + ch), radius=14, fill=bg, outline=outline, width=3 if is_act else 1)

        img_y, img_h = y0 + 54, ch - 118
        p1 = spec["assets"].get(card["assetKey"], "")
        p2 = spec["assets"].get(card.get("secondAssetKey", ""), "")
        if p1 and p2 and os.path.exists(p1) and os.path.exists(p2):
            iw = (cw - 36) // 2
            im1 = imgs.get(p1, iw, img_h, mode="contain", bg=(10, 13, 20))
            im2 = imgs.get(p2, iw, img_h, mode="contain", bg=(10, 13, 20))
            if not is_act:
                im1 = ImageEnhance.Brightness(im1).enhance(0.55)
                im2 = ImageEnhance.Brightness(im2).enhance(0.55)
            canvas.paste(im1, (x0 + 14, img_y))
            canvas.paste(im2, (x0 + 22 + iw, img_y))
        elif p1 and os.path.exists(p1):
            im1 = imgs.get(p1, cw - 28, img_h, mode="contain", bg=(10, 13, 20))
            if not is_act:
                im1 = ImageEnhance.Brightness(im1).enhance(0.55)
            canvas.paste(im1, (x0 + 14, img_y))

        title_col = ACCENTS["amber"] if is_act else TEXT_DIM
        draw.text((x0 + 16, y0 + 14), f"0{idx+1} · {card['title']}", fill=title_col, font=get_font(19, "semibold"))
        draw_wrapped(draw, x0 + 16, y0 + ch - 54, card["role"], get_font(18, "regular"), TEXT_SEC if is_act else TEXT_DIM, cw - 32, line_gap=4, max_lines=2)

    return canvas


def render_ab_compare(
    seg: dict,
    cue: dict,
    local_t: float,
    cur_s: float,
    total_s: float,
    spec: dict,
    top_frame: Image.Image,
    bot_frame: Image.Image,
    imgs: ImageCache,
) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_header(canvas, spec, seg["chapterLabel"], cur_s, total_s)

    vx, vw = 32, 968
    hdr_h = 44
    mon_h = 408
    top_y = 76
    bot_y = top_y + hdr_h + mon_h + 14

    for y0, frame, lbl, status, acc_name, t0 in [
        (top_y, top_frame, seg["topLabel"], seg.get("topStatus", "TAKE A"), "rose", cue.get("topStart", 0.0)),
        (bot_y, bot_frame, seg["bottomLabel"], seg.get("bottomStatus", "TAKE B"), "emerald", cue.get("bottomStart", 0.0)),
    ]:
        acc = ACCENTS[acc_name]
        draw.rounded_rectangle((vx, y0, vx + vw, y0 + hdr_h + mon_h), radius=12, fill=PANEL_BG, outline=(*acc, 180), width=2)
        draw.rectangle((vx + 2, y0 + 2, vx + vw - 2, y0 + hdr_h), fill=PANEL_ALT)
        x_end = draw_pill(draw, vx + 12, y0 + 7, status, acc, 16)
        avail_lw = vx + vw - (x_end + 12) - 12
        lf = get_font(18, "semibold")
        if text_w(draw, lbl, lf) > avail_lw:
            lf = get_font(16, "semibold")
        draw.text((x_end + 12, y0 + 12), lbl, fill=TEXT_PRI, font=lf)
        canvas.paste(frame, (vx + 4, y0 + hdr_h))
        tc_txt = f"{t0 + local_t:04.1f}s"
        draw.rounded_rectangle((vx + vw - 96, y0 + hdr_h + 12, vx + vw - 14, y0 + hdr_h + 42), radius=6, fill=(8, 11, 18, 215))
        draw.text((vx + vw - 84, y0 + hdr_h + 15), tc_txt, fill=acc, font=get_font(18, "semibold"))

    rx, ry, rw, rh = 1024, 76, 864, H - 76 - 92
    draw.rounded_rectangle((rx, ry, rx + rw, ry + rh), radius=14, fill=PANEL_BG, outline=BORDER_SUBTLE, width=1)
    draw.rectangle((rx + 1, ry + 1, rx + rw - 1, ry + 56), fill=PANEL_ALT)
    draw.text((rx + 22, ry + 14), seg.get("sideTitle", "对照拆解"), fill=ACCENTS["amber"], font=get_font(24, "semibold"))

    cy = ry + 72
    for b in seg.get("sideBullets", []):
        draw.rounded_rectangle((rx + 22, cy + 4, rx + 27, cy + 28), radius=2, fill=ACCENTS["cyan"])
        draw.text((rx + 38, cy + 2), b["head"], fill=ACCENTS["cyan"], font=get_font(22, "semibold"))
        cy = draw_wrapped(draw, rx + 38, cy + 36, b["body"], get_font(21, "regular"), TEXT_PRI, rw - 68, line_gap=7) + 18

    et = seg.get("extraThumb")
    if et:
        p = spec["assets"].get(et["assetKey"], "")
        if p and os.path.exists(p):
            eh = max(140, ry + rh - cy - 52)
            ew = rw - 44
            im = imgs.get(p, ew, eh, mode="contain", bg=(10, 13, 20))
            canvas.paste(im, (rx + 22, cy + 4))
            draw.rectangle((rx + 22, cy + 4, rx + 22 + ew, cy + 4 + eh), outline=ACCENTS["amber"], width=2)
            draw.text((rx + 22, cy + eh + 12), et.get("caption", ""), fill=ACCENTS["amber"], font=get_font(18, "medium"))

    return canvas


def render_audio_lab(
    seg: dict,
    cue: dict,
    local_t: float,
    cue_dur: float,
    cur_s: float,
    total_s: float,
    spec: dict,
    frame_img: Image.Image,
    raw_wave: list[float],
    final_wave: list[float],
) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_header(canvas, spec, seg["chapterLabel"], cur_s, total_s)

    vx, vy, vw, vh = 32, 76, 1100, 472
    draw.rounded_rectangle((vx - 2, vy - 2, vx + vw + 2, vy + vh + 2), radius=12, fill=PANEL_ALT, outline=BORDER_SUBTLE, width=2)
    canvas.paste(frame_img, (vx, vy))

    active_tr = cue.get("activeTrack", "raw")
    is_live_play = bool(cue.get("pureWatchDuration"))
    if is_live_play:
        raw_lbl = seg.get("rawOnAirLabel", "ON AIR · 正在播放模型直出干声（零配乐）")
        fin_lbl = seg.get("finalOnAirLabel", "ON AIR · 正在播放终剪成片混音")
        lbl = cue.get("onAirLabel") or (raw_lbl if active_tr == "raw" else fin_lbl)
        acc = ACCENTS["cyan"] if active_tr == "raw" else ACCENTS["amber"]
        draw_pill(draw, vx + 16, vy + 14, lbl, acc, 20)

    wy = vy + vh + 20
    wh = H - wy - 92
    draw.rounded_rectangle((vx, wy, vx + vw, wy + wh), radius=14, fill=PANEL_BG, outline=BORDER_SUBTLE, width=1)
    play_frac = min(1.0, max(0.0, local_t / max(0.1, cue_dur))) if is_live_play else -1.0

    tracks = [
        ("raw", seg.get("rawTrackTitle", "轨道 A · 画布节点原生直出干声（纯环境声与台词 · 0 配乐）"), raw_wave, ACCENTS["cyan"]),
        ("final_shift", seg.get("finalTrackTitle", "轨道 B · 终剪成片混音（后期台词修补 + 配乐声场换挡）"), final_wave, ACCENTS["amber"]),
    ]
    row_h = (wh - 36) // 2
    for idx, (tid, title, bins, acc) in enumerate(tracks):
        ty0 = wy + 14 + idx * (row_h + 8)
        is_sel = (active_tr == tid) or (active_tr == "dub" and tid == "final_shift")
        draw.rounded_rectangle((vx + 16, ty0, vx + vw - 16, ty0 + row_h), radius=10, fill=(22, 30, 46) if is_sel else (13, 17, 26), outline=(*acc, 220) if is_sel else (38, 48, 68), width=2 if is_sel else 1)
        draw.text((vx + 30, ty0 + 10), title, fill=acc if is_sel else TEXT_DIM, font=get_font(18, "semibold"))
        bx0, bx1 = vx + 30, vx + vw - 30
        mid_y = ty0 + 44 + (row_h - 54) // 2
        max_amp = (row_h - 60) // 2
        n_b = len(bins)
        bw = max(4, (bx1 - bx0) // n_b - 3)
        for bi, val in enumerate(bins):
            bx = bx0 + int(bi * (bx1 - bx0) / n_b)
            bh = max(4, int(val * max_amp))
            passed = (is_sel and play_frac >= 0 and (bi / n_b) <= play_frac)
            col = acc if passed else ((*acc, 165) if is_sel else (60, 72, 95))
            draw.rounded_rectangle((bx, mid_y - bh, bx + bw, mid_y + bh), radius=2, fill=col)
        if is_sel and play_frac >= 0:
            px_cur = bx0 + int(play_frac * (bx1 - bx0))
            draw.line((px_cur, ty0 + 40, px_cur, ty0 + row_h - 10), fill=(255, 255, 255), width=2)

    rx, ry, rw, rh = 1158, 76, 730, H - 76 - 92
    draw.rounded_rectangle((rx, ry, rx + rw, ry + rh), radius=14, fill=PANEL_BG, outline=BORDER_SUBTLE, width=1)
    draw.rectangle((rx + 1, ry + 1, rx + rw - 1, ry + 56), fill=PANEL_ALT)
    draw.text((rx + 22, ry + 14), seg.get("notesTitle", "声音与配乐法医拆解"), fill=ACCENTS["amber"], font=get_font(24, "semibold"))

    hl_note = cue.get("highlightNote")
    notes = seg.get("notes", [])
    bh = min(250, (rh - 90 - max(0, len(notes) - 1) * 16) // max(1, len(notes)))
    cy = ry + 76
    for note in notes:
        is_act = (note["id"] == hl_note)
        acc = ACCENTS["amber"] if is_act else TEXT_DIM
        draw.rounded_rectangle((rx + 18, cy, rx + rw - 18, cy + bh), radius=12, fill=(24, 33, 52) if is_act else (14, 18, 28), outline=(*ACCENTS["amber"], 210) if is_act else (38, 48, 68), width=2 if is_act else 1)
        draw.text((rx + 36, cy + 18), note["tag"], fill=acc, font=get_font(21, "semibold"))
        draw_wrapped(draw, rx + 36, cy + 56, note["body"], get_font(21, "regular"), TEXT_PRI if is_act else (110, 122, 144), rw - 72, line_gap=10)
        cy += bh + 16

    return canvas


def render_takeaway_card(seg: dict, local_t: float, cue_dur: float, cur_s: float, total_s: float, spec: dict) -> Image.Image:
    canvas = Image.new("RGB", (W, H), BG_DARK)
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw_header(canvas, spec, seg["chapterLabel"], cur_s, total_s)

    draw.text((96, 86), seg["headline"], fill=TEXT_PRI, font=get_font(44, "semibold"))
    draw.text((98, 146), seg.get("subheadline", ""), fill=TEXT_SEC, font=get_font(23, "regular"))

    rules = seg.get("rules", [])
    n_r = max(1, len(rules))
    frac = local_t / max(0.1, cue_dur)
    step = 0.88 / n_r
    active_idx = min(n_r - 1, int(frac / max(0.01, step)))
    y = 204
    rh = min(148, (H - 296) // n_r)
    for idx, r in enumerate(rules):
        is_act = (idx == active_idx)
        acc = ACCENTS["amber"] if is_act else ACCENTS["cyan"]
        draw.rounded_rectangle((96, y, W - 96, y + rh - 14), radius=14, fill=(24, 33, 52) if is_act else PANEL_BG, outline=(*acc, 230) if is_act else BORDER_SUBTLE, width=2 if is_act else 1)
        draw.rounded_rectangle((116, y + 22, 184, y + 90), radius=10, fill=(*acc, 36), outline=acc, width=2)
        draw.text((129, y + 34), r["num"], fill=acc, font=get_font(34, "semibold"))
        draw.text((210, y + 20), r["title"], fill=TEXT_PRI, font=get_font(28, "semibold"))
        draw.text((210, y + 64), r["desc"], fill=TEXT_SEC, font=get_font(22, "regular"))
        y += rh

    return canvas


def validate_script(spec: dict) -> list[str]:
    """Lint a study-script JSON before burning TTS or render time."""
    errs: list[str] = []
    if not spec.get("episodeCode"):
        errs.append("Missing top-level 'episodeCode'")
    bb = spec.get("brandBadge")
    if bb is not None and not (bb.get("text") or "").strip():
        errs.append("'brandBadge.text' must not be empty (keep persistent top-right brand identity)")
    assets = spec.get("assets") or {}
    for k, p in assets.items():
        if not os.path.exists(p):
            errs.append(f"Asset '{k}' file not found: {p}")

    def check_asset_ref(ref: str | None, ctx: str):
        if ref and ref not in assets:
            errs.append(f"{ctx}: unknown asset key '{ref}' (not declared in top-level 'assets')")

    raw_node_pat = re.compile(r"\b[vitg]-[A-Za-z0-9]{8,}\b")
    for s_i, seg in enumerate(spec.get("segments", []), 1):
        sid = seg.get("id") or f"#{s_i}"
        layout = seg.get("layout")
        if layout not in VALID_LAYOUTS:
            errs.append(f"Segment {sid} invalid layout: {layout}")
            continue
        if layout == "title_overview":
            check_asset_ref(seg.get("bgAssetKey"), f"Segment {sid}.bgAssetKey")
            for r_i, rc in enumerate(seg.get("reelClips") or [], 1):
                check_asset_ref(rc.get("videoKey"), f"Segment {sid}.reelClips[{r_i}].videoKey")
        elif layout in ("cinema_watch", "split_prompt", "asset_board"):
            if not seg.get("videoKey"):
                errs.append(f"Segment {sid} ({layout}) missing required 'videoKey'")
            check_asset_ref(seg.get("videoKey"), f"Segment {sid}.videoKey")
        elif layout == "ab_compare":
            for fk in ("topVideoKey", "bottomVideoKey"):
                if not seg.get(fk):
                    errs.append(f"Segment {sid} (ab_compare) missing required '{fk}'")
                check_asset_ref(seg.get(fk), f"Segment {sid}.{fk}")
            if seg.get("extraThumb"):
                check_asset_ref(seg["extraThumb"].get("assetKey"), f"Segment {sid}.extraThumb.assetKey")
        elif layout == "audio_lab":
            for fk in ("rawVideoKey", "finalVideoKey"):
                if not seg.get(fk):
                    errs.append(f"Segment {sid} (audio_lab) missing required '{fk}'")
                check_asset_ref(seg.get(fk), f"Segment {sid}.{fk}")
        elif layout == "takeaway_card":
            if not seg.get("rules"):
                errs.append(f"Segment {sid} (takeaway_card) missing non-empty 'rules'")

        for t_i, th in enumerate(seg.get("refThumbs") or [], 1):
            check_asset_ref(th.get("assetKey"), f"Segment {sid}.refThumbs[{t_i}]")
        for c_i, card in enumerate(seg.get("cards") or [], 1):
            check_asset_ref(card.get("assetKey"), f"Segment {sid}.cards[{c_i}].assetKey")
            check_asset_ref(card.get("secondAssetKey"), f"Segment {sid}.cards[{c_i}].secondAssetKey")

        # Zero-skip coverage guard for asset_board cards & split_prompt blocks (v4)
        if layout == "asset_board" and seg.get("cards"):
            covered_cards = {c.get("focusCard") for c in seg.get("cues", []) if c.get("focusCard")}
            if covered_cards:
                missing_cards = [c.get("id") for c in seg["cards"] if c.get("id") and c["id"] not in covered_cards]
                if missing_cards:
                    errs.append(f"Segment {sid} (asset_board) has un-narrated cards: {missing_cards} (every card must be focused & explained)")
        if layout == "split_prompt" and seg.get("promptBlocks"):
            covered_blks = {c.get("highlightBlock") for c in seg.get("cues", []) if c.get("highlightBlock")}
            if covered_blks:
                missing_blks = [b.get("id") for b in seg["promptBlocks"] if b.get("id") and b["id"] not in covered_blks]
                if missing_blks:
                    errs.append(f"Segment {sid} (split_prompt) has un-narrated promptBlocks: {missing_blks} (every block must be highlighted & explained)")

        for c_i, cue in enumerate(seg.get("cues", []), 1):
            check_asset_ref(cue.get("videoKey"), f"Segment {sid} cue #{c_i}.videoKey")
            narr = (cue.get("narration") or "").strip()
            if cue.get("pureWatchDuration"):
                if narr:
                    errs.append(f"Segment {sid} cue #{c_i}: pureWatchDuration cue should have empty narration")
                if not cue.get("hideSubtitles"):
                    errs.append(f"Segment {sid} cue #{c_i}: pureWatchDuration cue must set 'hideSubtitles: true'")
            if narr:
                m = raw_node_pat.search(narr)
                if m:
                    errs.append(f"Segment {sid} cue #{c_i}: narration contains raw node ID '{m.group(0)}' (use natural Chinese label in spoken narration)")
                non_bmp = [ch for ch in narr if ord(ch) > 0xFFFF]
                if non_bmp:
                    errs.append(f"Segment {sid} cue #{c_i}: narration contains non-BMP emoji {non_bmp[:3]}")
    return errs


def build_timeline(spec: dict, manifest: dict) -> tuple[list[dict], float]:
    timeline = []
    t = 0.0
    for s_idx, seg in enumerate(spec["segments"]):
        for c_idx, cue in enumerate(seg.get("cues", [])):
            lid = f"S{s_idx+1:02d}_C{c_idx+1:02d}"
            narr = (cue.get("narration") or "").strip()
            pause = float(cue.get("pauseAfter", 0.3))
            if narr:
                line_info = manifest["lines"][lid]
                speech_dur = float(line_info["duration"])
                dur = speech_dur + pause
                wav_path = line_info["path"]
            else:
                speech_dur = 0.0
                dur = float(cue.get("pureWatchDuration", 3.0)) + pause
                wav_path = None
            n_frames = max(1, int(round(dur * FPS)))
            real_dur = n_frames / FPS
            timeline.append({
                "segIndex": s_idx,
                "cueIndex": c_idx,
                "lineId": lid,
                "seg": seg,
                "cue": cue,
                "startSec": t,
                "endSec": t + real_dur,
                "duration": real_dur,
                "speechDur": speech_dur,
                "nFrames": n_frames,
                "wavPath": wav_path,
                "chunks": split_subtitle_chunks(narr),
            })
            t += real_dur
    return timeline, t


def mix_audio(timeline: list[dict], total_sec: float, spec: dict, out_wav: Path):
    """Build the master one cue at a time, with exact frame-aligned PCM lengths."""
    rate = 48000
    bgm = spec.get("bgmPath")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as master:
        master.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        for item in timeline:
            cue, seg = item["cue"], item["seg"]
            duration = item["nFrames"] / FPS
            length = int(round(rate * duration))
            cmd = ["ffmpeg", "-v", "error", "-filter_complex_threads", "1"]
            filters = []
            def track(options, path, gain, play_sec, fade_sec):
                i = len(filters)
                cmd.extend([*options, "-i", path])
                filters.append(f"[{i}:a]aresample={rate},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                               f"atrim=duration={play_sec:.8f},asetpts=PTS-STARTPTS,volume={gain},"
                               f"afade=t=in:d={fade_sec},afade=t=out:st={max(0, play_sec-fade_sec):.8f}:d={fade_sec}[t{i}]")
            if bgm and os.path.isfile(bgm) and not cue.get("pureWatchDuration") and seg["layout"] != "audio_lab":
                track(["-stream_loop", "-1", "-ss", str(item["startSec"]), "-t", str(duration)], bgm, .055, duration, .12)
            key = cue.get("videoKey") or seg.get("videoKey")
            gain = float(cue.get("sourceAudioGain", 0))
            if gain > 0 and key:
                # Keep incidental sound within the selected monitor excerpt.
                play = min(duration, float(cue.get("pureWatchDuration") or duration))
                if not cue.get("pureWatchDuration") and "videoEnd" in cue:
                    play = min(play, cue["videoEnd"] - cue.get("videoStart", 0))
                if play > 0:
                    track(["-ss", str(cue.get("videoStart", 0)), "-t", str(play)], spec["assets"][key], gain, play, .012)
            if item["wavPath"]:
                track([], item["wavPath"], 1.0, item["speechDur"], .015)
            if not filters:
                master.writeframesraw(bytes(length * 4))
                continue
            mix = "".join(f"[t{i}]" for i in range(len(filters)))
            filters.append(f"{mix}amix=inputs={len(filters)}:normalize=0,apad,atrim=end_sample={length},"
                           "alimiter=limit=0.84:level=disabled:latency=1,apad,"
                           f"atrim=end_sample={length}[out]")
            pcm = subprocess.check_output([*cmd, "-filter_complex", ";".join(filters), "-map", "[out]",
                                           "-ar", str(rate), "-ac", "2", "-f", "s16le", "-"])
            if len(pcm) != length * 4:
                raise ValueError(f"Incorrect audio length for {item['lineId']}")
            master.writeframesraw(pcm)
    print(f"[AUDIO] Mixed {total_sec:.2f}s stereo master -> {out_wav}", flush=True)


def draw_v3_subtitle(canvas: Image.Image, text: str):
    """Frameless 40px editorial cinema subtitle with soft bottom vignette fade."""
    if not text.strip():
        return
    draw = ImageDraw.Draw(canvas, "RGBA")
    # Soft cinema bottom gradient strip
    grad_h = 104
    y_start = H - grad_h
    for dy in range(0, grad_h, 2):
        alpha = int(242 * ((dy / grad_h) ** 1.45))
        draw.rectangle((0, y_start + dy, W, y_start + dy + 2), fill=(6, 13, 28, alpha))
    f = get_font(40, "medium")
    tw = int(text_w(draw, text, f))
    if tw > W - 120:
        f = get_font(34, "medium")
        tw = int(text_w(draw, text, f))
    tx = (W - tw) // 2
    ty = H - 70
    # Crisp shadow + ivory bone white text
    draw.text((tx, ty + 2), text, fill=(0, 0, 0, 235), font=f)
    draw.text((tx + 1, ty + 1), text, fill=(0, 0, 0, 190), font=f)
    draw.text((tx, ty), text, fill=(250, 243, 227, 255), font=f)


def draw_v3_reticles(canvas: Image.Image, rect: tuple[int, int, int, int], badge: str = "", badge_color: str = "gold"):
    """Draw delicate viewfinder corner reticles and optional dark-glass badge over a pasted video slot."""
    x, y, w, h = rect
    d = ImageDraw.Draw(canvas, "RGBA")
    c = (255, 255, 255, 76)
    L = 14
    pad = 10
    # TL, TR, BL, BR
    d.line((x + pad, y + pad, x + pad + L, y + pad), fill=c, width=2)
    d.line((x + pad, y + pad, x + pad, y + pad + L), fill=c, width=2)
    d.line((x + w - pad - L, y + pad, x + w - pad, y + pad), fill=c, width=2)
    d.line((x + w - pad, y + pad, x + w - pad, y + pad + L), fill=c, width=2)
    d.line((x + pad, y + h - pad, x + pad + L, y + h - pad), fill=c, width=2)
    d.line((x + pad, y + h - pad - L, x + pad, y + h - pad), fill=c, width=2)
    d.line((x + w - pad - L, y + h - pad, x + w - pad, y + h - pad), fill=c, width=2)
    d.line((x + w - pad, y + h - pad - L, x + w - pad, y + h - pad), fill=c, width=2)
    if badge:
        col = (110, 164, 255) if badge_color == "cyan" else (255, 225, 161)
        dot_col = (110, 164, 255) if badge_color == "cyan" else (242, 186, 84)
        f = get_font(17, "semibold")
        tw = int(text_w(d, badge, f))
        bx0, by0 = x + 16, y + 14
        bw, bh = tw + 42, 34
        d.rounded_rectangle((bx0, by0, bx0 + bw, by0 + bh), radius=5, fill=(7, 18, 40, 220), outline=(*col, 130), width=1)
        d.ellipse((bx0 + 13, by0 + 13, bx0 + 21, by0 + 21), fill=(*dot_col, 255))
        d.text((bx0 + 29, by0 + 5), badge, fill=(*col, 255), font=f)


def draw_v3_wave_overlay(canvas: Image.Image, rect: tuple[int, int, int, int], bins: list[float], play_frac: float, color: tuple[int, int, int]):
    """Redraw active waveform bars with live playback illumination inside a measured wave slot."""
    x, y, w, h = rect
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rectangle((x - 2, y - 2, x + w + 2, y + h + 2), fill=(9, 22, 43, 255))
    n = max(1, len(bins))
    gap = 5
    bw = max(3, (w - (n - 1) * gap) / n)
    mid_y = y + h // 2
    max_half = max(6, (h - 6) // 2)
    for i, v in enumerate(bins):
        bx = int(x + i * (bw + gap))
        bh = max(4, int(v * max_half))
        passed = (play_frac >= 0.0) and ((i / n) <= play_frac)
        col = (*color, 255) if passed else (*color, 90)
        d.rounded_rectangle((bx, mid_y - bh, int(bx + bw), mid_y + bh), radius=2, fill=col)
    if 0.0 <= play_frac <= 1.0:
        px = int(x + play_frac * w)
        d.line((px, y + 2, px, y + h - 2), fill=(255, 255, 255, 220), width=2)


def draw_v3_progress_line(canvas: Image.Image, cur_s: float, total_s: float):
    d = ImageDraw.Draw(canvas, "RGBA")
    prog_w = int(W * min(1.0, max(0.0, cur_s / max(1e-3, total_s))))
    if prog_w > 0:
        d.rectangle((0, 0, prog_w, 3), fill=(242, 186, 84, 255))


def compute_frame_rms_envelope(wav_path: Path, fps: int, total_frames: int) -> list[float]:
    """Compute normalized per-frame [0..1] audio energy envelope from mixed stereo WAV for live equalizer FX."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            nch = wf.getnchannels()
            sw = wf.getsampwidth()
            if sw != 2:
                return [0.25] * total_frames
            spf = max(1, sr // fps)
            raw = wf.readframes(wf.getnframes())
            samples = array.array("h")
            samples.frombytes(raw)
            stride = max(1, nch * 12)
            env: list[float] = []
            max_v = 1e-6
            for fi in range(total_frames):
                i0 = fi * spf * nch
                i1 = min(len(samples), (fi + 1) * spf * nch)
                if i0 >= len(samples):
                    env.append(0.0)
                    continue
                acc = 0.0
                cnt = 0
                for k in range(i0, i1, stride):
                    v = abs(samples[k])
                    acc += v
                    cnt += 1
                rms = acc / max(1, cnt)
                env.append(rms)
                if rms > max_v:
                    max_v = rms
            # Normalize & lightly smooth
            out: list[float] = []
            prev = 0.15
            for v in env:
                nv = min(1.0, (v / max(1.0, max_v * 0.68)) ** 0.78)
                sm = prev * 0.42 + nv * 0.58
                out.append(sm)
                prev = sm
            return out
    except Exception:
        return [0.25] * total_frames


class KineticReelPlayer:
    """Plays a multi-clip 1080p cinema highlight reel with smooth crossfades, Ken Burns drift, and warm anamorphic cut flashes."""

    def __init__(self, spec: dict, seg: dict, vcache: VideoClipCache):
        clips_cfg = seg.get("reelClips") or []
        if not clips_cfg and "final_mp4" in (spec.get("assets") or {}):
            # Auto-derive a 6-shot highlight reel from final_mp4 if not explicitly specified
            clips_cfg = [
                {"videoKey": "final_mp4", "start": 6.0, "duration": 5.5, "label": "高光速览 · 01"},
                {"videoKey": "final_mp4", "start": 45.0, "duration": 5.5, "label": "高光速览 · 02"},
                {"videoKey": "final_mp4", "start": 93.0, "duration": 5.5, "label": "高光速览 · 03"},
                {"videoKey": "final_mp4", "start": 182.0, "duration": 6.0, "label": "高光速览 · 04"},
                {"videoKey": "final_mp4", "start": 276.0, "duration": 6.0, "label": "高光速览 · 05"},
                {"videoKey": "final_mp4", "start": 382.0, "duration": 6.5, "label": "高光速览 · 06"},
            ]
        self.clips: list[dict[str, Any]] = []
        self.xfade_frames = 7
        acc_f = 0
        for ci, cfg in enumerate(clips_cfg):
            vk = cfg.get("videoKey", "final_mp4")
            vp = spec["assets"][vk]
            st = float(cfg.get("start", 0.0))
            du = max(2.0, float(cfg.get("duration", 5.5)))
            frames = vcache.get_frames(vp, st, du, W, H, crop_letterbox=False, fit_mode="cover")
            nf = len(frames)
            self.clips.append({
                "index": ci,
                "label": cfg.get("label", f"HIGHLIGHT {ci+1:02d}"),
                "frames": frames,
                "nf": nf,
                "start_f": acc_f,
                "end_f": acc_f + max(1, nf - self.xfade_frames),
            })
            acc_f += max(1, nf - self.xfade_frames)
        self.total_f = max(1, acc_f)

    def _ken_burns(self, im: Image.Image, frac: float, zoom_max: float = 1.036) -> Image.Image:
        sc = 1.0 + (zoom_max - 1.0) * max(0.0, min(1.0, frac))
        if sc <= 1.002:
            return im.copy()
        cw = int(W / sc)
        ch = int(H / sc)
        x0 = (W - cw) // 2
        y0 = (H - ch) // 2
        return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)

    def render_frame(self, global_f: int) -> tuple[Image.Image, int, int, str]:
        if not self.clips:
            return Image.new("RGB", (W, H), BG_DARK), 0, 0, ""
        gf = global_f % self.total_f
        chosen = self.clips[-1]
        for c in self.clips:
            if c["start_f"] <= gf < c["end_f"]:
                chosen = c
                break
        lf = gf - chosen["start_f"]
        nf = chosen["nf"]
        frac = lf / max(1, nf)
        base = self._ken_burns(chosen["frames"][min(nf - 1, lf)], frac)

        # Smooth crossfade + warm champagne-gold anamorphic shutter flash at cut boundary
        if lf < self.xfade_frames and len(self.clips) > 1:
            prev_c = self.clips[(chosen["index"] - 1) % len(self.clips)]
            pf = min(prev_c["nf"] - 1, max(0, prev_c["nf"] - self.xfade_frames + lf))
            prev_im = self._ken_burns(prev_c["frames"][pf], 1.0)
            alpha = (lf + 1) / float(self.xfade_frames + 1)
            base = Image.blend(prev_im, base, alpha)
            # Subtle warm anamorphic horizontal flash peak right at cut center
            flash = math.sin(math.pi * alpha) * 0.42
            if flash > 0.04:
                ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                od = ImageDraw.Draw(ov, "RGBA")
                cy = int(H * 0.46)
                band_h = int(140 * flash)
                od.rectangle((0, cy - band_h, W, cy + band_h), fill=(255, 224, 160, int(65 * flash)))
                od.rectangle((0, cy - 8, W, cy + 8), fill=(255, 244, 214, int(145 * flash)))
                base = Image.alpha_composite(base.convert("RGBA"), ov).convert("RGB")

        return base, chosen["index"], len(self.clips), chosen["label"]


def composite_animated_rgba(
    base_rgb: Image.Image,
    overlay_rgba: Image.Image,
    t_sec: float,
    slide_dy: int = 34,
    fade_dur: float = 0.65,
) -> Image.Image:
    """Composite an RGBA plate over RGB base with smooth ease-out-cubic slide + opacity reveal."""
    p = min(1.0, max(0.0, t_sec / max(0.05, fade_dur)))
    ease = 1.0 - (1.0 - p) ** 3
    dy = int(round(slide_dy * (1.0 - ease)))
    if ease >= 0.998 and dy == 0:
        return Image.alpha_composite(base_rgb.convert("RGBA"), overlay_rgba).convert("RGB")
    ov = overlay_rgba
    if ease < 0.998:
        r, g, b, a = ov.split()
        a = a.point(lambda px: int(px * ease))
        ov = Image.merge("RGBA", (r, g, b, a))
    canvas = base_rgb.convert("RGBA")
    if dy != 0:
        shifted = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        shifted.paste(ov, (0, dy))
        ov = shifted
    return Image.alpha_composite(canvas, ov).convert("RGB")


def draw_kinetic_intro_fx(
    frame: Image.Image,
    cur_s: float,
    local_t: float,
    reel_idx: int,
    reel_total: int,
    reel_label: str,
    rms_val: float,
    slots: dict[str, tuple[int, int, int, int]],
    total_s: float,
):
    """Draw real-time animated HUD telemetry, traveling gold shimmer, and reactive 20-bar audio spectrum."""
    d = ImageDraw.Draw(frame, "RGBA")

    # 1. Live ARRI/Leica HUD inside hud_live slot: pulsing REC dot + ticking frame timecode + active reel label
    if "slot:hud_live" in slots:
        hx, hy, hw, hh = slots["slot:hud_live"]
        pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(cur_s * 5.2))
        f_mono = get_font(16, "semibold")
        f_lbl = get_font(16, "medium")
        # REC pill
        d.rounded_rectangle((hx, hy + 2, hx + 216, hy + 32), radius=5, fill=(6, 13, 28, 195), outline=(255, 255, 255, 36), width=1)
        d.ellipse((hx + 12, hy + 12, hx + 21, hy + 21), fill=(216, 67, 57, int(255 * pulse)))
        ff = int((cur_s - int(cur_s)) * FPS)
        tc_txt = f"REC  00:{int(cur_s//60):02d}:{int(cur_s%60):02d}:{ff:02d}"
        d.text((hx + 29, hy + 7), tc_txt, fill=(250, 243, 227, 238), font=f_mono)
        # Live highlight reel scene pill
        if reel_total > 0 and reel_label:
            tag_txt = f"REEL {reel_idx+1:02d}/{reel_total:02d} · {reel_label}"
            tw = int(text_w(d, tag_txt, f_lbl))
            px0 = hx + 228
            d.rounded_rectangle((px0, hy + 2, px0 + tw + 30, hy + 32), radius=5, fill=(11, 23, 48, 195), outline=(242, 186, 84, 145), width=1)
            d.text((px0 + 15, hy + 6), tag_txt, fill=(255, 225, 161, 248), font=f_lbl)

    # The measured rule is at rest. Wait for the longer of the two slide-ins
    # before lighting it, so the glint never detaches from the moving plate.
    if "slot:gold_rule" in slots and local_t >= 0.72:
        rx, ry, rw, rh = slots["slot:gold_rule"]
        sx = rx + int(rw * ((local_t - 0.72) % 2.4) / 2.4)
        for x in range(max(rx, sx - 90), min(rx + rw, sx + 91)):
            strength = (1 - abs(x - sx) / 90) ** 2
            d.line((x, ry - 3, x, ry + rh + 2), fill=(242, 186, 84, int(84 * strength)))
            d.line((x, ry, x, ry + rh - 1), fill=(255, 249, 226, int(255 * strength)))

    # 3. Real-time 20-bar champagne-gold audio spectrum visualizer (top-right below brand pill)
    n_bars = 20
    bar_w = 4
    bar_gap = 4
    tot_w = n_bars * bar_w + (n_bars - 1) * bar_gap
    ex0 = W - 56 - tot_w
    ey_base = 122
    max_bh = 34
    d.rounded_rectangle((ex0 - 12, ey_base - max_bh - 8, ex0 + tot_w + 12, ey_base + 8), radius=10, fill=(10, 12, 18, 158), outline=(255, 255, 255, 28), width=1)
    for bi in range(n_bars):
        # Bell curve across frequency bins + dynamic harmonic wave modulated by real WAV RMS
        bell = math.sin(math.pi * (bi + 0.5) / n_bars)
        wave_mod = 0.52 + 0.48 * math.sin(cur_s * (6.8 + bi * 0.7) + bi * 0.9)
        h_val = max(4, int(max_bh * (0.14 + 0.86 * rms_val * bell * wave_mod)))
        bx = ex0 + bi * (bar_w + bar_gap)
        col = (255, 225, 161, 235) if bi % 3 != 0 else (110, 164, 255, 220)
        d.rounded_rectangle((bx, ey_base - h_val, bx + bar_w, ey_base), radius=2, fill=col)

    draw_v3_progress_line(frame, cur_s, total_s)


def _uses_kinetic_reel(spec: dict, seg: dict) -> bool:
    return bool(seg.get("kineticIntro", True)) and (
        bool(seg.get("reelClips")) or "final_mp4" in (spec.get("assets") or {})
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--manifest", help="Path to tts_manifest.json (required unless --validate-only)")
    ap.add_argument("--out-mp4", help="Output MP4 path (required unless --validate-only)")
    ap.add_argument("--renderer", choices=["html", "pil"], default="html", help="UI rendering engine: html (v5 cinema desk, default) or pil (legacy v2)")
    ap.add_argument("--intro-3d", action="store_true",
                    help="Use the 8.4s Metal workshop ident inside the first HTML kinetic cue (macOS, clang++)")
    ap.add_argument("--validate-only", action="store_true", help="Validate JSON schema, assets, and narration guardrails only")
    args = ap.parse_args()

    spec = json.loads(Path(args.script).read_text(encoding="utf-8"))
    errs = validate_script(spec)
    if args.intro_3d:
        first = next(iter(spec.get("segments") or []), {})
        if (args.renderer != "html" or first.get("layout") != "title_overview"
                or not first.get("cues") or not _uses_kinetic_reel(spec, first)):
            errs.append("--intro-3d requires a first HTML title_overview cue with a kinetic reel")
    if errs:
        print("[VALIDATE FAIL]", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)
    if args.validate_only:
        print(f"[VALIDATE PASS] {args.script} ({len(spec.get('segments', []))} segments)")
        return

    if not args.manifest or not args.out_mp4:
        ap.error("--manifest and --out-mp4 are required when not using --validate-only")

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    out_mp4 = Path(args.out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    timeline, total_sec = build_timeline(spec, manifest)
    reel_offset = 0
    if args.intro_3d:
        if sys.platform != "darwin":
            ap.error("--intro-3d requires macOS with Metal and clang++")
        import film_fx
        if timeline[0]["nFrames"] <= film_fx.FRAME_COUNT:
            ap.error("--intro-3d needs a first cue longer than 8.4 seconds to reveal the episode title")
        reel_offset = film_fx.DISSOLVE_FRAME
    total_frames = sum(x["nFrames"] for x in timeline)
    print(f"[PLAN] {len(timeline)} cues | {total_frames} frames | {total_sec:.2f}s ({total_sec/60:.2f} min)", flush=True)

    master_wav = out_mp4.with_suffix(".master.wav")
    mix_audio(timeline, total_sec, spec, master_wav)
    rms_env = compute_frame_rms_envelope(master_wav, FPS, total_frames)

    audio_waves: dict[str, tuple[list[float], list[float]]] = {}
    for seg in spec["segments"]:
        if seg["layout"] == "audio_lab":
            r_start, r_dur = seg.get("rawWaveformRange", [0.0, 7.0])
            f_start, f_dur = seg.get("finalWaveformRange", [0.0, 10.0])
            raw_w = compute_waveform_bins(spec["assets"][seg["rawVideoKey"]], float(r_start), float(r_dur), 92)
            fin_w = compute_waveform_bins(spec["assets"][seg["finalVideoKey"]], float(f_start), float(f_dur), 92)
            audio_waves[seg["id"]] = (raw_w, fin_w)

    vcache = VideoClipCache(letterbox_crop=spec.get("letterboxCrop", "auto"))
    icache = ImageCache()
    use_html = (args.renderer == "html")
    html_sess = None
    ambient_default = None
    if use_html:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import html_ui_renderer as hr  # noqa: E402
        html_sess = hr.HtmlRenderSession()
        for k, p in (spec.get("assets") or {}).items():
            if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and os.path.exists(p):
                ambient_default = p
                break

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(master_wav),
        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "fast",
        "-c:a", "aac", "-ar", "48000", "-b:a", "256k",
        "-movflags", "+faststart", "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    # Compute exact right-hand progress region cleanly to the left of the persistent brand badge
    _probe_im = Image.new("RGB", (W, 56), (13, 17, 26))
    _badge_x0 = draw_brand_badge(_probe_im, spec, compact=True)
    _f_tc = get_font(18, "medium")

    def update_header_bar(canvas: Image.Image, cur_s: float):
        if use_html:
            draw_v3_progress_line(canvas, cur_s, total_sec)
            return
        d = ImageDraw.Draw(canvas, "RGBA")
        tc = f"{int(cur_s//60):02d}:{int(cur_s%60):02d} / {int(total_sec//60):02d}:{int(total_sec%60):02d}"
        tc_w = int(text_w(d, tc, _f_tc))
        tc_x = _badge_x0 - 20 - tc_w
        bar_w, bar_h = 180, 8
        bar_x = tc_x - 18 - bar_w
        bar_y = 24
        d.rectangle((bar_x - 12, 0, _badge_x0 - 8, 55), fill=(13, 17, 26))
        d.rounded_rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), radius=4, fill=(32, 41, 60))
        fill_w = int(bar_w * min(1.0, max(0.0, cur_s / max(1e-3, total_sec))))
        if fill_w > 0:
            d.rounded_rectangle((bar_x, bar_y, bar_x + fill_w, bar_y + bar_h), radius=4, fill=ACCENTS["amber"])
        d.text((tc_x, 16), tc, fill=TEXT_SEC, font=_f_tc)

    frames_written = 0
    kinetic_reels: dict[str, KineticReelPlayer] = {}
    kinetic_chromes: dict[str, tuple[Image.Image, dict[str, tuple[int, int, int, int]]]] = {}
    try:
      for idx, item in enumerate(timeline, 1):
        seg = item["seg"]
        cue = item["cue"]
        layout = seg["layout"]
        nf = item["nFrames"]
        dur = item["duration"]
        print(f"  [{idx:02d}/{len(timeline):02d}] Rendering {seg['id']} ({layout}, {args.renderer}) {dur:.2f}s ({nf}f)...", flush=True)

        main_frames = None
        top_frames = None
        bot_frames = None
        static_base = None
        slots: dict[str, tuple[int, int, int, int]] = {}
        cw_topbar = None
        takeaway_cache: dict[int, Image.Image] = {}
        kinetic_hero_ov = None
        kinetic_specs_cache: dict[int, tuple[Image.Image, dict[str, tuple[int, int, int, int]]]] = {}
        kinetic_mode = False
        ident = None
        amb = spec.get("assets", {}).get(seg.get("bgAssetKey", "")) or ambient_default

        if use_html:
            if layout == "title_overview":
                use_kinetic = _uses_kinetic_reel(spec, seg)
                if use_kinetic:
                    kinetic_mode = True
                    sid = seg["id"]
                    if sid not in kinetic_reels:
                        kinetic_reels[sid] = KineticReelPlayer(spec, seg, vcache)
                    if sid not in kinetic_chromes:
                        ch_html = hr.build_kinetic_intro_chrome_html(spec, seg)
                        kinetic_chromes[sid] = html_sess.render_plate(ch_html, transparent=True)
                    _, slots = kinetic_chromes[sid]
                    slots = dict(slots)
                    if item["cueIndex"] == 0:
                        hero_html = hr.build_kinetic_intro_hero_html(spec, seg)
                        kinetic_hero_ov, h_slots = html_sess.render_plate(hero_html, transparent=True)
                        slots.update(h_slots)
                        if args.intro_3d and idx == 1:
                            signature, _ = html_sess.render_plate(hr.build_kinetic_ident_html(spec, seg), transparent=True)
                            ident = film_fx.render_frames(kinetic_reels[sid], signature)
                else:
                    h_str = hr.build_title_overview_html(spec, seg, item["startSec"], total_sec, subtitle="", ambient_path=amb)
                    static_base, slots = html_sess.render_plate(h_str)
            elif layout == "cinema_watch":
                vk = cue.get("videoKey") or seg["videoKey"]
                vp = spec["assets"][vk]
                play_d = max(0.2, float(cue.get("pureWatchDuration") or 0.5))
                main_frames = vcache.get_frames(vp, float(cue.get("videoStart", 0.0)), play_d, W, H, crop_letterbox=False, fit_mode="contain")
                cw_html = hr.build_cinema_watch_topbar_html(spec, seg, item["startSec"], total_sec)
                cw_topbar, _ = html_sess.render_plate(cw_html, height=92)
            elif layout == "split_prompt":
                h_str = hr.build_split_prompt_html(
                    spec, seg, cue, "", item["startSec"], total_sec, subtitle="",
                    director_headline=cue.get("directorHeadline", ""),
                    director_note=cue.get("directorNote", ""),
                    ambient_path=amb,
                )
                static_base, slots = html_sess.render_plate(h_str)
                sx, sy, sw, sh = slots["slot:main"]
                vk = cue.get("videoKey") or seg["videoKey"]
                vp = spec["assets"][vk]
                crop_lb = bool(cue.get("cropLetterbox", seg.get("cropLetterbox", False)))
                v0 = float(cue.get("videoStart", 0.0))
                v1 = float(cue.get("videoEnd", v0 + 6.0))
                main_frames = vcache.get_frames(vp, v0, max(0.5, v1 - v0), sw, sh, crop_letterbox=crop_lb, fit_mode="cover")
            elif layout == "asset_board":
                h_str = hr.build_asset_board_html(spec, seg, cue, "", item["startSec"], total_sec, subtitle="", ambient_path=amb)
                static_base, slots = html_sess.render_plate(h_str)
                sx, sy, sw, sh = slots["slot:main"]
                vk = cue.get("videoKey") or seg["videoKey"]
                vp = spec["assets"][vk]
                crop_lb = bool(cue.get("cropLetterbox", seg.get("cropLetterbox", False)))
                v0 = float(cue.get("videoStart", 0.0))
                v1 = float(cue.get("videoEnd", v0 + 6.0))
                main_frames = vcache.get_frames(vp, v0, max(0.5, v1 - v0), sw, sh, crop_letterbox=crop_lb, fit_mode="cover")
            elif layout == "ab_compare":
                h_str = hr.build_ab_compare_html(spec, seg, cue, "", "", item["startSec"], total_sec, subtitle="", ambient_path=amb)
                static_base, slots = html_sess.render_plate(h_str)
                tx, ty, tw, th = slots["slot:top"]
                bx, by, bw, bh = slots["slot:bot"]
                d_hint = float(cue.get("durationHint", 6.0))
                top_frames = vcache.get_frames(spec["assets"][seg["topVideoKey"]], float(cue.get("topStart", 0.0)), d_hint, tw, th, crop_letterbox=bool(seg.get("topCropLetterbox", False)), fit_mode="cover")
                bot_frames = vcache.get_frames(spec["assets"][seg["bottomVideoKey"]], float(cue.get("bottomStart", 0.0)), d_hint, bw, bh, crop_letterbox=bool(seg.get("bottomCropLetterbox", False)), fit_mode="cover")
            elif layout == "audio_lab":
                rw, fw = audio_waves[seg["id"]]
                h_str = hr.build_audio_lab_html(spec, seg, cue, "", rw, fw, -1.0, item["startSec"], total_sec, subtitle="", ambient_path=amb)
                static_base, slots = html_sess.render_plate(h_str)
                sx, sy, sw, sh = slots["slot:main"]
                vk = cue.get("videoKey") or seg["finalVideoKey"]
                vp = spec["assets"][vk]
                v0 = float(cue.get("videoStart", 0.0))
                v_dur = float(cue.get("pureWatchDuration") or max(0.5, float(cue.get("videoEnd", v0 + 6.0)) - v0))
                main_frames = vcache.get_frames(vp, v0, v_dur, sw, sh, crop_letterbox=bool(cue.get("cropLetterbox", False)), fit_mode="contain")
        else:
            if layout == "title_overview":
                static_base = render_title_overview(seg, item["cueIndex"], 0.0, item["startSec"], total_sec, spec, icache)
            elif layout == "cinema_watch":
                vk = cue.get("videoKey") or seg["videoKey"]
                vp = spec["assets"][vk]
                play_d = max(0.2, float(cue.get("pureWatchDuration") or 0.5))
                main_frames = vcache.get_frames(vp, float(cue.get("videoStart", 0.0)), play_d, W, H, crop_letterbox=False, fit_mode="contain")
            elif layout == "split_prompt":
                vk = cue.get("videoKey") or seg["videoKey"]
                vp = spec["assets"][vk]
                crop_lb = bool(cue.get("cropLetterbox", seg.get("cropLetterbox", False)))
                v0 = float(cue.get("videoStart", 0.0))
                v1 = float(cue.get("videoEnd", v0 + 6.0))
                main_frames = vcache.get_frames(vp, v0, max(0.5, v1 - v0), 1016, 436, crop_letterbox=crop_lb, fit_mode="cover")
                static_base = render_split_prompt(seg, cue, item["startSec"], total_sec, spec, main_frames[0], icache)
            elif layout == "asset_board":
                vk = cue.get("videoKey") or seg["videoKey"]
                vp = spec["assets"][vk]
                crop_lb = bool(cue.get("cropLetterbox", seg.get("cropLetterbox", False)))
                v0 = float(cue.get("videoStart", 0.0))
                v1 = float(cue.get("videoEnd", v0 + 6.0))
                main_frames = vcache.get_frames(vp, v0, max(0.5, v1 - v0), 680, 294, crop_letterbox=crop_lb, fit_mode="cover")
                static_base = render_asset_board(seg, cue, item["startSec"], total_sec, spec, main_frames[0], icache)
            elif layout == "ab_compare":
                d_hint = float(cue.get("durationHint", 6.0))
                top_frames = vcache.get_frames(spec["assets"][seg["topVideoKey"]], float(cue.get("topStart", 0.0)), d_hint, 960, 404, crop_letterbox=bool(seg.get("topCropLetterbox", False)), fit_mode="cover")
                bot_frames = vcache.get_frames(spec["assets"][seg["bottomVideoKey"]], float(cue.get("bottomStart", 0.0)), d_hint, 960, 404, crop_letterbox=bool(seg.get("bottomCropLetterbox", False)), fit_mode="cover")
                static_base = render_ab_compare(seg, cue, 0.0, item["startSec"], total_sec, spec, top_frames[0], bot_frames[0], icache)
            elif layout == "audio_lab":
                vk = cue.get("videoKey") or seg["finalVideoKey"]
                vp = spec["assets"][vk]
                v0 = float(cue.get("videoStart", 0.0))
                v_dur = float(cue.get("pureWatchDuration") or max(0.5, float(cue.get("videoEnd", v0 + 6.0)) - v0))
                main_frames = vcache.get_frames(vp, v0, v_dur, 1100, 472, crop_letterbox=bool(cue.get("cropLetterbox", False)), fit_mode="contain")
                if not cue.get("pureWatchDuration"):
                    rw, fw = audio_waves[seg["id"]]
                    static_base = render_audio_lab(seg, cue, 0.0, dur, item["startSec"], total_sec, spec, main_frames[0], rw, fw)

        try:
            for f_i in range(nf):
                local_t = f_i / FPS
                cur_s = item["startSec"] + local_t

                if use_html:
                    if layout == "title_overview":
                        if ident is not None and f_i < reel_offset:
                            frame = next(ident)
                        elif kinetic_mode:
                            sid = seg["id"]
                            reel = kinetic_reels[sid]
                            chrome_ov, _ = kinetic_chromes[sid]
                            # Only the reel and hero animation are delayed. Voice, captions and REC stay on the timeline.
                            reel_f = frames_written - (reel_offset if item["segIndex"] == 0 else 0)
                            plate_t = local_t if ident is None else max(0, f_i - film_fx.TITLE_FRAME) / FPS
                            bg_rgb, r_idx, r_tot, r_lbl = reel.render_frame(reel_f)
                            frame = Image.alpha_composite(bg_rgb.convert("RGBA"), chrome_ov).convert("RGB")
                            frame_slots = dict(slots)
                            if item["cueIndex"] == 0 and kinetic_hero_ov is not None:
                                frame = composite_animated_rgba(frame, kinetic_hero_ov, plate_t, slide_dy=40, fade_dur=0.72)
                            else:
                                n_m = max(1, len(seg.get("metrics", [])))
                                frac_m = local_t / max(0.1, item["speechDur"] or dur)
                                a_idx = min(n_m - 1, int(frac_m / max(0.01, 0.90 / n_m)))
                                if a_idx not in kinetic_specs_cache:
                                    sp_html = hr.build_kinetic_intro_specs_html(spec, seg, active_idx=a_idx)
                                    kinetic_specs_cache[a_idx] = html_sess.render_plate(sp_html, transparent=True)
                                sp_ov, sp_slots = kinetic_specs_cache[a_idx]
                                frame_slots.update(sp_slots)
                                frame = composite_animated_rgba(frame, sp_ov, local_t, slide_dy=30, fade_dur=0.60)
                            rms_v = rms_env[frames_written] if frames_written < len(rms_env) else 0.25
                            draw_kinetic_intro_fx(frame, cur_s, plate_t, r_idx, r_tot, r_lbl, rms_v, frame_slots, total_sec)
                            if ident is not None and f_i < film_fx.FRAME_COUNT:
                                frame = Image.blend(next(ident), frame, film_fx.transition_weight(f_i))
                        else:
                            frame = static_base.copy()
                            draw_v3_progress_line(frame, cur_s, total_sec)
                    elif layout == "cinema_watch":
                        spd = float(cue.get("videoSpeed", 1.0))
                        src_i = 0 if spd == 0 else min(len(main_frames) - 1, int(f_i * spd))
                        frame = main_frames[src_i].copy()
                        frame.paste(cw_topbar, (0, 0))
                        draw_v3_progress_line(frame, cur_s, total_sec)
                    elif layout == "split_prompt":
                        src_i = f_i % len(main_frames)
                        frame = static_base.copy()
                        rect = slots["slot:main"]
                        frame.paste(main_frames[src_i], (rect[0], rect[1]))
                        draw_v3_reticles(frame, rect, badge=cue.get("shotBadge", ""), badge_color="gold")
                        draw_v3_progress_line(frame, cur_s, total_sec)
                    elif layout == "asset_board":
                        src_i = f_i % len(main_frames)
                        frame = static_base.copy()
                        rect = slots["slot:main"]
                        frame.paste(main_frames[src_i], (rect[0], rect[1]))
                        draw_v3_reticles(frame, rect, badge="成片实景对照", badge_color="gold")
                        draw_v3_progress_line(frame, cur_s, total_sec)
                    elif layout == "ab_compare":
                        t_i = f_i % len(top_frames)
                        b_i = f_i % len(bot_frames)
                        frame = static_base.copy()
                        rt = slots["slot:top"]
                        rb = slots["slot:bot"]
                        frame.paste(top_frames[t_i], (rt[0], rt[1]))
                        frame.paste(bot_frames[b_i], (rb[0], rb[1]))
                        draw_v3_reticles(frame, rt)
                        draw_v3_reticles(frame, rb)
                        draw_v3_progress_line(frame, cur_s, total_sec)
                    elif layout == "audio_lab":
                        spd = float(cue.get("videoSpeed", 1.0))
                        src_i = min(len(main_frames) - 1, f_i) if cue.get("pureWatchDuration") else (0 if spd == 0 else (f_i % len(main_frames)))
                        frame = static_base.copy()
                        rect = slots["slot:main"]
                        frame.paste(main_frames[src_i], (rect[0], rect[1]))
                        active_tr = cue.get("activeTrack", "raw")
                        is_raw = (active_tr == "raw")
                        raw_lbl = seg.get("rawOnAirLabel") or "ON AIR · 模型直出干声（零配乐）"
                        fin_lbl = seg.get("finalOnAirLabel") or "ON AIR · 终剪成片混音"
                        lbl = raw_lbl if is_raw else fin_lbl
                        draw_v3_reticles(frame, rect, badge=lbl if cue.get("pureWatchDuration") else "", badge_color="cyan" if is_raw else "gold")
                        if cue.get("pureWatchDuration"):
                            rw, fw = audio_waves[seg["id"]]
                            pf = min(1.0, max(0.0, local_t / max(0.1, float(cue["pureWatchDuration"]))))
                            if is_raw and "wave:raw" in slots:
                                draw_v3_wave_overlay(frame, slots["wave:raw"], rw, pf, (110, 164, 255))
                            elif (not is_raw) and "wave:final" in slots:
                                draw_v3_wave_overlay(frame, slots["wave:final"], fw, pf, (242, 186, 84))
                        draw_v3_progress_line(frame, cur_s, total_sec)
                    elif layout == "takeaway_card":
                        n_r = max(1, len(seg.get("rules", [])))
                        frac = local_t / max(0.1, item["speechDur"] or dur)
                        active_idx = min(n_r - 1, int(frac / max(0.01, 0.88 / n_r)))
                        if active_idx not in takeaway_cache:
                            tk_html = hr.build_takeaway_html(spec, seg, active_idx, cur_s, total_sec, subtitle="", ambient_path=amb)
                            takeaway_cache[active_idx], _ = html_sess.render_plate(tk_html)
                        frame = takeaway_cache[active_idx].copy()
                        draw_v3_progress_line(frame, cur_s, total_sec)
                    else:
                        frame = Image.new("RGB", (W, H), BG_DARK)
                else:
                    if layout == "title_overview":
                        frame = static_base.copy()
                        update_header_bar(frame, cur_s)
                    elif layout == "cinema_watch":
                        spd = float(cue.get("videoSpeed", 1.0))
                        src_i = 0 if spd == 0 else min(len(main_frames) - 1, int(f_i * spd))
                        frame = render_cinema_watch(seg, cue, local_t, cur_s, total_sec, spec, main_frames[src_i])
                    elif layout == "split_prompt":
                        src_i = f_i % len(main_frames)
                        frame = static_base.copy()
                        frame.paste(main_frames[src_i], (32, 76))
                        if cue.get("shotBadge"):
                            draw_pill(ImageDraw.Draw(frame, "RGBA"), 48, 90, cue["shotBadge"], ACCENTS["amber"], 18)
                        update_header_bar(frame, cur_s)
                    elif layout == "asset_board":
                        src_i = f_i % len(main_frames)
                        frame = static_base.copy()
                        frame.paste(main_frames[src_i], (32, 76))
                        draw_pill(ImageDraw.Draw(frame, "RGBA"), 46, 88, "成片实景对照", ACCENTS["amber"], 17)
                        update_header_bar(frame, cur_s)
                    elif layout == "ab_compare":
                        t_i = f_i % len(top_frames)
                        b_i = f_i % len(bot_frames)
                        frame = static_base.copy()
                        frame.paste(top_frames[t_i], (36, 120))
                        frame.paste(bot_frames[b_i], (36, 586))
                        d = ImageDraw.Draw(frame, "RGBA")
                        lt = t_i / FPS
                        for y0, acc_name, t0 in [(76, "rose", cue.get("topStart", 0.0)), (542, "emerald", cue.get("bottomStart", 0.0))]:
                            tc_txt = f"{t0 + lt:04.1f}s"
                            d.rounded_rectangle((32 + 968 - 96, y0 + 44 + 12, 32 + 968 - 14, y0 + 44 + 42), radius=6, fill=(8, 11, 18, 215))
                            d.text((32 + 968 - 84, y0 + 44 + 15), tc_txt, fill=ACCENTS[acc_name], font=get_font(18, "semibold"))
                        update_header_bar(frame, cur_s)
                    elif layout == "audio_lab":
                        spd = float(cue.get("videoSpeed", 1.0))
                        if cue.get("pureWatchDuration"):
                            src_i = min(len(main_frames) - 1, f_i)
                            rw, fw = audio_waves[seg["id"]]
                            frame = render_audio_lab(seg, cue, local_t, float(cue["pureWatchDuration"]), cur_s, total_sec, spec, main_frames[src_i], rw, fw)
                        else:
                            src_i = 0 if spd == 0 else (f_i % len(main_frames))
                            frame = static_base.copy()
                            frame.paste(main_frames[src_i], (32, 76))
                            update_header_bar(frame, cur_s)
                    elif layout == "takeaway_card":
                        n_r = max(1, len(seg.get("rules", [])))
                        frac = local_t / max(0.1, item["speechDur"] or dur)
                        active_idx = min(n_r - 1, int(frac / max(0.01, 0.88 / n_r)))
                        if active_idx not in takeaway_cache:
                            takeaway_cache[active_idx] = render_takeaway_card(seg, local_t, item["speechDur"] or dur, cur_s, total_sec, spec)
                        frame = takeaway_cache[active_idx].copy()
                        update_header_bar(frame, cur_s)
                    else:
                        frame = Image.new("RGB", (W, H), BG_DARK)

                if item["chunks"] and not cue.get("hideSubtitles") and local_t <= item["speechDur"] + 0.15:
                    sub = chunk_for_progress(item["chunks"], min(1.0, local_t / max(0.1, item["speechDur"])))
                    if use_html:
                        draw_v3_subtitle(frame, sub)
                    else:
                        draw_subtitle(frame, sub)

                proc.stdin.write(frame.tobytes())
                frames_written += 1
        finally:
            if ident is not None:
                ident.close()
            for vf in (main_frames, top_frames, bot_frames):
                if vf is not None and hasattr(vf, "close"):
                    vf.close()
    finally:
        if html_sess is not None:
            html_sess.close()

    proc.stdin.close()
    ret = proc.wait()
    master_wav.unlink(missing_ok=True)
    if ret != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {ret}")
    print(f"[DONE] Rendered {frames_written} frames ({total_sec:.2f}s) -> {out_mp4} ({out_mp4.stat().st_size/1024/1024:.2f} MB)", flush=True)


if __name__ == "__main__":
    main()
