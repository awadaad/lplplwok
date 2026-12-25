import unittest
from evaluation import routing_transfer61 as transfer

class FrozenTransfer61Tests(unittest.TestCase):
    def test_exact_frozen_seed_labels_and_policy(self):
        data,seed=transfer.load_manifest()
        self.assertEqual(len(seed),61)
        self.assertEqual(len(data['cases']),28)
        self.assertEqual(sum(bool(c['expected_direct_ids']) for c in data['cases']),16)

    def test_mixed_transfer_result_is_reproducible_without_recalibration(self):
        d=transfer.evaluate();self.assertEqual(d,transfer.evaluate())
        e,t,s,r=(d[k]['metrics'] for k in ('expanded_lexical','topic_lexical','strict','routed'))
        self.assertEqual((e['first'],e['top3'],e['negative_false_admit'],e['correct_slots'],e['slots']),(14,15,11,17,70))
        self.assertEqual((t['first'],t['top3'],t['negative_false_admit'],t['correct_slots'],t['slots']),(13,13,5,16,38))
        self.assertEqual((s['first'],s['top3'],s['positive_abstain'],s['negative_false_admit']),(6,6,9,0))
        self.assertEqual((r['first'],r['top3'],r['positive_abstain'],r['negative_false_admit'],r['correct_slots'],r['slots']),(2,2,13,0,2,6))
        self.assertEqual((r['no_direct_recovered_useful_topic_advisory'],r['no_direct_with_advisory_label'],r['useful_topic_advisory_slots'],r['topic_advisory_slots']),(15,25,17,27))
        self.assertEqual((d['new_work_count'],d['new_works_with_observed_text']),(12,0))
