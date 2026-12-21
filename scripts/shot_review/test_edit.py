"""End-to-end review copies using disposable, mixed-format test patterns."""
from array import array
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from badge import timecode
from media import ffmpeg, probe

CLI = Path(__file__).resolve().with_name("cli.py")


class ReviewEdits(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "review"
        self.red = self.root / "片尾 甲.mp4"
        self.blue = self.root / "B.mp4"
        ffmpeg("-f", "lavfi", "-i", "color=red:s=320x180:r=24:d=1.5",
               "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=44100:duration=1.5",
               "-c:v", "libx264", "-c:a", "aac", self.red)
        ffmpeg("-f", "lavfi", "-i", "color=blue:s=180x320:r=30:d=1",
               "-c:v", "libx264", self.blue)

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-B", CLI, *args, "--out", self.out],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stderr

    def test_window_cut_rows_timecode_and_geometry(self):
        self.cli("window", self.red, self.blue, self.red,
                 "--range", "tail=0.5", "--range", "0.2:0.7", "--range", "head=0.5")
        report = json.loads((self.out / "report.json").read_text())
        self.assertEqual([(c["trimStart"], c["trimEnd"]) for c in report["clips"]],
                         [(1, 1.5), (.2, .7), (0, .5)])
        self.assertEqual(report["clips"][1]["source"]["fps"], "30")
        self.assertEqual(report["clips"][0]["source"]["sampleRate"], "44100")
        self.assertEqual([c["time"] for c in report["cuts"]], [.5, 1])
        for cut in report["cuts"]:
            times = cut["frameTimes"]
            self.assertEqual(len(times), 6)
            self.assertAlmostEqual(times[2], cut["time"] - 1 / 24)
            self.assertEqual(times[3], cut["time"])
        contact = self.out / "cut-contact-sheet.jpg"
        sheet = probe(contact)["streams"][0]
        self.assertEqual((sheet["width"], sheet["height"]), (1930, 362))
        colors = ffmpeg("-i", contact, "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1")
        cells = [((y * sheet["width"]) + 160 + 322 * x) * 3 for y in (90, 272) for x in range(6)]
        self.assertEqual("".join("R" if colors[i] > 200 else "B" for i in cells), "RRRBBBBBBRRR")
        video = self.out / "window-review.mp4"
        stream = probe(video)["streams"][0]
        self.assertEqual((stream["width"], stream["height"]), (320, 180))
        self.assertEqual(Fraction(stream["avg_frame_rate"]), 24)
        self.assertEqual(int(stream["nb_frames"]), 36)
        # Decode all frames. The static red segment has a changing upper-left
        # timecode, while the portrait shot has black pillars and a blue centre.
        rgb = ffmpeg("-i", video, "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1")
        size = 320 * 180 * 3
        self.assertEqual(len(rgb), size * 36)
        self.assertGreater(sum(abs(rgb[i] - rgb[i + 8 * size]) > 70 for i in range(320 * 24 * 3)), 30)
        mid = 18 * size + 320 * 90 * 3
        self.assertLess(max(rgb[mid:mid + 3]), 16)
        self.assertGreater(rgb[mid + 160 * 3 + 2], 220)
        self.assertEqual(timecode(61.25), "00:01:01.250")

    def test_transport_stream_tail_with_one_keyframe(self):
        capture = self.root / "capture.ts"
        ffmpeg("-i", self.red, "-c", "copy", capture)
        self.cli("window", capture, self.blue, "--range", "tail=0.5", "--range", "head=0.5")
        report = json.loads((self.out / "report.json").read_text())
        self.assertEqual(report["clips"][0]["source"]["container"], "mpegts")
        self.assertAlmostEqual(report["output"]["duration"], 1)

    def test_window_named_ranges_in_manifest(self):
        manifest = self.root / "ranges.json"
        manifest.write_text(json.dumps([
            dict(unitId="前段", path=self.red.name, start=.5, end=1),
            dict(unitId="本段", path=self.blue.name, end=.5),
        ]))
        self.cli("window", "--manifest", manifest)
        report = json.loads((self.out / "report.json").read_text())
        self.assertEqual(report["clips"][0]["unitId"], "前段")
        self.assertEqual(report["clips"][0]["trimStart"], .5)
        self.assertEqual(report["output"]["duration"], 1)

    def test_roughcut_manifest_reusable_and_audio_preserved(self):
        manifest = self.root / "selection.json"
        manifest.write_text(json.dumps({"clips": [
            dict(unitId="U01", version="v1", path=self.red.name, trimStart=.25, trimEnd=1),
            dict(unitId="U02", version="v2", path=self.blue.name, trimStart=0, trimEnd=.5),
        ]}))
        self.cli("roughcut", "--manifest", manifest)
        copy = self.out / "manifest.json"
        data = json.loads(copy.read_text())
        self.assertEqual([row["version"] for row in data["clips"]], ["v1", "v2"])
        self.assertEqual([row["timelineEnd"] for row in data["clips"]], [.75, 1.25])
        self.assertEqual(data["output"]["audioCodec"], "aac")
        video = self.out / "roughcut.mp4"
        self.assertAlmostEqual(float(probe(video)["format"]["duration"]), 1.25, delta=.03)
        sound = array("h", ffmpeg("-i", video, "-ac", "1", "-ar", "48000", "-f", "s16le", "pipe:1"))
        self.assertGreater(max(sound[4800:24000]), 1000)
        self.assertLess(max(map(abs, sound[42000:54000])), 32)
        # Reuse output as a new input from a different working directory.
        self.out = self.root / "next"
        self.cli("roughcut", "--manifest", copy)
        self.assertTrue((self.out / "roughcut.mp4").is_file())

    def test_end_tolerance_only_clamps_small_overruns(self):
        manifest = self.root / "ranges.json"
        for command, report in (("window", "report.json"), ("roughcut", "manifest.json")):
            with self.subTest(command=command):
                for start, end, valid in ((0, 1.2, False), (1, 1.02, False), (0, 1.02, True)):
                    manifest.write_text(json.dumps([
                        dict(path=self.red.name), dict(path=self.blue.name, trimStart=start, trimEnd=end),
                    ]))
                    error = self.cli(command, "--manifest", manifest, ok=valid)
                    if not valid:
                        self.assertIn("超出", error)
                data = json.loads((self.out / report).read_text())
                self.assertEqual(data["clips"][1]["trimEnd"], 1)

    def test_positional_and_invalid_ranges(self):
        self.assertIn("2–3", self.cli("window", self.red, ok=False))
        self.assertIn("超出", self.cli("window", self.red, self.blue,
                                      "--range", ":", "--range", "0:3", ok=False))
        self.assertFalse((self.out / "window-review.mp4").exists())
        self.cli("roughcut", self.blue, self.red)
        stream = probe(self.out / "roughcut.mp4")["streams"][0]
        self.assertEqual((stream["width"], stream["height"]), (180, 320))
        self.assertEqual(Fraction(stream["avg_frame_rate"]), 30)


if __name__ == "__main__":
    unittest.main()
