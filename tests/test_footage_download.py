"""Receipt-driven remote footage transport. Silent local fixtures, never a network request."""
import json
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import editor_ai as e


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

    def run_download(self,transport,picks=None,per_video=3,clip_len=8,progress=None):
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
        with patch.object(e,'_ytdlp',return_value=['mock-yt-dlp','--ignore-config']),patch.object(e,'sh',side_effect=sh):
            out=e._download_moments(picks or [self.item()],self.dest,'Fixture',per_video,clip_len,observe,done)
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
