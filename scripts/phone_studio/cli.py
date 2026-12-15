#!/usr/bin/env python3
"""Phone Studio v04. All data and shot decisions live in the project's JSON."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from model import KINDS, load, require, sha
from draw import Studio
from media import export_videos,verify


def select(shots,selector):
    if selector=='none': return []
    if selector=='sample': return [s for s in shots if s.get('sample')]
    if selector=='all': return shots
    wanted=set(selector.split(','))
    require(not wanted-{s[k] for s in shots for k in ('id','episode')}, '未知镜头或分集')
    return [s for s in shots if s['id'] in wanted or s['episode'] in wanted]


def frame(studio,shot,t,preview,out):
    require(out.suffix.lower()=='.png','目标必须为 PNG')
    img=studio.frame(shot,t,preview)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as fh: img.save(fh,'PNG')


def html(path,manifest):
    data=json.dumps(manifest,ensure_ascii=False).replace('<',r'\u003c')
    template=Path(__file__).with_name('player.html').read_text(encoding='utf-8')
    with path.open('x',encoding='utf-8') as fp:
        fp.write(template.replace('/*__DATA__*/',data))


def validate_frames(studio,shots):
    for s in shots:
        for c in s['cues']:
            studio.frame(s,c['at'])
            if c.get('ramp'):
                studio.frame(s,c['at']+c['ramp']*.999)


def build(path,cfg,media,studio,out,videos,mode):
    shots=cfg['shots']
    modes=['clean','preview'] if mode=='both' else [mode]
    render=select(shots,videos)
    if render:
        require(shutil.which('ffmpeg') and shutil.which('ffprobe'),'安装 FFmpeg 和 FFprobe 后再导出视频')
    validate_frames(studio,shots)
    # An input-only directory supports first-time builds beside screens.json.
    if out.resolve()!=path.parent.resolve():
        out.mkdir(parents=True,exist_ok=False)
        shutil.copyfile(path,out/'screens.json')
        for k,p in media.items():
            dst=out/cfg['media'][k]
            dst.parent.mkdir(parents=True,exist_ok=True)
            if not dst.exists(): shutil.copyfile(p,dst)
    else:
        require(path.name=='screens.json','原地构建要求配置名为 screens.json')
    for sub in ['index.html','manifest.json','png','mp4','preview','qa']:
        require(not (out/sub).exists(),f'目标已有 {sub}，请另指定输出目录')
    require(shutil.disk_usage(out).free>15.1*2**30,'磁盘空间不足')
    entries={}
    for s in shots:
        sid=s['id']
        item={k:s[k] for k in ('id','episode','title','kind','seconds','poster','note','device','source') if k in s}
        png=f'png/{sid}.png'
        frame(studio,s,s['poster'],False,out/png)
        # Static-only clips expose their actual state transitions without extra MP4s.
        stops=[]
        for i,c in enumerate(s['cues']):
            nxt=s['cues'][i+1]['at'] if i+1<len(s['cues']) else s['seconds']
            if c['at']<=s['poster']<nxt:
                still=png
            else:
                still=f'png/{sid}-C{i+1:02}.png'
                frame(studio,s,min(nxt-1/cfg['fps'],c['at']+c.get('ramp',0)),False,out/still)
            stops.append(dict(at=c['at'],view=c['view'],png=still,sha256=sha(out/still)))
        entries[sid]=dict(item,category=KINDS[s['kind']],png=png,sha256=sha(out/png),stops=stops)
    export_videos(out,entries,studio,render,modes,cfg['fps'])
    manifest=dict(schemaVersion=4,status='DRAFT',config='screens.json',html='index.html',
                  configSha256=sha(path),fps=cfg['fps'],mediaSha256={k:sha(v) for k,v in media.items()},
                  shots=list(entries.values()))
    html(out/'index.html',manifest)
    with (out/'manifest.json').open('x',encoding='utf-8') as f:
        json.dump(manifest,f,ensure_ascii=False,indent=2)
    print(f'{len(entries)} shots, {len(render)*len(modes)} MP4 · {out}')


def local_path(out,value):
    path=out/value
    require(not Path(value).is_absolute() and '..' not in Path(value).parts and
            path.resolve().is_relative_to(out.resolve()),'清单包含越界路径')
    return path


def audit(out,cfg,paths,studio):
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
    require(sha(out/'screens.json')==manifest['configSha256'],'配置已变化，请重建')
    require(manifest['mediaSha256']=={k:sha(p) for k,p in paths.items()},'媒体已变化')
    require([s['id'] for s in cfg['shots']]==[s['id'] for s in manifest['shots']], '镜头索引不全')
    for s,e in zip(cfg['shots'],manifest['shots']):
        for image in [e,*e['stops']]:
            require(sha(local_path(out,image['png']))==image['sha256'], '静帧内容已变化')
        for mode in ('mp4','preview'):
            if mode in e:
                result=verify(local_path(out,e[mode]),studio,s,cfg['fps'],mode=='preview')
                require(result['sha256']==e[mode+'QA']['sha256'],'视频已变化')
    print('静帧、视频、媒体和配置校验通过')


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    commands=ap.add_subparsers(dest='cmd',required=True)
    for name in ('check','build','frame','verify'):
        c=commands.add_parser(name)
        c.add_argument('config',type=Path)
        if name in ('build','frame'):
            c.add_argument('--out',type=Path,required=True)
            c.add_argument('--mode',choices=['clean','preview']+(['both'] if name=='build' else []),default='clean')
        if name=='build':
            c.add_argument('--videos',default='sample',help='sample, none, all, EP03 或逗号分隔的 id')
        if name=='frame':
            c.add_argument('id')
            c.add_argument('second',type=float)
    a=ap.parse_args(argv)
    cfg,paths=load(a.config)
    studio=Studio(paths)
    if a.cmd=='check':
        validate_frames(studio,cfg['shots'])
        print(f"{len(cfg['shots'])} 个镜头配置通过")
    elif a.cmd=='build':
        build(a.config,cfg,paths,studio,a.out,a.videos,a.mode)
    elif a.cmd=='verify':
        audit(a.config.parent,cfg,paths,studio)
    else:
        selected=[s for s in cfg['shots'] if s['id']==a.id]
        require(len(selected)==1,'指定唯一镜头 id')
        frame(studio,selected[0],a.second,a.mode=='preview',a.out)


if __name__=='__main__':
    try: main()
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f'phone_studio · {exc}')
