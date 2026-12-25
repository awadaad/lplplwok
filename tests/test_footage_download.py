"""Receipt-driven remote footage transport. Silent local fixtures, never a network request."""
import json
import random
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import editor_ai as e


class RequestedMomentCoverage(unittest.TestCase):
    """Pure requested-time controls; no source, network, decoder or audio."""

    def plan(self, duration=120., count=3, length=8., previews=(), heat=(), **evidence):
        return e._requested_moments(dict(preview_match_t=previews, **evidence),
                                    dict(heatmap=heat), duration, count, length)

    def verify(self, rows, duration, count, length):
        self.assertEqual(len(rows),count)
        prior=0.
        for start,end in rows.items():
            self.assertGreaterEqual(start,prior)
            self.assertGreaterEqual(start,0.)
            self.assertLessEqual(end,duration)
            self.assertGreaterEqual(end-start,.5)
            self.assertAlmostEqual(end-start,length,places=7)
            prior=end

    @staticmethod
    def hp(center, value=1.):
        return dict(start_time=center-1.,end_time=center+1.,value=value)

    def test_sparse_heatmap_fills_remaining_distinct_source_regions(self):
        rows=self.plan(heat=[self.hp(45.)])
        self.verify(rows,120.,3,8.)
        self.assertEqual(rows[41.],49.)
        self.assertLess(min(rows),24.)
        self.assertGreater(max(rows),90.)

    def test_sparse_preview_fills_remaining_regions_without_claiming_identity(self):
        evidence={'official':False}
        rows=self.plan(previews=[90.],**evidence)
        self.verify(rows,120.,3,8.)
        self.assertEqual(rows[86.],94.)
        self.assertLess(min(rows),24.)
        self.assertEqual(evidence,{'official':False})

    def test_nearby_engagement_cannot_displace_storyboard_hint(self):
        rows=self.plan(previews=[49.],heat=[self.hp(45.,100.),self.hp(90.,2.)])
        self.verify(rows,120.,3,8.)
        self.assertEqual(rows[45.],53.)
        self.assertNotIn(41.,rows)
        self.assertEqual(rows[86.],94.)

    def test_interview_surplus_is_filled_but_remains_bounded(self):
        rows=self.plan(heat=[self.hp(60.)],q='artist interview footage')
        self.verify(rows,120.,5,8.)
        self.assertEqual(rows[56.],64.)
        self.assertLess(min(rows),24.)
        self.assertGreater(max(rows),90.)

    def test_legacy_no_hints_portfolio_preserved(self):
        self.assertEqual(self.plan(duration=60.),{5.:13.,26.:34.,47.:55.})
        self.assertEqual(self.plan(duration=60.,count=1),{5.:13.})

    def test_tight_source_capacity_and_short_tail_no_overlap_or_overrun(self):
        rows=self.plan(duration=25.,previews=[8.1])
        self.verify(rows,25.,3,8.)
        self.assertTrue(any(start<=8.1<end for start,end in rows.items()))
        self.verify(self.plan(duration=6.05,previews=[2.5]),
                    6.05,1,6.)
        self.assertEqual(self.plan(duration=.49),{})

    def test_duplicate_near_hints_do_not_create_redundant_windows(self):
        rows=self.plan(previews=[42.,42.,42.1,80.],heat=[self.hp(41.),self.hp(79.)])
        self.verify(rows,120.,3,8.)
        self.assertEqual(rows[38.],46.)
        self.assertEqual(rows[76.],84.)

    def test_malformed_and_out_of_source_hints_never_poison_portfolio(self):
        malformed=[None, {'start_time':-3.,'end_time':40.,'value':99.},
                   {'start_time':30.,'end_time':999.,'value':99.},
                   {'start_time':40.,'end_time':39.,'value':99.},self.hp(float('nan'))]
        self.assertEqual(self.plan(duration=60.,previews=[None,float('inf'),-1,60.,100,{}],
                                   heat=malformed), self.plan(duration=60.))
        self.assertEqual(self.plan(duration=60.,previews=42,heat=77),self.plan(duration=60.))

    def test_exact_source_end_and_repeatability(self):
        args=dict(duration=26.09,count=3,previews=[.2,25.9],heat=[self.hp(13.)])
        rows=self.plan(**args)
        self.verify(rows,26.09,3,8.)
        self.assertEqual(rows,self.plan(**args))
        self.assertTrue(any(start<=.2<end for start,end in rows.items()))
        self.assertTrue(any(start<=25.9<end for start,end in rows.items()))


class SectionDownload(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.dest=self.home/'results';self.dest.mkdir()
        self.enterContext(patch.dict(e.YT_BLOCK,bot=False,login=False))
        self.enterContext(patch.object(e,'DL_ERRORS',[]))
        e.CANCEL.clear();self.addCleanup(e.CANCEL.clear)
        self.real_sh=e.sh
        self.attempts=[]
        self.notes=[]

    def clip(self,name,duration,audio=False):
        path=self.home/name
        cmd=[e.FFMPEG,'-v','error','-y','-f','lavfi','-i','testsrc2=size=128x72:rate=15']
        # Silence only; deliberately mux a silent audio stream to prove the
        # video-only verifier rejects even an inaudible audio track.
        if audio:
            cmd+=['-f','lavfi','-i','anullsrc=r=48000:cl=mono','-c:a','aac']
        else:
            cmd+=['-an']
        cmd+=['-t',str(duration),'-c:v','libx264','-pix_fmt','yuv420p',str(path)]
        subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=20)
        return path

    def item(self,ident='fixtureID',duration=60,license_label='Fixture license assertion'):
        return dict(id=ident,url=f'https://example.test/{ident}',title='Authorized synthetic visual fixture',
                    duration=duration,official=False,q='fixture',
                    meta=dict(duration=duration,title='Visual fixture',license=license_label))

    def requested(self,cmd):
        return [cmd[i+1] for i,value in enumerate(cmd) if value=='--download-sections']

    def receipt_path(self,cmd):
        return Path(cmd[cmd.index('--print-to-file')+2].replace('%%','%'))

    def section(self,cmd,ident,a,b,source=None,record=True,external=None):
        receipt=self.receipt_path(cmd)
        path=receipt.parent/f'moment_{a:.1f}.mp4'
        if source is not None:
            shutil.copyfile(source,path)
        else:
            path.write_bytes(b'corrupt placeholder, not a video')
        if record:
            row=[ident,a,b,str(external or path)]
            with receipt.open('a',encoding='utf-8') as f:f.write('\t'.join(map(json.dumps,row))+'\n')
        return path

    def whole(self,cmd,ident,source):
        receipt=self.receipt_path(cmd);p=receipt.parent/'whole.mp4'
        shutil.copyfile(source,p)
        receipt.write_text('\t'.join(map(json.dumps,[ident,str(p)]))+'\n',encoding='utf-8')

    def result(self,code=0,stderr=b''):
        return SimpleNamespace(returncode=code,stdout=b'',stderr=stderr)

    def run_download(self,transport,picks=None,per_video=3,clip_len=8,progress=None,deadline=None,prefix=None):
        def sh(cmd,**kwargs):
            if cmd[0]!='mock-yt-dlp':
                return self.real_sh(cmd,**kwargs)
            self.attempts.append((cmd,kwargs))
            self.assertEqual(cmd[cmd.index('-f')+1],e.REMOTE_VIDEO_FORMAT)
            self.assertIn('[acodec=none]',e.REMOTE_VIDEO_FORMAT)
            self.assertNotIn('--cookies-from-browser',cmd)
            self.assertNotIn('--extractor-args',cmd)
            self.assertIn('--no-playlist',cmd)
            self.assertTrue(kwargs['timeout']<=360)
            return transport(cmd,**kwargs)
        def observe(text=None,**kwargs):
            self.notes.append((text,kwargs))
            if progress is not None:progress(text,**kwargs)
        done=set()
        with patch.object(e,'_ytdlp',side_effect=prefix or (lambda:['mock-yt-dlp','--ignore-config'])),patch.object(e,'sh',side_effect=sh):
            out=e._download_moments(picks or [self.item()],self.dest,'Fixture',per_video,clip_len,observe,done,deadline=deadline)
        return out,done

    def test_partial_group_retries_only_missing_exact_receipts_and_preserves_good_sections(self):
        video=self.clip('valid.mp4',8)
        stale=self.dest/'fixtureID_26.0.mp4';stale.write_bytes(b'old corrupt clip')
        def transport(cmd,**kw):
            if len(self.attempts)==1:
                self.assertEqual(self.requested(cmd),['*5.0-13.0','*26.0-34.0','*47.0-55.0'])
                self.section(cmd,'fixtureID',5,13,video)
                self.section(cmd,'fixtureID',26,34)
                self.section(cmd,'fixtureID',47,55,video,record=False)
                return self.result(1,b'fixture: partial delivery')
            self.assertEqual(self.requested(cmd),['*26.0-34.0','*47.0-55.0'])
            self.section(cmd,'fixtureID',26,34,video);self.section(cmd,'fixtureID',47,55,video)
            return self.result()
        out,done=self.run_download(transport)
        self.assertEqual(len(self.attempts),2)
        self.assertEqual(done,{'fixtureID'})
        self.assertEqual([x['section_requested_start'] for _,x in out],[5.,26.,47.])
        self.assertEqual([x['section_requested_end'] for _,x in out],[13.,34.,55.])
        self.assertEqual(len({p for p,_ in out}),3)
        self.assertEqual(stale.read_bytes(),b'old corrupt clip')
        for path,meta in out:
            self.assertNotEqual(Path(path),stale)
            self.assertEqual(Path(path).read_bytes(),video.read_bytes())
            self.assertEqual(meta['sha256'],hashlib.sha256(Path(path).read_bytes()).hexdigest())
            self.assertEqual(e._remote_clip_duration(path,8),8.)
            self.assertTrue(meta['video_only_verified']);self.assertFalse(meta['source_time_exact'])
            self.assertEqual(meta['source_rights'],'unverified')
            self.assertEqual(meta['source_license_claim'],'Fixture license assertion')
        self.assertTrue(any('1/3' in str(text) for text,_ in self.notes))
        self.assertEqual(list(self.dest.glob('.footage-*')),[])

    def test_access_restriction_stops_retry_but_preserves_finished_sections(self):
        video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            self.section(cmd,'fixtureID',5,13,video)
            return self.result(1,b'ERROR: Sign in to confirm you are not a bot; secret-url-marker')
        out,done=self.run_download(transport,picks=[self.item(),self.item('secondID')])
        self.assertEqual(len(out),1);self.assertEqual(len(self.attempts),1)
        self.assertTrue(e.YT_BLOCK['bot']);self.assertEqual(done,{'fixtureID'})
        self.assertNotIn('secret-url-marker',str(e.DL_ERRORS))
        self.assertIn('restricts',e.DL_ERRORS[-1])

    def test_source_specific_access_denial_does_not_retry_it_or_block_other_sources(self):
        video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            if len(self.attempts)==1:
                return self.result(1,b'ERROR: Private video. Sign in to access')
            self.assertEqual(self.requested(cmd),['*5.0-13.0'])
            self.section(cmd,'secondID',5,13,video)
            return self.result()
        out,done=self.run_download(transport,picks=[self.item(),self.item('secondID')],per_video=1)
        self.assertFalse(e.YT_BLOCK['bot'])
        self.assertEqual(len(self.attempts),2);self.assertEqual(done,{'fixtureID','secondID'})
        self.assertEqual([x['vid'] for _,x in out],['secondID'])

    def test_duplicate_or_invalid_video_ids_cannot_repeat_transport_or_poison_later_sources(self):
        video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            self.section(cmd,'fixtureID',5,13,video)
            return self.result()
        bad=dict(self.item(),id=['unusable'])
        out,done=self.run_download(transport,picks=[bad,self.item(),self.item()],per_video=1)
        self.assertEqual(len(self.attempts),1);self.assertEqual(len(out),1)
        self.assertEqual(done,{'fixtureID'})

    def test_completed_timeout_receipt_is_retained_and_only_missing_sections_retry(self):
        video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            if len(self.attempts)==1:
                self.section(cmd,'fixtureID',5,13,video)
                raise subprocess.TimeoutExpired(cmd,kw['timeout'],stderr=b'fixture timeout')
            self.assertEqual(self.requested(cmd),['*26.0-34.0','*47.0-55.0'])
            self.section(cmd,'fixtureID',26,34,video);self.section(cmd,'fixtureID',47,55,video)
            return self.result()
        out,_=self.run_download(transport)
        self.assertEqual(len(out),3);self.assertEqual(len(self.attempts),2)
        self.assertTrue(any('time limit' in text for text in e.DL_ERRORS))

    def test_remote_receipts_reject_wrong_identity_wrong_interval_external_path_and_muxed_audio(self):
        d=self.dest/'stage';d.mkdir()
        video=self.clip('valid.mp4',8)
        wrong=self.home/'moment_47.0.mp4';shutil.copyfile(video,wrong)
        receipt=d/'receipts.tsv'
        fake=['--print-to-file','fixture',str(receipt)]
        path=self.section(fake,'wrongID',5,13,video)
        self.section(fake,'fixtureID',26,32,video)
        self.section(fake,'fixtureID',47,55,video,external=wrong)
        self.assertEqual(e._remote_receipts(d,'fixtureID',{5.:13.,26.:34.,47.:55.}),{})
        self.section(fake,'fixtureID',5,13,video)
        self.assertEqual(e._remote_receipts(d,'fixtureID',{5.:13.,26.:34.,47.:55.}),{5.:path})
        self.assertEqual(e._remote_clip_duration(path,8),8.)
        mux=self.clip('muxed-silence.mp4',8,audio=True)
        self.assertIsNone(e._remote_clip_duration(mux,8))
        short=self.clip('partial-duration.mp4',2)
        self.assertIsNone(e._remote_clip_duration(short,8))
        broken=self.home/'truncated.mp4';raw=video.read_bytes();broken.write_bytes(raw[:len(raw)//2])
        self.assertIsNone(e._remote_clip_duration(broken,8))

    def test_native_unchanged_clip_has_bound_handle_and_path_and_survives_rename(self):
        # Actual original transport proof and native FFprobe/first-tail decode;
        # no mock stat/identity, including when run on Windows Python 3.12.
        video=self.clip('valid.mp4',8)
        original=e.stat_signature(video)
        with video.open('rb') as handle:opened=e._remote_clip_handle_signature(handle)
        self.assertEqual(opened[:4],original[:4]);self.assertTrue(e._remote_clip_views_match(original,opened))
        proof=e._remote_clip_proof(video,8.)
        self.assertIsNotNone(proof);self.assertEqual(proof[0],8.)
        self.assertEqual(proof[2:],(original,opened))
        committed=e._remote_clip_commit(video,self.dest,'fixtureID',5.,proof)
        self.assertIsNotNone(committed)
        path,digest=committed
        self.assertEqual(digest,hashlib.sha256(Path(path).read_bytes()).hexdigest())
        self.assertEqual(e.stat_signature(Path(path))[:4],original[:4])
        print('Native verified silent footprint: exact identity, size, mtime and digest survived rename;',
              'path/handle ctime differ',original[4]!=opened[4])

    def test_windows_view_matching_only_normalizes_ctime_not_missing_or_different_identity(self):
        path=(11,22,33,44,55);handle=(11,22,33,44,66)
        self.assertTrue(e._remote_clip_views_match(path,handle,windows=True))
        self.assertFalse(e._remote_clip_views_match(path,handle,windows=False))
        self.assertTrue(e._remote_clip_views_match(path,path,windows=False))
        for i in range(4):
            changed=list(handle);changed[i]+=1
            self.assertFalse(e._remote_clip_views_match(path,tuple(changed),windows=True))
            missing=list(path);missing[i]=0
            self.assertFalse(e._remote_clip_views_match(tuple(missing),tuple(missing),windows=True))

    def test_windows_ctime_views_stable_independently_across_hash_decode_and_rename(self):
        video=self.clip('valid.mp4',8);real_view_match=e._remote_clip_views_match;real_handle=e._remote_clip_handle_signature
        def windows_view(p,h):return real_view_match(p,h,windows=True)
        def split_ctime(handle):
            view=real_handle(handle);return view[:4]+(view[4]+12345,)
        with patch.object(e,'_remote_clip_views_match',side_effect=windows_view),patch.object(e,'_remote_clip_handle_signature',side_effect=split_ctime):
            proof=e._remote_clip_proof(video,8.)
            self.assertIsNotNone(proof);self.assertEqual(proof[2][:4],proof[3][:4])
            self.assertNotEqual(proof[2][4],proof[3][4])
            committed=e._remote_clip_commit(video,self.dest,'fixtureID',5.,proof)
            self.assertIsNotNone(committed)
            self.assertEqual(committed[1],hashlib.sha256(Path(committed[0]).read_bytes()).hexdigest())

    def test_changed_handle_ctime_during_decode_even_with_stable_path_and_bytes_is_rejected(self):
        video=self.clip('valid.mp4',8);real_view_match=e._remote_clip_views_match;real_handle=e._remote_clip_handle_signature
        real_duration=e._remote_clip_duration;offset=[12345];before=e.stat_signature(video);sha=hashlib.sha256(video.read_bytes()).hexdigest()
        def split_ctime(handle):
            view=real_handle(handle);return view[:4]+(view[4]+offset[0],)
        def decode(path,span):
            result=real_duration(path,span);self.assertEqual(result,8.);offset[0]+=1;return result
        with patch.object(e,'_remote_clip_views_match',side_effect=lambda p,h:real_view_match(p,h,windows=True)), \
             patch.object(e,'_remote_clip_handle_signature',side_effect=split_ctime),patch.object(e,'_remote_clip_duration',side_effect=decode):
            self.assertIsNone(e._remote_clip_proof(video,8.))
        self.assertEqual(e.stat_signature(video),before);self.assertEqual(hashlib.sha256(video.read_bytes()).hexdigest(),sha)
        self.assertIn('changed during verification',e.DL_ERRORS[-1])

    def test_same_bytes_different_native_identity_and_changed_handle_metadata_before_commit_rejected(self):
        video=self.clip('valid.mp4',8);foreign=self.home/'foreign.mp4';shutil.copyfile(video,foreign)
        prior=self.dest/'prior.mp4';prior.write_bytes(b'preserved existing clip')
        real_view_match=e._remote_clip_views_match;real_handle=e._remote_clip_handle_signature;offset=[12345]
        def split_ctime(handle):
            view=real_handle(handle);return view[:4]+(view[4]+offset[0],)
        with patch.object(e,'_remote_clip_views_match',side_effect=lambda p,h:real_view_match(p,h,windows=True)), \
             patch.object(e,'_remote_clip_handle_signature',side_effect=split_ctime):
            proof=e._remote_clip_proof(video,8.);self.assertIsNotNone(proof)
            self.assertEqual(hashlib.sha256(foreign.read_bytes()).hexdigest(),proof[1]);self.assertFalse(foreign.samefile(video))
            self.assertIsNone(e._remote_clip_commit(foreign,self.dest,'fixtureID',5.,proof))
            offset[0]+=1
            self.assertIsNone(e._remote_clip_commit(video,self.dest,'fixtureID',5.,proof))
        self.assertEqual(list(self.dest.glob('*.mp4')),[prior]);self.assertEqual(prior.read_bytes(),b'preserved existing clip')
        self.assertTrue(video.is_file());self.assertTrue(foreign.is_file())

    def test_changed_bytes_after_actual_decode_do_not_get_verified_receipt(self):
        video=self.clip('valid.mp4',8)
        real_duration=e._remote_clip_duration
        def verify_then_mutate(path,span):
            length=real_duration(path,span);self.assertEqual(length,8.)
            with Path(path).open('ab') as handle:handle.write(b'changed after decode')
            return length
        with patch.object(e,'_remote_clip_duration',side_effect=verify_then_mutate):
            self.assertIsNone(e._remote_clip_proof(video,8.))
        self.assertIn('changed during verification',e.DL_ERRORS[-1])

    def test_changed_bytes_during_commit_reject_only_new_file_not_prior_clip(self):
        video=self.clip('valid.mp4',8);proof=e._remote_clip_proof(video,8.)
        self.assertEqual(proof[1],hashlib.sha256(video.read_bytes()).hexdigest())
        prior=self.dest/'prior.mp4';prior.write_bytes(b'preserved existing clip')
        replace=e.os.replace
        def move_then_mutate(src,dst):
            replace(src,dst)
            with Path(dst).open('ab') as handle:handle.write(b'changed after move')
        with patch.object(e.os,'replace',side_effect=move_then_mutate):
            self.assertIsNone(e._remote_clip_commit(video,self.dest,'fixtureID',5.,proof))
        self.assertIn('changed during admission',e.DL_ERRORS[-1])
        self.assertEqual(list(self.dest.glob('*.mp4')),[prior])
        self.assertEqual(prior.read_bytes(),b'preserved existing clip')

    def test_no_whole_fallback_merely_to_fill_partial_success(self):
        video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            if len(self.attempts)==1:self.section(cmd,'fixtureID',5,13,video)
            return self.result(1,b'fixture partial')
        out,_=self.run_download(transport)
        self.assertEqual(len(out),1);self.assertEqual(len(self.attempts),2)
        self.assertEqual(self.requested(self.attempts[-1][0]),['*26.0-34.0','*47.0-55.0'])

    def test_short_whole_fallback_once_only_after_no_sections_verified(self):
        video=self.clip('whole.mp4',12)
        def transport(cmd,**kw):
            if len(self.attempts)<=2:
                return self.result(1,b'fixture section transport unavailable')
            self.assertEqual(self.requested(cmd),[])
            self.whole(cmd,'fixtureID',video)
            return self.result()
        out,_=self.run_download(transport,picks=[self.item(duration=12)],clip_len=4)
        self.assertEqual(len(self.attempts),3);self.assertEqual(len(out),3)
        self.assertEqual([x['section_delivery'] for _,x in out],['whole_local_cut']*3)
        self.assertEqual([x['section_requested_start'] for _,x in out],[0.,4.,8.2])
        self.assertTrue(all(x['decoded_duration']>=3.5 for _,x in out))
        self.assertTrue(all(e._remote_clip_duration(p,x['section_requested_end']-x['section_requested_start']) for p,x in out))
        self.assertTrue(all(x['sha256']==hashlib.sha256(Path(p).read_bytes()).hexdigest() for p,x in out))
        self.assertEqual(list(self.dest.glob('.footage-*')),[])
        self.assertEqual(len(list(self.dest.glob('*.mp4'))),3)

    def test_cancel_after_first_verified_section_stops_retry_and_keeps_completed_clip(self):
        video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            self.section(cmd,'fixtureID',5,13,video)
            return self.result(1,b'fixture partial')
        def cancel(text=None,**kw):
            if text and 'Only 1/3' in text:e.CANCEL.set()
        with self.assertRaises(e.Cancelled):
            self.run_download(transport,progress=cancel)
        self.assertEqual(len(self.attempts),1)
        retained=list(self.dest.glob('*.mp4'));self.assertEqual(len(retained),1)
        self.assertEqual(retained[0].read_bytes(),video.read_bytes())
        self.assertEqual(list(self.dest.glob('.footage-*')),[])

    def explicit_receipt(self,cmd,url,source,ident="fixtureID",path_override=None):
        receipt=self.receipt_path(cmd);p=receipt.parent/'whole.mp4'
        shutil.copyfile(source,p)
        receipt.write_text('\t'.join(map(json.dumps,[url,ident,str(path_override or p),'Title','Fixture license claim']))+'\n',encoding='utf-8')

    def run_link(self,transport,url='https://example.test/clip',prefix=None,refresh=None):
        def sh(cmd,**kwargs):
            if cmd[0]!='mock-yt-dlp':return self.real_sh(cmd,**kwargs)
            self.attempts.append((cmd,kwargs))
            self.assertIn('--no-playlist',cmd);self.assertIn('--no-simulate',cmd)
            self.assertEqual(cmd[cmd.index('--max-downloads')+1],'1')
            self.assertEqual(cmd[cmd.index('-f')+1],e.REMOTE_VIDEO_FORMAT)
            self.assertNotIn('--cookies-from-browser',cmd)
            self.assertNotIn('--extractor-args',cmd)
            self.assertLessEqual(kwargs['timeout'],900)
            return transport(cmd,**kwargs)
        meta={}
        with patch.object(e,'_ytdlp',side_effect=prefix or (lambda:['mock-yt-dlp','--ignore-config'])), \
             patch.object(e,'setup_ytdlp',side_effect=refresh or AssertionError('unexpected refresh')), \
             patch.object(e,'sh',side_effect=sh):
            path,title=e.download_link(url,self.dest,result_meta=meta)
        return path,title,meta

    def test_explicit_link_rebuilds_no_playlist_and_no_simulate_after_js_refresh(self):
        video=self.clip('valid.mp4',8);stale=self.dest/'link_0.mp4';stale.write_bytes(b'old incomplete artifact')
        refreshed=[];base=['mock-yt-dlp','-m','yt_dlp','--ignore-config','--ignore-errors']
        def prefix():return base+(['--js-runtimes','deno:fixture'] if refreshed else [])
        def refresh(force=False):self.assertTrue(force);refreshed.append(True)
        url='https://example.test/clip'
        def transport(cmd,**kw):
            if len(self.attempts)==1:return self.result(1,b'format is not available')
            self.assertIn('--js-runtimes',cmd);self.explicit_receipt(cmd,url,video)
            return self.result()
        path,title,meta=self.run_link(transport,url,prefix,refresh)
        self.assertEqual(len(self.attempts),2);self.assertEqual(refreshed,[True])
        self.assertNotEqual(Path(path),stale);self.assertEqual(stale.read_bytes(),b'old incomplete artifact')
        self.assertEqual(title,'Title');self.assertEqual(meta['sha256'],hashlib.sha256(Path(path).read_bytes()).hexdigest())
        self.assertEqual(meta['decoded_duration'],8.);self.assertTrue(meta['video_only_verified'])
        self.assertEqual(meta['source_rights'],'unverified')

    def test_explicit_link_blocked_does_not_retry_refresh_or_return_stale(self):
        stale=self.dest/'link_0.mp4';stale.write_bytes(b'prior incomplete artifact')
        def transport(cmd,**kw):return self.result(1,b'ERROR: Sign in to confirm not a bot; secret-url-marker')
        with self.assertRaises(e.UserError) as error:self.run_link(transport)
        self.assertEqual(len(self.attempts),1);self.assertNotIn('secret-url-marker',str(error.exception))
        self.assertEqual(stale.read_bytes(),b'prior incomplete artifact')

    def test_explicit_link_rejects_receipt_for_wrong_url_path_or_muxed_video(self):
        url='https://example.test/clip';video=self.clip('valid.mp4',8);mux=self.clip('muxed-silence.mp4',8,audio=True)
        external=self.home/'whole.mp4';shutil.copyfile(video,external)
        def transport(cmd,**kw):
            if len(self.attempts)==1:
                self.explicit_receipt(cmd,'https://example.test/wrong',video,path_override=external)
            else:
                self.explicit_receipt(cmd,url,mux)
            return self.result()
        with self.assertRaises(e.UserError):self.run_link(transport,url)
        self.assertEqual(len(self.attempts),2);self.assertFalse(list(self.dest.glob('*.mp4')))
        self.assertEqual(external.read_bytes(),video.read_bytes())

    def test_explicit_link_accepts_complete_selected_receipt_even_if_exit_not_zero(self):
        url='https://youtu.be/fixtureID';video=self.clip('valid.mp4',8)
        def transport(cmd,**kw):
            if len(self.attempts)==1:
                self.explicit_receipt(cmd,url,video,ident='wrongID')
                return self.result(1,b'fixture incomplete')
            self.explicit_receipt(cmd,url,video)
            return self.result(1,b'Maximum number of downloads reached')
        path,title,meta=self.run_link(transport,url)
        self.assertEqual(len(self.attempts),2);self.assertEqual(meta['vid'],'fixtureID')
        self.assertEqual(meta['sha256'],hashlib.sha256(Path(path).read_bytes()).hexdigest())
        self.assertEqual(title,'Title')

    def test_explicit_playlist_and_extra_options_are_rejected_before_transport(self):
        with patch.object(e,'_ytdlp',side_effect=AssertionError('unexpected transport bootstrap')):
            with self.assertRaises(e.UserError):e.download_link('https://www.youtube.com/playlist?list=fixture',self.dest)
            with self.assertRaises(e.UserError):e.download_link('https://example.test/clip',self.dest,extra=['--cookies-from-browser','fixture'])
        self.assertEqual(self.attempts,[])

    def test_broll_retry_uses_fresh_section_receipt_and_committed_video_only_digest(self):
        video=self.clip('valid.mp4',5);stale=self.dest/'broll_fixtureID.mp4';stale.write_bytes(b'prior incomplete')
        result=dict(id='fixtureID',title='Symbolic road fixture',duration=60)
        def sh(cmd,**kw):
            if cmd[0]!='mock-yt-dlp':return self.real_sh(cmd,**kw)
            self.attempts.append((cmd,kw));requested=self.requested(cmd)
            self.assertEqual(len(requested),1)
            a,b=map(float,requested[0][1:].split('-'))
            if len(self.attempts)==1:self.section(cmd,'fixtureID',a,b)
            else:self.section(cmd,'fixtureID',a,b,video)
            self.assertEqual(cmd[cmd.index('-f')+1],e.REMOTE_VIDEO_FORMAT)
            return self.result()
        with patch.object(e,'_search',return_value=[result]) as search,patch.object(e,'_ytdlp',return_value=['mock-yt-dlp','--ignore-config']),patch.object(e,'sh',side_effect=sh):
            out=e.gather_broll(self.dest,n=1,clip_len=5,rng=random.Random(9),category='gym')
        search.assert_called_once();self.assertEqual(len(self.attempts),2);self.assertEqual(len(out),1)
        path,meta=out[0];self.assertTrue(meta['broll']);self.assertEqual(meta['vid'],'broll_fixtureID')
        self.assertEqual(meta['sha256'],hashlib.sha256(Path(path).read_bytes()).hexdigest())
        self.assertEqual(meta['decoded_duration'],5.);self.assertEqual(stale.read_bytes(),b'prior incomplete')
        self.assertEqual(list(self.dest.glob('.footage-broll-*')),[])

    def test_broll_service_block_and_cancel_stop_further_queries(self):
        result=dict(id='fixtureID',title='Symbolic fixture',duration=60)
        def sh(cmd,**kw):
            self.attempts.append((cmd,kw));return self.result(1,b'HTTP Error 429: Too many requests')
        with patch.object(e,'_search',return_value=[result]) as search,patch.object(e,'_ytdlp',return_value=['mock-yt-dlp']),patch.object(e,'sh',side_effect=sh):
            self.assertEqual(e.gather_broll(self.dest,n=3,rng=random.Random(1),category='gym'),[])
        self.assertEqual(search.call_count,1);self.assertEqual(len(self.attempts),1);self.assertTrue(e.YT_BLOCK['bot'])
        e.YT_BLOCK['bot']=False
        def cancel(text=None,**kw):e.CANCEL.set()
        with patch.object(e,'_search',side_effect=AssertionError('query after cancel')):
            with self.assertRaises(e.Cancelled):e.gather_broll(self.dest,progress=cancel,n=1,rng=random.Random(1))

    def test_car_broll_remains_disabled_without_search_or_transport(self):
        with patch.object(e,'_search',side_effect=AssertionError('unexpected car B-roll query')):
            self.assertEqual(e.gather_broll(self.dest,n=3,rng=random.Random(1),category='car'),[])

    def test_explicit_link_correct_origin_cannot_admit_external_receipt_path(self):
        url='https://example.test/clip';video=self.clip('valid.mp4',8)
        external=self.home/'whole.mp4';shutil.copyfile(video,external)
        def transport(cmd,**kw):
            self.explicit_receipt(cmd,url,video,path_override=external)
            return self.result()
        with self.assertRaises(e.UserError):self.run_link(transport,url)
        self.assertEqual(len(self.attempts),2)
        self.assertEqual(external.read_bytes(),video.read_bytes())
        self.assertFalse(list(self.dest.glob('*.mp4')))

    def test_explicit_unavailable_format_with_unchanged_local_runtime_not_retried(self):
        refreshes=[]
        def refresh(force=False):refreshes.append(force)
        def transport(cmd,**kw):return self.result(1,b'ERROR: requested format is not available')
        with self.assertRaises(e.UserError):self.run_link(transport,refresh=refresh)
        self.assertEqual(len(self.attempts),1);self.assertEqual(refreshes,[True])

    def test_broll_duplicate_first_result_does_not_discard_next_unused(self):
        video=self.clip('valid.mp4',5)
        a=dict(id='fixtureID',title='Symbolic fixture A',duration=60)
        b=dict(id='secondID',title='Symbolic fixture B',duration=60)
        def sh(cmd,**kw):
            if cmd[0]!='mock-yt-dlp':return self.real_sh(cmd,**kw)
            self.attempts.append((cmd,kw));ident=cmd[-1].split('=')[-1]
            start,end=map(float,self.requested(cmd)[0][1:].split('-'))
            self.section(cmd,ident,start,end,video)
            return self.result()
        with patch.object(e,'_search',side_effect=[[a],[a,b]]),patch.object(e,'_ytdlp',return_value=['mock-yt-dlp','--ignore-config']),patch.object(e,'sh',side_effect=sh):
            out=e.gather_broll(self.dest,n=2,clip_len=5,rng=random.Random(9),category='gym')
        self.assertEqual(len(self.attempts),2)
        self.assertEqual([meta['vid'] for _,meta in out],['broll_fixtureID','broll_secondID'])
        self.assertTrue(all(meta['sha256']==hashlib.sha256(Path(path).read_bytes()).hexdigest() for path,meta in out))

    def test_broll_deadline_keeps_inflight_verified_receipt_but_launches_no_next_query(self):
        video=self.clip('valid.mp4',5);clock=[0.]
        row=dict(id='fixtureID',title='Symbolic fixture',duration=60)
        def native(cmd,**kw):
            if cmd[0]!='mock-yt-dlp':return self.real_sh(cmd,**kw)
            self.attempts.append((cmd,kw));lo,hi=map(float,self.requested(cmd)[0][1:].split('-'))
            self.section(cmd,'fixtureID',lo,hi,video);clock[0]=11.
            return self.result(1,b'fixture completed before next request')
        with patch.object(e.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(e,'_search',return_value=[row]) as search, \
             patch.object(e,'_ytdlp',return_value=['mock-yt-dlp','--ignore-config']),patch.object(e,'sh',side_effect=native):
            out=e.gather_broll(self.dest,n=3,clip_len=5,rng=random.Random(9),category='gym',deadline=10.)
        search.assert_called_once();self.assertEqual(search.call_args.kwargs['deadline'],10.)
        self.assertEqual(len(self.attempts),1);self.assertEqual(len(out),1)
        self.assertEqual(out[0][1]['sha256'],hashlib.sha256(Path(out[0][0]).read_bytes()).hexdigest())

    def test_broll_deadline_expiring_in_discovery_never_starts_native_transfer(self):
        clock=[0.];row=dict(id='fixtureID',title='Symbolic fixture',duration=60)
        def search(*args,**kw):clock[0]=11.;return [row]
        with patch.object(e.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(e,'_search',side_effect=search) as queried, \
             patch.object(e,'sh',side_effect=AssertionError('transfer after discovery consumed ceiling')):
            self.assertEqual(e.gather_broll(self.dest,n=3,rng=random.Random(9),category='gym',deadline=10.),[])
        queried.assert_called_once()

    def test_broll_discovery_does_not_launch_search_after_local_setup_consumes_deadline(self):
        clock=[0.]
        def setup():clock[0]=11.;return ['mock-yt-dlp']
        with patch.object(e.time,'monotonic',side_effect=lambda:clock[0]), \
             patch.object(e,'_ytdlp',side_effect=setup) as prepared, \
             patch.object(e,'sh',side_effect=AssertionError('search after local setup consumed ceiling')):
            self.assertEqual(e.gather_broll(self.dest,n=3,rng=random.Random(9),category='gym',deadline=10.),[])
        prepared.assert_called_once()

    def test_soft_deadline_retains_inflight_partial_receipt_no_later_source_or_retry(self):
        video=self.clip('valid.mp4',8);clock=[0.]
        def transport(cmd,**kw):
            self.section(cmd,'fixtureID',5,13,video)
            clock[0]=11.  # First in-flight transport completes after ceiling.
            return self.result(1,b'fixture incomplete group')
        with patch.object(e.time,'monotonic',side_effect=lambda:clock[0]):
            out,done=self.run_download(transport,picks=[self.item(),self.item('secondID')],deadline=10.)
        self.assertEqual(len(self.attempts),1);self.assertEqual(done,{'fixtureID'})
        self.assertEqual(len(out),1)
        self.assertEqual(out[0][1]['sha256'],hashlib.sha256(Path(out[0][0]).read_bytes()).hexdigest())
        self.assertTrue(any('time ceiling reached' in str(text) for text,_ in self.notes))

    def test_soft_deadline_zero_deliveries_never_starts_whole_source_fallback(self):
        clock=[0.]
        def transport(cmd,**kw):
            self.assertTrue(self.requested(cmd));clock[0]=11.;return self.result(1,b'fixture failure')
        with patch.object(e.time,'monotonic',side_effect=lambda:clock[0]):
            out,done=self.run_download(transport,deadline=10.)
        self.assertEqual(len(self.attempts),1);self.assertEqual(done,{'fixtureID'});self.assertEqual(out,[])
        self.assertIn('time ceiling reached',e.DL_ERRORS[-1])

    def test_soft_deadline_expiring_during_local_downloader_setup_starts_no_remote_request(self):
        clock=[0.]
        def setup():clock[0]=11.;return ['mock-yt-dlp','--ignore-config']
        with patch.object(e.time,'monotonic',side_effect=lambda:clock[0]):
            out,done=self.run_download(lambda *a,**kw:self.fail('remote request after deadline'),deadline=10.,prefix=setup)
        self.assertEqual(self.attempts,[]);self.assertEqual(out,[])
        self.assertIn('time ceiling reached',e.DL_ERRORS[-1])

    def test_already_expired_soft_deadline_does_not_inspect_or_download_candidate(self):
        with patch.object(e.time,'monotonic',return_value=11.),patch.object(e,'yt_meta',side_effect=AssertionError('metadata after ceiling')):
            out,done=self.run_download(lambda *a,**kw:self.fail('remote request after deadline'),deadline=10.,
                                       prefix=lambda:self.fail('downloader setup after deadline'))
        self.assertEqual(out,[]);self.assertEqual(done,set());self.assertEqual(self.attempts,[])
