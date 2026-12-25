"""Installed explicit sports scene direct gate and separately labeled advice."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from evaluation import sports_scene_admission_review as review,sports_scene_transfer_review as transfer
from studio import references,sports_scene
from evaluation import frozen_sports_scene_policy68


class SportsSceneSafetyTests(unittest.TestCase):
    def test_exact_frozen_policy_transfer_and_fresh_challenger(self):
        raw=Path(frozen_sports_scene_policy68.__file__).read_text(encoding='utf-8')
        core=raw[raw.index('# Common domain terms'):raw.index('\n\ndef direct_admitted')]
        self.assertEqual(hashlib.sha256(core.encode()).hexdigest(),
                         '8e7a8d0c2b7f19ab7d887770f0bc208965bcb4facc7407a17c3d83485719a500')  # pragma: allowlist secret
        prior=json.loads(review.LABELS.with_name('sports_scene_frozen_transfer_results.json').read_bytes())
        self.assertEqual(transfer.evaluate(),prior)
        self.assertFalse(any(v.get('removed_relevant_cases') for v in prior.values()))
        seed=Path(references.__file__).with_name('reference_seed.json').read_bytes();r=review.evaluate(seed)
        c=r['results']['calibration'];h=r['results']['challenger']
        self.assertEqual((c['raw']['false_admits'],c['scene_gate']['false_admits']),(5,2))
        self.assertEqual((h['raw']['positives'],h['raw']['negatives']),(7,19))
        self.assertEqual((h['raw']['correct_first'],h['scene_gate']['correct_first']),(6,6))
        self.assertEqual((h['raw']['correct_top3'],h['scene_gate']['correct_top3']),(6,6))
        self.assertEqual((h['raw']['positive_abstained'],h['scene_gate']['positive_abstained']),(0,0))
        self.assertEqual((h['raw']['false_admits'],h['scene_gate']['false_admits']),(19,5))
        self.assertEqual((h['raw']['correct_slots'],h['raw']['returned_slots'],h['scene_gate']['correct_slots'],h['scene_gate']['returned_slots']),(8,70,8,30))
        self.assertEqual(h['useful_advisory_cases'],5)

    def test_actual_reference_direct_scene_admission_preserves_raw_and_individual(self):
        with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as i:
            self.assertEqual(i.bootstrap_seed(),68)
            query='football penalty';raw=i.retrieve(query,measured=True,scene_filter=False)
            self.assertEqual(len(raw),1);self.assertTrue(raw[0]['title'].startswith('Minicamp day'))
            self.assertEqual(i.retrieve(query,measured=True),[])
            direct,withheld=i.route_measured_scene(query)
            self.assertEqual(direct,[]);self.assertEqual(withheld,raw)
            self.assertEqual(i.retrieve(query,measured=False),i.retrieve(query,measured=False,scene_filter=False))
            self.assertEqual(i.retrieve(raw[0]['title'],measured=True,diverse=False)[0]['key'],raw[0]['key'])
            self.assertTrue(any(x['key']==raw[0]['key'] for x in i.retrieve('American football minicamp practice',measured=True)))
            # Unrelated soundtrack/search terms do not invent scene requirements.
            d,a=i.route_measured_scene('American football practice football penalty',scene_query='American football practice')
            self.assertTrue(any(x['key']==raw[0]['key'] for x in d));self.assertFalse(any(x['key']==raw[0]['key'] for x in a))
            for brief in ('animated music cartoon','general cinematic inspiration','sports highlight','classic car feature'):
                self.assertEqual(i.retrieve(brief,measured=True),i.retrieve(brief,measured=True,scene_filter=False),brief)
            self.assertFalse(sports_scene.direct_admitted('football penalty',{'tags':None,'title':'bad'}))
            owner={'mode':'local-authorized','title':'opaque','aliases':['verified penalty goal'],'profile':{'ai':{'content':'football player scoring'}}}
            self.assertTrue(sports_scene.direct_admitted('penalty',owner))
            self.assertFalse(sports_scene.direct_admitted('penalty',dict(owner,mode='curated-visual-only')))
            self.assertFalse(sports_scene.direct_admitted('penalty',dict(owner,mode='licensed-visual-only')))

    def test_editor_withholds_numeric_prior_but_keeps_real_content_as_advisory(self):
        import editor_ai as editor
        import os
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,'CACHE',root),mock.patch.object(editor,'_search',return_value=[]), \
                 mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}), \
                 mock.patch.object(editor,'_stream_reference_visual',side_effect=AssertionError('no media acquisition')), \
                 mock.patch.object(editor,'measure_clip',side_effect=AssertionError('no media decode')):
                self.assertEqual(editor.bootstrap_reference_knowledge(),68)
                prior={'shot':2.,'palette':'mono','hits':.4}
                p=editor.find_inspiration('football penalty',root,None,topic='football penalty',deep=0)
                self.assertEqual(p['watched'],0);self.assertEqual(p['scene_withheld'],1)
                self.assertFalse(p.get('learned'));self.assertEqual(editor.reference_style(prior,p),prior)
                matches=[x for x in p['reference_profiles'] if x['title'].startswith('Minicamp day')]
                self.assertEqual(len(matches),1);row=matches[0]
                self.assertEqual(row['relevance'],'scene-unestablished lexical advisory')
                self.assertIn('no direct style or pace prior',row['scene_admission'])
                self.assertEqual(set(row['techniques']),{'ai'})
                self.assertEqual(set(row['techniques']['ai']),{'content','sample_times'})
                self.assertEqual(row['techniques']['ai']['content'],'Football players practicing at mini camp')
                self.assertEqual(len(row['techniques']['ai']['sample_times']),9)
                self.assertNotIn('palette',row['techniques']);self.assertNotIn('shot',row['techniques'])
                self.assertEqual(row['provenance']['credit'],'Atlanta Falcons')
                same=editor.find_inspiration('American football minicamp practice',root,None,topic='American football practice',deep=0)
                self.assertGreaterEqual(same['watched'],1)
                matching=[x for x in same['reference_profiles'] if x['title'].startswith('Minicamp day') and x['relevance']=='brief match']
                self.assertTrue(matching);self.assertNotIn('shot',matching[0]['techniques'])
