"""Local tests using synthetic fixtures only."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw

import cli
import plates
from lettering import Fonts, inkline, put


def fixture():
    return {
        'version':'v01', 'sources':{}, 'ink':'#770022','nightInk':'#ffefcf',
        'titles':{'EP01':'第一集：测试'},
        'paper':{'episode':'EP01','caption':'测试','lines':['甲','乙','丙']},
        'photo':{'episode':'EP01','signers':['甲','乙','丙','丁'],'date':'某年','text':'题字'},
        'roster':{'episode':'EP01','caption':'测试','columns':['甲','乙','丙','丁'],
                  'rows':20,'fill':{'1':['名字','','']}},
        'exam':{'questions':[['求极限','lim','1','x']] + [['求导','plain','y = x']] * 4,
                'variants':[{'episode':'EP01','name':'','title':'测试','copy':False,'score':80,
                             'answers':['A','B','C','D','E'],'marks':['X','V','V','V','V']}]}}


class Guards(unittest.TestCase):
    def test_safe_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            for bad in ('../escape','abc/../../escape','/tmp/notlocal'):
                with self.assertRaises(ValueError):
                    cli.safe_path(base,bad)
            (base/'linked').symlink_to(base,target_is_directory=True)
            with self.assertRaises(ValueError):
                cli.safe_path(base,'linked/a.png')

    def test_no_replace_and_disk_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            with patch.object(cli.shutil,'disk_usage') as usage:
                usage.return_value.free=cli.MARGIN
                with self.assertRaises(ValueError):
                    cli.publish(folder,'new.png',b'a')
                usage.return_value.free=cli.MARGIN+500
                cli.publish(folder,'new.png',b'a')
                with self.assertRaises(FileExistsError):
                    cli.publish(folder,'new.png',b'b')
            self.assertEqual((folder/'new.png').read_bytes(),b'a')

    def test_validate_filename_tokens(self):
        for version in ('v1','v01/sub','/prefix','v01.'):
            cfg=fixture()
            cfg['version']=version
            with self.assertRaises(ValueError):
                cli.validate(cfg)
        cfg=fixture()
        cfg['titles']={'../../foo':'test'}
        with self.assertRaises(ValueError):
            cli.validate(cfg)

    def test_duplicate_scores_and_missing_rows(self):
        cfg=fixture()
        cfg['exam']['variants']*=2
        with self.assertRaises(ValueError):
            cli.validate(cfg)
        cfg=fixture()
        cfg['paper']['lines']=[]
        with self.assertRaises(ValueError):
            cli.validate(cfg)

    def test_outline_crosscheck(self):
        cfg=fixture()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/'source.md'
            path.write_text('## EP01\n第一集：测试\n甲乙丙\n题字\n## EP02\n第二集：测试\n')
            cfg['sources']['outline']={'path':path.name,'sha256':cli.sha(path.read_bytes())}
            self.assertEqual(cli.sources(root,cfg)['outline'],path)
            cfg['titles']['EP01']='第二集：测试'
            with self.assertRaisesRegex(ValueError,'title'):
                cli.sources(root,cfg)
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'Changed input'):
                cli.sources(root,cfg)

    def test_hidden_flattening(self):
        for alpha in [0,255]:
            blob=cli.encode(Image.new('RGBA',(20,20),(22,44,66,alpha)))
            with self.assertRaisesRegex(ValueError,'alpha'):
                cli.inspect(blob,'title')

    def test_q1_drift_detection(self):
        with self.assertRaisesRegex(ValueError,'pixel'):
            cli.check_rows([dict(kind='exam',q1Sha256=x) for x in ['a','b']])


class Typesetting(unittest.TestCase):
    def setUp(self):
        self.cfg=fixture()
        self.fonts=Fonts()

    def test_repeatable_ink(self):
        img=inkline(self.fonts,'行书','pen',73,'navy')
        self.assertEqual(img.tobytes(),inkline(self.fonts,'行书','pen',73,'navy').tobytes())

    def test_reject_missing_character_and_overflow(self):
        with self.assertRaisesRegex(ValueError,'cannot print'):
            self.fonts.checked('print','\u0378',40)
        with self.assertRaisesRegex(ValueError,'fit'):
            put(Image.new('RGBA',(25,25)),Image.new('RGBA',(90,90)),(12,12))

    def test_reject_missing_signers(self):
        self.cfg['photo']['signers'].pop()
        with self.assertRaisesRegex(ValueError,'four'):
            plates.sign(self.fonts,Image.new('RGB',(600,400)),self.cfg['photo'])

    def test_column_and_row_limits(self):
        self.cfg['roster']['fill']['21']=['name','','']
        with self.assertRaisesRegex(ValueError,'row'):
            plates.roster(self.fonts,self.cfg['roster'],True)

    def test_reject_q1_override_and_out_of_range_score(self):
        cfg=self.cfg['exam']
        row=cfg['variants'][0]
        with self.assertRaisesRegex(ValueError,'Q2'):
            plates.exam(self.fonts,cfg,{**row,'override':{'1':['求导','plain','y']}})
        with self.assertRaisesRegex(ValueError,'Score'):
            plates.exam(self.fonts,cfg,{**row,'score':101})

    def test_independent_marks_identical_q1(self):
        cfg=self.cfg['exam']
        row=cfg['variants'][0]
        other=copy.deepcopy(row)
        other.update(score=90,copy=True,marks=['V']*5)
        a,b=[plates.exam(self.fonts,cfg,x) for x in (row,other)]
        self.assertEqual(a.crop(cli.Q1_BOX).tobytes(),b.crop(cli.Q1_BOX).tobytes())
        self.assertNotEqual(a.tobytes(),b.tobytes())

    def test_score_ink_local_to_photocopy_header(self):
        cfg = self.cfg['exam']
        row = {**cfg['variants'][0], 'score':100, 'copy':True}
        before = plates.exam(self.fonts,cfg,row)
        after = plates.exam(self.fonts,cfg,{**row,'scoreInk':'#b0122a'})
        left,top,right,bottom = ImageChops.difference(before,after).getbbox()
        self.assertGreater(left,1974)
        self.assertLessEqual(bottom,342)
        self.assertEqual(before.crop(cli.Q1_BOX).tobytes(),after.crop(cli.Q1_BOX).tobytes())
        self.assertIn((176,18,42),{rgb for _,rgb in after.crop((left,top,right,bottom)).getcolors(200000)})

    def test_invalid_score_ink(self):
        cfg = self.cfg['exam']
        with self.assertRaisesRegex(ValueError,'scoreInk'):
            plates.exam(self.fonts,cfg,{**cfg['variants'][0],'scoreInk':'#ffaa'})

    def test_single_line_note(self):
        cfg = self.cfg['paper']
        lines = [''.join(cfg['lines'])]
        _,_,back,ink,proof = plates.snapshots(self.fonts,{**cfg,'lines':lines})
        left,top,right,bottom = ink.getchannel('A').getbbox()
        self.assertLess(bottom-top,200)
        self.assertEqual(Image.alpha_composite(back.convert('RGBA'),ink).convert('RGB').tobytes(),
                         proof.tobytes())

    def test_replaceable_windows_and_non_destructive_ink(self):
        frame,slot,back,ink,proof=plates.snapshots(self.fonts,self.cfg['paper'])
        for layer,box in [(frame,(55,56,1745,1144)),(slot,(55,53,585,583))]:
            self.assertIsNone(layer.getchannel('A').crop(box).getbbox())
        same=Image.alpha_composite(back.convert('RGBA'),ink).convert('RGB')
        self.assertEqual(same.tobytes(),proof.tobytes())

    def test_full_job_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for key,size in [('wordmark',(1920,1080)),('lettering',(2172,724)),('photo',(600,400))]:
                im=Image.new('RGBA',size)
                ImageDraw.Draw(im).rectangle((60,120,190,221),fill='white')
                path=root/(key+'.png')
                im.save(path)
                self.cfg['sources'][key]={'path':path.name,'sha256':cli.sha(path.read_bytes())}
            config=root/'input.json'
            config.write_text(json.dumps(self.cfg))
            out='生产记录/tests/all/job'
            with self.assertRaisesRegex(ValueError,'Expected'):
                cli.render(root,config,'library/tests/all/job')
            with patch.object(cli.shutil,'disk_usage') as usage:
                usage.return_value.free=cli.MARGIN*2
                self.assertEqual(cli.render(root,config,out),14)
                job=root/out
                original=(job/'manifest.json').read_bytes()
                patch_data=dict(version='v02',baseSha256=cli.sha(original),
                                exam=dict(episode='EP01',score=80,scoreInk='#704030'),
                                paper=dict(lines=['甲乙丙']))
                (job/'changes.json').write_text(json.dumps(patch_data))
                self.assertEqual(cli.revise(root,out,'changes.json'),3)
                self.assertEqual(cli.revise(root,out,'changes.json',check=True),3)
                self.assertEqual((job/'manifest.json').read_bytes(),original)
                self.assertEqual(cli.verify(job),14)
                with self.assertRaisesRegex(ValueError,'fresh'):
                    cli.revise(root,out,'changes.json')
                (job/'wrong.json').write_text(json.dumps({**patch_data,'paper':{'lines':['错']}}))
                with self.assertRaisesRegex(ValueError,'Reflow'):
                    cli.revise(root,out,'wrong.json')
            with self.assertRaisesRegex(ValueError,'empty'):
                cli.render(root,config,out)
            png=next((root/out).glob('*WORDMARK*.png'))
            self.assertEqual(png.read_bytes(),(root/'wordmark.png').read_bytes())
            png.write_bytes(b'corruption')
            with self.assertRaisesRegex(ValueError,'Changed file'):
                cli.verify(root/out)


if __name__=='__main__':
    unittest.main()
