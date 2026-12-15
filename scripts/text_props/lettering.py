"""Local font discovery, explicit missing-glyph rejection, and pen strokes."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFont

FACES = {
    'pen': ('Hanzipen.ttc', 0), 'pen_bold': ('Hanzipen.ttc', 2),
    'note': ('Hannotate.ttc', 0), 'flow': ('Xingkai.ttc', 2),
    'kai': ('Kaiti.ttc', 0), 'print': ('Songti.ttc', 6),
    'title': ('Songti.ttc', 1), 'math': ('Times New Roman.ttf', 0),
    'italic': ('Times New Roman Italic.ttf', 0), 'hand': ('Bradley Hand Bold.ttf', 0)
}


@lru_cache(maxsize=64)
def locate(name):
    if Path(name).name != name:
        raise ValueError('Supply a local font filename without a directory')
    for folder in ('/System/Library/Fonts/Supplemental', '/System/Library/Fonts',
                   '/Library/Fonts', '~/Library/Fonts', '~/.local/share/fonts'):
        candidate = Path(folder).expanduser() / name
        if candidate.is_file():
            return candidate
    for candidate in sorted(Path('/System/Library/AssetsV2').glob('*/**/AssetData/' + name)):
        return candidate
    raise ValueError(f'Local font {name} unavailable. Set a replacement in fonts.')


class Fonts:
    def __init__(self, overrides=None):
        self.faces = {**FACES, **(overrides or {})}
        self.used = {}

    @lru_cache(maxsize=128)
    def face(self, role, size):
        name, index = self.faces[role]
        font = ImageFont.truetype(str(locate(name)), size, index=index)
        self.used[role] = {'file': name, 'index': index, 'face': list(font.getname())}
        return font

    @lru_cache(maxsize=2048)
    def has(self, role, char):
        font = self.face(role, 70)
        mask = font.getmask(char)
        return char == ' ' or (bool(mask.getbbox()) and bytes(mask) != bytes(font.getmask('\u0378')))

    def checked(self, role, text, size):
        missing = [c for c in dict.fromkeys(text) if not self.has(role, c)]
        if missing:
            raise ValueError(f'{role} cannot print {missing!r}')
        return self.face(role, size)


def inkline(fonts, text, role, size, color, seed=0, jitter=.04, squeeze=.94, shear=.06):
    """Lay out by hand with per-glyph rotation and a single ink colour."""
    if not text.strip():
        raise ValueError('Empty ink line')
    rng = Random(seed)
    px = 2 * size
    pad = px
    out = Image.new('L', (int(px * (len(text) * 2 + 2)), px*3))
    x = pad
    for c in text:
        face = role
        offset = 0
        scale = 1
        for chars, shift in [('⁰¹²³⁴⁵⁶⁷⁸⁹ˣ', -.31), ('₀₁₂₃₄₅₆₇₈₉', .14)]:
            if c in chars:
                c = '0123456789x'[chars.index(c)]
                offset, scale = shift, .65
                break
        if not fonts.has(face, c):
            face = 'italic' if ord(c) < 0x3000 else 'kai'
        f = fonts.checked(face, c, round(scale*px*(1 + rng.uniform(-jitter, jitter))))
        if c == ' ':
            x += px * .27
            continue
        left, top, right, bottom = f.getbbox(c, anchor='ls')
        margin = round(px*.3)
        mask = Image.new('L', (right-left+2*margin, bottom-top+2*margin))
        ImageDraw.Draw(mask).text((margin-left, margin-top), c, font=f, fill=255, anchor='ls')
        slope = shear + rng.uniform(-jitter, jitter)
        mask = mask.transform(mask.size, Image.Transform.AFFINE,
                              (1, slope, -slope*mask.height/2, 0, 1, 0), Image.Resampling.BICUBIC)
        mask = mask.rotate(rng.uniform(-65*jitter, 65*jitter), Image.Resampling.BICUBIC)
        point = (round(x + left-margin), round(px*(1.8+offset)+top-margin+rng.uniform(-px*jitter,px*jitter)))
        out.paste(255, (point[0],point[1],point[0]+mask.width,point[1]+mask.height), mask)
        x += f.getlength(c)*squeeze
    out = out.crop(out.getbbox())
    out = out.resize((round(out.width/2), round(out.height/2)), Image.Resampling.LANCZOS)
    layer = Image.new('RGBA', out.size, color)
    layer.putalpha(out)
    return layer


def put(img, line, xy, angle=0, max_width=None):
    if angle:
        line = line.rotate(angle, Image.Resampling.BICUBIC, expand=True)
    x, y = round(xy[0]-line.width/2), round(xy[1]-line.height/2)
    if (max_width and line.width > max_width) or min(x,y) < 0 or x+line.width > img.width or y+line.height > img.height:
        raise ValueError(f'Line does not fit at {xy}')
    img.alpha_composite(line, (x, y))
    return (x, y, x+line.width, y+line.height)


def stroke(draw, points, color, width):
    """Quadratic Bezier with tapered ends."""
    for i in range(81):
        a = i/80
        r = width * (.12 + .38*(4*a*(1-a))**.65)
        x, y = [(1-a)**2*p + 2*a*(1-a)*q + a*a*s for p,q,s in zip(*points)]
        draw.ellipse((x-r,y-r,x+r,y+r),fill=color)
