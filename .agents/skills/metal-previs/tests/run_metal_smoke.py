"""End-to-end standalone Metal sample. Uses a new temporary repository with no real assets."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]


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

    def run(verb, *args, fail=False):
        cmd = [sys.executable, tool, verb, "--project", "test-stage", "--scope", "TEST",
               "--run", "stage-v01", *args]
        result = subprocess.run(cmd, check=not fail, stderr=subprocess.PIPE if fail else None)
        if fail:
            assert result.returncode and "已存在" in result.stderr.decode()

    def audio_hash(path):
        return subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a",
                                        "-c:a", "copy", "-f", "hash", "-"])

    def link_check(folder):
        html = (folder / "index.html").read_text()
        data = json.loads(re.search(r'id="config" type="application/json">(.*?)</script>', html)[1])
        for url in [data["strip"], *(s["src"] for s in data["sources"])]:
            path = (folder / unquote(url)).resolve(strict=True)
            assert path.is_relative_to(root) and path.stat().st_size > 0
        return data

    run("init")
    run("init", fail=True)
    base = root / "生产记录/metal-previs/TEST/stage-v01"
    plan = json.loads((base / "source/timeline.json").read_text())
    start = plan["shots"][1]["start"]
    span = f"{start-3}:{start+6}"
    run("preview", "--take", "slice", "--range", span)
    data = link_check(base / "slice")
    assert data["frames"] == 9 and [s["start"] for s in data["shots"]] == [0, 3]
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
    assert report["playback"] == "PENDING"
    run("export", *args, fail=True)
    for item in report["outputs"]:
        path = root / item["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
        if item["audio"]:
            assert audio_hash(path) == audio_hash(root / "test.m4a")
    print("Metal sample, partial cut, both streams, AAC copy, player links and no overwrite OK")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    trial(cli.parse_args().output.resolve())
