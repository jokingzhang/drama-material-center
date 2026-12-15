"""CLI for a local, append-only continuity report. No network or rendering."""
import argparse
import json
import sys
from pathlib import Path

from audit import Audit, ROLES, LABELS


def cells(*values):
    return "| " + " | ".join(str(s).replace("|", "／").replace("\n", " ") for s in values) + " |"


def report_md(data):
    totals, counts, details = data["totals"], data["counts"], data["details"]
    source = data["outline"] or "无有效总纲"
    out = ["# 全季连续性检查", "", f"依据 `{source}` 和两份正式索引。此报告只读，不能代替台词签字、原图核看或视频门禁。",
           "", f"**冲突 {totals.get('error',0)} · 需复核 {totals.get('review',0)} · 待补 {totals.get('gap',0)}**",
           "", f"读取 {counts.get('verifiedFiles',0)} 个不同文件的 SHA-256，核对合同 {counts.get('dialogueLines',0)} 句、"
           f"生成单元 {counts.get('units',0)} 个、素材引用 {counts.get('references',0)} 条、"
           f"有效道具图 {counts.get('propAssets',0)} 张与场次道具位 {counts.get('propSlots',0)} 个。"]
    for severity,title in (("error","冲突 · 复用前先处理"),("review","复核 · 可能为历史保留、倒叙或别名"),
                           ("gap","待补 · 草稿与尚未登记的范围")):
        found = [row for row in data["issues"] if row["severity"]==severity]
        if not found:
            continue
        out += ["", "## "+title, "", cells("集","检查点","原始位置","判断"),cells("---","---","---","---")]
        for row in found:
            out.append(cells(row["episode"] or "全季",row["code"],row["where"],row["message"]))
    out += ["","## 当前版本","","— 表示无对应的当前文档。仅有大纲的集数不推定为已写正文。","",
            cells("集",*LABELS.values(),"合同与正文"),cells(*(["---"]*6))]
    contracts = {r["episode"]:r for r in details.get("dialogue",[])}
    for row in data["matrix"]:
        lock = contracts.get(row["episode"])
        coverage = "—" if not lock else f"{lock['rows']} 句 / {lock['blocks']} 说话块 · "+("有确认记录" if lock["confirmed"] else "待确认")
        out.append(cells(row["episode"],*(row[k] or "—" for k in ROLES),coverage))
    for entry in details.get("implicitHashes",[])+details.get("legacy",[]):
        out.append("\n- "+entry)
    out += ["","## 懒债刻度与永久托管","","+ 表示一单新增。表中保留倒叙和尾钩，不把不同持有人的数值直接累加。安装、下载、单次任务进度与试卷分数不算懒债。","",
            cells("集","依据","总览 · 尾钩另列","可定位读数"),cells("---","---","---","---")]
    for entry in details.get("debt",[]):
        observed = [f"L{i['line']} {'+' if i['delta'] else ''}{i['value']}%" for i in entry["signals"]]
        expected = " → ".join(str(v)+"%" for v in entry["expected"])
        if entry["hook"]:
            expected += " · 尾钩 " + " / ".join(str(v)+"%" for v in entry["hook"])
        out.append(cells(entry["episode"],entry["layer"],expected or "—"," · ".join(observed) or "未检出"))
    out += ["","## 日期与星期时标","",
            f"可核对的公历日期 {counts.get('dates',0)} 处。没有绝对日期时只核星期、时差及总览时刻，剪辑分秒另计。","",
            cells("集","依据","按书写顺序列星期和时刻"),cells("---","---","---")]
    for entry in details.get("clock",[]):
        out.append(cells(entry["episode"],entry["layer"]," → ".join(f"L{e['line']} {e['display']}" +
                         (f"（接 {e['handoffEpisode']} L{e['handoffLine']}）" if "handoffEpisode" in e else "")
                         for e in entry["events"])))
    if details.get("custody"):
        out += ["","## 原文明示的接手人","",cells("集","依据","道具","接手人"),cells("---","---","---","---")]
        for r in sorted(details["custody"],key=lambda row: (row["episode"],row["layer"],row["line"])):
            out.append(cells(r["episode"],f"{r['layer']} L{r['line']}",r["prop"],r["holder"]))
    if details.get("handoffs"):
        out += ["","## 道具交接证据","","以下为需要对照的原文片段，保留取出、转移和状态变化的语境。摘录不等于图像实物验收。","",
                cells("集","依据","道具","片段"),cells("---","---","---","---")]
        for r in sorted(details["handoffs"],key=lambda row: (row["episode"],row["layer"],row["line"])):
            out.append(cells(r["episode"],f"{r['layer']} L{r['line']}",r["prop"],r["excerpt"]))
    out += ["","## 核验边界","",
            "只读当前索引指向的版本。结构化 SHA、路径、退役状态和对白映射可以精确比对。自然语言规则依赖清晰标记，不能判断图片中左右手、演员身份或实际配音。未被提取的语义仍需人工核对。","",
            "完整的来源、实测哈希、分集矩阵和证据见 [report.json](report.json)。",""]
    return "\n".join(out)


def save(project, relative, data):
    root = Path(project).resolve()
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or len(path.parts)<4 or path.parts[0] != "生产记录":
        raise ValueError("输出需为项目内相对路径 生产记录/<用途>/<范围>/<任务版本>")
    if any((root/p).is_symlink() for p in [*path.parents,path]):
        raise ValueError("不允许符号链接")
    directory = root / path
    docs = {"report.md":report_md(data), "report.json":json.dumps(data,ensure_ascii=False,indent=2)+"\n"}
    if any((directory/name).exists() or (directory/name).is_symlink() for name in docs):
        raise ValueError("已有同名报告，请使用新版本目录")
    directory.mkdir(parents=True,exist_ok=True)
    for name,body in docs.items():
        with (directory/name).open("x",encoding="utf-8") as output:
            output.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description="本地全季连续性检查，默认只输出到终端")
    parser.add_argument("--project-dir",required=True,type=Path)
    parser.add_argument("--out",help="项目内相对路径，使用新任务目录")
    parser.add_argument("--strict",action="store_true",help="有确定冲突时退出码为 1")
    parser.add_argument("--json",action="store_true",help="终端输出完整 JSON")
    args = parser.parse_args(argv)
    try:
        data = Audit(args.project_dir).run()
        if args.out:
            save(args.project_dir,args.out,data)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"检查未完成 · {exc}",file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(data,ensure_ascii=False,indent=2))
    elif args.out:
        print(args.out, data["totals"], data["counts"])
    else:
        print(report_md(data),end="")
    return int(bool(args.strict and data["totals"].get("error")))


if __name__ == "__main__":
    sys.exit(main())
