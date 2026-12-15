"""Parse a scene script without rewriting the original, or speaking stage directions."""
from __future__ import annotations

import hashlib
import re

SCENE = re.compile(r"^#{1,5}\s*(?:场次\s*)?((?:EP)?\d+[-－.]\d+[A-Za-z]?|(?:EP\d+-)?S\d+)\s*[｜|·:：]?\s*(.*)$", re.I)
STAMP = r"(?:\d+:)?\d{1,3}:\d{2}(?:\.\d+)?"
WINDOW = re.compile(rf"({STAMP})\s*(?:[-–—~～至]|->|→)+\s*({STAMP})")
ROLE = re.compile(r"^\*\*([^*\n]{1,35}?)\*\*\s*([（(].*?[）)])?\s*(?:[：:]\s*(.+))?$")
ACTION = re.compile(r"^[△▲▷]\s*")
INLINE = re.compile(r"""[：:]\s*(?:“([^”]+)”|「([^」]+)」|"([^"]+)")""")
NON_NAMES = {"出场人物", "人物", "地点", "时间", "场次", "空间锚点", "备注", "片名", "字幕", "屏幕", "画面", "转场", "场景", "时长"}
DEFAULTS = ["BV021_streaming", "BV007_streaming", "BV001_fast_streaming",
            "zh_female_xiaopengyou", "zh_male_huoli", "BV107_streaming"]


def strip_markup(s):
    return s.replace('**', '').replace('`', '').strip()


def characters(s):
    return sum(c.isalnum() for c in s)


def seconds(stamp):
    parts = [float(i) for i in stamp.replace('：', ':').split(':')]
    if max(parts[1:]) >= 60:
        raise ValueError(f"非法时间 {stamp}")
    return sum(n * 60 ** i for i, n in enumerate(reversed(parts)))


def timing(action):
    """Nonverbal beat in seconds. No conversion from text length to spoken duration."""
    span = re.match(r"([\d.]+)s\s*[-–—~]\s*([\d.]+)s", action)
    if span:
        return round(float(span[2]) - float(span[1]), 6), "script-range"
    hold = re.search(r"(?<![\d.])([0-9]+(?:\.\d+)?|[一二两三四五六七八九十半])\s*秒(?!钟?前|针|后再)", action)
    if hold:
        n = hold[1]
        v = {"半": .5, "两": 2, **{k: i for i, k in enumerate('零一二三四五六七八九十')}}
        return (v[n] if n in v else float(n)), "script-hold"
    if "半拍" in action and characters(action) < 10:
        return .25, "half-beat"
    # Blocking proxy, intentionally exposed and independent from the scene budget.
    return round(min(2.5, .35 + .02 * characters(action)), 2), "estimate"


def role_match(line):
    match = ROLE.match(line)
    if not match:
        return None
    name = match[1].strip().rstrip('：:')
    if name.startswith(("场次过渡", "场景过渡", "片名转场", "（第", "【")) or name in NON_NAMES or not re.fullmatch(r"[\w·/ \-（()）.、]{1,24}", name):
        return None
    return name, match[2] or "", match[3]


def parse(text, config=None):
    """Return serialisable line-addressed cues, grouped by scene and time window."""
    cfg = config or {}
    lines = text.lstrip('\ufeff').splitlines()
    names = {r[0] for ln in lines if (r := role_match(ln.strip()))}
    names.update(cfg.get('voices', {}))
    names = sorted(names, key=lambda s: (-len(s), s))
    scenes, sections, cues, notes = [], [], [], []
    scene = section = None
    last_end = None
    nlines = 0
    actors = {}
    used_inline, used_actions = set(), set()

    def start_section(number, title='', window=None):
        nonlocal section, last_end
        a, b = None, None
        if window:
            a, b = map(seconds, window.groups())
            if b <= a:
                raise ValueError(f"L{number} 时码结束必须晚于起始")
            if last_end is not None and abs(a - last_end) > .001:
                notes.append(f"L{number} 预算时码与上段相差 {a-last_end:+.3f} 秒。分段预算独立相加。")
            last_end = b
        scene['parts'] += 1
        section = dict(id=f"{scene['id']}.{scene['parts']}", scene=scene['id'], title=title or scene['title'],
                       sourceLine=number, plannedStart=a, plannedEnd=b,
                       budget=round(b-a, 3) if window else None)
        sections.append(section)

    def emit(kind, number, words, **kwargs):
        if not section:
            start_section(number)
        record = dict(type=kind, sourceLine=number, scene=scene['id'], section=section['id'],
                      text=words, **kwargs)
        cues.append(record)

    def speak(number, name, words, direction='', inline=False):
        nonlocal nlines
        words = strip_markup(words)
        if not words:
            raise ValueError(f"L{number} 台词为空")
        voice = cfg.get('voices', {}).get(name)
        if not voice:
            if name not in actors:
                notes.append(f"{name} 使用自动分配的临时音色，请核对。")
            voice = actors.get(name, DEFAULTS[len(actors) % len(DEFAULTS)])
        if not isinstance(voice, str) or not voice.strip() or '|' in voice:
            raise ValueError(f"L{number} 音色 ID 无效")
        actors[name] = voice
        nlines += 1
        key = hashlib.sha256(f"{voice}|{words}".encode("utf-8")).hexdigest()
        emit("line", number, words, id=f"D{nlines:03d}", speaker=name, voice=voice,
             key=key, direction=direction, inline=inline, chars=characters(words))

    skip = 0
    for idx, raw in enumerate(lines, 1):
        line = raw.strip()
        if idx <= skip or not line or line.startswith(('---', '<!--', '|')):
            continue
        sm = SCENE.match(line)
        win = WINDOW.search(line.replace('：', ':')) if line.startswith('#') else None
        if sm:
            sid = sm[1].replace('－', '-')
            if any(item['id'] == sid for item in scenes):
                raise ValueError(f"L{idx} 场次号重复 {sid}")
            scene = dict(id=sid, title=sm[2], sourceLine=idx, parts=0)
            scenes.append(scene)
            section = None
            # A scene heading can describe the story clock while the child
            # headings carry the edit clock. Never count both as budgets.
            if win:
                next_line = next((s.strip() for s in lines[idx:] if s.strip()), '')
                child_clock = (next_line.startswith('#') and not SCENE.match(next_line)
                               and WINDOW.search(next_line.replace('：', ':')))
                prefix = line[:win.start()]
                story_clock = re.search(
                    r'(?:周[一二三四五六日天]|星期[一二三四五六日天]|上午|下午|中午|凌晨|晚上|'
                    r'清晨|午夜|傍晚|夜里|当日|次日|当天|剧情时间|\d+月\d+日)\s*[`*]*\s*$', prefix)
                if child_clock or story_clock:
                    continue
                start_section(idx, sm[2], win)
            continue
        if not scene:
            continue
        if win:
            start_section(idx, line[win.end():].strip(' ｜|·　'), win)
            continue
        if line.startswith('#'):
            if re.search(r"逐字台词|对白清单|台词清单|附录", line):
                break
            continue
        if line.startswith('>'):
            emit("display", idx, strip_markup(line.lstrip('>')))
            continue
        if ACTION.match(line):
            words = strip_markup(ACTION.sub('', line))
            length, method = timing(words)
            if str(idx) in cfg.get('actionSeconds', {}):
                length = float(cfg['actionSeconds'][str(idx)])
                method = "manual"
                used_actions.add(str(idx))
            if not 0 <= length <= 3600:
                raise ValueError(f"L{idx} 动作时长越界")
            emit("action", idx, words, pause=length, method=method)
            quotes = list(INLINE.finditer(words))
            override = cfg.get('inline', {}).get(str(idx), None)
            if quotes:
                if override is not None:
                    used_inline.add(str(idx))
                if override is False:
                    continue
                if len(quotes) > 1 and not isinstance(override, list):
                    notes.append(f"L{idx} 多处行内引语，请用 inline 逐个指定说话人。")
                    continue
                for pos, quote in enumerate(quotes):
                    prefix = words[:quote.start()]
                    actor = next((n for n in names if prefix.startswith(n)), None)
                    if re.search(r'写着|输入框|屏幕|出现|弹出|敲出|显示|牌子|字幕', prefix):
                        actor = None
                    if isinstance(override, list):
                        if len(override) != len(quotes):
                            raise ValueError(f"L{idx} 行内说话人数不符")
                        actor = override[pos]
                    elif override is not None:
                        actor = override
                    if actor is False:
                        continue
                    if actor:
                        speak(idx, actor, next(t for t in quote.groups() if t), inline=True)
                    else:
                        notes.append(f"L{idx} 行内引语未分配角色，保留在动作中。请用 inline 指定或设 false。")
            continue
        role = role_match(line)
        if role:
            name, note, words = role
            source_line = idx
            n = idx
            if not words:
                while n < len(lines) and not lines[n].strip():
                    n += 1
                body = []
                while n < len(lines):
                    next_line = lines[n].strip()
                    if not next_line or next_line.startswith(('#', '>', '---', '|', '<!--')) or ACTION.match(next_line) or role_match(next_line):
                        break
                    body.append(next_line)
                    n += 1
                if not body:
                    if note:
                        raise ValueError(f"L{idx} {name} 缺少台词")
                    emit("display", idx, strip_markup(line))
                    continue
                skip = n
                source_line = n-len(body)+1
                words = '\n'.join(body)
            speak(source_line, name, words, note)
        elif line.startswith('**'):
            emit("display", idx, strip_markup(line))
        else:
            notes.append(f"L{idx} 未识别为对白，原文保留在文本记录中。")
            emit("display", idx, line)
    if not scenes or not cues:
        raise ValueError("找不到场次或内容，请检查 Markdown 场次标题")
    if any(s['parts'] == 0 for s in scenes):
        raise ValueError("存在空场次，请核对标题和台词")
    for field, used in [('actionSeconds', used_actions), ('inline', used_inline)]:
        missing = set(cfg.get(field, {})) - used
        if missing:
            raise ValueError(f"原文行号失配 {field} {sorted(missing)}，请更新配置")
    return dict(scenes=scenes, sections=sections, cues=cues, warnings=notes, voices=actors)
