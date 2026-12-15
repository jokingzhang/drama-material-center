"""Synthetic fixtures only. No login, network, or existing workspace required."""
from __future__ import annotations

import asyncio
from contextlib import redirect_stdout
from io import StringIO
import json
import math
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent))

import audio
import cli
from script_parser import parse, timing
from storyboard import pictures
from timeline import schedule, stamp, subtitle_chunks

SAMPLE = """# 测试稿
> 导读
## 9-1 南站
### 00:00–00:05 站台
△ 安静了两秒。
**甲**（低声）
站在这儿，别走。

**乙**
我在等人。
### 00:05–00:08 收尾
△ 甲转身：“走吧。”
△ 屏幕写着：“未开通。”
> **再试一次**
## 9-2 车厢
### 00:08–00:10 到站
△ 车门合拢。
"""
CAST = {"voices": {"甲": "v1", "乙": "v2"}, "inline": {"13": False}}


def plan():
    return dict(script='sample.md', **parse(SAMPLE, CAST))


def write_wave(path, rate=16000, frames=8000):
    with wave.open(str(path), 'wb') as f:
        f.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        f.writeframes(b''.join(struct.pack('<h', int(6000 * math.sin(2*math.pi*360*i/rate))) for i in range(frames)))


class ScriptTests(unittest.TestCase):
    def test_story_clock_is_not_elapsed_time(self):
        p = parse("## 8-1 夜班 · 周四 22:15–22:40\n### 00:00–00:45 车站\n"
                  "△ 风声。\n## 8-2 车厢 23:10–23:55\n### 00:45–01:02 上车\n"
                  "△ 关门。\n## 8-3 终点 · 次日 00:01–01:00\n△ 到站。\n"
                  "## 8-4 片尾 01:02–01:05\n△ 闭幕。")
        self.assertEqual([s["budget"] for s in p["sections"]], [45, 17, None, 3])
        self.assertFalse(p["warnings"])

    def test_cues(self):
        p = plan()
        lines = [c for c in p['cues'] if c['type']=='line']
        self.assertEqual([x['sourceLine'] for x in lines], [7,10,12])
        self.assertEqual([x['text'] for x in lines], ['站在这儿，别走。','我在等人。','走吧。'])
        self.assertEqual(lines[0]['direction'], '（低声）')
        self.assertEqual(lines[-1]['voice'], 'v1')
        self.assertFalse(p['warnings'])
        self.assertEqual([r['budget'] for r in p['sections']], [5,3,2])
        for c in lines:
            c['samples'] = audio.RATE
            c['origin'] = 'test'
        r = schedule(p)
        self.assertEqual(r['totals']['speech'], 3)
        self.assertEqual(r['totals']['turns'], .25)
        self.assertEqual(r['totals']['writtenHolds'], 2)
        self.assertEqual(r['scenes'][0]['budget'], 8)
        self.assertEqual(r['scenes'][1]['speech'], 0)
        self.assertIsNone(r['scenes'][1]['cps'])
        self.assertEqual(r['captions'][0]['start'], 2)
        self.assertEqual(r['captions'][1]['start'], 3.25)
        self.assertEqual(r['totals']['duration'], r['totals']['end'])

    def test_screen_text_and_appendix(self):
        p = parse("### 场次 10-2｜走廊\n**场次过渡（切）**：室内。\n**人物**：好多人\n**甲**：一句！\n"
                  "△ 牌子写着：“返回”\n### 逐字台词清单\n**甲**：一句！\n")
        self.assertEqual(list(p['voices']), ['甲'])
        self.assertEqual(sum(c['type']=='line' for c in p['cues']), 1)
        self.assertIsNone(p['sections'][0]['budget'])

    def test_declared_timing(self):
        self.assertEqual(timing('【0.3 秒硬切】')[0], .3)
        self.assertEqual(timing('1.5s–3.2s')[0], 1.7)
        self.assertEqual(timing('安静了两秒')[0], 2)
        p = parse(SAMPLE, dict(CAST, actionSeconds={'5':1.23}))
        self.assertEqual(p['cues'][0]['pause'], 1.23)
        with self.assertRaises(ValueError):
            parse(SAMPLE, dict(CAST, actionSeconds={'111':1.23}))

    def test_windows_and_errors(self):
        p = parse(SAMPLE.replace('00:05–00:08','00:04–00:08'), CAST)
        self.assertTrue(any('-1.000' in w for w in p['warnings']))
        with self.assertRaises(ValueError):
            parse(SAMPLE.replace("00:05–00:08","00:06–00:04"), CAST)
        with self.assertRaises(ValueError):
            parse('### 时间未知')
        with self.assertRaises(ValueError):
            parse('## S01 场景\n**甲**（开口）\n△ 阳光落下')

    def test_markdown_and_multiple_quotes(self):
        p = parse("## 1-2 送行\n△ 他说：“走。”她说：“嗯。”\n**丙**\n**再见！**\n",
                  {'inline':{'2':['甲','乙']}})
        self.assertEqual([c['text'] for c in p['cues'] if c['type']=='line'], ['走。','嗯。','再见！'])

    def test_subtitle_roundtrip(self):
        s = "有十颗、二十颗、三十颗！" * 6 + "……"
        chunks = subtitle_chunks(s)
        self.assertEqual(''.join(chunks), s)
        self.assertLessEqual(max(map(len,chunks)), 25)
        self.assertEqual(stamp(59.9999), '00:01:00,000')
        self.assertEqual(stamp(3601.2), '01:00:01,200')

    def test_same_text_cache_id_stable_across_reorder(self):
        p = parse("## S01\n**甲**：好。\n**乙**：好。", CAST.copy() | {'inline':{}})
        a, b = p['cues']
        self.assertNotEqual(a['key'], b['key'])
        q = parse("## S01\n**乙**：好。\n**甲**：好。", {'voices':CAST['voices']})
        self.assertEqual(a['key'], q['cues'][1]['key'])


@unittest.skipUnless(shutil.which('ffmpeg'), '需要 FFmpeg')
class ReaderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.d = Path(folder.name)
        self.cache = self.d/'cache'
        for i in range(1,4):
            write_wave(self.d/f'D{i:03d}.wav')
        self.wd = self.d/'read'
        self.quiet = redirect_stdout(StringIO())
        self.quiet.__enter__()
        self.addCleanup(self.quiet.__exit__, None, None, None)

    def test_exact_cache(self):
        notes = []
        async def mock_sami(cue, target):
            notes.append(cue['text'])
            write_wave(target)
        def go(text):
            p = parse(text, {'voices':CAST['voices']})
            return asyncio.run(audio.prepare(p, self.cache, 'sami'))
        original = "## S01\n"+"\n".join(f"**甲**：第{i}句" for i in range(5))
        edited = original.replace('第0句','A').replace('第3句','B').replace('第4句','C')
        with patch('audio.synthesize', new=mock_sami):
            go(original)
            self.assertEqual(len(notes),5)
            notes.clear()
            files=go(edited)
            self.assertEqual(notes,['A','B','C'])
            notes.clear()
            go(edited)
            self.assertEqual(notes,[])
            files['D001'].write_bytes(b'X')
            with self.assertRaises(ValueError):
                go(edited)

    def test_offline_no_network(self):
        with patch('audio.client', side_effect=AssertionError('离线错误联网')):
            r=cli.read(plan(),self.wd,self.cache,'offline',self.d,.25)
        self.assertEqual(r['totals']['speech'],1.5)
        self.assertEqual(audio.samples(self.wd/'readthrough.wav'),round(r['totals']['duration']*audio.RATE))
        self.assertIn('00:00:02,000 --> 00:00:02,500',(self.wd/'readthrough.srt').read_text())
        self.assertIn('逐场',(self.wd/'report.md').read_text())
        self.assertEqual(r['sources'], {'wav-id':3})
        with self.assertRaises(FileExistsError):
            cli.read(plan(),self.wd,self.cache,'offline',self.d,.25)

    def test_missing_offline_and_scope(self):
        with self.assertRaises(ValueError):
            cli.read(plan(),self.wd,self.cache,'offline',None,.25)
        self.assertFalse((self.wd/'readthrough.wav').exists())
        (self.d/'project.json').write_text('{}')
        (self.d/'library').mkdir()
        with self.assertRaises(ValueError):
            cli.check_scope(self.d/'library/sample.md',self.d/'library',None,())

    def test_map(self):
        r = cli.read(plan(),self.wd,self.cache,'offline',self.d,.25)
        (self.d/'sample.jpg').touch()
        m=self.d/'mapping.json'
        m.write_text('{"5":"sample.jpg","10":"sample.jpg"}')
        shots, frames=pictures(r,m)
        self.assertEqual(shots[0]['frame'],0)
        self.assertEqual(sum(item['frames'] for item in shots),frames)
        m.write_text('{"10":"sample.jpg"}')
        with self.assertRaises(ValueError):
            pictures(r,m)

    def test_offline_preset(self):
        (self.d/'test.md').write_text(SAMPLE)
        (self.d/'cast.json').write_text(json.dumps(CAST))
        preset=self.d/'job.json'
        preset.write_text('{"script":"test.md","config":"cast.json","wavDir":"."}')
        first=cli.main(['run',str(preset)])
        second=cli.main(['run',str(preset)])
        self.assertNotEqual(first,second)
        self.assertEqual(audio.sha(first/'readthrough.wav'),audio.sha(second/'readthrough.wav'))

    @unittest.skipUnless(shutil.which('ffprobe'), '需要 ffprobe')
    def test_motion_board(self):
        try:
            from PIL import Image
            from storyboard import board, font_path
            font_path(None)
        except (ImportError, ValueError):
            self.skipTest('需要 Pillow 和中文字体')
        cli.read(plan(),self.wd,self.cache,'offline',self.d,.25)
        for i,color in enumerate(['#923847','#456D78']):
            Image.new('RGB',(160,90),color).save(self.d/f'{i}.png')
        m=self.d/'mapping.json'
        m.write_text('{"5":"0.png","10":{"image":"1.png","zoom":1.3,"pan":[1,0]}}')
        board(self.wd,m)
        record=json.loads((self.wd/'storyboard.json').read_text())
        self.assertTrue(record['decoded'])
        self.assertEqual(record['size'],[960,540])
        self.assertLess(abs(record['seconds']-record['audioSeconds']),1/12)


if __name__ == '__main__':
    unittest.main()
