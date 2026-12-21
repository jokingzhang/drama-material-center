"""Small gray overlay strips, also for Homebrew FFmpeg builds without drawtext."""
from pathlib import Path
import sys

# Five columns, seven pixels high. Portable timecode and fallback unit IDs.
_FONT = dict(zip(
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ .:-_/?",
    ("3e5149453e 00427f4000 4261514946 2141454b31 1814127f10 2745454539 3c4a494930 "
     "0171090503 3649494936 064949291e 7e1111117e 7f49494936 3e41414122 7f4141221c "
     "7f49494941 7f09090901 3e4149497a 7f0808087f 00417f4100 2040413f01 7f08142241 "
     "7f40404040 7f0204027f 7f0408107f 3e4141413e 7f09090906 3e4151215e 7f09192946 "
     "4649494931 01017f0101 3f4040403f 1f2040201f 3f4038403f 6314081463 0708700807 "
     "6151494543 0000000000 0060600000 0036360000 0808080808 4040404040 2010080402 "
     "0201510906").split(), strict=True))
HEIGHT = 20


def bitmap(text):
    columns = bytes.fromhex("".join(_FONT.get(c, _FONT["?"]) + "00" for c in text.upper()))
    return [b"".join(b"\xef\xef" if 0 <= y < 14 and col & (1 << (y // 2)) else b"\x20\x20" for col in columns)
            for y in range(-3, HEIGHT - 3)]


def mac_label(text):
    """Use built-in CoreText once per name to support Chinese without a GUI."""
    import ctypes as ct

    def framework(name):
        return ct.CDLL(f"/System/Library/Frameworks/{name}.framework/{name}")

    cf, cg, ctlib = map(framework, ("CoreFoundation", "CoreGraphics", "CoreText"))
    ptr = ct.c_void_p
    real = ct.c_double
    objects = []

    def create(fn, *args):
        fn.restype = ptr
        result = ptr(fn(*args))
        if not result:
            raise ValueError("无法绘制段名")
        objects.append(result)
        return result

    try:
        name = create(cf.CFStringCreateWithCString, None, b"Menlo-Bold", 0x08000100)
        value = create(cf.CFStringCreateWithCString, None, text.encode(), 0x08000100)
        font = create(ctlib.CTFontCreateWithName, name, real(16), None)
        key = ptr.in_dll(ctlib, "kCTFontAttributeName")
        attrs = create(cf.CFDictionaryCreate, None, ct.byref(key), ct.byref(font), 1, None, None)
        string = create(cf.CFAttributedStringCreate, None, value, attrs)
        line = create(ctlib.CTLineCreateWithAttributedString, string)
        ctlib.CTLineGetTypographicBounds.restype = real
        width = int(ctlib.CTLineGetTypographicBounds(line, None, None, None)) + 4
        gray = create(cg.CGColorSpaceCreateDeviceGray)
        pixels = ct.create_string_buffer(b"\xff" * (width * HEIGHT))
        context = create(cg.CGBitmapContextCreate, pixels, width, HEIGHT, 8, width, gray, 0)
        cg.CGContextSetTextPosition(context, real(2), real(4))
        ctlib.CTLineDraw(line, context)
        data = pixels.raw.translate(bytes(239 - i * 207 // 255 for i in range(256)))
        return [data[i * width:(i + 1) * width] for i in range(HEIGHT)]
    finally:
        for obj in reversed(objects):
            cf.CFRelease(obj)


def timecode(t):
    minutes, ms = divmod(round(t * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{ms // 1000:02}.{ms % 1000:03}"


def write_badge(path: Path, title, index, frames, fps, start):
    label = " ".join(title.split())[:24]
    try:
        if sys.platform != "darwin":
            raise ValueError
        name = mac_label(label)
    except (OSError, ValueError, AttributeError, ImportError):
        label = label if label.isascii() else f"U{index:02}"
        name = bitmap(label)
    pad = b"\x20" * 6
    # Static unit tags only require one frame. Overlay repeats its final frame.
    with path.open("xb") as raw:
        for n in range(frames if start is not None else 1):
            clock = bitmap(timecode(start + n / fps)) if start is not None else [b""] * HEIGHT
            for left, right in zip(name, clock):
                raw.write(pad + left + pad + right + pad)
    return label, len(name[0]) + len(clock[0]) + 3 * len(pad), HEIGHT
