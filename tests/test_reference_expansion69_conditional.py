"""Exact sports B evidence remains separate from the authoritative 68 seed."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest import mock

from evaluation import reference_expansion69_conditional as c
from studio import references


class ConditionalSportsBTests(unittest.TestCase):
    def test_exact_verified_source_b_observations_and_holds(self):
        with mock.patch('subprocess.Popen',side_effect=AssertionError('unexpected render')), \
             mock.patch('socket.create_connection',side_effect=AssertionError('unexpected network')):
            rows,preview=c.build()
        self.assertEqual(len(preview),64)
        self.assertNotEqual(preview,c.BASE)
        self.assertEqual([x['id'] for x in rows],[70,71])
        self.assertEqual([x['disposition'] for x in rows],['conditional independent visual review required','lead only; insufficient multi-shot evidence'])
        actual=(c.ROOT/'studio'/'reference_seed.json').read_bytes();self.assertEqual(hashlib.sha256(actual).hexdigest(),c.BASE)
        self.assertEqual(references.BUNDLED_REFERENCE_SHA256,c.BASE)
        records=json.loads(actual)['records'];self.assertEqual(len(records),68)
        self.assertEqual(sum(bool(x['origin']['model']) for x in records),58)
        self.assertTrue(all(x['record']['payload']['sha256'] not in {r['payload']['sha256'] for r in records} for x in rows))
        h,o=(x['record'] for x in rows)
        self.assertEqual((h['profile']['shot'],h['profile']['pace_coverage'],h['profile']['dur'],h['payload']['source_duration']),(1.7,.525,36.,171.56))
        self.assertEqual(h['payload']['sample_windows'],[[0.,12.],[79.78,91.78],[159.56,171.56]])
        self.assertEqual(h['profile']['ai']['content'],'Snow sports, logo, sponsors, people, sun glare')
        self.assertEqual(o['profile']['ai']['content'],'Woman in blazer and cheerleader outfit')
        self.assertNotIn('shot',o['profile'])
        for row in (h,o):
            self.assertEqual(len(row['profile']['ai']['sample_times']),9)
            self.assertEqual(row['origin']['observation_job'],c.JOB)
            self.assertTrue(references._content_sample_scope(row['profile']['ai']['sample_times'],row['payload']['sample_windows']))

    def test_provenance_corruption_scope_change_or_premature_admission_rejected(self):
        x=json.loads(c.EVIDENCE.read_bytes());old=json.loads(c.previous.build()[0])['records']
        for mutate in (lambda y:y['job'].update(cleanup='failure'),lambda y:y.update(artifact_count=1),
                       lambda y:y['sources'][0]['verified_source'].update(bytes=12),
                       lambda y:y['sources'][0]['record']['profile'].update(shot=.4),
                       lambda y:y['sources'][1]['observation'].update(sample_times=[2]),
                       lambda y:y['visual_review'].update(independent_frame_review='completed'),
                       lambda y:y['sources'][0].update(review_hold='')):
            bad=copy.deepcopy(x);mutate(bad)
            with self.assertRaises((ValueError,KeyError)):c.validate(bad,old)


if __name__=='__main__':unittest.main()
