"""End-to-end standalone Metal sample. Uses a new temporary repository with no real assets."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]


def decoded_frames(path, frames, fps, audio=False):
    """Check presentation length and independently hash each decoded image in playback order."""
    streams = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", path]))["streams"]
    assert [s["codec_type"] for s in streams] == (["video", "audio"] if audio else ["video"]), path
    video = streams[0]
    assert (video["width"], video["height"]) == (1280, 720)
    assert Fraction(video["avg_frame_rate"]) == fps and int(video["start_pts"]) == 0, path
    assert int(video["duration_ts"]) * Fraction(video["time_base"]) == Fraction(frames, fps), path
    output = subprocess.check_output([
        "ffmpeg", "-v", "error", "-xerror", "-i", path, "-map", "0:v:0",
        "-fps_mode", "passthrough", "-f", "framehash", "-hash", "sha256", "-"
    ], text=True)
    hashes = [line.rsplit(",", 1)[1].strip() for line in output.splitlines() if not line.startswith("#")]
    assert len(hashes) == frames, (path, len(hashes), frames)
    return hashes


def trial(output):
    output.mkdir(parents=True, exist_ok=False)
    dest = output / ".agents/skills/metal-previs"
    shutil.copytree(SKILL / "assets/metal", dest / "assets/metal")
    (dest / "scripts").mkdir()
    tool = dest / "scripts/metal_previs.py"
    shutil.copyfile(SKILL / "scripts/metal_previs.py", tool)
    (output / "scripts").mkdir()
    for module in ("video-format-gate.py", "dialogue_gate.py"):
        shutil.copyfile(REPO / "scripts" / module, output / "scripts" / module)
    (output / ".env.local").write_text("MATERIAL_CENTER_WORKSPACE='lab data'\n")
    root = output / "lab data/test-stage"
    root.mkdir(parents=True)
    (root / "project.json").write_text('{"schemaVersion": 1, "name": "Test stage"}')
    lock = dict(locked=True, orientation="landscape", aspectRatio="16:9", timelineWidth=1280,
                timelineHeight=720, canvasIds=[], authority="Isolated synthetic test")
    (root / "PRODUCTION_RULES.md").write_text("<!-- VIDEO_FORMAT_LOCK -->\n" +
        chr(96)*3 + "json\n" + json.dumps(lock) + "\n" + chr(96)*3)

    def run(verb, *args, fail=False, expected="已存在"):
        cmd = [sys.executable, tool, verb, "--project", "test-stage", "--scope", "TEST",
               "--run", "stage-v01", *args]
        result = subprocess.run(cmd, check=not fail, stdout=subprocess.PIPE if verb == "check" else None,
                                stderr=subprocess.PIPE if fail else None)
        if fail:
            error = result.stderr.decode()
            assert result.returncode and error and "Traceback" not in error, (cmd, error)
            assert expected in error, (cmd, error)
        elif verb == "check":
            return json.loads(result.stdout)

    def audio_hash(path):
        return subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a",
                                        "-c:a", "copy", "-f", "hash", "-"])

    def link_check(folder):
        html = (folder / "index.html").read_text()
        data = json.loads(re.search(r'id="config" type="application/json">(.*?)</script>', html)[1])
        links = data["sources"] + data.get("unitDownloads", [])
        for url in [data["strip"], *(s["src"] for s in links)]:
            path = (folder / unquote(url)).resolve(strict=True)
            assert path.is_relative_to(root) and path.stat().st_size > 0
        return data

    run("init")
    run("init", fail=True)
    base = root / "生产记录/metal-previs/TEST/stage-v01"
    timeline = base / "source/timeline.json"
    plan = json.loads(timeline.read_text())
    # A pre-units project still supports check, preview and full export.
    plan.pop("units", None)
    timeline.write_text(json.dumps({k:v for k,v in plan.items() if k != "cues"}))
    assert run("check")["style"] == "L1"
    timeline.write_text(json.dumps(dict(plan, style="L2")))
    assert run("check")["style"] == "L2"
    assert run("check", "--style", "L1")["style"] == "L1"
    timeline.write_text(json.dumps(dict(plan, style="other")))
    run("check", fail=True, expected="预演中止")
    timeline.write_text(json.dumps(plan))
    run("check", "--units", fail=True, expected="预演中止")
    mark = plan["cues"][0]
    for invalid in [[mark, mark], [dict(mark, frame=plan["frames"])], [dict(mark, id="bad-name")],
                    list(reversed(plan["cues"]))]:
        timeline.write_text(json.dumps(dict(plan, cues=invalid)))
        run("check", fail=True, expected="预演中止")
    timeline.write_text(json.dumps(plan))
    start = plan["shots"][1]["start"]
    span = f"{start-3}:{start+6}"
    run("preview", "--take", "slice", "--range", span)
    data = link_check(base / "slice")
    assert data["style"] == "L1"
    assert data["frames"] == 9 and [s["start"] for s in data["shots"]] == [0, 3]
    run("preview", "--take", "slice-figure", "--range", span, "--style", "L2")
    figure = link_check(base / "slice-figure")
    assert figure["style"] == "L2" and figure["shots"] == data["shots"]
    assert (base / "slice-figure/motion.mp4").read_bytes() != (base / "slice/motion.mp4").read_bytes()
    # A silent AAC track verifies packet preservation without using a real soundtrack.
    seconds = str(plan["frames"] / plan["fps"])
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", seconds, "-c:a", "aac", root / "test.m4a"], check=True)
    args = ("--take", "render-v01", "--stem", "TEST-METAL", "--version", "v01", "--audio", "test.m4a")
    run("export", *args)
    folder = base / "render-v01"
    report = json.loads((folder / "report.json").read_text())
    data = link_check(folder)
    assert data["frames"] == plan["frames"] and len(data["sources"]) == 2
    assert report["playback"] == "PENDING" and report["style"] == "L1"
    run("export", *args, fail=True)
    legacy = {}
    for item in report["outputs"]:
        path = root / item["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        if item["audio"]:
            assert audio_hash(path) == audio_hash(root / "test.m4a")
        legacy[item["audio"]] = decoded_frames(path, plan["frames"], plan["fps"], item["audio"])
    assert len(report["outputs"]) == 2 and not report.get("units")
    assert legacy[False] == legacy[True]

    # This split lies inside a shot, between whole seconds, away from the original forced keys.
    split = start + 8
    assert split % plan["fps"] and split not in {shot["start"] for shot in plan["shots"]}
    first = dict(id="U01", start=0, frames=split, stem="TEST-U01-3D")
    second = dict(id="U02", start=split, frames=plan["frames"] - split)
    export = ("--stem", "TEST-FULL", "--version", "v01", "--units", "--audio", "test.m4a")
    refs = root / "library/视频/参考"

    def published():
        return {file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                for file in refs.iterdir() if file.is_file()}

    def set_units(*units):
        # Preserve all other template fields, especially cues referenced by scene.h.
        timeline.write_text(json.dumps(dict(plan, units=units), ensure_ascii=False))

    before = published()
    for label, invalid in (
        ("short", dict(second, frames=second["frames"] - 1)),
        ("gap", dict(second, start=split + 1, frames=second["frames"] - 1)),
        ("overlap", dict(second, start=split - 1, frames=second["frames"] + 1)),
    ):
        set_units(first, invalid)
        run("check", "--units", fail=True, expected="预演中止")
        run("export", "--take", label, *export, fail=True, expected="预演中止")
        assert published() == before, label

    # A collision on the last unit must not publish even the first unit or either full file.
    for label, conflict in (("duplicate", first["stem"]), ("existing", "TEST-METAL")):
        set_units(first, dict(second, stem=conflict))
        run("export", "--take", label, *export, fail=True, expected="预演中止")
        assert published() == before, label

    set_units(first, second)
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-i", root / "test.m4a", "-t", "0.5",
                    "-c:a", "copy", root / "short.m4a"], check=True)
    run("export", "--take", "short-audio", *export[:-1], "short.m4a", fail=True, expected="时长")
    assert published() == before
    initial_tree = set(root.rglob("*"))
    run("check", "--units")
    assert set(root.rglob("*")) == initial_tree and published() == before
    run("export", "--take", "with-units", "--style", "L2", *export)
    folder = base / "with-units"
    config = link_check(folder)
    assert [u["label"] for u in config["unitDownloads"]] == ["U01", "U02"]
    assert len(config["sources"]) == 2 and config["shots"] == plan["shots"]
    report = json.loads((folder / "report.json").read_text())
    assert report["style"] == "L2"
    assert len(report["outputs"]) == 2 and len(report["units"]) == 2
    assert {split-1,split,split+1}.issubset(report["reviewFrames"])
    assert [c for u in report["units"] for c in u["cues"]] == [
        dict(c, localFrame=c["frame"] if c["frame"] < split else c["frame"]-split) for c in plan["cues"]]
    full = {}
    for item in report["outputs"]:
        path = root / item["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        full[item["audio"]] = decoded_frames(path, plan["frames"], plan["fps"], item["audio"])
        if item["audio"]:
            assert audio_hash(path) == audio_hash(root / "test.m4a")
    assert full[True] == full[False]
    joined = []
    for unit, expected, filename in zip(report["units"], (first, second),
                                        ("TEST-U01-3D-MOTION-v01.mp4", "TEST-FULL-U02-MOTION-v01.mp4")):
        assert all(unit[key] == expected[key] for key in ("id", "start", "frames"))
        path = refs / filename
        assert unit["path"] == str(path.relative_to(root))
        assert unit["decodedMatch"] is True and unit["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        joined.extend(decoded_frames(path, expected["frames"], plan["fps"]))
    assert joined == full[False]
    assert legacy[False] != full[False]

    def camera_track(take):
        return [line.split("camera ", 1)[1] for line in (base / take / "render.log").read_text().splitlines()
                if "camera " in line]

    original = camera_track("render-v01")
    assert original and original == camera_track("with-units")
    assert published().keys() - before.keys() == {
        "TEST-FULL-MOTION-v01.mp4", "TEST-FULL-v01.mp4",
        "TEST-U01-3D-MOTION-v01.mp4", "TEST-FULL-U02-MOTION-v01.mp4"}
    print("Both styles, matching cameras, partial cut, both streams, AAC copy, player links, unit frame identity and no overwrite OK")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    trial(cli.parse_args().output.resolve())
