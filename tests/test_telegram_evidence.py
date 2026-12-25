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
            self.assertEqual(i.bootstrap_seed(),64)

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
        self.assertIn('Unique measured profiles: 64',result)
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
        self.assertIn('Unique measured profiles: 64',result)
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
        self.assertIn('Unique measured profiles: 64',result)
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
        self.assertIn('Unique measured profiles: 64',self.report())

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


if __name__=='__main__':unittest.main()
