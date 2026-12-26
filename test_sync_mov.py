"""Run with python -m unittest -v. No personal footage is required."""

import csv
import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import sync_mov as sync
from sync_mov import Track, classify


class Rules(unittest.TestCase):
    def test_normal_and_offset_only(self):
        self.assertEqual(classify(Track(0, 60), Track(0, 60.01)), "ok")
        self.assertEqual(classify(Track(0, 60), Track(0.3, 60)), "review_offset")
        self.assertEqual(classify(Track(0, 92), Track(12, 100)), "review_offset")

    def test_long_offset_in_empirical_range(self):
        for speed in (0.9185, 0.91875, 0.9195):
            with self.subTest(speed=speed):
                self.assertEqual(classify(Track(0, speed * 100), Track(19, 100)), "drift")

    def test_split_in_either_order(self):
        self.assertEqual(classify(Track(0, 9), Track(9, 10)), "split")
        self.assertEqual(classify(Track(10, 9), Track(0, 10)), "split")

    def test_review_extremes(self):
        self.assertEqual(classify(Track(0, 0.9), Track(0, 1)), "review_duration")
        self.assertEqual(classify(Track(0, 6), Track(0, 10)), "review_duration")

    def test_output_validation(self):
        original = Track(0, 10, frames="240")
        for broken in (Track(0.2, 10, frames="240"), Track(0, 10, frames="239"),
                       Track(0, 9, frames="240")):
            with self.assertRaises(ValueError):
                sync.validate(original, original, broken, original)

    def test_failed_check_discards_partial_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "output.mov"
            with patch.object(sync, "run", side_effect=lambda *args: args[-1].touch()), \
                 patch.object(sync, "probe", return_value=(Track(0, 8), Track(0, 10))):
                with self.assertRaises(ValueError):
                    sync.repair(Path("source.mov"), dest, Track(0, 9), Track(0, 10, 1))
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_report_text(self):
        self.assertEqual(sync.csv_cell("=1+1.mov"), "'=1+1.mov")
        self.assertEqual(sync.csv_cell(-0.005), -0.005)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class Media(unittest.TestCase):
    def test_generated_mov(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "样例 1"
            sub.mkdir()
            source = sub / "clip.MOV"
            # A 4.594 s video and 5 s silent audio track starting at 2 s.
            sync.run("ffmpeg", "-nostdin", "-v", "error", "-n",
                     "-f", "lavfi", "-i", "testsrc2=size=80x64:rate=32:duration=4.59",
                     "-itsoffset", "2", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=5",
                     "-c:v", "mpeg4", "-c:a", "pcm_s16le", source)
            digest = hashlib.sha256(source.read_bytes()).digest()
            v, a = sync.probe(source)
            self.assertEqual(classify(v, a), "drift")
            self.assertEqual(sync.batch(root, recursive=True), 0)
            self.assertFalse(list(root.rglob("*_sync.mov")))
            self.assertEqual(sync.batch(root, recursive=True, fix=True), 0)
            copies = list(root.rglob("*_sync.mov"))
            self.assertEqual(len(copies), 1)
            self.assertEqual(copies[0].parent.name, sub.name)
            sync.validate(v, a, *sync.probe(copies[0]))
            self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), digest)
            # The encoded payload of each stream should be identical.
            def payload(path):
                return sync.run("ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0",
                                "-map", "0:a:0", "-c", "copy", "-f", "streamhash", "-")
            self.assertEqual(payload(source), payload(copies[0]))
            self.assertEqual(sync.batch(root, recursive=True), 0)
            for report in root.rglob("report.csv"):
                with report.open(encoding="utf-8-sig", newline="") as fp:
                    self.assertEqual(len(list(csv.DictReader(fp))), 1)


if __name__ == "__main__":
    unittest.main()
