"""Validate actual partial real structural evidence offline, no source fetching."""
import hashlib
import json
from pathlib import Path
import unittest
from unittest import mock

from evaluation import editorial_boundary_probe as p
from studio import references


class EditorialBoundaryReviewTests(unittest.TestCase):
    def test_exact_frozen_source_and_actual_picture_evidence(self):
        with mock.patch('requests.get',side_effect=AssertionError('unexpected network')), \
             mock.patch('subprocess.Popen',side_effect=AssertionError('unexpected source decode')):
            m=p.frozen();r=json.loads(Path(p.__file__).with_name('editorial_boundary_observed.json').read_text())
            self.assertEqual(r['prereg_sha256'],p.PIN)
            self.assertEqual((r['reserved_bytes'],r['received_bytes'],r['cap_bytes']),(212476400,212476400,268435456))
            self.assertEqual((r['raw_picture_bytes_retained'],r['temporary_preview_bytes_retained']), (0,0))
            self.assertFalse(r['audio_accessed'])
            self.assertEqual((r['metadata_source_changes'],r['visually_checked_source_changes'],r['uninspected_source_changes']),(38,2,36))
            self.assertEqual((r['reference_count_unchanged'],r['admitted_now']),(68,0))
            self.assertEqual([x['frame'] for x in r['rows']],list(p.FRAMES))
            for x,y in zip(r['rows'],m['frames']):
                self.assertEqual((x['frame'],x['url'],x['actual_bytes'],x['actual_etag']),(y['frame'],y['url'],y['bytes'],y['etag']))
                self.assertEqual(x['status'],'complete_verified_picture');self.assertEqual(x['http_status'],200)
                self.assertEqual(x['probe']['streams'],[dict(codec_name='exr',codec_type='video',width=4096,height=2160)])
                self.assertEqual(len(x['sha256']),64);self.assertEqual(len(x['preview_sha256']),64)
            for pair,boundary,a,b in zip(r['observed_pairs'],(512,917),m['intervals'][:2],m['intervals'][1:3]):
                self.assertEqual(pair['boundary_frame'],boundary);self.assertEqual(pair['frames'],[boundary-1,boundary]);self.assertEqual(pair['source_ids'],[a['source'],b['source']]);self.assertNotEqual(a['source'],b['source'])
                self.assertTrue(pair['before'] and pair['after'] and pair['limitation'])

    def test_actual_library_and_locked_source_caveat_unchanged(self):
        seed=Path(references.__file__).with_name('reference_seed.json').read_bytes()
        self.assertEqual(hashlib.sha256(seed).hexdigest(),references.BUNDLED_REFERENCE_SHA256)
        self.assertEqual(len(json.loads(seed)['records']),68)
        m=p.frozen();sol=next(x for x in m['other_leads'] if x['id']=='sol-levante')
        self.assertIn('all ParentID0',sol['data']);self.assertIn('no distinct sources',sol['data'])
        sprite=next(x for x in m['other_leads'] if x['id']=='sprite-fright');self.assertIn('135 human edit versions',sprite['data']);self.assertIn('one cohort',sprite['data'].lower())
        self.assertIn('subscription gated',sprite['status'])
        self.assertNotEqual(sol['official_xml_git_blob'],sol['third_party_xml_blob'])
        evidence=json.loads(Path(p.__file__).with_name('editorial_boundary_observed.json').read_text())['sol_levante_metadata_verification']
        self.assertTrue(evidence['actual_contiguous'] and evidence['exact_ordered_record_ranges_match'] and evidence['all_parent_id_zero'])
        self.assertEqual((evidence['records'],evidence['source_list_count'],evidence['total_frames']),(72,0,6314))

    def test_exact_39_records_and_38_distinct_source_boundaries(self):
        m=p.frozen();intervals=m['intervals'];self.assertEqual(len(intervals),39)
        self.assertEqual(len({x['source'] for x in intervals}),36)
        self.assertEqual(sum(r['duration'] for r in intervals),13777)
        changes=[r['start'] for a,r in zip(intervals,intervals[1:]) if a['source']!=r['source']]
        self.assertEqual(len(changes),38);self.assertEqual(changes[:2],[512,917])
        self.assertEqual(m['selection']['planned_bytes'],sum(x['bytes'] for x in m['frames']))


if __name__=='__main__':unittest.main()
