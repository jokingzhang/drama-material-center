"""Schedule real PCM and transparent pause allowances on an integer sample clock."""
from __future__ import annotations

from collections import Counter
import wave

from audio import RATE, CHANNELS, WIDTH


def sec(frames):
    return round(frames/RATE, 6)


def clock(t):
    minutes, milliseconds = divmod(round(t*1000), 60000)
    return f"{minutes:02d}:{milliseconds/1000:06.3f}"


def stamp(t):
    hours, ms = divmod(round(t*1000), 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def subtitle_chunks(text, width=25):
    # Keep punctuation and every character exactly once, even across hard line breaks.
    pieces = []
    while len(text) > width:
        break_at = max((i+1 for i, ch in enumerate(text[:width]) if ch in "。，、；！？：,;!?\n"), default=0)
        if break_at < width//3:
            break_at = width
        pieces.append(text[:break_at])
        text = text[break_at:]
    if text:
        pieces.append(text)
    return pieces


def summarize(cues, budget):
    lines = [c for c in cues if c['type'] == 'line']
    frames = sum(c['samples'] for c in cues)
    duration = frames / RATE
    speech = sum(c['samples'] for c in lines)/RATE
    chars = sum(c['chars'] for c in lines)
    written = sum(c['samples'] for c in cues if c.get('method', '').startswith('script-'))/RATE
    turns = sum(c['samples'] for c in cues if c['type']=='turn')/RATE
    return dict(start=cues[0]['start'] if cues else None, end=cues[-1]['end'] if cues else None,
                budget=budget, speech=round(speech, 6), pauses=round(duration-speech, 6),
                writtenHolds=round(written, 6), turns=round(turns, 6),
                duration=round(duration, 6), delta=round(duration-budget, 6) if budget is not None else None,
                speechDelta=round(speech-budget, 6) if budget is not None else None,
                lines=len(lines), chars=chars, cps=round(chars/speech, 3) if speech else None)


def budget_sum(rows):
    return round(sum(r['budget'] for r in rows), 3) if all(r['budget'] is not None for r in rows) else None


def schedule(plan, gap=.25):
    if not 0 <= gap <= 60:
        raise ValueError("换人间隔须在 0 到 60 秒之间")
    timeline, captions = [], []
    frame = 0

    def add(cue, frames):
        nonlocal frame
        cue.update(start=sec(frame), end=sec(frame+frames), duration=sec(frames), samples=frames)
        timeline.append(cue)
        frame += frames

    last = None
    for cue in plan['cues']:
        if cue['type'] == 'line':
            if last and last['type']=='line' and gap:
                add(dict(type='turn', scene=cue['scene'], section=cue['section'], sourceLine=cue['sourceLine'],
                         text='', method='turn-gap'), round(gap * RATE))
            start = frame
            add(cue, cue['samples'])
            offset = 0
            for part in subtitle_chunks(cue['text']):
                a = start + round(offset*cue['samples']/len(cue['text']))
                offset += len(part)
                b = start + round(offset*cue['samples']/len(cue['text']))
                captions.append(dict(id=cue['id'], speaker=cue['speaker'], text=part, start=sec(a), end=sec(b)))
        else:
            add(cue, round(cue.get('pause', 0)*RATE))
        if cue['type'] != 'display':
            last = cue
    for part in plan['sections']:
        rows = [c for c in timeline if c['section'] == part['id']]
        if not rows:
            raise ValueError(f"{part['id']} 空时码段，请核对输入。")
        part.update(summarize(rows, part['budget']))
    for scene in plan['scenes']:
        parts = [r for r in plan['sections'] if r['scene'] == scene['id']]
        rows = [c for c in timeline if c['scene']==scene['id']]
        scene.update(summarize(rows, budget_sum(parts)))
    totals = summarize(timeline, budget_sum(plan['scenes']))
    plan.update(cues=timeline, captions=captions, totals=totals, sampleRate=RATE,
                gap=gap, sources=dict(Counter(c['origin'] for c in timeline if c['type']=='line')))
    if frame == 0:
        raise ValueError("整份剧本没有可输出的有效时间")
    return plan


def render(report, files, out):
    with wave.open(str(out/'readthrough.wav'), 'wb') as wav:
        wav.setparams((CHANNELS, WIDTH, RATE, 0, 'NONE', 'not compressed'))
        for cue in report['cues']:
            if cue['type'] == 'line':
                with wave.open(str(files[cue['id']]), 'rb') as clip:
                    wav.writeframesraw(clip.readframes(cue['samples']))
            else:
                left = cue['samples']
                while left:
                    n = min(left, RATE)
                    wav.writeframesraw(bytes(n * CHANNELS * WIDTH))
                    left -= n
    with (out/'readthrough.srt').open('x', encoding='utf-8') as f:
        for i, cap in enumerate(report['captions'], 1):
            f.write(f"{i}\n{stamp(cap['start'])} --> {stamp(cap['end'])}\n{cap['text']}\n\n")


def markdown(report):
    def co(n, plus=False):
        return '—' if n is None else (f"{n:+.3f}" if plus else f"{n:.3f}")

    def cell(s):
        return s.replace('|', '｜').replace('\n', ' ')

    def table(rows):
        out = ['| 场次或分段 | 围读起点 | 句数 | 字数 | 字/秒 | 预算 | 净对白 | 净差 | 停顿 | 围读 | 含停差 |',
               '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for r in rows:
            label = r['id'] + '　' + cell(r['title'])
            out.append(f"| {label} | {clock(r['start'])} | {r['lines']} | {r['chars']} | {co(r['cps'])} | "
                       f"{co(r['budget'])} | {co(r['speech'])} | {co(r['speechDelta'], True)} | {co(r['pauses'])} | "
                       f"{co(r['duration'])} | {co(r['delta'], True)} |")
        return out

    total = report['totals']
    over = sorted((r for r in report['scenes'] if (r['delta'] or 0) > 0),
                  key=lambda r: r['delta'], reverse=True)
    md = [f"# 围读诊断 · {report['script']}", "",
          f"全文 {total['lines']} 句，{len(report['voices'])} 个说话人。"
          f"原速对白 {total['speech']:.3f} 秒，停顿 {total['pauses']:.3f} 秒，围读 {total['duration']:.3f} 秒。",
          "", "单位为秒，正差为超时，负差为余额。对白按 WAV 的 PCM 采样数实测，停顿为排演假设。画面与声音可以重叠，不能直接据围读长度锁成片。", ""]
    for row in over:
        md.append(f"- **{row['id']}**　对白 {row['speech']:.3f}，相对预算 {row['speechDelta']:+.3f}。"
                  f"另计动作和交接 {row['pauses']:.3f}，其中明写时长 {row['writtenHolds']:.3f}。"
                  f"围读 {row['duration']:.3f}，超 {row['delta']:.3f}。")
    md += ["", "## 逐场", "", *table(report['scenes'] + [dict(id='整集', title='', **total)]), "",
           "## 分段", "", *table(report['sections']), "", "## 口径", "",
           "- 时码以分段标题为准，缺时码则预算和差额留空。字数只计文字、字母和数字，字速按净对白测算。",
           f"- 显式秒数和配置秒数优先。未注明的每行动作按 0.35 秒加每字 0.02 秒预留，上限 2.5 秒。连续两句间留 {report['gap']:.2f} 秒，动作后不另叠。屏显和说明不发声。",
           "- 未加速，未自动补足预算。SRT 逐句锚定音频，长句内部按文本占比分段，非逐字对齐。完整动作、分配方式、音色、原始行号、音频哈希见 report.json。",
           "- [围读 WAV](readthrough.wav)　[字幕 SRT](readthrough.srt)　[结构化时间线](report.json)", ""]
    if report['warnings']:
        md += ["## 待核", "", *['- '+w for w in report['warnings']], ""]
    md += ["## 逐句定位", "", "| 行号 | 编号 | 说话人 | 围读起点 | 净秒 | 原文 |", "|---|---|---|---|---:|---|"]
    for c in report['cues']:
        if c['type']=='line':
            md.append(f"| L{c['sourceLine']} | {c['id']} | {cell(c['speaker'])} | {clock(c['start'])} | {c['duration']:.3f} | {cell(c['text'])} |")
    return '\n'.join(md) + '\n'
