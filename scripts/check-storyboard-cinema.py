#!/usr/bin/env python3
"""
Cinema & Anti-PPT Storyboard Quality Gate for drama-material-center.

Complements scripts/check-episode-local.py (engineering & binding gate) by
checking video-shot-prompt-v2 prompts for cinematic craft and anti-PPT defects:
  1. META_LEAK (FAIL): Internal planning terms / workflow labels leaked into prompt body
  2. TIMELINE_INTEGRITY (FAIL): Shot timestamp coverage, contiguity, and no inner timestamps
  3. PPT_STATIC_TALKING_HEAD (FAIL/WARN): Long static talking-head shots with zero blocking,
     zero hand/prop Business, and zero camera/focus motion (allows motivated long takes!)
  4. ABSTRACT_EMOTION_ONLY (WARN): Abstract emotion adjectives without physical/visible anchors
  5. CONSECUTIVE_FLAT_SHOTS (WARN): 3+ consecutive static shots with identical framing
  6. EPISODE_FIXED_CAMERA_RATIO (WARN): Over-reliance on static framing across an episode
  7. LONG_DIALOGUE_NO_RELATION_SHOT (WARN): Multi-speaker dialogue episode with zero two-shot/OTS
  8. OFFSCREEN_NAME_LEAK (WARN): Unbound off-screen character full name in non-dialogue prose
  9. POSTURE_REGRESSION (WARN): Sudden posture reversion across consecutive shots without transition
 10. DIALOGUE_DUPLICATE_IN_SOUND (WARN): Same verbatim dialogue line repeated in both picture and sound fields (P06-C)
 11. NEGATIVE_STACKING_RISK (WARN): Dense stacking of negative prohibitions inside one shot (P04/P07)
 12. LITERAL_FREEZE_RISK (WARN): Literal freeze/blur-prone action metaphors such as "化作一道光" or "定在半空"
 13. CHOPPY_FRAGMENTATION (WARN): Over-fragmented rapid short cuts (<2.5s) in non-combat/non-montage units
 14. FAKE_SPLIT_ONE_TAKE (FAIL): Prompt declares a full/continuous one-take ("全段一镜到底"/"全部为一个连续长镜头"/"不作为剪辑点") yet splits that continuous take into multiple ### sub-blocks or "进度N" headings
 15. DIALOGUE_PACING_OVERLOAD & TIMING_SELF_CONTRADICTION (FAIL/WARN): Per-shot spoken dialogue character rate overload or explicit in-prose duration (e.g. "完整播放15秒语音") exceeding the shot's own duration
 16. DIRECTOR_INTENT (WARN): Explanations of a later reveal in model-facing prose
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SHOT_HEADING_RE = re.compile(
    r"^###\s*(\d+(?:\.\d+)?)s\s*[–—\-~至到]\s*(\d+(?:\.\d+)?)s\s*[｜|]\s*镜头\s*(\d+)\s*[：:]\s*(.+?)\s*$"
)
TOTAL_DURATION_RE = re.compile(r"总时长[：:]\s*(\d+(?:\.\d+)?)\s*秒")
FIELD_RE = re.compile(
    r"^\*\*(景别与镜头运动|画面与动作|光影表现|音效)[：:]\*\*\s*(.*)$"
)
INNER_TIMESTAMP_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*]\s*)?\d+(?:\.\d+)?s?\s*[–—\-~至]\s*\d+(?:\.\d+)?s\s*[：:｜|]"
)
ASSET_CHAR_LINE_RE = re.compile(r"^\s*-\s*\{\{[^}]+\}\}\s*[｜|]\s*([^｜|\n]+)")
VOICE_ASSET_LINE_RE = re.compile(
    r"^\s*-\s*\{\{(?:Mixed\s+\d+|Node\s+a-[\w-]+)\}\}\s*[｜|]\s*"
    r"([^｜|\n]+?)\s*(?:固定)?(?:音色(?:锚点)?|声音|原声)(?:\s+v\d+)?\s*[｜|]"
)
DIALOGUE_QUOTE_RE = re.compile(r"[「“\"]([^」”\"\n]{2,})[」”\"]")
SPEAKER_RE = re.compile(r"([\u4e00-\u9fff]{2,5})\s*[：:]\s*[「“\"]")
SPOKEN_LINE_RE = re.compile(
    r"([^\n：“”「」『』]{1,18})\s*[：:]\s*[「“\"]([^」”\"\n]{2,})[」”\"]"
)
NON_SPOKEN_PREFIX_RE = re.compile(r"(?:画面文字|字幕|文字|字样|显示|写着|标明|标注|按钮|标题|牌面)$")
ZH_CHAR_RE = re.compile(r"[\u4e00-\u9fff0-9]")
EXPLICIT_PLAY_DURATION_RE = re.compile(
    r"(?:完整播放|完整录下|完整听完|播完|停留(?:清晰可读)?(?:约|足足)?|停顿|静默|沉默|悬停(?:足足)?)\s*([0-9]+(?:\.[0-9]+)?|[一二两三四五六七八九十]+)\s*秒"
)


def parse_zh_or_num_seconds(raw: str) -> float | None:
    try:
        return float(raw)
    except ValueError:
        pass
    digits = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if raw == "十":
        return 10.0
    if "十" in raw:
        left, right = raw.split("十", 1)
        tens = digits.get(left, 1) if left else 1
        ones = digits.get(right, 0) if right else 0
        return float(tens * 10 + ones)
    if raw in digits:
        return float(digits[raw])
    return None


def extract_spoken_dialogue_lines(picture: str) -> list[tuple[str, str]]:
    lines: list[tuple[str, str]] = []
    for m in SPOKEN_LINE_RE.finditer(picture):
        prefix = m.group(1).strip()
        quote = m.group(2).strip()
        if NON_SPOKEN_PREFIX_RE.search(prefix):
            continue
        lines.append((prefix, quote))
    return lines

META_LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("情境映射代码(E01-E15)", re.compile(r"(?<![A-Za-z0-9])E(?:0[1-9]|1[0-5])(?![A-Za-z0-9])")),
    ("内部规划术语", re.compile(r"(?:权力几何|执行回执|末态继承|拼接节点|情绪锚点表|单镜头模板|分镜预览|雷区白名单|情境映射)")),
    ("内部英文/转场术语", re.compile(r"\b(?:Business|Proxemics|J-cut|L-cut|Match\s*Cut|Whip\s*Pan|Sound\s*Bridge|Hit-Stop)\b", re.IGNORECASE)),
    ("规划层元标签", re.compile(r"(?:^|\n)\s*(?:状态|重音)[：:]")),
    ("敷衍占位词", re.compile(r"(?:同上|其余同理|格式参照前文|继承上一镜|详见上文)")),
    ("导演评审元注释(P06-B)", re.compile(r"(?:之所以这样写|上次失败|为了防止模型|防止模型误解|避免模型误解|仅供内部参考)")),
]

DIRECTOR_INTENT_RE = re.compile(
    r"(?:保留|留足|制造|营造|维持|藏住|保持)(?:剧情|身份|能力|底牌|反转)?悬念"
    r"|(?:留到|留待|等到|放到)(?:后面|后续|正叙|下集|下一集|后文|后半段)(?:再|才)?(?:揭晓|揭露|揭开|交代|解释)"
    r"|为(?:后面|后续|正叙|下集|下一集|后文|后半段)(?:埋下?伏笔|做铺垫)"
)
NEGATIVE_PROHIBITION_RE = re.compile(r"(?:不要|切勿|切忌|禁止|严禁|不许|不准|不得|不允许|别让|别把|别再)")
LITERAL_FREEZE_RE = re.compile(r"(?:化作一道光|化作残影|化作烟雾|定在半空|仿佛一切静止|时间仿佛静止|子弹时间|升格慢放)")
FULL_ONE_TAKE_DECL_RE = re.compile(r"(?:全部为一个连续长镜头|全段一镜到底|全段为一个连续长镜头|不作为剪辑点)")
FAKE_PROGRESS_HEADING_RE = re.compile(r"^###\s*.*(?:进度\s*\d+|连续不切)", re.MULTILINE)

STATIC_CAMERA_RE = re.compile(r"(?:固定机位|固定镜头|固定反打|固定正打|固定拍|固定肩上|稳住[^，。；]*焦点|保持固定|静止机位)")
CAMERA_MOTION_RE = re.compile(
    r"(?:缓推|慢推|推近|推进|推镜|拉远|后拉|拉镜|横移|侧移|跟拍|跟随|摇向|摇镜|微摇|急摇|甩镜|环绕|绕行|绕肩|升降|升镜|降镜|手持|呼吸感晃动|变焦|移焦|焦点从|焦点转|焦点移|焦点切|跟移|轨道|俯冲|一镜到底|连续长镜|滚转|贴地滑铲)"
)
ACTION_MICRO_CUT_RE = re.compile(
    r"(?:蓄力|打斗|格斗|交锋|挥拳|格挡|闪避|飞踢|踢击|劈砍|斩击|弹射|喷丝|追逐|追击|爆炸|撞击|冲击波|蒙太奇|快剪|片头)"
)

BLOCKING_ACTION_RE = re.compile(
    r"(?:起身|站起|坐下|坐回|转身|迈步|走向|走近|走去|走过|绕过|跨过|退步|后退|退后|退开|逼近|前压|上前半步|上前|跨入|冲入|扑向|弯腰|蹲下|跪下|离席|进门|出门|推门|拉门|关门)"
)
BUSINESS_ACTION_RE = re.compile(
    r"(?:推回|推向|递给|递出|接过|拿起|放下|合上(?!嘴|双唇|口|眼|双眼|眼皮)|打开(?!嘴|口)|翻开|翻页|抱起|抱着|拍桌|拍案|按住|按在|双掌按|甩向|甩出|撕开|撕碎|倒茶|倒水|擦拭|摘下|戴上|扣上|解开|敲击|敲桌|握紧|攥紧|捏住|指向|敲了敲|放回|塞进|抽出|拔出|挥出|挥拳|格挡|闪避|劈|斩|踢|踹|抓起|拎起|刷卡|签字|落笔|划掉|点开|熄屏|亮屏|挂断)"
)

ABSTRACT_EMOTION_RE = re.compile(
    r"(?:略带怒意|很生气|非常愤怒|十分紧张|悲伤地|伤心地|开心地|得意地|冷漠地|愤怒地|惊讶地|心虚地|平静地说|无奈地|痛苦地|激动地说)"
)
VISIBLE_BODY_RE = re.compile(
    r"(?:眼|瞳|眉|睫|唇|嘴|下颌|咬肌|喉|肩|胸|呼吸|换气|吸气|呼气|手|指|掌|拳|腕|步|腰|背|颈|头|泪|发红|泛红|颤|绷紧|抿|吞咽|耸|垂|抬眼|瞥|盯|凝视|转身|前倾|后撤)"
)

SHOT_SIZE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("大特写", re.compile(r"(?:大特写|极端特写|微距)")),
    ("特写", re.compile(r"特写")),
    ("中近景", re.compile(r"中近景")),
    ("近景", re.compile(r"(?:近景|肩上|胸像|肩部以上)")),
    ("中全景", re.compile(r"中全景")),
    ("中景", re.compile(r"(?:中景|半身)")),
    ("远景", re.compile(r"(?:大远景|远景|中远景)")),
    ("全景", re.compile(r"全景")),
]

RELATION_SHOT_RE = re.compile(
    r"(?:双人|两人|二人|同框|过肩|越过[^，。；]{1,8}肩|越[^，。；]{1,6}肩|前景[^，。；]{0,12}(?:肩|侧脸|背影)|三人|群像|双方)"
)

STAND_UP_RE = re.compile(r"(?:起身|站起|站直|从椅子上站起|撑起)")
LYING_SITTING_RE = re.compile(r"(?:平躺|躺在|卧在|蜷缩|坐在|坐着)")
POSTURE_TRANSITION_RE = re.compile(r"(?:坐下|坐回|跌回|躺回|倒回|退坐|瘫坐|跌坐)")

PROFILES: dict[str, dict[str, float]] = {
    "balanced": {
        "ppt_warn_sec": 7.0,
        "ppt_fail_sec": 10.0,
        "max_static_ratio": 0.70,
        "cps_warn": 4.0,
        "cps_fail": 4.8,
    },
    "punchy": {
        "ppt_warn_sec": 6.0,
        "ppt_fail_sec": 8.0,
        "max_static_ratio": 0.55,
        "cps_warn": 4.3,
        "cps_fail": 5.0,
    },
    "restrained": {
        "ppt_warn_sec": 10.0,
        "ppt_fail_sec": 14.0,
        "max_static_ratio": 0.85,
        "cps_warn": 3.6,
        "cps_fail": 4.4,
    },
}


@dataclass
class Issue:
    severity: str  # FAIL | WARN
    code: str
    location: str
    message: str


@dataclass
class Shot:
    index: int
    start: float
    end: float
    title: str
    camera: str = ""
    picture: str = ""
    lighting: str = ""
    sound: str = ""

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 3)


@dataclass
class ParsedUnit:
    path: Path
    declared_duration: float | None
    bound_characters: list[str]
    bound_voices: set[str]
    atmosphere: str
    shots: list[Shot]
    raw_text: str


def detect_shot_size(camera_text: str) -> str:
    for label, pattern in SHOT_SIZE_PATTERNS:
        if pattern.search(camera_text):
            return label
    return "未知"


def strip_dialogue(text: str) -> str:
    return DIALOGUE_QUOTE_RE.sub("「」", text)


def parse_prompt_file(path: Path) -> ParsedUnit:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    declared_duration: float | None = None
    first_lines = "\n".join(lines[:5])
    dur_match = TOTAL_DURATION_RE.search(first_lines)
    if dur_match:
        declared_duration = float(dur_match.group(1))

    bound_characters: list[str] = []
    bound_voices: set[str] = set()
    asset_section = ""
    in_atmosphere = False
    in_timeline = False
    atmosphere_lines: list[str] = []
    shots: list[Shot] = []
    current_shot: Shot | None = None
    current_field: str | None = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("**人物资产"):
            asset_section = "characters"
            in_atmosphere = False
            continue
        if stripped.startswith("**声音资产"):
            asset_section = "voices"
            in_atmosphere = False
            continue
        if stripped.startswith("**") and stripped.endswith("**") and "资产" in stripped:
            asset_section = ""
            continue
        if stripped.startswith("[整体场景与氛围]"):
            asset_section = ""
            in_atmosphere = True
            in_timeline = False
            continue
        if stripped.startswith("【多分镜时间轴】"):
            asset_section = ""
            in_atmosphere = False
            in_timeline = True
            continue

        if asset_section == "voices":
            voice = VOICE_ASSET_LINE_RE.match(line)
            if voice:
                bound_voices.add(voice.group(1).strip())
            continue
        if asset_section == "characters":
            m_char = ASSET_CHAR_LINE_RE.match(line)
            if m_char:
                name = m_char.group(1).strip()
                if name and name not in bound_characters:
                    bound_characters.append(name)
            continue

        if in_atmosphere:
            atmosphere_lines.append(line)
            continue

        if in_timeline:
            m_shot = SHOT_HEADING_RE.match(stripped)
            if m_shot:
                current_shot = Shot(
                    index=int(m_shot.group(3)),
                    start=float(m_shot.group(1)),
                    end=float(m_shot.group(2)),
                    title=m_shot.group(4).strip(),
                )
                shots.append(current_shot)
                current_field = None
                continue

            if current_shot is not None:
                m_field = FIELD_RE.match(stripped)
                if m_field:
                    fname = m_field.group(1)
                    fval = m_field.group(2).strip()
                    current_field = fname
                    if fname == "景别与镜头运动":
                        current_shot.camera = fval
                    elif fname == "画面与动作":
                        current_shot.picture = fval
                    elif fname == "光影表现":
                        current_shot.lighting = fval
                    elif fname == "音效":
                        current_shot.sound = fval
                elif stripped and stripped != "---" and current_field:
                    if current_field == "景别与镜头运动":
                        current_shot.camera = (current_shot.camera + "\n" + stripped).strip()
                    elif current_field == "画面与动作":
                        current_shot.picture = (current_shot.picture + "\n" + stripped).strip()
                    elif current_field == "光影表现":
                        current_shot.lighting = (current_shot.lighting + "\n" + stripped).strip()
                    elif current_field == "音效":
                        current_shot.sound = (current_shot.sound + "\n" + stripped).strip()

    return ParsedUnit(
        path=path,
        declared_duration=declared_duration,
        bound_characters=bound_characters,
        bound_voices=bound_voices,
        atmosphere="\n".join(atmosphere_lines).strip(),
        shots=shots,
        raw_text=text,
    )


def is_static_camera(camera_text: str) -> bool:
    if CAMERA_MOTION_RE.search(camera_text):
        return False
    return True if (STATIC_CAMERA_RE.search(camera_text) or not CAMERA_MOTION_RE.search(camera_text)) else False


def check_unit(
    unit: ParsedUnit,
    profile_cfg: dict[str, float],
    known_characters: set[str],
) -> tuple[list[Issue], dict[str, Any]]:
    issues: list[Issue] = []
    unit_name = unit.path.name

    # 1. Timeline integrity & anti-fake-split one-take guard
    timeline_section = unit.raw_text.split("【多分镜时间轴】", 1)[1] if "【多分镜时间轴】" in unit.raw_text else unit.raw_text
    h3_count = len(re.findall(r"^###\s+", timeline_section, re.MULTILINE))
    if FAKE_PROGRESS_HEADING_RE.search(timeline_section):
        issues.append(
            Issue(
                "FAIL",
                "FAKE_SPLIT_ONE_TAKE",
                unit_name,
                "检测到一镜到底被伪拆成「### ...进度N / 连续不切」子标题块；一镜到底必须合并为单一镜头块（### 0.0s–Xs｜镜头1：...），内部用自然段顺叙推进，严禁出现子标题与分隔线。",
            )
        )
    elif FULL_ONE_TAKE_DECL_RE.search(unit.raw_text) and h3_count > 1:
        issues.append(
            Issue(
                "FAIL",
                "FAKE_SPLIT_ONE_TAKE",
                unit_name,
                f"正文声明了全段一镜到底/不作为剪辑点，但时间轴内仍拆出了 {h3_count} 个 ### 镜头块；全段一镜到底只允许保留 1 个标准镜头块，避免模型按块擅自切镜。",
            )
        )

    if not unit.shots:
        issues.append(
            Issue("FAIL", "TIMELINE_INTEGRITY", unit_name, "未解析到【多分镜时间轴】下的标准镜头块（### 0.0s–Xs｜镜头N：标题）。")
        )
        return issues, {"shots": 0, "static_shots": 0, "dialogue_shots": 0, "relation_shots": 0, "speakers": set()}

    prev_end = 0.0
    for idx, shot in enumerate(unit.shots):
        loc = f"{unit_name}::镜头{shot.index}({shot.start:.1f}s–{shot.end:.1f}s)"
        if shot.end <= shot.start:
            issues.append(Issue("FAIL", "TIMELINE_INTEGRITY", loc, f"镜头结束时间 {shot.end}s 必须大于开始时间 {shot.start}s。"))
        if idx == 0 and abs(shot.start - 0.0) > 0.05:
            issues.append(Issue("FAIL", "TIMELINE_INTEGRITY", loc, f"首镜必须从 0.0s 起算，当前为 {shot.start}s。"))
        elif idx > 0 and abs(shot.start - prev_end) > 0.05:
            issues.append(Issue("FAIL", "TIMELINE_INTEGRITY", loc, f"时间轴断档或重叠：上镜结束 {prev_end}s，本镜开始 {shot.start}s。"))
        prev_end = shot.end

        if INNER_TIMESTAMP_RE.search(shot.picture):
            issues.append(Issue("FAIL", "TIMELINE_INTEGRITY", loc, "画面与动作正文内检测到嵌套时间段/镜内节拍表，违反单层镜头格式。"))

    if unit.declared_duration is not None and abs(prev_end - unit.declared_duration) > 0.1:
        issues.append(
            Issue(
                "FAIL",
                "TIMELINE_INTEGRITY",
                unit_name,
                f"镜头累计时长 {prev_end:.1f}s 与摘要声明总时长 {unit.declared_duration:.1f}s 不一致。",
            )
        )

    # 2. Meta-language / planning term leaks (exclude quoted verbatim dialogue per P06 CONTENT boundary)
    body_for_meta = unit.atmosphere + "\n" + "\n".join(
        f"{s.camera}\n{strip_dialogue(s.picture)}\n{s.lighting}\n{strip_dialogue(s.sound)}" for s in unit.shots
    )
    for label, pattern in META_LEAK_PATTERNS:
        m = pattern.search(body_for_meta)
        if m:
            issues.append(
                Issue("FAIL", "META_LEAK", unit_name, f"检测到{label}泄漏进视频模型正文：「{m.group(0).strip()}」。内部规划词不得写入执行正文。")
            )

    # Check the headers and asset descriptions too. A speaker or a visible
    # sign can legitimately use these words. Never rewrite the source.
    for number, line in enumerate(unit.raw_text.splitlines(), 1):
        match = DIRECTOR_INTENT_RE.search(strip_dialogue(re.sub(r"『[^』]*』", "", line)))
        if match:
            issues.append(Issue(
                "WARN", "DIRECTOR_INTENT", f"{unit_name}:{number}",
                f"「{match[0]}」可能是导演说明。请移出创作意图，改写为当前可见动作、声音或切出状态。",
            ))

    # 3. Shot-level checks
    static_count = 0
    dialogue_count = 0
    relation_count = 0
    speakers: set[str] = set()
    shot_meta_seq: list[tuple[str, bool, str]] = []
    unit_stood_up = False

    for shot in unit.shots:
        loc = f"{unit_name}::镜头{shot.index}({shot.start:.1f}s–{shot.end:.1f}s)"
        static_cam = is_static_camera(shot.camera)
        if static_cam:
            static_count += 1

        shot_size = detect_shot_size(shot.camera)
        shot_meta_seq.append((shot_size, static_cam, loc))

        has_dialogue = bool(DIALOGUE_QUOTE_RE.search(shot.picture))
        if has_dialogue:
            dialogue_count += 1
            for sp in SPEAKER_RE.findall(shot.picture):
                speakers.add(sp)

        if RELATION_SHOT_RE.search(shot.camera) or RELATION_SHOT_RE.search(shot.picture):
            relation_count += 1

        # 3a. Anti-PPT static talking head (smart: allows motivated long takes!)
        non_dialogue_pic = strip_dialogue(shot.picture)
        has_blocking = bool(BLOCKING_ACTION_RE.search(non_dialogue_pic))
        has_business = bool(BUSINESS_ACTION_RE.search(non_dialogue_pic))
        if has_dialogue and static_cam and not has_blocking and not has_business:
            if shot.duration >= profile_cfg["ppt_fail_sec"]:
                issues.append(
                    Issue(
                        "FAIL",
                        "PPT_STATIC_TALKING_HEAD",
                        loc,
                        f"单镜长达 {shot.duration:.1f}s 且为固定机位站桩念词（无走位调度、无手上活 Business、无运镜/焦点推进）。请改为：同视向拆多镜、增加镜内走位/手上活/运镜，或切听者反应+声桥。",
                    )
                )
            elif shot.duration >= profile_cfg["ppt_warn_sec"]:
                issues.append(
                    Issue(
                        "WARN",
                        "PPT_STATIC_TALKING_HEAD",
                        loc,
                        f"单镜 {shot.duration:.1f}s 为固定机位站桩念词，缺少走位、手上活或运镜变化，存在 PPT 感风险。",
                    )
                )

        # 3b. Abstract emotion without visible physical anchors
        m_abs = ABSTRACT_EMOTION_RE.search(non_dialogue_pic)
        if m_abs and not VISIBLE_BODY_RE.search(non_dialogue_pic):
            issues.append(
                Issue(
                    "WARN",
                    "ABSTRACT_EMOTION_ONLY",
                    loc,
                    f"出现抽象情绪词「{m_abs.group(0)}」但缺少可见身体/微表情落点（眼/眉/下颌/呼吸/手势）。",
                )
            )

        # 3c. Off-screen unbound full name leak (allow exact speaker prefix when voice is bound)
        if known_characters and unit.bound_characters:
            unbound = known_characters - set(unit.bound_characters)
            for uname in sorted(unbound):
                picture = non_dialogue_pic
                if uname in unit.bound_voices:
                    # A voice credit can identify an off-screen speaker without putting them in frame.
                    attribution = rf"(?<!\w){re.escape(uname)}(?:（[^（）\n]+）)?\s*[：:]\s*(?=[「『“\"])"
                    picture = re.sub(attribution, "", picture)
                if len(uname) >= 2 and (uname in shot.camera or uname in picture):
                    issues.append(
                        Issue(
                            "WARN",
                            "OFFSCREEN_NAME_LEAK",
                            loc,
                            f"画外未绑图角色「{uname}」全名出现在非对白画面/景别正文中，易诱导模型凭空画入画面；建议改为场内画外方向。",
                        )
                    )

        # 3d. Intra-unit posture regression
        if unit_stood_up and LYING_SITTING_RE.search(non_dialogue_pic) and not POSTURE_TRANSITION_RE.search(non_dialogue_pic):
            issues.append(
                Issue(
                    "WARN",
                    "POSTURE_REGRESSION",
                    loc,
                    "前镜已起身/站起，本镜又出现坐/躺态且缺少坐回/跌回过渡交代，存在姿态回退风险。",
                )
            )
        if STAND_UP_RE.search(non_dialogue_pic):
            unit_stood_up = True

        # 3e-1. P06-C: Same verbatim dialogue line repeated inside sound field
        pic_quotes = [q.strip() for q in DIALOGUE_QUOTE_RE.findall(shot.picture) if len(q.strip()) >= 4]
        for q in pic_quotes:
            if q in shot.sound:
                issues.append(
                    Issue(
                        "WARN",
                        "DIALOGUE_DUPLICATE_IN_SOUND",
                        loc,
                        f"台词原句「{q[:16]}{'…' if len(q) > 16 else ''}」同时出现在画面与音效字段，易诱发模型重复朗读两遍（P06-C）；音效字段请只写说话人音色、语气与环境声。",
                    )
                )
                break

        # 3e-2. P04/P07: Dense negative prohibition stacking inside one shot
        neg_hits = NEGATIVE_PROHIBITION_RE.findall(shot.camera + "\n" + non_dialogue_pic)
        if len(neg_hits) >= 4:
            issues.append(
                Issue(
                    "WARN",
                    "NEGATIVE_STACKING_RISK",
                    loc,
                    f"单镜非对白正文内堆叠了 {len(neg_hits)} 处否定禁令（P04/P07），易触发负向激活或注意力膨胀；请压缩为最短必要控制，仅在上下文唯一支持时转正向表述。",
                )
            )

        # 3e-3. Literal freeze / blur-prone action metaphors
        m_freeze = LITERAL_FREEZE_RE.search(shot.camera + "\n" + non_dialogue_pic)
        if m_freeze:
            issues.append(
                Issue(
                    "WARN",
                    "LITERAL_FREEZE_RISK",
                    loc,
                    f"检测到高风险字面停帧/糊影词「{m_freeze.group(0)}」，模型易真的定住或糊成光团黑影；建议改为清晰物理位移轨迹、落点刹停或“闪一帧冲击，一闪即过”。",
                )
            )

        # 3e-4. Per-shot dialogue pacing & performance headroom check
        spoken_lines = extract_spoken_dialogue_lines(shot.picture)
        if spoken_lines and shot.duration > 0:
            zh_chars = sum(len(ZH_CHAR_RE.findall(q)) for _, q in spoken_lines)
            cps = zh_chars / shot.duration
            est_speech = zh_chars / 3.8 + max(0, len(spoken_lines) - 1) * 0.35
            headroom = shot.duration - est_speech
            if zh_chars >= 12:
                if cps > profile_cfg["cps_fail"]:
                    issues.append(
                        Issue(
                            "FAIL",
                            "DIALOGUE_PACING_OVERLOAD",
                            loc,
                            f"单镜 {shot.duration:.1f}s 塞入 {zh_chars} 字对白（均速 {cps:.2f} 字/秒，超出 {profile_cfg['cps_fail']:.1f} 字/秒硬上限，预计净发声即需 {est_speech:.1f}s），缺少停顿与表演空间；请扩充本镜时长或拆镜（禁止删改已确认台词）。",
                        )
                    )
                elif cps > profile_cfg["cps_warn"] or (
                    (has_blocking or has_business) and cps > 3.6 and headroom < 0.8
                ):
                    issues.append(
                        Issue(
                            "WARN",
                            "DIALOGUE_PACING_OVERLOAD",
                            loc,
                            f"单镜 {shot.duration:.1f}s 含 {zh_chars} 字对白（均速 {cps:.2f} 字/秒，预计发声 {est_speech:.1f}s，剩余动作/表演仅约 {headroom:.1f}s），语速与表演余量偏紧；建议调宽时长或顺延动作。",
                        )
                    )

        # 3e-5. Explicit in-prose duration exceeding the shot's own duration
        for m_dur in EXPLICIT_PLAY_DURATION_RE.finditer(non_dialogue_pic + "\n" + strip_dialogue(shot.sound)):
            val = parse_zh_or_num_seconds(m_dur.group(1))
            if val is not None and val > shot.duration + 0.15:
                issues.append(
                    Issue(
                        "FAIL",
                        "TIMING_SELF_CONTRADICTION",
                        loc,
                        f"正文要求「{m_dur.group(0)}」（{val:.1f}s），已超过本镜实际分配时长 {shot.duration:.1f}s；请先拉足本镜时长或修正自相矛盾的时间写法。",
                    )
                )

    # 3e. Consecutive flat identical shots within unit
    for i in range(len(shot_meta_seq) - 2):
        s1, st1, _ = shot_meta_seq[i]
        s2, st2, _ = shot_meta_seq[i + 1]
        s3, st3, loc3 = shot_meta_seq[i + 2]
        if st1 and st2 and st3 and s1 != "未知" and s1 == s2 == s3:
            issues.append(
                Issue(
                    "WARN",
                    "CONSECUTIVE_FLAT_SHOTS",
                    loc3,
                    f"连续 3 镜均为固定机位「{s1}」，景别与运镜缺乏变化。",
                )
            )

    # 3f. Anti-choppy-fragmentation guard (balances anti-PPT; exempts intentional combat/montage micro-cuts)
    unit_action_ctx = (
        unit.atmosphere
        + "\n"
        + "\n".join(f"{s.title}\n{s.camera}\n{strip_dialogue(s.picture)}" for s in unit.shots)
    )
    is_intentional_microcut = bool(ACTION_MICRO_CUT_RE.search(unit_action_ctx))
    if not is_intentional_microcut and len(unit.shots) >= 4:
        max_short_run = 0
        cur_run = 0
        run_end_loc = unit_name
        for s in unit.shots:
            if s.duration < 2.5:
                cur_run += 1
                if cur_run > max_short_run:
                    max_short_run = cur_run
                    run_end_loc = f"{unit_name}::镜头{s.index}({s.start:.1f}s–{s.end:.1f}s)"
            else:
                cur_run = 0
        avg_dur = sum(s.duration for s in unit.shots) / len(unit.shots)
        if max_short_run >= 4:
            issues.append(
                Issue(
                    "WARN",
                    "CHOPPY_FRAGMENTATION",
                    run_end_loc,
                    f"非动作高潮/非蒙太奇单元内连续出现 {max_short_run} 颗短于 2.5s 的碎切镜头（均长 {avg_dur:.1f}s），易导致画面跳切零碎；建议合并为 8–30s 连续长镜（无硬切声明 + 地标接力/前景擦镜/听声转焦）或拉稳至 3–7s 常规叙事镜。",
                )
            )
        elif len(unit.shots) >= 6 and avg_dur < 2.6:
            issues.append(
                Issue(
                    "WARN",
                    "CHOPPY_FRAGMENTATION",
                    unit_name,
                    f"非动作高潮/非蒙太奇单元拆成 {len(unit.shots)} 镜且平均仅 {avg_dur:.1f}s/镜，切镜过碎；建议用双层景深、镜内调度或一镜到底合并连续动作与对白。",
                )
            )

    stats = {
        "shots": len(unit.shots),
        "static_shots": static_count,
        "dialogue_shots": dialogue_count,
        "relation_shots": relation_count,
        "speakers": speakers,
    }
    return issues, stats


def resolve_episode_prompt_files(project_dir: Path, episode: str) -> list[Path]:
    bindings_path = project_dir / "production" / "asset-bindings.v1.json"
    ep_upper = episode.upper()

    # Try active reference-plan first
    if bindings_path.is_file():
        try:
            data = json.loads(bindings_path.read_text(encoding="utf-8"))
            assets = data.get("assets") or data.get("bindings") or []
            ref_plans = [
                a for a in assets
                if isinstance(a, dict)
                and a.get("role") == "reference-plan"
                and str(a.get("status") or "") not in ("SUPERSEDED", "REJECTED")
                and ep_upper in str(a.get("path") or a.get("relativePath") or "").upper()
            ]
            if ref_plans:
                rp_rel = str(ref_plans[-1].get("path") or ref_plans[-1].get("relativePath") or "")
                rp_file = project_dir / rp_rel
                if not rp_file.is_file():
                    rp_file = project_dir / "library" / rp_rel
                if rp_file.is_file():
                    rp_data = json.loads(rp_file.read_text(encoding="utf-8"))
                    units = rp_data.get("units") or []
                    found: list[Path] = []
                    for u in units:
                        pp = u.get("promptPath")
                        if pp:
                            candidate = project_dir / pp
                            if not candidate.is_file():
                                candidate = project_dir / "library" / pp
                            if candidate.is_file():
                                found.append(candidate)
                    if found:
                        return found
        except Exception:
            pass

    # Fallback: latest version per unit in library/剧情/分集/<EP>/分镜/
    sb_dir = project_dir / "library" / "剧情" / "分集" / ep_upper / "分镜"
    if not sb_dir.is_dir():
        return []
    latest_by_unit: dict[str, Path] = {}
    ver_re = re.compile(r"^(.*?)-VIDEO-SHOT-PROMPT-v(\d+)\.md$", re.IGNORECASE)
    for p in sorted(sb_dir.glob("*-VIDEO-SHOT-PROMPT-*.md")):
        m = ver_re.match(p.name)
        if not m:
            continue
        unit_key, ver = m.group(1), int(m.group(2))
        prev = latest_by_unit.get(unit_key)
        if prev is None:
            latest_by_unit[unit_key] = p
        else:
            pm = ver_re.match(prev.name)
            if pm and ver > int(pm.group(2)):
                latest_by_unit[unit_key] = p
    return [latest_by_unit[k] for k in sorted(latest_by_unit.keys())]


def run_check(
    files: list[Path],
    profile: str = "balanced",
    extra_characters: list[str] | None = None,
) -> dict[str, Any]:
    profile_cfg = PROFILES[profile]
    parsed_units = [parse_prompt_file(f) for f in files]

    known_characters: set[str] = set(extra_characters or [])
    for u in parsed_units:
        known_characters.update(u.bound_characters)

    all_issues: list[Issue] = []
    total_shots = 0
    total_static = 0
    total_dialogue = 0
    total_relation = 0
    all_speakers: set[str] = set()

    for unit in parsed_units:
        u_issues, stats = check_unit(unit, profile_cfg, known_characters)
        all_issues.extend(u_issues)
        total_shots += stats["shots"]
        total_static += stats["static_shots"]
        total_dialogue += stats["dialogue_shots"]
        total_relation += stats["relation_shots"]
        all_speakers.update(stats["speakers"])

    # Episode-level anti-PPT checks
    if total_shots >= 4:
        static_ratio = total_static / total_shots
        if static_ratio > profile_cfg["max_static_ratio"]:
            all_issues.append(
                Issue(
                    "WARN",
                    "EPISODE_FIXED_CAMERA_RATIO",
                    f"EP_SUMMARY({len(parsed_units)}单元/{total_shots}镜)",
                    f"全集固定机位占比 {static_ratio:.0%}（{total_static}/{total_shots}镜），超过「{profile}」档建议上限 {profile_cfg['max_static_ratio']:.0%}；建议在情绪推进或走位处补入有动机的运镜或焦段变化。",
                )
            )

    if total_dialogue >= 4 and len(all_speakers) >= 2 and total_relation == 0:
        all_issues.append(
            Issue(
                "WARN",
                "LONG_DIALOGUE_NO_RELATION_SHOT",
                f"EP_SUMMARY({total_dialogue}句对白镜/{len(all_speakers)}位说话人)",
                "多轮双人对白全程均为孤立单人镜头，缺少双人同框或过肩关系镜，容易显得各自念稿；建议至少补入 1 处双人关系镜。",
            )
        )

    fail_count = sum(1 for i in all_issues if i.severity == "FAIL")
    warn_count = sum(1 for i in all_issues if i.severity == "WARN")
    return {
        "profile": profile,
        "filesChecked": [str(f) for f in files],
        "summary": {
            "units": len(parsed_units),
            "shots": total_shots,
            "staticShots": total_static,
            "staticRatio": round(total_static / total_shots, 3) if total_shots else 0.0,
            "dialogueShots": total_dialogue,
            "relationShots": total_relation,
            "speakers": sorted(all_speakers),
            "fail": fail_count,
            "warn": warn_count,
            "passed": fail_count == 0,
        },
        "issues": [
            {
                "severity": i.severity,
                "code": i.code,
                "location": i.location,
                "message": i.message,
            }
            for i in all_issues
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Cinema & anti-PPT quality check for video-shot-prompt-v2.")
    parser.add_argument("--project-dir", type=Path, help="Project directory inside workspace.")
    parser.add_argument("--episode", type=str, help="Episode ID, e.g. EP52.")
    parser.add_argument("--file", dest="files", action="append", type=Path, help="Prompt markdown file(s) to check.")
    parser.add_argument("--profile", choices=sorted(PROFILES.keys()), default="balanced", help="Visual style profile.")
    parser.add_argument("--character", dest="characters", action="append", default=[], help="Known character names.")
    parser.add_argument("--json", action="store_true", help="Output JSON report.")
    args = parser.parse_args()

    target_files: list[Path] = []
    if args.files:
        target_files.extend(args.files)
    elif args.project_dir and args.episode:
        target_files = resolve_episode_prompt_files(args.project_dir, args.episode)
    else:
        parser.error("请指定 --file <提示词.md> 或同时指定 --project-dir 与 --episode。")

    missing = [f for f in target_files if not f.is_file()]
    if missing or not target_files:
        print(f"ERROR: 未找到可检查的提示词文件: {missing or target_files}", file=sys.stderr)
        return 2

    report = run_check(target_files, profile=args.profile, extra_characters=args.characters)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        s = report["summary"]
        status = "PASS" if s["passed"] else "FAIL"
        print(
            f"[cinema-gate:{status}] profile={report['profile']} | "
            f"units={s['units']} shots={s['shots']} static={s['staticShots']}/{s['shots']} ({s['staticRatio']:.0%}) "
            f"relation={s['relationShots']} | FAIL={s['fail']} WARN={s['warn']}"
        )
        for item in report["issues"]:
            print(f"  [{item['severity']}] {item['code']} @ {item['location']}: {item['message']}")

    return 0 if report["summary"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
