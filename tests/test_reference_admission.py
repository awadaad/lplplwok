import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import os

from evaluation import intent_admission
from studio import references, reference_admission


class FrozenAdmissionTests(unittest.TestCase):
    def test_exact_frozen_labels_and_results(self):
        data=intent_admission.load_manifest()
        self.assertEqual((len(data['calibration']),len(data['challenger'])),(16,32))
        self.assertEqual(sum(bool(c['expected']) for c in data['challenger']),20)
        results=intent_admission.evaluate('challenger')
        b,a=(results[k]['metrics'] for k in ('baseline','admission'))
        # Lock the mixed result. Strictness improves precision at a substantial
        # positive recall cost; this is not a quality-win release gate.
        self.assertEqual((b['first'],b['top3'],b['negative_false_accept']),(16,20,12))
        self.assertEqual((a['first'],a['top3'],a['positive_abstain'],a['negative_false_accept']),(10,10,10,0))
        self.assertEqual((a['correct_slots'],a['slots']),(12,12))
        self.assertEqual(results,intent_admission.evaluate('challenger'))

    def test_cannot_calibrate_challenger(self):
        with self.assertRaises(ValueError):
            intent_admission.evaluate('challenger',calibration_coverage=.5)

    def test_content_not_popularity_title_creator_or_track(self):
        required=reference_admission.anchors('underground rapper',subject='Example Artist')
        row=dict(mode='licensed-visual-only',title='Example Artist Rapper Underground',
                 channel='Example Artist',tags=['underground rapper','Example Artist'],
                 views=1000000000,song='Example Artist',profile=dict(shot=.25,ai=dict(content='blue stars')))
        self.assertFalse(reference_admission.permits(row,required))
        row['mode']='curated-visual-only'
        self.assertTrue(reference_admission.permits(row,required))
        row['profile']=None
        self.assertFalse(reference_admission.permits(row,required))

    def test_no_subject_specific_admission_from_style_or_extra_query(self):
        with tempfile.TemporaryDirectory() as td, references.Index(Path(td)/'refs') as idx:
            self.assertEqual(idx.bootstrap_seed(),49)
            self.assertEqual(idx.retrieve_style('typography cinematic animation sports',topic='unknown musician'),[])
            self.assertEqual(idx.retrieve_style('NASA Johnson style dance',topic='dance',subject='Unlisted Famous Person'),[])
            matched=idx.retrieve_style('night market food music video',topic='typography')
            self.assertEqual([x['title'] for x in matched],['Harir, a modern Arabic typeface'])
            self.assertEqual(idx.stats(),dict(indexed=49,measured=49))

    def test_automatic_style_integration_abstains_without_changing_user_prior(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,'CACHE',root),mock.patch.object(editor,'DATA',root), \
                 mock.patch.object(editor,'_search',return_value=[]), \
                 mock.patch.object(editor,'measure_clip',side_effect=AssertionError('no media in this test')), \
                 mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}):
                self.assertEqual(editor.bootstrap_reference_knowledge(),49)
                prior=dict(shot=2.,palette='mono',hits=.4)
                absent=editor.find_inspiration('basketball cinematic',root,None,topic='basketball',deep=0,
                    song='Food Night Market',extra_queries=['cinematic typography animation'],
                    reference_brief='Make a basketball comeback edit')
                present=editor.find_inspiration('makeup transformation',root,None,topic='makeup cosmetics',deep=0,
                    reference_brief='Make a cosmetic transformation edit')
            self.assertEqual(absent['watched'],0)
            self.assertFalse(absent.get('learned',False))
            self.assertEqual(editor.reference_style(prior,absent),prior)
            self.assertTrue(absent['reference_profiles'])
            self.assertTrue(all(x['relevance']=='cross-style inspiration' for x in absent['reference_profiles']))
            self.assertEqual(present['watched'],1)
            self.assertTrue(present['learned'])
            self.assertEqual(present['reference_profiles'][0]['title'],'Makeup demonstration - Time Lapse')
            self.assertIn('not identity verification',present['reference_admission'])
