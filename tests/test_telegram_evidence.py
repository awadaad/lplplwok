"""Read-only private evidence reports. No network, footage, music or Telegram."""
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from studio import discovery, references, telegram_evidence as t

NOW=1700000000


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(self.tmp); self.cache=self.root/'cache'; self.cache.mkdir()
        self.measured=self.cache/'reference_index.sqlite3'
        self.discovery=self.root/'local-discovery'/'discovery_index.sqlite3'

    def seed(self):
        with references.Index(self.measured) as i:
            self.assertEqual(i.bootstrap_seed(),68)

    def record(self,ident='abcdefghijk',genre='rap',subject='private example',observed=NOW-1,cohort='all'):
        return dict(kind='creator_supplied',id=ident,url=discovery._url(ident),title='Private-title-do-not-send',
                    channel_id='UC'+'a'*22,creator='Private-creator-do-not-send',views=1234567,likes=50,
                    provenance='https://example.com/private-provenance',observed_at=discovery._iso(observed),
                    genre=genre,subject=subject,cohort=cohort)

    def report(self,arg=''):
        return t.library_report(self.cache,self.root,arg,now=NOW)

    def test_seed_and_actual_query_evidence(self):
        self.seed();before=self.measured.read_bytes()
        with mock.patch.object(references.Index,'__init__',side_effect=AssertionError('migration forbidden')), \
             mock.patch.object(discovery.Catalog,'__init__',side_effect=AssertionError('pruning forbidden')):
            result=self.report('rap Tupac')
        self.assertIn('Unique measured profiles: 68',result)
        self.assertIn('rap: measured 0 match(es)',result)
        self.assertIn('Brief lexical retrieval (not verified identity): 0 match(es)',result)
        self.assertNotIn('Tupac',result)
        self.assertEqual(before,self.measured.read_bytes())
        with references.Index(self.measured) as index:
            expected=len(index.retrieve(t.GENRE_QUERIES['anime'],limit=t.LIMIT,measured=True))
        self.assertGreaterEqual(expected,1)
        self.assertIn(f'anime: measured {expected} match(es)',self.report())

    def test_missing_database_does_not_initialize(self):
        result=self.report()
        self.assertIn('Unique measured profiles: not initialized',result)
        self.assertIn('Fresh permissioned discovery-only leads: not initialized',result)
        self.assertFalse(self.measured.exists());self.assertFalse(self.discovery.parent.exists())

    def test_discovery_only_dedup_expiry_no_data_leaks(self):
        self.seed()
        with discovery.Catalog(self.discovery.parent,clock=lambda:NOW) as cat:
            rows=[self.record(),self.record(genre='cars'),self.record(cohort='month'),self.record('bcdefghijkl')]
            self.assertEqual(cat.import_records(rows)['accepted_rows'],4)
            # Stale and corrupt data injected directly to demonstrate read-side
            # exclusion without modifying the database.
            cat.db.execute('UPDATE hit SET observed=? WHERE id=?',(NOW-discovery.TTL,'bcdefghijkl'))
            cat.db.commit()
        before=self.discovery.read_bytes()
        result=self.report('rap private example')
        self.assertIn('Unique measured profiles: 68',result)
        self.assertIn('Fresh permissioned discovery-only leads: 1',result)
        self.assertIn('discovery-only 1',result)
        self.assertIn('Exact catalog subject-bucket leads: 1',result)
        for x in ('Private-title','Private-creator','private example','private-provenance','1234567','https://','abcdefghijk'):
            self.assertNotIn(x,result)
        self.assertEqual(before,self.discovery.read_bytes())

    def test_bad_rows_do_not_create_measured_or_discovery_evidence(self):
        self.seed()
        with references.Index(self.measured) as idx:
            idx.add([dict(site='yt',id='abcdefghijk',title='Unmeasured metadata')])
            idx.db.execute('INSERT INTO refs VALUES(?,?,?,?,?,?)',('unknown','{}','unknown',1.,'{"shot":1}','malformed'))
            idx.db.commit()
        with discovery.Catalog(self.discovery.parent,clock=lambda:NOW) as cat:
            cat.import_records([self.record()]);cat.db.execute('UPDATE video SET views=-1');cat.db.commit()
        result=self.report()
        self.assertIn('Unique measured profiles: 68',result)
        self.assertIn('Legacy editor metadata-only leads: 1',result)
        self.assertIn('Fresh permissioned discovery-only leads: 0',result)
        self.assertNotIn('Unmeasured metadata',result)

    def test_content_hash_deduplication_across_measured_modes(self):
        self.seed()
        with references.Index(self.measured) as idx:
            row=idx.db.execute('SELECT key,profile FROM refs LIMIT 1').fetchone()
            digest=row['key'].split(':')[1]
            idx.db.execute('INSERT INTO refs VALUES(?,?,?,?,?,?)',('local:'+digest,json.dumps(dict(site='local',title='local evidence')),
                        'local',1.,row['profile'],'local-authorized'))
            idx.db.commit()
        self.assertIn('Unique measured profiles: 68',self.report())

    def test_bad_schema_and_scope_are_not_zero(self):
        self.measured.write_bytes(b'Not a database')
        self.discovery.parent.mkdir(); self.discovery.write_bytes(b'Not a database')
        result=self.report('rap')
        self.assertIn('Unique measured profiles: unavailable',result)
        self.assertIn('Fresh permissioned discovery-only leads: unavailable',result)
        self.assertIn('Use /library [genre]',self.report('private path'))

    def test_owner_gate(self):
        self.assertTrue(t.owner_only(1,{'owner':1,'owner_chat':1},set()))
        self.assertTrue(t.owner_only(1,{}, {'1'}))
        self.assertFalse(t.owner_only(2,{'owner':1,'owner_chat':1},{'1','2'}))
        self.assertFalse(t.owner_only(2,{}, {'1','2'}))
        self.assertFalse(t.owner_only(-1,{}, {'-1'}))
        self.assertFalse(t.owner_only(1,{'owner':1,'owner_chat':2},{'1'}))
        self.assertFalse(t.owner_only(1,{'owner':1},{'2'}))

    def test_actual_bot_dispatch_no_jobs_settings_or_review_claim(self):
        import editor_ai as e
        bot=e.Bot.__new__(e.Bot)
        bot.cfg={'owner':1,'owner_chat':1,'chats':{}}
        bot.allowed={'1','2'}
        bot.send=mock.Mock();bot.enqueue=mock.Mock();bot.submit_job=mock.Mock()
        c={'selected':'unchanged'}
        with mock.patch.multiple(e,DATA=self.root,CACHE=self.cache),mock.patch.object(e,'save_cfg') as save:
            bot.command(2,c,'/library rap');self.assertIn('verified owner',bot.send.call_args.args[1])
            bot.command(1,c,'/library rap');self.assertIn('not initialized',bot.send.call_args.args[1])
            bot.cfg['last']={'1':{'path':'private-master-path'}}
            bot.command(1,c,'/review')
            self.assertIn('not available',bot.send.call_args.args[1])
            self.assertIn('not proof of delivery',bot.send.call_args.args[1])
            self.assertNotIn('private-master-path',bot.send.call_args.args[1])
            save.assert_not_called();bot.enqueue.assert_not_called();bot.submit_job.assert_not_called()
            self.assertEqual(c,{'selected':'unchanged'})


    def test_exact_seed_scope_and_actual_visual_eligibility(self):
        self.seed();before=self.measured.read_bytes()
        expected=dict(works=68,full_sampled=11,partial_sampled=57,unknown_scope=0,bounded_cadence=6,
                      groups=2,grouped_works=6,ungrouped_works=62,ambiguous_group=0,policy_units=64)
        examples=[('cars','car night',1,1,1,0),('rap','Tupac rap artist',0,2,0,0),
                  ('cars','car drifting tire smoke',0,1,0,0),('gym','gym power rack strength training',1,0,1,0),
                  ('football','American football practice receivers',1,0,0,1),
                  ('basketball','basketball dunk match highlights',0,3,0,0),('basketball','basketball fans New York',1,0,0,1)]
        for genre,brief,direct,withheld,partial,complete in examples:
            with self.subTest(brief=brief):
                with t._read_only(self.measured) as db:
                    r=t._read_measured(db,genre,brief)
                self.assertEqual(r['measured'],68);self.assertEqual(r['coverage'],expected)
                v=r['eligibility'];self.assertEqual((v['direct']['works'],v['withheld']),(direct,withheld))
                self.assertEqual((v['direct']['partial_sampled'],v['direct']['full_sampled']),(partial,complete))
                self.assertEqual(v['cross_style'],3)
                report=self.report(genre+' '+brief)
                self.assertIn(f'Direct visual-brief eligibility: {direct} measured work(s)',report)
                self.assertIn(f'Withheld content-only candidates: {withheld}',report)
                self.assertIn('does not establish an exact scene',report)
                self.assertIn('11 full declared durations sampled, 57 partial-window, 0 unknown scope; 6 bounded cadence profiles.',report)
                self.assertIn('Explicit policy vote units: 64',report)
                self.assertNotIn(brief,report)
                if not direct:self.assertIn('No eligible direct measured context',report)
        self.assertEqual(before,self.measured.read_bytes())

    def test_scope_and_cohort_conflicts_do_not_invent_complete_coverage_or_votes(self):
        self.seed()
        with references.Index(self.measured) as idx:
            row=idx.db.execute("SELECT key,payload,profile FROM refs WHERE json_extract(payload,'$.source_group') IS NOT NULL LIMIT 1").fetchone()
            digest=row['key'].split(':')[1];payload=json.loads(row['payload'])
            idx.db.execute('INSERT INTO refs VALUES(?,?,?,?,?,?)',('local:'+digest,json.dumps(dict(site='local',title='private-local-reference',source_group='other-reviewed-cohort')),
                        'local',1.,row['profile'],'local-authorized'))
            idx.db.commit()
            bad=idx.db.execute("SELECT key,payload FROM refs WHERE json_extract(payload,'$.source_group') IS NULL AND mode='curated-visual-only' LIMIT 1").fetchone()
            p=json.loads(bad['payload']);p['sample_windows']=[[0.,10.],[5.,15.]]
            idx.db.execute('UPDATE refs SET payload=? WHERE key=?',(json.dumps(p),bad['key']));idx.db.commit()
        before=self.measured.read_bytes()
        with t._read_only(self.measured) as db:r=t._read_measured(db,'cars','car night')
        self.assertEqual(r['measured'],68);c=r['coverage']
        self.assertEqual(c['ambiguous_group'],1);self.assertEqual(c['unknown_scope'],2)
        self.assertLessEqual(c['policy_units'],64);self.assertEqual(c['full_sampled']+c['partial_sampled']+c['unknown_scope'],68)
        self.assertEqual(before,self.measured.read_bytes());self.assertNotIn('private-local-reference',self.report('cars car night'))

    def test_frozen_real68_brief_diagnostic_matches_actual_editor_eligibility(self):
        # Compare actual production routes, not genre-name heuristics, against
        # both earlier frozen reference-use and user-domain evaluation cases.
        from test_references import (evaluate_reference_use_flow,evaluate_user_domain_holdout,
                                     FROZEN_REFERENCE_USE_JSON,USER_VISUAL_DOMAIN_HOLDOUT_JSON)
        self.seed();before=self.measured.read_bytes()
        previous=evaluate_reference_use_flow();current=evaluate_user_domain_holdout()
        labels=json.loads(FROZEN_REFERENCE_USE_JSON);total=0
        with t._read_only(self.measured) as db:
            for section in ('calibration','holdout'):
                for case,proof in zip(labels[section],previous[section]['results']):
                    self.assertEqual(case['id'],proof['id'])
                    d=t._read_measured(db,'other',case['query'].casefold())['eligibility']
                    self.assertIsNotNone(d);self.assertEqual(d['direct']['works'],proof['clean']['watched'],case['id'])
                    self.assertEqual(d['withheld'],len(proof['clean']['route']['advisory']),case['id']);total+=1
                for proof in current[section]['results']:
                    d=t._read_measured(db,'other',proof['topic'].casefold())['eligibility']
                    self.assertIsNotNone(d);self.assertEqual(d['direct']['works'],proof['watched'],proof['id'])
                    self.assertEqual(d['withheld'],proof['withheld'],proof['id']);total+=1
        self.assertEqual(total,48);self.assertEqual(before,self.measured.read_bytes())


if __name__=='__main__':unittest.main()
