#!/usr/bin/env python3
"""Build versioned pre-compositing plates. Only writes below production records."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import shutil
from pathlib import Path

from PIL import Image, __version__ as pillow_version

import plates
from lettering import Fonts

Q1_BOX = (224, 518, 769, 655)
MARGIN = 15 * 2**30


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(base, rel):
    path = Path(rel)
    if path.is_absolute() or '..' in path.parts:
        raise ValueError(f'Unsafe relative path: {rel}')
    current = base
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f'Link not allowed: {current}')
    return current


def sources(project, cfg):
    result = {}
    for name, ref in cfg['sources'].items():
        src = safe_path(project, ref['path'])
        if sha(src.read_bytes()) != ref['sha256']:
            raise ValueError(f'Changed input {name}')
        result[name] = src
    if 'outline' in result:
        outline = result['outline'].read_text(encoding='utf-8')
        for ep, text in cfg['titles'].items():
            scene = re.search(r'^## ' + re.escape(ep) + r'\s.*?(?=^## |\Z)', outline, re.M | re.S)
            if not scene or text not in scene.group():
                raise ValueError(f'{ep} title missing or different from outline')
        for text in [cfg['photo']['text'], ''.join(cfg['paper']['lines'])]:
            if text not in outline:
                raise ValueError(f'Cannot find exact text in outline: {text}')
    if 'episode' in result:
        ep = result['episode'].name.split('-')[0]
        if cfg['titles'][ep] not in result['episode'].read_text(encoding='utf-8'):
            raise ValueError('Title differs from episode script')
    return result


def validate(cfg):
    if not re.fullmatch(r'v\d{2,}', cfg['version']):
        raise ValueError('Expected vNN')
    eps = [*cfg['titles'], cfg['photo']['episode'], cfg['paper']['episode'],
           cfg['roster']['episode'], *(v['episode'] for v in cfg['exam']['variants'])]
    if any(not re.fullmatch(r'EP\d\d', ep) for ep in eps):
        raise ValueError('Expected EPnn')
    if len(cfg['paper']['lines']) not in (1,3):
        raise ValueError('Expected one or three lines on the note')
    ids = [(v['episode'], v['score']) for v in cfg['exam']['variants']]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('Expected unique exam identifiers')


def assets(cfg, src, fonts):
    wordmark = src['wordmark'].read_bytes()
    with Image.open(io.BytesIO(wordmark)) as brand, Image.open(src['lettering']) as reference:
        for ep, title in cfg['titles'].items():
            line, stack, preview = plates.title_layers(
                fonts, brand, reference.size, title, cfg['ink'], cfg['nightInk'])
            yield ep, 'wordmark', 'SERIES-WORDMARK', '原片名字标', wordmark
            yield ep, 'lettering', 'EPISODE-LETTERING', title, line
            yield ep, 'title', 'TITLE-STACK', title, stack
            yield ep, 'title_preview', 'TITLE-PREVIEW', title, preview
    for row in cfg['exam']['variants']:
        score = row['score']
        label = f"{row['title']} · {score} 分" + ('复印件' if row['copy'] else '')
        yield row['episode'], 'exam', f'MATH-EXAM-{score}', label, plates.exam(fonts,cfg['exam'],row)
    photo = cfg['photo']
    ep = photo['episode']
    with Image.open(src['photo']) as back:
        ink, preview = plates.sign(fonts,back,photo)
        yield ep, 'signature', 'PHOTO-INK', '背签透明字层', ink
        yield ep, 'photo', 'PHOTO-BACK', photo['text'], preview
    roster = cfg['roster']
    ep = roster['episode']
    yield ep, 'roster', 'ROSTER', '花名册空页', plates.roster(fonts,roster)
    yield ep, 'roster_preview', 'ROSTER-ENTRIES', '花名册填字校样', plates.roster(fonts,roster,True)
    ep = cfg['paper']['episode']
    frame, code, back, lines, note = plates.snapshots(fonts,cfg['paper'])
    yield ep, 'frame', 'PRINT-FRONT', '抓拍相纸镂空正面', frame
    yield ep, 'recommend', 'CODE-SLOT', '推荐码透明占位', code
    yield ep, 'rescue', 'PRINT-BACK', '求救相纸空白背面', back
    yield ep, 'rescue_ink', 'PRINT-INK', '求救字层', lines
    yield ep, 'rescue_preview', 'PRINT-PROOF', ''.join(cfg['paper']['lines']), note


def encode(image):
    if isinstance(image, bytes):
        return image
    stream = io.BytesIO()
    image.save(stream, format='PNG', dpi=(300,300))
    return stream.getvalue()


def inspect(blob, kind):
    with Image.open(io.BytesIO(blob)) as im:
        im.load()
        meta = dict(width=im.width, height=im.height, mode=im.mode, sha256=sha(blob))
        if kind == 'exam':
            meta['q1Sha256'] = sha(im.crop(Q1_BOX).tobytes())
        if kind in ('wordmark','lettering','title','signature','frame','recommend','rescue_ink'):
            alpha = im.getchannel('A')
            if alpha.getextrema()[0] != 0 or alpha.getextrema()[1] < 150:
                raise ValueError(f'Invalid alpha: {kind}')
            meta['inkBounds'] = list(alpha.getbbox())
        return meta


def publish(folder, name, data):
    if shutil.disk_usage(folder).free - len(data) <= MARGIN:
        raise ValueError('Less than 15 GiB would remain')
    with safe_path(folder, name).open('xb') as fp:
        fp.write(data)


def check_rows(rows):
    hashes = {row['q1Sha256'] for row in rows if row['kind'] == 'exam'}
    if len(hashes) != 1:
        raise ValueError('First question pixel mismatch')


def render(project, config, out):
    data = config.read_bytes()
    cfg = json.loads(data)
    validate(cfg)
    src = sources(project, cfg)
    fonts = Fonts(cfg.get('fonts'))
    folder = safe_path(project, out)
    if Path(out).parts[:1] != ('生产记录',) or len(Path(out).parts) < 4:
        raise ValueError('Expected 生产记录/<purpose>/<scope>/<job>')
    if folder.exists() and any(p.resolve() != config.resolve() for p in folder.iterdir()):
        raise ValueError('Use an empty output directory or a new version')
    folder.mkdir(parents=True, exist_ok=True)
    settings = 'settings-' + cfg['version'] + '.json'
    if (folder/settings).resolve() != config.resolve():
        publish(folder,settings,data)
    rows = []
    for ep, kind, code, label, image in assets(cfg,src,fonts):
        filename = f"{ep}-{code}-{cfg['version']}.png"
        blob = encode(image)
        meta = inspect(blob,kind)
        publish(folder,filename,blob)
        rows.append(dict(episode=ep, kind=kind, label=label, path=filename, **meta))
    check_rows(rows)
    manifest = dict(
        schemaVersion=1, materialType='record.production', status='DRAFT',
        version=cfg['version'], pillow=pillow_version, fonts=fonts.used,
        configuration=settings, configurationSha256=sha(data), sources=cfg['sources'],
        firstQuestionPixels=list(Q1_BOX), files=rows,
        replaceableWindows={'frame':[55,56,1745,1144], 'recommend':[55,53,585,583]},
        titlePlacement={'wordmark':[-19,-93,1920,1080], 'lettering':[438,718,1044,348],
                        'lightInk':cfg['ink'], 'nightInk':cfg['nightInk']})
    publish(folder,'manifest.json',(json.dumps(manifest, ensure_ascii=False,indent=2)+'\n').encode())
    return verify(folder)


def verify(folder):
    manifest = json.loads((folder/'manifest.json').read_bytes())
    data = safe_path(folder,manifest['configuration']).read_bytes()
    if sha(data) != manifest['configurationSha256']:
        raise ValueError('Changed configuration')
    cfg = json.loads(data)
    expected = 4*len(cfg['titles']) + len(cfg['exam']['variants']) + 9
    rows = manifest['files']
    if len({row['path'] for row in rows}) != expected or len(rows) != expected:
        raise ValueError('Unexpected file count or duplicate')
    for row in rows:
        blob = safe_path(folder,row['path']).read_bytes()
        if sha(blob) != row['sha256']:
            raise ValueError(f"Changed file {row['path']}")
        if row['kind']=='wordmark' and row['sha256']!=cfg['sources']['wordmark']['sha256']:
            raise ValueError('Wordmark differs from the source')
        if any(row[k] != value for k,value in inspect(blob,row['kind']).items()):
            raise ValueError(f"Invalid metadata {row['path']}")
    check_rows(rows)
    return len(rows)


def revise(project, job, changes, check=False):
    """Add a small, auditable revision without rewriting the batch manifest."""
    folder = safe_path(project, job)
    if Path(job).parts[:1] != ('生产记录',) or len(Path(job).parts) < 4:
        raise ValueError('Expected 生产记录/<purpose>/<scope>/<job>')
    verify(folder)
    base = (folder/'manifest.json').read_bytes()
    request = safe_path(folder,changes).read_bytes()
    patch = json.loads(request)
    if patch['baseSha256'] != sha(base):
        raise ValueError('Unexpected base manifest')
    manifest = json.loads(base)
    cfg = json.loads(safe_path(folder,manifest['configuration']).read_bytes())
    cfg['version'] = version = patch['version']
    validate(cfg)
    if int(version[1:]) <= int(manifest['version'][1:]):
        raise ValueError('Use a higher version')
    sources(project, cfg)
    sources(project, {'sources':patch.get('scripts',{})})
    fonts = Fonts(cfg.get('fonts'))
    outputs = []
    if 'exam' in patch:
        change = patch['exam']
        fields = {'episode','score','scoreInk'}
        if set(change) != fields:
            raise ValueError('Exam revision requires episode, score and scoreInk')
        found = [v for v in cfg['exam']['variants']
                 if v['episode'] == change['episode'] and v['score'] == change['score']]
        if len(found) != 1:
            raise ValueError('Exam target not found')
        row = {**found[0], 'scoreInk':change['scoreInk']}
        image = plates.exam(fonts,cfg['exam'],row)
        outputs.append((row['episode'],'exam',f"MATH-EXAM-{row['score']}",image))
    if 'paper' in patch:
        lines = patch['paper']['lines']
        if ''.join(lines) != ''.join(cfg['paper']['lines']):
            raise ValueError('Reflow may not change the text')
        paper = {**cfg['paper'],'lines':lines}
        _,_,_,ink,proof = plates.snapshots(fonts,paper)
        outputs.extend([(paper['episode'],'rescue_ink','PRINT-INK',ink),
                        (paper['episode'],'rescue_preview','PRINT-PROOF',proof)])
    if not outputs:
        raise ValueError('Empty revision')
    rows, pending = [], {}
    for ep,kind,code,image in outputs:
        filename = f'{ep}-{code}-{version}.png'
        blob = encode(image)
        old = next(r for r in manifest['files'] if r['path']==f"{ep}-{code}-{manifest['version']}.png")
        rows.append(dict(episode=ep,kind=kind,label=old['label'],path=filename,**inspect(blob,kind)))
        pending[filename] = blob
    check_rows(manifest['files']+rows)
    meta = dict(materialType='record.production',status='DRAFT',version=version,
                changes=changes,changesSha256=sha(request),baseSha256=sha(base),files=rows)
    pending[f'revision-{version}.json']=(json.dumps(meta,ensure_ascii=False,indent=2)+'\n').encode()
    if not check:
        if any(safe_path(folder,name).exists() for name in pending):
            raise ValueError('Use a fresh revision number')
        for name,blob in pending.items():
            publish(folder,name,blob)
    for name,blob in pending.items():
        if safe_path(folder,name).read_bytes()!=blob:
            raise ValueError(f'Revision mismatch: {name}')
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    cmd = commands.add_parser('render', help='Export the set to an empty job directory')
    cmd.add_argument('--project', type=Path,required=True)
    cmd.add_argument('--config', type=Path,required=True)
    cmd.add_argument('--out', required=True,help='Relative path below the project')
    commands.add_parser('verify',help='Recheck saved PNG files').add_argument('folder',type=Path)
    edit = commands.add_parser('revise',help='Append a score colour or note reflow revision')
    edit.add_argument('--project', type=Path,required=True)
    edit.add_argument('--job',required=True)
    edit.add_argument('--changes',required=True,help='Changes JSON relative to job')
    edit.add_argument('--check',action='store_true',help='Compare a previous revision in memory')
    args = parser.parse_args()
    try:
        if args.action=='revise':
            n = revise(args.project.resolve(),args.job,args.changes,args.check)
        elif args.action=='render':
            n = render(args.project.resolve(),args.config,args.out)
        else:
            n = verify(args.folder)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    print(f'PASS · {n} PNG')


if __name__ == '__main__':
    main()
