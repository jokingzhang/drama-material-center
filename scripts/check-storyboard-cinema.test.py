#!/usr/bin/env python3
"""Unit tests for scripts/check-storyboard-cinema.py."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent / "check-storyboard-cinema.py"
spec = importlib.util.spec_from_file_location("check_storyboard_cinema", SCRIPT_PATH)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def write_temp_prompt(tmpdir: Path, name: str, content: str) -> Path:
    p = tmpdir / name
    p.write_text(content.strip() + "\n", encoding="utf-8")
    return p


class CinemaGateTests(unittest.TestCase):
    def test_director_intent_in_assets_atmosphere_and_shot_prose_only_warns(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(Path(td), "U01.md", """
**人物资产：**
- {{Mixed 1}}｜演员｜保留悬念
[整体场景与氛围]
门边暗影（藏住身份悬念）。
【多分镜时间轴】
### 0.0s–2.0s｜镜头1：为下集埋下伏笔
**景别与镜头运动：** 中景横移。
**画面与动作：** 她转向窗边（将悬念留到正叙揭晓）。
**光影表现：** 灯光掠过玻璃。
**音效：** 玻璃轰响。
""")
            notes = [i for i in mod.run_check([p])["issues"] if i["code"] == "DIRECTOR_INTENT"]
            self.assertEqual([i["location"] for i in notes], [f"U01.md:{n}" for n in (2, 4, 6, 8)])
            self.assertTrue(all(i["severity"] == "WARN" for i in notes))

    def test_intent_check_protects_dialogue_screen_text_and_real_constraints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(Path(td), "U01.md", """
**总时长：4秒｜画幅：16:9｜不要背景音乐，不要字幕**
【多分镜时间轴】
### 0.0s–4.0s｜镜头1：抬眼
**景别与镜头运动：** 近景缓推。
**画面与动作：** 她手指停在桌沿。小乔：“留到正叙揭晓。”画面文字：「保留悬念」。书面文字：『为下集埋伏笔』。
**光影表现：** 暖光映着黑色瞳孔。
**音效：** 细雨敲窗。
""")
            self.assertNotIn("DIRECTOR_INTENT", [i["code"] for i in mod.run_check([p])["issues"]])

    def test_offscreen_voice_credit_is_not_a_visual_appearance(self) -> None:
        cases = [
            ("声音", "{{Mixed 2}}", "黑帘合拢。沈倦：「谢谢你。」", "中景缓推。", False),
            ("声音", "{{Node a-ABC}}", "黑帘合拢。沈倦（画外）：“谢谢你。”", "中景缓推。", False),
            ("声音", "{{Node a-ABC}}", "沈倦推开床帘。沈倦：「谢谢你。」", "中景缓推。", True),
            ("声音", "{{Node a-ABC}}", "沈倦：「谢谢你。」", "缓推沈倦侧脸。", True),
            ("物品", "{{Mixed 2}}", "沈倦：「谢谢你。」", "中景缓推。", True),
            ("声音", "{{Node i-ABC}}", "沈倦：「谢谢你。」", "中景缓推。", True),
        ]
        with tempfile.TemporaryDirectory() as td:
            for section, token, action, camera, expected in cases:
                with self.subTest(section=section, token=token, action=action, camera=camera):
                    prompt = write_temp_prompt(Path(td), "U01.md", f"""
**人物资产：**
- {{{{Mixed 1}}}}｜林野｜室内造型
**{section}资产：**
- {token}｜沈倦固定音色｜仅有画外声
【多分镜时间轴】
### 0.0s–3.0s｜镜头1：隔帘回应
**景别与镜头运动：** {camera}
**画面与动作：** {action}
""")
                    report = mod.run_check([prompt], extra_characters=["林野", "沈倦"])
                    codes = [issue["code"] for issue in report["issues"]]
                    self.assertEqual("OFFSCREEN_NAME_LEAK" in codes, expected)

    def test_catches_long_static_talking_head_ppt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(
                Path(td),
                "U04.md",
                """
**总时长：15秒｜画幅：9:16｜现场原声对白、无配乐和字幕｜场景：秋实工作室·日**

**人物资产：**
- {{Node i-1}}｜霍景深｜黑西装｜镜头1｜延续身份

[整体场景与氛围]
午后工作室柔和日光。

【多分镜时间轴】

### 0.0s–15.0s｜镜头1：干念长词
**景别与镜头运动：** 单人肩上近景，固定机位稳住眼睛的焦点。
**画面与动作：** 霍景深眼眶泛红，嘴唇微张开口。霍景深：「霍氏的钱足够养你十辈子！你为什么就不能乖乖躲在我的身后？」说完合上嘴目光停在原处。
**光影表现：** 柔和窗光落在眼周。
**音效：** 霍景深固定音色。
""",
            )
            rep = mod.run_check([p], profile="balanced")
            codes = [(i["severity"], i["code"]) for i in rep["issues"]]
            self.assertIn(("FAIL", "PPT_STATIC_TALKING_HEAD"), codes)
            self.assertFalse(rep["summary"]["passed"])

    def test_allows_motivated_long_take_with_blocking_and_camera_motion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(
                Path(td),
                "U06.md",
                """
**总时长：14秒｜画幅：9:16｜现场原声对白、无配乐和字幕｜场景：秋实工作室·日**

**人物资产：**
- {{Node i-1}}｜江砚秋｜黑裙｜镜头1｜延续身份

[整体场景与氛围]
午后工作室，长桌与玻璃出口在画面纵深两端。

【多分镜时间轴】

### 0.0s–14.0s｜镜头1：抱账本离开
**景别与镜头运动：** 中景侧45度机位，随江砚秋起身转身缓慢横移并小幅摇向玻璃门出口。
**画面与动作：** 江砚秋合上墨绿文件夹抱进怀里，直起身绕过桌沿走向出口，边走边沉声开口。江砚秋：「从今天起，你我两清。」推开玻璃门步入走廊。
**光影表现：** 拱窗柔光掠过肩线与走廊玻璃。
**音效：** 文件夹合拢声、鞋跟步幅与江砚秋固定音色。
""",
            )
            rep = mod.run_check([p], profile="balanced")
            self.assertTrue(rep["summary"]["passed"])
            self.assertEqual(rep["summary"]["fail"], 0)

    def test_allows_long_static_shot_when_rich_business_present(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(
                Path(td),
                "U02.md",
                """
**总时长：11秒｜画幅：9:16｜现场原声对白｜场景：书房·夜**

**人物资产：**
- {{Node i-1}}｜江砚秋｜黑裙｜镜头1｜延续身份

[整体场景与氛围]
书房暖台灯照亮桌面。

【多分镜时间轴】

### 0.0s–11.0s｜镜头1：摘戒推纸
**景别与镜头运动：** 中景侧45度固定机位，人物双手与桌面完整入画。
**画面与动作：** 江砚秋垂眼摘下左手钻戒，稳稳压在声明纸上推向桌面另一侧，指尖收回后抬眼直视画外。江砚秋：「这枚戒指和这份协议，我今天一并还你。」
**光影表现：** 台灯侧光在金属戒面与纸沿拉出投影。
**音效：** 钻戒轻碰纸面脆响与江砚秋固定音色。
""",
            )
            rep = mod.run_check([p], profile="balanced")
            self.assertTrue(rep["summary"]["passed"])

    def test_catches_meta_leaks_and_offscreen_name_and_relation_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p1 = write_temp_prompt(
                Path(td),
                "U01.md",
                """
**总时长：6秒｜画幅：9:16｜现场原声｜场景：会客室**

**人物资产：**
- {{Node i-1}}｜江砚秋｜黑裙｜镜头1｜延续身份

[整体场景与氛围]
按 E04 权力几何设计，J-cut 切入。

【多分镜时间轴】

### 0.0s–6.0s｜镜头1：质问
**景别与镜头运动：** 固定近景。
**画面与动作：** 江砚秋直视画外霍景深的方向，推回文件夹。江砚秋：「你到底想干什么？」
**光影表现：** 窗光侧照。
**音效：** 对白清晰。
""",
            )
            rep = mod.run_check([p1], profile="balanced", extra_characters=["江砚秋", "霍景深"])
            codes = {i["code"] for i in rep["issues"]}
            self.assertIn("META_LEAK", codes)
            self.assertIn("OFFSCREEN_NAME_LEAK", codes)
            self.assertFalse(rep["summary"]["passed"])

    def test_catches_decontamination_warnings_and_preserves_quoted_dialogue(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(
                Path(td),
                "U09.md",
                """
**总时长：8秒｜画幅：9:16｜现场原声｜场景：走廊·夜**

**人物资产：**
- {{Node i-1}}｜林遥｜风衣｜镜头1｜延续身份

[整体场景与氛围]
深夜走廊冷白灯光。

【多分镜时间轴】

### 0.0s–8.0s｜镜头1：追击与质问
**景别与镜头运动：** 侧后方跟拍中景，不要推近、不要拉远、不要切特写、禁止镜头晃动。
**画面与动作：** 林遥冲出拐角，宛如化作一道光掠过门廊后刹停。林遥：「上次失败的账，今天一起算清！」
**光影表现：** 走廊顶灯在肩部拉出冷白高光。
**音效：** 林遥固定音色，怒声说出：「上次失败的账，今天一起算清！」脚步回响。
""",
            )
            rep = mod.run_check([p], profile="balanced")
            codes = {i["code"] for i in rep["issues"]}
            # "上次失败" inside quoted dialogue is CONTENT and must NOT trigger META_LEAK
            self.assertNotIn("META_LEAK", codes)
            self.assertIn("DIALOGUE_DUPLICATE_IN_SOUND", codes)
            self.assertIn("NEGATIVE_STACKING_RISK", codes)
            self.assertIn("LITERAL_FREEZE_RISK", codes)
            self.assertTrue(rep["summary"]["passed"])

    def test_catches_director_meta_comment_outside_dialogue(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = write_temp_prompt(
                Path(td),
                "U10.md",
                """
**总时长：5秒｜画幅：9:16｜现场原声｜场景：办公室·日**

**人物资产：**
- {{Node i-1}}｜林遥｜西装｜镜头1｜延续身份

[整体场景与氛围]
为了防止模型误解站位，这里把桌子放左侧。

【多分镜时间轴】

### 0.0s–5.0s｜镜头1：落座
**景别与镜头运动：** 中景缓推。
**画面与动作：** 林遥合上文件夹放在桌沿。
**光影表现：** 窗光侧照。
**音效：** 文件夹轻落桌面。
""",
            )
            rep = mod.run_check([p], profile="balanced")
            codes = {i["code"] for i in rep["issues"]}
            self.assertIn("META_LEAK", codes)
            self.assertFalse(rep["summary"]["passed"])

    def test_warns_choppy_fragmentation_in_regular_scene_but_allows_action_microcuts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            choppy = write_temp_prompt(
                Path(td),
                "U11.md",
                """
**总时长：8秒｜画幅：16:9｜现场原声、无配乐和字幕｜场景：客厅·日**

**人物资产：**
- {{Node i-1}}｜林遥｜休闲装｜镜头1-4｜延续身份

[整体场景与氛围]
午后客厅柔和日光。

【多分镜时间轴】

### 0.0s–2.0s｜镜头1：推门
**景别与镜头运动：** 中景缓推。
**画面与动作：** 林遥推门走进客厅。
**光影表现：** 窗光侧照。
**音效：** 门轴轻响。

---

### 2.0s–4.0s｜镜头2：放钥匙
**景别与镜头运动：** 近景下摇。
**画面与动作：** 林遥把钥匙放在玄关柜上。
**光影表现：** 柔和散射光。
**音效：** 钥匙轻碰桌面。

---

### 4.0s–6.0s｜镜头3：抬头看客厅
**景别与镜头运动：** 特写微推。
**画面与动作：** 林遥抬眼望向客厅沙发方向。
**光影表现：** 顺光提亮眼神。
**音效：** 轻微呼吸声。

---

### 6.0s–8.0s｜镜头4：迈步走向沙发
**景别与镜头运动：** 中全景侧移跟拍。
**画面与动作：** 林遥迈步走向沙发旁停住。
**光影表现：** 窗光勾勒肩线。
**音效：** 脚步轻响。
""",
            )
            rep_choppy = mod.run_check([choppy], profile="balanced")
            codes_choppy = {i["code"] for i in rep_choppy["issues"]}
            self.assertIn("CHOPPY_FRAGMENTATION", codes_choppy)
            self.assertTrue(rep_choppy["summary"]["passed"])

            combat_micro = write_temp_prompt(
                Path(td),
                "U12.md",
                """
**总时长：4秒｜画幅：16:9｜现场原声、无配乐和字幕｜场景：街头·日**

**人物资产：**
- {{Node i-1}}｜看海｜战衣｜镜头1-4｜延续身份

[整体场景与氛围]
纽约砖楼街头，高燃蓄力反击。

【多分镜时间轴】

### 0.0s–1.0s｜镜头1：双臂喷丝蓄力
**景别与镜头运动：** 广角低机位急推。
**画面与动作：** 看海双臂朝左右砖墙各喷出一道蛛丝。
**光影表现：** 逆光勾勒丝线。
**音效：** 喷丝脆响。

---

### 1.0s–1.8s｜镜头2：左墙黏附特写
**景别与镜头运动：** 100mm 特写微推。
**画面与动作：** 蛛丝在左砖墙散开黏牢拉直。
**光影表现：** 砖面颗粒清晰。
**音效：** 黏附紧绷声。

---

### 1.8s–2.6s｜镜头3：右墙绷直特写
**景别与镜头运动：** 100mm 特写微推。
**画面与动作：** 右石墙蛛丝绷紧微微震颤。
**光影表现：** 侧光拉出高光。
**音效：** 弦紧嗡鸣。

---

### 2.6s–4.0s｜镜头4：炮弹弹射飞踢
**景别与镜头运动：** 广角高速甩跟。
**画面与动作：** 看海蹬地如炮弹般弹射飞踢向前。
**光影表现：** 扬尘透光。
**音效：** 鞋底擦地与破空声。
""",
            )
            rep_combat = mod.run_check([combat_micro], profile="balanced")
            codes_combat = {i["code"] for i in rep_combat["issues"]}
            self.assertNotIn("CHOPPY_FRAGMENTATION", codes_combat)
            self.assertTrue(rep_combat["summary"]["passed"])

    def test_fake_split_one_take_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad = write_temp_prompt(
                Path(td),
                "U_BAD_ONETAKE.md",
                """
**总时长：18秒｜画幅：16:9｜全部为一个连续长镜头｜现场原声、无配乐和字幕｜场景：冰湖·晨**

[整体场景与氛围]
清晨卡伦湖漫天星雪。

【多分镜时间轴】

### 0.0s–9.0s｜进度1：尾帧接力环绕
**景别与镜头运动：** 50mm 环绕跟滑。
**画面与动作：** 白七七滑行汇报。
**光影表现：** 暖金逆光。
**音效：** 冰刀沙沙声。

---

### 9.0s–18.0s｜进度2：剥糖转场
**景别与镜头运动：** 65mm 贴近跟滑。
**画面与动作：** 白七七剥糖并松开糖纸。
**光影表现：** 晨光侧照。
**音效：** 糖纸扑棱声。
""",
            )
            rep = mod.run_check([bad], profile="balanced")
            codes = {i["code"] for i in rep["issues"]}
            self.assertIn("FAKE_SPLIT_ONE_TAKE", codes)
            self.assertFalse(rep["summary"]["passed"])


if __name__ == "__main__":
    unittest.main()
