"""Publishing and input protection tested through the public entry point."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from media import ffmpeg


class ReviewSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.video = self.root / "sample.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x90:r=12:d=1", self.video)

    def cli(self, *args, success=False):
        run = subprocess.run([sys.executable, "-B", Path(__file__).resolve().with_name("cli.py"),
                              *args, "--out", self.root], capture_output=True, text=True)
        self.assertEqual(run.returncode == 0, success, run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        self.assertFalse(list(self.root.glob(".review-*")))
        return run.stderr

    def test_conflicting_report_prevents_partial_outputs(self):
        for command, filename, video, inputs in [
            ("window", "report.json", "window-review.mp4", [self.video, self.video]),
            ("roughcut", "manifest.json", "roughcut.mp4", [self.video]),
        ]:
            with self.subTest(command=command):
                existing = self.root / filename
                existing.write_bytes(b"unchanged")
                self.assertIn("--overwrite", self.cli(command, *inputs))
                self.assertEqual(existing.read_bytes(), b"unchanged")
                self.assertFalse((self.root / video).exists())
                self.cli(command, *inputs, "--overwrite", success=True)
                self.assertEqual(len(json.loads(existing.read_text())["clips"]), len(inputs))
                self.assertTrue((self.root / video).is_file())

    def test_even_overwrite_protects_inputs_and_link_targets(self):
        manifest = self.root / "manifest.json"
        data = json.dumps([{"path": self.video.name}])
        manifest.write_text(data)
        self.assertIn("输入文件", self.cli("roughcut", "--manifest", manifest, "--overwrite"))
        self.assertEqual(manifest.read_text(), data)
        self.assertFalse((self.root / "roughcut.mp4").exists())
        original = self.video.read_bytes()
        (self.root / "roughcut.mp4").symlink_to(self.video)
        self.assertIn("符号链接", self.cli("roughcut", self.video, "--overwrite"))
        self.assertEqual(self.video.read_bytes(), original)

    def test_malformed_ranges_and_nonlocal_inputs(self):
        for value in ["nan:1", "head=-1", "tail=0", "0.5:0.2"]:
            self.cli("window", self.video, self.video, "--range", value, "--range", ":")
        self.cli("roughcut", "https://invalid.example/file.mp4")
        self.assertEqual(list(self.root.iterdir()), [self.video])


if __name__ == "__main__":
    unittest.main()
