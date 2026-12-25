"""Actual local silent native-PTS packet controls; no real model inference."""
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from evaluation import semantic_packet_review as review
from evaluation import semantic_pts_probe as probe


class SemanticPacketReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name)
        cls.labels=probe.load_labels()
        cls.path=cls.root/'actual-silent-cfr.mp4'
        probe.generate_cfr(cls.path,cls.labels['cfr'])
        cls.sha=hashlib.sha256(cls.path.read_bytes()).hexdigest()
        cls.packet,cls.frames,cls.images=review.decode_packet(cls.path,cls.labels['cfr']['requested_local_seconds'],
            cls.sha,cls.labels['cfr']['target'],'static-visible')
        cls.states=[probe.actual_static_presence(f) for f in cls.frames]
        cls.answer=probe.annotations(cls.packet,cls.states)

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    def test_exact_native_pts_and_source_pixels_reverified_not_just_json_digest(self):
        self.assertTrue(review.validate_packet(self.packet,self.images,self.path))
        self.assertEqual(self.states,self.labels['cfr']['expected_static_presence'])
        self.assertEqual([x['local_pts'] for x in self.packet['frames']],['4/15','11/15','19/15','26/15','34/15','41/15','49/15','56/15'])
        bad=copy.deepcopy(self.packet)
        # Recompute self-hash after substituting adjacent real native frame PTS
        # while retaining the wrong previous pixels. Structural integrity
        # alone would pass; independent actual source decode must reject it.
        first=bad['frames'][0];first.update(native_index=5,native_pts='1/3',local_pts='1/3',local_seconds=1/3)
        bad.pop('packet_id');bad['packet_id']=review._json_hash(bad)
        self.assertTrue(review.validate_packet(bad,self.images))  # hash/shape only, not source proof
        self.assertFalse(review.validate_packet(bad,self.images,self.path))
        # Image order/bytes altered, exact packet binding fails.
        imgs=list(self.images);imgs[0]=imgs[1]
        self.assertFalse(review.validate_packet(self.packet,imgs,self.path))
        p=self.root/'changed.mp4';p.write_bytes(self.path.read_bytes()+b'x')
        self.assertFalse(review.validate_packet(self.packet,self.images,p))
        self.assertFalse(review.validate_packet({'packet_id':'bad','malformed':float('nan')},[]))

    def test_complete_static_only_advisory_and_temporal_abstention(self):
        r=review.candidate_intervals(self.packet,self.answer,self.labels['cfr']['known_scene_cuts'])
        self.assertEqual(len(r['intervals']),3)
        self.assertTrue(all(w['verified'] is False for w in r['intervals']))
        self.assertTrue(all(not (w['start']<1.5 and w['end']>1.) for w in r['intervals']))
        uncertain=copy.deepcopy(self.answer);uncertain['observations'][1]['present']='unclear'
        self.assertEqual(len(review.candidate_intervals(self.packet,uncertain,[2.5,3.])['intervals']),2)
        self.assertEqual(len(review.candidate_intervals(self.packet,self.answer,[.5,2.5,3.])['intervals']),2)
        self.assertEqual(review.candidate_intervals(self.packet,self.answer,None)['intervals'],[])
        action,_,_=review.decode_packet(self.path,self.labels['cfr']['requested_local_seconds'],self.sha,'move right continuously','temporal-action')
        self.assertEqual(review.candidate_intervals(action,probe.annotations(action,self.states),[2.5,3.])['intervals'],[])
        for bad in (dict(self.answer,packet_id='unrelated'),dict(self.answer,observations=self.answer['observations'][:-1])):
            self.assertIsNone(review.parse_observations(self.packet,bad))
        duplicate=copy.deepcopy(self.answer);duplicate['observations'][1]['frame_id']=1
        self.assertIsNone(review.parse_observations(self.packet,duplicate))
        contradiction=copy.deepcopy(self.answer);contradiction['observations'][0]['literal_visible_evidence']='Target not visible'
        self.assertIsNone(review.parse_observations(self.packet,contradiction))

    def test_optional_existing_model_body_binding_is_not_verified_semantics(self):
        # This is solely a schema and exact request/model consistency control.
        # No model is downloaded or queried.
        model=mock.Mock()
        model._verified_observation_model.return_value=('local-fixture','fixture-model','a'*64)
        model._ai_payload.side_effect=lambda prompt,images,fmt:{'model':'fixture-model','prompt':prompt,'images':images,'format':fmt}
        model._payload_digest.side_effect=review._json_hash
        def ask(prompt,images,timeout,schema,accept,optional,_request_evidence):
            self.assertTrue(optional)
            self.assertTrue(accept(self.answer))
            _request_evidence['accepted_request']=review._json_hash(model._ai_payload(prompt,images,fmt=schema))
            return self.answer
        model.ai_json.side_effect=ask
        result=review.review_existing_local_model(model,self.path,self.packet,self.images,[2.5,3.])
        self.assertEqual(len(result['intervals']),3)
        self.assertTrue(all(w['verified'] is False for w in result['intervals']))
        self.assertEqual(result['model_digest'],'a'*64)
        model._verified_observation_model.side_effect=[('local-fixture','fixture-model','a'*64),('local-fixture','fixture-model','b'*64)]
        result=review.review_existing_local_model(model,self.path,self.packet,self.images,[2.5,3.])
        self.assertEqual(result['intervals'],[])
        model._verified_observation_model.side_effect=None;model._verified_observation_model.return_value=None
        model.ai_json.reset_mock()
        result=review.review_existing_local_model(model,self.path,self.packet,self.images,[2.5,3.])
        self.assertIn('unavailable',result['status']);model.ai_json.assert_not_called()

    def test_actual_vfr_grid_audit_and_archived_fixture_result(self):
        root=self.root/'vfr';root.mkdir()
        result=probe.run(root)
        audit=result['legacy_grid_audit']
        self.assertEqual(result['native_marker_order'],[0,1,2,3,4,5,5])
        self.assertEqual([x['nominal_label_seconds'] for x in audit],[.75,2.25,3.75])
        self.assertEqual(audit[0]['matching_native_local_pts'],[0.])
        self.assertEqual(audit[1]['matching_native_local_pts'],[2.12])
        self.assertTrue(audit[0]['material_timing_difference'] and audit[1]['material_timing_difference'])
        self.assertFalse(any(x['marker_mismatch'] for x in audit))
        self.assertEqual(result['temporal_action']['intervals'],[])
        # Archive contains actual creative receipt integration from the CLI
        # probe, not replayed model evidence.
        archived=json.loads((probe.ROOT/'evaluation'/'semantic_pts_results.json').read_bytes())['results']
        self.assertEqual(archived['legacy_grid_audit'],audit)
        self.assertEqual(archived['actual_fixture_receipt']['advisory_input']['windows'],[])
        self.assertEqual(archived['actual_fixture_receipt']['independent_fixture_annotation']['windows'],[{'start':1.75,'end':2.25}])
        self.assertIn('unavailable',archived['existing_model_status'])
