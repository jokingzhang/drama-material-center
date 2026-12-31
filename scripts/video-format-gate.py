#!/usr/bin/env python3
"""Project-locked video generation through the official LibTV CLI (fail closed)."""
import argparse, hashlib, json, pathlib, re, subprocess, sys
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

# Keep the same checks when this entry point is executed or imported for audits.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from dialogue_gate import validate_dialogue


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(text):
    return json.loads(text, object_pairs_hook=unique_json_object)


def nonempty_string(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def unique_strings(value):
    return (isinstance(value, list) and all(nonempty_string(item) for item in value)
            and len(value) == len(set(value)))


def load_lock(project):
    text = project_file(project, 'PRODUCTION_RULES.md').read_text(encoding='utf-8')
    # Count the marker too: a second malformed block must not be silently ignored.
    if text.count('<!-- VIDEO_FORMAT_LOCK -->') != 1:
        raise ValueError('Exactly one VIDEO_FORMAT_LOCK is required; no template/default fallback')
    blocks = re.findall(r'<!-- VIDEO_FORMAT_LOCK -->\s*```json\s*(.*?)\s*```', text, re.S)
    if len(blocks) != 1:
        raise ValueError('Exactly one VIDEO_FORMAT_LOCK is required; no template/default fallback')
    lock = read_json(blocks[0])
    if not isinstance(lock, dict):
        raise ValueError('Project video lock must be a JSON object')
    orientation = lock.get('orientation')
    if not isinstance(orientation, str):
        raise ValueError('Project video orientation must be portrait or landscape')
    ratio = {'portrait': '9:16', 'landscape': '16:9'}.get(orientation)
    if not ratio or lock.get('aspectRatio') != ratio or lock.get('locked') is not True:
        raise ValueError('Invalid or unlocked project video orientation')
    w, h = lock['timelineWidth'], lock['timelineHeight']
    check_dimensions(lock, w, h)
    # A new drama can lock its format before it has a canvas. Creating/running
    # video nodes still requires an exact canvas binding in validate_task().
    if not unique_strings(lock.get('canvasIds')) or not nonempty_string(lock.get('authority')):
        raise ValueError('Explicit authority and a unique canvasIds array are required')
    return lock


def check_dimensions(lock, width, height):
    if type(width) is not int or type(height) is not int or min(width, height) <= 0:
        raise ValueError('Video dimensions must be positive integers')
    a, b = map(int, lock['aspectRatio'].split(':'))
    if width * b != height * a:
        raise ValueError(f'FORMAT_MISMATCH: {width}x{height} != project {a}:{b}')


def project_file(project, relative):
    root = pathlib.Path(project).resolve()
    if not nonempty_string(relative):
        raise ValueError('Input must be an existing project-contained relative file')
    candidate = pathlib.Path(relative)
    if candidate.is_absolute() or '..' in candidate.parts:
        raise ValueError('Input must be an existing project-contained relative file')
    current = root
    for part in candidate.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Project inputs must not be symbolic links')
    path = current.resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Input must be an existing project-contained relative file')
    return path


def is_in_scene_device_orientation(line, match):
    token = match.group(0).lower()
    if token not in ('竖屏', '横屏'):
        return False
    prefix = line[:match.start()]
    suffix = line[match.end():]
    if re.match(
        r'\s*(?:智能)?(?:手机|真机|机身|屏幕|屏显|界面|弹窗|通知|状态栏|应用|app|显示器|电视|平板|电脑|手游|游戏)',
        suffix,
        re.I,
    ):
        return True
    if re.search(r'(?:物理|纵向|横向)\s*$', prefix) and re.match(
        r'\s*(?:姿态|朝向|排布|摆放|顶部|底部|边沿|冷白(?:微光|底光)|微光|底光)',
        suffix,
    ):
        return True
    if (
        re.search(r'(?:手机|真机|机身|屏幕|屏显|界面)[^。；\n]{0,20}$', prefix)
        and not re.match(r'\s*(?:视频|电影|短剧|短片|成片|全片|画幅|构图|输出|比例|作品)', suffix)
        and re.match(r'\s*(?:姿态|朝向|排布|显示|摆放|平放|斜靠|竖握|横握|手持|[，。；、）)])', suffix)
    ):
        return True
    return False


def validate_prompt_format(body, lock):
    # The explicit video-format declaration is mandatory; artwork dimensions
    # or a template filename never supply a missing production format.
    video_lines = []
    for line in body.splitlines():
        is_reference = bool(re.match(r'\s*(?:[-*]\s*)?(?:\*\*)?\{\{(?:Node|Mixed) [^}]+\}\}', line))
        is_reference = is_reference or bool(re.match(r'\s*(?:[-*]\s*)?参考(?:图|图片|场景|母版)', line))
        if is_reference and not re.search(r'(?:视频|输出)\s*(?:画幅|比例|方向|[：:]|采用|使用|做成|生成)', line):
            continue
        video_lines.append(line)
    video_text = '\n'.join(video_lines)
    ratio_pattern = r'(\d+\s*[:：]\s*\d+)'
    declared = re.findall(r'画幅\s*[：:]\s*' + ratio_pattern, video_text)
    normalize = lambda value: re.sub(r'\s+', '', value).replace('：', ':')
    if len(declared) != 1 or normalize(declared[0]) != lock['aspectRatio']:
        raise ValueError('Prompt aspect ratio conflicts with the project lock; repair local version first')

    # Check other explicit output declarations instead of accepting a correct
    # header followed by conflicting instructions. Reference-image lines may
    # legitimately describe a landscape scene master for a portrait video.
    output_labels = r'(?:画幅|视频比例|输出比例|视频画幅|输出画幅|aspect\s*ratio|aspectRatio)'
    for ratio in re.findall(output_labels + r'\s*[：:=]?\s*' + ratio_pattern, video_text, re.I):
        if normalize(ratio) != lock['aspectRatio']:
            raise ValueError('Conflicting output aspect ratio in prompt')
    opposite = '横屏|landscape' if lock['orientation'] == 'portrait' else '竖屏|portrait'
    for line in video_lines:
        if not line.strip():
            continue
        # Reject contradictory orientation instructions. Explicit negatives
        # (e.g. 禁止横屏 / 严禁横屏) and in-scene physical smartphone/screen
        # posture requirements (e.g. 物理竖屏智能手机 in a 16:9 drama) are
        # prop/shot constraints, not a conflicting video output orientation.
        for match in re.finditer(opposite, line, re.I):
            prefix = line[:match.start()]
            if re.search(r'(?:不(?:要|得|许|准|使用|采用|做成|是)?|严禁|禁止|切勿|切忌|避免|非|no|not)\s*$', prefix, re.I):
                continue
            if is_in_scene_device_orientation(line, match):
                continue
            raise ValueError('Conflicting output orientation in prompt')


def is_direct_prompt(task):
    # A detached text node still requires a third prompt readback. Explicit
    # connectTextNode=false without textNodeId uses the direct-prompt path
    # (twoPromptSha256 + complete mediaTypes) across all models, including
    # Kling 4.5 Preview.
    return task.get('connectTextNode') is False and 'textNodeId' not in task


def validate_task(project, task, *, require_binding=False):
    lock = load_lock(project)
    if not isinstance(task, dict):
        raise ValueError('Task must be a JSON object')
    if not nonempty_string(task.get('projectUuid')) or task['projectUuid'] not in lock['canvasIds']:
        raise ValueError('Canvas is not bound to this drama')
    body = project_file(project, task['promptPath']).read_text(encoding='utf-8')
    if hashlib.sha256(body.encode()).hexdigest() != task['promptSha256']:
        raise ValueError('Local prompt hash mismatch')
    validate_prompt_format(body, lock)
    for field in ('ratio', 'aspectRatio'):
        if task.get(field, lock['aspectRatio']) != lock['aspectRatio']:
            raise ValueError('Task ratio conflicts with the project lock')
    if task.get('orientation', lock['orientation']) != lock['orientation']:
        raise ValueError('Task orientation conflicts with the project lock')
    if not unique_strings(task.get('mediaNodeIds')):
        raise ValueError('mediaNodeIds must be a unique array')
    connect_text = task.get('connectTextNode', True)
    if not isinstance(connect_text, bool):
        raise ValueError('connectTextNode must be a boolean')
    if task.get('textNodeId') in task['mediaNodeIds']:
        raise ValueError('textNodeId cannot be a media input')
    if not connect_text and task.get('textList'):
        raise ValueError('Omit textList when connectTextNode=false')
    mode = task.get('modeType', 'mixed2video')
    if mode not in ('mixed2video', 'text2video', 'frames2video', 'image2video'):
        raise ValueError('Unsupported video input mode')
    if mode == 'image2video' and not is_kling45(task):
        raise ValueError('image2video is supported only for Kling 4.5 Preview (kling-v4-5)')
    if is_kling45_image2video(task):
        if task.get('connectTextNode') is not False:
            raise ValueError('Kling 4.5 Preview image2video requires connectTextNode=false')
        if task.get('resolution') not in KLING45_RESOLUTIONS:
            raise ValueError('KLING45_RESOLUTION: Kling 4.5 Preview image2video requires resolution 480p or 1080p')
        duration = task.get('durationSeconds')
        if type(duration) is not int or not 3 <= duration <= 45:
            raise ValueError('KLING45_DURATION: Kling 4.5 Preview image2video requires integer duration 3–45s')
    if mode == 'text2video' and task['mediaNodeIds']:
        raise ValueError('text2video must not contain media references')
    # A bound asset may be mentioned again in individual shots. Its first
    # occurrence establishes input order; repeated prose is not another input.
    refs = list(dict.fromkeys(re.findall(r'\{\{Node ([^}]+)\}\}', body)))
    if refs != task['mediaNodeIds']:
        raise ValueError('Prompt references must match ordered, unique mediaNodeIds')
    if task.get('localPublicationVerified') is not True:
        raise ValueError('Formal index, local API and page verification required before creation')
    dialogue = validate_dialogue(project, task, body)
    # A local check can precede node creation. Skipping a text node completely
    # must be explicit via connectTextNode=false and complete mediaTypes.
    if is_direct_prompt(task):
        media_types = task.get('mediaTypes')
        if (not isinstance(media_types, dict) or set(media_types) != set(task['mediaNodeIds'])
                or any(kind not in ('image', 'video', 'audio') for kind in media_types.values())):
            raise ValueError('Complete mediaTypes with only media inputs required when connectTextNode=false')
    elif not nonempty_string(task.get('textNodeId')) and (
            task.get('connectTextNode') is True or (not connect_text and 'textNodeId' in task)
            or (require_binding and not is_kling45(task))):
        raise ValueError('textNodeId is required for this model')
    sound = task.get('enableSound', 'on')
    if sound not in ('on', 'off'):
        raise ValueError('enableSound must be on or off')
    if sound == 'off' and dialogue.get('lineIds'):
        raise ValueError('Confirmed dialogue cannot be generated with sound off')
    frames = validate_frame_references(project, task)
    validate_image_references(project, task)
    validate_audio_references(project, task)
    if len(frames) == 1 and not is_kling45(task):
        raise ValueError("Single-image opening frame: bind the approved frame and shot-specific visual assets in a compatible mode")
    return lock, body


def validate_frame_references(project, task):
    if task.get('modeType') != 'frames2video':
        return []
    types = task.get('mediaTypes')
    if (not isinstance(types, dict) or set(types) != set(task['mediaNodeIds'])
            or any(kind not in ('image', 'audio') for kind in types.values())):
        raise ValueError('Frames mode requires complete image/audio mediaTypes')
    ids = [node for node in task['mediaNodeIds'] if types[node] == 'image']
    refs = task.get('frameReferences', {})
    if not isinstance(refs, dict) or len(ids) not in (1, 2) or set(refs) != set(ids):
        raise ValueError('Frames mode requires one or two mapped image endpoints')
    measured = []
    for node, role in zip(ids, ('first-frame', 'last-frame')):
        ref = refs[node]
        approval = ref.get('approval', {})
        if (ref.get('role') != role or approval.get('confirmed') is not True
                or not nonempty_string(approval.get('source'))
                or not nonempty_string(approval.get('quote'))):
            raise ValueError('Frame role/order and specific user approval are required')
        path = project_file(project, ref['path'])
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != ref.get('sha256'):
            raise ValueError('Frame source hash mismatch')
        probe = read_json(subprocess.check_output([
            'ffprobe', '-v', 'error', '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height', '-of', 'json', str(path),
        ], text=True))['streams'][0]
        lock = load_lock(project)
        # Reference stills may be rounded to the nearest integer pixel by an
        # image generator (e.g. 941x1672 for 9:16, 1672x941 for 16:9).
        # Do not resample approved pixels to hide that rounding. Generated
        # video stays strictly checked by check_dimensions; stills allow only
        # half a pixel of error on either rounded dimension.
        numerator, denominator = map(int, lock['aspectRatio'].split(':'))
        if (probe['width'] <= 0 or probe['height'] <= 0
                or 2 * abs(probe['width'] * denominator - probe['height'] * numerator) > max(numerator, denominator)):
            raise ValueError('Frame reference aspect ratio differs from project lock')
        measured.append({'nodeId': node, 'role': role, 'path': ref['path'],
                         'sha256': ref['sha256'], 'sha1': hashlib.sha1(data).hexdigest()})
    return measured


def validate_remote_frames(task, evidence, params=None):
    for item in evidence:
        node = item['nodeId']
        source = cli(['node', node, '-p', task['projectUuid']])
        data = source['data']
        urls = data.get('url', [])
        meta = data.get('resourceMeta', {}).get('items', [])
        if (source.get('nodeKey') != node or data.get('type') != 'image'
                or len(urls) != 1 or not nonempty_string(urls[0]) or len(meta) != 1
                or meta[0].get('kind') != 'image' or meta[0].get('hashSha1') != item['sha1']):
            raise ValueError('Actual frame source differs from approved local bytes')
        if params is not None:
            refs = [x for x in params.get('imageList', []) if x['nodeId'] == node]
            if len(refs) != 1 or refs[0].get('url') != urls[0]:
                raise ValueError('Stale frame URL in actual endpoint inputs')


def is_wan3(task):
    return task.get('model') in ('Wan 3.0', 'wanx3.0')


def is_magi2(task):
    return task.get('model') in ('MAGI-2', 'magi-2')


def is_magi25(task):
    return task.get('model') in ('MAGI-2.5', 'magi-2.5')


def is_magi(task):
    return is_magi2(task) or is_magi25(task)


KLING45_MODELS = ('Kling 4.5 Preview', '可灵 4.5', 'kling-v4-5')
KLING45_RESOLUTIONS = ('480p', '1080p')
KLING45_IMAGE_EXTS = {'.jpg', '.jpeg', '.png'}
KLING45_IMAGE_MAX_BYTES = 31457280  # 30 MB per libtv model kling-v4-5 schema
KLING45_IMAGE_MIN_DIM = 300


def is_kling45(model_or_task):
    model = model_or_task.get('model') if isinstance(model_or_task, dict) else model_or_task
    return model in KLING45_MODELS


def is_kling45_image2video(task):
    return is_kling45(task) and task.get('modeType') == 'image2video'


def validate_image_references(project, task):
    if not is_kling45_image2video(task):
        return []
    types = task.get('mediaTypes')
    if (not isinstance(types, dict) or set(types) != set(task['mediaNodeIds'])
            or any(kind != 'image' for kind in types.values())):
        raise ValueError('KLING45_IMAGE2VIDEO_MEDIA: image2video accepts only image references; audio/video nodes are prohibited')
    if task.get('audioReferences'):
        raise ValueError('KLING45_IMAGE2VIDEO_MEDIA: image2video prohibits audioReferences')
    if task.get('frameReferences'):
        raise ValueError('image2video must not include frameReferences')
    ids = task['mediaNodeIds']
    if not 1 <= len(ids) <= 9:
        raise ValueError('KLING45_IMAGE2VIDEO_LIMIT: image2video requires 1–9 image references')
    refs = task.get('imageReferences')
    if refs is None:
        return [{'nodeId': node} for node in ids]
    if not isinstance(refs, dict) or set(refs) != set(ids):
        raise ValueError('imageReferences must map every image node to its local path and sha256')
    measured = []
    for node in ids:
        ref = refs[node]
        if not isinstance(ref, dict):
            raise ValueError('imageReferences entries must be JSON objects')
        path = project_file(project, ref.get('path'))
        if path.suffix.lower() not in KLING45_IMAGE_EXTS:
            raise ValueError('KLING45_IMAGE_FORMAT: image2video supports only JPG, JPEG, PNG')
        data = path.read_bytes()
        if len(data) > KLING45_IMAGE_MAX_BYTES:
            raise ValueError('KLING45_IMAGE_SIZE: single reference image must not exceed 30 MB')
        if hashlib.sha256(data).hexdigest() != ref.get('sha256'):
            raise ValueError('Image source hash mismatch')
        probe = read_json(subprocess.check_output([
            'ffprobe', '-v', 'error', '-select_streams', 'v:0',
            '-show_entries', 'stream=width,height', '-of', 'json', str(path),
        ], text=True))['streams'][0]
        width, height = probe['width'], probe['height']
        if width < KLING45_IMAGE_MIN_DIM or height < KLING45_IMAGE_MIN_DIM:
            raise ValueError('KLING45_IMAGE_DIMENSIONS: reference image width and height must be at least 300px')
        if width * 2 > height * 5 or height * 2 > width * 5:
            raise ValueError('KLING45_IMAGE_ASPECT: reference image aspect ratio must be between 2:5 and 5:2')
        measured.append({'nodeId': node, 'path': ref['path'], 'sha256': ref['sha256'],
                         'sha1': hashlib.sha1(data).hexdigest(), 'width': width, 'height': height})
    return measured


def validate_remote_images(task, evidence, params=None):
    if not is_kling45_image2video(task):
        return
    for item in evidence:
        node = item['nodeId']
        source = cli(['node', node, '-p', task['projectUuid']])
        data = source['data']
        urls = data.get('url', [])
        meta = data.get('resourceMeta', {}).get('items', [])
        if (source.get('nodeKey') != node or data.get('type') != 'image'
                or len(urls) != 1 or not nonempty_string(urls[0])):
            raise ValueError('Actual image source differs from local image2video reference')
        if meta:
            first = meta[0]
            if first.get('kind') not in (None, 'image'):
                raise ValueError('Actual image source differs from local image2video reference')
            if item.get('sha1') and first.get('hashSha1') and first.get('hashSha1') != item['sha1']:
                raise ValueError('Actual image source differs from local image2video reference')
            if item.get('width') and first.get('width') and first.get('width') != item['width']:
                raise ValueError('Actual image source differs from local image2video reference')
            if item.get('height') and first.get('height') and first.get('height') != item['height']:
                raise ValueError('Actual image source differs from local image2video reference')
        if params is not None:
            refs = [x for x in params.get('imageList', []) if x['nodeId'] == node]
            if len(refs) != 1 or refs[0].get('url') != urls[0]:
                raise ValueError('Stale image URL in actual image2video inputs')
            if params.get('mixedList') is not None:
                mixed = [x for x in params['mixedList'] if x['nodeId'] == node]
                if len(mixed) != 1 or mixed[0].get('url') != urls[0] or mixed[0].get('mediaType') not in (None, 'image'):
                    raise ValueError('Stale image in mixed media inputs')


def supports_ratio_setting(task):
    # Kling 4.5 Preview frames2video derives aspect ratio from its locked
    # first/last frame image(s) and does not expose a ratio setting key.
    return not (is_kling45(task) and task.get('modeType') == 'frames2video')


def probe_audio_seconds(path):
    probe = read_json(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'a:0',
        '-show_entries', 'stream=codec_type:format=duration', '-of', 'json', str(path),
    ], text=True))
    seconds = Decimal(str(probe.get('format', {}).get('duration')))
    if not probe.get('streams') or not seconds.is_finite() or seconds <= 0:
        raise ValueError('Audio duration must be measured from a readable audio file')
    return seconds


def validate_audio_references(project, task):
    wan = is_wan3(task)
    magi = is_magi(task)
    if not (wan or magi) and task.get('modeType') != 'frames2video':
        return None
    types = task.get('mediaTypes')
    if (not isinstance(types, dict) or set(types) != set(task['mediaNodeIds'])
            or any(kind not in ('image', 'audio', 'video') for kind in types.values())):
        raise ValueError('Complete mediaTypes required; unknown inputs cannot bypass audio checks')
    audio_ids = [node for node in task['mediaNodeIds'] if types[node] == 'audio']
    max_magi_audio = 10 if is_magi25(task) else 5
    if magi and len(audio_ids) > max_magi_audio:
        raise ValueError(f'MAGI_AUDIO_LIMIT: at most {max_magi_audio} audio references')
    refs = task.get('audioReferences', {})
    if not isinstance(refs, dict) or set(refs) != set(audio_ids):
        raise ValueError('audioReferences must map every audio node to its local path and sha256')
    if not (wan or magi or audio_ids):
        return None
    measured = []
    total = Decimal(0)
    for node in audio_ids:
        ref = refs[node]
        path = project_file(project, ref['path'])
        data = path.read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        if sha256 != ref.get('sha256'):
            raise ValueError('Audio source hash mismatch; remeasure the actual reference version')
        seconds = probe_audio_seconds(path)
        if magi and not Decimal(2) <= seconds <= Decimal(30):
            raise ValueError(f'MAGI_AUDIO_LIMIT: each audio reference must be 2–30s, got {seconds}s')
        total += seconds
        measured.append({'nodeId': node, 'path': ref['path'], 'sha256': sha256,
                         'sha1': hashlib.sha1(data).hexdigest(), 'seconds': float(seconds)})
    if wan and total > Decimal(15):
        raise ValueError(f'WAN_AUDIO_LIMIT: cumulative reference audio {total}s exceeds 15s; split the unit')
    if magi and total > Decimal(30):
        raise ValueError(f'MAGI_AUDIO_LIMIT: cumulative reference audio {total}s exceeds 30s')
    limit = 15 if wan else 30 if magi else None
    return {'limitSeconds': limit, 'totalSeconds': float(total), 'items': measured}


def validate_remote_audio(task, evidence, params=None):
    if evidence is None:
        return
    # Creation reads all source types; run checks the actual typed input lists
    # before this call, then verifies audio bytes against resource metadata.
    measured = {item['nodeId']: item for item in evidence['items']}
    nodes = task['mediaNodeIds'] if params is None else list(measured)
    for node in nodes:
        source = cli(['node', node, '-p', task['projectUuid']])
        data = source['data']
        if source.get('nodeKey') != node or data.get('type') != task['mediaTypes'][node]:
            raise ValueError('Source node type differs from declared mediaTypes')
        if node not in measured:
            continue
        urls = data.get('url', [])
        items = data.get('resourceMeta', {}).get('items', [])
        if (len(urls) != 1 or not nonempty_string(urls[0]) or len(items) != 1
                or items[0].get('kind') != 'audio'):
            raise ValueError('Actual audio source cannot be matched to the measured local file')
        remote_sha1 = items[0].get('hashSha1')
        if remote_sha1 is not None:
            hash_ok = remote_sha1 == measured[node]['sha1']
        else:
            # LibTV-generated audio nodes omit resourceMeta.hashSha1 and key the
            # immutable CDN object by its exact 64-hex SHA-256 filename stem.
            url_stem = pathlib.PurePosixPath(urlparse(urls[0]).path).stem.lower()
            remote_dur = items[0].get('durationSec')
            dur_ok = (isinstance(remote_dur, (int, float))
                      and abs(Decimal(str(remote_dur)) - Decimal(str(measured[node]['seconds']))) <= Decimal('0.05'))
            hash_ok = (bool(re.fullmatch(r'[0-9a-f]{64}', url_stem))
                       and url_stem == measured[node]['sha256'] and dur_ok)
        if not hash_ok:
            raise ValueError('Actual audio source cannot be matched to the measured local file')
        if params is not None:
            refs = [ref for ref in params.get('audioList', []) if ref['nodeId'] == node]
            if len(refs) != 1 or refs[0].get('url') != urls[0]:
                raise ValueError('Stale audio URL in actual video inputs')
            if params.get('mixedList') is not None:
                mixed = [ref for ref in params['mixedList'] if ref['nodeId'] == node]
                if len(mixed) != 1 or mixed[0].get('url') != urls[0] or mixed[0].get('mediaType') != 'audio':
                    raise ValueError('Stale audio in mixed media inputs')


def cli(args):
    result = subprocess.run(['libtv', *args], text=True, capture_output=True, check=True)
    return read_json(result.stdout)


def supports_extend_prompt(model):
    # These schemas do not expose Wan's extendPrompt setting.
    return model not in ('Seedance 2.6', 'star-video2.6',
                         'Seedance 2.6 Flash', 'star-video2.6-flash',
                         'Seedance 2.5', 'star-video2.5',
                         'Seedance 2.5 Flash', 'star-video2.5-flash',
                         'Seedance 2.5（样片模式）', '即梦1.5 Pro',
                         'Seedance 1.5 Pro', 'seedance-1.5-pro',
                         '可灵 4.0', 'Kling 4.0', 'kling-v4',
                         '可灵 4.5', 'Kling 4.5 Preview', 'kling-v4-5',
                         'MAGI-2', 'magi-2',
                         'MAGI-2.5', 'magi-2.5',
                         'HappyWan', 'happywan')


def supports_enable_sound(model):
    # These schemas do not expose a sound toggle.
    return model not in ('可灵 4.0', 'Kling 4.0', 'kling-v4',
                         '可灵 4.5', 'Kling 4.5 Preview', 'kling-v4-5',
                         'MAGI-2', 'magi-2',
                         'MAGI-2.5', 'magi-2.5')


def video_inputs(task):
    """A standalone text node still supplies the independent prompt readback."""
    text_id = task.get('textNodeId')
    link_text = nonempty_string(text_id) and task.get('connectTextNode', True)
    return ([text_id] if link_text else []) + task['mediaNodeIds']


def preflight(project, task):
    lock, body = validate_task(project, task, require_binding=True)
    expected_incoming = set(video_inputs(task))
    has_text_node = nonempty_string(task.get('textNodeId'))
    text = cli(['node', task['textNodeId'], '-p', task['projectUuid']]) if has_text_node else None
    video = cli(['node', task['videoNodeId'], '-p', task['projectUuid']])
    graph = cli(['project', task['projectUuid']])
    params = video['data']['params']
    if task.get('textNodeId') not in expected_incoming and params.get('textList'):
        raise ValueError('Stale textList present without a connected text node')
    if has_text_node:
        bodies = [body, '\n'.join(text['data']['content']), params['prompt']]
    else:
        bodies = [body, params['prompt']]
    if not is_magi2(task):
        bodies = [value.strip() for value in bodies]
    if len(set(bodies)) != 1:
        raise ValueError('Local/text/video prompt mismatch')
    expected = {'resolution': task['resolution'], 'duration': task['durationSeconds']}
    if supports_ratio_setting(task):
        expected['ratio'] = lock['aspectRatio']
    if supports_enable_sound(task['model']):
        expected['enableSound'] = task.get('enableSound', 'on')
    if 'enablePortraitCheck' in params.get('settings', {}) and task['model'] in (
            'Seedance 2.6', 'star-video2.6', 'Seedance 2.6 Flash', 'star-video2.6-flash',
            'Seedance 2.5', 'star-video2.5', 'Seedance 2.5 Flash', 'star-video2.5-flash'):
        expected['enablePortraitCheck'] = task.get('enablePortraitCheck', 1)
    model_matches = params['model'] == task['model']
    if not model_matches:
        # Some CLI models persist the canonical key or localized display name.
        # Resolve the requested model through the official CLI, never a task-supplied alias.
        schema = cli(['model', task['model']])
        accepted_names = {value.strip() for value in (
                              schema.get('modelKey'), schema.get('modelName'),
                              (schema.get('schema') or {}).get('modelName'))
                          if isinstance(value, str)}
        model_matches = (schema.get('modality') == 'video'
                         and bool(schema.get('modelKey'))
                         and isinstance(params.get('model'), str)
                         and params['model'].strip() in accepted_names)
    if (params['settings'] != expected or not model_matches
            or params['modeType'] != task.get('modeType', 'mixed2video')):
        raise ValueError('Node settings differ from project-locked task')
    advanced = params.get('advancedSettings') or {}
    if supports_extend_prompt(task['model']) and advanced.get('extendPrompt') != 0:
        raise ValueError('Unexpected prompt extension')
    if not supports_extend_prompt(task['model']) and ('extendPrompt' in advanced or 'extendPrompt' in params):
        raise ValueError('Unsupported prompt extension field')
    media = sum((params.get(k + 'List', []) for k in ['image', 'audio', 'video']), [])
    ids = [x['nodeId'] for x in media]
    if len(ids) != len(set(ids)) or set(ids) != set(task['mediaNodeIds']):
        raise ValueError('Actual media references differ')
    if is_wan3(task) or is_magi(task) or task.get('modeType') in ('frames2video', 'image2video') or is_direct_prompt(task):
        for kind in ('image', 'audio', 'video'):
            if any(task['mediaTypes'][ref['nodeId']] != kind for ref in params.get(kind + 'List', [])):
                raise ValueError('Actual media types differ from local audio audit')
    expected_order = sorted(task['mediaNodeIds'], key=lambda n: {'image': 0, 'video': 1, 'audio': 2}[task.get('mediaTypes', {}).get(n, 'image')])
    if task.get('modeType') == 'frames2video':
        # Only image inputs are endpoints; connected voice references must not
        # become a second (last) frame or affect the first/last frame order.
        image_order = [node for node in task['mediaNodeIds'] if task['mediaTypes'][node] == 'image']
        if [x['nodeId'] for x in params.get('imageList', [])] != image_order:
            raise ValueError('Actual first/last image order differs')
    elif task.get('modeType') == 'image2video':
        if params.get('audioList') or params.get('videoList'):
            raise ValueError('KLING45_IMAGE2VIDEO_MEDIA: audio/video inputs are prohibited in image2video')
        if [x['nodeId'] for x in params.get('imageList', [])] != task['mediaNodeIds']:
            raise ValueError('Actual image2video image order differs')
        if params.get('imageListOrder') is not None and params['imageListOrder'] != task['mediaNodeIds']:
            raise ValueError('Actual imageListOrder differs')
        if params.get('mixedListOrder') is not None and params['mixedListOrder'] != task['mediaNodeIds']:
            raise ValueError('Mixed reference order differs')
    else:
        actual_order = params.get('mixedListOrder')
        if task.get('modeType') == 'text2video' and actual_order is None:
            actual_order = []
        if actual_order != expected_order:
            raise ValueError('Mixed reference order differs')
    if params.get('mixedList') is not None and [x['nodeId'] for x in params['mixedList']] != expected_order:
        raise ValueError('Stale mixed media list')
    incoming = {e['source'] for e in graph['edges'] if e['target'] == task['videoNodeId']}
    if incoming != expected_incoming:
        raise ValueError('Actual graph edges differ')
    audio = validate_audio_references(project, task)
    validate_remote_audio(task, audio, params)
    frames = validate_frame_references(project, task)
    if frames and [x['nodeId'] for x in params.get('imageList', [])] != [x['nodeId'] for x in frames]:
        raise ValueError('Actual first/last image order differs')
    validate_remote_frames(task, frames, params)
    images = validate_image_references(project, task)
    validate_remote_images(task, images, params)
    hash_key = 'twoPromptSha256' if is_direct_prompt(task) else 'threePromptSha256'
    return {'projectLock': lock, hash_key: [hashlib.sha256(x.encode()).hexdigest() for x in bodies],
            'settings': expected, 'mediaAndEdges': 'PASS', 'audioReferences': audio,
            'frameReferences': frames, 'imageReferences': images}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action', choices=['check', 'create', 'run', 'media'])
    ap.add_argument('--project-dir', required=True)
    ap.add_argument('--task')
    ap.add_argument('--file')
    ap.add_argument('--final', action='store_true')
    args = ap.parse_args()
    lock = load_lock(args.project_dir)
    if args.action == 'media':
        path = project_file(args.project_dir, args.file)
        probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'json', str(path)], text=True))['streams'][0]
        check_dimensions(lock, probe['width'], probe['height'])
        if args.final and (probe['width'], probe['height']) != (lock['timelineWidth'], lock['timelineHeight']):
            raise ValueError('Final dimensions differ from locked timeline')
        print(json.dumps({'status': 'PASS', 'dimensions': probe, 'lock': lock}, ensure_ascii=False)); return
    task_path = project_file(args.project_dir, args.task)
    task = read_json(task_path.read_text(encoding='utf-8'))
    lock, body = validate_task(args.project_dir, task, require_binding=args.action != 'check')
    if args.action == 'check':
        print(json.dumps({'status': 'PASS', 'projectLock': lock,
                          'audioReferences': validate_audio_references(args.project_dir, task),
                          'imageReferences': validate_image_references(args.project_dir, task)}, ensure_ascii=False)); return
    if args.action == 'create':
        if task.get('videoNodeId'):
            raise ValueError('Task already has videoNodeId; no duplicate creation')
        if task.get('connectTextNode') is True:
            raise ValueError('Creating video nodes with connected text nodes is prohibited; set connectTextNode=false')
        validate_remote_audio(task, validate_audio_references(args.project_dir, task))
        validate_remote_frames(task, validate_frame_references(args.project_dir, task))
        validate_remote_images(task, validate_image_references(args.project_dir, task))
        command = ['node', '--x', str(task['x']), '--y', str(task['y']), 'create', task['name'], '-p', task['projectUuid'], '-t', 'video']
        settings = [f"model={task['model']}", f"modeType={task.get('modeType', 'mixed2video')}"]
        if supports_ratio_setting(task):
            settings.append(f"ratio={lock['aspectRatio']}")
        settings.extend([f"resolution={task['resolution']}", f"duration={task['durationSeconds']}", 'count=1'])
        if supports_enable_sound(task['model']):
            settings.append(f"enableSound={task.get('enableSound', 'on')}")
        if supports_extend_prompt(task['model']):
            settings.append('extendPrompt=0')
        for setting in settings:
            command.extend(['-s', setting])
        # Never wire a text node into a newly created video node (2026-12-24 SOP hard rule).
        for node in task['mediaNodeIds']:
            command.extend(['--left', node])
        result = cli(command + ['--prompt', body])
        task['connectTextNode'] = False
        task['videoNodeId'] = result.get('nodeKey') or result.get('newNodeKey')
        if not task['videoNodeId']: raise ValueError('Created node response missing ID; inspect before retry')
        task_path.write_text(json.dumps(task, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False)); return
    if task.get('runDispatched'):
        raise ValueError('Already dispatched; inspect existing run instead of retrying')
    evidence = preflight(args.project_dir, task)
    task['preflight'] = evidence
    task['runDispatched'] = True
    task_path.write_text(json.dumps(task, ensure_ascii=False, indent=2) + '\n')
    # CLI waits for terminal state. No second submission or external task polling.
    subprocess.run(['libtv', 'node', task['videoNodeId'], '-p', task['projectUuid'], '--run'], check=True)

if __name__ == '__main__':
    try: main()
    except (ValueError, InvalidOperation, KeyError, TypeError, AttributeError, IndexError, OSError, subprocess.CalledProcessError) as exc:
        print(f'VIDEO_FORMAT_GATE_BLOCKED: {exc}', file=sys.stderr); sys.exit(1)
