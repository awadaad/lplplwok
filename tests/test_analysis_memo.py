import tempfile
from pathlib import Path
import unittest
from unittest import mock

import numpy as np
from studio.analysis_memo import AnalysisMemo,SourceChanged


class AnalysisMemoTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source=Path(self.temp.name)/"source.mp4"
        self.source.write_bytes(b"fixture source")

    def test_candidate_mutations_never_contaminate_source_observations(self):
        memo=AnalysisMemo()
        initial=dict(motion=np.array([1.,2.,3.]),words=[{"w":"a"}],score=np.ones(3))
        compute=mock.Mock(return_value=initial)
        x,reused=memo.get(memo.source(self.source),"raw",(30,),compute)
        self.assertFalse(reused)
        x["motion"][0]=99
        x["score"][:]=0
        x["bad_windows"]=[(0,1)]
        x["words"][0]["w"]="changed"
        y,reused=memo.get(memo.source(self.source),"raw",(30,),compute)
        self.assertTrue(reused)
        np.testing.assert_array_equal(y["motion"],[1,2,3])
        self.assertNotIn("bad_windows",y)
        self.assertEqual(y["words"][0]["w"],"a")
        y["motion"][1]=20
        z,_=memo.get(memo.source(self.source),"raw",(30,),compute)
        self.assertEqual(z["motion"][1],2)
        compute.assert_called_once()
        memo.clear()
        self.assertEqual(memo.bytes,0)
        self.assertFalse(memo.entries)

    def test_replaced_source_and_mutation_during_compute_rejected(self):
        memo=AnalysisMemo()
        sig=memo.source(self.source)
        self.source.write_bytes(b"changed")
        with self.assertRaises(SourceChanged):
            memo.get(sig,"raw",(),lambda: {})
        with self.assertRaises(SourceChanged):
            memo.source(self.source)
        memo=AnalysisMemo()
        sig=memo.source(self.source)
        def change():
            self.source.write_bytes(b"changed mid-analysis")
            return {}
        with self.assertRaises(SourceChanged):
            memo.get(sig,"raw",(),change)

    def test_config_and_probe_failure_not_shared(self):
        memo=AnalysisMemo()
        sig=memo.source(self.source)
        good=mock.Mock(return_value=[1])
        memo.get(sig,"raw",("old model",),good)
        memo.get(sig,"raw",("new model",),good)
        self.assertEqual(good.call_count,2)
        failed=mock.Mock(return_value=([],[],None))
        for _ in range(2):
            self.assertFalse(memo.get(sig,"speech",(),failed,cacheable=lambda x:bool(x[2]))[1])
        self.assertEqual(failed.call_count,2)

    def test_budget_evicts_and_oversized_value_does_not_cache(self):
        memo=AnalysisMemo(4096)
        sig=memo.source(self.source)
        compute=mock.Mock(return_value=np.zeros(200))
        for kind in ("a","b","c","a"):
            memo.get(sig,kind,(),compute)
            self.assertLessEqual(memo.bytes,memo.max_bytes)
        self.assertEqual(compute.call_count,4)
        value=np.zeros(10000)
        _,hit=memo.get(sig,"large",(),lambda:value)
        self.assertFalse(hit)
        self.assertFalse(any(k[2]=="large" for k in memo.entries))
