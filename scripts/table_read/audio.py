"""Content-addressed SAMI speech, with an entirely offline path for existing WAVs."""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import wave

RATE = 48000
CHANNELS = 2
WIDTH = 2
# Tail and lead silence only. No tempo, rate, pitch or dynamic pause compression.
EDGE = ('silenceremove=start_periods=1:start_silence=0.056:start_threshold=-48dB:start_duration=0.006,'
        'areverse,silenceremove=start_periods=1:start_silence=0.084:start_threshold=-48dB:start_duration=0.006,'
        'areverse,aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo')


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write_json(path, data):
    with path.open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write('\n')


def disk(path):
    if shutil.disk_usage(path).free <= 15 * 1024 ** 3:
        raise RuntimeError("可写卷剩余空间不足 15 GiB，暂停创建新媒体。")


def samples(path):
    with wave.open(str(path), 'rb') as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (RATE, CHANNELS, WIDTH):
            raise ValueError(f"音频规格不符 {path.name}")
        n = f.getnframes()
        if n <= 0 or len(f.readframes(n)) != n * CHANNELS * WIDTH:
            raise ValueError(f"音频损坏 {path.name}")
        return n


def normalize(raw, output):
    """Measure integrated loudness with padding, apply one fixed gain with headroom."""
    decode = ['ffmpeg', '-hide_banner', '-v', 'info', '-nostdin', '-xerror', '-i', str(raw)]
    info = sp.run([*decode, '-af', EDGE + ',apad=pad_dur=0.45,loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json',
                   '-f', 'null', '-'], capture_output=True, text=True, check=True).stderr
    stat = json.loads(info[info.rfind('{'):info.rfind('}')+1])
    peak, loud = float(stat['input_tp']), float(stat['input_i'])
    gain = min(-16-loud, -1.5-peak)
    if not math.isfinite(gain):
        raise ValueError('音色输出无可测声音')
    sp.run([*decode, '-v', 'error', '-af', EDGE+f',volume={gain}dB',
            '-ac', '2', '-ar', '48000', '-c:a', 'pcm_s16le', str(output)], check=True)
    return dict(gainDb=round(gain, 3), measuredLUFS=stat['input_i'], measuredPeak=stat['input_tp'])


def client():
    # Load only on a cache miss. The shared adapter reads Jianying's own settings locally.
    base = Path(__file__).resolve().parents[2]
    root = Path(os.environ.get('JY_SKILL_ROOT') or base/'.agents/skills/jianying-editor')
    folder = root.resolve()/'scripts'
    if not (folder/'universal_tts.py').is_file():
        raise RuntimeError("未找到剪映 SAMI 适配器。请指定 JY_SKILL_ROOT 或离线 WAV。")
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    try:
        from universal_tts import generate_voice_with_meta
    except ImportError as error:
        raise RuntimeError("SAMI 依赖不齐，请使用剪映 Python 环境或离线 WAV。") from error
    return generate_voice_with_meta


async def synthesize(cue, target):
    provider = client()
    # Client debugging may include device identifiers. Never write it to disk or console.
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        actual, backend = await provider(cue['text'], str(target), speaker=cue['voice'],
                                         backend='sami', allow_fallback=False, sami_retries=3)
    if not actual or backend != 'sami' or not target.is_file():
        raise RuntimeError(f"{cue['id']} SAMI 无回执，未换音色。可重试或用 --wav-dir 提供对应 WAV。")


def existing(folder, cue):
    key = cue['key']
    path = folder/f"{key}.wav"
    sidecar = path.with_suffix('.json')
    if path.is_symlink() or sidecar.is_symlink():
        raise ValueError('不接受音频缓存软链接')
    if sidecar.exists():
        info = json.loads(sidecar.read_text(encoding='utf-8'))
        if info.get('key') != key or not path.exists() or sha(path) != info.get('sha256'):
            raise ValueError(f"{cue['id']} 缓存哈希不符，保留原件，另选 --cache 目录。")
        if info.get('backend') != 'sami':
            raise ValueError(f"{cue['id']} 非 SAMI 缓存，请核实音源。")
        return path
    return None


async def audio_for(cue, cache, engine, wav_dir=None):
    """Keep imported WAVs distinct from SAMI cache entries."""
    key = cue['key']
    target = cache/f'{key}.wav'
    info = {}
    path = existing(cache, cue)
    if path:
        origin = 'sami-cache'
    elif wav_dir and (path := existing(wav_dir, cue)):
        origin = 'sami-import'
        # Copy only verified WAV and receipt into this run's cache.
        if target.exists():
            raise ValueError(f"{cue['id']} 缓存文件缺少凭据，请另选目录。")
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            wav = Path(temp)/'import.wav'
            shutil.copyfile(path, wav)
            samples(wav)
            receipt = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
            if sha(wav) != receipt['sha256']:
                raise ValueError(f"{cue['id']} 导入音频损坏")
            info = {k: receipt[k] for k in ('key', 'backend', 'sha256', 'oggSha256') if k in receipt}
            publish(wav, target, info)
        path = target
    elif wav_dir and any((wav_dir/name).is_file() for name in (target.name, cue['id']+'.wav')):
        raw = next(wav_dir/name for name in (target.name, cue['id']+'.wav') if (wav_dir/name).is_file())
        if raw.is_symlink():
            raise ValueError('不接受外部软链接音源')
        origin = 'wav-key' if raw.name == target.name else 'wav-id'
        raw_sha = sha(raw)
        path = cache/f"import-{raw_sha}.wav"
        if not path.exists():
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                wav = Path(temp)/'pcm.wav'
                # A human's WAV may contain intentional silence. Preserve both ends.
                sp.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(raw),
                        '-ar', str(RATE), '-ac', str(CHANNELS), '-c:a', 'pcm_s16le', str(wav)], check=True)
                samples(wav)
                publish(wav, path, dict(key=raw_sha, backend=origin, sha256=sha(wav)))
        meta = json.loads(path.with_suffix('.json').read_text())
        if meta['key'] != raw_sha or meta['sha256'] != sha(path):
            raise ValueError(f"{cue['id']} WAV 转码缓存哈希不符")
    elif engine == 'offline':
        raise ValueError(f"离线缺少 {cue['id']}，文件名应为 {target.name} 或 {cue['id']}.wav")
    else:
        origin = 'sami'
        path = target
        if target.exists():
            raise ValueError(f"{cue['id']} 缓存缺少凭据，请另选目录。")
        with tempfile.TemporaryDirectory(dir=cache) as temp:
            raw, wav = Path(temp)/'take.ogg', Path(temp)/'take.wav'
            await synthesize(cue, raw)
            info = normalize(raw, wav)
            info.update(sha256=sha(wav), oggSha256=sha(raw), backend='sami', key=key, samples=samples(wav))
            publish(wav, path, info)
    return path, dict(origin=origin, samples=samples(path), sha256=sha(path))


def publish(wav, path, meta):
    # Both files are prepared on the destination filesystem first.
    tmp = wav.with_suffix('.json')
    write_json(tmp, meta)
    if path.exists() or path.with_suffix('.json').exists():
        raise FileExistsError(path.name)
    wav.rename(path)
    tmp.rename(path.with_suffix('.json'))


async def prepare(plan, cache, engine='offline', wav_dir=None):
    cache.mkdir(parents=True, exist_ok=True)
    files = {}
    for cue in plan['cues']:
        if cue['type'] != 'line':
            continue
        disk(cache)
        path, meta = await audio_for(cue, cache, engine, wav_dir)
        files[cue['id']] = path
        cue.update(meta)
        print(cue['id'], cue['speaker'], cue['origin'], f"{cue['samples']/RATE:.3f}s", flush=True)
    return files
