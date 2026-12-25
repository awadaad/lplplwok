"""Fresh mastering transaction controls: inert file labels and mocked tools only."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import editor_ai as editor


def aac_metadata(**changes):
    stream=dict(codec_type="audio",codec_name="aac",sample_rate="48000",channels=2,
                channel_layout="stereo",start_pts=0,duration_ts=144000,time_base="1/48000")
    stream.update(changes)
    return json.dumps({"streams":[stream]}).encode()


class AudioMasterTransactionTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source=self.root/"audio.wav"
        self.out=self.root/"audio_master.m4a"
        # Text-only sentinel files. No actual waveform, encoding or media.
        self.source.write_bytes(b"hypothetical prepared mix identity")
        self.out.write_bytes(b"PREVIOUS master, not this attempt")
        self.previous=self.out.read_bytes()
        header=self.enterContext(mock.patch.object(editor.wave,"open")).return_value.__enter__.return_value
        header.getcomptype.return_value="NONE"
        header.getnchannels.return_value=2
        header.getsampwidth.return_value=2
        header.getframerate.return_value=48000
        header.getnframes.return_value=144000
        self.header=header
        self.chain=self.enterContext(mock.patch.object(editor,"loud_chain",return_value="alimiter=limit=0.80"))
        self.enterContext(mock.patch.object(editor,"media_info",return_value={"duration":3.}))
        self.encode=[]
        self.probe=[]
        self.peak=[]
        self.encode_outputs=[(0,b"fresh attempt")]
        self.metadata=[(0,aac_metadata())]
        self.measurements=[{"status":"measured","value":-1.2}]
        self.enterContext(mock.patch.object(editor,"sh",side_effect=self.tool))
        self.original_measure=editor._measure_true_peak
        self.peak_mock=self.enterContext(mock.patch.object(editor,"_measure_true_peak",side_effect=self.measure))

    def tool(self,cmd,timeout=None,cwd=None):
        path=Path(cmd[-1])
        self.assertNotEqual(path,self.out)
        if cmd[0]==editor.FFMPEG:
            self.assertEqual(cmd[cmd.index("-i")+1],str(self.source))
            self.assertEqual(cmd[cmd.index("-ar")+1],"48000")
            self.assertEqual(cmd[cmd.index("-c:a")+1],"aac")
            self.assertEqual(cmd[cmd.index("-aac_coder")+1],"fast")
            self.assertEqual(cmd[cmd.index("-b:a")+1],"320k")
            self.assertFalse(path.exists())
            self.encode.append((path,cmd[cmd.index("-af")+1]))
            response=self.encode_outputs.pop(0)
            if isinstance(response,BaseException):
                raise response
            rc,body=response
            if body is not None:
                path.write_bytes(body)
            return SimpleNamespace(returncode=rc,stdout=b"",stderr=b"")
        self.assertEqual(cmd[0],editor.FFPROBE)
        self.assertTrue(path.is_file())
        self.probe.append(path)
        rc,body=self.metadata.pop(0)
        return SimpleNamespace(returncode=rc,stdout=body,stderr=b"")

    def measure(self,path):
        self.assertNotEqual(path,self.out)
        self.assertTrue(path.is_file())
        self.peak.append(path)
        evidence=self.measurements.pop(0)
        if isinstance(evidence,BaseException):
            raise evidence
        if callable(evidence):
            return evidence(path)
        return evidence

    def invoke(self):
        return editor.master_audio(self.root,self.source.name)

    def assert_clean(self):
        self.assertEqual(list(self.root.glob("audio-master-*")),[])

    def reject(self,reason):
        with self.assertRaisesRegex(editor.AudioMasterRejected,reason):
            self.invoke()
        self.assertEqual(self.out.read_bytes(),self.previous)
        self.assert_clean()

    def test_valid_current_attempt_replaces_old_only_after_metadata_and_peak(self):
        def measured(path):
            self.assertEqual(self.out.read_bytes(),self.previous)
            self.assertEqual(path.read_bytes(),b"fresh attempt")
            return {"status":"measured","value":-1.2}
        self.measurements=[measured]
        self.assertEqual(self.invoke(),self.out.name)
        self.assertEqual(self.out.read_bytes(),b"fresh attempt")
        self.assertEqual(self.probe,self.peak)
        self.assert_clean()

    def test_nonzero_encoder_does_not_probe_or_return_stale_or_partial_file(self):
        for body in (None,b"PARTIAL failed attempt"):
            with self.subTest(body=body):
                self.encode_outputs=[(1,body)]
                self.reject("encoding failed")
                self.assertEqual(self.probe,[])
                self.assertEqual(self.peak,[])

    def test_zero_return_without_fresh_nonempty_output_is_rejected(self):
        for body in (None,b""):
            with self.subTest(body=body):
                self.encode_outputs=[(0,body)]
                self.reject("output (missing|is empty)")
                self.assertEqual(self.probe,[])
                self.assertEqual(self.peak,[])

    def test_true_peak_unavailable_is_not_digital_silence(self):
        for report in ({"status":"unavailable","value":None},None,
                       {"status":"measured","value":float("nan")},
                       {"status":"measured","value":None},
                       {"status":"measured","value":True},
                       {"status":"digital-silence","value":0.0}):
            with self.subTest(report=report):
                self.encode_outputs=[(0,b"new candidate")]
                self.metadata=[(0,aac_metadata())]
                self.measurements=[report]
                self.reject("measurement unavailable")

    def test_explicit_successful_silence_publishes_fresh_valid_attempt(self):
        self.measurements=[{"status":"digital-silence","value":None}]
        self.assertEqual(self.invoke(),self.out.name)
        self.assertEqual(self.out.read_bytes(),b"fresh attempt")
        self.assert_clean()

    def test_actual_typed_metric_parser_cannot_inherit_failed_silence_report(self):
        raw=b"Summary:\n  Integrated loudness:\n    I: -70.0 LUFS\n  True peak:\n    Peak: -inf dBFS\n"
        with mock.patch.object(editor,"_measure_true_peak",self.original_measure), \
                mock.patch.object(editor.subprocess,"run",return_value=SimpleNamespace(returncode=1,stderr=raw,stdout=b"")):
            self.reject("measurement unavailable")
        self.encode_outputs=[(0,b"fresh silent candidate")]
        self.metadata=[(0,aac_metadata())]
        with mock.patch.object(editor,"_measure_true_peak",self.original_measure), \
                mock.patch.object(editor.subprocess,"run",return_value=SimpleNamespace(returncode=0,stderr=raw,stdout=b"")):
            self.assertEqual(self.invoke(),self.out.name)
        self.assertEqual(self.out.read_bytes(),b"fresh silent candidate")
        self.assert_clean()

    def test_cancellation_reported_after_peak_measurement_cannot_publish(self):
        activity={"cancel":threading.Event()}
        def measured(path):
            activity["cancel"].set()
            return {"status":"unavailable","value":None}
        self.measurements=[measured]
        with mock.patch.object(editor,"_native_media_activity",return_value=activity):
            with self.assertRaises(editor.Cancelled):
                self.invoke()
        self.assertEqual(self.out.read_bytes(),self.previous)
        self.assert_clean()

    def test_tightening_uses_new_stage_and_publishes_only_valid_final_attempt(self):
        self.encode_outputs=[(0,b"first too high"),(0,b"second verified")]
        self.metadata=[(0,aac_metadata())]*2
        self.measurements=[{"status":"measured","value":-0.2},{"status":"measured","value":-1.1}]
        self.assertEqual(self.invoke(),self.out.name)
        self.assertNotEqual(self.encode[0][0],self.encode[1][0])
        self.assertEqual(self.encode[0][1],"alimiter=limit=0.800")
        self.assertEqual(self.encode[1][1],"alimiter=limit=0.713")
        self.assertEqual(self.out.read_bytes(),b"second verified")
        self.assert_clean()

    def test_failed_tightening_never_reuses_previous_attempt_or_old_output(self):
        self.encode_outputs=[(0,b"first too high"),(1,None)]
        self.measurements=[{"status":"measured","value":0.0}]
        self.reject("encoding failed")
        self.assertEqual(len(self.encode),2)
        self.assertNotEqual(self.encode[0][0],self.encode[1][0])
        self.assertEqual(len(self.peak),1)

    def test_over_ceiling_after_four_attempts_or_without_limiter_is_rejected(self):
        self.encode_outputs=[(0,b"still too high")]*4
        self.metadata=[(0,aac_metadata())]*4
        self.measurements=[{"status":"measured","value":0.}]*4
        self.reject("after four attempts")
        self.assertEqual(len({path for path,_ in self.encode}),4)
        self.chain.return_value="loudnorm=I=-10:TP=-1.5:LRA=7"
        self.encode_outputs=[(0,b"too high fallback")]
        self.metadata=[(0,aac_metadata())]
        self.measurements=[{"status":"measured","value":0.}]
        self.reject("exceeds mastering ceiling")

    def test_actual_new_metadata_must_be_single_aac_stereo_48k_and_complete_clock(self):
        malformed=(aac_metadata(codec_name="opus"),aac_metadata(sample_rate="44100"),
                   aac_metadata(channels=1),aac_metadata(channel_layout="5.1"),
                   aac_metadata(duration_ts=0),aac_metadata(duration_ts=168000),
                   aac_metadata(start_pts=6000),aac_metadata(duration_ts=144000.9),
                   aac_metadata(time_base="0/0"),b"bad json",
                   json.dumps({"streams":json.loads(aac_metadata())["streams"]*2}).encode())
        for data in malformed:
            with self.subTest(data=data):
                self.encode_outputs=[(0,b"fresh output")]
                self.metadata=[(0,data)]
                self.reject("format or clock unverified")
        self.assertEqual(self.peak,[])
        self.encode_outputs=[(0,b"fresh output")]
        self.metadata=[(1,aac_metadata())]
        self.reject("format or clock unverified")

    def test_small_container_priming_and_padding_does_not_reject_valid_mix(self):
        self.metadata=[(0,aac_metadata(start_pts=-1024,duration_ts=145024))]
        self.assertEqual(self.invoke(),self.out.name)
        self.assertEqual(self.out.read_bytes(),b"fresh attempt")
        self.assert_clean()

    def test_attempt_or_source_mutation_during_verification_fails_closed(self):
        def change_attempt(path):
            path.write_bytes(b"changed after metadata")
            return {"status":"measured","value":-2.}
        self.measurements=[change_attempt]
        self.reject("changed during verification")
        def change_source(path):
            self.source.write_bytes(b"new source identity")
            return {"status":"measured","value":-2.}
        self.encode_outputs=[(0,b"fresh again")]
        self.metadata=[(0,aac_metadata())]
        self.measurements=[change_source]
        self.reject("changed during verification")

    def test_invalid_prepared_mix_header_is_rejected_before_encoder(self):
        self.header.getnchannels.return_value=1
        self.reject("Prepared mix clock unavailable")
        self.assertEqual(self.encode,[])

    def test_cancelled_encoding_or_peak_does_not_publish(self):
        self.encode_outputs=[editor.Cancelled()]
        with self.assertRaises(editor.Cancelled):
            self.invoke()
        self.assertEqual(self.out.read_bytes(),self.previous)
        self.assert_clean()
        self.encode_outputs=[(0,b"fresh")]
        self.measurements=[editor.Cancelled()]
        with self.assertRaises(editor.Cancelled):
            self.invoke()
        self.assertEqual(self.out.read_bytes(),self.previous)
        self.assert_clean()


if __name__=="__main__":
    unittest.main()
