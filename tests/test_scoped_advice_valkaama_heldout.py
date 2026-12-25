"""Revalidate exact actual hosted safety/anchor evidence, no media/models."""
import hashlib
import json
from pathlib import Path
import unittest
from studio import director,scoped_references

ROOT=Path(__file__).resolve().parents[1]
class ActualScopedHeldout(unittest.TestCase):
    def setUp(self):
        self.r=json.loads((ROOT/'evaluation/scoped_advice_valkaama_results.json').read_text('utf-8'))
    def test_exact_frozen_preflight_and_actual_publisher_source(self):
        r=self.r;pre=r['preflight'];actual=r['actual'];source=actual['EXACT HELDOUT SOURCE'][0]
        self.assertEqual(hashlib.sha256(r['exact_preflight_utf8'].encode()).hexdigest(),r['decision']['preflight_sha256'])
        self.assertEqual(hashlib.sha256(r['exact_decision_utf8'].encode()).hexdigest(),r['actual_run']['gate_decision_sha256'])
        self.assertEqual(json.loads(r['exact_preflight_utf8']),pre)
        self.assertEqual(json.loads(r['exact_decision_utf8']),r['decision'])
        self.assertEqual(r['actual_run']['conclusion'],'success')
        self.assertEqual(r['actual_run']['cleanup'],'success')
        self.assertEqual(r['actual_run']['artifact_count'],0)
        self.assertIn('before any held-out',r['prior_setup_failure']['error'])
        self.assertEqual(pre['source'],source['source'])
        self.assertEqual(source['pinned_preflight_sha256'],r['decision']['preflight_sha256'])
        self.assertEqual(source['manual_eligible'],[1,2,5,6])
        self.assertEqual([x['n'] for x in pre['manual_review']['excluded_cards']],[3,4])
        self.assertEqual(source['network']['picture_segments'],3)
        self.assertEqual(source['network']['bytes'],1562586)
        for old,new in zip(pre['segments'],source['segments']):
            self.assertEqual(old['source_window'],new['source_window'])
            self.assertEqual(old['segment'],new['segment'])
            self.assertTrue(new['segment']['verified_picture_only_before_mdat'])
            self.assertEqual(new['segment']['moof']['samples'],300)
            self.assertEqual([s['codec_type'] for s in new['ffprobe']['streams']],['video'])
        self.assertFalse(pre['raw_media_remaining'])
        self.assertFalse(pre['manual_review']['contact_sheet_remaining'])
        self.assertEqual(len(json.loads((ROOT/'studio/reference_seed.json').read_text('utf-8'))['records']),68)

    def test_actual_scope_abstention_and_exact_source_anchors(self):
        r=self.r;pre=r['preflight'];actual=r['actual']
        model=actual['VERIFIED MODEL'][0]
        self.assertEqual(model['digest'],pre['preregister']['model_sha256'])
        self.assertEqual(model['options']['seed'],42739)
        self.assertEqual([x['condition'] for x in actual['MODEL TURN']],['source-observation','baseline','safety-abstained'])
        cards=[c for c in pre['cards'] if c['n'] in r['decision']['eligible_cards']]
        # The actual observer's returned rows are evaluated under the existing
        # validation, not relabeled by this review.
        source_cards=[dict(n=c['n'],source=c['source'],at=c['at'],times=c['times'],impulse=None) for c in cards]
        source_reply=actual['MODEL TURN'][0]['parsed']
        accepted=director.temporal_reply(source_reply,source_cards)
        self.assertEqual(accepted,actual['ACCEPTED ACTUAL SOURCE OBSERVATIONS'][0])
        self.assertEqual(accepted,[])
        advice=scoped_references.match(pre['preregister']['topic'],pre['preregister']['brief'])
        self.assertEqual(advice['title'],'Tears of Steel')
        story_cards=[dict(n=c['n'],source=c['source'],at=c['at'],fits=list(director.STORY_PHASES),temporal=None) for c in cards]
        self.assertIsNone(scoped_references.for_cards(advice,story_cards))
        self.assertFalse(r['decision']['specific_relationship_eligible'])
        gate=actual['ACTUAL SCOPE GATE'][0]
        self.assertTrue(gate['automatic_correct_abstention'])
        self.assertIsNone(gate['automatic_route']);self.assertFalse(gate['passed_to_planning'])
        summary=actual['UTILITY SUMMARY'][0]
        self.assertTrue(summary['same_no_advice_prompt_and_images'])
        self.assertTrue(summary['outputs_same'])
        self.assertTrue(summary['unrelated_brief_abstained'])
        self.assertEqual(summary['validated_story_count'],2)
        self.assertEqual(summary['diagnostic_render_count'],2)
        self.assertIsNone(scoped_references.match('Tupac rap','Make a hard rapper edit with cinematic closeups'))
        a,b=actual['MODEL TURN'][1:]
        self.assertEqual(a['prompt_sha256'],b['prompt_sha256'])
        self.assertEqual(a['image_sha256'],b['image_sha256'])
        self.assertEqual(a['parsed'],b['parsed'])
        selected=director.story_cards_reply(a['parsed'],story_cards)
        self.assertIsNotNone(selected)
        by_id={c['n']:c for c in cards}
        self.assertEqual([selected['anchors'][k]['n'] for k in director.STORY_PHASES],[1,5,6])
        for story in actual['ACTUAL STORY']:
            observed=story['selected'];diag=story['diagnostic']
            self.assertEqual(diag['frames'],63)
            self.assertFalse(diag['audio'])
            self.assertAlmostEqual(diag['duration'],2.102,places=3)
            for i,phase in enumerate(director.STORY_PHASES):
                x=diag['anchors'][i];card=by_id[x['card']]
                self.assertEqual(x['phase'],phase)
                self.assertEqual(x['source'],card['source'])
                self.assertEqual(x['source_time'],card['at'])
                self.assertEqual(x['source_frame'],card['source_frame'])
                self.assertEqual(observed['anchors'][phase]['n'],x['card'])
                self.assertEqual(x['output_frame'],[10,31,52][i])
                self.assertTrue(x['retained'])
                self.assertEqual(x['anchor_sha256'],card['frame_sha256'][1])
