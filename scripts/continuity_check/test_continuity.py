"""Synthetic projects only. No local workspace or media required."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from audit import ASSETS, STORY, Audit, sha, has_scope, live
from cli import main, report_md, save
from narrative import inspect_script, inspect_season


def encoded(data):
    return json.dumps(data,ensure_ascii=False)


def codes(result):
    return {r["code"] for r in result["issues"]}


class TestIndex(unittest.TestCase):
    out = "生产记录/检查/EP01/20260101-v01"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/"production").mkdir()
        (self.root/"library").mkdir()
        self.story = dict(schemaVersion=1, episodes=[dict(id="EP01",scenes=[dict(id="EP01-S01",propIds=["PROP-ONE"])])],documentBindings=[])
        self.assets = dict(schemaVersion=1,assets=[])
        self.add("STORY-OUTLINE-test-v03.md","story.source","## EP01　样例")
        self.script = self.add("EP01-SCRIPT-test-v01.md","story.episode-script","## 1-1 雪天\n**小甲**\n你看！")
        self.prop = self.add("PROP-ONE-v01.png","image.prop","stub")
        self.prop["subject"] = dict(propId="PROP-ONE",episodeIds=["EP01"],state="INTACT")
        self.prompt = self.add("EP01-S01-U01-PROMPT-v01.md","prompt.video","test")
        confirmation = dict(confirmed=True,quote="demo",source="fixture")
        self.lock = dict(script=dict(assetId=self.script["assetId"],sha256=self.script["sha256"],confirmation=confirmation),
                         confirmation=confirmation,units={"EP01-S01-U01":["D1"]})
        self.table = "| ID | 说话人 | 逐字正文 |\n|---|---|---|\n| D1 | 小甲 | 你看！ |\n"
        self.contract = self.add("EP01-DIALOGUE-CONTRACT-v01.md","contract.dialogue",self.body())
        self.unit = dict(unitId="EP01-S01-U01",sceneId="EP01-S01",promptPath=self.prompt["path"],
                         promptSha256=self.prompt["sha256"],dialogueIds=["D1"],referencePlan=dict(assets=[dict(self.prop)]))
        self.plan = dict(episodeId="EP01",version="v01",scriptPath=self.script["path"],
                         dialogueContractPath=self.contract["path"],units=[self.unit])
        self.ref = self.add("EP01-REFERENCE-PLAN-v01.json","plan.shot",encoded(self.plan))
        self.ref["role"]="reference-plan"

    def body(self):
        return self.table+"\n<!-- DIALOGUE_LOCK -->\n```json\n"+encoded(self.lock)+"\n```"

    def add(self,path,typ,body):
        p = self.root/"library"/path
        p.write_text(body,encoding="utf-8")
        row = dict(path=path,assetId="A-"+path,materialType=typ,status="DRAFT",sha256=sha(p))
        if typ!="image.prop":
            self.story["documentBindings"].append(dict(row))
        self.assets["assets"].append(row)
        return row

    def update(self,row,body):
        p = self.root/"library"/row["path"]
        p.write_text(body,encoding="utf-8")
        row["sha256"] = sha(p)
        for d in self.story["documentBindings"]:
            if d["path"]==row["path"]:
                d["sha256"]=row["sha256"]

    def run_case(self):
        for fn, data in ((STORY,self.story),(ASSETS,self.assets)):
            (self.root/fn).write_text(encoded(data),encoding="utf-8")
        return Audit(self.root).run()

    def test_clean_reproducible(self):
        first = self.run_case()
        self.assertEqual(first["issues"],[])
        self.assertEqual(first["counts"]["references"],1)
        self.assertEqual(first,self.run_case())

    def test_digest_file_changed(self):
        (self.root/"library"/self.ref["path"]).write_text(encoded(self.plan)+" ")
        self.assertIn("SHA",codes(self.run_case()))

    def test_nested_prompt_and_reference_digest(self):
        self.unit["promptSha256"]="0"*64
        self.unit["referencePlan"]["assets"][0]["sha256"]="1"*64
        self.update(self.ref,encoded(self.plan))
        self.assertEqual(sum(r["code"]=="SHA" for r in self.run_case()["issues"]),2)

    def test_contract_hash_and_approval(self):
        self.lock["script"]["sha256"]="f"*64
        self.lock["confirmation"]={"confirmed":False}
        self.update(self.contract,self.body())
        self.assertTrue({"LOCK_SOURCE","UNCONFIRMED"} <= codes(self.run_case()))

    def test_contract_and_speaker(self):
        self.table=self.table.replace("你看！","你看。").replace("小甲","小乙")
        self.update(self.contract,self.body())
        self.assertTrue({"VERBATIM","SPEAKER","TEXT_BLOCK"}<=codes(self.run_case()))

    def test_lock_order_and_unit(self):
        self.lock["units"]={"EP01-S01-U02":["D0"]}
        self.update(self.contract,self.body())
        self.assertTrue({"LOCK_ORDER","UNIT_IDS","UNIT_DIFF"}<=codes(self.run_case()))

    def test_old_binding_even_if_identical_sha(self):
        old=self.add("EP01-SCRIPT-test-v00.md","story.episode-script","## 1-1 雪天\n**小甲**\n你看！")
        old["status"]="SUPERSEDED"
        self.story["documentBindings"][-1].update(status="SUPERSEDED",decisionStatus="DRAFT")
        self.plan["scriptPath"]=old["path"]
        self.update(self.ref,encoded(self.plan))
        self.assertEqual(codes(self.run_case()),{"STALE_PATH"})

    def test_no_auto_highest_version(self):
        self.add("EP01-SCRIPT-test-v10.md","story.episode-script","draft")
        self.assertIn("AMBIGUOUS",codes(self.run_case()))

    def test_story_choice(self):
        self.add("EP01-SCRIPT-test-v10.md","story.episode-script","draft")
        self.story["episodes"][0]["summarySource"]=dict(scriptPath=self.script["path"])
        self.assertEqual(self.run_case()["matrix"][0]["script"],"v01")

    def test_retired_asset(self):
        self.prop["status"]="SUPERSEDED"
        self.assertTrue({"RETIRED","PROP_UNBOUND"}<=codes(self.run_case()))

    def test_prop_wrong_episode(self):
        self.prop["subject"]["episodeIds"]=["EP09"]
        self.assertTrue({"PROP_SCOPE","PROP_EPISODES","PROP_UNBOUND"}<=codes(self.run_case()))

    def test_link_and_traversal(self):
        p=self.root/"library"/self.prop["path"]
        p.unlink()
        p.symlink_to(self.root/"production"/"story-index.v1.json")
        self.assertIn("FILE",codes(self.run_case()))
        with self.assertRaises(ValueError):
            Audit(self.root).path("../production/story-index.v1.json")

    def test_save_no_clobber(self):
        d=self.run_case()
        save(self.root,self.out,d)
        self.assertEqual((self.root/self.out/"report.md").read_text(),report_md(d))
        self.assertEqual(json.loads((self.root/self.out/"report.json").read_text()),d)
        for bad in [self.out,"library/test","生产记录/../library/xx","/private/tmp"]:
            with self.assertRaises(ValueError):
                save(self.root,bad,d)

    def test_strict_exit_no_writes(self):
        self.prop["status"]="REJECTED"
        self.run_case()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--project-dir",str(self.root),"--strict"]),1)
            self.assertEqual(main(["--project-dir",str(self.root)]),0)
        self.assertFalse((self.root/"生产记录").exists())


class TestStoryLogic(unittest.TestCase):
    def scan(self,text,outline=""):
        a=Audit(".")
        a.sources={"EP01":{}}
        a.people={"小甲","小乙"}
        inspect_season(a,outline,"outline")
        inspect_script(a,"EP01",text,"script")
        return {r["code"] for r in a.issues}

    def test_download_and_scores(self):
        self.assertFalse(self.scan("点击安装。安装进度条飙满100%。\n红笔 100 分。\n未满100%尚可退出。"))

    def test_delta_and_reset(self):
        self.assertFalse(self.scan("当前懒债：20%\n新增懒债：+18%\n当前懒债：38%\n懒债不会清零。"))
        self.assertTrue({"DEBT_SUM","RESET"}<=self.scan("当前懒债：20%\n新增懒债：+18%\n当前懒债：41%\n懒债清零。"))

    def test_wrong_debt_step(self):
        outline="懒债\n| EP01 | 甲 | 35% | 乙 | 丙 |\n## EP01 样例\n当前懒债：35%"
        self.assertIn("DEBT_STEP",self.scan("当前懒债：34%",outline))

    def test_delta_first_receipt(self):
        outline="懒债\n| EP01 | 甲 | 30% → 60% | 乙 | 丙 |\n## EP01 样例\n当前懒债：30%\n当前懒债：60%"
        self.assertFalse(self.scan("当前懒债 60%\n### 倒叙\n懒债 `+30%` 从 `30%` 飙上 `60%`",outline))
        self.assertIn("DEBT_SUM",self.scan("懒债 +29% 从 30% 飙上 60%",outline))

    def test_next_episode_opening(self):
        for opening, expected in [("周二 08:30",set()),("周三 08:30",{"CLOCK_HANDOFF"}),("",{"CLOCK_HANDOFF"})]:
            a=Audit(".")
            a.sources={"EP01":{},"EP02":{}}
            a.selected["EP02","script"]={"path":"next"}
            a.read=lambda ep,role: "## 2-1 门厅 "+opening
            inspect_season(a,"## EP01 样例\n周二 07:30\n### 撤场（无缝接周二 08:30 门厅）","outline")
            inspect_script(a,"EP01","## 1-1 周二 07:30","script")
            self.assertEqual({r["code"] for r in a.issues},expected)

    def test_permanent_guard(self):
        self.assertIn("PERMANENT",self.scan("当前懒债：100%"))
        self.assertFalse(self.scan("【懒债已达99%·是否开启永久托管】\n按下【确认永久托管】\n进度条飙满100%"))

    def test_flashback(self):
        self.assertFalse(self.scan("当前懒债：85%\n### 倒叙\n当前懒债：62%"))
        self.assertIn("DEBT_DROP",self.scan("当前懒债：85%\n当前懒债：62%"))

    def test_calendar(self):
        self.assertFalse(self.scan("2024年2月29日 星期四。"))
        self.assertIn("DATE",self.scan("2025-02-29"))
        self.assertIn("WEEKDAY",self.scan("2024/2/29（周三）"))

    def test_midnight_and_preface(self):
        first="> 核对周二 13:00\n## 1-1　周日 23:30 至周一 00:45\n"
        self.assertFalse(self.scan(first+"0 天 1 小时 15 分"))
        self.assertIn("ELAPSED",self.scan(first+"0天1小时14分"))

    def test_clock_and_edit_times(self):
        self.assertFalse(self.scan("## 1-1 周日 18:00\n### 00:00–01:01\n### 01:01–01:59"))
        self.assertTrue({"CLOCK","TIMELINE"}<=self.scan("## 1-1 周日 25:00\n### 00:00–00:14\n### 00:08–00:16"))

    def test_scope_and_old(self):
        self.assertFalse(has_scope({"sceneId":"EP01-S02"},"EP01","EP01-S01"))
        self.assertTrue(has_scope({"episodeIds":["EP01","EP02"]},"EP02","EP02-S01"))
        self.assertFalse(live({"status":"DRAFT","decisionStatus":"SUPERSEDED"}))

    def test_prop_continuity(self):
        self.assertTrue({"WATCH_SIDE","EAR_SIDE"}<=self.scan("右手腕戴着机械表，短耳尖崩了。"))
        self.assertFalse(self.scan("左手腕戴着机械表，长耳尖崩了。"))

    def test_recipient(self):
        outline="## EP01 样例\n碎屏手机还在小甲手里。"
        self.assertIn("HOLDER",self.scan("碎屏手机留在小乙手里。",outline))
        self.assertFalse(self.scan("碎屏手机交给小甲。",outline))
        self.assertFalse(self.scan("碎屏手机还在他手里。",outline))
