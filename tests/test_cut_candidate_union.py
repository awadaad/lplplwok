"""Frozen experiment and algorithm contracts; no media or network use in tests."""
import json
from pathlib import Path
import unittest
from unittest import mock
import numpy as np

from evaluation import cut_candidate_union as c


class CutCandidateUnionTests(unittest.TestCase):
    @staticmethod
    def recorded():
        return json.loads(Path(c.__file__).with_name('cut_candidate_union_results.json').read_text())

    def test_exact_locked_calibration_and_negative_result(self):
        with mock.patch('subprocess.Popen',side_effect=AssertionError('unexpected render')), \
             mock.patch('socket.create_connection',side_effect=AssertionError('unexpected network')):
            labels=c.labels();r=self.recorded()
            self.assertEqual(r['preregistration_sha256'],c.PIN)
            self.assertEqual(r['raw_media_retained'],0)
            for k in ('calibration','held_out','ambiguity_pairs'):
                self.assertEqual([x['case'] for x in r['rows'][k]],labels[k])
            setting,selection=c.select(r['rows']['calibration'],labels)
            self.assertEqual(selection,r['selection'])
            self.assertFalse(selection['winner_found'])
            self.assertEqual((len(selection['grid']),sum(x['qualifies'] for x in selection['grid']),selection['minimum_hits']),(18,0,17))
            self.assertEqual(setting,(.88,.67,12))
            for k,e in r['evaluations'].items():
                self.assertEqual(json.loads(json.dumps(c.evaluated(r['rows'][k],setting))),e)

    def test_union_keeps_two_neighboring_events_from_same_detector(self):
        u=c.union({'scenedetect_adaptive3':[20,22,55],'actual_dense30':[20,21,56],'actual_hist10':[21,54,93]})
        self.assertEqual([x['frame'] for x in u],[20,22,55,93])
        self.assertEqual(u[0]['proposals']['actual_dense30'],20)
        self.assertEqual(u[1]['proposals']['actual_dense30'],21)
        self.assertEqual(u[-1]['anchor'],'actual_hist10')
        self.assertEqual(sum('actual_hist10' in x['proposals'] for x in u),3)

    def test_normalized_pattern_and_ambiguity_pair_cannot_prove_author_intent(self):
        a=np.arange(3600,dtype=np.float32).reshape(90,40)%180;b=a*.7+11
        self.assertAlmostEqual(c.texture_ncc(a,b),1.,places=5)
        self.assertIsNone(c.texture_ncc(a,np.zeros_like(a)))
        r=self.recorded()
        for p,(x,y) in zip(r['ambiguity_pairs'],zip(r['rows']['ambiguity_pairs'][::2],r['rows']['ambiguity_pairs'][1::2])):
            self.assertTrue(p['same_encoded'] and p['same_decoded'] and p['same_decisions'])
            self.assertEqual(x['encoded_sha256'],y['encoded_sha256'])
            self.assertEqual(x['decoded_gray_sha256'],y['decoded_gray_sha256'])
            self.assertEqual(x['candidates'],y['candidates'])
            self.assertNotEqual(x['case']['hard'],y['case']['hard'])
        self.assertEqual(r['ambiguity_pairs'][0]['decisions'][0]['decision'],'ambiguous_retained_structure')
        self.assertEqual(r['ambiguity_pairs'][1]['decisions'][0]['decision'],'supported_hard_candidate')

    def test_fresh_tradeoff_and_exact_original_frozen_transfer(self):
        r=self.recorded();fresh=r['evaluations']['held_out']['metrics'];prior=r['evaluations']['prior_held_out_transfer']['metrics']
        self.assertEqual((fresh['union']['hard_hits'],fresh['union']['hard_false'],fresh['supported']['hard_hits'],fresh['supported']['hard_false']),(44,24,38,6))
        self.assertEqual((prior['union']['hard_hits'],prior['union']['hard_false'],prior['supported']['hard_hits'],prior['supported']['hard_false']),(28,14,26,4))
        old=json.loads(c.PRIOR.read_text());encoded={x['id']:x['encoded_sha256'] for x in old['rows']}
        transfer=r['rows']['prior_calibration_transfer']+r['rows']['prior_held_out_transfer']
        self.assertEqual({x['case']['id']:x['encoded_sha256'] for x in transfer},encoded)
        self.assertEqual(fresh['supported']['transition_hits'],0)
        self.assertGreater(fresh['supported']['edited_abstain'],fresh['union']['edited_abstain'])
        self.assertGreater(fresh['supported']['false_raw_admits'],0)


if __name__=='__main__':unittest.main()
