"""Recovered activation repair; predeclared labels, no network/model/media."""
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from evaluation import scene_trigger_recovery as recovery
from evaluation import frozen_original22_lexical as old22
from evaluation.semantic_retrieval import CALIBRATION,HELD_OUT
from studio import references,sports_scene


class SceneTriggerRecoveryTests(unittest.TestCase):
    def test_exact_frozen_recovery_controls(self):
        actual=recovery.evaluate()
        stored=json.loads(recovery.LABELS.with_name('scene_trigger_recovery_results.json').read_bytes())['results']
        self.assertEqual(actual,stored)
        old,new=actual['metrics']['previous'],actual['metrics']['corrected']
        self.assertEqual((old['false_admits'],new['false_admits']),(5,1))
        self.assertEqual((old['correct_first'],new['correct_first'],old['correct_top3'],new['correct_top3']),(11,11,11,11))
        self.assertEqual(old['positive_abstained'],new['positive_abstained'])
        self.assertEqual(old['correct_slots'],new['correct_slots'])
        self.assertFalse(any(c['lost_relevant'] for c in actual['cases']))
        self.assertTrue(all(c['unchanged'] for c in actual['unrelated_controls'].values()))
        self.assertTrue(actual['historic49_61']['unchanged'])

    def test_historical_original22_baseline_retained_new_direct_admission(self):
        a=old22.evaluate();b=old22.evaluate(policy=sports_scene)
        self.assertEqual(a['calibration'],b['calibration'])
        old,new=a['held_out']['metrics'],b['held_out']['metrics']
        self.assertEqual((old['correct_first'],new['correct_first'],old['hit3'],new['hit3']),(5,5,6,6))
        self.assertEqual((old['wrong_first'],new['wrong_first'],old['negative_false_accept'],new['negative_false_accept']),(14,13,8,7))
        for (_,labels),x,y in zip(HELD_OUT,a['held_out']['ranking'],b['held_out']['ranking']):
            self.assertFalse((set(x)-set(y))&set(labels))
        self.assertEqual(hashlib.sha256((recovery.ROOT/'evaluation'/'semantic_retrieval.py').read_bytes()).hexdigest(),
                         '9c8e5b57802424ed832a297ed52a0826077eb2d8d63d6bb51557fa4c7209b30e')  # pragma: allowlist secret

    def test_historical68_labels_and_raw_unchanged(self):
        result=recovery.evaluate()['historic68']
        c,h=result['calibration'],result['challenger']
        self.assertEqual((c['previous']['false_admits'],c['corrected']['false_admits']),(2,1))
        self.assertEqual((h['previous']['false_admits'],h['corrected']['false_admits']),(5,3))
        self.assertEqual((h['previous']['correct_first'],h['corrected']['correct_first']),(6,6))
        self.assertEqual((h['previous']['correct_slots'],h['corrected']['correct_slots']),(8,8))
        self.assertEqual(c['lost_relevant']+h['lost_relevant'],[])

    def test_real_editor_no_incompatible_numeric_prior_or_media(self):
        import editor_ai as editor
        import os
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,'CACHE',root),mock.patch.object(editor,'_search',return_value=[]), \
                 mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}), \
                 mock.patch.object(editor,'_stream_reference_visual',side_effect=AssertionError('no media acquisition')), \
                 mock.patch.object(editor,'measure_clip',side_effect=AssertionError('no media decode')):
                self.assertEqual(editor.bootstrap_reference_knowledge(),68)
                q='WNBA foul-shot sequence with swishes at the free throw line'
                prior={'shot':2.,'palette':'mono','hits':.4}
                r=editor.find_inspiration(q,root,None,topic=q,deep=0)
                self.assertEqual(r['watched'],0)
                self.assertGreater(r['scene_withheld'],0)
                self.assertFalse(r.get('learned'))
                self.assertEqual(editor.reference_style(prior,r),prior)
                for e in r['reference_profiles']:
                    if e['relevance']=='scene-unestablished lexical advisory':
                        self.assertTrue(set(e['techniques'])<={'ai'})
                q='Hoop supporters filling New York city streets'
                r=editor.find_inspiration(q,root,None,topic=q,deep=0)
                self.assertTrue(any(x['title'].startswith("Let's Go Knicks") and x['relevance']=='brief match' for x in r['reference_profiles']))
