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
        mapping = lambda r: [x.strip() for x in r.stderr.splitlines() if b"Stream #0:" in x and b"->" in x]
        self.assertTrue(any(b"h264" in x for x in mapping(old_calls[0][1])))
        self.assertFalse(any(b"h264" in x for x in mapping(calls[0][1])))
        self.assertEqual(len(mapping(calls[0][1])), 1)
        self.assertIn(b"aac", mapping(calls[0][1])[0])
        self.assertEqual(re.findall(rb"Peak:\s*(-?[\d.]+|-inf) dBFS", old_calls[0][1].stderr)[-1],
                         re.findall(rb"Peak:\s*(-?[\d.]+|-inf) dBFS", calls[0][1].stderr)[-1])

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
                   if b"Stream #0:" in x and b"->" in x]
        self.assertEqual(len(mapping),1)
        self.assertIn(b"Stream #0:1 -> #0:0",mapping[0])  # explicit first audio
        self.assertFalse(any(b"h264" in x for x in mapping))
        self.assertTrue(competition.decode_audio(path))
        # The existing exact-stream-clock verification never accepts an
        # ambiguous multi-track master as an independently verified preview.
        with self.assertRaises(ValueError):
            competition.stream_clock(path)


if __name__ == "__main__":
    unittest.main()


class MetricTextPortabilityTests(unittest.TestCase):
    """Inert subprocess diagnostics only. Never invoke FFmpeg or create media."""

    @staticmethod
    def summary(lufs=b'-14.0',peak=b'-1.7',newline=b'\r\n'):
        return newline.join([b'[Parsed_ebur128_0 @ 0x1234] Summary:',b'',
                 b'  Integrated loudness:',b'    I: '+lufs+b' LUFS',b'',
                 b'  Loudness range:',b'    LRA: 0.0 LU',b'',
                 b'  True peak:',b'    Peak: '+peak+b' dBFS',b''])

    @classmethod
    def corpus_diagnostic(cls):
        import json
        rows=json.loads((Path(editor.__file__).parent/'studio/reference_seed.json').read_text(encoding='utf-8'))['records']
        title=next(r['payload']['title'] for r in rows if 'ĐĂNG' in r['payload']['title'])
        return ("Input #0, mocked, from '"+title+".mp4':\n").encode('utf-8')+cls.summary()

    def test_inert_utf8_pipe_keeps_lufs_peak_and_gain_under_cp1252(self):
        import sys
        raw=self.corpus_diagnostic()
        with self.assertRaises(UnicodeDecodeError):raw.decode('cp1252')
        actual=subprocess.run
        def diagnostic(_args,**kwargs):
            # This real Python child writes only inert UTF8 diagnostic bytes;
            # the actual production helper's pipe mode determines decoding.
            return actual([sys.executable,'-I','-c',f'import sys;sys.stderr.buffer.write(bytes.fromhex({raw.hex()!r}))'],**kwargs)
        gains=[]
        for encoding in ('utf-8','cp1252'):
            with mock.patch.object(subprocess,'_text_encoding',return_value=encoding),\
                 mock.patch.object(subprocess,'run',side_effect=diagnostic):
                self.assertEqual(editor._lufs('inert/path','mock'),-14.)
                self.assertEqual(editor._true_peak('inert/path'),-1.7)
                self.assertEqual(editor._measure_true_peak('inert/path'),{'status':'measured','value':-1.7})
                gains.append(editor.loud_chain('inert/path'))
        self.assertEqual(gains[0],gains[1])
        self.assertIn(editor.LOUD_LIMIT,gains[0])

    def test_failed_or_malformed_numeric_rows_abstain_without_inventing_peaks(self):
        positive=self.corpus_diagnostic()
        for ret,raw in ((1,positive),(0,b'T: 0.3 I: -14.0 LUFS\nPeak: -1.7 dBFS\n'),
                        (0,self.summary(b'nan',b'+inf')),(0,self.summary(b'-1\x904.0',b'-1\x9d.7'))):
            with self.subTest(ret=ret,raw=raw[-35:]):
                receipt=subprocess.CompletedProcess(['mock'],ret,b'',raw)
                self.assertEqual(editor._ebur128_metrics(receipt),{})
                report={'notes':[],'lufs':-14.,'tp':-1.7}; editor._record_ebur128_qc(receipt,report)
                self.assertNotIn('lufs',report); self.assertNotIn('tp',report)
                self.assertTrue(any(n.startswith('audio check failed') for n in report['notes']))
                with mock.patch.object(subprocess,'run',return_value=receipt):
                    self.assertIsNone(editor._lufs('inert/path','mock'))
                    self.assertIsNone(editor._true_peak('inert/path'))
                    self.assertEqual(editor._measure_true_peak('inert/path'),{'status':'unavailable','value':None})

    def test_digital_silence_has_a_successful_summary_but_no_finite_peak(self):
        import math,json
        receipt=subprocess.CompletedProcess(['mock'],0,b'',self.summary(b'-70.0',b'-inf'))
        metrics=editor._ebur128_metrics(receipt)
        self.assertEqual(metrics,{'lufs':-70.,'tp':-math.inf})
        report={'notes':[]}; editor._record_ebur128_qc(receipt,report)
        self.assertEqual(report,{'notes':[],'lufs':-70.})
        json.dumps(report,allow_nan=False)
        with mock.patch.object(subprocess,'run',return_value=receipt):
            self.assertEqual(editor._lufs('inert/path','mock'),-70.)
            self.assertEqual(editor._measure_true_peak('inert/path'),{'status':'digital-silence','value':None})
            self.assertIsNone(editor._true_peak('inert/path'))

    def test_true_peak_and_integrated_values_not_metadata_or_sample_peak(self):
        raw=b'I: -2.0 LUFS\nPeak: -0.1 dBFS\n'+self.summary(b'-14.0',b'0.2',b'\n')
        raw=raw.replace(b'  True peak:',b'  Sample peak:\n    Peak: -3.2 dBFS\n\n  True peak:')
        receipt=subprocess.CompletedProcess(['mock'],0,b'',raw)
        self.assertEqual(editor._ebur128_metrics(receipt),{'lufs':-14.,'tp':.2})
        report={'notes':[]}; editor._record_ebur128_qc(receipt,report)
        self.assertEqual((report['lufs'],report['tp']),(-14.,.2))
        self.assertTrue(any('audio peak too high' in n for n in report['notes']))
        missing_true_peak=raw.replace(b'  True peak:\n    Peak: 0.2 dBFS\n',b'')
        incomplete=subprocess.CompletedProcess(['mock'],0,b'',missing_true_peak)
        self.assertEqual(editor._ebur128_metrics(incomplete),{'lufs':-14.})

    def test_measurement_cancellation_is_not_unavailable(self):
        with mock.patch.object(subprocess,'run',side_effect=editor.Cancelled):
            with self.assertRaises(editor.Cancelled):editor._measure_true_peak('inert/path')
            with self.assertRaises(editor.Cancelled):editor._true_peak('inert/path')
