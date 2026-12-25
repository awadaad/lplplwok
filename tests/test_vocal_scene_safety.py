"""Installed unavailable-scene guard; no arbitrary source eligibility."""
import hashlib
import json
import tempfile
from pathlib import Path
import unittest
from unittest import mock
from evaluation import performance_scene_review as old_review
from evaluation import vocal_scene_safety as safety
from evaluation import frozen_scene_trigger_precision_policy as previous
from studio import references,sports_scene,vocal_scene


class VocalSceneSafetyTests(unittest.TestCase):
    def test_exact_frozen_controls_production_gate(self):
        r=safety.evaluate()
        frozen=json.loads((safety.ROOT/'evaluation'/'vocal_scene_safety_results.json').read_bytes())['results']
        self.assertEqual(r,frozen)
        self.assertEqual(hashlib.sha256(Path(previous.__file__).read_bytes()).hexdigest(),
                         '982e6bd924f92b3cda50f1cc62f5162e666f424dbafcd15921babe6338858bf1')  # pragma: allowlist secret
        a,b=r['metrics']['baseline'],r['metrics']['installed']
        self.assertEqual((a['false_admits'],b['false_admits']),(13,0))
        self.assertEqual((a['correct_first'],b['correct_first'],a['correct_top3'],b['correct_top3']),(14,14,14,14))
        self.assertEqual(a['correct_slots'],b['correct_slots'])
        self.assertFalse(any(c['relevant_removed'] for c in r['cases']))
        self.assertTrue(all(c['unchanged'] and not c['activated'] for c in r['controls']))
        self.assertEqual(r['actual_rap_positive_sources'],0)

    def test_no_unreviewed_future_source_can_cast_direct_numeric_vote(self):
        r=safety.evaluate()
        self.assertEqual(len(r['synthetic_unverified']),15)
        self.assertFalse(any(c['admitted'] for c in r['synthetic_unverified']))
        self.assertEqual(vocal_scene.APPROVED_SOURCE_BINDINGS,frozenset())
        # A plausible-looking title or even a forged binding cannot activate
        # any future source until an actually verified admission is built.
        example={'mode':'curated-visual-only','key':'curated:'+'1'*64,'title':'Rap concert',
                 'tags':['rapper performing'],'profile':{'dur':12.,'shot':1.,'ai':{'content':'Rapper holding microphone on stage','sample_times':[1.,2.,3.]}}}
        with mock.patch.object(vocal_scene,'APPROVED_SOURCE_BINDINGS',frozenset({example['key']})):
            self.assertFalse(sports_scene.direct_admitted('rapper performing on stage',example))
        self.assertTrue(sports_scene.direct_admitted('cinematic music video visual styling',example))

    def test_same_predeclared_intent_parser_and_lookup_scope(self):
        d=old_review.load_labels()
        queries=[x['brief'] for x in d['cases']]+d['unchanged_generic_controls']
        self.assertTrue(all(vocal_scene.explicit_vocal_scene(q)==old_review.explicit_vocal_scene(q) for q in queries))
        with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as idx:
            self.assertEqual(idx.bootstrap_seed(),68)
            q='classic cars driving on city streets'
            lookup=q+' rapper performing on stage'
            direct,advisory=idx.route_measured_scene(lookup,scene_query=q)
            self.assertTrue(any(x['title'].startswith('Lowrider film') for x in direct))
            denied,advisory2=idx.route_measured_scene(lookup,scene_query='rapper performing on stage')
            self.assertEqual(denied,[])
            self.assertTrue(any(x['title'].startswith('Lowrider film') for x in advisory2))

    def test_real_editor_explicit_absent_rap_is_content_only(self):
        import editor_ai as editor
        import os
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,'CACHE',root),mock.patch.object(editor,'_search',return_value=[]), \
                 mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}), \
                 mock.patch.object(editor,'_stream_reference_visual',side_effect=AssertionError('no media acquisition')), \
                 mock.patch.object(editor,'measure_clip',side_effect=AssertionError('no media decode')):
                self.assertEqual(editor.bootstrap_reference_knowledge(),68)
                q='Footage of a rapper recording vocals at a studio microphone'
                prior={'shot':2.,'palette':'mono','hits':.4}
                r=editor.find_inspiration(q,root,None,topic=q,deep=0)
                self.assertEqual(r['watched'],0)
                self.assertGreater(r['scene_withheld'],0)
                self.assertFalse(r.get('learned'))
                self.assertEqual(editor.reference_style(prior,r),prior)
                rows=[x for x in r['reference_profiles'] if x['relevance']=='scene-unestablished lexical advisory']
                self.assertTrue(rows)
                self.assertTrue(all(set(e['techniques'])<={'ai'} and 'no direct style or pace prior' in e['scene_admission'] for e in rows))
                q='Two uniformed officials performing on drums'
                r=editor.find_inspiration(q,root,None,topic=q,deep=0)
                self.assertTrue(any(x['title'].startswith('Japan–South Korea') and x['relevance']=='brief match' for x in r['reference_profiles']))
