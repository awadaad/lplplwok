"""Actual silent fixture: loudness QC must not re-decode video or change audio."""
import re
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest import mock

import editor_ai as editor
from studio import competition


class AudioOnlyQCTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.root = Path(self.home.name)
        self.actual_run = subprocess.run

    def make_master(self, name, tracks):
        path = self.root / name
        args = [editor.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                "testsrc2=s=160x90:r=30:d=2"]
        for layout in tracks:
            args += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl={layout}"]
        args += ["-map", "0:v:0"]
        for index in range(len(tracks)):
            args += ["-map", f"{index+1}:a:0"]
        args += ["-t", "2", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
                 "-pix_fmt", "yuv420p"]
        args += ["-c:a", "aac"] if tracks else ["-an"]
        subprocess.check_call(args + [str(path)])
        return path

    def qc(self, path, *, legacy=False):
        calls = []
        def run(cmd, *args, **kwargs):
            cmd = list(cmd)
            audio = "ebur128=peak=true" in cmd or ("f32le" in cmd and "8000" in cmd)
            if audio and legacy:
                # Restore precisely the old production audio commands; leave
                # all other actual picture/quality checks untouched.
                i = cmd.index("-map")
                self.assertEqual(cmd[i:i+5], ["-map", "0:a:0", "-vn", "-sn", "-dn"])
                del cmd[i:i+5]
            result = self.actual_run(cmd, *args, **kwargs)
            if audio:
                calls.append((cmd, result))
            return result
        plan = [dict(t0=0.,dur=2.,src=0,s=0.,span=2.,speed=1.)]
        with mock.patch.multiple(editor, W=160,H=90,FPS=30), \
             mock.patch.object(editor.subprocess, "run", side_effect=run):
            output = editor.qc_render(path,plan,[],2.)
        return output, calls

    def test_same_silent_single_track_full_qc_unchanged_and_video_mapping_removed(self):
        path = self.make_master("single.mp4", ("stereo",))
        old, old_calls = self.qc(path, legacy=True)
        new, calls = self.qc(path)
        self.assertEqual(old, new)
        self.assertEqual(new["lufs"], -70.)
        self.assertIsNone(new.get("tp"))
        self.assertEqual(len(calls), 2)
        for cmd, proc in calls:
            i = cmd.index("-map")
            self.assertEqual(cmd[i:i+5], ["-map", "0:a:0", "-vn", "-sn", "-dn"])
            self.assertEqual(proc.returncode, 0)
        mapping = lambda r: [x.strip() for x in r.stderr.splitlines() if "Stream #0:" in x and "->" in x]
        self.assertTrue(any("h264" in x for x in mapping(old_calls[0][1])))
        self.assertFalse(any("h264" in x for x in mapping(calls[0][1])))
        self.assertEqual(len(mapping(calls[0][1])), 1)
        self.assertIn("aac", mapping(calls[0][1])[0])
        self.assertEqual(re.findall(r"Peak:\s*(-?[\d.]+|-inf) dBFS", old_calls[0][1].stderr)[-1],
                         re.findall(r"Peak:\s*(-?[\d.]+|-inf) dBFS", calls[0][1].stderr)[-1])

    def test_missing_audio_does_not_become_verified_silence(self):
        path = self.make_master("none.mp4", ())
        output, calls = self.qc(path)
        self.assertNotIn("lufs",output)
        self.assertNotIn("tp",output)
        self.assertEqual(len(calls),2)
        self.assertTrue(all(proc.returncode != 0 for _,proc in calls))
        with self.assertRaises(subprocess.CalledProcessError):
            competition.decode_audio(path)

    def test_multiple_audio_tracks_select_first_consistent_with_independent_preview_gate(self):
        path = self.make_master("multi.mp4", ("mono","stereo"))
        output,calls = self.qc(path)
        self.assertEqual(output["lufs"],-70.)
        mapping = [x.strip() for x in calls[0][1].stderr.splitlines()
                   if "Stream #0:" in x and "->" in x]
        self.assertEqual(len(mapping),1)
        self.assertIn("Stream #0:1 -> #0:0",mapping[0])  # explicit first audio
        self.assertFalse(any("h264" in x for x in mapping))
        self.assertTrue(competition.decode_audio(path))
        # The existing exact-stream-clock verification never accepts an
        # ambiguous multi-track master as an independently verified preview.
        with self.assertRaises(ValueError):
            competition.stream_clock(path)


if __name__ == "__main__":
    unittest.main()
