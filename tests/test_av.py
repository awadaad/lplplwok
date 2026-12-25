"""A known white frame and click exercise the actual FFmpeg encode/decode path."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from studio.timing import anchor


class TimingProbe(unittest.TestCase):
    def test_encoded_marker(self):
        fps = 60
        sample_rate = 48000
        impact = .55
        accent = .5
        speed = np.ones(fps)
        tau, _ = anchor(np.arange(fps)/fps,speed,fps,impact,accent)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frames = np.zeros((fps,64,64),np.uint8)
            frames[np.argmin(abs(tau-impact))] = 255
            audio = np.zeros(sample_rate,'<f4')
            audio[round(accent*sample_rate)] = .8
            audio.tofile(root/'audio.raw')
            subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-s','64x64','-pix_fmt','gray',
                            '-r',str(fps),'-i','-','-f','f32le','-ar',str(sample_rate),'-ac','1',
                            '-i','audio.raw','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',
                            'marker.mp4'],input=frames.tobytes(),cwd=root,check=True)
            def decode(*args):
                return subprocess.check_output(['ffmpeg','-v','error','-i','marker.mp4',*args,'-'],cwd=root)
            video = np.frombuffer(decode('-pix_fmt','gray','-f','rawvideo'),np.uint8).reshape(-1,64,64)
            sound = np.frombuffer(decode('-f','f32le'),'<f4')
            frame = int(video.mean((1,2)).argmax())
            sample = int(abs(sound).argmax())
            print(f'Encoded marker at frame {frame}, audio peak at sample {sample}')
            self.assertEqual(frame,30)
            self.assertLessEqual(abs(sample-24000),1)


class SilenceTests(unittest.TestCase):
    def test_sfx_disabled_preserves_silent_source_without_music(self):
        from unittest.mock import patch
        import editor_ai as editor
        plan=[dict(src=0,t0=0.,s=0.,dur=1.,span=1.,sfx="hit")]
        with patch.dict(editor.AUDIO_EXTRAS,{"sfx":False,"bed":False}), \
             patch.object(editor,"synth_hit",side_effect=AssertionError("unrequested sound effect")):
            for mode in ("montage","talk"):
                mix=editor.build_audio(plan,["silent.mp4"],[dict(has_audio=False)],None,mode,1.,
                                       np.random.default_rng(7))
                self.assertEqual(mix.shape,(editor.SR,2))
                self.assertFalse(np.any(mix))


    def test_selected_original_silent_stream_is_not_a_missing_soundtrack(self):
        # Actual source and result decode; only the picture plan is controlled.
        from unittest.mock import patch,Mock
        from studio import competition
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with_sound=root/'with-silent-track.mp4'; without=root/'without-track.mp4'
            subprocess.run([e.FFMPEG,'-v','error','-nostdin',
                '-f','lavfi','-i','testsrc2=size=128x72:rate=30',
                '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','6',
                '-c:v','libx264','-threads','1','-c:a','aac',str(with_sound)],check=True)
            subprocess.run([e.FFMPEG,'-v','error','-nostdin','-i',str(with_sound),
                            '-an','-c:v','copy',str(without)],check=True)
            self.assertTrue(e.media_info(str(with_sound))['has_audio'])
            self.assertFalse(e.media_info(str(without))['has_audio'])
            def planner(ans,style,length,music,rng,dialogue):
                self.assertIsNone(music)
                return ([e.shot(0,.35,1.5,t0=0.,look='none',no_track=True),
                         e.shot(0,3.2,1.5,t0=1.5,look='none',no_track=True)],[])
            actual_style=e.make_style
            def style(*args,**kw):
                result=actual_style(*args,**kw)
                result.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,
                              grain=0.,vignette=False,glow=0.,end_card=False,loop=True)
                return result
            with patch.multiple(e, W=128,H=72,FPS=30,_ENC='libx264',AI_MODE='off',
                                 set_format=Mock(),CACHE=root,DATA=root,OUT_DIR=root,
                                 face_detector=Mock(return_value=None),person_segmenter=Mock(return_value=None),
                                 person_size=Mock(return_value=None),vision_describe=Mock(return_value=None),
                                 aesthetic_scores=Mock(return_value=None),transcribe=Mock(return_value=([],[],None)),
                                 automatic_music=Mock(side_effect=AssertionError('unexpected soundtrack')),
                                 choose_edit_style=Mock(return_value='fixture'),make_style=Mock(side_effect=style),
                                 plan_montage=Mock(side_effect=planner),review_edit=Mock(return_value={}),
                                 enforce_identity=Mock(),WATERMARK=''), \
                 patch.dict(e.AI,{'ok':False}), patch.dict(e.AUDIO_EXTRAS), \
                 patch.dict(os.environ,EDITOR_SCENES='off',EDITOR_RIFE='off',EDITOR_REPAIR='1'), \
                 patch.object(e.director,'repair_targets',return_value=[]):
                results=[]
                for i,path in enumerate((without,with_sound)):
                    result=e.render_candidate([str(path)],dict(ai=False,original=True,automusic=False,
                        inspire=False,mode='montage',length=3.,pace='normal',sfx=False,
                        captions=False,preview=False),None,root/f'work{i}',out_path=root/f'out{i}.mp4')
                    metrics=competition.inspect_render(result)
                    self.assertTrue(metrics['silent'])
                    self.assertEqual(metrics['frames'],90)
                    results.append((result,metrics))
                before,after=results
                self.assertTrue(before[0]['intentional_silence'])
                self.assertTrue(after[0]['intentional_silence'],
                    f"Decoded silent source was penalized: ranks {competition.rank(before[1])} vs {competition.rank(after[1])}")
                self.assertEqual(competition.rank(before[1]),competition.rank(after[1]))
                self.assertEqual(before[1]['audio_hash'],after[1]['audio_hash'])
                proof=after[1]['source_audio_proof']
                self.assertIs(proof['verified'],True)
                self.assertIs(proof['has_signal'],False)  # real input is silent
                self.assertEqual(proof['windows'],2)
                revised,checked=after[0]['_revise'](1)
                self.assertEqual(checked['source_audio_proof'],proof)
                decoded=competition.inspect_render(dict(after[0],path=str(revised),qc=checked,
                    _source_audio_proof=checked['source_audio_proof']))
                self.assertEqual(decoded['audio_hash'],after[1]['audio_hash'])
                self.assertEqual(decoded['source_audio_proof'],proof)
                # Silent output alone is not authorization. These controls
                # still render only zero PCM, and no effect or music model.
                for label,options in (
                        ('talk',dict(mode='talk')),('sfx',dict(sfx=True)),
                        ('automatic soundtrack',dict(original=False,automusic=True))):
                    with self.subTest(label=label), \
                         patch.object(e,'automatic_music',return_value=(None,None)), \
                         patch.object(e,'synth_hit',side_effect=AssertionError('unexpected effect')), \
                         patch.object(e,'synth_whoosh',side_effect=AssertionError('unexpected effect')):
                        opts=dict(ai=False,original=True,automusic=False,inspire=False,mode='montage',
                                  length=3.,pace='normal',sfx=False,captions=False,preview=False)
                        opts.update(options)
                        other=e.render_candidate([str(with_sound)],opts,None,
                            root/f'control{label}',out_path=root/f'control{label}.mp4')
                        metrics=competition.inspect_render(other)
                        self.assertTrue(metrics['silent'])
                        self.assertFalse(other['intentional_silence'])
                        self.assertEqual(competition.rank(metrics)[0],1)
                        self.assertIsNone(metrics['source_audio_proof'])
                        if label=='automatic soundtrack':
                            self.assertIsNotNone(competition.required_soundtrack_issue(metrics))
                # Actual original-ramp render, with a fractional prior cut:
                # inspect the very source-time requests used by the writer
                # and the positions passed into the silent audio interpolation.
                ramp_duration=1.8
                def ramp_plan(*args):
                    return ([e.shot(0,.1,.37,t0=0.,look='none',no_track=True),
                             e.shot(0,1.3,ramp_duration,t0=.37,look='none',no_track=True,
                                    ramp=True,ramp_peak=.45,span=ramp_duration*e.ramp_avg(.45)),
                             e.shot(0,4.2,.83,t0=2.17,look='none',no_track=True)],[])
                traces=[];positions=[]
                Reader=e.ShotReader
                class ClockReader(Reader):
                    def get(self,tau,*args,**kw):
                        traces.append(float(tau))
                        return super().get(tau,*args,**kw)
                real_positions=e._original_ramp_sample_positions
                def capture(*args):
                    sampled=real_positions(*args)
                    positions.append(sampled.copy())
                    return sampled
                with patch.object(e,'plan_montage',side_effect=ramp_plan), \
                     patch.object(e,'ShotReader',ClockReader), \
                     patch.object(e,'_original_ramp_sample_positions',side_effect=capture):
                    ramp_result=e.render_candidate([str(with_sound)],dict(ai=False,original=True,
                        automusic=False,inspire=False,mode='montage',length=3.,pace='normal',
                        sfx=False,captions=False,preview=False),None,root/'ramp-work',out_path=root/'ramp.mp4')
                ramp_metrics=competition.inspect_render(ramp_result)
                self.assertEqual(len(traces),90)
                self.assertEqual(ramp_metrics['frames'],90)
                self.assertTrue(ramp_metrics['silent'])
                self.assertTrue(ramp_result['intentional_silence'])
                self.assertEqual(len(positions),1)
                self.assertEqual(len(positions[0]),round(ramp_duration*e.SR))
                import wave
                with wave.open(str(root/'ramp-work'/'audio.wav'),'rb') as wav:
                    self.assertEqual(wav.getnframes(),3*e.SR)
                    self.assertFalse(any(wav.readframes(3*e.SR)))
                start=11;count=54;offset=round(.37*e.SR)
                indices=np.round((start+np.arange(count))*e.SR/30).astype(int)-offset
                valid=(indices>=0)&(indices<len(positions[0]))
                np.testing.assert_allclose(positions[0][indices[valid]]/e.SR,
                                           np.asarray(traces[start:start+count])[valid],atol=2/e.SR)
                self.assertEqual(ramp_metrics['source_audio_proof']['windows'],3)
                ramp_revision,ramp_check=ramp_result['_revise'](1)
                newly=competition.inspect_render(dict(ramp_result,path=str(ramp_revision),qc=ramp_check,
                    _source_audio_proof=ramp_check['source_audio_proof']))
                self.assertEqual(newly['source_audio_proof'],ramp_metrics['source_audio_proof'])
                self.assertEqual(newly['audio_hash'],ramp_metrics['audio_hash'])
                # Same bytes at a changed source identity are not implicitly
                # authorized by a previous receipt; revalidation must fail.
                times=with_sound.stat()
                os.utime(with_sound,ns=(times.st_atime_ns,times.st_mtime_ns+2_000_000_000))
                with self.assertRaisesRegex(ValueError,'Source audio identity'):
                    after[0]['_revise'](1)

    def test_source_audio_attestation_binds_selected_windows_and_admitted_identity(self):
        import editor_ai as e
        from unittest.mock import patch
        import hashlib
        sr=e.SR
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/'source';b=Path(td)/'copy'
            a.write_bytes(b'fixture metadata');b.write_bytes(a.read_bytes())
            memo=e.AnalysisMemo(max_bytes=0)
            admitted={0:memo.source(a),1:memo.source(b)}
            srcs=[str(a),str(b)]
            infos=[dict(has_audio=True),dict(has_audio=True)]
            p=dict(src=0,s=2.,span=1.,t0=0.,dur=1.)
            data=np.zeros((sr,2),np.float32)
            def decode(*args,decode_status):
                decode_status['ok']=True
                return data
            receipts={}
            with patch.object(e,'load_audio',side_effect=decode), \
                 patch.dict(e.AUDIO_EXTRAS,{'sfx':False,'bed':False}):
                mix=e.build_audio([p],srcs,infos,None,'montage',1.,
                                  np.random.default_rng(1),source_audio_receipts=receipts)
            self.assertFalse(np.any(mix))
            key=e._source_window_key(p)
            self.assertEqual(receipts[key],(sr,hashlib.sha256(data.tobytes()).hexdigest(),False))
            proof=e._source_audio_attestation([p],srcs,infos,admitted,receipts)
            self.assertTrue(proof['verified'])
            self.assertFalse(proof['has_signal'])
            for change in (dict(src=1),dict(s=2.1),dict(span=.9),dict(t0=.1),dict(dur=.9)):
                self.assertIsNone(e._source_audio_attestation([dict(p,**change)],srcs,infos,admitted,receipts))
            self.assertIsNone(e._source_audio_attestation([p],[str(b),str(a)],infos,admitted,receipts))
            for bad in ((sr-1,'a'*64,False),(sr,'bad',False),(sr,'a'*64,None)):
                self.assertIsNone(e._source_audio_attestation([p],srcs,infos,admitted,{key:bad}))
            self.assertIsNone(e._source_audio_attestation([p],srcs,infos,admitted,{}))
            # The digest binds a receipt even at the exact same interval.
            # These alternate digests/signal flags are numeric/mock evidence.
            other=e._source_audio_attestation([p],srcs,infos,admitted,{key:(sr,'b'*64,True)})
            self.assertTrue(other['has_signal'])
            self.assertNotEqual(proof['sha256'],other['sha256'])
            a.write_bytes(b'changed source identity')
            self.assertIsNone(e._source_audio_attestation([p],srcs,infos,admitted,receipts))

    def test_selected_source_silence_requires_complete_success_and_exact_window(self):
        import editor_ai as e
        from unittest.mock import patch
        sr=e.SR
        self.assertTrue(e._silent_source_measurement(True,sr,sr,0.))
        for ok,n,want,peak in ((False,sr,sr,0.),(True,sr-1,sr,0.),
                                 (True,sr,0,0.),(True,sr,sr,1e-5),
                                 (True,sr,sr,.1),(True,sr,sr,float('nan')),
                                 (True,sr,sr,float('inf'))):
            self.assertFalse(e._silent_source_measurement(ok,n,want,peak))
        p=dict(src=0,s=2.,span=1.,t0=0.,dur=1.)
        infos=[{'has_audio':True},{'has_audio':True},{'has_audio':False}]
        for ok,length,expected in ((True,sr,True),(False,sr,False),(True,sr-1,False)):
            with self.subTest(ok=ok,length=length):
                def decoder(*args,decode_status):
                    decode_status['ok']=ok
                    return np.zeros((length,2),np.float32)
                proof=set()
                with patch.object(e,'load_audio',side_effect=decoder), \
                     patch.dict(e.AUDIO_EXTRAS,{'sfx':False,'bed':False}):
                    mix=e.build_audio([p],['silent']*3,infos,None,'montage',1.,
                                      np.random.default_rng(1),source_silence=proof)
                self.assertFalse(np.any(mix))
                self.assertEqual(e._selected_source_silence([p],infos,proof),expected)
                # Same output silence cannot certify a changed source, start,
                # interval, or placement, even after a successful decode.
                for change in (dict(src=1),dict(s=2.1),dict(span=.9),dict(t0=.1),dict(dur=.9)):
                    self.assertFalse(e._selected_source_silence([dict(p,**change)],infos,proof))
                self.assertTrue(e._selected_source_silence([dict(p,src=2)],infos,proof))
        # A decoder error is evidence of neither silence nor absent audio.
        for code,stderr,ok in ((0,b'',True),(1,b'',False),(0,b'decode error',False)):
            status={}
            with patch.object(e,'sh',return_value=subprocess.CompletedProcess([],code,
                    stdout=np.zeros((sr,2),np.float32).tobytes(),stderr=stderr)):
                decoded=e.load_audio('silent',sr,2,decode_status=status)
            self.assertEqual(status['ok'],ok)
            self.assertFalse(np.any(decoded))


    def test_original_ramp_audio_uses_picture_source_clock(self):
        # Numeric source-read positions, not a waveform or generated sound.
        import editor_ai as e
        from unittest.mock import patch
        for fps in (30,60):
            with self.subTest(fps=fps),patch.object(e,'FPS',fps):
                d=1.8;span=d*e.ramp_avg(.45);n=round(d*fps)
                p=e.shot(0,3.,d,t0=.37,ramp=True,ramp_peak=.45,span=span)
                info=dict(has_audio=True,duration=15.,fps=60.)
                start_frame=round(p['t0']*fps)
                out=round(d*e.SR);offset=round(p['t0']*e.SR)
                tau,vel=e.time_map(p,n)
                obs=np.round((start_frame+np.arange(n))*e.SR/fps).astype(int)-offset
                valid=(obs>=0)&(obs<out)
                old=(round(span*e.SR)-1)*obs[valid]/(out-1)/e.SR
                self.assertGreater(float(np.max(abs(old-tau[valid]))),.45)
                positions=e._original_ramp_sample_positions(p,info,out,offset,start_frame,n)
                self.assertEqual(len(positions),out)
                np.testing.assert_allclose(positions[obs[valid]]/e.SR,tau[valid],atol=2/e.SR)
                self.assertTrue(np.all(np.diff(positions)>=0))
                self.assertGreaterEqual(positions.min(),0.)
                self.assertLessEqual(positions.max(),round(span*e.SR)-1)
                # Same original-source clock also enforces a short source's
                # renderer bounds without stretching a different interval.
                close=dict(info,duration=4.)
                limited,_,endpoint=e._original_ramp_time_map(p,n,close)
                limited_positions=e._original_ramp_sample_positions(p,close,out,offset,start_frame,n)
                self.assertLess(limited[-1],1.)
                self.assertLessEqual(endpoint,1.)
                np.testing.assert_allclose(limited_positions[obs[valid]]/e.SR,limited[valid],atol=2/e.SR)

    def test_original_ramp_preserves_dialogue_talk_and_explicit_audio_paths(self):
        import editor_ai as e
        from unittest.mock import patch
        d=1.2;span=d*e.ramp_avg(.45)
        for label,mode,changes,music in (
                ('original','montage',{},None),
                ('talk','talk',{},None),
                ('dialogue','montage',dict(dialogue=True),None),
                ('classified speech','montage',{},None),
                ('mixed speech','montage',{},None),
                ('card','montage',dict(card=True),None),
                ('pulse','montage',dict(pulse=True,beats=[.4]),None),
                ('rewind','montage',dict(hits=[(.4,'rewind',1,None)]),None),
                ('explicit soundtrack','montage',dict(dialogue=True),
                 dict(start=0.,audio=np.zeros((round(d*e.SR),2),np.float32)))):
            p=e.shot(0,1.,d,t0=0.,ramp=True,span=span,**changes)
            info=dict(has_audio=True,duration=15.,fps=60.)
            if label=='classified speech':info['audio_kind']=dict(kind='speech')
            if label=='mixed speech':info['audio_kind']=dict(kind='mixed',parts={'speech':.4})
            with self.subTest(label=label), \
                 patch.dict(e.AUDIO_EXTRAS,{'sfx':False,'bed':False}), \
                 patch.object(e,'load_audio',return_value=np.zeros((round(span*e.SR),2),np.float32)), \
                 patch.object(e,'_resample_original_ramp',wraps=e._resample_original_ramp) as warp:
                mix=e.build_audio([p],['silent'],[info],music,mode,d,np.random.default_rng(7))
            self.assertEqual(mix.shape,(round(d*e.SR),2))
            self.assertFalse(np.any(mix))
            self.assertEqual(warp.call_count,int(label=='original'))
            self.assertEqual('_source_ramp_clock' in p,label=='original')



    def test_postmix_source_repair_transactionally_remixes_new_source_audio(self):
        # Both recordings are actual AAC silence. A different picture window
        # may be repaired only after fresh selected-window input decoding
        # and a new independently verified audio+video master.
        from unittest.mock import patch,Mock
        from studio import competition
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            sources=[];plain=[]
            for name,visual in (('static','color=c=gray:size=128x72:rate=30'),
                                ('moving','testsrc2=size=128x72:rate=30')):
                path=root/f'{name}-audio.mp4';silent=root/f'{name}-visual.mp4'
                subprocess.run([e.FFMPEG,'-v','error','-nostdin','-f','lavfi','-i',visual,
                    '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','6',
                    '-c:v','libx264','-threads','1','-c:a','aac',str(path)],check=True)
                subprocess.run([e.FFMPEG,'-v','error','-nostdin','-i',str(path),'-an','-c:v','copy',
                               str(silent)],check=True)
                sources.append(str(path));plain.append(str(silent))
            actual_style=e.make_style
            def style(*args,**kw):
                result=actual_style(*args,**kw)
                result.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,
                              grain=0.,vignette=False,glow=0.,end_card=False,loop=True)
                return result
            def planner(*args):
                return ([e.shot(0,.35,1.47,t0=0.,look='none',no_track=True),
                         e.shot(1,3.2,1.53,t0=1.47,look='none',no_track=True)],[])
            def replacement(p,*args,**kw):
                if p['src']!=0:return False
                p.update(src=0,s=2.1) if label=='visual QC not improved' else p.update(src=1,s=.2)
                return True
            with patch.multiple(e,W=128,H=72,FPS=30,_ENC='libx264',AI_MODE='off',
                         set_format=Mock(),CACHE=root,DATA=root,OUT_DIR=root,
                         face_detector=Mock(return_value=None),person_segmenter=Mock(return_value=None),
                         person_size=Mock(return_value=None),vision_describe=Mock(return_value=None),
                         aesthetic_scores=Mock(return_value=None),transcribe=Mock(return_value=([],[],None)),
                         automatic_music=Mock(side_effect=AssertionError('unexpected soundtrack')),
                         choose_edit_style=Mock(return_value='fixture'),
                         make_style=Mock(side_effect=style),plan_montage=Mock(side_effect=planner),
                         review_edit=Mock(return_value={}),enforce_identity=Mock(),WATERMARK=''), \
                 patch.dict(e.AI,{'ok':False}),patch.dict(e.AUDIO_EXTRAS), \
                 patch.dict(os.environ,EDITOR_SCENES='off',EDITOR_RIFE='off',EDITOR_REPAIR='1'), \
                 patch.object(e.director,'trim_static_tail',return_value=None):
                original_decodes=None
                real_load=e.load_audio
                real_decode=e._source_remix_decode
                real_replace=os.replace
                for label,paths in (('short decode',sources),('decoded mismatch',sources),
                                    ('visual QC not improved',sources),('commit failure',sources),
                                    ('verified remix',sources),('no stream',plain)):
                    def load(*a,**kw):
                        result=real_load(*a,**kw)
                        if (label=='short decode' and kw.get('decode_status') is not None
                                and a[0]==paths[1] and abs(a[3]-.2)<1e-6):
                            return result[:round(1.47*e.SR)-1]
                        return result
                    def decode_master(path):
                        facts=real_decode(path)
                        if label=='decoded mismatch' and Path(path).name=='render.mp4':
                            facts=dict(facts,samples=facts['samples']-1)
                        return facts
                    def promote(src,dst,*a,**kw):
                        if label=='commit failure' and Path(src).name=='proposed_source_remix.wav':
                            raise OSError('controlled commit failure')
                        return real_replace(src,dst,*a,**kw)
                    with self.subTest(label=label), \
                         patch.object(e,'load_audio',side_effect=load) as decode, \
                         patch.object(e,'replace_moment',side_effect=replacement) as replace, \
                         patch.object(e,'_source_remix_decode',side_effect=decode_master), \
                         patch.object(e.os,'replace',side_effect=promote):
                        work=root/f'work-{label}'
                        result=e.render_candidate(paths,dict(ai=False,original=True,automusic=False,
                            inspire=False,mode='montage',length=3.,pace='normal',sfx=False,
                            captions=False,preview=False),None,work,out_path=root/f'out-{label}.mp4')
                        self.assertTrue(replace.called)
                        metrics=competition.inspect_render(result)
                        self.assertTrue(metrics['silent'])
                        self.assertEqual(metrics['frames'],90)
                        self.assertTrue(result['intentional_silence'])
                        self.assertTrue(metrics['source_audio_proof']['verified'])
                        self.assertFalse((work/'proposed_source_remix.wav').exists())
                        import wave
                        with wave.open(str(work/'audio.wav'),'rb') as wav:
                            self.assertEqual(wav.getnframes(),3*e.SR)
                            self.assertFalse(any(wav.readframes(3*e.SR)))
                        reads=[(call.args[0],call.args[3]) for call in decode.call_args_list
                               if call.kwargs.get('decode_status') is not None]
                        if label=='verified remix':
                            self.assertEqual(reads,[(paths[0],.35),(paths[1],3.2),(paths[1],.2),(paths[1],3.2)])
                            self.assertEqual(result['timeline'][0]['src'],1)
                            self.assertAlmostEqual(result['timeline'][0]['s'],.2)
                            self.assertNotIn(0,result['qc']['frozen'])
                            repair=next(r for r in result['shot_repairs'] if r['accepted'])
                            evidence=repair['source_remix']
                            self.assertNotEqual(evidence['before']['sha256'],evidence['after']['sha256'])
                            self.assertEqual(evidence['after'],metrics['source_audio_proof'])
                            self.assertEqual(evidence['decoded']['audio_hash'],metrics['audio_hash'])
                            print("Verified source remix:",evidence['decoded']['frames'],"frames,",
                                  evidence['decoded']['samples'],"decoded stereo samples; fresh source receipts and no freeze")
                            revised,checked=result['_revise'](1)
                            self.assertEqual(checked['source_audio_proof'],metrics['source_audio_proof'])
                            again=competition.inspect_render(dict(result,path=str(revised),qc=checked,
                                _source_audio_proof=checked['source_audio_proof']))
                            self.assertEqual(again['audio_hash'],metrics['audio_hash'])
                        elif label=='no stream':
                            self.assertEqual(reads,[])
                            self.assertEqual(result['timeline'][0]['src'],1)
                            self.assertAlmostEqual(result['timeline'][0]['s'],.2)
                            self.assertNotIn(0,result['qc']['frozen'])
                            self.assertTrue(any(r['accepted'] for r in result['shot_repairs']))
                        else:
                            self.assertEqual(reads[:2],[(paths[0],.35),(paths[1],3.2)])
                            self.assertIn((paths[0],2.1) if label=='visual QC not improved' else (paths[1],.2),reads)
                            self.assertEqual(result['timeline'][0]['src'],0)
                            self.assertAlmostEqual(result['timeline'][0]['s'],.35)
                            self.assertIn(0,result['qc']['frozen'])
                            self.assertTrue(all(not r['accepted'] for r in result['shot_repairs']))
                            self.assertTrue(any(('complete verified windows' if label=='short decode' else
                                'decoded replacement' if label=='decoded mismatch' else
                                'measured defects not improved' if label=='visual QC not improved' else
                                'could not commit') in r['reason'] for r in result['shot_repairs']))
                            decoded_pair=(competition.decode_video(result['path']),competition.decode_audio(result['path']))
                            if original_decodes is None:original_decodes=decoded_pair
                            else:self.assertEqual(decoded_pair,original_decodes)


    def test_postmix_repair_source_dependency_matches_mixer_policy(self):
        import editor_ai as e
        old=e.shot(0,.35,1.5,t0=0.)
        new=dict(old,src=1,s=.2)
        none=dict(has_audio=False)
        crowd=dict(has_audio=True,audio_kind=dict(kind='crowd'))
        mixed=dict(has_audio=True,audio_kind=dict(kind='mixed',parts={'crowd':.3,'ambience':.3,'speech':.2}))
        speech=dict(has_audio=True,audio_kind=dict(kind='speech'))
        # Original sound in either window cannot be changed after mixing,
        # regardless of classifier or whether the existing mix decodes silent.
        for infos in ([crowd,none],[none,crowd],[crowd,mixed],[speech,speech]):
            self.assertFalse(e._prepared_source_audio_preserved([old],[new],infos,None,'montage',False))
        self.assertTrue(e._prepared_source_audio_preserved([old],[new],[none,none],None,'montage',False))
        self.assertTrue(e._prepared_source_audio_preserved([old],[dict(old,zoom='push')],[crowd,mixed],None,'montage',True))
        self.assertFalse(e._prepared_source_audio_preserved([old],[dict(old,t0=.1)],[crowd,none],None,'montage',False))
        # Independent soundtrack alone follows the edit clock, not a source
        # image. An opted-in original crowd/ambience bed does depend on it.
        music=dict(from_source=False)
        self.assertTrue(e._prepared_source_audio_preserved([old],[new],[crowd,mixed],music,'montage',False))
        for infos in ([crowd,none],[none,mixed],[mixed,crowd]):
            self.assertFalse(e._prepared_source_audio_preserved([old],[new],infos,music,'montage',True))
        self.assertTrue(e._prepared_source_audio_preserved([old],[new],[speech,speech],music,'montage',True))
        self.assertTrue(e._prepared_source_audio_preserved([old],[new],[crowd,mixed],dict(from_source=True),'montage',True))
        # Spoken-line captions are tied to the exact source even if the
        # source declares no audio stream. Talk's outer repair gate stays.
        self.assertFalse(e._prepared_source_audio_preserved([dict(old,dialogue=True)],
            [dict(new,dialogue=True)],[none,none],music,'montage',False))
        self.assertFalse(e._prepared_source_audio_preserved([old],[new],[none,none],None,'talk',False))



    def test_source_remix_numeric_validation_and_shared_linear_clock(self):
        import editor_ai as e
        from unittest.mock import patch
        proof=dict(verified=True,has_signal=False)
        old=dict(frames=90,samples=144384,silent=True,over_full_scale=0)
        self.assertTrue(e._source_remix_output_safe(old,dict(old),proof,dict(proof),90,144000,{}))
        for change in (dict(frames=89),dict(samples=144383),dict(silent=False),dict(over_full_scale=1)):
            self.assertFalse(e._source_remix_output_safe(old,dict(old,**change),proof,proof,90,144000,{}))
        for other in (None,dict(proof,has_signal=True),dict(proof,verified=False)):
            self.assertFalse(e._source_remix_output_safe(old,old,proof,other,90,144000,{}))
        self.assertFalse(e._source_remix_output_safe(old,old,proof,proof,90,144000,dict(tp=-.1)))
        # Numeric signal state only: no non-silent PCM used.
        signal=dict(verified=True,has_signal=True)
        measured=dict(old,silent=False)
        self.assertTrue(e._source_remix_output_safe(measured,measured,signal,signal,90,144000,dict(tp=-2.)))
        self.assertFalse(e._source_remix_output_safe(measured,old,signal,signal,90,144000,{}))
        self.assertFalse(e._source_remix_output_safe(measured,measured,signal,signal,90,144000,{}))
        self.assertFalse(e._source_remix_output_safe(old,old,proof,proof,90,144000,
                                                      dict(notes=['audio check failed: fixture'])))
        self.assertFalse(e._source_remix_output_safe(old,old,proof,proof,90,144000,
                                                      dict(notes=['audio dropout 1.0-1.4s']),prior_qc={}))
        self.assertTrue(e._source_remix_output_safe(old,old,proof,proof,90,144000,
            dict(notes=['audio dropout 1.0-1.4s']),prior_qc=dict(notes=['audio dropout 1.0-1.4s'])))
        with patch.object(e,'FPS',30):
            plan=[e.shot(0,.1,.37,t0=0.),e.shot(0,2.,1.63,t0=.37)]
            info=dict(has_audio=True,duration=15.,fps=60.)
            self.assertTrue(e._source_remix_clock_supported(plan,[info],2.))
            for change in (dict(dialogue=True),dict(card=True),dict(pulse=True),
                           dict(hits=[(.4,'rewind',1,None)]),dict(t0=.4),dict(span=.5)):
                self.assertFalse(e._source_remix_clock_supported([plan[0],dict(plan[1],**change)],[info],2.))
            self.assertFalse(e._source_remix_clock_supported(plan,[dict(info,audio_kind=dict(kind='speech'))],2.))
            self.assertFalse(e._source_remix_clock_supported([e.shot(0,.1,1/30,t0=0.)],[info],1/30))
            self.assertFalse(e._source_remix_clock_supported([e.shot(0,.1,.001,t0=0.)],[info],.001))
            seen=[]
            real=e._original_ramp_sample_positions
            def track(*args):
                out=real(*args);seen.append(out);return out
            with patch.object(e,'load_audio',side_effect=lambda *a,**kw:np.zeros(
                    (round(a[4]*e.SR),2),np.float32)),patch.dict(e.AUDIO_EXTRAS,{'sfx':False,'bed':False}), \
                 patch.object(e,'_original_ramp_sample_positions',side_effect=track):
                mix=e.build_audio(plan,['silent'],[info],None,'montage',2.,np.random.default_rng(7),source_exact_clock=True)
            self.assertEqual(mix.shape,(2*e.SR,2))
            self.assertFalse(np.any(mix))
            self.assertEqual(len(seen),2)
            start,n=plan[1]['_source_linear_clock']
            frames=np.arange(n)
            indices=np.round((start+frames)*e.SR/30).astype(int)-round(.37*e.SR)
            valid=(indices>=0)&(indices<len(seen[1]))
            tau,_=e.time_map(plan[1],n)
            np.testing.assert_allclose(seen[1][indices[valid]]/e.SR,tau[valid],atol=2/e.SR)



class SourceClockTests(unittest.TestCase):
    def test_round_absolute_beat_once(self):
        from studio.timing import align
        plan = [dict(dur=.49), dict(s=3,src=0,span=1,dur=1,t0=.49,ramp=True)]
        align(plan,['clip'],[dict(duration=5)],dict(beats=[1.01],strength=[1.]),30,
              lambda *args,**kw:[(3.5,1)])
        self.assertEqual(plan[1]['_anchor'], (.5,.5))
        align(plan,[],[],None,30,None)
        self.assertNotIn('_pairs',plan[1])
        self.assertNotIn('_anchor',plan[1])

    def test_alternate_hit_under_speed_limits(self):
        from studio.timing import choose_anchor
        for fps in (24,30,60,120):
            tau = np.arange(fps)/fps
            speed = np.ones(fps)
            impossible = (.95,.5,1.)
            self.assertIsNone(choose_anchor(tau,speed,fps,[impossible]))
            _, pair, (mapped, v) = choose_anchor(tau,speed,fps,[impossible,(.54,.5,.7)])
            self.assertEqual(pair,(.54,.5))
            self.assertAlmostEqual(mapped[fps//2],.54)
            np.testing.assert_array_equal(mapped[[0,-1]],tau[[0,-1]])
            self.assertTrue(np.all((v>=.55)&(v<=1.65)))

    def test_camera_follows_source_during_hold_and_rewind(self):
        from studio.timing import tracked_centers
        path = [(0,.25),(1,.75)]
        times = [0,.5,.5,.25,1]
        np.testing.assert_allclose(tracked_centers(path,times), [.25,.5,.5,.375,.75])

    def test_ease_in_source_time(self):
        speed = np.ones(60)
        speed[20:40] = .15
        tau = np.r_[0,np.cumsum(speed[:-1])/60]
        event = tau[30]+.05
        mapped,v = anchor(tau,speed,60,event,.5)
        self.assertAlmostEqual(mapped[30],event)
        self.assertTrue(np.all((v>=.55*speed)&(v<=1.65*speed)))


class SoundtrackEvidenceTests(unittest.TestCase):
    @staticmethod
    def select(m, **shot):
        from studio.timing import align
        p=dict(s=0.,src=0,span=1.,dur=1.,t0=0.,ramp=True)
        p.update(shot)
        calls=[]
        def detect(*a, **k):
            calls.append(1)
            return [(.52, 1.)]
        align([p],['fixture'],[dict(duration=1.)],m,30,detect)
        return p,calls

    def test_trimmed_nonzero_window_picks_the_measured_action_accent(self):
        from studio.timing import choose_anchor
        m=dict(start=12.,beats=[.4,.6],strength=[.01,.9,.4],
               beats_abs=[.1,12.4,12.6,13.],strength_abs=[1.,.01,.9,.4])
        p,_=self.select(m)
        self.assertEqual(p['_anchor'],(.52,.6))
        best=choose_anchor(np.arange(30)/30,np.ones(30),30,p['_pairs'])
        self.assertIsNotNone(best)
        np.testing.assert_allclose(best[2][0][[0,18,29]], [0,.52,29/30])

    def test_incomplete_or_disagreeing_clocks_do_not_fabricate_an_accent(self):
        for m in (dict(beats=[.4,.6]),dict(beats=[.4,.6],strength=[.9]),
                  dict(start=8,beats=[.4,.6],strength=[1,1],beats_abs=[7.4,7.6],strength_abs=[1,1]),
                  dict(start=8,beats=[.4],beats_abs=[8.6,8.4],strength_abs=[1,1]),
                  dict(beats=[.4],strength=[1],start=float('nan'))):
            with self.subTest(m=m):
                p,calls=self.select(m)
                self.assertEqual((p['anchor_status'],calls),('no measured audio accent',[]))
                self.assertNotIn('_anchor',p)

    def test_barely_measurable_grid_or_silent_excerpt_cannot_force_a_ramp(self):
        for m in (dict(beats=[.4,.6],strength=[0,.01],phrases=[.4],drop=.6),
                  dict(beats=[.4,.6],strength=[float('nan'),float('inf')],drop=.6),
                  dict(start=1.,beats=[.4,.6],strength=[1.,1.],rms=[-8,-10,-99,-100],drop=.6)):
            with self.subTest(m=m):
                p,calls=self.select(m)
                self.assertEqual((p['anchor_status'],calls),('no measured audio accent',[]))

    def test_phrases_and_drop_only_break_ties_on_supported_frames(self):
        base=dict(beats=[.4,.6],strength=[.86,.8])
        for structure in ({'drop':.6},{'phrases':[.6]}):
            p,_=self.select(dict(base,**structure))
            self.assertEqual(p['_anchor'],(.52,.6))
        p,_=self.select(dict(base,drop=.55))   # unaligned structural label
        self.assertEqual(p['_anchor'],(.52,.4))
        p,_=self.select(dict(base,strength=[.86,.01],drop=.6))
        self.assertEqual(p['_anchor'],(.52,.4))

    def test_dialogue_cards_and_deliberate_motion_hold_keep_their_clock(self):
        for special in (dict(dialogue=True),dict(card=True),dict(hits=[(.4,'stutter')]),
                        dict(hits=[(.4,'rewind')]),dict(ramp=False)):
            p,calls=self.select(dict(beats=[.4],strength=[1.],drop=.4),**special)
            self.assertEqual(calls,[])
            self.assertNotIn('_anchor',p)


class OffGridActionAccentTests(unittest.TestCase):
    """Numeric measured source-event and song-clock controls; no media/audio."""

    def baseline(self, target=.75, grid=.12, percussion=True):
        fps=60;offset=10.125;source=5.;beats=np.asarray([.5,1.,1.5])
        music=dict(start=offset,L=2.,dur=20.,beats=beats,strength=np.full(3,grid),
                   beats_abs=beats+offset,strength_abs=np.full(3,grid),rms=np.full(40,-18.),
                   phrases=np.asarray([target]),drop=None,
                   acc=dict(events=[(offset+target,'snare',1.)] if percussion else []))
        return fps,source,music

    def test_real_ramp_action_keeps_measured_offgrid_frame_and_exact_speed_map(self):
        import copy
        import editor_ai as editor
        from studio import timing
        from unittest.mock import patch
        for target,legacy_frame in ((.75,30),(.8,60),(.85,60)):
            with self.subTest(target=target):
                fps,source,music=self.baseline(target);original=copy.deepcopy(music)
                p=editor.shot(0,source,2.,t0=0.,ramp=True,ramp_peak=.45,span=2.)
                with patch.object(editor,'FPS',fps):
                    tau,speed=editor.time_map(p,120);k=round(target*fps);event=float(tau[k])
                    p['story_target']=dict(source=0,at=source+event)
                    old=copy.deepcopy(p);plan=[p];calls=[]
                    def detect(path,start,end,fps_):
                        calls.append((path,start,end,fps_));return [(source+event,1.)]
                    with patch.object(timing,'_action_anchor_evidence',side_effect=lambda m,f,a=():timing._beat_evidence(m,f)):
                        timing.align([old],['numeric-source'],[dict(duration=10.,fps=60,cut_times=[])],music,fps,detect)
                    previous,previous_speed=editor.align_render_curve(old,tau,speed)
                    self.assertTrue(old['anchor_applied'])
                    self.assertEqual(int(np.argmin(abs(previous-event))),legacy_frame)
                    self.assertGreater(float(np.max(abs(previous_speed/speed-1))),.2)
                    timing.align(plan,['numeric-source'],[dict(duration=10.,fps=60,cut_times=[])],music,fps,detect)
                    mapped,v=editor.align_render_curve(p,tau,speed)
                self.assertEqual(len(calls),2);self.assertEqual(calls[0],calls[1])
                self.assertTrue(p['anchor_applied']);self.assertEqual(p['anchor_status'],'applied')
                self.assertAlmostEqual(p['_anchor'][1],target)
                self.assertEqual(int(np.argmin(abs(mapped-event))),k)
                # Exact no-op, not another weak-grid retiming or ULP drift.
                np.testing.assert_array_equal(mapped,tau);np.testing.assert_array_equal(v,speed)
                np.testing.assert_array_equal(previous[[0,-1]],tau[[0,-1]])
                self.assertTrue(np.all(np.diff(mapped)>0))
                for key in ('src','s','span','t0','dur','story_target'):
                    self.assertEqual(p[key],old[key])
                for key in ('beats','strength','beats_abs','strength_abs','phrases','rms'):
                    np.testing.assert_array_equal(music[key],original[key])
                self.assertEqual(music['acc'],original['acc'])
                self.assertEqual((music['start'],music['L']),(10.125,2.))

    def test_independent_excerpt_attack_and_nonzero_slot_round_absolute_once(self):
        from studio.timing import align
        p=dict(s=3.,src=0,span=1.,dur=1.,t0=.49,ramp=True)
        plan=[dict(dur=.49),p]
        music=dict(start=10.125,L=1.49,dur=20.,beats=[],strength=[],rms=np.full(40,-18.))
        align(plan,['fixture'],[dict(duration=5.,fps=30)],music,30,lambda *a,**kw:[(3.5,1.)],
              attacks=[(1.01,.92)])
        self.assertEqual(p['_anchor'],(.5,.5))
        # Same actual event measured on absolute recording clock.
        music['acc']=dict(events=[(11.135,'kick',.92)])
        align(plan,['fixture'],[dict(duration=5.,fps=30)],music,30,lambda *a,**kw:[(3.5,1.)])
        self.assertEqual(p['_anchor'],(.5,.5))

    def test_silent_weak_wrong_clock_unmetered_labels_and_outside_excerpt_abstain(self):
        from studio.timing import align
        for case in ('no measured hit','wrong source clock','known silent bin','weak hit',
                     'hat label','outside selected interval','unmetered','outside source duration','invalid duration'):
            with self.subTest(case=case):
                fps,source,m=self.baseline(grid=0.)
                if case=='no measured hit':m['acc']['events']=[];m['moments']=dict(bass_hits=[10.875],vocal_entries=[10.875])
                if case=='wrong source clock':m['acc']['events']=[(.75,'snare',1.)]
                if case=='known silent bin':m['rms'][21]=-99.
                if case=='weak hit':m['acc']['events']=[(10.875,'snare',.01)]
                if case=='hat label':m['acc']['events']=[(10.875,'hat',1.)]
                if case=='outside selected interval':m['L']=.70
                if case=='outside source duration':m['dur']=10.7
                if case=='invalid duration':m['dur']=float('inf')
                if case=='unmetered':m['_unmetered_excerpt']=True;m['strength_abs'][:]=1.
                p=dict(s=source,src=0,span=2.,dur=2.,t0=0.,ramp=True)
                calls=[]
                align([p],['fixture'],[dict(duration=10.)],m,fps,lambda *a,**kw:calls.append(1) or [(5.678,1.)])
                self.assertEqual(calls,[]);self.assertNotIn('_anchor',p);self.assertNotIn('_pairs',p)

    def test_exact_identity_fast_path_does_not_bypass_speed_bounds(self):
        from studio.timing import anchor
        tau=np.arange(60)/60;event=tau[30]
        self.assertIsNone(anchor(tau,np.full(60,.2),60,event,.5))
        mapped,speed=anchor(tau,np.ones(60),60,event,.5)
        np.testing.assert_array_equal(mapped,tau);np.testing.assert_array_equal(speed,np.ones(60))

    def test_supported_grid_and_protected_shots_are_unchanged(self):
        import editor_ai as editor
        from studio import timing
        from unittest.mock import patch
        fps,source,m=self.baseline(.75,grid=0.)
        m['strength_abs'][1]=1.;m['acc']['events']=[(10.875,'snare',.1)]
        with patch.object(editor,'FPS',fps):
            p=editor.shot(0,source,2.,t0=0.,ramp=True,ramp_peak=.45,span=2.)
            tau,speed=editor.time_map(p,120);event=float(tau[60])
            timing.align([p],['fixture'],[dict(duration=10.)],m,fps,lambda *a,**kw:[(source+event,1.)])
            mapped,v=editor.align_render_curve(p,tau,speed)
            self.assertEqual(p['_anchor'][1],1.)
            np.testing.assert_array_equal(mapped,tau);np.testing.assert_array_equal(v,speed)
        for special in (dict(dialogue=True),dict(card=True),dict(hits=[(.4,'rewind')]),
                        dict(hits=[(.4,'stutter')]),dict(ramp=False)):
            p=dict(s=source,src=0,span=2.,dur=2.,t0=0.,ramp=True,_pairs=[(1.,1.,1.)]);p.update(special)
            calls=[]
            timing.align([p],['fixture'],[dict(duration=10.)],self.baseline()[2],fps,
                         lambda *a,**kw:calls.append(1) or [(5.678,1.)])
            self.assertEqual(calls,[]);self.assertNotIn('_anchor',p);self.assertNotIn('_pairs',p)


class ReframeTests(unittest.TestCase):
    def test_isolated_target(self):
        from editor_ai import isolated_focus
        g = np.full((108, 192), 12, np.uint8)
        g[:, 40] = 220
        self.assertIsNone(isolated_focus(g))
        g[30:62, 125:150] = 200
        self.assertAlmostEqual(isolated_focus(g), 137/192)
        self.assertAlmostEqual(isolated_focus(255-g), 137/192)
        g[30:62, 25:50] = 200
        self.assertIsNone(isolated_focus(g))

    def test_guardrails(self):
        from editor_ai import sustained_focus
        for seq in ([None]*10, [.3]*10, [.1,.2,None,None,None,.5,.5,.6],
                    [.1,.12,.15,.8,.82,.84]):
            self.assertIsNone(sustained_focus(seq,15,.3))
        track = sustained_focus([.02,.08,.14,None,.26,.32],15,.3)
        self.assertEqual(len(track),6)
        self.assertEqual(track[0][1],.15)
        self.assertTrue(all(b[1]>=a[1] for a,b in zip(track,track[1:])))

    def test_fixture_target_center(self):
        import cv2
        from editor_ai import isolated_focus
        errors = []
        for i in range(40):
            frame = np.full((108,192),220,np.uint8)
            x = 96+int(60*np.cos(i/12))
            cv2.circle(frame,(x,54),10,10,-1)
            cv2.line(frame,(10,0),(35,107),30,1)
            errors.append(abs(isolated_focus(frame)*192-x))
        self.assertLess(max(errors),2)

    def test_sustained_tracks_across_change(self):
        from editor_ai import sustained_focus
        from studio.timing import tracked_centers
        path = sustained_focus([.2]*8 + [.8]*6, 15, .32)
        np.testing.assert_allclose(tracked_centers(path, [7.5/15,8/15]), [.2,.8])
        self.assertIsNone(sustained_focus([.2]*8 + [.8]*6 + [.2]*6, 15, .32))

    def test_slow_travel_in_narrow_crop(self):
        from editor_ai import sustained_focus
        x = [.50, .51, .52, .525, .525, .525, .52, .52]
        self.assertIsNotNone(sustained_focus(x, 15, .3))
        self.assertIsNone(sustained_focus(x, 15, .65))
        self.assertIsNone(sustained_focus([.5,.51]*4, 15, .3))
        self.assertIsNone(sustained_focus([.5,.525]*4, 15, .3))
        self.assertIsNone(sustained_focus([.5,.5,.5,.525,.5,.5,.5,.5], 15, .3))
        self.assertIsNone(sustained_focus([.5,.5,.5,.5,.5,.5,.5,.525], 15, .3))

    def test_post_roll_cannot_steer_the_previous_shot(self):
        import editor_ai as editor
        from unittest.mock import patch
        images = []
        for x in list(range(56,116,4)) + [155,162]:
            image = np.zeros((108,192,3),np.uint8)
            image[32:75,x-9:x+10] = 220
            images.append(image)
        probes = {5:None, 15:None}
        with patch.object(editor,'ffmpeg_frames',return_value=iter(images)) as decode:
            path = editor.subject_path('test',7,1.,.5,.316,probes=probes)
        self.assertEqual(decode.call_args.kwargs['dur'],1.)
        self.assertIs(probes[5], images[5])
        self.assertIsNone(probes[15])
        self.assertEqual(len(path),15)
        self.assertLess(abs(path[-1][1]*192-112),2)


class ActionClockTests(unittest.TestCase):
    def test_global_zoom_rotation_translation_removed_but_local_action_retained(self):
        from studio.timing import camera_residual,action_energy
        yy,xx=np.mgrid[0:90,0:160]
        flow=np.stack([2+.04*xx-.03*yy, -1+.02*xx+.03*yy],axis=-1).astype(np.float32)
        self.assertLess(float(np.max(abs(camera_residual(flow)))),1e-4)
        self.assertEqual(action_energy(flow),0.)
        local=flow.copy()
        local[28:55,70:102,0]+=4.
        residual=camera_residual(local)
        self.assertGreater(float(residual[40,80,0]),3.)
        self.assertLess(float(abs(residual[5,5,0])),.2)
        self.assertGreater(action_energy(local),2.)

    def test_static_read_edges_and_missing_cut_evidence_do_not_invent_events(self):
        from studio.timing import motion_impulses
        self.assertEqual(motion_impulses(np.ones(20),30),[])
        v=np.zeros(25);v[10]=np.nan
        self.assertEqual(motion_impulses(v,30),[])
        self.assertEqual(motion_impulses(np.full(20,.04),30),[])
        v=np.zeros(30); v[12:16]=2.
        events=motion_impulses(v,30)
        self.assertTrue(events)
        self.assertTrue(all(.25<t<.7 for t,_ in events))
        v[11:17]=np.nan
        self.assertEqual(motion_impulses(v,30),[])

    def test_measured_source_cut_cannot_be_used_as_ramp_anchor(self):
        from studio.timing import align
        p=dict(s=3.,src=0,span=1.,dur=1.,t0=0.,ramp=True)
        align([p],["clip"],[dict(duration=5.,cut_times=[3.5])],dict(beats=[.5],strength=[1.]),30,
              lambda *a,**k:[(3.5,1.),(3.8,.7)])
        self.assertAlmostEqual(p["_anchor"][0],.8)
        self.assertAlmostEqual(p["_anchor"][1],.5)

    def test_decoded_camera_stop_vs_local_motion_stop(self):
        import cv2
        import editor_ai as e
        rng=np.random.default_rng(42)
        tex=cv2.GaussianBlur(rng.integers(10,245,(150,240),dtype=np.uint8),(3,3),0)
        stamp=cv2.GaussianBlur(rng.integers(0,255,(25,25),dtype=np.uint8),(3,3),0)
        results={}
        with tempfile.TemporaryDirectory() as td:
            for mode in ("camera","action"):
                frames=[]
                for k in range(60):
                    x=20+min(k,30)//2
                    g=tex[30:120,x:x+160].copy()
                    if mode=="action":
                        pos=40+min(k,30)
                        g[32:57,pos:pos+25]=stamp
                    frames.append(g)
                p=Path(td)/(mode+".mp4")
                subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","gray","-s","160x90",
                                "-r","30","-i","-","-c:v","libx264","-preset","ultrafast","-crf","12",
                                "-pix_fmt","yuv420p",str(p)],input=np.array(frames).tobytes(),check=True)
                results[mode]=e.visual_impulses(str(p),0,2,30)
            # Even an overconfident model cannot turn a camera-only pan stop
            # into an action-payoff vote. Actual decoded local motion can.
            import json
            paths=[str(Path(td)/(mode+".mp4")) for mode in ("camera","action")]
            pool=[dict(si=i,t=1.,v=2-i) for i in range(2)]
            analyses=[dict(dur=2.,scene=np.zeros(8),motion=np.ones(8),
                           facesize=np.zeros(8),cut_times=[]) for _ in paths]
            center={i:e.grab_frame(path,1.) for i,path in enumerate(paths)}
            def ask(prompt,**kw):
                cards=json.loads(prompt.split("Data: ",1)[1])["cards"]
                return dict(observations=[dict(n=c["n"],role="payoff",same_subject=True,clear=True,
                    before="Rectangle approaching",after="Rectangle stopped") for c in cards])
            observed=e.observe_action_rows(pool,center,analyses,paths,{},ask)
            self.assertNotIn(0,observed)
            self.assertIn(1,observed)
            self.assertLessEqual(abs(observed[1]["measured_impulse"]-1.),.16)
        self.assertEqual(results["camera"],[])
        self.assertTrue(results["action"])
        self.assertLessEqual(abs(results["action"][0][0]-1.),.14)


class StaticTailRenderTests(unittest.TestCase):
    def test_decoded_render_removes_static_tail_without_timing_or_anchor_loss(self):
        from unittest import mock
        import editor_ai as editor
        from studio import critic,director,competition
        import copy
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            rng=np.random.default_rng(42)
            sources=[]
            for i in range(2):
                texture=rng.integers(30,225,(16,16,3),dtype=np.uint8).repeat(8,0).repeat(8,1)
                frames=np.array([np.roll(texture,3*(min(j,44) if i==0 else j),axis=1) for j in range(150)])
                src=root/f"source-{i}.mp4"
                subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","bgr24","-s","128x128",
                                "-r","30","-i","-","-c:v","libx264","-pix_fmt","yuv420p",str(src)],
                               input=frames.tobytes(),check=True)
                sources.append(str(src))
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","4",
                            "-c:a","aac",str(root/"audio_master.m4a")],check=True)
            infos=[editor.media_info(p) for p in sources]
            base=[editor.shot(0,0.,2.8,t0=0.,no_track=True,zi=0.,story_phase="hook",
                              story_target=dict(source=0,at=1.0)),
                  editor.shot(1,2.,1.2,t0=2.8,no_track=True,zi=0.,story_phase="resolution",
                              story_target=dict(source=1,at=2.5))]
            story=dict(status="directed",anchors=dict(hook=dict(source=0,at=1.0),resolution=dict(source=1,at=2.5)))
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            def render_check(plan,name):
                out=root/name
                editor.render(plan,sources,infos,root,"silent.wav",None,out,dict(style),"crop",None,None)
                qc=editor.qc_render(out,plan,[],4.,srcs=sources,out_ar=1.)
                m=competition.inspect_render(dict(path=str(out),fps=30,duration=4.,
                  timeline=plan,qc=qc,intentional_silence=True,story_alignment=director.story_alignment(plan,story)))
                return qc,m
            with mock.patch.multiple(editor,W=128,H=128,FPS=30,_ENC="libx264"), \
                 mock.patch.object(editor,"master_audio",return_value="audio_master.m4a"):
                old,m=render_check(copy.deepcopy(base),"before.mp4")
                self.assertIn(0,old["frozen"],old)
                new_plan=director.trim_static_tail(base,0,old,30)
                self.assertIsNotNone(new_plan,old)
                new,n=render_check(new_plan,"after.mp4")
            self.assertTrue(critic.accept_shot_repair(old,new),(old,new))
            self.assertNotIn(0,new["frozen"],new)
            self.assertEqual(m["audio_hash"],n["audio_hash"])
            self.assertEqual(m["frames"],n["frames"])
            self.assertEqual(n["frames"],120)
            self.assertTrue(director.preserves_story(director.story_alignment(base,story),
                                                     director.story_alignment(new_plan,story)))
            print("Decoded static-tail repair:",old["notes"],"->",new["notes"])


class FitMotionRepairTests(unittest.TestCase):
    def test_fit_retime_preserves_anchor_and_moves_only_one_unanchored_window(self):
        import copy
        from unittest import mock
        import editor_ai as e
        from studio import director
        a=e.shot(0,4.483077770482177,3.283844459035646,t0=0.,zoom="slam",
                 story_phase="hook",story_target=dict(source=0,at=6.125))
        b=e.shot(1,0.,1.54,t0=a["dur"],story_phase="payoff",story_target=dict(source=1,at=.875))
        c=e.shot(0,7.7,2.3644726940585272,t0=a["dur"]+b["dur"],zoom="push")
        plan=[a,b,c]
        before=copy.deepcopy(plan)
        ans=[dict(dur=12.,motion=np.ones(50),scene=np.zeros(50)),
             dict(dur=12.,motion=np.ones(50),scene=np.zeros(50))]
        infos=[dict(w=854,h=480,duration=12.,has_audio=False)]*2
        qc=dict(frozen=[0],freeze_causes=[(2.,1.3,0,"static")])
        with mock.patch.multiple(e,W=480,H=854), mock.patch.object(e,"crop_center",return_value=(.5,.5,False)):
            proposal=e.propose_fit_motion_repair(plan,0,qc,ans,infos)
            self.assertIsNotNone(proposal)
            new,audit=proposal
            self.assertEqual(plan,before)
            self.assertEqual(new[1],b)
            self.assertEqual(audit["relocated"]["shot"],2)
            self.assertGreaterEqual(new[2]["s"],new[0]["s"]+new[0]["span"]+.049)
            self.assertEqual([x["t0"] for x in new],[x["t0"] for x in plan])
            self.assertEqual([x["dur"] for x in new],[x["dur"] for x in plan])
            self.assertEqual(director.retained_story_points(new[0]),(6.125,))
            self.assertAlmostEqual((6.125-new[0]["s"])/new[0]["speed"],6.125-a["s"])
            # Refuse a collision with any retained narrative anchor, timed
            # effects, missing source margin, or identity-sensitive material.
            for patch in ({"story_target":dict(source=0,at=9.)},{"hits":[(.1,"flash")]}):
                q=copy.deepcopy(plan);q[2].update(patch)
                self.assertIsNone(e.propose_fit_motion_repair(q,0,qc,ans,infos))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,dict(frozen=[0],freeze_causes=[(2.,1.3,0,"pipeline")]),ans,infos))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,qc,[dict(ans[0],needs_id=True),ans[1]],infos))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,qc,ans,[dict(infos[0],duration=10.),infos[1]]))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,qc,ans,[dict(infos[0],has_audio=True),infos[1]]))
            q=copy.deepcopy(plan);q[0]["story_target"]["temporal"]=dict(source=0,measured_impulse=6.5)
            self.assertIsNone(e.propose_fit_motion_repair(q,0,qc,ans,infos))
            q=copy.deepcopy(plan);q[0]["ramp"]=True
            self.assertIsNone(e.propose_fit_motion_repair(q,0,qc,ans,infos))


class RenderedStoryEvidenceTests(unittest.TestCase):
    def test_actual_reader_fallback_is_not_the_requested_time(self):
        from unittest import mock
        import editor_ai as e
        frames=[np.zeros((16,16,3),np.uint8),np.full((16,16,3),80,np.uint8)]
        with mock.patch.object(e,"ffmpeg_frames",side_effect=lambda *a,**k:iter(frames)):
            reader=e.ShotReader("fixture",16,16,0,3,30)
            self.assertEqual(reader.get(2.,False)[0,0,0],80)
            self.assertTrue(reader.ended)
            self.assertAlmostEqual(reader.sample_time,1/30)

    def test_decoded_render_checks_order_and_truncated_anchor(self):
        from unittest import mock
        import copy
        import editor_ai as e
        from studio import director,competition
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/"source.mp4"
            subprocess.run([e.FFMPEG,"-v","error","-f","lavfi","-i",
                            "testsrc2=s=128x128:r=30:d=3","-an","-c:v","libx264",
                            str(src)],check=True)
            subprocess.run([e.FFMPEG,"-v","error","-f","lavfi","-i",
                            "anullsrc=r=48000:cl=stereo","-t","3","-c:a","aac",
                            str(root/"audio_master.m4a")],check=True)
            info=e.media_info(src)
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            story=dict(status="directed",anchors={name:dict(source=0,at=i+.4)
                      for i,name in enumerate(director.STORY_PHASES)})
            plan=[e.shot(0,float(i),1.,t0=float(i),no_track=True,zi=0.,
                         story_phase=name,story_target=story["anchors"][name])
                  for i,name in enumerate(director.STORY_PHASES)]
            def render_check(plan,name):
                out=root/name
                e.render(plan,[str(src)],[info],root,"silent.wav",None,out,
                         dict(style),"crop",None,None)
                qc=e.qc_render(out,plan,[],3.)
                # Actual renderer instrumentation, not a separately invented
                # reference frame. Exact decoder seek may abstain on a codec.
                from studio import critic
                sample=plan[1].get("_qc_detail_sample")
                self.assertTrue(critic.valid_detail_reference(sample,plan[1],45,30),sample)
                self.assertNotIn("_qc_detail_sample",plan[0])
                self.assertNotIn("_qc_detail_sample",plan[2])
                reviewed=next(row for row in qc["soft_review"] if row["shot"]==1)
                if "frame" in reviewed:
                    self.assertEqual(reviewed["frame"],sample["frame"])
                evidence=director.story_alignment(plan,story,rendered=True)
                m=competition.inspect_render(dict(path=str(out),fps=30,duration=3.,
                     timeline=plan,qc=qc,intentional_silence=True,story_alignment=evidence))
                return evidence,m
            with mock.patch.multiple(e,W=128,H=128,FPS=30,_ENC="libx264"), \
                 mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
                good,m=render_check(copy.deepcopy(plan),"ordered.mp4")
                self.assertTrue(all(x["retained"] for x in good),good)
                self.assertEqual([x["output_frame"] for x in good],[12,42,73])
                swapped=copy.deepcopy(list(reversed(plan)))
                for i,p in enumerate(swapped): p["t0"]=float(i)
                reverse,n=render_check(swapped,"reversed.mp4")
                self.assertTrue(all(not x["retained"] for x in reverse),reverse)
                self.assertEqual(m["audio_hash"],n["audio_hash"])
                self.assertEqual(m["frames"],n["frames"])
                self.assertFalse(director.preserves_story(good,reverse))
                # Planned window includes an anchor whose source is actually
                # exhausted; the renderer compresses its map to the real end.
                missing_story=dict(status="directed",anchors=dict(hook=dict(source=0,at=3.5)))
                missing=[e.shot(0,2.5,2.,t0=0.,no_track=True,zi=0.,story_phase="hook",
                                story_target=missing_story["anchors"]["hook"])]
                self.assertTrue(director.story_alignment(missing,missing_story)[0]["retained"])
                e.render(missing,[str(src)],[info],root,"silent.wav",None,root/"truncated.mp4",
                         dict(style),"crop",None,None)
                evidence=director.story_alignment(missing,missing_story,rendered=True)
                self.assertFalse(evidence[0]["retained"],evidence)
                self.assertEqual(evidence[0]["rendered_evidence"],"outside tolerance")
                self.assertGreater(evidence[0]["source_error_s"],.5)


class SourceQualityEvidenceTests(unittest.TestCase):
    def setUp(self):
        from editor_ai import quality_scores, quality_advisories
        self.score = quality_scores
        self.advice = quality_advisories
        self.visual = dict(q_ratio=[.34]*12, q_lap=[120]*12, q_mf=[4]*12,
                           q_lum=[100]*12, q_p95=[190]*12)
        self.extra = dict(h_native=1080,block=1.3,eff_fps=30)

    def test_motion_and_edge_evidence_does_not_discard_real_scenery(self):
        baseline = self.score(self.visual,self.extra)
        uncertain = dict(self.visual,q_content=.4,q_wm=.08,q_border_ui=.05)
        observed = self.score(uncertain,self.extra)
        np.testing.assert_array_equal(baseline[0], observed[0])
        self.assertEqual(baseline[1:],observed[1:])
        self.assertEqual(len(self.advice(uncertain)),3)
        self.assertTrue(all("unverified" in line for line in self.advice(uncertain)))
        self.assertEqual(self.advice(self.visual),[])

    def test_resolution_compression_and_frame_rate_still_penalized(self):
        uncertain = dict(self.visual,q_content=.4,q_wm=.08)
        baseline = self.score(uncertain,self.extra)
        for extra, reason in [(dict(h_native=240),"resolution"),
                              (dict(block=2.2),"compression"),
                              (dict(eff_fps=10),"frame rate")]:
            result = self.score(uncertain,dict(self.extra,**extra))
            self.assertLess(result[1],baseline[1]-.3)
            self.assertIn(reason,result[2])
        result = self.score(dict(uncertain,q_area=.25),self.extra)
        self.assertLess(result[1],baseline[1])
        result = self.score(dict(uncertain,q_ratio=[.2]*12),self.extra)
        self.assertIn("sharpness",result[2])


class TerminalPictureEvidenceTests(unittest.TestCase):
    def test_quiet_subject_and_verified_black_are_separate(self):
        from editor_ai import terminal_picture_evidence
        motion=[4.]*24+[.1]*12+[0.]*12
        lum=[100.]*36+[0.]*12
        detail=[100.]*36+[.1]*12
        p95=[180.]*36+[0.]*12
        dead, advice=terminal_picture_evidence(12.,motion,lum,detail,p95)
        self.assertEqual(dead,9.)
        self.assertIn('quiet or dark closing picture (outro unverified)',advice)
        self.assertEqual(terminal_picture_evidence(9.,motion[:36],lum[:36],detail[:36],p95[:36])[0],10.)

    def test_dark_detail_or_incomplete_observation_does_not_trim(self):
        from editor_ai import terminal_picture_evidence
        for lum,detail,p95 in ((7.,30.,70.),(7.,.1,50.),(25.,.1,40.)):
            self.assertEqual(terminal_picture_evidence(8.,[.1]*32,[lum]*32,[detail]*32,[p95]*32)[0],9.)
        self.assertEqual(terminal_picture_evidence(10.,[0.]*16,[0.]*16,[0.]*16,[0.]*16)[0],11.)
        self.assertEqual(terminal_picture_evidence(8.,[0.]*32,[0.]*32,[0.]*32,[0.]*32)[0],9.)

    def test_terminal_black_must_be_contiguous_and_sustained(self):
        from editor_ai import terminal_picture_evidence
        motion=[1.]*32
        lum=[90.]*27+[0.,0.,90.,0.,0.]
        detail=[80.]*27+[0.,0.,80.,0.,0.]
        p95=[150.]*27+[0.,0.,150.,0.,0.]
        self.assertEqual(terminal_picture_evidence(8.,motion,lum,detail,p95)[0],9.)

    def test_closing_cards_obey_clean_windows_and_blocked_moments(self):
        from editor_ai import closing_observation_candidates
        an=dict(dur=12.,dead_from=10.,cut_times=[5.,7.8],score=np.zeros(48),
                scene=np.zeros(48),motion=np.ones(48),facesize=np.zeros(48),
                qadvisories=['quiet or dark closing picture (outro unverified)'])
        cands=[dict(si=0,t=t,v=v) for t,v in ((3.,9.),(7.5,8.),(8.625,-2.),(9.75,9.))]
        self.assertEqual(closing_observation_candidates([an],cands,1.478),[cands[2]])
        self.assertEqual(closing_observation_candidates([an],cands,1.478,blocked=[(0,8.625)]),[])
        self.assertEqual(closing_observation_candidates([dict(an,qadvisories=[])],cands,1.478),[])
        self.assertEqual(closing_observation_candidates([dict(an,broll=True)],cands,1.478),[])


class AnchorVisibilityTests(unittest.TestCase):
    @staticmethod
    def marker_contrast(frame):
        import cv2
        g=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).astype(float)
        return float(g[30:57,65:95].mean()-g[30:57,39:59].mean())

    def test_decoded_strobe_cannot_credit_erased_payoff_but_adjacent_visible_sample_can(self):
        import copy
        import cv2
        from unittest import mock
        import editor_ai as e
        from studio import director,competition
        with tempfile.TemporaryDirectory() as temp:
            wd=Path(temp);path=wd/"source.mp4"
            vid=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),30,(160,96))
            self.assertTrue(vid.isOpened())
            for j in range(120):
                frame=np.full((96,160,3),48,np.uint8)
                cv2.rectangle(frame,((j*3)%120,75),((j*3)%120+25,94),(160,160,160),-1)
                if 42<=j<=48:cv2.rectangle(frame,(63,29),(96,58),(235,235,235),-1)
                vid.write(frame)
            vid.release()
            info=e.media_info(path);self.assertFalse(info["has_audio"])
            self.assertGreater(self.marker_contrast(e.grab_frame(path,1.5,w=160)),150.)
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","3",
                            "-c:a","aac",str(wd/"audio_master.m4a")],check=True)
            story=dict(status="directed",anchors={phase:dict(source=0,at=i+.5) for i,phase in enumerate(director.STORY_PHASES)})
            story["anchors"]["payoff"]["temporal"]=dict(source=0,measured_impulse=44/30)
            original=[e.shot(0,float(i),1.,t0=float(i),no_track=True,zi=0.,zoom="static",base=1.,
                             story_phase=phase,story_target=story["anchors"][phase])
                      for i,phase in enumerate(director.STORY_PHASES)]
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            reports={};metrics={}
            with mock.patch.dict(os.environ,{"EDITOR_RIFE":"off"}),mock.patch.multiple(e,W=160,H=96,FPS=30,_ENC="libx264"), \
                 mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
                for name,hits in (("visible",[]),("erased",[(.35,"strobe",9)]),
                                  ("effect-away",[(.1,"strobe",3)]),("one-frame",[(.5,"strobe",1)])):
                    trial=copy.deepcopy(original);trial[1]["hits"]=hits
                    self.assertTrue(all(r["retained"] for r in director.story_alignment(trial,story)))
                    out=wd/f"{name}.mp4"
                    e.render(trial,[str(path)],[info],wd,"silent.wav",None,out,dict(style),"crop",None,None)
                    self.assertEqual(trial[1]["hits"],hits)
                    align=director.story_alignment(trial,story,rendered=True)
                    payoff=align[1]
                    self.assertTrue(payoff["source_time_retained"])
                    self.assertTrue(payoff["measured_impulse_source_time_retained"])
                    self.assertAlmostEqual(payoff["source_reader_sample_s"],1.5,places=5)
                    self.assertEqual(payoff["source_reader_output_frame"],45)
                    self.assertTrue(align[0]["retained"] and align[2]["retained"])
                    cap=cv2.VideoCapture(str(out));contrasts={}
                    for frame in range(42,49):
                        cap.set(cv2.CAP_PROP_POS_FRAMES,frame)
                        ok,image=cap.read();self.assertTrue(ok)
                        contrasts[frame]=self.marker_contrast(image)
                    cap.release()
                    if name=="erased":
                        self.assertTrue(all(abs(v)<3. for v in contrasts.values()),contrasts)
                        self.assertFalse(payoff["retained"])
                        self.assertFalse(payoff["measured_impulse_retained"])
                        self.assertEqual(payoff["rendered_evidence"],"renderer-erased")
                        self.assertEqual(payoff["erased_by"],"strobe")
                        self.assertEqual(payoff["measured_impulse_erased_by"],"strobe")
                    else:
                        self.assertTrue(payoff["retained"],payoff)
                        self.assertTrue(payoff["measured_impulse_retained"])
                        self.assertGreater(contrasts[payoff["output_frame"]],150.)
                        if name=="one-frame":
                            self.assertLess(abs(contrasts[45]),3.)
                            self.assertIn(payoff["output_frame"],(44,46))
                        else:self.assertEqual(payoff["output_frame"],45)
                    qc=e.qc_render(out,trial,[],3.)
                    m=competition.inspect_render(dict(path=str(out),fps=30,duration=3.,timeline=trial,qc=qc,
                        intentional_silence=True,story_alignment=align))
                    self.assertEqual(m["frames"],90)
                    self.assertTrue(m["silent"])
                    self.assertEqual(m["story_lost"],int(name=="erased"))
                    reports[name]=align;metrics[name]=m
            self.assertEqual(len({m["audio_hash"] for m in metrics.values()}),1)
            self.assertFalse(director.preserves_story(reports["visible"],reports["erased"]))
            self.assertTrue(director.preserves_story(reports["visible"],reports["one-frame"]))
            self.assertTrue(director.preserves_story(reports["visible"],reports["effect-away"]))
            self.assertLess(competition.rank(metrics["visible"]),competition.rank(metrics["erased"]))

    def test_decoded_whip_excludes_anchor_and_prioritized_clean_join_recovers_it(self):
        import copy,hashlib,sqlite3,json
        from contextlib import closing
        from unittest import mock
        import cv2
        import editor_ai as e
        from studio import director,competition,critic
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);w,h,fps,sfps=180,320,30,60
            # Distinct authored moving regions, never an actual identity or
            # external recording. Their source windows are unchanged by repair.
            srcs=[]
            for i in range(3):
                path=root/f"source-{i}.mp4";images=[]
                for j in range(90):
                    fr=np.full((360,960,3),42,np.uint8)
                    x=530+int(4*np.sin(j*.15+i));y=75+(j*4)%190
                    if i==0:cv2.circle(fr,(x-25,y),28,(215,245,215),-1)
                    elif i==1:cv2.rectangle(fr,(x-24,y-28),(x+24,y+28),(215,245,215),-1)
                    else:cv2.rectangle(fr,(x-70,y-12),(x+8,y+12),(215,245,215),-1)
                    images.append(fr)
                subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24","-s","960x360",
                    "-r",str(sfps),"-i","pipe:0","-an","-threads","1","-c:v","libx264","-crf","12",
                    "-pix_fmt","yuv420p",str(path)],input=np.stack(images).tobytes(),check=True,timeout=60)
                srcs.append(str(path))
            infos=[e.media_info(p) for p in srcs]
            self.assertTrue(all(not info["has_audio"] for info in infos))
            # The normal candidate/repair path carries identical verified
            # intentional silence; no music or non-silent audio is generated.
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                    "-t","3","-c:a","aac",str(root/"silence.m4a")],check=True)
            style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
            anchors=dict(hook=dict(source=0,at=.5),payoff=dict(source=1,at=.2,temporal=dict(source=1,measured_impulse=.2)),resolution=dict(source=2,at=.5))
            story=dict(status="directed",anchors=anchors)
            originals=[e.shot(i,.2,1.,t0=i,cx=.5,cy=.5,zoom="static",base=1.,zi=0.,no_track=True,
                          story_phase=phase,story_target=anchors[phase]) for i,phase in enumerate(director.STORY_PHASES)]
            samples={}
            with mock.patch.multiple(e,W=w,H=h,FPS=fps),mock.patch.object(e,"master_audio",return_value="silence.m4a"), \
                    mock.patch.object(e,"pick_encoder",return_value="libx264"),mock.patch.dict(os.environ,EDITOR_RIFE="off"):
                for name,kind,old,away in (("clean",None,False,False),("legacy-whip","whip",True,False),
                            ("whip","whip",False,False),("zoom","zoom",False,False),("effect-away","whip",False,True)):
                    plan=copy.deepcopy(originals);context=copy.deepcopy(story)
                    if away:
                        context["anchors"]["payoff"].update(at=.6,temporal=dict(source=1,measured_impulse=.6))
                        plan[1]["story_target"]=context["anchors"]["payoff"]
                    if kind:
                        plan[0]["tout"]=plan[1]["tin"]=kind
                        plan[0]["tdir_out"]=plan[1]["tdir_in"]=1
                    path=root/(name+".mp4")
                    helper=e._anchor_transition_geometry
                    with mock.patch.object(e,"_anchor_transition_geometry",side_effect=(lambda *a:None) if old else helper):
                        e.render(plan,srcs,infos,root,"silent.wav",None,path,dict(style),"crop",None,None)
                    alignment=director.story_alignment(plan,context,rendered=True)
                    qc=e.qc_render(path,plan,[],3.,srcs=srcs,ans=[dict(cut_times=[])]*3,black_policy=(0.,0.,0.))
                    timeline=[{k:p.get(k) for k in ("t0","dur","src","s","span","speed","cx","cy","zoom","base",
                                    "ramp","tin","tout","tr_in","story_phase")} for p in plan]
                    candidate=dict(path=path,fps=fps,duration=3.,timeline=timeline,qc=qc,intentional_silence=True,
                        story_alignment=alignment,story=context,mode="montage",music=False,excerpt={},pace=1.,
                        transitions={kind:1} if kind else {},ai=None)
                    metrics=competition.inspect_render(candidate)
                    data=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(path),"-an","-f","rawvideo","-pix_fmt","bgr24","pipe:1"],timeout=60)
                    frames=np.frombuffer(data,np.uint8).reshape(-1,h,w,3)
                    self.assertEqual(len(frames),90)
                    frame=frames[alignment[1]["source_reader_output_frame"]]
                    contrast=int(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).max())-int(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).min())
                    area=int(((frame[...,1]>180)&(frame[...,0]>150)&(frame[...,2]>150)).sum())
                    samples[name]=(candidate,metrics,frames,contrast,area)
            clean,cm,cf,contrast0,area0=samples["clean"]
            old,om,of,contrast1,area1=samples["legacy-whip"]
            erased,em,ef,contrast2,area2=samples["whip"]
            self.assertGreater(contrast0,150);self.assertGreater(area0,1500)
            self.assertLess(contrast1,3);self.assertEqual(area1,0)
            self.assertEqual(contrast2,contrast1);self.assertEqual(area2,0)
            np.testing.assert_array_equal(of,ef)  # detector does not change rendering
            self.assertTrue(old["story_alignment"][1]["retained"])
            lost=erased["story_alignment"][1]
            self.assertTrue(lost["source_time_retained"] and lost["measured_impulse_source_time_retained"])
            self.assertFalse(lost["retained"] or lost["measured_impulse_retained"])
            evidence=lost["erasure_geometry"]
            self.assertEqual(lost["erased_by"],"transition-crop")
            self.assertEqual(lost["measured_impulse_erased_by"],"transition-crop")
            self.assertEqual(evidence["join_index"],1)
            self.assertGreaterEqual(evidence["clean_min"],.96)
            self.assertEqual(evidence["effect_max"],0.)
            self.assertGreater(evidence["samples"],1)
            for label in ("clean","zoom","effect-away"):
                candidate,metrics,_,contrast,area=samples[label]
                self.assertTrue(candidate["story_alignment"][1]["retained"],candidate["story_alignment"])
                self.assertTrue(candidate["story_alignment"][1]["measured_impulse_retained"])
                self.assertGreater(area,1000);self.assertIsNone(competition.anchor_transition_repair(candidate,metrics))
            proposal=competition.anchor_transition_repair(erased,em)
            self.assertEqual(proposal["index"],1)
            self.assertEqual({t["point"] for t in proposal["anchor_repair"]},{"anchor","impulse"})
            self.assertIsNone(competition.anchor_transition_repair(erased,em,{1}))
            self.assertFalse(competition.anchor_repair_recovered(proposal,erased["story_alignment"]))
            self.assertTrue(competition.anchor_repair_recovered(proposal,clean["story_alignment"]))
            # Contradictory or incomplete geometry cannot authorize removing
            # an intentional decorated join, nor can a legacy retained flag
            # count as actual recovered source evidence.
            bad=copy.deepcopy(erased["story_alignment"])
            for k in ("erasure_geometry","measured_impulse_erasure_geometry"):
                bad[1][k]["effect_max"]=.3
            self.assertIsNone(competition.anchor_transition_repair(dict(erased,story_alignment=bad),em))
            self.assertFalse(competition.anchor_repair_recovered(proposal,[dict(phase="payoff",retained=True,
                                measured_impulse_retained=True)]))
            self.assertEqual((om["story_lost"],em["story_lost"],cm["story_lost"]),(0,1,0))
            self.assertTrue(critic.accept(em,cm,1),(em,cm))
            self.assertEqual(em["audio_hash"],cm["audio_hash"])
            # The real competition loop freshly decodes both real masters;
            # only the candidate provider is controlled (no model votes).
            calls=[]
            def revise(index,prior=()):
                calls.append((index,prior))
                checked=dict(clean["qc"],story_alignment=clean["story_alignment"])
                return clean["path"],checked
            def provider(srcs,settings,progress,work,**kw):
                work.mkdir(parents=True,exist_ok=True)
                import shutil
                shutil.copyfile(erased["path"],kw["out_path"])
                return dict(erased,path=kw["out_path"],_revise=revise,transitions={"whip":1})
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES="1",EDITOR_REPAIR="1",EDITOR_AI="off"), \
                    mock.patch.object(competition,"refresh"):
                chosen=competition.compete(provider,None,root,root,[],dict(ai=False,pace="normal",preview=False,
                    original=True,automusic=False),None,root)
            self.assertEqual(calls,[(1,())])
            self.assertTrue(chosen["competition"]["revision"]["accepted"],chosen["competition"])
            self.assertEqual(chosen["competition"]["metrics"]["story_lost"],0)
            self.assertEqual(hashlib.sha256(Path(chosen["path"]).read_bytes()).hexdigest(),
                             hashlib.sha256(Path(clean["path"]).read_bytes()).hexdigest())
            with closing(sqlite3.connect(root/"trials.sqlite3")) as db:
                report=json.loads(db.execute("SELECT report FROM trials WHERE chosen=1").fetchone()[0])
            self.assertEqual(report["repair"]["proposal"]["anchor_repair"],proposal["anchor_repair"])
            print("Measured anchor region:",evidence,"decoded area",area1,"->",area0,"contrast",contrast1,"->",contrast0)

    def test_legacy_reader_evidence_without_display_audit_is_not_proof(self):
        from studio import director
        anchor=dict(source=0,at=.5)
        story=dict(status="directed",anchors=dict(hook=anchor))
        p=dict(src=0,s=0.,span=1.,story_phase="hook",story_target=anchor)
        director.observe_rendered_anchor(p,.5,15,30,30)
        p["_story_sample"].pop("displayed_points")
        r=director.story_alignment([p],story,rendered=True)[0]
        self.assertTrue(r["source_time_retained"])
        self.assertFalse(r["retained"])
        self.assertEqual(r["rendered_evidence"],"display evidence unavailable")


class MixWindowGainTests(unittest.TestCase):
    """Silent sample controls and numeric peak features; no sound generated."""

    class SilentRecording:
        def __init__(self, samples):
            self.samples = samples
            self.reads = []

        def __getitem__(self, interval):
            self.reads.append((interval.start, interval.stop))
            n = max(0, min(self.samples, interval.stop)-interval.start)
            return np.zeros((n, 2), dtype=np.float32)

    def mix(self, recording, start, duration, mode='montage'):
        from unittest.mock import patch
        import editor_ai as editor
        plan = [dict(src=0, t0=0., s=0., dur=duration, span=duration, sfx='hit')]
        with patch.dict(editor.AUDIO_EXTRAS, {'sfx':False, 'bed':False}), \
             patch.object(editor, 'load_audio', side_effect=AssertionError('unexpected source sound')), \
             patch.object(editor, 'synth_hit', side_effect=AssertionError('unexpected generated effect')):
            return editor.build_audio(plan, ['silent.mp4'], [dict(has_audio=False)],
                dict(start=start, audio=recording), mode, duration, np.random.default_rng(7), outro=False)

    def test_mix_reads_exact_same_source_interval_as_provenance(self):
        import editor_ai as editor
        from studio import score
        # A fractional-frame edit duration must use the same rounded sample
        # count for mixing, fade endpoint, returned file, and provenance.
        start = 2.123
        duration = 1. + .75/editor.SR
        first, count = round(start*editor.SR), round(duration*editor.SR)
        for mode in ('montage', 'talk'):
            with self.subTest(mode=mode):
                recording = self.SilentRecording(first+count+editor.SR)
                mix = self.mix(recording, start, duration, mode)
                audio, provenance = score.excerpt(dict(start=start, audio=recording), duration, {})
                self.assertEqual(recording.reads, [(first, first+count), (first, first+count)])
                self.assertEqual((provenance['start_sample'], provenance['samples']), (first, count))
                self.assertEqual(mix.shape, audio.shape)
                self.assertFalse(np.any(mix))

    def test_discarded_tail_cannot_attenuate_the_selected_excerpt_peak(self):
        from unittest.mock import patch
        import editor_ai as editor
        start, duration = .75, 2.
        first, count = round(start*editor.SR), round(duration*editor.SR)
        recording = self.SilentRecording(first+count+editor.SR)
        # Hypothetical peak *measurements*, not PCM: the selected interval
        # peaks at .10 and an unrelated discarded 200 ms tail peaks at .80.
        # The real mix stays all-zero; substitute only its first measurement.
        old_abs = np.abs
        observed = []
        def abs_features(values):
            if not observed:
                peak = .80 if recording.reads[-1][1] > first+count else .10
                observed.append(peak)
                return np.array([peak])
            return old_abs(values)
        with patch.object(editor.np, 'abs', side_effect=abs_features):
            mix = self.mix(recording, start, duration)
        self.assertFalse(np.any(mix))
        self.assertEqual(observed, [.10])
        self.assertAlmostEqual(.9/(observed[0]+1e-9), 9., places=6)

    def test_short_selected_recording_still_pads_with_silence_only(self):
        import editor_ai as editor
        start, duration = 1., 2.
        first, count = round(start*editor.SR), round(duration*editor.SR)
        recording = self.SilentRecording(first+count-333)
        mix = self.mix(recording, start, duration)
        self.assertEqual(recording.reads, [(first, first+count)])
        self.assertEqual(mix.shape, (count, 2))
        self.assertFalse(np.any(mix))


class DialogueCaptionClockTests(unittest.TestCase):
    """Authored placeholder words and numeric timelines; no audio or ASR."""

    def scenario(self):
        plan = [dict(src=0, s=0., span=.4, dur=.4, t0=0.),
                dict(src=1, s=10., span=1., dur=1.5, t0=.4, dialogue=True),
                dict(src=2, s=0., span=.6, dur=.6, t0=1.9)]
        ans = [dict(words=[dict(s=.1, e=.2, w='unused')]),
               dict(words=[dict(s=9.985, e=9.995, w='trimmed'),
                           dict(s=9.985, e=10.25, w='alpha'),
                           dict(s=10.30, e=10.65, w='bravo'),
                           dict(s=10.959, e=11.05, w='gamma')]),
               dict(words=[dict(s=.05, e=.3, w='unused')])]
        return plan, ans

    def seconds(self, value):
        h, m, s = value.split(':')
        return 3600*int(h)+60*int(m)+float(s)

    def dialogue_events(self, editor, plan, ans, style, mode='montage'):
        import re
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'captions.ass'
            editor.build_ass(path, plan, ans, '', True, sum(p['dur'] for p in plan), mode=mode, cap_style=style)
            events = []
            for line in path.read_text(encoding='utf-8').splitlines():
                if line.startswith('Dialogue:'):
                    fields = line.split(',', 9)
                    text = re.sub(r'\{[^}]*\}', '', fields[9]).replace('\\N', ' ')
                    events.append((self.seconds(fields[1]), self.seconds(fields[2]), text))
            return events

    def test_retimed_words_cannot_leak_before_or_after_their_audible_shot(self):
        import editor_ai as editor
        plan, ans = self.scenario()
        original = [dict(w) for w in ans[1]['words']]
        mapped = editor._mapped_words(plan, ans, only_dialogue=True)
        self.assertEqual([x[2] for x in mapped], ['ALPHA', 'BRAVO', 'GAMMA'])
        self.assertEqual(mapped[0][0], .4)
        self.assertAlmostEqual(mapped[1][0], .4+(.30*1.5))
        self.assertAlmostEqual(mapped[1][1], .4+(.65*1.5))
        self.assertAlmostEqual(mapped[-1][1], 1.9)
        self.assertTrue(all(.4 <= a < b <= 1.9 for a,b,_,_ in mapped))
        self.assertEqual(ans[1]['words'], original)
        # Fast linear retiming must likewise stay within the same shot;
        # neither the 20 ms trim tolerance nor the 80 ms display floor may
        # leak into the preceding or following source interval.
        plan[1].update(dur=.5)
        fast = editor._mapped_words(plan, ans, only_dialogue=True)
        self.assertEqual([x[2] for x in fast], ['ALPHA', 'BRAVO', 'GAMMA'])
        self.assertTrue(all(.4 <= a < b <= .9 for a,b,_,_ in fast))
        self.assertAlmostEqual(fast[1][0], .4+.30*.5)

    def test_both_caption_styles_keep_the_text_inside_dialogue_not_montage(self):
        import editor_ai as editor
        plan, ans = self.scenario()
        for style in ('cinematic', 'classic'):
            with self.subTest(style=style):
                events = self.dialogue_events(editor, plan, ans, style)
                self.assertTrue(events)
                self.assertTrue(all(.4 <= a < b <= 1.9 for a,b,_ in events), events)
                content = ' '.join(x[2] for x in events)
                for word in ('ALPHA', 'BRAVO', 'GAMMA'):
                    self.assertIn(word, content)
                self.assertNotIn('TRIMMED', content)
                self.assertNotIn('UNUSED', content)

    def test_classic_groups_cannot_preannounce_other_shots_words(self):
        import editor_ai as editor
        plan = [dict(src=0, s=4., span=1., dur=1., t0=0., dialogue=True),
                dict(src=1, s=8., span=.6, dur=.6, t0=1., dialogue=True)]
        ans = [dict(words=[dict(s=4.7,e=4.95,w='first')]),
               dict(words=[dict(s=8.02,e=8.24,w='second')])]
        events = self.dialogue_events(editor, plan, ans, 'classic', mode='talk')
        self.assertEqual(len(events), 2)
        self.assertIn('FIRST', events[0][2])
        self.assertNotIn('SECOND', events[0][2])
        self.assertLessEqual(events[0][1], 1.)
        self.assertIn('SECOND', events[1][2])
        self.assertNotIn('FIRST', events[1][2])
        self.assertGreaterEqual(events[1][0], 1.)
        self.assertLessEqual(events[1][1], 1.6)

    def test_fractional_ass_bounds_and_short_tail_word_remain_scheduled(self):
        import editor_ai as editor
        first, dur = .4049, .501
        plan = [dict(src=0, s=0., span=first, dur=first, t0=0.),
                dict(src=1, s=2., span=dur, dur=dur, t0=first, dialogue=True),
                dict(src=2, s=0., span=.3, dur=.3, t0=first+dur)]
        for words in ([dict(s=1.99,e=2.2,w='alpha'), dict(s=2.43,e=2.6,w='gamma')],
                      [dict(s=2.43,e=2.6,w='gamma')]):
            ans = [dict(words=[]), dict(words=words), dict(words=[])]
            for style in ('cinematic', 'classic'):
                with self.subTest(style=style, word_count=len(words)):
                    events = self.dialogue_events(editor, plan, ans, style)
                    self.assertTrue(events)
                    self.assertTrue(all(.41 <= a < b <= .90 for a,b,_ in events), events)
                    self.assertIn('GAMMA', ' '.join(text for _,_,text in events))
                    if len(words)==2:
                        self.assertEqual(events[0][0], .41)


class SoundEffectOptOutTests(unittest.TestCase):
    """Numeric options and silent effect mocks, never actual generated sound."""

    def mix(self, phrase, with_music):
        from contextlib import ExitStack
        from unittest.mock import patch
        import editor_ai as editor
        opts = editor.parse_opts(phrase)
        duration = 2.
        plan = [dict(src=0,t0=0.,s=0.,dur=1.5,span=1.5,sfx='hit'),
                dict(src=0,t0=1.5,s=1.5,dur=.5,span=.5,sfx='whoosh',is_drop=True)]
        music = (dict(start=0., audio=np.zeros((round(duration*editor.SR),2),np.float32))
                 if with_music else None)
        with ExitStack() as stack:
            stack.enter_context(patch.dict(editor.AUDIO_EXTRAS,{'sfx':bool(opts.get('sfx')),'bed':False}))
            effects = [stack.enter_context(patch.object(editor,name,return_value=np.zeros((480,2),np.float32)))
                       for name in ('synth_hit','synth_whoosh','synth_riser','synth_sub')]
            mix = editor.build_audio(plan,['silent.mp4'],[dict(has_audio=False)],music,'montage',duration,
                                     np.random.default_rng(42),outro=False,drop_fx=True)
        self.assertEqual(mix.shape,(round(duration*editor.SR),2))
        self.assertFalse(np.any(mix))
        return opts, [x.call_count for x in effects]

    def test_explicit_no_sfx_never_enables_any_effect_even_on_drop(self):
        for phrase in ('no sfx','without sfx','no whoosh','without whooshes','no sound effects',
                       'without sound effects','no effects-sound','sfx off','sfx=false','nosfx'):
            with self.subTest(phrase=phrase):
                for with_music in (False,True):
                    opts, calls = self.mix('original 8s '+phrase, with_music)
                    self.assertIs(opts.get('sfx'),False)
                    self.assertTrue(opts.get('original'))
                    self.assertEqual(calls,[0,0,0,0])
                    self.assertNotIn('topic',opts)

    def test_explicit_negative_can_never_be_reenabled_by_positive_effect_token(self):
        for phrase in ('no sfx sfx','sfx no sfx','whoosh without sound effects','sfx off whoosh'):
            with self.subTest(phrase=phrase):
                opts, calls = self.mix('8s '+phrase, True)
                self.assertIs(opts.get('sfx'),False)
                self.assertEqual(calls,[0,0,0,0])

    def test_positive_opt_in_and_artist_or_hook_text_not_reinterpreted(self):
        import editor_ai as editor
        for phrase in ('sfx','whoosh','effects-sound'):
            opts,calls = self.mix('8s '+phrase,True)
            self.assertIs(opts.get('sfx'),True)
            self.assertEqual(calls,[1,1,1,1])
        opts = editor.parse_opts('8s song: Artist - No SFX')
        self.assertEqual(opts['song'],'Artist - No SFX')
        self.assertNotIn('sfx',opts)
        opts = editor.parse_opts('8s "no sfx"')
        self.assertEqual(opts['hook'],'no sfx')
        self.assertNotIn('sfx',opts)
        name,rest = editor.person_from_text('Driver edit without whoosh 8s')
        self.assertEqual(name,'Driver')
        self.assertIs(editor.parse_opts(rest)['sfx'],False)


class DialogueEffectPriorityTests(unittest.TestCase):
    """Numeric detector envelopes and all-zero mocked media, no generated sound."""

    def test_numeric_voice_envelope_preserves_attack_release_and_silent_gaps(self):
        import editor_ai as e
        hop = e.SR // 100
        rms = np.r_[np.zeros(50), np.full(100, 0.08), np.zeros(200)]
        duck = e._speech_duck_from_rms(rms, len(rms) * hop, hop)
        self.assertEqual(duck[0], 0.)
        self.assertEqual(duck[int(.4 * e.SR)], 0.)
        self.assertGreater(float(duck[e.SR]), .999)
        self.assertGreater(float(duck[int(1.55 * e.SR)]), .8)
        self.assertLess(float(duck[-1]), .01)
        self.assertTrue(np.all((duck >= 0.) & (duck <= 1.)))
        self.assertLess(float(np.max(abs(np.diff(duck)))), .001)
        self.assertFalse(np.any(e._speech_duck_curve(np.zeros((e.SR, 2), np.float32))))

    def test_all_four_opted_in_effects_use_the_foreground_gain(self):
        import editor_ai as e
        from unittest.mock import patch
        sr = e.SR
        total = 4.
        N = int(total * sr) + sr // 5
        plan = [dict(src=0, t0=0., s=0., dur=1., span=1., dialogue=True),
                dict(src=0, t0=1., s=1., dur=2., span=2., dialogue=True, sfx='whoosh'),
                dict(src=0, t0=3., s=3., dur=1., span=1., dialogue=True, sfx='hit', is_drop=True)]
        # Feed measured RMS evidence only, not a synthesized speech signal.
        rms = np.r_[np.zeros(20), np.full(340, .08), np.zeros(60)]
        duck = e._speech_duck_from_rms(rms, N, sr // 100)
        expected = (1 - (.62 / .85) * duck).astype(np.float32)
        zero = lambda dur: np.zeros((int(dur * sr), 2), np.float32)
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': True, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=zero(3)), \
             patch.object(e, '_speech_duck_curve', return_value=duck), \
             patch.object(e, 'synth_whoosh', return_value=zero(.4)), \
             patch.object(e, 'synth_hit', return_value=zero(.5)), \
             patch.object(e, 'synth_riser', return_value=zero(2.2)), \
             patch.object(e, 'synth_sub', return_value=zero(1.3)), \
             patch.object(e, '_add_sound_effect', wraps=e._add_sound_effect) as add:
            out = e.build_audio(plan, ['silent'], [{'has_audio': True}],
                                {'start': 0., 'audio': zero(total + .2)}, 'montage', total,
                                np.random.default_rng(1), breaks=[(2.8, 3.)], outro=False, drop_fx='hard')
        self.assertEqual(len(add.call_args_list), 4)
        offsets = []
        for call in add.call_args_list:
            offsets.append(call.args[2])
            env = call.kwargs.get('speech_gain', call.args[4] if len(call.args) > 4 else None)
            np.testing.assert_array_equal(env, expected)
            self.assertLess(float(env[int(2 * sr)]), .28)
        self.assertEqual(offsets, [int((2.8-2.2)*sr), int(3*sr),
                                   int((1-.7*.4)*sr), int(3*sr)])
        self.assertEqual(out.shape, (4 * sr, 2))
        self.assertFalse(np.any(out))
        self.assertAlmostEqual(float(expected[2*sr]), .23/.85, places=5)

    def test_effect_gain_uses_edit_clock_after_preroll_and_tail_clipping(self):
        import editor_ai as e
        gains = []
        class GainSpy(np.ndarray):
            def __mul__(self, value):
                gains.append(np.asarray(value).copy())
                return super().__mul__(value)
        zero = np.zeros((6, 2), np.float32).view(GainSpy)
        mix = np.zeros((8, 2), np.float32)
        priority = np.linspace(.27, 1., len(mix), dtype=np.float32)
        e._add_sound_effect(mix, zero, -2, .5, priority)
        e._add_sound_effect(mix, zero, 6, .5, priority)
        e._add_sound_effect(mix, zero, 9, .5, priority)
        self.assertEqual(len(gains), 2)
        np.testing.assert_array_equal(gains[0], .5 * priority[0:4, None])
        np.testing.assert_array_equal(gains[1], .5 * priority[6:8, None])
        self.assertFalse(np.any(mix))

    def test_original_only_dialogue_windows_are_not_all_source_sound(self):
        import editor_ai as e
        from unittest.mock import patch
        sr = e.SR
        plan = [dict(src=0, t0=0., s=0., dur=1., span=1., sfx='whoosh'),
                dict(src=1, t0=1., s=1., dur=1., span=1., dialogue=True, sfx='hit'),
                dict(src=2, t0=2., s=0., dur=1., span=1., dialogue=True)]
        infos = [{'has_audio': True}, {'has_audio': True}, {'has_audio': False}]
        load = np.zeros((sr + 1000, 2), np.float32)
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': True, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=load), \
             patch.object(e, '_speech_duck_curve', wraps=e._speech_duck_curve) as curve, \
             patch.object(e, 'synth_hit', return_value=np.zeros((100, 2), np.float32)), \
             patch.object(e, 'synth_whoosh', return_value=np.zeros((100, 2), np.float32)), \
             patch.object(e, '_add_sound_effect', wraps=e._add_sound_effect) as add:
            for mode in ('montage', 'talk'):
                out = e.build_audio(plan, ['silent']*3, infos, None, mode, 3., np.random.default_rng(2))
                self.assertFalse(np.any(out))
                self.assertEqual(curve.call_args.args[1], [(sr, 2*sr)] if mode=='montage' else None)
                self.assertEqual(add.call_args.args[3], 1.)
                np.testing.assert_array_equal(add.call_args.args[4], np.ones(3*sr+sr//5))
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': False, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=load), \
             patch.object(e, '_speech_duck_curve', side_effect=AssertionError('unneeded sidechain')), \
             patch.object(e, 'synth_hit', side_effect=AssertionError('unrequested effect')), \
             patch.object(e, 'synth_whoosh', side_effect=AssertionError('unrequested effect')):
            out=e.build_audio(plan, ['silent']*3, infos, None, 'montage', 3., np.random.default_rng(2))
            self.assertFalse(np.any(out))

    def test_talk_without_music_retains_requested_gain_in_gaps_and_ducks_speech(self):
        import editor_ai as e
        from unittest.mock import patch
        sr=e.SR
        N=2*sr+sr//5
        plan=[dict(src=0,t0=0.,s=0.,dur=1.,span=1.,sfx='hit'),
              dict(src=0,t0=1.,s=1.,dur=1.,span=1.,sfx='hit')]
        duck=e._speech_duck_from_rms(np.r_[np.zeros(50),np.full(150,.08),np.zeros(20)],N,sr//100)
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': True, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=np.zeros((sr+1000,2),np.float32)), \
             patch.object(e, '_speech_duck_curve', return_value=duck), \
             patch.object(e, 'synth_hit', return_value=np.zeros((sr//2,2),np.float32)), \
             patch.object(e, '_add_sound_effect', wraps=e._add_sound_effect) as add:
            out=e.build_audio(plan,['silent'],[{'has_audio':True}],None,'talk',2.,np.random.default_rng(2))
        self.assertEqual(add.call_count,2)
        self.assertEqual(add.call_args_list[0].args[3],1.)
        g=add.call_args_list[0].args[4]
        self.assertEqual(g[0],1.)
        self.assertAlmostEqual(float(g[sr]),.08/.30,places=4)
        self.assertFalse(np.any(out))


class GlobalBreakFrameClock(unittest.TestCase):
    """Decode the actual CFR pictures; soundtrack input is entirely silent."""

    def test_fractional_boundaries_ramp_and_card_use_emitted_break_clock(self):
        from unittest import mock
        import editor_ai as e
        from studio import competition,timing
        import copy
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/'visual.mp4'
            grid=np.tile(np.array([100,180],np.uint8),(64,32))
            frames=np.repeat(grid[None,:,:,None],90,axis=0).repeat(3,3)
            subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','64x64',
                            '-r','30','-i','-','-an','-c:v','libx264','-pix_fmt','yuv420p',str(src)],
                           input=frames.tobytes(),check=True)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
                            '-t','2.175','-c:a','aac',str(root/'audio_master.m4a')],check=True)
            infos=[e.media_info(src)]
            base=[e.shot(0,0,.518,t0=0.,no_track=True,zi=0.),
                  e.shot(0,.8,.957,t0=.518,no_track=True,zi=0.),
                  e.shot(0,2.,.7,t0=1.475,no_track=True,zi=0.)]
            self.assertEqual(timing.frame_counts([p['dur'] for p in base],30),[16,28,21])
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            breaks=[(1.025,1.475)]
            hashes=[]
            for kind in ('linear','ramp','card'):
                with self.subTest(kind=kind):
                    plan=copy.deepcopy(base)
                    if kind=='ramp':
                        plan[1].update(ramp=True,span=plan[1]['dur']*e.ramp_avg())
                    elif kind=='card':
                        plan[1].update(card=True)
                    out=root/f'{kind}.mp4'
                    with mock.patch.multiple(e,W=64,H=64,FPS=30,_ENC='libx264'), \
                         mock.patch.dict(os.environ,EDITOR_RIFE='off'), \
                         mock.patch.object(e,'master_audio',return_value='audio_master.m4a'):
                        e.render(plan,[str(src)],infos,root,'silent.wav',None,out,dict(style),'crop',None,None,breaks)
                    decoded=np.frombuffer(competition.decode_video(str(out)),np.uint8).reshape(-1,54,96)
                    self.assertEqual(len(decoded),65)
                    expected=[k for k in range(len(decoded)) if 1.025<=k/30<1.475]
                    self.assertEqual(expected,list(range(31,45)))
                    self.assertEqual(np.flatnonzero(decoded.mean((1,2))<20).tolist(),expected)
                    m=competition.inspect_render(dict(path=str(out),fps=30,duration=2.175,timeline=plan,
                                                     qc={},intentional_silence=True))
                    hashes.append(m['audio_hash'])
                    self.assertTrue(m['silent'])
                    self.assertEqual(m['frames'],65)
            self.assertEqual(len(set(hashes)),1)  # visual-only clock leaves exact decoded silence alone
            # Compare the same intentional card and its existing FFmpeg ASS
            # overlay, with and without the requested break. The picture is
            # dimmed underneath; the subtitle timing and visibility are not.
            (root/'check.ass').write_text("""[Script Info]
ScriptType: v4.00+
PlayResX: 64
PlayResY: 64
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,11,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,2,2,2,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.60,0:00:01.40,Default,,0,0,0,,TEST
""",encoding='utf-8')
            outputs=[]
            for i,intervals in enumerate(([],breaks)):
                plan=copy.deepcopy(base);plan[1].update(card=True)
                out=root/f'caption-{i}.mp4'
                with mock.patch.multiple(e,W=64,H=64,FPS=30,_ENC='libx264'), \
                     mock.patch.dict(os.environ,EDITOR_RIFE='off'), \
                     mock.patch.object(e,'master_audio',return_value='audio_master.m4a'):
                    e.render(plan,[str(src)],infos,root,'silent.wav','check.ass',out,dict(style),'crop',None,None,intervals)
                outputs.append(np.frombuffer(competition.decode_video(str(out)),np.uint8).reshape(-1,54,96))
            untouched,interrupted=outputs
            self.assertEqual((len(untouched),len(interrupted)),(65,65))
            outside=[k for k in range(65) if not 1.025<=k/30<1.475]
            unchanged=float(np.abs(untouched[outside].astype(float)-interrupted[outside]).mean())
            self.assertLess(unchanged,2.)
            # This is a pixel-readability guard, not OCR or human judgment.
            # At 1.133s the ASS text is still visibly bright in the same
            # pixels, even though its card background is now dimmed.
            a,b=untouched[34]>190,interrupted[34]>190
            self.assertGreater(int(a.sum()),5)
            iou=float((a&b).sum()/(a|b).sum())
            self.assertGreater(iou,.8)
            before,after=float(np.median(untouched[34])),float(np.median(interrupted[34]))
            self.assertLess(after,.2*before)
            print(f"Card break: outside mean pixel error={unchanged:.3f}; subtitle mask IoU={iou:.3f}; "
                  f"background median={before:.1f}->{after:.1f}")
