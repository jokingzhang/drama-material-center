"""Encode clean or framed output and compare decoded images to their render source."""
import json
import subprocess
import shutil
from PIL import Image, ImageChops, ImageStat
from model import require,sha


def run(cmd):
    return subprocess.run(cmd,check=True,stdout=subprocess.PIPE).stdout


def encode(path,studio,shot,fps,preview=False):
    require(not path.exists(),f'已有文件 {path}')
    count=round(shot['seconds']*fps)
    shape=(1920,1080) if preview else (1080,1920)
    cmd=['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s:v','%dx%d'%shape,
         '-framerate',str(fps),'-i','pipe:0','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
         '-c:v','libx264','-threads','3','-preset','veryfast','-crf','15','-g',str(fps),
         '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-an','-movflags','+faststart',str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for index in range(count):
            if index%fps==0:
                require(shutil.disk_usage(path.parent).free>15.1*2**30,'磁盘空间不足')
            im=studio.frame(shot,index/fps,preview)
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError('FFmpeg 编码失败')


def verify(path,studio,shot,fps,preview=False,strip=None):
    probe=json.loads(run(['ffprobe','-v','error','-count_frames','-show_streams','-of','json',str(path)]))
    count=round(shot['seconds']*fps)
    shape=(1920,1080) if preview else (1080,1920)
    require(len(probe['streams'])==1,'应为单条无声画面')
    stream=probe['streams'][0]
    require((stream['width'],stream['height'])==shape and stream['pix_fmt']=='yuv420p'
            and stream['codec_name']=='h264' and stream['color_space']=='bt709','画幅或色彩不符')
    require(stream['avg_frame_rate']==str(fps)+'/1' and int(stream['nb_read_frames'])==count,'帧数不符')
    require(abs(float(stream['duration'])-shot['seconds'])<.001,'时长不符')
    samples={0,count//2,count-1,round(shot['poster']*fps)}
    for c in shot['cues']:
        start=round(c['at']*fps)
        samples.update([start-1,start])
        if 'ramp' in c:
            samples.add(start+round(c['ramp']*fps/2))
    indices=sorted(n for n in samples if 0<=n<count)
    select='+'.join('eq(n,%d)'%i for i in indices)
    thumb=(384,216) if preview else (216,384)
    board=Image.new('RGB',(thumb[0]*len(indices),thumb[1]))
    errors=[]
    with subprocess.Popen(['ffmpeg','-v','error','-xerror','-i',str(path),'-vf',
                           f"select='{select}',scale=in_color_matrix=bt709:in_range=tv",
                           '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],
                          stdout=subprocess.PIPE) as proc:
        for j,n in enumerate(indices):
            dec=Image.frombytes('RGB',shape,proc.stdout.read(shape[0]*shape[1]*3))
            orig=studio.frame(shot,n/fps,preview)
            err=ImageStat.Stat(ImageChops.difference(dec,orig)).mean
            errors.append(round(sum(err)/3,3))
            board.paste(dec.resize(thumb,Image.Resampling.LANCZOS),(j*thumb[0],0))
        require(not proc.stdout.read(1) and proc.wait()==0, '解码错误或多帧')
    require(max(errors)<4,'抽帧与绘制源差异过大')
    if strip is not None:
        with strip.open('xb') as f: board.save(f,'PNG')
    return dict(sha256=sha(path),width=shape[0],height=shape[1],fps=fps,frames=count,
                decodedSamples=indices,rgbMeanAbsDiff=errors,codec='H.264 · BT.709 · yuv420p')


def export_videos(out,manifest,studio,shots,modes,fps):
    for s in shots:
        sid=s['id']
        record=manifest[sid]
        for mode in modes:
            key='mp4' if mode=='clean' else 'preview'
            video=f'{key}/{sid}.mp4'
            strip=f'qa/{sid}-{key}.png'
            (out/key).mkdir(exist_ok=True)
            (out/'qa').mkdir(exist_ok=True)
            print(f'{sid} · {mode}',flush=True)
            encode(out/video,studio,s,fps,mode=='preview')
            qa=verify(out/video,studio,s,fps,mode=='preview',out/strip)
            record[key]=video
            record[key+'QA']=dict(qa,strip=strip)
