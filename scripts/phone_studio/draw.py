"""Deterministic RGB clean plate and a 16:9 fitting preview from the same pixels."""
from functools import lru_cache
from math import cos, sin, pi
from pathlib import Path
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps
from model import cue_at,require

W,H=1080,1920
PAPER, MUTED, VIOLET, RED, MINT='#f9f6ff','#bbb0cd','#c792ff','#ff6278','#74edcf'
INK='#171124'


@lru_cache(maxsize=128)
def font(size,bold=False,numeric=False):
    candidates=[(os.getenv('PHONE_FONT',''),0)]
    if numeric:
        candidates.insert(0,('/System/Library/Fonts/Avenir Next.ttc',2 if bold else 5))
    candidates += [('/System/Library/Fonts/Hiragino Sans GB.ttc',2 if bold else 0),
                   ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',2),
                   ('C:/Windows/Fonts/msyh.ttc',0)]
    for file,idx in candidates:
        if Path(file).is_file():
            return ImageFont.truetype(file,size,index=idx)
    raise ValueError('未找到中文字体。请用 PHONE_FONT 指向本机字体。')


@lru_cache(maxsize=4)
def background(key):
    a=Image.new('RGB',(90,160))
    tint={'permanent':(90,12,120),'install':(6,76,72),'phone':(18,40,64)}.get(key,(68,20,121))
    for x in range(90):
        for y in range(160):
            glow=max(0,1-((x-45)/67)**2-((y-36)/70)**2)**2
            a.putpixel((x,y),tuple(round(base+glow*d) for base,d in zip((15,10,25),tint)))
    return a.resize((W,H),Image.Resampling.BICUBIC)


class Studio:
    def __init__(self,media):
        self.media={}
        for k,path in media.items():
            with Image.open(path) as im:
                self.media[k]=ImageOps.exif_transpose(im).convert('RGBA')

    @lru_cache(maxsize=6)
    def logo(self,size):
        if 'logo' not in self.media:
            return None
        icon=ImageOps.fit(self.media['logo'],(size,size),method=Image.Resampling.LANCZOS)
        crop=round(size*.047)
        icon=icon.crop((crop,crop,size-crop,size-crop)).resize((size,size),Image.Resampling.LANCZOS)
        alpha=Image.new('L',icon.size)
        ImageDraw.Draw(alpha).rounded_rectangle((0,0,size-1,size-1),round(size*.24),fill=255)
        icon.putalpha(alpha)
        return icon

    def frame(self,shot,t,preview=False):
        c=cue_at(shot,t)
        v=c['view']
        local=c['elapsed']
        clock=c.get('clock',shot.get('clock',''))
        color='install' if v=='install' else 'permanent' if v in ('permanent','locked') else (
            'phone' if v in ('timer','message','score','photo','transfer','album','call','lock') else 'normal')
        im=background(color).copy()
        d=ImageDraw.Draw(im)
        def rect(x,y,r,b,fill,rad=40,border=None,sw=2):
            d.rounded_rectangle((x,y,r,b),rad,fill=fill,outline=border,width=sw)
        def txt(x,y,s,size=48,fill=PAPER,bold=False,anchor='mm',width=920,num=False):
            if not s: return
            # Shrink only if necessary. Never clip, ellipsize or split a line silently.
            for z in range(size,25,-2):
                f=font(z,bold,num)
                box=d.textbbox((x,y),s,anchor=anchor,font=f)
                if box[2]-box[0]<=width and box[0]>=0 and box[2]<W:
                    require(0<=box[1] and box[3]<H,'文字超出屏幕')
                    d.text((x,y),s,font=f,fill=fill,anchor=anchor)
                    return
            raise ValueError(f'{shot["id"]} 文本过长，请另行断句 {s}')
        def circle(x,y,r,fill):
            d.ellipse((x-r,y-r,x+r,y+r),fill)
        def btn(y,s,fill='#b985ff',fg=INK):
            shrink=10 if c.get('pressed') else 0
            rect(98+shrink,y-76+shrink,982-shrink,y+76-shrink,
                 '#754698' if c.get('pressed') else fill,76)
            txt(540,y,s,54,PAPER if c.get('pressed') else fg,True,width=805)
        def wave(y,ink=VIOLET):
            for i in range(41):
                x=190+i*17
                dy=8+int(52*abs(sin(7*local+i*.39))*sin((i+1)*pi/42))
                rect(x,y-dy,x+9,y+dy,ink,5)
        def bun(y,size):
            icon=self.logo(size)
            x=540-size//2
            yy=y-size//2+round(8*sin(4*local))
            if icon:
                im.paste(icon,(x,yy),icon)
                if c.get('blink') and .34<=local<=.5:
                    d.line((x+size*.26,yy+size*.49,x+size*.45,yy+size*.49),'#f8baff',max(2,size//10))
                    d.line((x+size*.27,yy+size*.50,x+size*.43,yy+size*.48),INK,max(2,size//32))
            else:
                rect(x,yy,x+size,yy+size,'#3b1c55',size//5)
                txt(540,y,'AI',size//3,VIOLET,True,num=True)
        def meter(n,critical=False):
            y=1572
            ink=('#ea6eb8' if n==86 else RED) if critical else VIOLET
            rect(56,y-30,1024,y+209,'#24132e',46,'#703353' if critical else '#4d326e',3)
            txt(101,y+56,'当前懒债：',50,PAPER,True,'lm')
            txt(973,y+48,f'{n}%',88,ink,True,'rm',num=True)
            rect(104,y+127,976,y+150,'#4f385b',12)
            if n:
                tip=104+round(872*n/100)
                rect(104,y+127,tip,y+150,ink,12)
                r=11+round((sin(t*9)+1)*4)
                circle(tip-7,y+138,r,'#ffe0ef' if critical else '#eeddfb')
            for mark in (25,50,75):
                x=104+round(872*mark/100)
                d.line((x,y+126,x,y+152),'#24132e',5)
        def damage():
            for i in range(11):
                x,y=976,231
                angle=2*pi*i/11
                for j,dist in enumerate((42,76,139,287,710)):
                    x1=x+int(cos(angle+sin(i+j)*.24)*dist)
                    y1=y+int(sin(angle+cos(i+j)*.24)*dist)
                    d.line((x,y,x1,y1),'#090711',7)
                    d.line((x-2,y-2,x1-2,y1-2),'#b8afc3',2)
                    x,y=x1,y1
        # Clean plate. No device body, cutout, watermark or tracking guides.
        if clock: txt(76,67,clock,47,PAPER,True,'lm',num=True)
        for k in range(4): rect(757+15*k,82-(k+1)*9,766+15*k,82,PAPER,3)
        txt(865,68,'5G',37,PAPER,True,num=True)
        rect(924,49,998,85,None,10,PAPER,3)
        rect(930,55,981,79,PAPER,5)
        rect(1002,59,1008,75,PAPER,3)
        rect(374,1875,706,1886,'#ddd8e3',6)
        title,line,label,button=(c.get(k,'') for k in ('title','line','label','button'))
        if v=='off':
            im=Image.new('RGB',(W,H))
        elif v=='install':
            bun(492,320)
            txt(540,779,title,78,PAPER,True)
            txt(540,902,line,44,MINT)
            d.arc((315,1023,765,1473),0,360,'#1d4648',24)
            if c['install']:
                d.arc((315,1023,765,1473),-90,c['install']*3.6-90,MINT,24)
            txt(540,1248,str(c['install'])+'%',107,MINT,True,num=True)
            if button: btn(1668,button,MINT)
        elif v=='lock':
            txt(540,382,title,68)
            txt(540,609,clock,241,PAPER,True,num=True)
            bun(1340,210)
            txt(540,1540,line,48)
        elif v in ('permanent','locked'):
            hot=v=='locked'
            ink=RED if hot else '#d99bff'
            rect(45,222,1035,1452,'#280d3c',68,'#9240b0',11)
            rect(64,241,1016,1433,None,54,'#57296e',3)
            d.polygon([(540,302),(633,467),(447,467)],fill=ink)
            txt(540,408,'!',98,'#280d3c',True,num=True)
            txt(540,595,label,66,ink,True)
            txt(540,783,title,82,PAPER,True,width=872)
            txt(540,931,line,47,'#dabade',width=853)
            if button: btn(1252,button,'#87339c',PAPER)
            if hot: wave(1235,ink)
            meter(c['debt'],True)
        elif v in ('home','voice','offer','task','debt','alert'):
            txt(540,206,label or '懒包 AI',54,PAPER,True)
            bun(544,334)
            if v=='voice':
                wave(1020)
                txt(540,1220,title,62,PAPER,True)
                btn(1625,button)
            elif v=='home':
                txt(540,992,title,102,PAPER,True)
                txt(540,1131,line,43,MUTED)
                btn(1665,button)
            elif v=='alert':
                rect(55,921,1025,1327,'#2c1129',50,'#a03355',4)
                txt(540,1049,title,65,RED,True,width=882)
                txt(540,1199,line,57,RED,True,width=882)
            else:
                one=v=='task'
                danger=c.get('warning',False)
                tint=RED if danger else VIOLET
                if title or line:
                    rect(56,784,1024,1121,'#271b3a',54,'#50396b',3)
                    txt(540,883 if line else 951,title,72,RED if c.get('readOnly') else PAPER,True,width=882)
                    txt(540,1020,line,53,'#d4c4e7',width=878)
                else:
                    wave(1021,tint)
                if 'delta' in c:
                    txt(540,1233 if 'debt' in c else 1292,f"预计新增懒债：+{c['delta']}%",58,VIOLET,True)
                elif one:
                    wave(1400)
                if button: btn(1625 if 'debt' not in c else 1400,button)
                if c.get('alert'):
                    txt(540,1375,c['alert'],58,RED,True,width=971)
                if 'debt' in c: meter(c['debt'],danger)
        elif v=='power':
            rect(104,299,976,461,'#403545',81)
            x=188+round(c['phase']*706)
            circle(x,380,70,PAPER)
            d.arc((x-33,348,x+33,414),-58,238,RED,8)
            d.line((x,340,x,377),RED,9)
            if c['phase']<.2: txt(574,376,title,48)
            if 'button' in c: txt(540,1578,button,48)
        elif v=='timer':
            txt(540,494,title,61)
            txt(540,978,str(c['counter']) if 'counter' in c else c['time'],
                377 if 'counter' in c else 245,RED,True,num=True)
            txt(540,1403,line,64)
        elif v=='call':
            txt(540,397,title,99,PAPER,True)
            txt(540,534,line,47,MUTED)
            wave(976)
            if button: btn(1560,button,RED,PAPER)
        elif v in ('message','transfer'):
            rect(0,127,1080,279,'#2c2a39',0)
            txt(540,196,title,50,PAPER,True)
            txt(540,364,label,38,MUTED)
            if v=='message':
                rect(72,479,762,620,'#3a3647',40)
                txt(410,545,line,44,PAPER,width=592)
                if 'draft' in c:
                    rect(52,1580,1028,1773,'#383443',45)
                    txt(106,1672,c['draft']+'|',49,'#ebe7f6',False,'lm',width=865)
                else:
                    wave(922)
            else:
                rect(84,509,921,827,'#e48834',35)
                txt(154,617,c['amount'],84,PAPER,True,'lm',width=720)
                txt(154,745,line,44,PAPER,False,'lm',width=737)
                if button:
                    rect(531,978,998,1113,'#8bd975',33)
                    txt(765,1046,button,50,INK,width=403)
        elif v in ('photo','album','score'):
            txt(540,194,title,50,PAPER,True)
            if v=='photo':
                photo=ImageOps.contain(self.media[c['media']],(1080,1388))
                im.paste(photo,((W-photo.width)//2,(H-photo.height)//2),photo)
            elif v=='score':
                rect(65,482,1015,1364,'#f1f6fc',37)
                txt(540,673,label,62,'#415874',True)
                txt(540,1017,c['amount'],289,'#b5332d',True,num=True)
            else:
                rect(34,483,1046,1285,'#111320',6,'#534e69')
                d.polygon(((499,808),(499,949),(616,878)),PAPER)
                txt(540,1132,c.get('metadata',''),38,MUTED)
            txt(540,1601,line,42,MUTED)
        if c.get('broken'): damage()
        if not preview: return im
        # The aperture and device use the same 9:16 aspect. Phone pixels stay unwarped.
        out=Image.new('RGB',(1920,1080),'#171820')
        rim=ImageDraw.Draw(out)
        rim.rounded_rectangle((658,14,1262,1066),64,fill='#0a0b0d',outline='#72737d',width=5)
        mask=Image.new('L',(576,1024))
        ImageDraw.Draw(mask).rounded_rectangle((0,0,575,1023),50,fill=255)
        out.paste(im.resize(mask.size,Image.Resampling.LANCZOS),(672,28),mask)
        return out
