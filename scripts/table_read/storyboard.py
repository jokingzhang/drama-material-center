"""Small concept animatic. FFmpeg does all camera moves, mixing and encoding."""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from audio import disk, sha, write_json
from timeline import clock

FPS = 12
ENCODER = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror', '-threads', '1']


def project_for(path):
    return next((p for p in path.resolve().parents if (p/'project.json').is_file() and (p/'library').is_dir()), None)


def pictures(report, mapping, project=None):
    spec = json.loads(mapping.read_text(encoding='utf-8-sig'))
    source = {}
    for c in report['cues']:
        source.setdefault(c['sourceLine'], c['start'])
    shots = []
    for line, item in sorted(spec.items(), key=lambda kv: int(kv[0])):
        view = item if isinstance(item, dict) else {'image':item}
        rel = view['image']
        zoom = float(view.get('zoom', 1))
        x, y = map(float, view.get('pan', [.5, .5]))
        if not 1 <= zoom <= 5 or not 0 <= x <= 1 or not 0 <= y <= 1:
            raise ValueError(f"L{line} 构图超出范围")
        p = (mapping.parent/rel).resolve()
        if int(line) not in source or Path(rel).is_absolute() or not p.is_file():
            raise ValueError(f"故事板 L{line} 行号或图片相对路径无效")
        if project and not p.is_relative_to(project):
            raise ValueError(f"L{line} 图片超出本项目")
        if p.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp'):
            raise ValueError(f"L{line} 不支持此图片格式")
        t = round(source[int(line)] * FPS)
        if shots and shots[-1]['frame'] >= t:
            raise ValueError(f"L{line} 图片切点过近，请合并")
        shots.append(dict(sourceLine=int(line), frame=t, path=p, sha256=sha(p),
                          zoom=zoom, pan=[x,y], note=view.get("note", "概念占位")))
    if not shots or shots[0]['frame'] != 0:
        raise ValueError("首张图须绑定首个动作或首句台词所在原文行")
    total = math.ceil(report['totals']['duration'] * FPS)
    for shot, end in zip(shots, [s['frame'] for s in shots[1:]]+[total]):
        shot['frames'] = end - shot['frame']
        if shot['frames'] < 1:
            raise ValueError("图片切点落在音频结束之后")
    return shots, total


def font_path(font):
    if font:
        return font
    options = ['/System/Library/Fonts/Hiragino Sans GB.ttc', '/System/Library/Fonts/STHeiti Medium.ttc',
               '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 'C:/Windows/Fonts/msyh.ttc']
    for file in options:
        if Path(file).is_file():
            return Path(file)
    raise ValueError("请用 --font 指定支持中文的 TTF 或 TTC 字体")


def wrap(draw, text, font, width, rows):
    words = text.replace('\n', ' ')
    lines, current = [], ''
    for ch in words:
        if current and draw.textlength(current+ch, font) > width:
            lines.append(current)
            current = ''
            if len(lines) == rows:
                lines[-1] = lines[-1][:-1] + '…'
                return lines
        current += ch
    return lines + ([current] if current else [])


def overlays(report, work, size, font, shots):
    """Render text plates only. No reference image is opened here."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise RuntimeError("故事板字卡需要 Pillow，围读无需此库。") from exc
    fonts = {n: ImageFont.truetype(str(font), n) for n in [17, 18, 20, 24, 28]}
    w, h = size
    captions = {}
    for cap in report['captions']:
        captions.setdefault(cap['id'], []).append(cap)
    sections = {part['id']: part for part in report['sections']}
    entries = []
    for cue in report['cues']:
        if not cue['duration']:
            continue
        parts = captions.get(cue.get('id'), [cue])
        for part in parts:
            t = part['start']
            if entries and round(t*FPS) == round(entries[-1][0]*FPS):
                entries.pop()
            entries.append((t, cue, part['text']))
    with (work/'titles.ffconcat').open('x', encoding='ascii') as listing:
        listing.write("ffconcat version 1.0\n")
        for i, (t, cue, text) in enumerate(entries):
            heading = sections[cue['section']]
            canvas = Image.new('RGBA', size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(canvas)
            amber, pale, ink = '#FFC991', '#ACDFE3', (8, 16, 19, 214)
            draw.rectangle((0, 0, w, 47), fill=ink)
            draw.rectangle((0, h-116, w, h), fill=ink)
            left = f"{heading['id']}   /   {heading['title']}"
            draw.text((20, 12), wrap(draw, left, fonts[18], w-229, 1)[0], fill='#F4F0E9', font=fonts[18])
            delta = heading['delta']
            right = ('围读  ' + clock(t)) if delta is None else f"分段{'超时' if delta > 0 else '余量'}   {abs(delta):.1f} 秒"
            draw.text((w-20, 13), right, fill=amber if delta and delta>0 else pale, font=fonts[17], anchor='rt')
            speech = cue['type']=='line'
            if speech:
                who = f"{cue['speaker']}  ·  {cue['id']}"
            else:
                who = '话轮停顿' if cue['type']=='turn' else '动作'
            label = f"{clock(t)}    /    {who}    /    L{cue['sourceLine']}"
            draw.text((20, h-108), wrap(draw, label, fonts[17], w*.63-50, 1)[0], font=fonts[17], fill=amber if speech else pale)
            shot = next(item for item in reversed(shots) if item['frame'] <= round(t * FPS))
            badge = wrap(draw, shot['note'], fonts[17], w*.37, 1)[0]
            draw.text((w-20, h-105), badge, font=fonts[17], fill='#AEC3C6', anchor='rt')
            body = fonts[28 if speech else 20]
            for j, row in enumerate(wrap(draw, text, body, w-46, 2)):
                draw.text((20, h-80+j*33), row, fill='#FCFAF6' if speech else '#C8D5D7', font=body)
            draw.rectangle((0, h-4, w, h), fill='#34525A')
            draw.rectangle((0, h-4, round(w*t/report['totals']['duration']), h), fill=pale)
            file = f"label-{i:05d}.png"
            canvas.save(work/file, compress_level=1)
            end = entries[i+1][0] if i+1<len(entries) else report['totals']['duration']
            listing.write(f"file {file}\noption framerate 1000\nduration {end-t:.6f}\n")
        listing.write(f"file {file}\noption framerate 1000\n")


def feed(shots, size, pipe):
    w, h = size
    for i, shot in enumerate(shots):
        n = shot['frames']
        progress = f"(1-cos(PI*on/{max(1,n-1)}))/2"
        if i % 2:
            progress = f"(1-{progress})"
        x, y = shot['pan']
        zoom = shot['zoom']
        vf = (f"scale={w*2}:{h*2}:force_original_aspect_ratio=decrease,"
              f"pad={w*2}:{h*2}:(ow-iw)/2:(oh-ih)/2:color=0x081013,"
              f"setsar=1,format=yuv444p,zoompan=z='{zoom}*(1+0.035*{progress})':"
              f"x='{x}*(iw-iw/zoom)':y='{y}*(ih-ih/zoom)':d={n}:s={w}x{h}:fps={FPS},format=yuv420p")
        sp.run([*ENCODER, '-filter_threads', '1', '-i', str(shot['path']), '-vf', vf, '-an',
                '-frames:v', str(n), '-threads', '1', '-f', 'rawvideo', '-'], stdout=pipe, check=True)


def board(run, mapping, font=None, name='storyboard.mp4', portrait=False):
    run = run.resolve()
    project = project_for(run)
    if project:
        if not run.is_relative_to(project/'生产记录') or not mapping.resolve().is_relative_to(project):
            raise ValueError("故事板仅在本项目生产记录内创建，图表须在项目中")
        rules = project/'PRODUCTION_RULES.md'
        if rules.exists():
            lock = re.search(r"<!-- VIDEO_FORMAT_LOCK -->\s*```json\s*(.*?)\s*```", rules.read_text(), re.S)
            if lock:
                video = json.loads(lock[1])
                portrait = video.get('orientation') == 'portrait'
                if not video.get('locked') or video.get('aspectRatio') != ('9:16' if portrait else '16:9'):
                    raise ValueError("请先核对剧级画幅")

    if Path(name).name != name or not name.lower().endswith('.mp4'):
        raise ValueError("请指定本目录内的 MP4 文件名")
    if not all(shutil.which(k) for k in ('ffmpeg', 'ffprobe')):
        raise RuntimeError("故事板需要 FFmpeg 和 ffprobe")
    dest = run/name
    receipt = dest.with_suffix('.json')
    if dest.exists() or receipt.exists():
        raise FileExistsError(f"保留已有 {name}，请另用 --name")
    report = json.loads((run/'report.json').read_text(encoding='utf-8'))
    wav = run/'readthrough.wav'
    if sha(wav) != report['outputs']['readthrough.wav']:
        raise ValueError("音频与报告不匹配")
    shots, frames = pictures(report, mapping, project)
    disk(run)
    with tempfile.TemporaryDirectory(dir=run) as temp:
        work = Path(temp)
        size = (540, 960) if portrait else (960, 540)
        overlays(report, work, size, font_path(font), shots)
        movie = work/'board.mp4'
        encode = [*ENCODER, '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{size[0]}x{size[1]}',
                  '-r', str(FPS), '-i', 'pipe:0', '-f', 'concat', '-safe', '0', '-i', str(work/'titles.ffconcat'),
                  '-i', str(wav), '-filter_complex_threads', '1',
                  '-filter_complex', f'[0:v][1:v]overlay=eof_action=repeat:format=yuv420,trim=end_frame={frames}[out]',
                  '-map', '[out]', '-map', '2:a:0', '-c:v', 'libx264', '-threads', '2', '-preset', 'veryfast',
                  '-crf', '23', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '112k', '-movflags', '+faststart', str(movie)]
        with sp.Popen(encode, stdin=sp.PIPE) as proc:
            try:
                feed(shots, size, proc.stdin)
            finally:
                proc.stdin.close()
            if proc.wait():
                raise RuntimeError('FFmpeg 合成失败，请核对解码器和图片')
        probe = json.loads(sp.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(movie)]))
        video = next(s for s in probe['streams'] if s['codec_type']=='video')
        audio = next(s for s in probe['streams'] if s['codec_type']=='audio')
        if int(video['nb_frames']) != frames or abs(float(audio['duration'])-report['totals']['duration']) > .05:
            raise ValueError(f"编码后帧数或时长与音频不符 {video['nb_frames']} / {frames}, {audio['duration']} / {report['totals']['duration']}")
        sp.run([*ENCODER, '-i', str(movie), '-f', 'null', '-'], check=True)
        for shot in shots:
            shot['path'] = os.path.relpath(shot['path'], run.resolve())
        metadata = dict(shots=shots, sha256=sha(movie), frames=frames, fps=FPS, size=size, bytes=movie.stat().st_size,
                        seconds=float(video['duration']), audioSeconds=float(audio['duration']), decoded=True)
        write_json(work/'info.json', metadata)
        movie.rename(dest)
        (work/'info.json').rename(receipt)
    print(name, frames, f"{FPS} fps", f"{metadata['bytes']/1024**2:.2f} MiB")
