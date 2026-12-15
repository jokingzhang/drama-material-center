"""Generate transparent title layers and printable stationery from the job config."""
from __future__ import annotations

from math import cos, pi, sin
from random import Random
import re

from PIL import Image, ImageDraw, ImageFilter, ImageOps
from lettering import inkline, put, stroke


def paper(size, seed=8, base=(249,248,244), intensity=4):
    # Texture remains part of the physical stock, not the replaceable writing.
    rng = Random(seed)
    noise = Image.frombytes('L', size, rng.randbytes(size[0]*size[1]))
    channels = [noise.point(lambda v: max(0,min(255,b + (v-127)*intensity/128))) for b in base]
    return Image.merge('RGB', channels).convert('RGBA')


def night(size):
    sky = ImageOps.colorize(Image.linear_gradient('L'), '#101f35', '#344d67').resize(size)
    rng = Random(23)
    for distance, n in [(1,125), (5,42)]:
        dust = Image.new('RGBA',size)
        d = ImageDraw.Draw(dust)
        for _ in range(n):
            x, y = rng.randrange(size[0]),rng.randrange(size[1])
            r = rng.uniform(.8, 2.2)*distance
            d.ellipse((x-r,y-r,x+r,y+r), fill=(229,246,254,rng.randint(20,95)))
        sky = Image.alpha_composite(sky.convert('RGBA'),dust.filter(ImageFilter.GaussianBlur(distance)))
    return sky


def title_layers(fonts, wordmark, frame, text, ink, night_ink):
    if wordmark.size != (1920,1080) or wordmark.mode != 'RGBA':
        raise ValueError('The title preset expects a 1920 × 1080 RGBA wordmark')
    line = inkline(fonts, text, 'pen_bold', 184, ink, 71, .027, .94, .07)
    if line.width > frame[0]-108:
        line.thumbnail((frame[0]-108,frame[1]-64),Image.Resampling.LANCZOS)
    lettering = Image.new('RGBA',frame)
    put(lettering,line,(frame[0]/2,frame[1]/2))
    # Inherit EP02's tracked title transforms. Never flatten the source layers.
    stack = Image.new('RGBA',wordmark.size)
    stack.alpha_composite(wordmark,(-19,-93))
    subtitle = lettering.resize((1044,348),Image.Resampling.LANCZOS)
    light = Image.new('RGBA',subtitle.size,night_ink)
    light.putalpha(subtitle.getchannel('A'))
    stack.alpha_composite(light,(438,718))
    return lettering, stack, Image.alpha_composite(night(stack.size),stack).convert('RGB')


def sign(fonts, photo, cfg):
    w,h = photo.size
    if w*2 != h*3:
        raise ValueError('The signature preset expects a 3:2 photograph')
    if len(cfg['signers'])!=4:
        raise ValueError('Exactly four signatures required')
    layer = Image.new('RGBA',(1536,1024))
    put(layer, inkline(fonts,cfg['text'],'pen',107,'#243857',42,.05,.98,.10),
        (740,312),angle=3.8,max_width=1340)
    positions = [(392,577,5,'flow',91,'#28354b',.09),
                 (530,746,-2,'note',78,'#243f69',.02),
                 (948,547,3,'kai',92,'#323331',.14),
                 (1102,695,7,'pen',76,'#244568',.11)]
    for i,(x,y,angle,font,size,color,lean) in enumerate(positions):
        line = inkline(fonts,cfg['signers'][i],font,size,color,351+i,.069,.89,lean)
        put(layer,line,(x,y),angle,max_width=460)
    put(layer,inkline(fonts,cfg['date'],'note',61,'#2f4564',39,.033,.95,.08),
        (1130,880),angle=3.1,max_width=720)
    alpha = layer.getchannel('A').filter(ImageFilter.GaussianBlur(.36))
    layer.putalpha(alpha.point(lambda a:round(a*.92)))
    if layer.size != photo.size:
        layer = layer.resize(photo.size, Image.Resampling.LANCZOS)
    return layer,Image.alpha_composite(photo.convert('RGBA'),layer)


def roster(fonts,cfg,filled=False):
    n = cfg['rows']
    if not 1 <= n <= 36 or len(cfg['columns'])!=4:
        raise ValueError('Expected 1 to 36 rows and four columns')
    img = paper((1754,2480),6,(247,247,239),3)
    d = ImageDraw.Draw(img)
    tone='#212426'
    title = cfg['caption']
    d.text((875,133),title,font=fonts.checked('title',title,75),anchor='mm',fill=tone)
    for x,field,width in [(139,'班级',475),(719,'日期',435),(1243,'应到',393)]:
        d.text((x,251),field,font=fonts.checked('print',field,34),anchor='lm',fill=tone)
        d.line((x+91,269,x+width,269),fill=tone,width=2)
    xs=[139,336,811,1117,1636]
    y0=322
    row=(2378-y0)//(n+1)
    y1=y0+row*(n+1)
    for x in xs:
        d.line((x,y0,x,y1),tone,width=3 if x in [xs[0],xs[-1]] else 2)
    for i in range(n+2):
        y=y0+i*row
        d.line((xs[0],y,xs[-1],y),tone,width=3 if i in (0,1,n+1) else 1)
    centers=[(x+y)//2 for x,y in zip(xs,xs[1:])]
    for i,field in enumerate(cfg['columns']):
        d.text((centers[i],y0+row//2),field,font=fonts.checked('title',field,34),anchor='mm',fill=tone)
    for i in range(1,n+1):
        d.text((centers[0],y0+row*(i+.5)),str(i),font=fonts.face('math',34),anchor='mm',fill=tone)
    if filled:
        for k,fields in cfg['fill'].items():
            if not 1 <= int(k) <= n or len(fields)!=3:
                raise ValueError(f'Invalid row {k}')
            for j,value in enumerate(fields,1):
                if value:
                    words=inkline(fonts,value,'pen',min(43,round(row*.69)),'#172b4d',int(k)+j)
                    put(img,words,(centers[j],y0+row*(int(k)+.5)),max_width=xs[j+1]-xs[j]-24)
    return img.convert('RGB')


def snapshots(fonts,cfg):
    window=(55,56,1745,1144)
    frame=paper((1800,1200),55,(253,252,248),2)
    frame.paste((0,0,0,0),window)
    back=paper(frame.size,19,(244,244,240),4)
    ink=Image.new('RGBA',frame.size)
    if len(cfg['lines']) == 1:
        line = inkline(fonts,cfg['lines'][0],'pen',96,'#202634',5,.109,.92,.12)
        line.thumbnail((1620,175),Image.Resampling.LANCZOS)
        put(ink,line,(900,595),angle=2.5,max_width=1670)
    elif len(cfg['lines']) == 3:
        for i,line in enumerate(cfg['lines']):
            put(ink,inkline(fonts,line,'pen',122,'#202634',5+i,.103,.95,.09),
                (884,325+i*262),angle=[-4,3,1][i],max_width=1600)
    else:
        raise ValueError('Expected one or three lines on the note')
    # QR slot has no generated content. The replacement goes below this layer.
    patch=Image.new('RGBA',(640,740))
    d=ImageDraw.Draw(patch)
    d.rounded_rectangle((3,3,637,737),33,fill='#fcfbff',outline='#47335e',width=6)
    patch.paste((0,0,0,0),(55,53,585,583))
    if cfg.get('caption'):
        put(patch,inkline(fonts,cfg['caption'],'note',68,'#3e235b'),(320,651),max_width=575)
    return frame,patch,back.convert('RGB'),ink,Image.alpha_composite(back,ink).convert('RGB')


def question(fonts, question, number):
    # A shared opaque strip makes exact comparisons possible even across paper stocks.
    out = paper((1330,137),seed=number,base=(247,247,247),intensity=3)
    draw = ImageDraw.Draw(out)
    caption = f'{number}．{question[0]}'
    tone='#141414'
    draw.text((4,67),caption,font=fonts.checked('title',caption,46),anchor='lm',fill=tone)
    x=round(draw.textlength(caption,font=fonts.face('title',46)))+34
    mode = question[1]
    def at(x,y,text,face='italic',size=52,anchor='lm'):
        font=fonts.checked(face,text,size)
        draw.text((x,y),text,font=font,anchor=anchor,fill=tone)
        return draw.textlength(text,font=font)
    if mode=='lim':
        at(x+41,58,'lim','math',48,'mm')
        at(x+41,102,'x → 0','italic',27,'mm')
        x+=110
        a,b=question[2:]
        width=round(max(draw.textlength(s,font=fonts.face('italic',48)) for s in [a,b]))+30
        at(x+width//2,32,a,'italic',48,'mm')
        draw.line((x,68,x+width,68),fill=tone,width=3)
        at(x+width//2,99,b,'italic',46,'mm')
        x+=width+8
    elif mode in ('int','int01'):
        at(x,56,'∫','math',90)
        if mode=='int01':
            at(x+46,20,'1','math',33)
            at(x+38,109,'0','math',33)
        x+=75
        x+=at(x,66,question[2])
    elif mode=='plain':
        x+=at(x,66,question[2])
    else:
        raise ValueError(f'Unknown math mode {mode}')
    if x > (486 if number == 1 else 1270):
        raise ValueError('Question too wide')
    at(x+9,71,'。','print',42)
    return out


def exam(fonts,cfg,v):
    questions=list(cfg['questions'])
    for k,q in v.get('override',{}).items():
        if not 2 <= int(k) <= 5:
            raise ValueError('Only Q2 to Q5 may be overridden')
        questions[int(k)-1]=q
    if not len(questions)==len(v['answers'])==len(v['marks'])==5:
        raise ValueError('Expected five questions, answers and marks')
    score=v['score']
    if type(score) is not int or not 0 <= score <= 100:
        raise ValueError('Score outside 0 to 100')
    img=paper((2480,1754),score,(247,247,247),5 if v['copy'] else 3)
    draw=ImageDraw.Draw(img)
    black='#151515'
    pen='#223661' if not v['copy'] else '#2a2a2a'
    red='#b0122a' if not v['copy'] else '#343434'
    # A coloured score can be written on top of a monochrome photocopy.
    score_ink = v.get('scoreInk', red)
    if not isinstance(score_ink, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', score_ink):
        raise ValueError('scoreInk must be #RRGGBB')
    def text(x,y,value,role,size,anchor='lm'):
        draw.text((x,y),value,font=fonts.checked(role,value,size),fill=black,anchor=anchor)
    text(1210,135,v['title'],'title',80,'mm')
    draw.rectangle((225,241,1974,342),outline=black,width=3)
    for i,(x,key) in enumerate(zip([225,657,1121,1580],['班级','学号','姓名','成绩'])):
        if i:
            draw.line((x,242,x,341),fill=black,width=2)
        text(x+32,292,key+'：','print',41)
        draw.line((x+155,313,x+358,313),fill=black,width=2)
    if v['name']:
        put(img,inkline(fonts,v['name'],'pen',52,pen),(1370,289),max_width=208)
    text(222,410,'一、计算题（共 5 小题，每小题 20 分，满分 100 分）','title',43)
    text(222,476,'二、要求写出主要计算过程。','print',41)
    # A coloured numeral, as on the reference. No extra unit over the score.
    mark = inkline(fonts,str(score),'hand',238,score_ink,seed=score,jitter=.025,squeeze=.98)
    mark = mark.resize((mark.width, max(mark.height, 173)), Image.Resampling.LANCZOS)
    put(img,mark,(2180,187),angle=8,max_width=475)
    if v.get('circle'):
        p=[]
        for j in range(410):
            a=j*pi/180-1.3
            p.append((2183+224*cos(a)+40*sin(a)+j/30,193+133*sin(a)-45*cos(a)-j/26))
        draw.line(p,fill=score_ink,width=6)
    else:
        stroke(draw,[(2021,332),(2220,290),(2340,258)],score_ink,8)
    rng = Random(score)
    for n,(q,a,m) in enumerate(zip(questions,v['answers'],v['marks']),1):
        top=518+231*(n-1)
        img.paste(question(fonts,q,n),(224,top))
        answer=inkline(fonts,'解：','note',54,pen,seed=n)
        put(img,answer,(404,top+173))
        answer=inkline(fonts,a,'hand',54,pen,seed=score+n,jitter=.025,squeeze=1)
        put(img,answer,(484+answer.width/2,top+171),angle=0.7,max_width=1440)
        x=536+answer.width+rng.randrange(0,23)
        if n == 1:
            # Even a one-character answer must not move the correction into Q1.
            x=max(x,800)
        y=top+165+rng.randrange(-7,7)
        if m=='X':
            stroke(draw,[(x,y-rng.randrange(45,59)),(x+60,y),(x+115,y+56)],red,12)
            stroke(draw,[(x+115,y-rng.randrange(55,68)),(x+50,y),(x-2,y+52)],red,16)
        elif m=='V':
            stroke(draw,[(x,y-rng.randrange(-2,20)),(x+27,y+10),(x+39,y+39)],red,10)
            stroke(draw,[(x+39,y+39),(x+89,y-39),(x+rng.randrange(134,198),y-rng.randrange(66,99))],red,11)
        elif m:
            put(img,inkline(fonts,m,'hand',81,red),(x+127,y),angle=8,max_width=275)
    if v['copy']:
        # Keep the exact shared first question. Simulate the photocopied edge.
        draw.line((46,50,46,1687),fill='#c2c2c2',width=4)
        draw.line((2422,55,2422,1701),fill='#d9d9d9',width=2)
    return img.convert('RGB')
