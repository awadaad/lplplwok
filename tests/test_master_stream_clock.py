"""Exact container PTS controls; no media, non-silent audio or FFmpeg run."""
import hashlib
import json
import subprocess
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

from studio import competition


FRAMES=90
SAMPLES=144000
ZERO_PICTURE=bytes(FRAMES*96*54)
ZERO_AUDIO=bytes(SAMPLES*8)


def probe_json(offset=Fraction(0),ad=Fraction(3),vd=Fraction(3),
               origin=Fraction(0),strings=False):
    """FFprobe-shaped integer PTS with different video and audio timebases."""
    def tick(t,den):
        n=t*den
        assert n.denominator==1
        return str(n.numerator) if strings else n.numerator
    return json.dumps({'streams':[
        dict(codec_type='video',start_pts=tick(origin,90000),
             duration_ts=tick(vd,90000),time_base='1/90000'),
        dict(codec_type='audio',start_pts=tick(origin+offset,48000),
             duration_ts=tick(ad,48000),time_base='1/48000')]}).encode()


class MasterStreamClockTests(unittest.TestCase):
    def setUp(self):
        self.payloads={'master':probe_json(),'preview':probe_json()}
        self.enterContext(mock.patch.object(competition,'decode_video',return_value=ZERO_PICTURE))
        self.enterContext(mock.patch.object(competition,'decode_audio',return_value=ZERO_AUDIO))
        self.probe=self.enterContext(mock.patch.object(competition.subprocess,'check_output',
                                                     side_effect=self.probe_call))

    def probe_call(self,args,timeout):
        self.assertEqual(args[0],'ffprobe')  # no subprocess actually invoked
        return self.payloads[Path(args[-1]).name]

    def inspect(self):
        return competition.inspect_render(dict(path='master',fps=30,duration=3.,
            timeline=[],qc={},ai=False,intentional_silence=True))

    def test_aligned_silence_and_exact_matching_preview(self):
        measured=self.inspect()
        self.assertTrue(measured['silent'])
        self.assertTrue(measured['intentional_silence'])
        self.assertEqual(measured['av_length_gap_s'],0.)
        self.assertEqual(measured['master_stream_clock'],
            dict(start_offset='0',audio_duration='3',video_duration='3'))
        competition.verify_preview('master','preview',measured)

    def test_wrong_master_offset_not_inherited_by_same_shifted_preview(self):
        for shift in (Fraction(1,8),Fraction(-1,8)):
            with self.subTest(shift=shift):
                payload=probe_json(offset=shift)
                self.payloads.update(master=payload,preview=payload)
                # Same zero buffers/hash/count and matching master/preview
                # PTS were accepted before an absolute relative-clock check.
                with mock.patch.object(competition.soundtrack,'verify') as verify:
                    with self.assertRaises(competition.MasterClockMismatch):
                        self.inspect()
                    verify.assert_not_called()  # no false "verified" receipt
                with self.assertRaises(competition.MasterClockMismatch):
                    competition.verify_preview('master','preview',{
                        'frames':FRAMES,'audio_hash':hashlib.sha256(ZERO_AUDIO).hexdigest()})

    def test_declared_duration_and_decoded_clock_mismatch(self):
        for payload in (probe_json(ad=Fraction(25,8)),
                        probe_json(vd=Fraction(23,8)),
                        probe_json(ad=Fraction(25,8),vd=Fraction(25,8))):
            with self.subTest(payload=payload):
                self.payloads['master']=payload
                # Both raw counts are still exactly three seconds; equal
                # container durations alone also cannot prove decoded clocks.
                with self.assertRaises(competition.MasterClockMismatch):
                    self.inspect()

    def test_common_nonzero_origin_and_small_encoder_padding_stay_valid(self):
        for payload in (probe_json(origin=Fraction(9,8),strings=True),
                        probe_json(offset=-Fraction(1024,48000),
                                   ad=3+Fraction(1024,48000),origin=Fraction(2)),
                        probe_json(offset=Fraction(1,48000))):
            self.payloads.update(master=payload,preview=payload)
            measured=self.inspect()
            self.assertTrue(measured['intentional_silence'])
            competition.verify_preview('master','preview',measured)

    def test_existing_coarse_clock_tolerance_boundary_is_exact(self):
        for sign in (-1,1):
            self.payloads['master']=probe_json(offset=sign*Fraction(2,25))
            self.inspect()
            self.payloads['master']=probe_json(offset=sign*(Fraction(2,25)+Fraction(1,48000)))
            with self.assertRaises(competition.MasterClockMismatch):
                self.inspect()

    def test_preview_only_shift_remains_rejected(self):
        measured=self.inspect()
        self.payloads['preview']=probe_json(offset=Fraction(1,8))
        with self.assertRaisesRegex(ValueError,'Preview stream clock differs'):
            competition.verify_preview('master','preview',measured)

    def test_new_same_shift_cannot_inherit_old_master_clock_receipt(self):
        measured=self.inspect()
        # Even a new small valid offset is not the previously inspected
        # exact clock; the copied master and preview both changed.
        payload=probe_json(offset=Fraction(1,48000))
        self.payloads.update(master=payload,preview=payload)
        with self.assertRaisesRegex(competition.MasterClockMismatch,'changed after inspection'):
            competition.verify_preview('master','preview',measured)

    def test_missing_ambiguous_malformed_clock_is_unverified(self):
        good=json.loads(probe_json())
        broken=[]
        for change in ({'start_pts':None},{'start_pts':1.5},
                       {'start_pts':True},{'duration_ts':'N/A'},{'time_base':'0/0'}):
            value=json.loads(probe_json());value['streams'][1].update(change)
            broken.append(json.dumps(value).encode())
        broken += [b'not-json',json.dumps({'streams':good['streams'][:1]}).encode(),
                   json.dumps({'streams':good['streams']+[good['streams'][1]]}).encode()]
        for payload in broken:
            self.payloads['master']=payload
            with self.assertRaises(competition.MasterClockUnverified):
                self.inspect()
        self.probe.side_effect=subprocess.TimeoutExpired('ffprobe',15)
        with self.assertRaises(competition.MasterClockUnverified):
            self.inspect()


if __name__=='__main__':
    unittest.main()
