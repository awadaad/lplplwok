"""Offline review-harness guards. No actual model or GPU call."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation import native_story_model_compare as h


class NativeComparisonTests(unittest.TestCase):
    def test_strict_final_only(self):
        def reply(content,done="stop"):
            return {"done":True,"done_reason":done,"message":{"content":content,"thinking":'{"row":2}'}}
        self.assertEqual(h.final_only(reply('{"row":1}'),h.VOTE_SCHEMA),{"row":1})
        for raw in ('','{"row":1} trailing','{"row":0,"row":1}','{"row":true}','{"row":2,"extra":1}','{"row":3}'):
            self.assertIsNone(h.final_only(reply(raw),h.VOTE_SCHEMA))
        self.assertIsNone(h.final_only(reply('{"row":1}',"length"),h.VOTE_SCHEMA))
        self.assertIsNone(h.final_only(reply(''),h.VOTE_SCHEMA))

    def test_exact_model_pin_required(self):
        name=next(iter(h.PINS)); digest=h.PINS[name]
        with patch.object(h,"api",return_value={"models":[{"name":name,"digest":digest}]}):
            self.assertEqual(h.model_pin(11434,name)["digest"],digest)
        for rows in ([{"name":name,"digest":"bad"}],[{"name":name+":other","digest":digest}],
                     [{"name":name,"digest":digest},{"name":name,"digest":digest}]):
            with patch.object(h,"api",return_value={"models":rows}):
                with self.assertRaises(ValueError): h.model_pin(11434,name)

    def test_resident_other_model_blocks(self):
        with patch.object(h,"api",side_effect=[{"models":[]},{"models":[{"name":"other"}]}]):
            with self.assertRaises(ValueError): h.assert_unloaded(11434)

    def test_vote_counterbalance_and_abstention(self):
        case={"cards":[{"id":n,"source_sha256":"a","at":float(n),"source_frame":n*15} for n in (1,2,3)],
              "panels":[{"name":"correct-first","rows":[[1,2,3],[2,1,3]],"expected":[1,2,3]},
                        {"name":"correct-second","rows":[[2,1,3],[1,2,3]],"expected":[1,2,3]},
                        {"name":"missing-state","rows":[[1,1,3],[1,3,3]],"expected":None},
                        {"name":"equal-evidence","rows":[[1,2,3],[1,2,3]],"expected":None}]}
        def score(*rows):
            return h.score_votes(case,[{"schema_valid":r is not None,"actual_reply":{"row":r} if r is not None else None} for r in rows])
        good=score(1,2,0,0)
        self.assertTrue(good["positive_gate"]);self.assertTrue(good["negative_gate"])
        self.assertEqual([x["source_frame"] for x in good["panels"][0]["source_times"]],[15,30,45])
        self.assertFalse(score(2,2,0,0)["swapped_consistency"])
        wrong=score(2,1,0,0)
        self.assertTrue(wrong["swapped_consistency"]);self.assertFalse(wrong["positive_gate"])
        self.assertFalse(score(0,0,0,0)["positive_gate"])
        self.assertFalse(score(1,2,None,0)["negative_gate"])
        self.assertFalse(score(1,2,0,1)["negative_gate"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_actual_silent_box_time_decode_frozen_and_manifest_guard(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"local-fixture.json"
            prepared=h.prepare(out)
            fixture=h.load_fixture(out,prepared["fixture_sha256"])
            case=fixture["cases"][0]
            self.assertEqual(case["ordered"],[3,1,2])
            self.assertEqual([x["source_frame"] for x in case["cards"]],[60,105,15])
            self.assertEqual(len(set(x["sha256"] for x in case["cards"])),3)
            self.assertEqual(len(set(x["sha256"] for x in case["panels"])),4)
            self.assertNotIn("image",json.dumps(prepared).replace("image_sha256",""))
            with self.assertRaises(ValueError): h.prepare(out)
            with self.assertRaises(ValueError): h.load_fixture(out,"0"*64)
            fixture["cases"][0]["cards"][0]["sha256"]="0"*64
            h.write_json(out,fixture)
            with self.assertRaises(ValueError): h.load_fixture(out,h.sha(out.read_bytes()))

    def test_prior_geometry_source_pin_blocks_unknown_content(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"02-shape.mp4").write_bytes(b"not the authorized original synthetic visual source")
            with self.assertRaises(ValueError): h.geometry_case(Path(d))

    def test_comparison_refuses_nonidentical_inputs_and_no_preference(self):
        def receipt(name):
            return dict(fixture_sha256="a",harness_sha256="b",options=h.OPTIONS,
                        model={"tag":name,"digest":h.PINS[name]},model_reverified=True,strict_gate=False,memory={},cases=[])
        a,b=map(receipt,h.PINS)
        self.assertEqual(h.compare(a,b)["preference"],"not assessed")
        self.assertFalse(h.compare(a,b)["creative_quality_proven"])
        for field in ("fixture_sha256","harness_sha256","options"):
            bad=dict(b);bad[field]="different"
            with self.assertRaises(ValueError):h.compare(a,bad)


if __name__=="__main__":
    unittest.main()
