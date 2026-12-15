#!/usr/bin/env python3
"""Script-only table reads and optional FFmpeg motion boards."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

from audio import RATE, WIDTH, CHANNELS, disk, prepare, sha, write_json
from script_parser import parse
from timeline import markdown, render, schedule
from storyboard import board, project_for

MEDIA = ('readthrough.wav', 'readthrough.srt', 'report.md', 'report.json')


def options():
    parser = argparse.ArgumentParser(description='剧本围读 · 周期内只合成内容变化的台词')
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name, help_text in [('plan', '离线检查场次和逐句音色'), ('read', '生成 WAV、SRT、逐场报告')]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument('script', type=Path, help='Markdown 剧本')
        p.add_argument('--config', type=Path, help='角色音色、行内对白和动作秒数 JSON')
        if name == 'plan':
            p.add_argument('--output', type=Path, help='另存 JSON 便于离线配音，默认标准输出')
        else:
            p.add_argument('--out', type=Path, required=True, help='本次新目录，禁止覆盖原有输出')
            p.add_argument('--engine', choices=['offline', 'sami'], default='offline', help='默认仅本地，sami 仅发送未命中句')
            p.add_argument('--cache', type=Path, help='可复用缓存目录，默认本次目录内 cache')
            p.add_argument('--wav-dir', type=Path, help='已有 WAV，文件名为哈希或 D001.wav')
            p.add_argument('--gap', type=float, default=.25, help='相邻话轮间隔秒数')
            p.add_argument('--images', type=Path, help='另做故事板的原文行号 → 图片路径 JSON')
            p.add_argument('--font', type=Path, help='支持中文的字体文件，用于故事板')
    b = sub.add_parser('board', help='已有围读上单独挂图，不会调用语音服务')
    b.add_argument('run', type=Path, help='围读输出目录')
    b.add_argument('--images', type=Path, required=True, help='原文行号 → 图片相对路径 JSON')
    b.add_argument('--font', type=Path)
    b.add_argument('--name', default='storyboard.mp4', help='同目录新 MP4 文件名')
    r = sub.add_parser('run', help='按本地 JSON 配方复跑，每次新建版本目录')
    r.add_argument('preset', type=Path)
    r.add_argument('--engine', choices=['offline', 'sami'], default='offline')
    return parser


def check_scope(script, out, cache, imports):
    project = project_for(script)
    if project is None:
        if any(p and project_for(p) for p in (out, cache)):
            raise ValueError('外部剧本不能直接写入其他项目')
        return
    for p in (out, cache):
        if p and not p.resolve().is_relative_to(project/'生产记录'):
            raise ValueError('项目剧本仅可输出到同项目生产记录目录')
    for p in imports:
        if p and not p.resolve().is_relative_to(project):
            raise ValueError('项目输入必须来自同一项目')


def replay(preset, engine):
    root = preset.resolve().parent
    job = json.loads(preset.read_text(encoding='utf-8-sig'))
    def relative(key):
        val = job.get(key)
        if val is None:
            return None
        if Path(val).is_absolute():
            raise ValueError("配方请使用相对路径")
        return (root/val).resolve()
    script, cfg, images = (relative(k) for k in ('script','config','images'))
    cache, wav_dir = relative('cache'), relative('wavDir')
    if script is None:
        raise ValueError('配方缺少 script')
    check_scope(script, root, cache, (cfg, wav_dir, images))
    if job.get('scriptSha256') and sha(script) != job['scriptSha256']:
        raise ValueError("源稿与配方不符，先重新检查字幕和场图行号")
    plan = load(script, cfg)
    for w in plan['warnings']:
        print(w, file=sys.stderr)
    number = 2
    while (target := root/f'replay-v{number:02d}').exists():
        number += 1
    print('本次输出', target.name)
    read(plan, target, cache or root/'cache', engine, wav_dir, float(job.get('gap', .25)))
    if images:
        board(target, images, relative('font'))
    return target


def load(script, config):
    settings = json.loads(config.read_text(encoding='utf-8-sig')) if config else {}
    digest = sha(script)
    if settings.get('scriptSha256', digest) != digest:
        raise ValueError('配置绑定的剧本已变，先核对行内对白和动作秒数。')
    plan = parse(script.read_text(encoding='utf-8-sig'), settings)
    return dict(script=script.name, scriptSha256=digest, configSha256=sha(config) if config else None, **plan)


def read(plan, out, cache, engine, wav_dir, gap):
    out.mkdir(parents=True, exist_ok=True)
    if any((out/k).exists() for k in MEDIA):
        raise FileExistsError("输出已存在，请另取新目录并用 --cache 指向已用缓存。")
    if not 0 <= gap <= 60:
        raise ValueError("话轮间隔秒数无效")
    if wav_dir and not wav_dir.is_dir():
        raise FileNotFoundError("WAV 目录不存在")
    if not shutil.which('ffmpeg'):
        raise RuntimeError('需要 FFmpeg，请检查 PATH')
    disk(out)
    audio = asyncio.run(prepare(plan, cache or out/'cache', engine, wav_dir))
    report = schedule(plan, gap)
    needed = int(report['totals']['duration'] * RATE) * CHANNELS * WIDTH
    if needed >= 2**32-44 or shutil.disk_usage(out).free <= 15*1024**3 + needed:
        raise RuntimeError('预计 WAV 超过可写范围，请分集或更换磁盘。')
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        dest = Path(tmp)
        render(report, audio, dest)
        with wave.open(str(dest/MEDIA[0]), 'rb') as f:
            if f.getnframes() != sum(c['samples'] for c in report['cues']):
                raise ValueError('围读采样数与原台词/停顿不符')
        report['outputs'] = {k: sha(dest/k) for k in MEDIA[:2]}
        (dest/'report.md').write_text(markdown(report), encoding='utf-8')
        write_json(dest/'report.json', report)
        for key in MEDIA:
            (dest/key).rename(out/key)
    print(json.dumps(dict(totals=report['totals'], sources=report['sources']), ensure_ascii=False))
    return report


def main(argv=None):
    args = options().parse_args(argv)
    if args.cmd == 'run':
        return replay(args.preset, args.engine)
    if args.cmd == 'board':
        board(args.run, args.images, args.font, args.name)
        return
    plan = load(args.script, args.config)
    if args.cmd == 'plan':
        check_scope(args.script, args.output, None, (args.config,))
        if args.output:
            write_json(args.output, plan)
        else:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    check_scope(args.script, args.out, args.cache, (args.config, args.wav_dir, args.images))
    for warning in plan['warnings']:
        print(warning, file=sys.stderr)
    read(plan, args.out, args.cache, args.engine, args.wav_dir, args.gap)
    if args.images:
        board(args.out, args.images, args.font)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError, wave.Error) as exc:
        sys.exit(f"围读未完成　{exc}")
