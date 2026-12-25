"""Reproduce the candidate's actual positive and negative evidence, not adoption."""
import hashlib
import json
from pathlib import Path
import unittest
from evaluation import performance_scene_review as review
from evaluation import performance_scene_source_contract as contracts
from evaluation import performance_scene_frozen_runner as frozen_runner


class PerformanceSceneReviewTests(unittest.TestCase):
    def test_exact_frozen_current68_controls_and_scope(self):
        actual=frozen_runner.evaluate_review()
        frozen=json.loads(review.LABELS.with_name('performance_scene_results.json').read_bytes())['results']
        self.assertEqual(actual,frozen)
        self.assertEqual(hashlib.sha256(Path(review.__file__).read_bytes()).hexdigest(),
                         '65a1aa5346bbf4e6f0c533d32e3dee198e5e515f8e589832a9754ba239ef90f9')  # pragma: allowlist secret
        a,b=actual['metrics']['baseline'],actual['metrics']['candidate']
        self.assertEqual((a['false_admits'],b['false_admits']),(13,0))
        self.assertEqual((a['correct_first'],b['correct_first'],a['correct_top3'],b['correct_top3']),(14,14,14,14))
        self.assertEqual(a['correct_slots'],b['correct_slots'])
        self.assertTrue(all(not c['activated'] and c['unchanged'] for c in actual['controls']))
        self.assertFalse(any(c['relevant_removed'] for c in actual['cases']))
        self.assertEqual(actual['actual_rap_positive_sources'],0)

    def test_exact_adverse_source_contract_is_blocked_not_hidden(self):
        r=contracts.evaluate()
        frozen=json.loads(review.LABELS.with_name('performance_scene_source_contract_results.json').read_bytes())
        self.assertEqual(r,frozen)
        self.assertEqual((r['passed'],r['total']),(11,15))
        self.assertEqual({e['id'] for e in r['cases'] if not e['correct']},
                         {'source_soundtrack_clause','source_negated_rap','owner_soundtrack_not_subject','visual_negation'})

    def test_exact_historical_transfer(self):
        r=frozen_runner.evaluate_transfer()
        frozen=json.loads(review.LABELS.with_name('performance_scene_transfer_results.json').read_bytes())['results']
        self.assertEqual(r,frozen)
        self.assertTrue(r['original49_61']['identical'])
        self.assertTrue(all(x['baseline']==x['candidate'] and not x['lost_relevant_queries'] for x in r['original22'].values()))
        h=r['original68']['challenger']
        self.assertEqual((h['baseline']['false_admits'],h['candidate']['false_admits']),(3,2))
        self.assertEqual((h['baseline']['correct_first'],h['candidate']['correct_first']),(6,6))
        self.assertFalse(any(x['lost_relevant_cases'] for x in r['original68'].values()))

    def test_no_production_route_imports_rejected_candidate(self):
        for path in ('editor_ai.py','studio/references.py','studio/sports_scene.py'):
            self.assertNotIn('performance_scene_review',(review.ROOT/path).read_text(encoding='utf-8'))
