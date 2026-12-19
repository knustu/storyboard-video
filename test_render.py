"""Run with python -m unittest. All media is created in a temporary folder."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

from render import captions
from storyboard import Storyboard, asset


class RenderTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec = {
            "resolution": {"width": 320, "height": 180},
            "duration_seconds": 3,
            "title": "Dusk",
            "title_seconds": 1,
            "scenes": [
                {"scene_id": "a", "start": 0, "end": 1.5, "image": "sky.png", "zoom": 1.1},
                {"scene_id": "b", "start": 1.5, "end": 3, "image": "sea.png"},
            ],
            "credits": [
                {
                    "role": "Original story",
                    "name": "Writer",
                    "seconds": 2,
                    "lines": ["Short story"],
                },
                {"role": "Video", "name": "Editor", "seconds": 2},
            ],
        }
        for name, color in (("sky", "#872E11"), ("sea", "#143865")):
            Image.new("RGB", (320, 180), color).save(self.root / f"{name}.png")
        (self.root / "story.json").write_text(json.dumps(self.spec), encoding="utf-8")
        (self.root / "words.srt").write_text(
            "1\n00:00:01,200 --> 00:00:02,800\nThe tide turns.\n", encoding="utf-8"
        )

    def test_render(self):
        motion = {
            "actions": [
                {
                    "scene_id": "a",
                    "box": [0, 0, 1, 1],
                    "keys": [{"at": 0.2, "image": None}, {"at": 1.3, "image": "sea.png"}],
                }
            ]
        }
        (self.root / "motion.json").write_text(json.dumps(motion), encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve().with_name("render.py")),
                "story.json",
                "out.mp4",
                "--fps",
                "24",
                "--music",
                "--motion",
                "motion.json",
                "--srt",
                "words.srt",
            ],
            cwd=self.root,
            check=True,
            timeout=90,
        )
        data = subprocess.check_output(
            [
                get_ffmpeg_exe(),
                "-v",
                "error",
                "-i",
                "out.mp4",
                "-map",
                "0:a:0",
                "-ar",
                "8000",
                "-ac",
                "1",
                "-f",
                "s16le",
                "-",
            ],
            cwd=self.root,
        )
        self.assertAlmostEqual(len(data) / 16000, 7, delta=0.05)
        self.assertTrue(any(data))
        for t in (1.3, 3.8, 5.8):
            pixels = subprocess.check_output(
                [
                    get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-ss",
                    str(t),
                    "-i",
                    "out.mp4",
                    "-frames:v",
                    "1",
                    "-pix_fmt",
                    "gray",
                    "-f",
                    "rawvideo",
                    "-",
                ],
                cwd=self.root,
            )
            self.assertGreater(max(pixels), 150)

    def test_gap(self):
        self.spec["scenes"][1]["start"] = 2
        with self.assertRaises(ValueError):
            Storyboard(self.spec, self.root)

    def test_title_overlap(self):
        self.spec["title_seconds"] = 1.5
        with self.assertRaises(ValueError):
            captions(self.spec, self.root / "words.srt", 7, self.root)

    def test_outside_image(self):
        with self.assertRaises(ValueError):
            asset(self.root, "../other.png")
