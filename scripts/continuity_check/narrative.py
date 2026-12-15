"""Chinese Markdown continuity checks. Claims come from current input text."""
from datetime import date
import re

DAYS = "一二三四五六日"
DAY = r"(?:周|星期|礼拜)([一二三四五六日天])"
CLOCK = r"(?<![\d:])(\d{1,2}):(\d{2})(?!\d)"
TIME = re.compile(DAY + r"(?:深夜|下午|上午|夜晚|早上|早|中午|傍晚|晚)?\s*" + CLOCK)
DATE = re.compile(r"(?<!\d)(\d{4})[-./年](\d{1,2})[-./月](\d{1,2})日?(?!\d)(?:[ \t（(,，·]*" + DAY + r")?")
SKIP = re.compile(r"(\d+)\s*天\s*(\d+)\s*小时\s*(\d+)\s*分")
TC = re.compile(r"^###\s+" + CLOCK + r"\s*[–—~至-]\s*" + CLOCK)
PCT = re.compile(r"([+＋]?)(\d+)\s*[%％]")
RECEIPT = re.compile(r"懒债\s*:?\s*([+＋]\d+\s*%)\s*从\s*(\d+\s*%)\s*(?:飙上|冲上|涨到|升至|到)\s*(\d+\s*%)")
BUDGET = re.compile(r"(\d+)\s*分\s*(\d+)\s*秒")


def plain(s):
    return s.replace("*","").replace("`","").replace("％","%").replace("：",":")


def mark(source, n):
    return f"{source}:L{n}"


def seconds(m):
    return int(m[1])*60+int(m[2])


def weekday(label):
    return DAYS.index(label.replace("天","日"))


def clocks(a, ep, lines, path, layer):
    events = []
    durations = []
    end = 0
    prev = ""
    for n, line in lines:
        loc = mark(path, n)
        # Editorial change dates in the preface are not story dates.
        if not re.search("用户|修订|审阅稿|定稿|版本",line):
            for m in DATE.finditer(line):
                try:
                    d = date(*(int(v) for v in m.groups()[:3]))
                    a.counts["dates"] += 1
                    if m[4] and d.weekday() != weekday(m[4]):
                        a.note("WEEKDAY",ep,loc,f"{m[0]} 与历法不符，应为周{DAYS[d.weekday()]}","error")
                except ValueError:
                    a.note("DATE",ep,loc,f"无效日期 {m[0]}","error")
        tc = TC.search(line)
        if tc:
            start, stop = seconds(tc), int(tc[3])*60 + int(tc[4])
            if int(tc[2])>=60 or int(tc[4])>=60 or stop<=start:
                a.note("TIMECODE",ep,loc,f"剪辑时码异常 {tc[0]}","error")
            if prev and start != end:
                a.note("TIMELINE",ep,loc,f"上一段 {prev}，本段 {tc[0]}，" +
                       (f"重叠 {end-start} 秒" if end>start else f"空档 {start-end} 秒"))
            prev, end = tc[0],stop
            line = line[tc.end():]
        for m in TIME.finditer(line):
            day,hour,minute = m.groups()
            if int(hour)>=24 or int(minute)>=60:
                a.note("CLOCK",ep,loc,f"无效时刻 {m[0]}","error")
                continue
            value = 1440*weekday(day) + int(hour)*60 + int(minute)
            if not events or value!=events[-1][0]:
                bridge = bool(re.search(r"(?:无缝接|接下集|接下一集|转入下集)\s*$",line[:m.start()]))
                events.append((value,n,m[0],bridge))
        for m in SKIP.finditer(line):
            d,h,mins = map(int,m.groups())
            durations.append((d*1440+h*60+mins,n,m[0]))
    if events:
        a.details["clock"].append(dict(episode=ep,layer=layer,source=path,events=[
            dict(value=v,line=n,display=t,handoff=bridge) for v,n,t,bridge in events]))
    # Use the first pair of distinct explicit weekday clocks. Never invent a calendar date.
    if durations and len(events)>=2:
        actual = (events[1][0]-events[0][0])%(7*1440)
        for value,n,label in durations:
            if value%(7*1440)!=actual:
                a.note("ELAPSED",ep,mark(path,n),f"{events[0][2]} 至 {events[1][2]} 不符 {label}，周内差 {actual} 分钟","error")
    if layer=="正文":
        for left,right in zip(events, events[1:]):
            if right[0] < left[0] and left[0]//1440==right[0]//1440 and not any(
                    re.search(r"回忆|倒叙|闪回|录像|上周",line) for n,line in lines if n==right[1]):
                a.note("CLOCK_ORDER",ep,mark(path,right[1]), f"同日时钟从 {left[2]} 回到 {right[2]}，核对倒叙")
    return end


def debt(a,ep,lines,path,layer,expected,hook):
    signals = []
    latest, pending = 0,None
    text = "\n".join(line for _,line in lines if not line.startswith("#"))
    for n,line in lines:
        if line.startswith("#"):
            continue
        loc = mark(path,n)
        if re.search(r"懒债(?:已|会|全部|立即|自动|随之|直接|重新|彻底|\s)*(?:清零|归零|重置)",line):
            a.note("RESET",ep,loc,"懒债被清零，核对断机只终止本单的规则","error")
        if not PCT.search(line):
            continue
        # A receipt may put the increment first. Reorder a local copy only,
        # so its starting value is never mistaken for a newly computed total.
        line = RECEIPT.sub(r"懒债从 \2 飙升 \1 冲上 \3",line)
        for m in PCT.finditer(line):
            lead = line[max(0,m.start()-38):m.start()].split("。")[-1]
            delta = bool(m[1])
            if re.search("安装|下载|单次任务|任务进度",lead) and "懒债" not in lead:
                continue
            if not delta and not (re.search(r"当前懒债\s*:?\s*$|懒债(?:已达|从|滚到|已压到|为|值|累计至|达到|飙升至|冲到|已到)?\s*:?\s*$|冲上\s*$|飙满\s*$|爬到\s*$|紫条.{0,10}冲至\s*$|懒债.{0,8}攒到\s*$",lead)
                                  or re.match(r"\s*(?:高额)?懒债",line[m.end():])):
                continue
            if delta and "懒债" not in lead and not re.search("飙升|增加",lead):
                continue
            v = int(m[2])
            signals.append(dict(line=n,value=v,delta=delta))
            if v > 100:
                a.note("PERCENT",ep,loc,f"懒债 {v}% 超界","error")
            if delta:
                pending = v,n
                continue
            if pending and v != latest + pending[0]:
                a.note("DEBT_SUM",ep,loc,f"前值 {latest}% 加 L{pending[1]} 的 {pending[0]}% 无法得到 {v}%","error")
            pending = None
            if expected and v not in expected+hook:
                a.note("DEBT_STEP",ep,loc,f"{v}% 不在总览本集刻度 {expected} 或尾钩 {hook}","error")
            if v<latest and v not in hook and not any("倒叙" in s or "闪回" in s for _,s in lines):
                a.note("DEBT_DROP",ep,loc,f"当前刻度 {latest}% → {v}%，核对人物切换或倒叙")
            latest = v
    if not signals and not expected:
        return
    observed = [s["value"] for s in signals if not s["delta"]]
    where = mark(path,lines[0][0] if lines else 1)
    for v in dict.fromkeys(expected+hook):
        if v not in observed:
            a.note("DEBT_MISSING",ep,where,f"{layer}未检出总览 {v}% 对应的明确懒债读数，检查叙述口径")
    if 100 in observed or 100 in expected:
        if not re.search(r"懒债已达\s*99%[^】]{0,60}开启永久托管.{0,220}按下.{0,8}【确认永久托管】.{0,80}100%",text,re.S):
            a.note("PERMANENT", ep, where,"未按序检出 99% 警示、按下确认永久托管、100% 落点","error")
        if re.search(r"100%[^。\n]{0,35}(?:成功醒来|被救醒|恢复意识|成功获救)", text):
            a.note("REVERSAL",ep,where,"满额后疑似恢复，核对主语和否定词")
    if expected and 100 not in expected and "【确认永久托管】" in text:
        a.note("UNEXPECTED_LOCK",ep,where,"普通托管段出现永久确认，核对警示卡与实际点击")
    for m in re.finditer(r"(\d+)%\s*(?:飙升|增加|加)\s*\+(\d+)%\s*(?:冲上|到|升至|=)\s*(\d+)%",text):
        if int(m[1])+int(m[2])!=int(m[3]):
            a.note("DEBT_SUM",ep,where,"懒债算术不成立 "+m[0],"error")
    a.details["debt"].append(dict(episode=ep,layer=layer,source=path,expected=expected,hook=hook,signals=signals))


def props(a,ep,lines,path,layer):
    # Only compare explicitly named recipients. Do not infer who a pronoun denotes.
    cast = "|".join(re.escape(s) for s in sorted(getattr(a,"people",set()),key=lambda t:(-len(t),t)))
    transfers = {
        "三格连拍":r"(?:余下|剩下|剩余)(?:三|3)格[^，。\n]{0,20}?(?:交回|交给|递给|交还|还给|给|由)({cast})",
        "碎屏机":r"(?:碎屏机|碎屏手机|带霜手机).{0,8}?(?:还在|留在|交给|由)({cast})",
        "眼镜":r"细框眼镜.{0,12}?(?:放进|交到|交给|递给)({cast})",
        "语音":r"(?:饺子语音|语音).{0,15}?(?:转发存给|转发给)({cast})",
    }
    for n,line in lines:
        if line.startswith("#"):
            continue
        loc = mark(path,n)
        if re.search(r"右(?:手)?腕[^，。\n]{0,23}(?:机械表|机械腕表|双翼表|银盘|腕表)|(?:机械表|双翼表|腕表)[^，。\n]{0,12}右(?:手)?腕",line):
            a.note("WATCH_SIDE",ep,loc,"疑似腕表戴在右侧，按已建立的左腕归属核对正反打")
        if re.search(r"短耳(?:朵)?尖?(?:新|又|刚)?(?:崩|断|碎)",line):
            a.note("EAR_SIDE",ep,loc,"新崩口应在长耳尖，检查短耳是否仅为平凿面")
        if re.search(r"余下三格|剩下三格",line) and not re.search(r"(?:撕走|撕下).{0,12}(?:一|1)\s*格.+(?:三|3)格.{0,20}(?:交|给|递)",line):
            a.note("STRIP",ep,loc,"连拍余下三格缺明确拆分或交接动作，核对归属")
        if cast:
            for tag,rule in transfers.items():
                match = re.search(rule.replace("{cast}",cast),line)
                if not match:
                    continue
                previous = [t for t in a.details["custody"] if t["episode"]==ep and
                            t["prop"]==tag and t["layer"]=="大纲"]
                if layer=="正文" and previous and not any(t["holder"]==match[1] for t in previous):
                    p = previous[-1]
                    a.note("HOLDER",ep,loc,f"{tag} 交给 {match[1]}，同集大纲 L{p['line']} 写 {p['holder']}，核对中途转交")
                a.details["custody"].append(dict(episode=ep,layer=layer,prop=tag,holder=match[1],source=path,line=n))
        for tag,regex in [
            ("腕表",r"(左|右)(手)?腕.{0,25}(机械|银盘|腕表)"),
            ("照片",r"撕(?:走|下)第|三格连拍|裁窄|完整未裁|订亲留念"),
            ("冰兔",r"长耳尖|短耳|小冰兔"),
            ("手机",r"(?:值班机|碎屏机|捡起棕外套|手机静音|免打扰|手机——界面|物证)"),
            ("眼镜",r"细框眼镜"),
            ("床梯",r"铁爬?梯|木梯柜"),
        ]:
            m = re.search(regex,line)
            if m:
                a.details["handoffs"].append(dict(episode=ep,layer=layer,prop=tag,source=path,
                    line=n,excerpt=line[max(0,m.start()-28):m.end()+34]))


def inspect_season(a,outline,path):
    a.expected = {}
    a.anchors = {}
    if not outline:
        return
    lines = [(i,plain(s)) for i,s in enumerate(outline.splitlines(),1)]
    sections, current, total = {}, "", None
    for n,line in lines:
        if line.startswith("## "):
            h = re.match(r"##\s+(EP\d+)\b",line)
            current = h[1] if h else ""
            if current:
                sections[current] = []
                if current not in a.sources:
                    a.note("OUTLINE_EP",current,mark(path,n),"大纲分集未在索引出现","error")
        if current:
            sections[current].append((n,line))
        else:
            m = re.search(r"总计约\s*(\d+)\s*分\s*(\d+)\s*秒",line)
            if m:
                total = seconds(m),n
            if re.search(r"夜市踩踏.{0,10}EP\d+",line) and "操场" in outline:
                a.note("VENUE", "", mark(path,n),"危机总述仍写夜市踩踏，核对迁入操场后的地标")
        row = re.match(r"^\|\s*(EP\d+)\b",line)
        if row:
            a.anchors[row[1]] = (n, {m[0] for m in re.finditer(r"(?<!\d)\d{2}:\d{2}(?!\d)",line)})
        if row and "懒债" in outline:
            cols = line.strip("|").split("|")
            if len(cols) >= 5:
                a.expected[row[1]] = ([int(x[2]) for x in PCT.finditer(cols[2]) if not x[1]],
                                      [int(x[2]) for x in PCT.finditer(cols[-1]) if not x[1] and "懒债" in cols[-1]])
    runtime = 0
    for ep,rows in sections.items():
        reconcile_clocks(a, ep, rows, path)
        stop = clocks(a,ep,rows,path,"大纲")
        budget = BUDGET.search(rows[0][1])
        if budget:
            runtime += seconds(budget)
            if stop and seconds(budget)!=stop:
                a.note("BUDGET",ep,mark(path,rows[0][0]),f"集首预算 {seconds(budget)} 秒，末时码 {stop} 秒")
        debt(a,ep,rows,path,"大纲",*a.expected.get(ep,([],[])))
        props(a,ep,rows,path,"大纲")
        m = re.search(r"正文\s*(v\d+)",rows[0][1])
        script = a.selected.get((ep,"script"))
        if m and script and not script["path"].endswith("-"+m[1]+".md"):
            a.note("SYNC_VERSION",ep,mark(path,rows[0][0]),f"总纲仍提 {m[1]}，当前 {script['path']}")
    if total and runtime and total[0]!=runtime:
        a.note("TOTAL","",mark(path,total[1]),f"大纲写 {total[0]//60}:{total[0]%60:02d}，逐集标题相加 {runtime//60}:{runtime%60:02d}")
    a.counts["outlineEpisodes"] = len(sections)
    a.counts["outlineSeconds"] = runtime
    for ep in a.expected.keys()-sections.keys():
        a.note("NO_SECTION",ep,path,"总览中有该集，缺对应大纲正文","gap")

    # Only compare explicit weekday clocks at section boundaries.
    events = [record for record in a.details.get("clock",[]) if record["layer"] == "大纲"]
    for prev, nxt in zip(events,events[1:]):
        left,right = prev["events"][-1],nxt["events"][0]
        if left["value"]//1440 == right["value"]//1440 and left["value"]>right["value"]:
            a.note("DAY_ORDER",nxt["episode"],mark(path,right["line"]),
                   f"{prev['episode']} 尾部 {left['display']} 与本集开头 {right['display']} 倒挂，核对是否并行")


def reconcile_clocks(a, ep, lines, path):
    if ep not in a.anchors:
        return
    n, expected = a.anchors[ep]
    body = "\n".join(TC.sub("",line) for _,line in lines)
    for clock in sorted(expected):
        h = int(clock[:2])
        number = ("十二","一","二","三","四","五","六","七","八","九","十","十一")[h%12]
        spoken = r"(?:早上|上午|清晨|早|明早)" if h<12 else r"(?:今晚|晚|傍晚|下午|晚上)"
        if clock in body or (clock.endswith(":00") and (re.search(spoken+number+"点",body)
                            or (h<12 and number+"点整" in body))):
            continue
        if clock not in body:
            a.note("TIME_ANCHOR",ep,path, f"总览 L{n} 的 {clock} 未在对应段检出，检查口头报时或集尾时标")


def script_lines(script):
    lines = [(i,plain(s)) for i,s in enumerate(script.splitlines(),1)]
    # Exclude version notes and examples before the first scene from narrative evidence.
    first = next((i for i, s in enumerate(lines) if re.match(r"^#{2,3}\s+(?:场次\s*)?\d+-\d+",s[1])),0)
    return lines[first:]


def inspect_script(a,ep,script,path):
    lines = script_lines(script)
    reconcile_clocks(a, ep, lines, path)
    stop = clocks(a,ep,lines,path,"正文")
    m = re.search(r"(?:正片|估时)约\s*(\d+)\s*分\s*(\d+)\s*秒",script[:400])
    if stop and m and abs(seconds(m)-stop)>1:
        a.note("BUDGET",ep,path,f"稿头约 {seconds(m)} 秒，末段时码止于 {stop} 秒")
    debt(a,ep,lines,path,"正文",*a.expected.get(ep,([],[])))
    props(a,ep,lines,path,"正文")
    by_source = {r["layer"]:r["events"] for r in a.details.get("clock",[]) if r["episode"]==ep}
    if "大纲" in by_source:
        actual = {e["value"] for e in by_source.get("正文",[])}
        for item in by_source["大纲"]:
            if item["handoff"] and item["value"] not in actual:
                target = f"EP{int(ep[2:])+1:02d}"
                following = script_lines(a.read(target,"script"))
                opening = next(((n,m) for n,line in following if (m:=TIME.search(line))),None)
                if opening:
                    n,m = opening
                    value = weekday(m[1])*1440 + int(m[2])*60 + int(m[3])
                    item.update(handoffEpisode=target,handoffLine=n)
                    if value != item["value"]:
                        a.note("CLOCK_HANDOFF",target,mark(a.selected[target,"script"]["path"],n),
                               f"{ep} 大纲 L{item['line']} 转入 {item['display']}，下集开头为 {m[0]}")
                else:
                    a.note("CLOCK_HANDOFF",target,path,f"大纲 L{item['line']} 的接集时标 {item['display']} 缺下集正文时钟佐证","gap")
                continue
            if item["value"] not in actual:
                a.note("CLOCK_SYNC",ep,path,f"大纲 L{item['line']} 的 {item['display']} 未在正文找到，核对时标")
