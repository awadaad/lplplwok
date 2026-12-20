import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from studio.competition import direction, compare_sheets, rank
from studio.runtime import digest, check_manifest
from studio.timing import anchor, frame_counts, align


class Tests(unittest.TestCase):
    def test_cumulative_rounding(self):
        for fps in (24,30,60,120):
            durations = [.137,.195,.309,.245]*35
            counts = frame_counts(durations,fps)
            self.assertLessEqual(max(abs(np.cumsum(counts)-np.cumsum(durations)*fps)),.500001)
        with self.assertRaises(ValueError):
            frame_counts([.001]*3,30)

    def test_anchor(self):
        for fps in (24,30,60):
            speed = np.linspace(.6,1.4,fps)
            tau = np.r_[0,np.cumsum(speed[:-1])/fps]
            target = tau[fps//2]+.03
            mapped, v = anchor(tau,speed,fps,target,.5)
            self.assertAlmostEqual(mapped[fps//2],target)
            self.assertEqual(mapped[-1],tau[-1])
            self.assertTrue(np.all(v>0))
            self.assertIsNone(anchor(tau,speed,fps,.99,.1))

    def test_detector_integration(self):
        shot = dict(s=3,src=0,span=1,dur=1,t0=2,ramp=True)
        args = ([shot],['test'],[dict(duration=5,fps=30)],dict(beats=[2.5]),30,
                lambda *args,**kw:[(3.5,1)])
        align(*args)
        self.assertEqual(shot['_anchor'],(.5,.5))
        shot['hits']=[(.5,'rewind')]
        align(*args)
        self.assertNotIn('_anchor',shot)

    def test_reject_tool_injection(self):
        first = dict(pace=.4,qc={'notes':[]})
        for invalid in [None, [], {'pace':'fast','intent':'ok','cmd':'x'}, {'pace':{},'intent':'x'}]:
            self.assertEqual(direction(first,'',lambda _:invalid)['source'],'timing heuristic')
        self.assertEqual(direction(first,'',lambda _:dict(pace='fast',intent='rise'))['pace'],'fast')

    def test_judge_schema(self):
        result = dict(sheet=__file__)
        for answer in (True,0,'2',3):
            self.assertIsNone(compare_sheets(result,result,'',lambda *a,**k:dict(winner=answer,reason='test')))
        self.assertEqual(compare_sheets(result,result,'',lambda *a,**k:dict(winner=2,reason='test'))['winner'],2)

    def test_silence(self):
        m = dict(silent=False,av_length_gap_s=.01,video_error_s=0,over_full_scale=0,
                 faults_s=dict(black=[],frozen=[],flashcut=[],repeat=[],soft=[]),near_static_s=[])
        self.assertLess(rank(m),rank(dict(m,silent=True)))

    def test_blob_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            blob = root/'blobs'/'data'
            blob.parent.mkdir()
            blob.write_bytes(b'abc')
            key = digest(blob)
            blob = blob.rename(blob.parent/('sha256-'+key))
            layer = dict(size=3,digest='sha256:'+key,mediaType='application/vnd.ollama.image.model')
            path = root/'manifests/registry.ollama.ai/library/test/1'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(config=layer,layers=[layer])))
            check_manifest('test:1',root,digest(path))
            blob.write_bytes(b'abd')
            with self.assertRaises(ValueError):
                check_manifest('test:1',root,digest(path))

    def test_reference_inventory(self):
        from reference_benchmark import reference_records
        records = reference_records()
        expected = (57,2224) if Path('refdb.json').exists() else (6,240)
        self.assertEqual((len(records),sum(len(r['cuts']) for r in records.values())),expected)
        for r in records.values():
            times = [c['t'] for c in r['cuts']]
            self.assertEqual(times,sorted(times))
            self.assertTrue(all(0 <= t <= r['dur'] for t in times))
