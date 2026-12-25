"""Actual cut cache/clock controls and pinned optional detector replay."""
from fractions import Fraction
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from studio import cut_evidence
from evaluation import scenedetect_audit as audit


class CacheAndNativeClockControls(unittest.TestCase):
    def test_exact_cache_config_incomplete_and_mutated_source_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'local.bin';source.write_bytes(b'aaaaaaaa')
            cache=root/'cuts'
            key=lambda:{'algorithm':'one','decoder':'first'}
            calls=[]
            def actual(path,dur):
                calls.append((path,dur));return [1.],True
            first=cut_evidence.report_cached(source,10.,cache,key,actual)
            self.assertEqual(first,[1.])
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,key,actual),[1.])
            self.assertEqual(len(calls),1)
            changed=lambda:{'algorithm':'two','decoder':'first'}
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,changed,lambda *a:([2.],True)),[2.])
            for i in range(2):
                self.assertEqual(cut_evidence.report_cached(source,10.,cache,lambda:{'algorithm':'partial'},
                                    lambda *a:(calls.append('partial') or [3.],False)),[3.])
            self.assertEqual(calls.count('partial'),2)
            # Same path/size/mtime replacement. Digest, not stat/time alone.
            before=source.stat()
            source.write_bytes(b'bbbbbbbb');os.utime(source,ns=(before.st_atime_ns,before.st_mtime_ns))
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,key,lambda *a:([4.],True)),[4.])
            def mutate(path,dur):
                path.write_bytes(b'cccccccc');os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns));return [5.],True
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,lambda:{'algorithm':'mutating'},mutate),[])
            cfg=mock.Mock(side_effect=[{'v':1},{'v':2}])
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,cfg,lambda *a:([5.],True)),[])

    def test_native_clock_contiguous_count_zero_origin_and_tail_in_range_only(self):
        class F:
            def __init__(self,n):self.n=n
            def get_frames(self):return self.n
        def proc(start=0,ticks=(0,2,4,8),fmt='0.000000'):
            return SimpleNamespace(returncode=0,stdout=json.dumps({'streams':[{'time_base':'1/10','start_pts':start}],
                'format':{'start_time':fmt},'frames':[{'best_effort_timestamp':t} for t in ticks]}).encode())
        clock=cut_evidence.native_frame_clock('fixture',.6,'ffprobe',lambda *a,**k:proc())
        self.assertEqual(clock,(Fraction(1,10),[0,2,4,8]))
        # Last decoded tick .8 exceeds declared duration .6; earlier exact
        # cut .2 remains, later .8 cannot extend the usable timeline.
        self.assertEqual(cut_evidence.map_scene_boundaries([(F(0),F(1)),(F(1),F(3)),(F(3),F(4))],clock,.6),[.2])
        for bad in ([(F(0),F(1)),(F(1),F(3))],[(F(0),F(1)),(F(2),F(4))],[(F(1),F(4))],[(F(0),F(5))]):
            self.assertIsNone(cut_evidence.map_scene_boundaries(bad,clock,.6))
        self.assertIsNone(cut_evidence.map_scene_boundaries([(F(0),F(4))],None,.6))
        for bad in (proc(start=5,ticks=(5,7,9),fmt='.5'),proc(ticks=(0,2,2,4)),proc(ticks=(0,2,None,4)),proc(fmt='N/A')):
            self.assertIsNone(cut_evidence.native_frame_clock('fixture',.6,'ffprobe',lambda *a,**k:bad))

    def test_actual_same_size_same_ns_cache_replacement_fresh(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td, mock.patch.object(e,'CACHE',Path(td)/'cache'):
            r=audit.cache_control(Path(td),e,audit.load_labels()['cache_control'])
        self.assertFalse(r['stale_reproduced'])
        self.assertEqual(r['first_cached'],[3.])
        self.assertEqual(r['replacement_cached'],[])
        self.assertEqual(r['replacement_fresh'],[])
        self.assertNotEqual(r['first_sha256'],r['second_sha256'])

    def test_short_gate_and_explicit_disable_remain_unchanged(self):
        import editor_ai as e
        with mock.patch.object(e,'ensure_pkg',side_effect=AssertionError('short gate must avoid optional detector')):
            self.assertEqual(e.scene_cuts('fixture',8.),[])
        with mock.patch.dict(os.environ,EDITOR_SCENES='off'),mock.patch.object(e,'ensure_pkg',side_effect=AssertionError('disabled')):
            self.assertEqual(e.scene_cuts('fixture',30.),[])


@unittest.skipUnless(importlib.util.find_spec('scenedetect'),'Optional pinned PySceneDetect audit runtime not installed')
class ActualPinnedDetectorControls(unittest.TestCase):
    def test_actual_fixed_cfr_vfr_replay_and_baseline_preserved(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);actual=audit.run(e,root)
        baseline=json.loads((audit.ROOT/'evaluation'/'scenedetect_audit_baseline.json').read_bytes())['results']
        corrected=json.loads((audit.ROOT/'evaluation'/'scenedetect_audit_corrected.json').read_bytes())['results']
        self.assertEqual(actual['aggregate'],corrected['aggregate'])
        self.assertEqual(actual['aggregate']['production_union']['matched'],16)
        self.assertEqual(baseline['aggregate']['production_union']['matched'],15)
        self.assertEqual(actual['aggregate']['production_union']['unmatched'],9)
        self.assertEqual(baseline['aggregate']['production_union']['unmatched'],15)
        self.assertTrue(all(x['events']['dense']==y['events']['dense'] for x,y in zip(actual['fixtures'],baseline['fixtures'])))
        self.assertTrue(all(x['events']==y['events'] for x,y in zip(actual['fixtures'],corrected['fixtures'])))
        vfr=next(f for f in actual['fixtures'] if f['id']=='long_vfr')
        self.assertEqual(vfr['events']['adaptive_production'],[1.8,6.,8.4,11.6,13.6,17.6])
        self.assertEqual(vfr['metrics']['production_union']['matched'],6)
        self.assertEqual(vfr['scope_probe']['unsafe_false_admits'],0)
        self.assertFalse(actual['stale_cache_control']['stale_reproduced'])
        self.assertTrue(baseline['stale_cache_control']['stale_reproduced'])
