"""Actual hosted source evidence, append idempotence, and frozen scene-gate review."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from evaluation import reference_expansion64 as previous, reference_expansion_sports as expansion
from studio import references


class NewSportsReferencesTests(unittest.TestCase):
    @staticmethod
    def boot(index,raw):
        with mock.patch.object(Path,'read_bytes',return_value=raw), \
             mock.patch.object(references,'BUNDLED_REFERENCE_SHA256',hashlib.sha256(raw).hexdigest()):
            return index.bootstrap_seed()

    def test_exact_68_seed_append_and_withheld_sources_not_measurements(self):
        before=previous.build();raw,new,abstained=expansion.build();old=json.loads(before)['records'];rows=json.loads(raw)['records']
        self.assertEqual(raw,(expansion.ROOT/'studio'/'reference_seed.json').read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),references.BUNDLED_REFERENCE_SHA256)
        self.assertEqual(rows[:64],old);self.assertEqual(rows[64:],new)
        self.assertEqual(len(rows),68);self.assertEqual(len({r['payload']['sha256'] for r in rows}),68)
        self.assertEqual(sum(bool(r['origin']['model']) for r in rows),58)
        self.assertEqual(sum('shot' in r['profile'] for r in rows),10)
        self.assertEqual([r['profile']['cuts'] for r in new],[2,5,3,29])
        self.assertEqual({a['id'] for a in abstained},{66,67,69,72})
        self.assertTrue(all(a['title'] not in {r['payload']['title'] for r in rows} for a in abstained))
        for r in new:
            p=r['profile'];o=r['origin'];d=r['payload']
            self.assertNotIn('shot',p);self.assertLess(p['pace_coverage'],.5)
            self.assertNotIn('bpm',p);self.assertEqual(set(p['ai']),{'content','sample_times'})
            self.assertEqual(o['observation_run'],o['validation_run']);self.assertEqual(o['source_sha256'],d['sha256'])
            self.assertTrue(references._content_sample_scope(p['ai']['sample_times'],d['sample_windows']))

    def test_exact_64_install_upgrades_without_rewriting_owner_or_numeric_evidence(self):
        raw,_,_=expansion.build();before=previous.build();old=json.loads(before)['records']
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'refs'
            with references.Index(db) as index:
                self.assertEqual(self.boot(index,before),64)
                index.mark_preferred(old[61]['payload']['url'])
                rows={r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')}
                self.assertEqual(self.boot(index,raw),4);self.assertEqual(index.seed_enriched,0)
                self.assertEqual(index.stats(),dict(indexed=68,measured=68))
                self.assertEqual(index.cohort_stats(),dict(groups=2,grouped_works=6,ungrouped_works=62,vote_units=64))
                after={r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')}
                self.assertEqual({k:after[k] for k in rows},rows)
                self.assertEqual(self.boot(index,raw),0)
            with references.Index(db) as index:
                self.assertEqual(self.boot(index,raw),0)
                self.assertEqual({r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')},after)

    def test_mismatched_measurement_scope_mutated_record_or_cleanup_rejected(self):
        old=json.loads(previous.build())['records'];ev=json.loads(expansion.EVIDENCE.read_bytes())
        for mutate in (lambda e:e['batches'][0]['jobs'][0].update(cleanup='failure'),
                       lambda e:e['batches'][0]['sources'][0]['record']['profile'].update(cuts=0),
                       lambda e:e['batches'][1]['sources'][0]['verified_source'].update(bytes=1),
                       lambda e:e['batches'][2]['sources'][0]['observation'].update(sample_times=[0,5]),
                       lambda e:e['batches'][1]['sources'][2]['record']['profile'].update(observed_hold_max=1.0)):
            changed=copy.deepcopy(ev);mutate(changed)
            with self.assertRaises((ValueError,KeyError)):expansion.validate(changed,old)
