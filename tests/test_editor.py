import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from editor import Cut, plan


class PlannerTests(unittest.TestCase):
    def test_round_robin_without_reused_frames(self):
        self.assertEqual(plan([180, 180], 120, 120, 0, 2),
                         [Cut(0, 0, 0, 30), Cut(1, 0, 30, 30),
                          Cut(0, 30, 60, 30), Cut(1, 30, 90, 30)])

    def test_honors_interior_beat_anchor(self):
        cuts = plan([180], 98, 120, 1.25, 2)
        self.assertEqual([x.output_frame for x in cuts], [0, 8, 38, 68])
        self.assertEqual(sum(x.frames for x in cuts), 98)

    def test_rejects_insufficient_source(self):
        with self.assertRaisesRegex(ValueError, "No unused footage"):
            plan([20, 20], 90, 120, 0, 2)

    def test_rejects_nonfinite_tempo(self):
        with self.assertRaisesRegex(ValueError, "BPM"):
            plan([90], 90, float("nan"), 0, 2)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RenderTest(unittest.TestCase):
    def test_cli_creates_vertical_video_and_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name, color in (("red", "red"), ("blue", "blue")):
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                f"color={color}:size=320x240:rate=30:duration=2",
                                "-c:v", "libx264", str(work / f"{name}.mp4")], check=True)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=4", str(work / "track.wav")], check=True)
            script = Path(__file__).resolve().parents[1] / "editor.py"
            cmd = [sys.executable, str(script), "--clips", "red.mp4", "blue.mp4", "--music",
                   "track.wav", "--bpm", "120", "--duration", "3", "--width", "360",
                   "--height", "640", "--output", "edit.mp4"]
            subprocess.run(cmd, cwd=work, check=True, capture_output=True, text=True)
            info = json.loads(subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", "edit.mp4"],
                cwd=work, text=True))
            video, audio = info["streams"]
            self.assertEqual((video["codec_name"], video["width"], video["height"],
                              int(video["nb_frames"])), ("h264", 360, 640, 90))
            self.assertEqual((audio["codec_name"], float(audio["duration"])), ("aac", 3.0))
            timeline = json.loads((work / "edit.timeline.json").read_text())
            self.assertEqual([c["clip"] for c in timeline["cuts"]], [0, 1, 0])
            self.assertEqual([c["output_frame"] for c in timeline["cuts"]], [0, 30, 60])
            pixels = subprocess.check_output(
                ["ffmpeg", "-v", "error", "-i", "edit.mp4", "-vf",
                 r"select=eq(n\,0)+eq(n\,30)+eq(n\,60),scale=1:1,format=rgb24",
                 "-fps_mode", "passthrough", "-f", "rawvideo", "-"], cwd=work)
            self.assertEqual(len(pixels), 9)
            self.assertGreater(pixels[0], pixels[2])
            self.assertGreater(pixels[5], pixels[3])
            self.assertGreater(pixels[6], pixels[8])
            repeated = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
            self.assertEqual(repeated.returncode, 1)
            self.assertIn("already exists", repeated.stderr)
