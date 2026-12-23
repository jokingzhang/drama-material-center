#!/usr/bin/env python3
"""Build a project-local Metal scene, preview a range, or export motion references."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import runpy
import shutil
import subprocess as sp
import sys
import unicodedata
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]
GATE = REPO / "scripts/video-format-gate.py"
FORMAT = runpy.run_path(str(GATE))
FILES = ("render.mm", "stage.metal", "geometry.h", "scene.h", "timeline.json", "player.html")
BUILD = ["clang++", "-std=c++17", "-fobjc-arc", "-O3", "render.mm",
         "-framework", "Foundation", "-framework", "Metal", "-framework", "CoreText",
         "-framework", "CoreGraphics", "-o", "render"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def name(value):
    require(isinstance(value, str) and re.fullmatch(r"[\w-]+", value) and not value.startswith("-"),
            f"非法名称 {value}")
    return value


def project_root(project):
    workspace = "workspace"
    env = REPO / ".env.local"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "MATERIAL_CENTER_WORKSPACE":
                workspace = value.strip().strip("'\"")
                require(workspace, "MATERIAL_CENTER_WORKSPACE 为空")
                break
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", project), "无效项目 ID")
    root = (REPO / workspace).expanduser().resolve() / project
    require(not root.is_symlink(), "项目目录不能是符号链接")
    meta = FORMAT["read_json"](FORMAT["project_file"](root, "project.json").read_text())
    require(meta["schemaVersion"] == 1 and meta["name"], "无效 project.json")
    return root


def inside(root, relative):
    path = Path(relative)
    require(not path.is_absolute() and ".." not in path.parts, "使用项目内相对路径")
    result = root
    for part in path.parts:
        result = result / part
        require(not result.is_symlink(), f"禁止符号链接 {result}")
    return result


def write_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot(src, dest):
    require(not dest.exists() and not dest.is_symlink(), f"已有同名目录，请换一个新的 run 或 take {dest}")
    extras = sorted(p.name for p in src.glob("*.h") if p.name not in (*FILES, "timeline.h"))
    files = [inside(src, item) for item in (*FILES, *extras)]
    for path in files:
        require(path.is_file(), f"缺少工程文件 {path}")
    dest.mkdir(parents=True, exist_ok=False)
    for path in files:
        shutil.copyfile(path, dest / path.name)
    return [p.name for p in files]


def timeline(path, need_units=False):
    plan = FORMAT["read_json"](path.read_text(encoding="utf-8"))
    require(isinstance(plan, dict) and FORMAT["nonempty_string"](plan["title"]), "缺少标题")
    for k in ("fps", "frames"):
        require(type(plan[k]) is int and plan[k] > 0, f"{k} 必须为正整数")
    require(isinstance(plan["shots"], list) and plan["shots"], "需要至少一个镜头")
    require(type(plan.get("singleTake", False)) is bool, "singleTake 必须是布尔值")
    if plan.get("singleTake"):
        require(len(plan["shots"]) == 1, "一镜到底只能有一个镜头，镜内动作写入 cues")
    prev = -1
    for shot in plan["shots"]:
        require(isinstance(shot, dict), "每镜应使用包含 start 和 title 的对象")
        f = shot["start"]
        require(type(f) is int and prev < f < plan["frames"] and (prev != -1 or f == 0),
                "入点须从第 0 帧起严格递增，且小于总帧数")
        require(FORMAT["nonempty_string"](shot["title"]) and isinstance(shot.get("note", ""), str),
                "分镜名称或说明无效")
        shot.setdefault("note", "")
        prev = f
    # A story beat may fall inside a take. It must never create an edit.
    cues = plan.get("cues", [])
    require(isinstance(cues, list), "cues 必须为数组")
    seen = set()
    prev = -1
    for cue in cues:
        require(isinstance(cue, dict) and isinstance(cue.get("id"), str)
                and re.fullmatch(r"[A-Z][A-Z0-9_]*", cue["id"]) and "__" not in cue["id"],
                "动作标记 ID 用大写英文字母开头，后接大写字母、数字或单下划线")
        require(cue["id"] not in seen, f"重复动作标记 {cue['id']}")
        seen.add(cue["id"])
        f = cue["frame"]
        require(type(f) is int and prev <= f < plan["frames"] and f >= 0,
                f"动作标记越界或乱序 {cue['id']}")
        require(FORMAT["nonempty_string"](cue["note"]), "写明标记对应的可见变化")
        prev = f
    review_labels(plan)
    units = plan.get("units", [])
    require(isinstance(units, list) and (units or not need_units), "按单元输出需要非空 units 数组")
    cursor = 0
    seen.clear()
    for unit in units:
        require(isinstance(unit, dict), "每个单元需要 id、start 和 frames")
        key = name(unit["id"]).casefold()
        require(key not in seen, f"重复单元 {unit['id']}")
        seen.add(key)
        if "stem" in unit:
            name(unit["stem"])
        require(type(unit["start"]) is int and unit["start"] == cursor,
                f"{unit['id']} 应从第 {cursor} 帧开始，检查重叠、空缺或目标时长")
        require(type(unit["frames"]) is int and unit["frames"] > 0, "单元约定帧数须为正整数")
        cursor += unit["frames"]
    require(not units or cursor == plan["frames"],
            f"单元约定共 {cursor} 帧，与总览 {plan['frames']} 帧不符，按目标时长另排")
    return plan


def review_labels(plan):
    """Resolve review-only captions from existing cue IDs, never from a second clock."""
    frames = {c["id"]: c["frame"] for c in plan.get("cues", [])}
    labels = plan.get("reviewLabels", [])
    require(isinstance(labels, list), "reviewLabels 必须为数组")
    result = []
    for label in labels:
        require(isinstance(label, dict) and {"from", "text"} <= label.keys()
                and label.keys() <= {"from", "until", "text"}, "审片角标需要 from、text，可选 until")
        for k in ("from", "until"):
            if k in label:
                require(isinstance(label[k], str) and label[k] in frames, f"角标 {k} 需引用已有动作标记")
        start = frames[label["from"]]
        end = frames[label["until"]] if "until" in label else plan["frames"]
        text = label["text"]
        require(FORMAT["nonempty_string"](text) and text.isprintable(), "角标须为可显示的单行文字")
        require(start < end and (not result or result[-1]["stop"] <= start), "角标须按时间排列且时段不重叠")
        result.append(dict(start=start, stop=end, text=text))
    return result


def cue_diagnostics(src, plan):
    """Hints only: an unused name may be an observation point, not an animation driver."""
    ids = {c["id"] for c in plan.get("cues", [])}
    used = {l[k] for l in plan.get("reviewLabels", []) for k in ("from", "until") if k in l}
    for file in [src / "render.mm", *src.glob("*.h")]:
        if file.name == "timeline.h":
            continue
        code = inside(src, file.name).read_text(encoding="utf-8")
        code = re.sub(r"//[^\n]*|/\*.*?\*/", "", code, flags=re.S)
        used.update(re.findall(r"\b[FT]_([A-Z][A-Z0-9_]*)\b", code))
    return sorted(ids - used)


def schedule(plan):
    starts = [s["start"] for s in plan["shots"]] + [plan["frames"]]
    header = """#pragma once
constexpr int FPS = %d, FRAMES = %d, SHOTS = %d;
constexpr int CUT[] = {%s}; // Inclusive in, exclusive out
inline int shotAt(int frame) {
    return int(std::upper_bound(CUT, CUT + SHOTS, frame) - CUT) - 1;
}
""" % (plan["fps"], plan["frames"], len(starts) - 1, ", ".join(map(str, starts)))
    if plan.get("cues"):
        header += "namespace previs_cue {\n"
        for cue in plan["cues"]:
            key = cue["id"]
            header += f"constexpr int F_{key} = {cue['frame']};\nconstexpr float T_{key} = F_{key}/float(FPS);\n"
        header += "}\n"
    labels = review_labels(plan)
    if labels:
        header += "constexpr struct { int start, stop; const char *text; } REVIEW_LABELS[] = {\n"
        for l in labels:
            literal = json.dumps(l["text"], ensure_ascii=False)
            header += f"    {{{l['start']}, {l['stop']}, {literal}}},\n"
        header += "};\n#define PREVIS_HAS_LABELS 1\n"
    return header


def review_frames(plan):
    # Review points, not a substitute for playback across the action.
    pts = [s["start"] for s in plan["shots"]] + [plan["frames"] - 1]
    pts.extend(c["frame"] for c in plan.get("cues", []))
    pts.extend(u["start"] for u in plan.get("units", []))
    return sorted({f + d for f in pts for d in (-1, 0, 1) if 0 <= f + d < plan["frames"]})


def window(plan, span):
    first, stop = 0, plan["frames"]
    if span:
        first, stop = map(int, span.split(":"))
        require(0 <= first < stop <= plan["frames"], "预览范围须为 [起帧, 终帧)，且不能越界")
    shots = []
    for i, shot in enumerate(plan["shots"]):
        end = plan["shots"][i+1]["start"] if i+1 < len(plan["shots"]) else plan["frames"]
        if end > first and shot["start"] < stop:
            shots.append(dict(shot, start=max(0, shot["start"] - first)))
    return first, stop, shots


def probe(path):
    data = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path]))
    return data["streams"]


def input_track(root, relative, kind, plan, size):
    if not relative:
        return None
    path = FORMAT["project_file"](root, relative)
    streams = [s for s in probe(path) if s["codec_type"] == kind]
    require(streams, f"文件缺少 {kind} 轨道")
    track = streams[0]
    fps = plan["fps"]
    require(abs(float(track["duration"]) * fps - plan["frames"]) <= 1, "时长不匹配，先单独整理对拍素材")
    if kind == "video":
        require(Fraction(track["avg_frame_rate"]) == fps and int(track["nb_frames"]) == plan["frames"]
                and (track["width"], track["height"]) == size, "原版对照需匹配尺寸、帧率、总帧数")
    return path, track["codec_name"]


STYLES = ("L1", "L2")


def select_style(src, plan, requested):
    # Pre-existing snapshots keep their native rendering. Never relabel them automatically.
    dual = re.search(r"(?m)^\s*#define\s+PREVIS_DUAL_STYLE\s+1\s*$",
                     (src / "scene.h").read_text(encoding="utf-8"))
    if "style" in plan:
        require(plan["style"] in STYLES, "时间线 style 只能选 L1 或 L2")
    if not dual:
        require(requested is None and "style" not in plan,
                "单档场景请省略 --style 和时间线 style，直接使用源造型。切换 L1/L2 需要双档工程")
        return None
    style = requested if requested is not None else plan.get("style", "L1")
    require(style in STYLES, "仅支持 L1 或 L2")
    return style


def camera_evidence(log, first, stop, shots):
    """Flag the largest in-shot changes for inspection. Speed is not proof of a cut."""
    rows = [line.split()[1:] for line in log.read_text().splitlines() if line.startswith("CAM ")]
    if not rows:
        return None
    require(len(rows) == stop-first, "机位样本数与帧数不符")
    cuts = {s["start"] for s in shots}
    peaks = {}
    for i, row in enumerate(rows):
        frame, *values = row
        current = list(map(float, values))
        require(int(frame) == first+i and len(current) == 8 and all(map(math.isfinite, current)),
                "机位记录缺失、错帧或无效")
        if i and i not in cuts:
            # Difference of two unit vectors gives a stable half-angle even near zero.
            angle = 2 * math.asin(min(1, math.dist(prev[3:6], current[3:6]) / 2))
            changes = dict(eyeMeters=math.dist(prev[:3], current[:3]), directionDegrees=math.degrees(angle),
                           fovDegrees=abs(math.degrees(2 * (math.atan(prev[6])-math.atan(current[6])))),
                           focusMeters=abs(prev[7]-current[7]))
            for key, value in changes.items():
                if value > peaks.get(key, {}).get("delta", 0):
                    peaks[key] = dict(frame=i+first, localFrame=i, delta=value)
        prev = current
    return dict(samples=len(rows), largestSteps=peaks,
                sha256=hashlib.sha256(json.dumps(rows).encode()).hexdigest())


def encode(folder, size, first, stop, fps, shots, sound, preview, units=(), *, style=None, overlay=False):
    width, height = size
    sp.run(BUILD, cwd=folder, check=True)
    cmd = ["./render", str(width), str(height), str(fps), str(first), str(stop), "1" if preview else "4"]
    motion = folder / ("review.mp4" if preview and overlay else "motion.mp4")
    files = [motion]
    keys = sorted({s["start"] for s in shots} | {u["start"] for u in units})
    cut_times = ",".join(f"{f/fps:.9f}" for f in keys)
    common = ["-map_metadata", "-1", "-c:v", "libx264", "-threads", "4", "-preset",
              "veryfast" if preview else "fast", "-g", str(fps), "-forced-idr", "1", "-force_key_frames", cut_times,
              "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
              "-movflags", "+faststart"]
    ff = ["ffmpeg", "-n", "-nostdin", "-v", "error", "-xerror", "-f", "rawvideo", "-pix_fmt", "rgba",
          "-s", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0"]
    scale = "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p"
    ff += ["-vf", scale, *common, "-an", "-crf", "20" if preview else "17"]

    def render(path, log_name, review):
        env = os.environ.copy()
        env["PREVIS_CAMERA_TRACE"] = "1"
        if review:
            env.pop("MOTION_ONLY", None)
        else:
            env["MOTION_ONLY"] = "1"
        if style is not None:
            require(style in STYLES, "仅支持 L1 或 L2")
            env["PREVIS_STYLE"] = style
        with (folder / log_name).open("xb") as log, sp.Popen(
                cmd, cwd=folder, stdout=sp.PIPE, stderr=log, env=env) as gpu:
            try:
                sp.run([*ff, path], stdin=gpu.stdout, check=True)
            finally:
                gpu.stdout.close()
            require(gpu.wait() == 0, f"Metal 渲染失败，查看 {folder / log_name}")
        return camera_evidence(folder / log_name, first, stop, shots)

    camera = render(motion, "render.log", preview and overlay)
    picture = motion
    if overlay and not preview:
        # A custom review pass may paint screen text, never change the camera/clock.
        picture = folder / "review.mp4"
        second = render(picture, "review.log", True)
        require(camera == second, "审片与运动参考的机位轨迹不一致")
        if not sound:
            files.append(picture)
    if sound:
        # Ordinary review copies reuse the exact video stream, with no second render.
        files.append(folder / "sound.mp4")
        audio = ["-c:a", "copy"] if sound[1] == "aac" else ["-c:a", "aac", "-b:a", "192k"]
        sp.run(["ffmpeg", "-n", "-nostdin", "-v", "error", "-xerror", "-i", picture, "-i", sound[0],
                "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "-1", "-c:v", "copy",
                *audio, "-movflags", "+faststart", files[-1]], check=True)
        if picture != motion:
            picture.unlink()  # Unpublished intermediate created in this take.
    return files, camera


def check_clip(root, movie, frames, fps, audio, preview):
    streams = probe(movie)
    require([s["codec_type"] for s in streams] == (["video", "audio"] if audio else ["video"]),
            "音视频轨道不匹配")
    video = streams[0]
    require(int(video["nb_frames"]) == frames and Fraction(video["avg_frame_rate"]) == fps
            and video["pix_fmt"] == "yuv420p" and video["codec_name"] == "h264", "输出帧数或编码错误")
    if audio:
        require(abs(float(streams[1]["duration"]) * fps - frames) <= 1, "输出音轨时长错误")
    sp.run(["ffmpeg", "-v", "error", "-xerror", "-i", movie, "-map", "0", "-f", "null", "-"], check=True)
    gate = [sys.executable, GATE, "media", "--project-dir", root, "--file", movie.relative_to(root)]
    result = json.loads(sp.check_output(gate + ([] if preview else ["--final"])))
    require(result["status"] == "PASS", "画幅校验失败")
    return result["dimensions"]


def frame_hashes(movie):
    raw = sp.check_output(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", movie, "-map",
                           "0:v:0", "-fps_mode", "passthrough", "-f", "framemd5", "-"])
    return [row.rsplit(b",", 1)[1].strip() for row in raw.splitlines() if row and not row.startswith(b"#")]


def split_units(root, folder, master, paths, plan, size):
    fps = plan["fps"]
    hashes = frame_hashes(master)
    require(len(hashes) == plan["frames"], "总览解码帧数不一致")
    files, records = [], []
    require(len(plan["units"]) == len(paths), "单元与目标路径数不一致")
    for i, (unit, target) in enumerate(zip(plan["units"], paths)):
        start, count = unit["start"], unit["frames"]
        clip = folder / f"unit-{i}.mp4"
        sp.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n", "-ss", f"{start/fps:.9f}",
                "-i", master, "-map", "0:v:0", "-an", "-frames:v", str(count), "-c:v", "copy",
                "-movflags", "+faststart", clip], check=True)
        dims = check_clip(root, clip, count, fps, False, False)
        require((dims["width"], dims["height"]) == size and float(probe(clip)[0]["start_time"]) == 0,
                f"{unit['id']} 起点或尺寸不匹配")
        require(frame_hashes(clip) == hashes[start:start+count], f"{unit['id']} 解码帧与总览不符")
        cues = [dict(c, localFrame=c["frame"]-start) for c in plan.get("cues", [])
                if start <= c["frame"] < start+count]
        files.append(clip)
        records.append(dict(id=unit["id"], start=start, frames=count, cues=cues,
                            path=str(target.relative_to(root)), sha256=sha(clip), decodedMatch=True))
    return files, records


def player(folder, config, movie, sources):
    shots, frames = config["shots"], config["frames"]
    cuts = [s["start"] for s in shots] + [frames]
    thumbs = [(start + end - 1) // 2 for start, end in zip(cuts, cuts[1:])]
    select = "+".join(f"eq(n,{n})" for n in thumbs)
    side = min(384, 60000 // len(shots)) // 2 * 2
    filt = f"select='{select}',scale={side}:-2,tile={len(shots)}x1"
    sp.run(["ffmpeg", "-v", "error", "-n", "-i", movie, "-vf", filt, "-frames:v", "1",
            "-q:v", "2", folder / "shots.jpg"], check=True)
    config = dict(config, strip="shots.jpg", sources=[
        dict(label=label, src=quote(os.path.relpath(path, folder)), download=download)
        for label, path, download in sources])
    template = (folder / "player.html").read_text(encoding="utf-8")
    require(template.count("__PREVIS_CONFIG__") == 1, "播放器缺少配置入口")
    embedded = json.dumps(config, ensure_ascii=False).replace("<", r"\u003c")
    (folder / "index.html").write_text(template.replace("__PREVIS_CONFIG__", embedded), encoding="utf-8")


def run(args):
    root = project_root(args.project)
    lock = FORMAT["load_lock"](root)
    size = (lock["timelineWidth"], lock["timelineHeight"])
    require(all(n % 2 == 0 for n in size), "H.264 4:2:0 要求画幅锁宽高为偶数")
    run_dir = inside(root, Path("生产记录/metal-previs") / name(args.scope) / name(args.run))
    src = inside(run_dir, "source")
    if args.action == "init":
        template = inside(root, args.base) if args.base else SKILL / "assets/metal"
        require(not run_dir.exists(), "本次 run 已存在，请使用新版本")
        snapshot(template, src)
        print(src)
        return
    preview = args.action == "preview"
    plan = timeline(inside(src, "timeline.json"), args.units)
    style = select_style(src, plan, getattr(args, "style", None))
    labels = review_labels(plan)
    renderer = inside(src, "render.mm").read_text(encoding="utf-8")
    if labels:
        require('#include "review.h"' in renderer and 'review.draw(' in renderer
                and all(inside(src, f).is_file() for f in ("review.h", "lettering.h")),
                "旧工程尚未接入 review.h，请先在新作业接入审片角标")
    cue_notes = cue_diagnostics(src, plan)
    if args.action == "check":
        print(json.dumps(dict(size=size, style=style, fps=plan["fps"], frames=plan["frames"],
                              seconds=plan["frames"]/plan["fps"], shots=len(plan["shots"]),
                              cues=plan.get("cues", []), units=plan.get("units", []),
                              reviewLabels=labels, cuesWithoutDirectUse=cue_notes,
                              reviewFrames=review_frames(plan)), ensure_ascii=False, indent=2))
        return
    overlay = args.review_overlay or bool(labels and not preview)
    if overlay and not labels:
        require('getenv("MOTION_ONLY")' in renderer and '#include "review.h"' not in renderer,
                "请先填写 reviewLabels，或使用已实现 MOTION_ONLY 开关的旧渲染器")
    internal = preview or args.internal
    first, stop, shots = window(plan, args.span if preview else None)
    folder = run_dir / name(args.take)
    paths = []
    units = plan["units"] if args.units else []
    targets = []
    audio = compare = None
    if preview:
        fraction = math.gcd(*size)
        scale = min(fraction, max(2, 768 // (max(size) // fraction))) // 2 * 2
        size = tuple(n // fraction * scale for n in size)
    else:
        require(re.fullmatch(r"v\d{2}", args.version), "版本号应为 vNN")
        stem = name(args.stem)
        audio = input_track(root, args.audio, "audio", plan, size)
        compare = input_track(root, args.compare, "video", plan, size)
        dest = folder if internal else inside(root, "library/视频/参考")
        paths = [dest / f"{stem}-MOTION-{args.version}.mp4"]
        if audio or overlay:
            suffix = "-REVIEW" if overlay else ""
            paths.append(dest / f"{stem}{suffix}-{args.version}.mp4")
        for unit in units:
            prefix = unit.get("stem", stem + "-" + unit["id"])
            targets.append(dest / f"{prefix}-MOTION-{args.version}.mp4")
        all_paths = paths + targets
        require(len({unicodedata.normalize("NFC", p.name).casefold() for p in all_paths}) == len(all_paths),
                "单元或总览文件名重复，请分别指定 stem")
        require(not any(p.exists() or p.is_symlink() for p in all_paths), "目标视频已存在，请另选版本")
    captured = snapshot(src, folder)
    (folder / "timeline.h").write_text(schedule(plan), encoding="utf-8")
    files, camera = encode(folder, size, first, stop, plan["fps"], shots, audio, preview, units,
                           style=style, overlay=overlay)
    cues = [dict(c, localFrame=c["frame"]-first) for c in plan.get("cues", [])
            if first <= c["frame"] < stop]
    config = dict(title=plan["title"], style=style, width=size[0], height=size[1], fps=plan["fps"],
                  frames=stop - first, shots=shots, cues=cues)
    records, sources = [], []
    for i, movie in enumerate(files):
        has_audio = i == 1 and bool(audio)
        dims = check_clip(root, movie, config["frames"], plan["fps"], has_audio, preview)
        require((dims["width"], dims["height"]) == size, "实测像素与渲染尺寸不符")
        path = movie if preview else paths[i]
        is_review = i == 1 or (preview and overlay)
        role = "review" if is_review else ("preview" if preview else "motion")
        records.append(dict(path=str(path.relative_to(root)), sha256=sha(movie), audio=has_audio,
                            purpose=role, reviewOverlay=is_review and overlay))
        label = "预览" if preview else "无声参考"
        if is_review:
            label = "带声审片" if has_audio else "无声审片"
        sources.insert(0, (label, path, True))
    if compare:
        sources.append(("原版对照", compare[0], False))
    parts, unit_records = split_units(root, folder, files[0], targets, plan, size) if units else ([], [])
    if unit_records:
        config["unitDownloads"] = [dict(label=u["id"], src=quote(os.path.relpath(path, folder)))
                                   for u, path in zip(unit_records, targets)]
    player(folder, config, files[0], sources)
    if not preview:
        dest.mkdir(parents=True, exist_ok=True)
        require(len(files + parts) == len(paths + targets) == len(records + unit_records), "输出清单不完整")
        for movie, target, record in zip(files + parts, paths + targets, records + unit_records):
            # Publish only fully checked files. Exclusive create never replaces an earlier take.
            with movie.open("rb") as inp, target.open("xb") as out:
                shutil.copyfileobj(inp, out)
            require(sha(target) == record["sha256"], "发布副本校验失败")
            movie.unlink()  # Only the just-generated staging file inside this new take.
    points = {f-first for f in review_frames(plan) if first <= f < stop}
    if camera:
        for peak in camera["largestSteps"].values():
            points.update([peak["localFrame"]-1, peak["localFrame"]])
    report = dict(config, scope=args.scope, first=first, stop=stop, outputs=records,
                  units=unit_records, reviewFrames=sorted(points | {0, stop-first-1}),
                  cameraTrace=camera, cuesWithoutDirectUse=cue_notes, reviewLabels=labels,
                  materialType="record.production" if internal else "media.reference",
                  checks=dict(decode="PASS", format="PASS", continuousViewing="PENDING",
                              listening="PENDING" if audio else "N/A", downstream="NOT_TESTED"),
                  status="INTERNAL", playback="PENDING", humanReview="PENDING",
                  sourceHashes={f: sha(folder / f) for f in (*captured, "timeline.h")},
                  inputs={str(s[0].relative_to(root)): sha(s[0]) for s in (audio, compare) if s})
    write_json(folder / "report.json", report)
    print(folder / "index.html", *(root / r["path"] for r in records + unit_records), sep="\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for action in ("init", "check", "preview", "export"):
        p = commands.add_parser(action)
        for field in ("project", "scope", "run"):
            p.add_argument("--" + field, required=True)
        if action == "init":
            p.add_argument("--base", help="同一项目中上一版 source 或已核对的 take 相对目录")
            continue
        p.add_argument("--style", choices=STYLES, help="双档工程使用 L1 纯球柱或 L2 人物动作，默认读时间线")
        if action in ("check", "export"):
            p.add_argument("--units", action="store_true", help="校验单元约定，导出时同时拆出无声分段")
        else:
            p.set_defaults(units=False)
        if action == "check":
            continue
        p.add_argument("--take", required=True, help="新的编译和复核子目录")
        p.add_argument("--review-overlay", action="store_true",
                       help="预览审片角标，或导出旧工程自定义的 MOTION_ONLY 两版画面")
        if action == "preview":
            p.add_argument("--range", dest="span", help="起帧:终帧，含起点不含终点")
        else:
            p.add_argument("--stem", required=True, help="含稳定主体和用途的文件名前缀")
            p.add_argument("--internal", action="store_true", help="完整分辨率，仅输出到本次 take，不写素材库")
            p.add_argument("--version", required=True)
            p.add_argument("--audio", help="项目内等长对拍音频或带声视频")
            p.add_argument("--compare", help="项目内同时间线的原版 MP4")
    run(cli.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, sp.CalledProcessError) as exc:
        sys.exit(f"预演中止 · {exc}")
