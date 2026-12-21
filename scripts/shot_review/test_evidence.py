"""Synthetic action peaks, VFR timecodes, and optional OCR."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import evidence
from media import ffmpeg, probe


class ActionTests(unittest.TestCase):
    def test_cut_and_flash_lose_to_sustained_motion(self):
        times = [i / 10 for i in range(30)]
        for spike in ([255], [200, 200]):
            changes = [0] * (len(times) - 1)
            changes[4:4 + len(spike)] = spike
            quiet, _ = evidence.plan(times, changes)
            self.assertEqual(quiet[0]["score"], 0)
            changes[17:23] = [10] * 6
            groups, frames = evidence.plan(times, changes)
            self.assertEqual(groups[0]["peak"], 2)
            self.assertEqual(groups[0]["score"], 10)
            self.assertEqual(frames[0]["seconds"], times[0])
            self.assertEqual(frames[-1]["seconds"], times[-1])

    def test_long_static_coverage_includes_both_ends(self):
        groups, frames = evidence.plan(list(range(2400)), [0] * 2399)
        self.assertEqual(len(groups), 60)
        self.assertTrue(all(g["before"] < g["peak"] < g["after"] for g in groups))
        times = [f["seconds"] for f in frames]
        self.assertEqual((times[0], times[-1]), (0, 2399))
        self.assertTrue(all(0 < b - a < 16 for a, b in zip(times, times[1:])))

    def test_subtitle_dedup_and_unavailable_vision(self):
        frames = [dict(seconds=i, file="unused.jpg") for i in range(3)]
        self.assertEqual(evidence.deduplicate(frames, ["画面１。", "画面 1", "第二句"]),
                         [dict(seconds=0, text="画面１。"), dict(seconds=2, text="第二句")])
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(evidence.recognize(Path(), frames), ("unavailable", []))
        with patch.object(sys, "platform", "darwin"), patch("subprocess.run", side_effect=PermissionError):
            self.assertEqual(evidence.recognize(Path(), frames), ("unavailable", []))


class EvidenceCommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "变帧率.mp4"
        self.out = self.root / "evidence"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=120x200:rate=12:duration=2",
               "-vf", "select='not(eq(mod(n,4),1))'", "-fps_mode", "vfr", self.video)

    def run_cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "-B", Path(__file__).with_name("cli.py"), "evidence",
                                 self.video, "--out", self.out, *args], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        if success:
            return json.loads((self.out / "evidence.json").read_text(encoding="utf-8"))

    def test_range_has_source_pts_and_complete_jpegs(self):
        report = self.run_cli("--start", "0.13", "--end", "1.9", "--ocr")
        self.assertIn(report["ocrStatus"], ("ok", "unavailable"))
        if sys.platform != "darwin":
            self.assertEqual(report["ocrStatus"], "unavailable")
        frames = report["frames"]
        self.assertTrue({"before", "peak", "after"}.issubset(f["role"] for f in frames))
        times = [f["seconds"] for f in frames]
        self.assertEqual(times, sorted(set(times)))
        self.assertEqual(times[0], 0.166667)
        for t in times:
            self.assertTrue(0.13 <= t < 1.9)
            self.assertAlmostEqual(t, round(t * 12) / 12, places=6)
            self.assertNotEqual(round(t * 12) % 4, 1)
        for name in ["contact-sheet.jpg", *(f["file"] for f in frames)]:
            ffmpeg("-xerror", "-i", self.out / name, "-f", "null", "-")

    def test_end_tolerance_only_clamps_small_overruns(self):
        duration = float(probe(self.video)["streams"][0]["duration"])
        self.run_cli("--end", str(duration + .2), success=False)
        self.run_cli("--start", str(duration), "--end", str(duration + .02), success=False)
        report = self.run_cli("--end", str(duration + .02))
        self.assertEqual(report["end"], duration)

    def test_recording_without_header_duration(self):
        source = self.root / "recording.mkv"
        ffmpeg("-i", self.video, "-c:v", "copy", "-live", "1", source)
        self.video = source
        report = self.run_cli()
        self.assertGreater(report["frames"][-1]["seconds"], 1.7)

    def test_invalid_range_and_existing_frame_never_partially_publish(self):
        self.run_cli("--start", "1", "--end", "0.8", success=False)
        self.out.mkdir(exist_ok=True)
        first = self.out / "frame-0001.jpg"
        first.write_bytes(b"existing")
        self.run_cli(success=False)
        self.assertEqual(first.read_bytes(), b"existing")
        self.assertEqual(list(self.out.iterdir()), [first])
        report = self.run_cli("--end", "0.05", "--overwrite")
        self.assertEqual(report["ocrStatus"], "disabled")
        self.assertEqual(len(report["frames"]), 1)
        self.assertTrue(first.read_bytes().startswith(b"\xff\xd8"))


if __name__ == "__main__":
    unittest.main()
