"""Audio-model feasibility tests: silent samples and numeric features, never synthesized audio."""
import importlib.metadata
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import numpy as np

from evaluation import audio_models as a


class OptionalAnalyzerTests(unittest.TestCase):
    def test_silence_never_loads_optional_model_or_invents_a_beat(self):
        audio = np.zeros((a.DECODE_SR,2),np.float32)
        with patch.object(a,"package",side_effect=AssertionError("unnecessary import")):
            r=a.compare(audio,Mock(side_effect=AssertionError("no baseline needed")))
        self.assertEqual(r["selected"],"incumbent unchanged")
        for model in ("incumbent","challenger"):
            self.assertEqual(r[model]["beats"],[])
            self.assertIsNone(r[model]["bpm"])
            self.assertEqual(r[model]["supported"],[])

    def test_predicted_grid_not_observed_accents(self):
        env=np.zeros(32)
        env[[5,15,20]]=[.2,1.,.01]
        mock=Mock()
        mock.beat.beat_track.return_value=np.array([120.]),np.array([5,10,15,20,25])
        evidence=a.onset_evidence(env,.33,mock)
        self.assertEqual(evidence["beats"],[i*a.HOP/a.ANALYSIS_SR for i in [5,10,15,20,25]])
        self.assertEqual(evidence["supported"],[i*a.HOP/a.ANALYSIS_SR for i in [5,15]])
        self.assertEqual(evidence["strength"],[.2,0.,1.,.01,0.])

    def test_numeric_local_silence_rejects_an_otherwise_strong_grid(self):
        levels={.2:0., .4:.025, .6:.05, .8:float("nan")}
        self.assertEqual(a.audible_support([.2,.4,.6,.8],[1.,.6,.02,1.],levels.__getitem__),[.4])

    def test_challenger_failure_does_not_count_as_beating_baseline(self):
        # Pretend there is analyzed energy using a mocked scalar; the actual
        # test buffer contains silence and no audio is written or rendered.
        buffer=np.zeros((a.DECODE_SR,2),np.float32)
        with patch.object(a.np,"max",return_value=.1), \
             patch.object(a,"local_rms",return_value=.1), \
             patch.object(a,"challenger",side_effect=ImportError):
            r=a.compare(buffer,lambda *_:(120.,[.5],[1.]),reference=[.5])
        self.assertEqual(r["selected"],"incumbent unchanged")
        self.assertEqual(r["incumbent"]["annotation_score"]["matched"],1)
        self.assertEqual(r["challenger"]["status"],"challenger unavailable: ImportError")
        self.assertNotIn("annotation_score",r["challenger"])

    def test_empty_unknown_and_invalid_offline_evidence(self):
        lib=Mock()
        self.assertEqual(a.onset_evidence(np.zeros(30),.33,lib)["status"],"no measured onset")
        lib.beat.beat_track.assert_not_called()
        env=np.ones(32)
        for frames in ([0,99],[-1,4],[4,4],[4,2],[4.4,5.1]):
            lib.beat.beat_track.return_value=(120.,np.array(frames))
            with self.assertRaises(ValueError):
                a.onset_evidence(env,.33,lib)
        for invalid in (np.array([float('nan')]),np.array([-1]),np.ones((2,2)),np.ones(10000)):
            with self.assertRaises(ValueError):
                a.onset_evidence(invalid,.33,lib)
        for bad in (np.empty((0,2)),np.zeros(a.DECODE_SR),np.zeros((a.DECODE_SR,3)),
                    np.full((a.DECODE_SR,2),np.nan)):
            with self.assertRaises(ValueError):
                a.challenger(bad,lib)

    def test_padded_endpoint_and_manual_annotation_one_to_one(self):
        lib=Mock()
        lib.beat.beat_track.return_value=(100.,np.array([5,30,31]))
        self.assertEqual(a.onset_evidence(np.ones(32),.33,lib)["beats"],[5*a.HOP/a.ANALYSIS_SR,30*a.HOP/a.ANALYSIS_SR])
        r=a.events_against([.48,.5,.98],[.5,1.],2.)
        self.assertEqual((r["matched"],r["precision"],r["recall"]),(2,2/3,1))
        self.assertEqual(a.events_against([],[],2.)["status"],"no annotated beats")
        self.assertEqual(a.events_against([], [.5], 2.)["f1"],0.)
        for bad in ([.5,.5],[True],[".5"],[float("nan")]):
            with self.assertRaises(ValueError):
                a.events_against(bad,[.5],2.)

    def test_authorized_library_exact_path_and_hash_no_io_to_unapproved_target(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            d=root/"library";d.mkdir()
            stub=d/"recording.wav";stub.write_bytes(b"not audio, permission fixture")
            expected=sha256(stub.read_bytes()).hexdigest()
            with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(d)):
                self.assertTrue(os.path.samefile(a.authorized_recording("recording.wav",expected),stub))
                for name,checksum in ((str(stub),expected),("../library/recording.wav",expected),
                                      ("recording.wav","0"*64),("recording.wav",""),("https://example.test/a.wav",expected)):
                    with self.assertRaises((ValueError,OSError)):
                        a.authorized_recording(name,checksum)
                try:
                    (d/"linked.wav").symlink_to(stub)
                except OSError:
                    pass
                else:
                    with self.assertRaises(ValueError):
                        a.authorized_recording("linked.wav",expected)

    def test_excerpt_uses_exact_decoded_prefix_samples_and_disallows_network(self):
        # A fully silent PCM result from the decoder is sufficient to check
        # sample offsets, length verification and ffmpeg's protocol whitelist.
        n=a.DECODE_SR
        out=np.zeros((n+123,2),dtype="<f4").tobytes()
        with patch.object(a.shutil,"which",return_value="ffmpeg"), \
             patch.object(a.subprocess,"run",return_value=Mock(stdout=out)) as call:
            evidence=a.decode_excerpt(Path("existing.wav"),123,n)
            self.assertEqual(evidence.shape,(n,2))
            self.assertFalse(evidence.any())
            cmd=call.call_args.args[0]
            self.assertEqual(cmd[cmd.index("-protocol_whitelist")+1],"file,pipe")
            self.assertNotIn("-ss",cmd)
            self.assertNotIn("concat",cmd[cmd.index("-format_whitelist")+1])
            for offset,count in ((-1,n),(0,0),(a.MAX_SAMPLES,n),(124,n)):
                with self.assertRaises(ValueError):
                    a.decode_excerpt(Path("existing.wav"),offset,count)


    def test_actual_librosa_numeric_onset_path(self):
        # Numeric feature array only; not a waveform, file, beat-generated
        # sound effect, or material to be reproduced.
        try:
            version=importlib.metadata.version("librosa")
        except importlib.metadata.PackageNotFoundError:
            self.skipTest("optional Librosa not installed")
        if version != a.LIBROSA_VERSION:
            self.skipTest("reviewed optional Librosa version not installed")
        lib=a.package()
        env=np.zeros(1000)
        env[40::47]=1.
        env[275]=.01
        result=a.onset_evidence(env,len(env)*a.HOP/a.ANALYSIS_SR,lib)
        self.assertGreaterEqual(len(result["supported"]),12)
        self.assertTrue(115 <= result["bpm"] <= 130)
        self.assertTrue(all(x in result["beats"] for x in result["supported"]))


if __name__ == "__main__":
    unittest.main()
