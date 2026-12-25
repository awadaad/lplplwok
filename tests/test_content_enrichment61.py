"""Actual hosted observation merge and installed-seed upgrade; metadata only."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from evaluation import content_enrichment61 as enrichment
from evaluation import content_enrichment_comparison61 as comparison
from studio import references


class ActualEnrichment61Tests(unittest.TestCase):
    def boot(self,index,raw):
        with mock.patch.object(Path,'read_bytes',return_value=raw), \
             mock.patch.object(references,'BUNDLED_REFERENCE_SHA256',hashlib.sha256(raw).hexdigest()):
            return index.bootstrap_seed()

    def test_exact_actual_observation_merge_without_prior_numeric_changes(self):
        before,old,spec=enrichment.source_data();after,accepted,rejected=enrichment.build()
        self.assertEqual(set(accepted),set(range(49,61)));self.assertFalse(rejected)
        # This exact historical comparison is frozen at 61 works, even when
        # runtime appends more; retain original raw record bytes.
        current=(enrichment.ROOT/'studio'/'reference_seed.json').read_text(encoding='utf-8')
        old_text=after.decode('utf-8')
        frozen=enrichment.record_spans(old_text)
        self.assertEqual(len(frozen),61)
        self.assertEqual([old_text[a:b] for a,b in frozen],
                         [current[a:b] for a,b in enrichment.record_spans(current)[:61]])
        self.assertEqual(hashlib.sha256(after).hexdigest(),
                         '64b0b06ce73ba8ffa57de9faad197427b255a45483962bdc68e43989f55b963b')  # pragma: allowlist secret
        a=json.loads(after)['records'];b=old['records'];self.assertEqual(len(a),len(b))
        self.assertEqual(sum(bool(r['origin']['model']) for r in a),51)
        self.assertEqual(sum(bool(r['origin']['model']) for r in b),39)
        self.assertEqual(a[:49],b[:49])
        for i in accepted:
            self.assertEqual(a[i]['payload'],b[i]['payload'])
            self.assertEqual({k:v for k,v in a[i]['profile'].items() if k!='ai'},b[i]['profile'])
            self.assertEqual(a[i]['profile']['ai'],dict(content=accepted[i]['content'],sample_times=accepted[i]['sample_times']))
            self.assertEqual(a[i]['origin']['source_commit'],b[i]['origin']['source_commit'])
            self.assertEqual(a[i]['origin']['validation_run'],b[i]['origin']['validation_run'])

    def test_actual_installed_library_upgrade_idempotence_and_owner_preference(self):
        before,old,_=enrichment.source_data();after,accepted,_=enrichment.build()
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'refs'
            with references.Index(db) as index:
                self.assertEqual(self.boot(index,before),61)
                prior={r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')}
                before_stats=index.cohort_stats()
                self.assertEqual(self.boot(index,after),0)
                self.assertEqual(index.seed_enriched,len(accepted))
                self.assertEqual(index.stats(),dict(indexed=61,measured=61));self.assertEqual(index.cohort_stats(),before_stats)
                updated={r['key']:tuple(r) for r in index.db.execute('SELECT * FROM refs')}
                for i,rec in enumerate(old['records']):
                    key='curated:'+rec['payload']['sha256']
                    if i not in accepted:
                        self.assertEqual(prior[key],updated[key]);continue
                    self.assertEqual(prior[key][2:4],updated[key][2:4])
                    p=json.loads(prior[key][4]);n=json.loads(updated[key][4])
                    self.assertEqual(p,{k:v for k,v in n.items() if k!='ai'})
                    self.assertEqual(n['ai'],dict(content=accepted[i]['content'],sample_times=accepted[i]['sample_times']))
                self.assertTrue(any(x['key']=='curated:'+old['records'][59]['payload']['sha256'] for x in index.retrieve('futuristic nightclub',measured=True)))
                self.assertEqual(self.boot(index,after),0);self.assertEqual(index.seed_enriched,0)
            with references.Index(db) as reopened:
                self.assertEqual(self.boot(reopened,after),0);self.assertEqual(reopened.seed_enriched,0)
                self.assertEqual({r['key']:tuple(r) for r in reopened.db.execute('SELECT * FROM refs')},updated)
            with references.Index(Path(td)/'owner') as owner:
                self.assertEqual(self.boot(owner,before),61)
                owner.mark_preferred(old['records'][49]['payload']['url'])
                key='curated:'+old['records'][49]['payload']['sha256']
                preferred=tuple(owner.db.execute('SELECT * FROM refs WHERE key=?',(key,)).fetchone())
                self.assertEqual(self.boot(owner,after),0);self.assertEqual(owner.seed_enriched,11)
                self.assertEqual(tuple(owner.db.execute('SELECT * FROM refs WHERE key=?',(key,)).fetchone()),preferred)
                self.assertEqual(owner.stats(),dict(indexed=61,measured=61))

    def test_frozen_new_before_after_comparison_is_reproducible(self):
        data=comparison.evaluate();self.assertEqual(data,comparison.evaluate())
        self.assertEqual(data['actual_new_content_observations'],12)
        self.assertEqual(data['same_measured_work_count'],61)
        for phase in ('before','after'):
            e=data[phase]['expanded_lexical']['metrics'];t=data[phase]['topic_lexical']['metrics']
            s=data[phase]['strict']['metrics'];r=data[phase]['routed']['metrics']
            self.assertEqual((e['first'],e['top3'],e['negative_false_admit']),(11,14,11))
            self.assertEqual((t['first'],t['top3'],t['negative_false_admit']),(6,7,1))
            self.assertEqual((s['first'],s['top3'],s['positive_abstain'],s['negative_false_admit']),(1,1,13,0))
            self.assertEqual((r['positive'],r['negative'],r['first'],r['top3'],r['positive_abstain'],r['negative_false_admit']),(14,12,1,1,13,0))
            self.assertEqual((r['no_direct_recovered_useful_topic_advisory'],r['no_direct_with_advisory_label']),(6,25))
        self.assertEqual(data['before']['routed']['metrics']['advisory_with_text_observation'],12)
        self.assertEqual(data['after']['routed']['metrics']['advisory_with_text_observation'],21)
