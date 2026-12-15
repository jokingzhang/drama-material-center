"""Exercise the studio with synthetic data only. No project writes or video renders."""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from cli import main, select, local_path
from draw import Studio
from model import validate,load,cue_at
import media


def sheet(*cues):
    return {'schemaVersion':4,'fps':30,'shots':[dict(id='screen_1',title='Demo',episode='S1',
        kind='task',seconds=3,poster=.5,cues=list(cues) or [dict(at=0,view='task',title='Demo')])]}


def cue(view,at=0,**kw):
    return dict(view=view,at=at,**kw)


class BusinessRules(unittest.TestCase):
    def test_install_is_not_debt(self):
        s=validate(sheet(cue('install',progress=[0,100],ramp=1)))['shots'][0]
        self.assertEqual(cue_at(s,2)['install'],100)
        self.assertNotIn('debt',cue_at(s,2))
        for item in [cue('install',progress=[0,101]),cue('task',progress=[0,100]),
                     cue('install',progress=[0,100],debt=92),cue('task',debt=34)]:
            with self.assertRaises(ValueError): validate(sheet(item))

    def test_debt_curve(self):
        s=validate(sheet(cue('offer',debt=40,delta=30),
                         cue('debt',1,debt=40,to=70,ramp=1)))['shots'][0]
        self.assertEqual([cue_at(s,t)['debt'] for t in [0,1,1.5,2]], [40,40,55,70])
        self.assertEqual(s['cues'][1]['debt'],40)

    def test_debt_never_resets(self):
        with self.assertRaises(ValueError):
            validate(sheet(cue('debt',debt=78),cue('off',1),cue('debt',2,debt=0)))

    def test_delta_matches(self):
        with self.assertRaises(ValueError):
            validate(sheet(cue('offer',debt=42,delta=36),cue('debt',1,debt=42,to=77,ramp=1)))

    def test_confirmation(self):
        done=cue('locked',2,debt=100,confirmed=True)
        waiting=cue('permanent',debt=99,button='批准')
        pressed=cue('permanent',1,debt=99,button='批准',pressed=True)
        self.assertTrue(validate(sheet(waiting,pressed,done)))
        for seq in [(waiting,done),(dict(waiting,debt=98),pressed,done),
                    (waiting,pressed,dict(done,confirmed=False)),(waiting,pressed,dict(done,debt=99))]:
            with self.assertRaises(ValueError): validate(sheet(*seq))

    def test_deadline(self):
        for item in [cue('debt',debt=100),cue('debt',debt=99,to=100,ramp=1),
                     cue('offer',debt=90,delta=10),cue('locked',debt=100,confirmed=True),
                     cue('permanent',debt=99,button='确认',readOnly=True)]:
            with self.assertRaises(ValueError): validate(sheet(item))

    def test_unsent_draft(self):
        s=validate(sheet(cue('message',draft='演示',ramp=1),
                         cue('message',2,draft='演示',ramp=.8,deleting=True)))['shots'][0]
        self.assertEqual([cue_at(s,t)['draft'] for t in [0,.5,1,2,2.9]],['','演','演示','演示',''])

    def test_timer(self):
        s=validate(sheet(cue('timer',counter=1)))['shots'][0]
        self.assertEqual([cue_at(s,t)['counter'] for t in [0,.99,1,2]],[1,1,0,0])

    def test_bounds(self):
        s=sheet()['shots'][0]
        for t in [-.1,float('nan'),3,4]:
            with self.assertRaises(ValueError): cue_at(s,t)
        for c in [cue('off',.5),cue('off',clock='24:23'),cue('???'),cue('off',bad=True),
                  cue('debt',debt=85,to=87,ramp=3.1),cue('task',warning='false')]:
            with self.assertRaises(ValueError): validate(sheet(c))
        for t in [0,.01,3]:
            with self.assertRaises(ValueError): validate(sheet(cue('home'),cue('off',t)))

    def test_collision(self):
        cfg=sheet()
        cfg['shots'].append(dict(cfg['shots'][0],id='SCREEN_1'))
        with self.assertRaises(ValueError): validate(cfg)
        for bad in ['../tmp','S/A','?','']:
            sheet_=sheet()
            sheet_['shots'][0]['id']=bad
            with self.assertRaises(ValueError): validate(sheet_)

    def test_selector(self):
        shots=sheet()['shots']
        shots.append(dict(shots[0],id='screen_2',episode='S2',sample=True))
        self.assertEqual(select(shots,'S1,screen_2'),shots)
        self.assertEqual(select(shots,'sample'),shots[1:])
        self.assertEqual(select(shots,'none'),[])
        with self.assertRaises(ValueError): select(shots,'S22')


class Rendering(unittest.TestCase):
    def setUp(self):
        ctx=tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.root=Path(ctx.name)
        self.file=self.root/'data.json'
        self.out=self.root/'output'
        self.file.write_text(json.dumps(sheet()))

    def test_no_escape(self):
        for path in ['/bad','../source.png','missing.png']:
            self.file.write_text(json.dumps(dict(sheet(),media={'a':path})))
            with self.assertRaises(ValueError): load(self.file)
        link=self.root/'link'
        link.symlink_to(self.file)
        self.file.write_text(json.dumps(dict(sheet(),media={'a':'link'})))
        with self.assertRaises(ValueError): load(self.file)
        with self.assertRaises(ValueError): local_path(self.root,'../file')

    def test_pixels_and_orientation(self):
        studio=Studio({})
        shot=sheet()['shots'][0]
        a=studio.frame(shot,0)
        self.assertEqual(a.size,(1080,1920))
        self.assertEqual(a.tobytes(),studio.frame(shot,0).tobytes())
        self.assertEqual(studio.frame(shot,0,True).size,(1920,1080))
        self.assertIsNone(studio.frame(sheet(cue('off'))['shots'][0],.1).getbbox())

    def test_text_overflow(self):
        with self.assertRaises(ValueError): Studio({}).frame(sheet(cue('task',title='测'*300))['shots'][0],0)

    def test_lock_frame(self):
        args=['frame',str(self.file),'screen_1','0.5','--out',str(self.root/'single.png'),'--mode','preview']
        main(args)
        with Image.open(self.root/'single.png') as image: self.assertEqual(image.size,(1920,1080))
        with self.assertRaises(FileExistsError): main(args)

    def test_build_and_tamper(self):
        c=sheet(cue('task',title='A'),cue('off',1))
        c['shots'][0]['title']='</script>'
        self.file.write_text(json.dumps(c))
        args=['build',str(self.file),'--out',str(self.out),'--videos','none']
        with contextlib.redirect_stdout(io.StringIO()):
            main(args)
            main(['verify',str(self.out/'screens.json')])
        html=(self.out/'index.html').read_text()
        self.assertEqual(html.count('</script>'),1)
        self.assertFalse(list(self.out.glob('**/*.mp4')))
        with self.assertRaises(FileExistsError): main(args)
        (self.out/'png/screen_1.png').write_bytes(b'bad')
        with self.assertRaises(ValueError): main(['verify',str(self.out/'screens.json')])

    def test_encoding_contract(self):
        for preview,shape in ((True,'1920x1080'),(False,'1080x1920')):
            with patch('media.subprocess.Popen') as spawn,patch('media.shutil.disk_usage') as du:
                du.return_value.free=40*2**30
                proc=spawn.return_value.__enter__.return_value
                proc.wait.return_value=0
                media.encode(self.root/'virtual.mp4',Studio({}),dict(sheet()['shots'][0],seconds=.1),30,preview)
                self.assertEqual(proc.stdin.write.call_count,3)
                cmd=spawn.call_args.args[0]
                for flag in [shape,'libx264','-an','bt709','-n']: self.assertIn(flag,cmd)

    def test_no_low_disk_encode(self):
        with patch('media.subprocess.Popen'),patch('media.shutil.disk_usage') as du:
            du.return_value.free=14*2**30
            with self.assertRaises(ValueError):
                media.encode(self.root/'dummy.mp4',Studio({}),sheet()['shots'][0],30)

    @unittest.skipUnless(shutil.which('node'), 'Node optional')
    def test_player(self):
        code=Path(__file__).with_name('player.html').read_text().split('<script>')[1].split('</script>')[0]
        shots=[dict(s,stops=[dict(at=0,view='task',png='x.png'),dict(at=1,view='off',png='off.png')],png='x.png')
               for s in sheet()['shots']]
        shots.extend([dict(shots[0],id='X-2',mp4='sample.mp4'),dict(shots[0],id='X-3',preview='wide.mp4')])
        code=code.replace('/*__DATA__*/',json.dumps(dict(shots=shots,fps=30)))
        harness="""
class E {
  constructor(){this.children=[];this.dataset={};this.style={};this.classList={toggle(){},remove(){}}}
  setAttribute(){} removeAttribute(){} replaceChildren(){this.children=[]}
  pause(){} load(){} append(...xs){this.children.push(...xs)}
}
let el={},location={hash:''},Option=E,addEventListener=()=>{};
let document={getElementById:k=>el[k]??=new E(),createElement:()=>new E()};
"""
        exercise="""
if(still.src!=='x.png'||!v.hidden) throw Error('poster');
steps.children[1].onclick();if(still.src!=='off.png')throw Error('stop');
$('list').children[1].onclick();seek(.7);
if(v.hidden||v.src!=='sample.mp4'||v.currentTime!==.7) throw Error('video');
$('list').children[2].onclick();if(v.style.aspectRatio!=='16/9') throw Error('wide');
"""
        subprocess.run(['node','-'],input=harness+code+exercise,check=True,text=True)


if __name__=='__main__':
    unittest.main()
