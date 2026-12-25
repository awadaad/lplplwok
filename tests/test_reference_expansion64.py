"""Validate actual compact evidence and append-only bundled upgrade, no media/model/network."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from evaluation import content_enrichment61 as previous, reference_expansion64 as expansion
from studio import references


class ReferenceExpansion64Tests(unittest.TestCase):
    @staticmethod
    def boot(index,raw):
        with mock.patch.object(Path,'read_bytes',return_value=raw), \
             mock.patch.object(references,'BUNDLED_REFERENCE_SHA256',hashlib.sha256(raw).hexdigest()):
            return index.bootstrap_seed()

    def test_exact_actual_records_and_censored_pace(self):
        base,_,_=previous.build();raw=expansion.build()
        # Freeze the original exact 64-record measurement; runtime may append.
        current=(expansion.ROOT/'studio'/'reference_seed.json').read_text(encoding='utf-8');old_text=raw.decode('utf-8')
        frozen=previous.record_spans(old_text)
        self.assertEqual(len(frozen),64)
        self.assertEqual([old_text[a:b] for a,b in frozen],
                         [current[a:b] for a,b in previous.record_spans(current)[:64]])
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         'a7e7340fb058d700a502824affe1d334e1a54864ffc25d6fd614f95868d020f9')  # pragma: allowlist secret
        old=json.loads(base)['records'];new=json.loads(raw)['records']
        self.assertEqual(new[:61],old);self.assertEqual(len(new),64)
        self.assertEqual(len({r['payload']['sha256'] for r in new}),64)
        self.assertEqual(sum(bool(r['origin']['model']) for r in new),54)
        self.assertEqual(sum('shot' in r['profile'] for r in new),10)
        self.assertEqual([r['profile']['cuts'] for r in new[61:]],[9,16,6])
        for r in new[61:]:
            p=r['profile'];o=r['origin'];d=r['payload']
            self.assertNotIn('shot',p);self.assertLess(p['pace_coverage'],.5)
            self.assertNotIn('bpm',p);self.assertEqual(set(p['ai']),{'content','sample_times'})
            self.assertEqual(o['observation_run'],expansion.RUN)
            self.assertEqual(o['validation_run'],expansion.RUN)
            self.assertEqual(o['source_sha256'],d['sha256'])
            self.assertTrue(references._content_sample_scope(p['ai']['sample_times'],d['sample_windows']))

    def test_source_mismatch_absent_content_invalid_scope_and_unmeasured_claims_abstain(self):
        base,_,_=previous.build();old=json.loads(base)['records'];ev=json.loads(expansion.EVIDENCE.read_bytes())
        edits=[lambda e:e['sources'][0]['verified_source'].update(bytes=1),
               lambda e:e['sources'][0]['observation'].update(content='unclear'),
               lambda e:e['sources'][0]['record']['profile']['ai'].update(sample_times=[2]),
               lambda e:e['sources'][1]['record']['profile'].update(cuts=0),
               lambda e:e['sources'][2]['record']['profile'].update(shot=.4),
               lambda e:e['sources'][2]['record']['profile'].update(bpm=120),
               lambda e:e.update(cleanup='failure')]
        for edit in edits:
            mutated=copy.deepcopy(ev);edit(mutated)
            with self.assertRaises((ValueError,KeyError)):expansion.validate(mutated,old)

    def test_upgrade_from_numeric_and_enriched_seeds_preserves_owner_row(self):
        pre,_,_=previous.source_data();base,_,_=previous.build();raw=expansion.build()
        old=json.loads(base)['records'];new=json.loads(raw)['records']
        for prior,expected_enriched in ((pre,11),(base,0)):
            with self.subTest(expected_enriched=expected_enriched),tempfile.TemporaryDirectory() as td:
                db=Path(td)/'refs'
                with references.Index(db) as index:
                    self.assertEqual(self.boot(index,prior),61)
                    index.mark_preferred(old[49]['payload']['url'])
                    before={r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')}
                    self.assertEqual(self.boot(index,raw),3)
                    self.assertEqual(index.seed_enriched,expected_enriched)
                    self.assertEqual(index.stats(),dict(indexed=64,measured=64))
                    self.assertEqual(index.cohort_stats(),dict(groups=2,grouped_works=6,ungrouped_works=58,vote_units=60))
                    after={r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')}
                    for i,r in enumerate(old):
                        key='curated:'+r['payload']['sha256']
                        if expected_enriched==0 or i<50:self.assertEqual(before[key],after[key])
                        else:
                            z=json.loads(after[key][4]);self.assertEqual({k:v for k,v in z.items() if k!='ai'},json.loads(before[key][4]))
                    for r in new[61:]:
                        p=r['payload'];got=index.retrieve(p['title'],measured=True,diverse=False)
                        self.assertEqual(got[0]['title'],p['title']);self.assertNotIn('shot',got[0]['profile'])
                    self.assertEqual(index.retrieve('rap Tupac',measured=True),[])
                    self.assertEqual(self.boot(index,raw),0);self.assertEqual(index.seed_enriched,0)
                with references.Index(db) as index:
                    self.assertEqual(self.boot(index,raw),0)
                    self.assertEqual({r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')},after)

    def test_large_picture_only_partial_research_never_enters_measured_seed(self):
        path=expansion.EVIDENCE.with_name('sol_levante_partial_evidence.json')
        ev=json.loads(path.read_bytes());seed=json.loads(expansion.build())['records']
        self.assertFalse(ev['full_source_hash_verified']);self.assertEqual(ev['metadata']['measurement_mode'],'partial visual advisory only; not a measured-reference row')
        self.assertEqual([s['codec_type'] for s in ev['probe']['streams']],['video'])
        self.assertEqual([s['actual_seconds'] for s in ev['samples']],[0,24,48,96,132,180])
        self.assertEqual(sum(r['length'] for r in ev['ranges']),125686276)
        self.assertLessEqual(ev['range_bytes_reserved'],ev['cap_bytes']);self.assertLess(ev['cap_bytes'],ev['size'])
        self.assertTrue(all('Sol Levante' not in r['payload']['title'] for r in seed))
