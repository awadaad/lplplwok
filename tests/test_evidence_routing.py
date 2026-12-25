import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evaluation import evidence_routing
from studio import references,reference_admission


class EvidenceRoutingTests(unittest.TestCase):
    def test_locked_improvement_and_recall_tradeoff(self):
        d=evidence_routing.evaluate()
        self.assertEqual(d,evidence_routing.evaluate())
        r=d['routed']['metrics'];b=d['expanded_lexical']['metrics'];s=d['strict']['metrics'];n=d['topic_lexical']['metrics']
        self.assertEqual((r['positive'],r['negative']),(16,14))
        self.assertEqual((b['first'],b['negative_false_admit']),(16,14))
        self.assertEqual((n['first'],n['negative_false_admit']),(14,10))
        self.assertEqual((s['first'],s['negative_false_admit']),(14,9))
        self.assertEqual((r['first'],r['top3'],r['positive_abstain'],r['negative_false_admit']),(11,11,5,0))
        self.assertEqual((r['correct_slots'],r['slots']),(19,19))
        self.assertEqual((r['no_direct_recovered_useful_topic_advisory'],r['no_direct_with_useful_advisory_label']),(15,16))
        self.assertTrue(all(c['first'] for c in d['routed']['cases'] if c['scope']=='style'))

    def test_uncertainty_and_content_restriction_not_title_proof(self):
        with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'db') as idx:
            self.assertEqual(idx.bootstrap_seed(),49)
            example=idx.route_style('celebrity astronomy',topic='Lucas Brunelle',brief='Portrait of Lucas Brunelle',subject='Lucas Brunelle')
            self.assertEqual(example['kind'],'unverified entity/identity')
            self.assertEqual(example['matched'],[])
            self.assertTrue(example['advisory']);self.assertEqual(example['advisory'][0]['title'],'Biking the Great Wall (no audio)')
            excluded=idx.route_style('penguin wildlife',topic='penguins',brief='Use only underwater footage of penguins')
            self.assertEqual(excluded['kind'],'unverified scene restriction')
            self.assertEqual(excluded['matched'],[])
            self.assertTrue(excluded['advisory'])
            style=idx.route_style('typography',topic='typography',brief='Style-only inspiration, no flashes')
            self.assertEqual(style['kind'],'explicit style-only')
            self.assertEqual(style['matched'][0]['title'],'Harir, a modern Arabic typeface')

    def test_advisory_projection_never_contains_numeric_effect_pace_or_color_prior(self):
        example=dict(shot=.4,bw=.8,lum=45,sat=32,bpm=155,cut_density=2.4,palette='mono',
                     ai=dict(content='test observation',color='warm',flash=.9,zoom=.8,
                             sample_progression=['a','b','c'],effects=['cut']))
        p=reference_admission.advisory_profile(example)
        self.assertEqual(p,{'ai':{'content':'test observation','color':'warm','sample_progression':['a','b','c'],'effects':['cut']}})
        self.assertEqual(reference_admission.advisory_profile({'shot':.4}),{})

    def test_runtime_keeps_advisory_audit_and_no_numeric_style_influence(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,'CACHE',root),mock.patch.object(editor,'DATA',root), \
                 mock.patch.object(editor,'_search',return_value=[]), \
                 mock.patch.object(editor,'measure_clip',side_effect=AssertionError('no media in this test')), \
                 mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}):
                self.assertEqual(editor.bootstrap_reference_knowledge(),49)
                r=editor.find_inspiration('cycling',root,None,topic='Lucas Brunelle',deep=0,
                    extra_queries=['cycling action motion'],reference_brief='Portrait of Lucas Brunelle',
                    requested_subject='Lucas Brunelle')
                s=editor.find_inspiration('typography',root,None,topic='typography',deep=0,
                    reference_brief='Style-only inspiration for typography, no captions')
            self.assertEqual(r['watched'],0);self.assertFalse(r.get('learned',False))
            self.assertGreater(r['reference_advisory_count'],0)
            self.assertTrue(r['reference_advisory_audit'])
            row=r['reference_profiles'][0]
            self.assertEqual(row['relevance'],'unverified lexical topic suggestion')
            self.assertIn('no numeric style vote',row['admission'])
            self.assertIn('content',row['techniques']['ai'])
            self.assertNotIn('lum',row['techniques'])
            self.assertIn('lum',r['reference_advisory_audit'][0]['techniques'])
            for k in ('shot','bw','bpm','lum','sat','palette','format','ai'):
                self.assertNotIn(k,r)
            user=dict(shot=2.3,palette='mono',hits=.4)
            self.assertEqual(editor.reference_style(user,r),user)
            # Even a truthy advisory record (or malformed unexpected numbers)
            # must not silently clamp pace or tune effects/preset weights.
            poisoned=dict(r,shot=.25,ai={'zoom':.99,'flash':.95},bw=.9,lum=15)
            for seed in range(5):
                self.assertEqual(editor.make_style('montage','normal',poisoned,user,random.Random(seed)),
                                 editor.make_style('montage','normal',None,user,random.Random(seed)))
                self.assertEqual(editor.choose_edit_style({},poisoned,{},random.Random(seed)),
                                 editor.choose_edit_style({},None,{},random.Random(seed)))
            self.assertTrue(s['learned']);self.assertEqual(s['reference_profiles'][0]['relevance'],'explicit technique-only match')
