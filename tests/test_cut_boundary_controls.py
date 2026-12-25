"""Locked labels/results and scoring contracts; does not launch a media program."""
import json
from pathlib import Path
import unittest
from unittest import mock

from evaluation import cut_boundary_controls as c


class CutBoundaryControlTests(unittest.TestCase):
    def test_locked_controls_and_exact_all_method_results(self):
        with mock.patch('subprocess.Popen', side_effect=AssertionError('unexpected subprocess')), \
             mock.patch('socket.create_connection', side_effect=AssertionError('unexpected network')):
            labels=c.controls()
            report=json.loads(Path(c.__file__).with_name('cut_boundary_controls_results.json').read_text())
            self.assertEqual(report['preregistration_sha256'],c.MANIFEST_SHA)
            self.assertEqual(report['raw_media_retained'],0)
            self.assertEqual(len(report['rows']),22)
            cases=labels['calibration']+labels['held_out']
            self.assertEqual([r['id'] for r in report['rows']],[x['id'] for x in cases])
            for row,case in zip(report['rows'],cases):
                self.assertEqual(row['truth_frames'],case['hard'])
                self.assertEqual(row['truth_transitions'],case['transitions'])
                self.assertEqual(set(row['methods']),{m['id'] for m in labels['methods']})
                for name,r in row['methods'].items():
                    self.assertTrue(r['available'],(row['id'],name))
                    score=c.assess(r['predicted_frames'],case,r['scope'])
                    # Stored JSON lists vs live tuples have equivalent serialization.
                    self.assertEqual(json.loads(json.dumps(score)),{k:r[k] for k in score})
                    self.assertLessEqual(r['strict_hits'],r['hard_hits'])
            for split,methods in report['summary'].items():
                for name,s in methods.items():
                    self.assertEqual(c.summarize([r for r in report['rows'] if r['split']==split],name),s)

    def test_matching_event_does_not_count_twice_or_turn_transition_into_hard_cut(self):
        score=c.assess([48,50,53,78,79,105],dict(frames=120,hard=[50],transitions=[[75,85]]))
        self.assertEqual(score['hard_hits'],1)
        self.assertEqual(score['strict_hits'],1)
        self.assertEqual(score['transition_hits'],1)
        self.assertEqual(score['hard_false'],[48,53,105])
        self.assertEqual(score['transition_event_frames'],[78,79])

    def test_unsampled_truth_is_not_a_measured_miss_or_unedited_work(self):
        score=c.assess([],dict(frames=2250,hard=[600,780,1410,1530],transitions=[]),[(0,12),(31.5,43.5),(63,75)])
        self.assertEqual(score['sampled_hard_truth'],0)
        self.assertEqual(score['unsampled_hard_truth'],4)
        self.assertEqual(score['hard_misses'],[])
        self.assertTrue(score['edited_work'])
        self.assertFalse(score['detector_positive'])
        self.assertFalse(score['genuine_event_found'])

    def test_frozen_real_tradeoffs_and_explicit_scope(self):
        report=json.loads(Path(c.__file__).with_name('cut_boundary_controls_results.json').read_text())
        m=report['summary']['held_out']
        self.assertEqual((m['actual_sparse_curated']['hard_hits'],m['actual_sparse_curated']['full_hard_truth'],m['actual_sparse_curated']['unsampled_hard_truth']),(18,29,4))
        self.assertEqual((m['scenedetect_adaptive15']['hard_hits'],m['scenedetect_adaptive15']['hard_false']),(23,9))
        self.assertEqual((m['scenedetect_adaptive3']['hard_hits'],m['scenedetect_adaptive3']['hard_false']),(27,14))
        self.assertTrue(all(x['false_raw_admits']==3 and x['transition_hits']==0 and x['transition_truth']==2 for x in m.values()))
        row={r['id']:r for r in report['rows']}
        self.assertEqual(row['h02']['methods']['actual_hist10']['hard_hits'],0)
        self.assertEqual(row['h02']['methods']['scenedetect_adaptive15']['hard_hits'],4)
        self.assertEqual(row['h07']['methods']['scenedetect_adaptive15']['hard_hits'],4)
        self.assertEqual(row['h07']['methods']['scenedetect_adaptive3']['hard_hits'],8)
        self.assertEqual(row['h12']['methods']['actual_sparse_curated']['unsampled_hard_truth'],4)


if __name__=='__main__':unittest.main()
