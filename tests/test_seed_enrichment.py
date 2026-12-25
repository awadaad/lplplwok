"""Seed enrichment migration: synthetic SQLite/metadata, no media or model."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from studio import references


class SeedEnrichmentTests(unittest.TestCase):
    MODEL=references.SEED_CONTENT_MODEL
    DIGEST=references.SEED_CONTENT_MODEL_SHA256
    TIMES=[1.25,6.,10.5,45.25,50.,54.5,89.25,94.,98.5]

    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db=self.root/'index.sqlite3'
        self.index=self.enterContext(references.Index(self.db))

    def record(self,ident):
        digest=hashlib.sha256(ident.encode()).hexdigest()
        return dict(payload=dict(site='curated',sha256=digest,title='Reference '+ident,
                    url='https://example.invalid/'+ident,rights_url='https://example.invalid/license',
                    credit='Creator '+ident,license='CC0',source_duration=100.,
                    sample_windows=[[0.,12.],[44.,56.],[88.,100.]],tags=['curated','fixture'],
                    source_group='group-'+ident),
                    profile=dict(dur=36.,shot=4.8,cuts=9.,pace_shots=6.,pace_coverage=.8,
                                 observed_hold_max=4.,cut_density=.25,bw=.3,palette='film'),
                    origin=dict(measured_on='2026-01-01',model=None,validation_run=1001,
                                source_commit='1'*40,scope='numeric observations only, no model description',
                                observation_run=None,observation_commit=None))

    def incoming(self,record,content='observed emerald machine'):
        result=copy.deepcopy(record)
        result['profile']['ai']=dict(content=content,sample_times=self.TIMES[:])
        result['origin'].update(model=self.MODEL,observation_model_sha256=self.DIGEST,
                                observation_run=1002,observation_commit='2'*40,
                                scope='Title-blind sampled still images; visual content only')
        return result

    def key(self,r):return 'curated:'+r['payload']['sha256']

    def bootstrap(self,rows,index=None):
        index=index or self.index
        data=json.dumps(dict(schema=2,records=rows)).encode()
        self.marker='reference-seed:'+hashlib.sha256(data).hexdigest()
        with mock.patch.object(Path,'read_bytes',return_value=data), \
             mock.patch.object(references,'BUNDLED_REFERENCE_SHA256',hashlib.sha256(data).hexdigest()):
            return index.bootstrap_seed()

    def row(self,r,index=None):
        return tuple((index or self.index).db.execute('SELECT * FROM refs WHERE key=?',(self.key(r),)).fetchone())

    def saved(self,r,index=None):
        d=(index or self.index).db.execute('SELECT payload,profile FROM refs WHERE key=?',(self.key(r),)).fetchone()
        return json.loads(d['payload']),json.loads(d['profile'])

    def test_exact_numeric_seed_enrichment_and_restart(self):
        a,b=self.record('a'),self.record('b')
        self.assertEqual(self.bootstrap([a,b]),2)
        before_a=self.row(a);before_b=self.row(b);before_stats=self.index.stats()
        self.assertFalse(self.index.retrieve('emerald machine',measured=True))
        enriched=self.incoming(a)
        self.assertEqual(self.bootstrap([enriched,b]),0)  # not a new measured work
        self.assertEqual(self.index.seed_enriched,1)
        self.assertEqual(self.index.stats(),before_stats)
        payload,profile=self.saved(a)
        self.assertEqual({k:v for k,v in profile.items() if k!='ai'},a['profile'])
        self.assertEqual(profile['ai'],enriched['profile']['ai'])
        self.assertEqual({k:v for k,v in payload.items() if k!='seed_provenance'},a['payload'])
        self.assertEqual(payload['seed_provenance'],enriched['origin'])
        # Original creator, update order and the unrelated row stay intact.
        self.assertEqual(before_a[2:4],self.row(a)[2:4])
        self.assertEqual(before_b,self.row(b))
        self.assertEqual([x['key'] for x in self.index.retrieve('emerald machine',measured=True)],[self.key(a)])
        self.assertEqual(self.bootstrap([enriched,b]),0)
        self.assertEqual(self.index.seed_enriched,0)
        with references.Index(self.db) as reopened:
            self.assertEqual(self.bootstrap([enriched,b],reopened),0)
            self.assertEqual(reopened.seed_enriched,0)
            self.assertEqual(reopened.stats(),before_stats)
            self.assertEqual(self.saved(a,reopened),(payload,profile))

    def test_preferred_edited_custom_and_local_records_never_enriched(self):
        preferred,attribution,numeric,custom,local,changed,existing=[self.record(i) for i in ('p','at','n','c','l','ch','ai')]
        observed=self.incoming(existing,'old verified observation')
        old=[preferred,attribution,numeric,custom,local,changed,observed]
        self.assertEqual(self.bootstrap(old),7)
        self.index.mark_preferred(preferred['payload']['url'])
        with self.index.db:
            for record,kind in ((attribution,'attribution'),(numeric,'numeric'),(custom,'custom')):
                payload,profile=self.saved(record)
                if kind=='attribution':payload['credit']='Owner corrected attribution'
                elif kind=='numeric':profile['shot']=2.4
                else:payload.pop('seed_provenance')
                self.index.db.execute('UPDATE refs SET payload=?,profile=? WHERE key=?',
                                      (json.dumps(payload),json.dumps(profile),self.key(record)))
        local_file=self.root/'owner.fixture';local_file.write_bytes(b'l')
        self.assertTrue(self.index.register_local(local_file,dict(shot=2.,ai=dict(content='owner content'))))
        owner_key='local:'+local['payload']['sha256']
        owner_before=tuple(self.index.db.execute('SELECT * FROM refs WHERE key=?',(owner_key,)).fetchone())
        incoming=[self.incoming(r) for r in (preferred,attribution,numeric,custom,local,changed)]
        incoming[-1]['origin']['validation_run']=1010  # different measurement, not an enrichment
        incoming.append(self.incoming(existing,'new description must not overwrite'))
        before={self.key(r):self.row(r) for r in old};before_stats=self.index.stats()
        self.assertEqual(self.bootstrap(incoming),0)
        self.assertEqual(self.index.seed_enriched,0)
        self.assertEqual(self.index.stats(),before_stats)
        self.assertEqual({self.key(r):self.row(r) for r in old},before)
        self.assertEqual(tuple(self.index.db.execute('SELECT * FROM refs WHERE key=?',(owner_key,)).fetchone()),owner_before)

    def test_seed_scope_pin_or_observation_fields_are_fail_closed(self):
        a,b=self.record('a'),self.record('b')
        self.assertEqual(self.bootstrap([a,b]),2)
        before=[self.row(a),self.row(b)]
        for mutate in (
                lambda r:r['profile']['ai'].update(sample_times=[1.25,6.,10.5,20.,50.,54.5,89.25,94.,98.5]), # gap
                lambda r:r['profile']['ai'].update(sample_times=[1.1,6.,10.5,45.25,50.,54.5,89.25,94.,98.5]), # not real cadence
                lambda r:r['profile']['ai'].update(sample_times=[1.25,6.,10.5]), # incomplete sampled windows
                lambda r:r['profile']['ai'].update(zoom=.9), # not content-only
                lambda r:r['origin'].update(observation_model_sha256='0'*64),
                lambda r:r['origin'].update(observation_run=None),
                lambda r:r['origin'].update(observation_commit='invalid'),
                lambda r:r['origin'].update(scope='Unknown visual inference')):
            good=self.incoming(a);bad=self.incoming(b);mutate(bad)
            with self.assertRaises(ValueError):
                self.bootstrap([good,bad])
            self.assertEqual([self.row(a),self.row(b)],before)
            self.assertIsNone(self.index.db.execute('SELECT 1 FROM state WHERE name=?',(self.marker,)).fetchone())
        self.assertEqual(self.index.seed_enriched,0)

    def test_unpinned_legacy_observation_does_not_upgrade_existing(self):
        a=self.record('a');self.assertEqual(self.bootstrap([a]),1);before=self.row(a)
        candidate=self.incoming(a);candidate['origin'].pop('observation_model_sha256')
        # Legacy import remains supported, but not a proof for overwriting.
        self.assertEqual(self.bootstrap([candidate]),0)
        self.assertEqual(self.index.seed_enriched,0)
        self.assertEqual(self.row(a),before)

    def test_missing_seed_marker_is_not_an_authoritative_bundled_row(self):
        a=self.record('a');key=self.key(a)
        # A custom SQLite record could mimic seed-shaped metadata. Without a
        # completed prior bundled-seed transaction, do not assume authority.
        with self.index.db:
            data=dict(a['payload'],seed_provenance=a['origin'])
            self.index._put(key,data,data['credit'],0.)
            self.index.db.execute("UPDATE refs SET profile=?,mode='curated-visual-only' WHERE key=?",(json.dumps(a['profile']),key))
        before=self.row(a)
        self.assertEqual(self.bootstrap([self.incoming(a)]),0)
        self.assertEqual(self.index.seed_enriched,0)
        self.assertEqual(self.row(a),before)

    def test_fresh_install_and_fractional_source_window_coordinates(self):
        a=self.record('fractional')
        a['payload'].update(source_duration=135.466,sample_windows=[[0.,12.],[61.733,73.733],[123.466,135.466]])
        new=self.incoming(a)
        new['profile']['ai']['sample_times']=[1.25,6.,10.5,62.983,67.733,72.233,124.716,129.466,133.966]
        self.assertEqual(self.bootstrap([new]),1)
        self.assertEqual(self.index.seed_enriched,0)
        self.assertEqual(self.saved(new)[1]['ai'],new['profile']['ai'])
        self.assertEqual(self.bootstrap([new]),0)
        self.assertEqual(self.index.stats(),dict(indexed=1,measured=1))

    def test_transaction_rolls_back_observation_terms_and_marker(self):
        a=self.record('a');self.assertEqual(self.bootstrap([a]),1);before=self.row(a)
        candidate=self.incoming(a)
        with mock.patch.object(self.index,'_index_terms',side_effect=RuntimeError('injected term transaction failure')):
            with self.assertRaises(RuntimeError):self.bootstrap([candidate])
        self.assertEqual(self.row(a),before)
        self.assertEqual(self.index.seed_enriched,0)
        self.assertIsNone(self.index.db.execute('SELECT 1 FROM state WHERE name=?',(self.marker,)).fetchone())
        self.assertFalse(self.index.retrieve('emerald machine',measured=True))
        self.assertEqual(self.bootstrap([candidate]),0)
        self.assertEqual(self.index.seed_enriched,1)
        self.assertTrue(self.index.retrieve('emerald machine',measured=True))
