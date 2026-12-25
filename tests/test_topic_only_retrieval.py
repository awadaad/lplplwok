import unittest
from evaluation import topic_only_retrieval as benchmark


class FrozenTopicOnlyTests(unittest.TestCase):
    def test_exact_frozen_labels(self):
        cases=benchmark.load_manifest()['cases']
        self.assertEqual(len(cases),36)
        self.assertEqual(sum(bool(c['expected']) for c in cases),22)
        self.assertEqual(len({c['id'] for c in cases}),36)

    def test_frozen_mixed_result_reproducibility(self):
        d=benchmark.evaluate();self.assertEqual(d,benchmark.evaluate())
        e,t,f=(d[k]['metrics'] for k in ('expanded','topic','full_brief'))
        self.assertEqual((e['first'],e['top3'],e['negative_false_accept'],e['correct_slots'],e['slots']),(20,20,14,26,103))
        self.assertEqual((t['first'],t['top3'],t['positive_abstain'],t['negative_false_accept'],t['correct_slots'],t['slots']),(17,19,3,8,20,40))
        self.assertEqual((f['first'],f['top3'],f['negative_false_accept']),(16,22,13))
        # Narrow lookup cannot disambiguate names or enforce requested scene exclusions.
        cases={c['id']:c for c in d['topic']['cases']}
        self.assertTrue(cases['t25']['ranked'][0].startswith('After Storm'))
        self.assertIn('Indigo',cases['t26']['ranked'][0])
        self.assertTrue(cases['t32']['ranked'])
