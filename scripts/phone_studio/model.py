"""Version 4 local props. Time is always measured from the start of an insert."""
import hashlib
import json
import math
import re
from pathlib import Path

VIEWS = {'home','install','voice','offer','task','debt','permanent','locked','lock',
         'power','off','alert','message','call','timer','photo','transfer','score','album'}
KINDS = {'install':'下载 / 安装','task':'单次托管','debt':'累计懒债',
         'permanent':'永久确认','phone':'手机 / 相册','warning':'系统警报'}
FIELDS = {'at','view','title','line','label','button','debt','to','ramp','delta','alert',
          'progress','confirmed','media','broken','amount','draft','clock','pressed',
          'warning','readOnly','time','metadata','counter','blink','deleting'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, why):
    if not condition:
        raise ValueError(why)


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def check_clock(value):
    return isinstance(value,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value)


def validate(config):
    require(isinstance(config,dict) and config.get('schemaVersion') == 4, '需要 schemaVersion 4')
    require(type(config.get('fps')) is int and 1 <= config['fps'] <= 60, 'fps 必须在 1–60')
    require(isinstance(config.get('shots'),list) and config['shots'], 'shots 必须为非空数组')
    require(isinstance(config.get('media',{}),dict), 'media 必须是对象')
    ids = set()
    for shot in config['shots']:
        require(isinstance(shot, dict), '镜头字段不完整')
        sid = shot.get('id')
        require(isinstance(sid,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}',sid)
                and sid.lower() not in ids, f'不安全或重复的 id {sid}')
        ids.add(sid.lower())
        def check(cond, msg):
            require(cond, f'{sid} · {msg}')
        check(all(isinstance(shot.get(k),str) and shot[k] for k in ('title','episode','kind')),
              '缺标题、分集或类别')
        check(shot['kind'] in KINDS, '类别无效')
        check('clock' not in shot or check_clock(shot['clock']), '时间必须是 HH:MM')
        secs = shot.get('seconds')
        check(number(secs) and .1 <= secs <= 3600, '时长无效')
        frames = secs * config['fps']
        check(abs(frames - round(frames)) < 1e-6, '时长须对应整数帧')
        check(number(shot.get('poster')) and 0 <= shot['poster'] < secs, '代表帧秒数越界')
        check(isinstance(shot.get('cues'),list) and shot['cues'] and
              all(isinstance(c,dict) and number(c.get('at')) for c in shot['cues']), '缺画面状态')
        check(type(shot.get('sample',False)) is bool, 'sample 必须为布尔值')
        prev, last, proposed = -1, None, None
        for i,c in enumerate(shot['cues']):
            check(isinstance(c,dict) and set(c) <= FIELDS,'状态字段拼写有误')
            at = c.get('at')
            check(number(at) and prev < at < secs and (i or at==0), '从 0 秒起逐条递增')
            check(abs(at*config['fps']-round(at*config['fps'])) < 1e-6, '切点须落在帧边界')
            prev = at
            v = c.get('view')
            check(isinstance(v,str) and v in VIEWS, '未知 view')
            for key in ('title','line','label','button','alert','amount','draft','time','metadata'):
                if key in c:
                    check(isinstance(c[key], str), f'{key} 应为文本')
            for key in ('confirmed','readOnly','pressed','warning','broken','deleting','blink'):
                check(type(c.get(key,False)) is bool, f'{key} 必须为布尔值')
            if c.get('readOnly'):
                check(v=='debt' and not c.get('button') and not c.get('pressed'), '只读设备不能确认')
            if 'confirmed' in c:
                check(v=='locked', '永久生效标记错位')
            if v in ('score','transfer'):
                check(c.get('amount'), '缺金额或成绩')
            if v=='timer':
                check(('time' in c) != ('counter' in c), '指定时刻或倒数秒数')
            if v=='lock':
                check('clock' in c or 'clock' in shot, '锁屏缺少时刻')
            if 'clock' in c:
                check(check_clock(c['clock']), '切点时间须为 HH:MM')
            if 'media' in c or v == 'photo':
                check(isinstance(c.get('media'),str) and c.get('media') in config.get('media',{}), '缺媒体')
            if 'debt' in c or v in ('debt','locked','permanent'):
                n = c.get('debt')
                check(v in ('debt','locked','permanent','offer') and type(n) is int and 0<=n<=100, '懒债范围或界面错误')
                check((n==100)==(v=='locked'), '100% 必须由本人确认')
                check(last is None or n>=last, '本段累计懒债不可回退')
                if v=='locked':
                    check(c.get('confirmed') is True and i and shot['cues'][i-1]['view']=='permanent'
                          and shot['cues'][i-1].get('pressed') is True, '100% 前缺少本人按下永久确认')
                elif v=='permanent':
                    check(n==99 and c.get('button'), '永久托管必须从 99% 确认')
                if 'to' in c:
                    check(v=='debt' and type(c['to']) is int and n<c['to']<=99, '累计涨条不可替代 100% 确认')
                last=c.get('to',n)
                if proposed is not None and v=='debt':
                    check(last==proposed,'新增懒债与累计数字冲突')
                    proposed=None
            check('to' not in c or v=='debt','涨条专属累计懒债界面')
            if 'delta' in c:
                check(v=='offer' and type(c['delta']) is int and 0<c['delta']<100, '新增数字只用于托管预估')
                check(c.get('debt',0)+c['delta']<=99, '普通托管不得触及永久线')
                proposed=c.get('debt',0)+c['delta']
            if v=='install' or 'progress' in c:
                p=c.get('progress')
                check(v=='install' and isinstance(p,list) and len(p)==2 and
                      all(type(x) is int and 0<=x<=100 for x in p) and p[0]<=p[1], '下载进度必须是 [起,止]')
            if 'ramp' in c or 'to' in c:
                next_at=shot['cues'][i+1]['at'] if i+1 < len(shot['cues']) else secs
                check(number(c.get('ramp')) and 0<c['ramp']<=next_at-at+1e-6, '动画超过当前段')
            if 'counter' in c:
                check(v=='timer' and type(c['counter']) is int and 0<=c['counter']<=3600, '倒计时无效')
    return config


def load(path):
    cfg=validate(json.loads(path.read_text(encoding='utf-8')))
    media={}
    for k,value in cfg.get('media',{}).items():
        require(isinstance(value,str) and not Path(value).is_absolute() and '..' not in Path(value).parts,
                '只读配置目录内相对媒体')
        p=path.resolve().parent/value
        require(p.is_file() and p.resolve().is_relative_to(path.resolve().parent) and
                not any(x.is_symlink() for x in (p,*p.parents) if x.is_relative_to(path.resolve().parent)), '媒体缺失或越界')
        media[k]=p
    return cfg,media


def cue_at(shot,t):
    require(number(t) and 0<=t<shot['seconds'], '时间越界，末帧为 seconds - 1/fps')
    c=next(x for x in reversed(shot['cues']) if x['at']<=t)
    local=t-c['at']
    f=min(1.,local/c.get('ramp',1))
    step=f*f*(3-2*f)
    s=dict(c,elapsed=local,phase=step)
    if 'to' in c:
        s['debt']=round(c['debt']+(c['to']-c['debt'])*step)
    if 'progress' in c:
        a,b=c['progress']
        s['install']=round(a+(b-a)*step)
    if 'draft' in c:
        count=round(len(c['draft'])*(1-step if c.get('deleting') else step))
        s['draft']=c['draft'][:count]
    if 'counter' in c:
        s['counter']=max(0,c['counter']-int(local))
    return s
