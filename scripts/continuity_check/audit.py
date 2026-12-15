"""Read-only audit of the two v1 indexes, formal dialogue and shot references."""
import hashlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dialogue_gate import approval, contained_file, contract_lines, read_json
from narrative import inspect_season, inspect_script

STORY = "production/story-index.v1.json"
ASSETS = "production/asset-bindings.v1.json"
ROLES = ("script", "dialogueContract", "shotPlan", "referencePlan")
LABELS = dict(zip(ROLES, ("正文", "台词合同", "分镜总表", "引用计划")))


def live(row):
    return all(not str(row.get(key, "")).startswith(("SUPERSEDED", "REJECTED", "MISSING"))
               for key in ("status", "decisionStatus"))


def subject(row):
    value = row.get("subject", {})
    return value if isinstance(value, dict) else {}


def episode(row):
    match = re.search(r"(?:^|/)(EP\d+)(?:/|-)", row.get("path", ""))
    return subject(row).get("episodeId") or row.get("episodeId") or (match[1] if match else "")


def version(row):
    m = re.search(r"-(v\d+)(?=\.[^.]+$)", row["path"], re.I)
    return m[1].lower() if m else row.get("version", "?")


def kind(row):
    material = row.get("materialType")
    name = Path(row["path"]).name
    if material == "story.source" and name.startswith("STORY-OUTLINE-"):
        return "outline"
    if material == "story.episode-script":
        return "script"
    if material == "contract.dialogue":
        return "dialogueContract"
    if material == "plan.shot" and re.fullmatch(r"EP\d+-SHOT-PLAN-v\d+\.md", name):
        return "shotPlan"
    if material == "plan.shot" and (row.get("role") == "reference-plan" or
                                    re.fullmatch(r"EP\d+-REFERENCE-PLAN-v\d+\.json", name)):
        return "referencePlan"


def has_scope(s, ep, scene=""):
    eps = s.get("episodeIds") or ([s["episodeId"]] if s.get("episodeId") else [])
    scenes = s.get("sceneIds") or ([s["sceneId"]] if s.get("sceneId") else [])
    return (not eps or ep in eps) and (not scene or not scenes or scene in scenes)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(2**20), b""):
            h.update(data)
    return h.hexdigest()


def visible_dialogue(text):
    """Explicit speaker blocks only. Stop before any appended dialogue list."""
    text = re.split(r"(?m)^#+ .*?逐字台词(?:清单|表)", text)[0]
    return [(m[1], m[2].strip(), text.count("\n", 0, m.start()) + 2)
            for m in re.finditer(r"(?m)^\*\*([^*\n]{1,18})\*\*(?:（[^\n]*）)?[ \t]*\n([^\s#△>][^\n]*)", text)]


class Audit:
    def __init__(self, project):
        self.root = Path(project).resolve()
        self.inputs = {}
        self.issues = []
        self.counts = Counter()
        self.details = defaultdict(list)
        self.hashes = {}
        self.documents = defaultdict(list)
        self.assets = defaultdict(list)
        self.asset_ids = {}
        self.index = {}
        self.selected = {}
        self.episodes = []
        self.sources = {}

    def note(self, code, ep, where, message, severity="review"):
        item = dict(severity=severity, code=code, episode=ep, where=where, message=message)
        if item not in self.issues:
            self.issues.append(item)

    def path(self, relative):
        if not relative or not isinstance(relative, str) or Path(relative).is_absolute() or relative.startswith("library/"):
            raise ValueError("应为 library 内相对路径")
        return contained_file(self.root, "library/" + relative)

    def verify(self, row, ep, where):
        rel = row.get("path")
        try:
            if rel not in self.hashes:
                self.hashes[rel] = sha(self.path(rel))
        except (ValueError, OSError) as e:
            self.note("FILE", ep, where, f"文件不可用或越界 {rel}（{e}）", "error")
            return False
        actual = self.hashes[rel]
        want = row.get("sha256")
        if actual != want:
            self.note("SHA", ep, where, f"{rel} 登记 {want or '缺失'}，实测 {actual}", "error")
        if row.get("version") and row["version"].lower() != version(row):
            self.note("VERSION", ep, where, f"{rel} 与登记版本 {row['version']} 不同")
        return True

    def read(self, ep, role):
        row = self.selected.get((ep, role))
        if row and row["path"] in self.hashes:
            return self.path(row["path"]).read_text(encoding="utf-8")
        return ""

    def select(self):
        for key in (STORY, ASSETS):
            data = contained_file(self.root, key).read_bytes()
            self.inputs[key] = hashlib.sha256(data).hexdigest()
            self.index[key] = read_json(data)
            if self.index[key].get("schemaVersion") != 1:
                raise ValueError(f"{key} 仅支持 schemaVersion 1")
        story = self.index[STORY]
        self.people = {part.strip() for c in story.get("characters",[]) for part in c.get("name","").split("·")
                       if 1 < len(part.strip()) <= 8}
        self.episodes = story["episodes"]
        self.sources = {ep["id"]: ep for ep in self.episodes}
        expected = story.get("story", {}).get("totalEpisodes", len(self.episodes))
        if list(self.sources) != [f"EP{n:02d}" for n in range(1, expected + 1)] or len(self.sources) != len(self.episodes):
            self.note("EPISODES", "", STORY, "总集数、集号或顺序不一致", "error")
        groups = defaultdict(list)
        for group in ("sourceBindings", "documentBindings"):
            for row in story.get(group, []):
                self.documents[row["path"]].append(row)
                if live(row) and kind(row):
                    key = (episode(row), kind(row))
                    if row["path"] not in {r["path"] for r in groups[key]}:
                        groups[key].append(row)
        for row in self.index[ASSETS]["assets"]:
            aid = row["assetId"]
            if aid in self.asset_ids:
                self.note("ASSET_ID", episode(row), ASSETS, f"{aid} 重复，无法唯一解析", "error")
            self.asset_ids[aid] = row
            self.assets[row["path"]].append(row)
            if live(row) and kind(row):
                key = (episode(row), kind(row))
                if not groups.get(key):
                    groups.setdefault(key, [])
        for key, candidates in sorted(groups.items()):
            ep, role = key
            other = [r for r in self.asset_ids.values() if (episode(r), kind(r)) == key and live(r)]
            if not candidates:
                self.note("DOC_MISSING", ep, STORY, f"{role} 只有资产绑定，未选作当前文档")
                continue
            summary = self.sources.get(ep, {}).get("summarySource", {})
            preferred = summary.get(role+"Path") if isinstance(summary, dict) else None
            pref = [r for r in candidates if r["path"] == preferred]
            accepted = [r for r in candidates if "ACCEPTED" in (r.get("decisionStatus"), r.get("status"))]
            choices = pref or accepted or candidates
            if len(choices) != 1:
                self.note("AMBIGUOUS", ep, STORY, f"{role} 多个候选，跳过依赖检查 " + "、".join(r["path"] for r in choices), "error")
                continue
            row = self.selected[key] = choices[0]
            if len(candidates) > 1:
                self.note("ALTERNATES", ep, STORY, f"{role} 采用 {version(row)}，另有未退役文档 " +
                          "、".join(version(r) for r in candidates if r != row))
            loc = STORY + " / " + row["path"]
            self.verify(row, ep, loc)
            matches = [r for r in other if r["path"] == row["path"]]
            if not matches:
                older = "、".join(version(r) for r in other)
                self.note("ASSET_GAP", ep, loc, f"{role} {version(row)} 只在文档索引生效" +
                          (f"，资产索引仍列 {older}" if older else "，资产索引暂无同版"), "gap")
            for match in matches:
                self.verify(match, ep, ASSETS + " / " + match["assetId"])
                if role == "referencePlan" and match.get("role") != "reference-plan":
                    self.note("PLAN_ROLE", ep, ASSETS, f"{match['assetId']} 缺 reference-plan 角色", "error")
            if matches and len(other) > len(matches):
                self.details["legacy"].append(f"{ep} {role} 当前 {version(row)}。资产表另有 " +
                                               "、".join(version(r) for r in other if r not in matches))
        if ("", "outline") not in self.selected:
            self.note("OUTLINE", "", STORY, "没有唯一有效的 STORY-OUTLINE，跳过基于总纲的比对", "gap")

    def stale(self, ep, role, path, loc, severity="review"):
        expected = self.selected.get((ep, role))
        if expected and path and path != expected["path"]:
            self.note("STALE_PATH", ep, loc, f"{path} 应与 {expected['path']} 对齐", severity)

    def versions(self, ep):
        entry = self.sources[ep]
        for loc, source in [(STORY+" / summarySource", entry.get("summarySource"))] + [
                (STORY + " / " + s["id"] + ".shotDirectionOverride", s.get("shotDirectionOverride"))
                for s in entry.get("scenes", [])]:
            if not isinstance(source, dict):
                continue
            for key in ROLES:
                self.stale(ep, key, source.get(key + "Path"), loc)
        sources = [(STORY+" / "+ep+".summary", entry.get("summary", ""))]
        for key in ("script", "shotPlan", "dialogueContract"):
            if (ep, key) in self.selected:
                path = self.selected[ep, key]["path"]
                for n, line in enumerate(self.read(ep, key).splitlines()[:8], 1):
                    sources.append((f"{path}:L{n}", line))
        for loc, text in sources:
            clean = text.replace("`", "")
            labels = {"script": "剧本|正文", "outline": "大纲", "dialogueContract": "台词合同",
                      "referencePlan": "引用计划|参考计划", "shotPlan": "分镜总表"}
            for role, pattern in labels.items():
                if role in ("dialogueContract","referencePlan") and (
                        "DIALOGUE-CONTRACT-" if role == "dialogueContract" else "REFERENCE-PLAN-") in clean:
                    continue
                ref = self.selected.get(("" if role == "outline" else ep, role))
                if not ref:
                    continue
                for match in re.finditer(r"(?:"+pattern+r")\s*(v\d+)\b", clean, re.I):
                    if match[1].lower() != version(ref) and not re.search(r"旧|原|历史|曾用", clean[max(0,match.start()-3):match.start()]):
                        self.note("STALE_LABEL", ep, loc, f"{match[0]}，当前 {version(ref)}。核对文字指向")
            for m in re.finditer(r"(EP\d+)-(SCRIPT-[^/()\s\x60]+?|DIALOGUE-CONTRACT|REFERENCE-PLAN|SHOT-PLAN)-(v\d+)\.(?:md|json)", clean):
                k = "script" if m[2].startswith("SCRIPT-") else {"DIALOGUE-CONTRACT":"dialogueContract",
                     "REFERENCE-PLAN":"referencePlan", "SHOT-PLAN":"shotPlan"}[m[2]]
                target = self.selected.get((m[1],k))
                if target and Path(target["path"]).name != m[0]:
                    self.note("STALE_LINK", ep, loc, f"链接 {m[0]}，当前 {Path(target['path']).name}")

    def contract(self, ep, script):
        body = self.read(ep,"dialogueContract")
        if not body:
            if script:
                self.note("NO_CONTRACT", ep, STORY, "正文无有效逐字合同，不能从审阅稿推定锁词", "gap")
            return {}
        path = self.selected[ep,"dialogueContract"]["path"]
        blocks = re.findall(r"<!-- DIALOGUE_LOCK -->\s*```json\s*(.*?)\s*```", body, re.S)
        if len(blocks) != 1:
            self.note("LOCK", ep, path, "逐字合同缺唯一可读锁定块", "error")
            return {}
        try:
            lock = read_json(blocks[0])
            rows = contract_lines(body)
            units = lock["units"]
            s = lock["script"]
            if not isinstance(units,dict) or not all(isinstance(v,list) for v in units.values()) or not isinstance(s,dict):
                raise ValueError("锁定块的 script 或 units 结构错误")
        except (KeyError, TypeError, ValueError) as exc:
            self.note("LOCK", ep, path, f"合同格式异常 {exc}", "error")
            return {}
        self.counts["dialogueLines"] += len(rows)
        scriptrow = self.asset_ids.get(s.get("assetId"))
        selected = self.selected.get((ep,"script"), {})
        if (not scriptrow or not live(scriptrow) or scriptrow["path"] != selected.get("path") or
                s.get("path", scriptrow["path"]) != scriptrow["path"] or
                s.get("sha256") != self.hashes.get(scriptrow["path"]) or
                scriptrow.get("sha256") != s.get("sha256") or kind(scriptrow) != "script"):
            self.note("LOCK_SOURCE", ep, path, "合同底本的 assetId、版本路径或 SHA-256 与当前正文不一致", "error")
        try:
            approval(s.get("confirmation"),"script")
            approval(lock.get("confirmation"),"contract")
            locked = True
        except ValueError:
            locked = False
            self.note("UNCONFIRMED", ep, path, "正文或台词合同缺整集确认记录，签字前不可投产", "gap")
        if [line for group in units.values() for line in group] != [r["id"] for r in rows]:
            self.note("LOCK_ORDER", ep, path, "台词 ID 映射有增删、重复或顺序变化", "error")
        spoken = visible_dialogue(script)
        self.details["dialogue"].append(dict(episode=ep, rows=len(rows), blocks=len(spoken), confirmed=locked))
        if len(spoken) != len(rows):
            self.note("SPEECH_COUNT", ep, path, f"合同 {len(rows)} 句，正文明确说话块 {len(spoken)} 句。检查行内对白与附录")
        last = 0
        for i,row in enumerate(rows):
            pos = script.find(row["text"], last)
            if pos < 0:
                self.note("VERBATIM", ep, path+" / "+row["id"], "合同此句在正文缺失、变字或乱序", "error")
            else:
                last = pos + len(row["text"])
            if len(rows) == len(spoken):
                who, text, n = spoken[i]
                loc = f"{selected.get('path','')}:L{n}"
                if text != row["text"]:
                    self.note("TEXT_BLOCK", ep, loc, row["id"]+" 正文说话块与合同逐字不同", "error")
                if who != row["speaker"]:
                    self.note("SPEAKER", ep, loc, f"{row['id']} 正文标「{who}」，合同标「{row['speaker']}」，核对别名")
        return units

    def plan(self, ep, mapping):
        raw = self.read(ep,"referencePlan")
        if not raw:
            if (ep,"shotPlan") in self.selected:
                self.note("NO_PLAN", ep, STORY, "已有分镜总表，引用计划尚缺", "gap")
            return
        loc = self.selected[ep,"referencePlan"]["path"]
        try:
            data = read_json(raw)
            if not data.get("units") or not isinstance(data["units"],list):
                raise ValueError("units 必须是非空数组")
        except (ValueError, AttributeError) as exc:
            self.note("PLAN", ep, loc, f"引用计划无效 {exc}", "error")
            return
        if data.get("episodeId") != ep or data.get("version") != version(self.selected[ep,"referencePlan"]):
            self.note("PLAN_VERSION", ep, loc, "计划内集号或版本与绑定不一致", "error")
        for key in ("script", "dialogueContract", "shotPlan"):
            sub = data.get(key+"Path")
            if not sub:
                if key != "shotPlan":
                    self.note("PLAN_LINK", ep, loc, f"缺少 {key}Path", "error")
                continue
            if (ep,key) not in self.selected:
                self.note("PLAN_LINK",ep,loc,f"{sub} 在当前索引没有可解析目标", "error")
            self.stale(ep,key,sub,loc,"error")
            digest = data.get(key+"Sha256")
            if digest:
                self.verify({"path":sub, "sha256":digest},ep,loc)
            else:
                refs = self.documents.get(sub,[]) + self.assets.get(sub,[])
                self.details["implicitHashes"].append(f"{ep} {LABELS[key]} 计划未内嵌 SHA，另核索引与实物")
                for r in refs or [{"path":sub}]:
                    self.verify(r,ep,loc)
        seen = set()
        for u in data["units"]:
            unit = u.get("unitId", "")
            here = loc + " / " + unit
            if unit in seen or not unit.startswith(ep+"-"):
                self.note("UNIT", ep, here, "单元 ID 缺失、重号或集号不符", "error")
            seen.add(unit)
            self.counts["units"] += 1
            if "dialogueIds" in u and u["dialogueIds"] != mapping.get(unit):
                self.note("UNIT_IDS", ep, here, "对白 ID 与合同分配不一致", "error")
            p = u.get("promptPath")
            self.verify({"path":p,"sha256":u.get("promptSha256")},ep,here)
            for store, label in [(self.documents, "文档"),(self.assets, "资产")]:
                all_rows = store.get(p, [])
                matches = [r for r in all_rows if live(r) and r.get("materialType")=="prompt.video"]
                if not matches:
                    why = "已退役或类型不符" if all_rows else "未登记"
                    self.note("PROMPT_INDEX", ep, here, f"{Path(p or '').name} 在{label}索引{why}",
                              "review" if all_rows else "gap")
                for r in matches:
                    self.verify(r, ep, here)
                    if episode(r) and episode(r)!=ep:
                        self.note("PROMPT_SCOPE", ep, here, "提示词跨集", "error")
            for ref in u.get("referencePlan",{}).get("assets",[]):
                self.counts["references"] += 1
                aid = ref.get("assetId")
                asset = self.asset_ids.get(aid)
                if not asset:
                    self.note("REFERENCE", ep, here, f"找不到 assetId {aid}", "error")
                    continue
                if not live(asset):
                    self.note("RETIRED", ep, here, f"仍引用 {aid}（{asset.get('status')}），复拍前核对","error")
                for k in ("path", "version", "materialType"):
                    if k in ref and ref[k] != asset.get(k):
                        self.note("REF_FIELD", ep, here, f"{aid} 的 {k} 与正式绑定不一致", "error")
                self.verify(asset,ep,here)
                self.verify(ref,ep,here)
                if asset.get("materialType")=="image.prop" and not has_scope(subject(asset), ep, u.get("sceneId")):
                    self.note("PROP_SCOPE",ep,here,f"{aid} 超出登记的分集或场次范围")
        if mapping and seen != set(mapping):
            missing = sorted(mapping.keys() - seen)
            added = sorted(seen - mapping.keys())
            self.note("UNIT_DIFF",ep,loc,"只在台词合同 " + ("、".join(missing) or "无") +
                      "。只在引用计划 " + ("、".join(added) or "无") + "。检查拆分、合并或历史单元")

    def props(self):
        indexed = defaultdict(list)
        for r in self.asset_ids.values():
            if live(r) and r.get("materialType")=="image.prop":
                s = subject(r)
                self.verify(r, episode(r), ASSETS+" / "+r["assetId"])
                self.counts["propAssets"] += 1
                prop = s.get("propId")
                if not prop:
                    self.note("PROP_ID", episode(r), ASSETS, f"{r['assetId']} 无结构化 subject.propId")
                    continue
                indexed[prop].append(r)
                eps = s.get("episodeIds", [])
                if not isinstance(eps, list) or (eps and s.get("episodeId") and s["episodeId"] not in eps):
                    self.note("PROP_EPISODES",episode(r),ASSETS,f"{r['assetId']} 主集号和 episodeIds 不兼容","error")
                for ep in eps or ([s["episodeId"]] if "episodeId" in s else []):
                    if ep not in self.sources:
                        self.note("PROP_EPISODES",ep,ASSETS,f"{r['assetId']} 指向无效集号","error")
                if s.get("sceneId") and not has_scope(s, s["sceneId"].split("-")[0]):
                    self.note("PROP_EPISODES",episode(r),ASSETS,f"{r['assetId']} 场次集号不同","error")
        for prop, rows in indexed.items():
            states = [subject(r).get("state") for r in rows]
            if any(states) and (not all(states) or not all(isinstance(s,str) for s in states)):
                self.note("PROP_STATE","",ASSETS, f"{prop} 有状态分支，需核对未标单一状态的版本")
        self.prop_index = indexed
        for ep in self.episodes:
            for s in ep.get("scenes",[]):
                for pid in s.get("propIds",[]):
                    self.counts["propSlots"] += 1
                    if not any(has_scope(subject(a),ep["id"],s["id"]) for a in indexed[pid]):
                        self.note("PROP_UNBOUND",ep["id"],STORY+" / "+s["id"],f"{pid} 无相符的有效图","gap")
        for r in self.index[STORY].get("requirements",[]):
            s = subject(r)
            if r.get("role") != "prop-standard":
                continue
            for aid in r.get("bindingAssetIds",[]):
                asset = self.asset_ids.get(aid,{})
                meta = subject(asset)
                if (not asset or not live(asset) or any(s[k] != meta.get(k) for k in ("propId","state") if s.get(k)) or
                        (s.get("episodeId") and not has_scope(meta,s["episodeId"],s.get("sceneId")))):
                    self.note("PROP_REQUIREMENT",episode(r),STORY+" / "+r.get("id",""), f"{aid} 状态、道具 ID 或归属不符")

    def run(self):
        self.select()
        self.props()
        outline = self.read("","outline")
        outline_path = self.selected.get(("","outline"),{}).get("path", "")
        inspect_season(self, outline, outline_path)
        milestone = self.index[STORY].get("currentMilestone", {})
        for ep,v in re.findall(r"(EP\d+)\s*[（(](v\d+)",milestone.get("name","")):
            row = self.selected.get((ep,"script"))
            if row and version(row)!=v:
                self.note("MILESTONE",ep,STORY + " / currentMilestone",
                          f"里程碑名称仍列 {v}，勿当作当前正文 {version(row)} 的锁词证据")
        matrix = []
        for ep in self.sources:
            current = {role:version(self.selected[ep,role]) if (ep,role) in self.selected else None for role in ROLES}
            matrix.append(dict(episode=ep,**current))
            self.versions(ep)
            script = self.read(ep,"script")
            if script:
                inspect_script(self, ep, script, self.selected[ep,"script"]["path"])
            self.plan(ep,self.contract(ep,script))
        # A role can be covered by a single episode but used again in the outline.
        # These are review candidates, not automatic permission to extend scope.
        for ep, label in sorted({(x["episode"],x["prop"]) for x in self.details.get("handoffs", [])}):
            token = {"腕表":"WATCH","冰兔":"RABBIT"}.get(label)
            if not token:
                continue
            options = [r for pid,rows in self.prop_index.items() if token in pid.split("-") for r in rows]
            if options and not any(has_scope(subject(r),ep) for r in options):
                sample = next(x for x in self.details["handoffs"] if x["episode"]==ep and x["prop"]==label)
                self.note("PROP_COVERAGE",ep,f"{sample['source']}:L{sample['line']}",
                          f"{label}再次出现，现有 {token} 绑定未覆盖本集，核对持有人及状态后再决定复用","gap")
        for path, old in self.inputs.items():
            if sha(contained_file(self.root,path)) != old:
                raise ValueError(f"{path} 在检查期间变化，请重跑")
        self.counts["verifiedFiles"] = len(self.hashes)
        self.issues.sort(key=lambda v: (["error","review","gap"].index(v["severity"]),v["episode"],v["code"],v["where"]))
        return dict(inputs=self.inputs, outline=outline_path, matrix=matrix, fileHashes=self.hashes,
                    selected=[dict(episode=ep,role=k,path=v["path"],sha256=self.hashes.get(v["path"]),
                                   status=v.get("status",v.get("decisionStatus"))) for (ep,k),v in sorted(self.selected.items())],
                    counts=dict(self.counts), details=dict(self.details), issues=self.issues,
                    totals=dict(Counter(i["severity"] for i in self.issues)))
