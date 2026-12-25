"""Reproduce the failed short-duration activation gate; never adopt by score."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from evaluation import scenedetect_short_gate as audit


class ArchivedShortGate(unittest.TestCase):
    def test_exact_negative_transfer_retained(self):
        r=json.loads((audit.ROOT/'evaluation'/'scenedetect_short_results.json').read_bytes())['results']
        self.assertEqual(r['labels_sha256'],audit.LABELS_SHA)
        self.assertFalse(r['gate_passed']);self.assertFalse(r['production_activated'])
        a,b=r['aggregate']['baseline'],r['aggregate']['candidate']
        self.assertEqual((a['matched'],b['matched'],a['unmatched'],b['unmatched']),(16,18,9,12))
        self.assertEqual((a['safe_window_excludes'],b['safe_window_excludes']),(30,42))
        self.assertEqual({k for k,v in r['gate'].items() if not v},
                         {'no_lost_previously_matched','no_added_safe_excludes','no_added_unmatched_events'})
        negative=next(f for f in r['results'] if f['id']=='negative_grade_wipe')
        self.assertEqual((negative['baseline_scope']['safe_false_excludes'],negative['candidate_scope']['safe_false_excludes']),(4,16))
        micro=next(f for f in r['results'] if f['id']=='landscape60_micro')
        self.assertEqual(micro['lost_previously_matched'],[3.0166666666666666])


@unittest.skipUnless(importlib.util.find_spec('scenedetect'),'Optional pinned PySceneDetect audit runtime not installed')
class ActualShortGateControls(unittest.TestCase):
    def test_actual_independent_replay_preserves_failed_gate(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            r=audit.run(e,Path(td))
        archived=json.loads((audit.ROOT/'evaluation'/'scenedetect_short_results.json').read_bytes())['results']
        self.assertEqual(r['aggregate'],archived['aggregate'])
        self.assertTrue(all(x['candidate_union_events']==y['candidate_union_events'] for x,y in zip(r['results'],archived['results'])))
        self.assertFalse(r['gate_passed']);self.assertFalse(r['production_activated'])
        self.assertFalse(r['gate']['no_added_safe_excludes'])
        self.assertFalse(r['gate']['no_lost_previously_matched'])
