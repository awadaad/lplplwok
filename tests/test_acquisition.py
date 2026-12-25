"""Offline acquisition control tests: actual routing, hypothetical receipts.
No provider/media download or real person recognition."""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import math
import tempfile
import unittest
from unittest import mock

import numpy as np
from studio import acquisition
from studio.analysis_memo import AnalysisMemo


def video(i):return f'video{i:06d}'
def sha(i):return hashlib.sha256(str(i).encode()).hexdigest()


def receipt(i,vid=None,start=0.,end=8.,duration=8.,clock=None,verified=True):
    r=dict(vid=vid or video(i),sha256=sha(i),duration=duration,identity='verified' if verified else 'unavailable',
           quality='verified' if verified else 'unavailable',relevance='verified' if verified else 'unavailable',
           windows=[dict(start=start,end=end)] if verified else [])
    if clock is not None:r.update(section_start=clock,section_end=clock+duration,section_clock_verified=True)
    return r


class AcquisitionPlanTests(unittest.TestCase):
    def test_name_anchors_use_case_and_no_soundtrack_scene_inference(self):
        plan=acquisition.query_plan('Ava Star','football','Ava Star tunnel entrance edit set to a rap song',['Ava Étoile'])
        self.assertEqual(plan[0]['query'],'Ava Star')
        self.assertEqual(plan[1]['query'],'Ava Étoile')
        self.assertEqual(plan[2]['purpose'],'context')
        self.assertTrue(all(any(acquisition.name_in_text(n,p['query']) for n in ('Ava Star','Ava Étoile')) for p in plan))
        unknown=acquisition.query_plan('Ava Star','other')
        self.assertFalse(any('live performance' in p['query'] or 'official video' in p['query'] for p in unknown))
        self.assertTrue(acquisition.person_name_only('Ava Star','make a cinematic edit of Ava Star set to a rap song'))
        self.assertFalse(acquisition.person_name_only('Ava Star','Ava Star training in a gym'))
        self.assertFalse(acquisition.person_name_only('Ava Star','Ava Star walking out of prison'))
        self.assertFalse(acquisition.person_name_only('Ava Star','Ava Star portrait video'))

    def test_metadata_ownership_hint_not_source_binding(self):
        import editor_ai as e
        self.assertFalse(acquisition.name_in_text('Ann','Joanne at home'))
        self.assertTrue(acquisition.channel_hint('Ava Star','AvaStarTopic'))
        self.assertFalse(e.footage_relevance({'title':'Ava Star interview','channel':'AvaStarOfficial','views':99999999},'Ava Star')[1])
        self.assertLessEqual(e.footage_relevance({'title':'Other athlete highlights | Ava Star','channel':'fan','views':999999999},'Ava Star')[0],0)
        self.assertGreater(e.footage_relevance({'title':'Live on stage','channel':'AvaStarTopic'},'Ava Star')[0],0)
        mocked=mock.Mock();mocked.json.return_value={'type':'standard','title':'Ava Étoile','wikibase_item':'Q123','description':'Association football player and coach'}
        with mock.patch('requests.get',return_value=mocked) as req:
            context=e.acquisition_subject_context('Ava Star')
        self.assertEqual(req.call_count,1)
        self.assertEqual(context['aliases'],['Ava Étoile'])
        self.assertEqual(e.subject_category({'name':'Ava Star','facts':context['facts']}),'football')
        mocked.json.return_value={'type':'disambiguation','title':'Ava Star','wikibase_item':'Q99','description':'rapper'}
        with mock.patch('requests.get',return_value=mocked):
            self.assertEqual(e.acquisition_subject_context('Ava Star'),{'facts':[],'aliases':[]})

    def test_preview_diversity_and_rejected_reserve_are_not_discarded(self):
        rows=[dict(id=video(i),rel=100-i,channel='single',q_purpose='identity',text_rejected=False) for i in range(20)]
        rows += [dict(id=video(20),rel=1,channel='different',q_purpose='action',text_rejected=False),
                 dict(id=video(21),rel=.5,channel='third',q_purpose='context',text_rejected=False),
                 dict(id=video(22),rel=0,channel='reserve',q_purpose='archive',text_rejected=True)]
        picked=acquisition.preview_batch(rows,set(),8);ids={e['id'] for e in picked}
        self.assertEqual(len(ids),8)
        self.assertTrue({video(20),video(21),video(22)}<=ids)
        later=acquisition.preview_batch(rows,ids,20)
        self.assertFalse(ids&{e['id'] for e in later})
        self.assertEqual(len(ids)+len(later),len(rows))

    def test_verified_coverage_not_raw_mass_overlap_or_duplicate(self):
        bad=[receipt(i,verified=False) for i in range(12)]
        r=acquisition.verified_coverage(bad,30,8)
        self.assertEqual(r['seconds'],0);self.assertFalse(r['met'])
        self.assertEqual(r['unverified_packets'],12)
        # One source with unknown offset cannot supply additive independent
        # durations. Verified source-clock intervals can union only if exact.
        a=receipt(1,vid=video(1),clock=0)
        b=receipt(2,vid=video(1),clock=4)
        c=receipt(3,vid=video(1))
        d=dict(receipt(4,vid=video(2)),sha256=a['sha256'])
        e=dict(receipt(5,vid=video(3)),relevance='unavailable')
        r=acquisition.verified_coverage([a,b,c,d,e],30,8)
        self.assertEqual(r['by_source'],{video(1):12.})
        self.assertEqual(r['sources'],1);self.assertFalse(r['met'])
        r=acquisition.verified_coverage([receipt(i) for i in range(8)],30,8)
        self.assertEqual(r['target_seconds'],60.)
        self.assertTrue(r['met'])
        initial=acquisition.work_budget(acquisition.verified_coverage([],30,8),0,8,8)
        expanded=acquisition.work_budget(acquisition.verified_coverage(bad,30,8),4,8,8)
        self.assertGreater(expanded['sources'],initial['sources'])
        self.assertLessEqual(expanded['sources'],acquisition.MAX_SOURCE_ATTEMPTS)
        self.assertLessEqual(expanded['previews'],acquisition.MAX_PRESCREENS)


class RealGatherRoutingTests(unittest.TestCase):
    def test_raw_first_batch_cannot_stop_before_usable_later_coverage(self):
        import editor_ai as e
        searched=[];prescreened=[];attempt_batches=[];messages=[]
        short_id=video(17)
        def entry(i,d=60,title=None):
            return dict(id=video(i),duration=d,title=title or f'Ava Star interview {i}',channel=f'channel{i}',site='yt')
        def search(q,n,site):
            searched.append(q)
            if 'en concert' in q or 'Étoile' in q or 'meilleurs' in q or 'moments' in q:
                return [entry(i) for i in range(10,17)]+[entry(17,20)]
            return [entry(i) for i in range(4)]+[entry(17,20)]
        def screen(cands,name,ref,progress,limit):
            selected=list(cands)[:limit]
            prescreened.extend(x['id'] for x in selected)
            for x in selected:
                x.update(R=.8,Q=1.,cls='highly relevant',why=['metadata and preview candidate only'],qwhy=['resolution'],
                         dhash=None,meta={'max_h':1080})
            return selected
        def download(picks,dest,name,per_video,clip_len,progress,done_ids,*,deadline=None):
            self.assertIsNotNone(deadline)
            attempt_batches.append([x['id'] for x in picks]);out=[]
            for x in picks:
                done_ids.add(x['id'])
                for j in range(3):
                    out.append((f'{x["id"]}_{j}.mp4',{'vid':x['id'],'title':x['title'],'duration':8.}))
            return out
        def review(rows,*args,**kwargs):
            result=[]
            for path,m in rows:
                i=int(m['vid'][5:]);j=int(path.split('_')[-1].split('.')[0])
                # Bad initial batch has >70 raw seconds but zero actual
                # hypothetical verified windows. Later distinct sources qualify.
                r=receipt(i*10+j,vid=m['vid'],verified=i>=10)
                m['acquisition_review']=r;result.append(r)
            return result
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            stack.enter_context(mock.patch.object(e,'acquisition_subject_context',return_value={'facts':[('WORK','rapper')],'aliases':[]}))
            stack.enter_context(mock.patch.object(e,'wikidata_is_human',return_value=True))
            identity=stack.enter_context(mock.patch.object(e,'reference_identity',return_value={'entity_bound':True}))
            stack.enter_context(mock.patch.object(e,'person_locale',return_value={'langs':['fr'],'names':['Ava Étoile'],'country':'FR'}))
            stack.enter_context(mock.patch.object(e,'_search',side_effect=search))
            stack.enter_context(mock.patch.object(e,'_ytdlp',return_value=[]))
            stack.enter_context(mock.patch.object(e,'sh',return_value=mock.Mock(stdout=b'{}')))
            stack.enter_context(mock.patch.object(e,'prescreen',side_effect=screen))
            stack.enter_context(mock.patch.object(e,'_download_moments',side_effect=download))
            stack.enter_context(mock.patch.object(e,'review_acquired_footage',side_effect=review))
            # The orchestration must not interpret a missing real helper as
            # unavailable in this explicitly hypothetical receipt control.
            stack.enter_context(mock.patch.object(e,'acquisition_receipt',create=True,return_value=None))
            result=e.gather_footage('Ava Star',td,lambda text=None,**kw:messages.append(text),n_videos=8,
                                    brief='make an edit of Ava Star',target_length=30)
        identity.assert_called_once_with('Ava Star',{},expected_entity_id=None)
        self.assertEqual(len(attempt_batches[0]),4)
        self.assertEqual(len(attempt_batches[0])*3,12)
        self.assertGreater(len(attempt_batches[0])*3*8,70)
        self.assertGreater(len(attempt_batches),1)
        self.assertTrue(any('Étoile' in q or 'en concert' in q for q in searched))
        self.assertIn(short_id,prescreened)
        ids=[vid for batch in attempt_batches for vid in batch]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(set(attempt_batches[0])<set(x[1]['vid'] for x in result))
        self.assertTrue(any('verified coverage target reached' in str(m) for m in messages))
        self.assertTrue(all(not x[1].get('official') for x in result))

    def test_expired_acquisition_ceiling_never_launches_later_source_or_retry(self):
        # Actual adaptive gather and actual receipt-driven downloader. Only
        # transport/search/subject/coverage service inputs are mocked. One
        # local silent source stands in for a completed 8s first section.
        import editor_ai as e
        import shutil,subprocess,threading
        from types import SimpleNamespace
        clock=[0.];attempts=[];messages=[];real_sh=e.sh
        def entry(i):return dict(id=video(i),duration=60,title=f'Ava Star interview {i}',channel=f'channel{i}',site='yt')
        def search(q,n,site):return [entry(i) for i in range(5)]
        def screen(cands,name,ref,progress,limit):
            selected=list(cands)[:limit]
            for x in selected:x.update(R=.8,Q=1.,cls='highly relevant',why=['candidate'],qwhy=['resolution'],dhash=None,meta={'max_h':1080})
            return selected
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            folder=Path(td).resolve();video_path=folder/'silent-local.mp4';dest=folder/'downloads'
            subprocess.run([e.FFMPEG,'-v','error','-y','-f','lavfi','-i','testsrc2=size=128x72:rate=15',
                            '-t','8','-an','-c:v','libx264','-pix_fmt','yuv420p',str(video_path)],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=20)
            def sh(cmd,**kwargs):
                if cmd[0]!='mock-yt-dlp':return real_sh(cmd,**kwargs)
                if '--download-sections' not in cmd:
                    return SimpleNamespace(returncode=0,stdout=b'{}',stderr=b'')
                attempts.append(cmd)
                ident=cmd[-1].split('=')[-1]
                a,b=map(float,cmd[cmd.index('--download-sections')+1][1:].split('-'))
                receipt_path=Path(cmd[cmd.index('--print-to-file')+2].replace('%%','%'))
                clip_path=receipt_path.parent/f'moment_{a:.1f}.mp4'
                shutil.copyfile(video_path,clip_path)
                receipt_path.write_text('\t'.join(map(json.dumps,[ident,a,b,str(clip_path)]))+'\n',encoding='utf-8')
                clock[0]=11.  # First in-flight source completes after 10s soft ceiling.
                return SimpleNamespace(returncode=1,stdout=b'',stderr=b'fixture partial group')
            stack.enter_context(mock.patch.object(e,'CANCEL',threading.Event()))
            stack.enter_context(mock.patch.object(e,'YT_BLOCK',{'bot':False,'login':False}))
            stack.enter_context(mock.patch.object(e,'DL_ERRORS',[]))
            stack.enter_context(mock.patch.object(e.time,'monotonic',side_effect=lambda:clock[0]))
            stack.enter_context(mock.patch.object(acquisition,'SOFT_DEADLINE_S',10.))
            stack.enter_context(mock.patch.object(e,'acquisition_subject_context',return_value={'facts':[('WORK','rapper')],'aliases':[]}))
            stack.enter_context(mock.patch.object(e,'wikidata_is_human',return_value=True))
            stack.enter_context(mock.patch.object(e,'reference_identity',return_value={'entity_bound':True}))
            stack.enter_context(mock.patch.object(e,'person_locale',side_effect=AssertionError('no new search after ceiling')))
            stack.enter_context(mock.patch.object(e,'_search',side_effect=search))
            stack.enter_context(mock.patch.object(e,'_ytdlp',return_value=['mock-yt-dlp','--ignore-config']))
            stack.enter_context(mock.patch.object(e,'sh',side_effect=sh))
            stack.enter_context(mock.patch.object(e,'prescreen',side_effect=screen))
            # Unreviewed material does not count towards verified usable coverage.
            stack.enter_context(mock.patch.object(e,'review_acquired_footage',return_value=[]))
            outcome={}
            result=e.gather_footage('Ava Star',dest,lambda text=None,**kw:messages.append(text),n_videos=8,target_length=30,deadline=10.,outcome=outcome)
            self.assertEqual(outcome['coverage_summary'],messages[-1])
            self.assertEqual(len(attempts),1,'adaptive batch launched a new source/retry after soft ceiling')
            self.assertEqual(len(result),1)
            self.assertEqual(result[0][1]['sha256'],hashlib.sha256(Path(result[0][0]).read_bytes()).hexdigest())
            self.assertTrue(any('acquisition time safety ceiling' in str(m) for m in messages))
            self.assertTrue(any('verified coverage incomplete/unavailable' in str(m) for m in messages))

    def test_actual_preflight_binds_transport_bytes_and_memo_no_stale_identity(self):
        import editor_ai as e
        info=dict(has_video=True,has_audio=False,duration=8.,w=1920,h=1080,fps=30.)
        ref={'entity_bound':True}
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'source.mp4';p.write_bytes(b'local silent fixture placeholder')
            digest=hashlib.sha256(p.read_bytes()).hexdigest()
            meta={'vid':video(1),'sha256':digest,'section_clock_verified':True,'section_start':30.,'section_end':38.}
            memo=AnalysisMemo()
            def actual_receipt(an,inf,m,identity_required):
                self.assertTrue(an['acquisition_identity_reference_verified'])
                self.assertTrue(m['person_name_only'])
                return dict(vid=m['vid'],sha256=m['sha256'],duration=inf['duration'],
                            identity='verified',quality='verified',relevance='verified',windows=[{'start':1.,'end':4.}])
            with mock.patch.object(e,'media_info',return_value=info),mock.patch.object(e,'analyze',return_value={'n':32}) as analyze, \
                 mock.patch.object(e,'find_main_person',return_value=True),mock.patch.object(e,'acquisition_receipt',create=True,side_effect=actual_receipt) as bind:
                result=e.review_acquired_footage([(str(p),meta)],'Ava Star',ref,True,True,memo=memo)
                self.assertEqual(result[0]['windows'],[{'start':1.,'end':4.}])
                self.assertFalse(result[0]['section_clock_verified'])
                # Exact raw config/file reuse, no cached identity mutation.
                sig=memo.source(p);raw,reused=memo.get(sig,'raw',e.source_analysis_config(info),lambda: self.fail('raw analysis not reused'))
                self.assertTrue(reused);self.assertNotIn('acquisition_identity_reference_verified',raw)
                bad=dict(meta,sha256='0'*64)
                result=e.review_acquired_footage([(str(p),bad)],'Ava Star',ref,True,True)
                self.assertEqual(result[0]['windows'],[])
                result=e.review_acquired_footage([(str(p),meta)],'Ava Star',{'entity_bound':False},True,True)
                self.assertEqual(result[0]['windows'],[])
                analyze.assert_called_once();bind.assert_called_once()
            def mutate(*a,**kw):
                p.write_bytes(b'mutated during actual analysis')
                return {'n':32}
            with mock.patch.object(e,'media_info',return_value=info),mock.patch.object(e,'analyze',side_effect=mutate), \
                 mock.patch.object(e,'find_main_person',return_value=True),mock.patch.object(e,'acquisition_receipt',create=True,side_effect=AssertionError('stale receipt must not be used')):
                result=e.review_acquired_footage([(str(p),meta)],'Ava Star',ref,True,True)
                self.assertEqual(result[0]['windows'],[])

    def test_bound_named_wiki_reference_never_first_search_hit(self):
        import editor_ai as e
        import requests
        a=np.eye(2,128,dtype=np.float32)[0]
        img=np.full((12,12,3),20,np.uint8)
        with tempfile.TemporaryDirectory() as td, mock.patch.object(e,'FACES_DIR',Path(td)),mock.patch.object(e,'face_recognizer',return_value=None):
            summary={'type':'standard','title':'Ava Star','wikibase_item':'Q123','originalimage':{'source':'https://example.test/owner.jpg'}}
            response=mock.Mock();response.json.return_value=summary
            claims=mock.Mock();claims.json.return_value={'claims':{}}
            with mock.patch('requests.get',side_effect=[response,claims]) as get,mock.patch.object(e,'_get_image',return_value=img),mock.patch.object(e,'face_embeds',return_value=[a]):
                ref=e.reference_identity('Ava Star',{})
            self.assertTrue(ref['entity_bound']);self.assertEqual(ref['sources'],['Wikipedia photo'])
            self.assertEqual(get.call_args_list[1].kwargs['params']['entity'],'Q123')
            self.assertNotIn('search',get.call_args_list[1].kwargs['params'])
            response.json.return_value={'type':'disambiguation','title':'Ava Star','wikibase_item':'Q123'}
            with mock.patch('requests.get',return_value=response) as get,mock.patch.object(e,'_get_image',side_effect=AssertionError('disambiguated image must not be fetched')):
                self.assertIsNone(e.reference_identity('Ava Star',{}))
            get.assert_called_once()


class AcquisitionAdditionalControls(unittest.TestCase):
    def test_alias_metadata_is_one_spaced_hint_not_ownership_or_identity(self):
        import editor_ai as e
        candidate=dict(id=video(1),title='Public appearance',channel='AvaStarTopic',official=False,channel_hint=True,
                       subject_aliases=['Ava Star','Ava Étoile','Ava Étoile'],rel=.75)
        with mock.patch.object(e,'yt_meta',return_value={'title':'Ava Étoile interview','description':'Ava Étoile appearance','tags':['Ava Étoile'],'max_h':1080}), \
             mock.patch.object(e,'channel_known',return_value=None),mock.patch.object(e,'_get_image',return_value=None):
            row=e.prescreen([candidate],'Ava Star',None,limit=1)[0]
        self.assertFalse(row['official'])
        self.assertIn('channel name hint (ownership unverified)',row['why'])
        self.assertEqual(row['why'].count('name in title'),1)
        self.assertEqual(row['why'].count('name in tags/description'),1)
        self.assertIn('metadata only (no preview frames checked)',row['why'])

    def test_restricted_source_stops_new_search_and_acquisition_truthfully(self):
        import editor_ai as e
        calls=[];searches=[]
        def search(q,n,site):
            searches.append(q)
            return [dict(id=video(i),title='Ava Star interview',channel=f'channel{i}',duration=60,site='yt') for i in range(5)]
        def screen(cands,name,ref,progress,limit):
            for x in cands:x.update(cls='highly relevant',R=.8,Q=1.,why=['candidate'],qwhy=['res'],dhash=None,meta={'max_h':1080})
            return cands
        def download(*args,**kwargs):
            self.assertIsNotNone(kwargs.get('deadline'))
            calls.append(1);e.YT_BLOCK['bot']=True;e.DL_ERRORS.append('restricted access')
            return []
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            stack.enter_context(mock.patch.object(e,'YT_BLOCK',{'bot':False,'login':False}))
            stack.enter_context(mock.patch.object(e,'acquisition_subject_context',return_value={'facts':[],'aliases':[]}))
            stack.enter_context(mock.patch.object(e,'wikidata_is_human',return_value=True))
            stack.enter_context(mock.patch.object(e,'reference_identity',return_value={'entity_bound':True}))
            stack.enter_context(mock.patch.object(e,'_search',side_effect=search))
            locale=stack.enter_context(mock.patch.object(e,'person_locale',side_effect=AssertionError('no additional search after restriction')))
            stack.enter_context(mock.patch.object(e,'_ytdlp',return_value=[]))
            stack.enter_context(mock.patch.object(e,'sh',return_value=mock.Mock(stdout=b'{}')))
            stack.enter_context(mock.patch.object(e,'prescreen',side_effect=screen))
            stack.enter_context(mock.patch.object(e,'_download_moments',side_effect=download))
            with self.assertRaisesRegex(e.UserError,'restricts access'):
                e.gather_footage('Ava Star',td,n_videos=8,target_length=30)
        self.assertEqual(len(calls),1);locale.assert_not_called()
        self.assertLessEqual(len(searches),5)
