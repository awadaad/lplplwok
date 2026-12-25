"""Candidate failure and optional-repair recovery using disposable files."""
from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import competition
from studio.speech import Cancelled


def metrics(weak=None):
    return dict(soundtrack=dict(verified=True),watch=dict(joins=[],weak=weak,mean_cost=.1),
                faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},
                frames=90,silent=False,av_length_gap_s=0,video_error_s=0,
                over_full_scale=0,near_static_s=[])


class RecoveryTests(unittest.TestCase):
    def run_competition(self, failures=(), repair=None, inspect=None, count=3):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temp)
        self.enterContext(mock.patch.dict(os.environ, {'EDITOR_CANDIDATES':str(count), 'EDITOR_REPAIR':'1'}))
        self.enterContext(mock.patch.object(competition, 'inspect_render', return_value=inspect or metrics()))
        self.enterContext(mock.patch.object(competition, 'refresh'))
        def render(srcs,settings,progress,work,**kw):
            if kw['seed'] in failures:
                raise OSError('fixture failure')
            work.mkdir()
            kw['out_path'].write_bytes(f"candidate {kw['seed']}".encode())
            return dict(path=kw['out_path'],mode='montage',timeline=[],excerpt={},music=True,
                        pace=.5, _preview=lambda path:path, _revise=repair, transitions={})
        return root, render

    def test_first_and_middle_failures_preserve_later_success(self):
        root, render = self.run_competition(failures=(0, 1))
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='auto',preview=False),None,root)
        self.assertEqual(Path(result['path']).read_bytes(),b'candidate 2')
        self.assertEqual(result['competition']['winner'],2)
        self.assertEqual(result['competition']['failed_trials'],[
            dict(trial=1,error_type='OSError'),dict(trial=2,error_type='OSError')])
        with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
            self.assertEqual(db.execute('select trial,chosen from trials').fetchall(),[(2,1)])
            self.assertEqual(db.execute('select trial from trial_failures order by trial').fetchall(),[(0,),(1,)])

    def test_failure_between_successes_compares_without_index_mismatch(self):
        root, render = self.run_competition(failures=(1,))
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)
        self.assertEqual(result['competition']['trials'],2)
        self.assertEqual(result['competition']['winner'],0)

    def test_first_failure_then_two_successes_can_compare(self):
        root, render = self.run_competition(failures=(0,))
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)
        self.assertEqual(result['competition']['trials'],2)
        self.assertEqual(result['competition']['winner'],1)

    def test_all_fail_propagates_final_error(self):
        root, render = self.run_competition(failures=(0,1,2))
        with self.assertRaisesRegex(OSError,'fixture failure'):
            competition.compete(render,None,root,root,[],dict(ai=False,pace='auto',preview=False),None,root)
        with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
            self.assertEqual(db.execute('select count(*) from trial_failures').fetchone()[0],3)

    def test_failed_optional_repair_keeps_original(self):
        def repair(_):
            raise OSError('fixture repair failure')
        weak = dict(index=1,time_s=1,kind='zoom')
        root, render = self.run_competition(repair=repair,inspect=metrics(weak),count=1)
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)
        self.assertEqual(Path(result['path']).read_bytes(),b'candidate 0')
        self.assertFalse(result['competition']['revision']['accepted'])
        with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
            self.assertIn('OSError',db.execute('select report from trials').fetchone()[0])

    def test_cancellation_during_repair_propagates(self):
        def repair(_):
            raise Cancelled()
        root, render = self.run_competition(repair=repair,inspect=metrics(dict(index=1,time_s=1,kind='zoom')),count=1)
        with self.assertRaises(Cancelled):
            competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)


if __name__ == '__main__':
    unittest.main()


class PreviewAudioBoundaryTests(unittest.TestCase):
    """All-zero decoder fixtures and metadata only; no musical audio."""

    def scenario(self, root, defect):
        import hashlib
        from fractions import Fraction
        import subprocess
        audio = bytes(48000*2*4)
        frames = bytes(30*96*54)
        selected = dict(metrics(), audio_hash=hashlib.sha256(audio).hexdigest(),frames=30,
                        soundtrack=dict(verified=False),silent=True,intentional_silence=True)
        def render(srcs,settings,progress,work,**kw):
            work.mkdir()
            kw['out_path'].write_bytes(b'verified HQ fixture')
            def preview(path):
                out = work/'preview.mp4'; out.write_bytes(b'preview fixture')
                return out
            return dict(path=kw['out_path'],mode='montage',timeline=[],excerpt={},music=False,
                        pace=.5,_preview=preview)
        def decode_audio(path):
            if Path(path).name == 'preview.mp4':
                if defect=='missing audio':
                    raise subprocess.CalledProcessError(1,'mock decoder')
                if defect=='short audio':
                    return audio[:-8]
            return audio
        def decode_video(path):
            if defect=='short video' and Path(path).name=='preview.mp4':
                return frames[:-96*54]
            return frames
        def clock(path):
            if defect=='shifted clock' and Path(path).name=='preview.mp4':
                return Fraction(1,20), Fraction(1), Fraction(1)
            if defect=='long audio clock' and Path(path).name=='preview.mp4':
                return Fraction(0), Fraction(1015,1000), Fraction(1)
            return Fraction(0), Fraction(1), Fraction(1)
        stack = self.enterContext(__import__('contextlib').ExitStack())
        stack.enter_context(mock.patch.dict(os.environ,EDITOR_CANDIDATES='1',EDITOR_REPAIR='0'))
        stack.enter_context(mock.patch.object(competition,'refresh'))
        stack.enter_context(mock.patch.object(competition,'inspect_render',return_value=selected))
        stack.enter_context(mock.patch.object(competition,'decode_audio',side_effect=decode_audio,create=True))
        stack.enter_context(mock.patch.object(competition,'decode_video',side_effect=decode_video))
        stack.enter_context(mock.patch.object(competition,'stream_clock',side_effect=clock,create=True))
        def geometry(path):
            if Path(path).name=='preview.mp4':return (720,1280) if defect=='wrong geometry' else (1280,720)
            return 1920,1080
        stack.enter_context(mock.patch.object(competition,'preview_video_geometry',side_effect=geometry))
        return render

    def test_bad_telegram_preview_cannot_inherit_master_audio_verification(self):
        for defect in ('missing audio','short audio','short video','shifted clock','long audio clock','wrong geometry'):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as td:
                root=Path(td)
                render=self.scenario(root,defect)
                result=competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',original=True),None,root)
                self.assertTrue(os.path.samefile(result['preview'],result['path']))
                self.assertEqual(Path(result['path']).read_bytes(),b'verified HQ fixture')
                self.assertTrue(result['competition']['metrics']['intentional_silence'])
                self.assertEqual(result['competition']['preview_delivery']['status'],'verified HQ fallback')
                self.assertEqual(result['preview_geometry'],dict(width=1920,height=1080,
                    sha256=__import__('hashlib').sha256(b'verified HQ fixture').hexdigest()))
                self.assertFalse(result['degraded'])

    def test_verified_silent_preview_stays_the_preview_not_hq_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            render=self.scenario(root,'none')
            result=competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',original=True),None,root)
            self.assertEqual(Path(result['preview']).name,'preview.mp4')
            self.assertEqual(Path(result['preview']).read_bytes(),b'preview fixture')
            self.assertEqual(result['competition']['preview_delivery']['status'],'preserved selected HQ audio and clock')
            self.assertEqual(result['preview_geometry'],dict(width=1280,height=720,
                sha256=__import__('hashlib').sha256(b'preview fixture').hexdigest()))
            self.assertFalse(result['degraded'])

    def test_over_limit_hq_is_preserved_when_invalid_preview_cannot_be_sent(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            render=self.scenario(root,'missing audio')
            destination=root/'selected.mp4'
            with mock.patch.object(competition,'PREVIEW_SAFE_BYTES',1,create=True):
                with self.assertRaisesRegex(Exception,'HQ.*saved'):
                    competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',original=True),None,root,out_path=destination)
            self.assertEqual(destination.read_bytes(),b'verified HQ fixture')

    def test_preview_geometry_probe_and_file_race_are_pure_transport_controls(self):
        import hashlib,json
        from fractions import Fraction
        import subprocess
        rows=dict(streams=[dict(codec_type='audio'),dict(codec_type='video',width=1280,height=720)])
        with mock.patch.object(subprocess,'check_output',return_value=json.dumps(rows).encode()) as probe:
            self.assertEqual(competition.preview_video_geometry('fixture.mp4'),(1280,720))
            self.assertNotIn('-count_frames',probe.call_args.args[0])
        invalid=[dict(rows,streams=[dict(codec_type='video',width=True,height=720)]),
                 dict(rows,streams=[dict(codec_type='video',width=1280,height=720),dict(codec_type='video',width=1280,height=720)]),
                 dict(rows,streams=[dict(codec_type='video',width=1280,height=720,disposition={'attached_pic':1})]),
                 dict(rows,streams=[dict(codec_type='video',width=1280,height=720,side_data_list=[dict(rotation=90)])])]
        for packet in invalid:
            with mock.patch.object(subprocess,'check_output',return_value=json.dumps(packet).encode()):
                with self.assertRaises(ValueError):competition.preview_video_geometry('fixture.mp4')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);master=root/'master.mp4';preview=root/'preview.mp4'
            master.write_bytes(b'fake master');preview.write_bytes(b'fake preview')
            clock=(Fraction(0),Fraction(1),Fraction(1));audio=bytes(16);frame=bytes(96*54)
            expected=dict(audio_hash=hashlib.sha256(audio).hexdigest(),frames=1)
            def race(path):
                if path==master:return 1920,1080
                preview.write_bytes(b'changed after decoded verification')
                return 1280,720
            with mock.patch.multiple(competition,decode_audio=mock.Mock(return_value=audio),
                    decode_video=mock.Mock(return_value=frame),stream_clock=mock.Mock(return_value=clock),
                    preview_video_geometry=mock.Mock(side_effect=race)):
                with self.assertRaisesRegex(ValueError,'Artifact changed'):
                    competition.verify_preview(master,preview,expected)

    def test_silent_real_preview_preserves_audio_stream_clock_and_count(self):
        import hashlib,json,subprocess
        import numpy as np
        from fractions import Fraction
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); master=root/'master.mp4'; preview=root/'preview.mp4'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','lavfi','-i','color=c=black:s=96x64:r=30:d=1.03',
                '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','1.03','-c:v','libx264',
                '-c:a','aac','-b:a','320k',str(master)],check=True)
            editor.make_preview(str(master),str(preview),1.03,size=(96,64))
            def measured(path):
                audio=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),
                    '-map','0:a:0','-ar','48000','-ac','2','-f','f32le','-'])
                self.assertLessEqual(float(np.abs(np.frombuffer(audio,'<f4')).max()),1e-8)
                data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
                    'stream=codec_type,start_pts,duration_ts,time_base','-of','json',str(path)]))
                streams={s['codec_type']:s for s in data['streams']}
                v,a=streams['video'],streams['audio']
                base=lambda s:Fraction(s['time_base'])
                clock=(int(a['start_pts'])*base(a)-int(v['start_pts'])*base(v),
                       int(a['duration_ts'])*base(a),int(v['duration_ts'])*base(v))
                return (len(audio)//8,hashlib.sha256(audio).hexdigest(),clock,
                        len(competition.decode_video(str(path)))//(96*54))
            expected=measured(master)
            self.assertEqual(expected,measured(preview))
            geometry=competition.verify_preview(master,preview,dict(audio_hash=expected[1],frames=expected[3]))
            self.assertEqual(geometry,dict(width=64,height=42,sha256=hashlib.sha256(preview.read_bytes()).hexdigest()))


class ExactExcerptIdentityTests(unittest.TestCase):
    """Individually valid local checkpoint identities, all-zero mock reference only."""

    @staticmethod
    def fixture(root):
        import hashlib
        import numpy as np
        from studio import checkpoints
        wd=root/'job';wd.mkdir()
        source=root/'source.mp4';source.write_bytes(b'visual fixture')
        recordings=[root/k/'same title.wav' for k in ('a','b')]
        for i,p in enumerate(recordings):
            p.parent.mkdir();p.write_bytes(f'authorized dummy file {i}'.encode())
        ref=np.zeros((48000,2),np.float32)
        digest=hashlib.sha256(ref.tobytes()).hexdigest()
        opts=dict(ai=False,pace='fast',preview=False,song='same title')
        cp=checkpoints.Checkpoint(wd/'checkpoints','a'*32,'engine')
        store=checkpoints.CandidateStore(cp,'request',wd,[source],opts,0,'title',None,recordings,{})
        def result(i,recording,start,payload):
            work=wd/f'trial_{i}';work.mkdir(exist_ok=True)
            master=work/'candidate.mp4';master.write_bytes(payload)
            return dict(path=str(master),fps=30,duration=1.,mode='montage',music=True,
                        sound={'title':'same title'},pace=.5,timeline=[],qc={'notes':[]},w=360,h=640,
                        _music_path=str(recording),_reference=ref,_preview=lambda path:path,
                        excerpt=dict(start_sample=start,samples=len(ref),sha256=digest))
        return wd,source,recordings,opts,store,ref,result

    @staticmethod
    def report(cost):
        # Numerical mocked comparison; it is not an assertion that the
        # silent placeholder constitutes a real verified recording.
        m=metrics();m['watch']['mean_cost']=cost;m['lufs']=-12.
        return m

    def test_stale_restored_identity_or_range_rerenders_with_the_original_lock(self):
        for defect in ('recording','offset','both'):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as d:
                root=Path(d);wd,source,(a,b),opts,store,ref,make=self.fixture(root)
                store.save(0,make(0,a,4,b'original checkpoint'),dict(pace='fast'))
                alt=b if defect in ('recording','both') else a
                offset=48004 if defect in ('offset','both') else 4
                store.save(1,make(1,alt,offset,b'stale valid checkpoint'),dict(pace='fast'))
                loader=mock.Mock(return_value=ref)
                renders=[]
                def render(srcs,settings,progress,work,**kw):
                    renders.append((kw['music_path'],settings['_locked_start']))
                    self.assertEqual(settings['_locked_sound'],{'title':'same title'})
                    self.assertEqual(Path(kw['music_path']).resolve(),a.resolve())
                    self.assertEqual(round(settings['_locked_start']*48000),4)
                    return make(1,a,4,b'rerendered exact lock')
                with mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                     mock.patch.object(competition,'inspect_render',side_effect=[self.report(.3),self.report(.1)]), \
                     mock.patch.object(competition,'refresh'):
                    final=competition.compete(render,None,root,root,[str(source)],opts,None,wd,meta_title='title',
                                              candidate_store=store,reference_loader=loader,preview_factory=lambda *a:None)
                self.assertEqual(len(renders),1)
                self.assertEqual(final['competition']['winner'],1)
                self.assertEqual(final['competition']['resumed_trials'],[0])
                self.assertEqual(final['excerpt']['start_sample'],4)
                self.assertEqual(Path(final['path']).read_bytes(),b'rerendered exact lock')
                recovered,_=store.load(1,loader,lambda *a:None)
                self.assertEqual(Path(recovered['_music_path']).resolve(),a.resolve())
                self.assertEqual(recovered['excerpt'],final['excerpt'])
                self.assertNotIn('_music_path',final)
                import json
                def strings(value):
                    if isinstance(value,str):yield value
                    elif isinstance(value,dict):
                        for item in value.values():yield from strings(item)
                    elif isinstance(value,list):
                        for item in value:yield from strings(item)
                with closing(sqlite3.connect(root/'trials.sqlite3')) as db:
                    reports=[json.loads(raw) for raw, in db.execute('select report from trials')]
                self.assertFalse(any(str(p) in item for item in strings(reports) for p in (a,b)))

    def test_same_legitimate_restored_excerpt_stays_restored_not_rendered(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);wd,source,(a,b),opts,store,ref,make=self.fixture(root)
            for i in range(2):
                store.save(i,make(i,a,4,f'legitimate {i}'.encode()),dict(pace='fast'))
            render=mock.Mock(side_effect=AssertionError('legitimate checkpoint must be reused'))
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                 mock.patch.object(competition,'inspect_render',side_effect=[self.report(.3),self.report(.1)]), \
                 mock.patch.object(competition,'refresh'):
                final=competition.compete(render,None,root,root,[str(source)],opts,None,wd,meta_title='title',
                                          candidate_store=store,reference_loader=mock.Mock(return_value=ref),
                                          preview_factory=lambda *a:None)
            render.assert_not_called()
            self.assertEqual(final['competition']['resumed_trials'],[0,1])
            self.assertEqual(Path(final['path']).read_bytes(),b'legitimate 1')
            self.assertEqual(final['excerpt']['start_sample'],4)

    def test_fresh_mismatch_cannot_win_with_identical_pcm_hash(self):
        for defect in ('recording','offset','sample_count','digest'):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as d:
                root=Path(d);wd,source,(a,b),opts,store,ref,make=self.fixture(root)
                def render(srcs,settings,progress,work,**kw):
                    if kw['seed']==0:
                        return make(0,a,4,b'original')
                    self.assertEqual(Path(kw['music_path']).resolve(),a.resolve())
                    self.assertEqual(round(settings['_locked_start']*48000),4)
                    out=make(1,b if defect=='recording' else a,48004 if defect=='offset' else 4,b'mismatched')
                    if defect=='sample_count':out['excerpt']['samples']+=1
                    if defect=='digest':out['excerpt']['sha256']='0'*64
                    return out
                with mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                     mock.patch.object(competition,'inspect_render',side_effect=[self.report(.3),self.report(.1)]) as inspect, \
                     mock.patch.object(competition,'refresh'):
                    final=competition.compete(render,None,root,root,[str(source)],opts,None,wd)
                self.assertEqual(inspect.call_count,1)
                self.assertEqual(final['competition']['winner'],0)
                self.assertEqual(final['competition']['failed_trials'],[dict(trial=2,error_type='ValueError')])
                self.assertEqual(Path(final['path']).read_bytes(),b'original')
                self.assertEqual(final['excerpt']['start_sample'],4)

    def test_path_alias_and_exact_sample_fields_have_strict_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);wd,source,(a,b),opts,store,ref,make=self.fixture(root)
            original=make(0,a,4,b'first')
            alias=dict(original,_music_path=str(a.parent/'..'/a.parent.name/a.name))
            self.assertTrue(competition.same_locked_excerpt(original,alias))
            for change in (dict(music=False),dict(_music_path=str(b)),dict(excerpt={}),
                           dict(excerpt=dict(original['excerpt'],start_sample=True)),
                           dict(excerpt=dict(original['excerpt'],samples=0))):
                self.assertFalse(competition.same_locked_excerpt(original,dict(original,**change)))


class VerifiedExcerptClockTests(unittest.TestCase):
    """Numeric receipts and inert identities; no generated or accessed music."""

    @staticmethod
    def fixture(root,start=12.,named_time=False):
        import hashlib
        root.mkdir(exist_ok=True)
        source=root/'source.mp4';source.write_bytes(b'visual identity')
        recording=root/'local-fixture.wav';recording.write_bytes(b'authorized recording identity')
        wd=root/'job';wd.mkdir()
        digest=hashlib.sha256(b'hypothetical verified excerpt receipt').hexdigest()
        sound=dict(title='fixture',source='authorized local library')
        if named_time:
            sound['section_reason']='requested timestamp'
        else:
            sound.update(section=start,section_evidence='rms-backed',metered=False,
                         why='RMS-backed alternate; measured power only',fit_confidence='low')
        def make(i,duration=6.,payload=None):
            work=wd/f'trial_{i}';work.mkdir(exist_ok=True)
            out=work/'candidate.mp4';out.write_bytes(payload or f'candidate {i}'.encode())
            return dict(path=str(out),fps=30,duration=duration,mode='montage',music=True,
                        sound=dict(sound),pace=.5,timeline=[],qc={'notes':[]},w=360,h=640,
                        _music_path=str(recording),_preview=lambda p:p,
                        excerpt=dict(start_sample=round(start*48000),samples=288000,sha256=digest))
        return wd,source,recording,make

    @staticmethod
    def measured(cost=.3,frames=180,**kw):
        report=metrics()
        report.update(frames=frames,lufs=-16.,av_length_gap_s=.008)
        report['watch']['mean_cost']=cost
        report.update(kw)
        return report

    def test_reduced_footage_lock_reaches_actual_planner_at_exact_receipt_length(self):
        import numpy as np
        import editor_ai as e
        for named_time in (False,True):
            with self.subTest(named_time=named_time), tempfile.TemporaryDirectory() as d:
                root=Path(d);start=4.125 if named_time else 12.
                wd,source,recording,make=self.fixture(root,start,named_time)
                duration=6./.9  # the montage's normal footage cap is six seconds
                info=dict(has_video=True,has_audio=False,duration=duration,w=640,h=480,fps=30.)
                analysis=dict(dur=duration,words=[],sents=[],lang=None,motion=np.zeros(4))
                opts=dict(ai=False,inspire=False,mode='montage',length=10.,pace='normal',
                          song='local-fixture',preview=False)
                if named_time:opts.update(song_from='time',song_at=start)
                def metadata():
                    d=30.;rms=np.full(int(d*2),-99.)
                    if named_time:rms[:]=-23.
                    else:rms[24:36]=-23.;rms[40:60]=-23.
                    beats=np.arange(0.,d,.5)
                    return dict(path=str(recording),dur=d,bpm=120.,period=.5,beats_abs=beats,
                        strength_abs=np.zeros(len(beats)),rms=rms,acc=None,drop_abs=None,
                        phrases_abs=np.array([]),downbeats_abs=np.array([]))
                seen=[]
                def render(srcs,settings,progress,work,**kw):
                    seen.append(settings['length'])
                    if kw['seed']==0:
                        # Hypothetical completed master receipt after the
                        # footage cap, not generated audio or a fake quality claim.
                        return make(0)
                    self.assertEqual(settings['_locked_start'],start)
                    self.assertEqual(kw['music_path'],str(recording))
                    with self.assertRaisesRegex(e.UserError,'controlled planning stop'):
                        e.render_candidate(srcs,settings,None,work,music_path=str(recording))
                    admitted=planner.call_args.args[3]
                    self.assertEqual((admitted['start'],admitted['L']),(start,6.))
                    if not named_time:
                        self.assertTrue(admitted['_unmetered_excerpt'])
                        self.assertFalse(len(admitted['beats']))
                        self.assertIsNone(admitted['drop'])
                    else:
                        self.assertEqual(settings['song_at'],4.125)
                        self.assertEqual(settings['_locked_sound']['section_reason'],'requested timestamp')
                    return make(1)
                with mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                     mock.patch.multiple(e,AI_MODE='off',set_format=mock.Mock(),media_info=mock.Mock(return_value=info),
                        analyze=mock.Mock(return_value=analysis),local_brief=mock.Mock(return_value={}),
                        reference_style=mock.Mock(return_value=None),subject_evidence=mock.Mock(return_value=('other','fixture')),
                        make_style=mock.Mock(side_effect=lambda *a,**kw:dict(shot=.5,slowmo=False)),
                        choose_edit_style=mock.Mock(return_value='fixture'),
                        automatic_music=mock.Mock(side_effect=AssertionError('unexpected replacement soundtrack')),
                        prepare_music=mock.Mock(side_effect=lambda *a,**kw:metadata())), \
                     mock.patch.dict(e.AI,{'ok':False}),mock.patch.dict(e.AUDIO_EXTRAS), \
                     mock.patch.object(e,'plan_montage',side_effect=e.UserError('controlled planning stop')) as planner, \
                     mock.patch.object(competition,'inspect_render',side_effect=[self.measured(.3),self.measured(.1)]), \
                     mock.patch.object(competition,'refresh'):
                    final=competition.compete(render,None,root,root,[str(source)],opts,None,wd)
                self.assertEqual(seen,[10.,6.])
                self.assertEqual(final['competition']['winner'],1)
                self.assertEqual(final['competition']['trials'],2)
                self.assertEqual(final['competition']['failed_trials'],[])
                self.assertEqual(final['excerpt']['start_sample'],round(start*48000))
                self.assertEqual(final['excerpt']['samples'],288000)
                self.assertEqual(final['duration'],6.)
                self.assertEqual(final['competition']['metrics']['frames'],180)

    def test_replay_duration_requires_audible_full_exact_decoded_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);wd,source,recording,make=self.fixture(root)
            leader=make(0)
            valid=self.measured()
            self.assertEqual(competition.verified_excerpt_clock(leader,valid),(180,30,288000))
            for broken in (dict(leader,excerpt=dict(leader['excerpt'],samples=287999)),
                           dict(leader,excerpt=dict(leader['excerpt'],samples=288001)),
                           dict(leader,duration=6.01),dict(leader,fps=True),
                           dict(leader,_music_path=None)):
                self.assertIsNone(competition.verified_excerpt_clock(broken,valid))
            for broken in (dict(valid,frames=181),dict(valid,frames=True),dict(valid,silent=True),
                           dict(valid,silent=None),dict(valid,soundtrack=dict(verified=False)),
                           dict(valid,soundtrack=dict(verified='true')),
                           dict(valid,av_length_gap_s=.09),dict(valid,lufs=-40.)):
                self.assertIsNone(competition.verified_excerpt_clock(leader,broken))

    def test_reject_fresh_same_excerpt_but_wrong_decoded_clock_or_silent_audio(self):
        for bad in (self.measured(.1,frames=181),self.measured(.1,silent=True)):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as d:
                root=Path(d);wd,source,recording,make=self.fixture(root)
                seen=[]
                def render(srcs,settings,progress,work,**kw):
                    seen.append(settings['length'])
                    return make(kw['seed'])
                with mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                     mock.patch.object(competition,'inspect_render',side_effect=[self.measured(.3),bad]), \
                     mock.patch.object(competition,'refresh'):
                    final=competition.compete(render,None,root,root,[str(source)],
                        dict(ai=False,pace='normal',preview=False,length=10.),None,wd)
                self.assertEqual(seen,[10.,6.])
                self.assertEqual(final['competition']['winner'],0)
                self.assertEqual(final['competition']['failed_trials'],[dict(trial=2,error_type='ValueError')])
                self.assertEqual(final['duration'],6.)

    def test_restored_candidate_clock_is_freshly_checked_and_rerendered_if_wrong(self):
        for mismatch in (False,True):
            with self.subTest(mismatch=mismatch),tempfile.TemporaryDirectory() as d:
                root=Path(d);wd,source,recording,make=self.fixture(root)
                store=mock.Mock()
                store.load.side_effect=[(make(0),dict(pace='normal')),(make(1),dict(pace='normal'))]
                render=mock.Mock(side_effect=lambda srcs,settings,progress,work,**kw:make(1,payload=b'exact rerender'))
                reports=[self.measured(.3),self.measured(.1,frames=181 if mismatch else 180)]
                if mismatch:reports.append(self.measured(.1))
                with mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                     mock.patch.object(competition,'inspect_render',side_effect=reports), \
                     mock.patch.object(competition,'refresh'):
                    final=competition.compete(render,None,root,root,[str(source)],
                        dict(ai=False,pace='normal',preview=False,length=10.),None,wd,candidate_store=store)
                self.assertEqual(final['competition']['winner'],1)
                if mismatch:
                    render.assert_called_once()
                    self.assertEqual(render.call_args.args[1]['length'],6.)
                    self.assertEqual(final['competition']['resumed_trials'],[0])
                    self.assertEqual(Path(final['path']).read_bytes(),b'exact rerender')
                else:
                    render.assert_not_called()
                    self.assertEqual(final['competition']['resumed_trials'],[0,1])


class AutomaticUnverifiedSoundtrackRetryTests(unittest.TestCase):
    """Actual authorized zero-only fixtures; positive review evidence is explicitly mocked."""

    def scenario(self, root, *, alternative=True, decoded=False, count=2, opts=None,
                 supplied=False, reports=None, force_failed=False, forged=False, saved=False):
        import json,subprocess,shutil,wave
        import numpy as np
        import editor_ai as editor
        from studio import picker,score,checkpoints
        cache=root/'cache';cache.mkdir();library=root/'music-library';library.mkdir()
        wd=root/'work';wd.mkdir();source=root/'source.mp4';source.write_bytes(b'local visual fixture')
        a=library/'a-first.wav';alias=library/'b-alias.wav';b=library/'z-alternative.wav'
        for path,seconds in ((a,4),(b,5)) if alternative else ((a,4),):
            with wave.open(str(path),'wb') as w:
                w.setnchannels(2);w.setsampwidth(2);w.setframerate(48000)
                w.writeframes(bytes(seconds*48000*4))  # silence ONLY, no generated audible content
        shutil.copyfile(a,alias)
        failed_id=picker.fingerprint(a);alt_id=picker.fingerprint(b) if alternative else None
        self.assertEqual(picker.fingerprint(alias),failed_id)
        if alternative:self.assertNotEqual(failed_id,alt_id)
        if decoded:
            master=root/'visual-silent.mp4'
            subprocess.run(['ffmpeg','-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=192x108:r=30:d=3',
                '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','3','-threads','1',
                '-c:v','libx264','-c:a','aac',str(master)],check=True)
        calls=[];auditioned=[]
        settings=dict(ai=False,pace='fast',preview=False,automusic=True,inspire=False,length=3.)
        settings.update(opts or {})
        def prepare(path,length,max_seconds=None):
            path=Path(path);auditioned.append(path.name)
            with wave.open(str(path),'rb') as w:
                n=w.getnframes();samples=np.frombuffer(w.readframes(n),'<i2').astype(np.float32).reshape(-1,2)/32768.
            self.assertFalse(np.any(samples))
            # Simulated positive audition metadata exercises the definitive
            # decoded-master verification after a provisional choice. All
            # actual fixture waveforms are silent, not musical evidence.
            beats=np.arange(0.,n/48000,.5)
            return dict(path=str(path),audio=samples,dur=n/48000,bpm=120.,period=.5,
                        beats_abs=beats,strength_abs=np.full(len(beats),.6),drop_abs=None,
                        rms=np.full(round(n/48000*2),-18.),test_fit=2. if path==a or path==alias else 1.)
        def fit(mus,length,energy,style):
            return mus['test_fit'],dict(start=0.125 if mus['test_fit']==1. else 0.,why='numeric audition control')
        def result(i,mus,sound,work,out_path):
            work.mkdir(exist_ok=True)
            if decoded:shutil.copyfile(master,out_path)
            else:Path(out_path).write_bytes(f'numeric trial {i}'.encode())
            reference,receipt=score.excerpt(mus,3.,sound)
            return dict(path=str(out_path),mode='montage',fps=30,duration=3.,timeline=[dict(t0=0.,dur=3.,src=0,s=0.,span=3.,speed=1.,tin=None,tout=None)],
                qc=dict(notes=[],lufs=-70.,tp=None),music=mus is not None,pace=.5,
                _music_path=mus['path'] if mus else None,sound=sound,_reference=reference,_preview=lambda path:path,excerpt=receipt)
        def selected(p,start=0.):
            mus=prepare(p,3.)
            sound=dict(title=p.stem,source='authorized local library',id=picker.fingerprint(p),filename=p.name)
            editor.apply_ranked_music_window(mus,3.,start,sound)
            return mus,sound
        def render(srcs,options,progress,work,**kw):
            n=kw['seed'];locked=kw.get('music_path');excluded=options.get('_exclude_sound_ids')
            calls.append(dict(n=n,path=locked,start=options.get('_locked_start'),excluded=excluded))
            if locked:
                mus=prepare(locked,3.);sound=options.get('_locked_sound') or dict(title=a.stem,source='authorized local library',id=failed_id,filename=a.name)
                editor.apply_ranked_music_window(mus,3.,options.get('_locked_start',0.),sound)
            elif n and force_failed:
                mus,sound=selected(a)
            elif n==0 and (options.get('song') or options.get('song_from') in ('start','time') or options.get('clip_music')):
                # Simulate the explicitly requested, already selected song
                # at its exact user-chosen source offset, not an automatic pick.
                mus,sound=selected(a,float(options['song_at']) if options.get('song_from')=='time' else 0.)
            else:
                mus,sound=editor.automatic_music(options,'fixture',dict(_category='other',shot=.5),[dict(motion=np.full(3,3.))],{},3.,work,n,lambda *a,**k:None)
            if n and forged and sound is not None:sound['id']='f'*64
            calls[-1]['selected']=sound.get('id') if sound else None
            return result(n,mus,sound,work,kw['out_path'])
        store=None;reference_loader=None;preview_factory=None
        if saved:
            cp=checkpoints.Checkpoint(wd/'checkpoints','a'*32,'engine')
            store=checkpoints.CandidateStore(cp,'request',wd,[source],settings,0,'title',None,[a,alias,b],{})
            for i in range(2):
                m,s=selected(a)
                work=wd/f'trial_{i}';store.save(i,result(i,m,s,work,work/'candidate.mp4'),dict(pace='fast'))
            auditioned.clear()
            reference_loader=lambda path,start,samples:np.zeros((samples,2),np.float32)
            preview_factory=lambda *a:None
        from contextlib import ExitStack
        with ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library),EDITOR_CANDIDATES=str(count),EDITOR_REPAIR='0'))
            stack.enter_context(mock.patch.multiple(editor,CACHE=cache,prepare_music=prepare,track_fit=fit))
            stack.enter_context(mock.patch.object(editor,'research_tracks',return_value=dict(candidates=[])))
            stack.enter_context(mock.patch.object(competition,'refresh'))
            if reports is not None:stack.enter_context(mock.patch.object(competition,'inspect_render',side_effect=reports))
            final=competition.compete(render,None,cache,root,[str(source)],settings,None,wd,
                music_path=str(a) if supplied else None,candidate_store=store,
                reference_loader=reference_loader,preview_factory=preview_factory)
        with closing(sqlite3.connect(cache/'trials.sqlite3')) as db:
            rows=[json.loads(r) for (r,) in db.execute('select report from trials order by trial')]
        return final,calls,rows,auditioned,failed_id,alt_id,store

    @staticmethod
    def rejected():
        m=metrics();m.update(soundtrack=dict(verified=False),silent=True,intentional_silence=False,lufs=-70.)
        return m

    @staticmethod
    def simulated_verified(cost=.1):
        # A software decision control, NOT a listening test or actual music.
        m=metrics();m.update(soundtrack=dict(verified=True),silent=False,intentional_silence=False,lufs=-12.)
        m['watch']['mean_cost']=cost
        return m

    def test_actual_silent_outputs_retry_exact_fingerprint_no_fabricated_success(self):
        for alternative in (True,False):
            with self.subTest(alternative=alternative),tempfile.TemporaryDirectory() as d:
                final,calls,rows,auditioned,failed_id,alt_id,_=self.scenario(Path(d),alternative=alternative,decoded=True)
                self.assertEqual(calls[0]['selected'],failed_id)
                self.assertIsNone(calls[1]['path']);self.assertIsNone(calls[1]['start'])
                self.assertEqual(calls[1]['excluded'],(failed_id,))
                self.assertEqual(calls[1]['selected'],alt_id)
                # Identical-byte alias never consumes a decode, and the
                # first tested recording is never re-auditioned on retry.
                self.assertEqual(auditioned.count('a-first.wav'),1)
                self.assertNotIn('b-alias.wav',auditioned)
                self.assertTrue(final['degraded'])
                self.assertEqual(len(rows),2)
                for row in rows:
                    m=row['metrics'];self.assertTrue(m['silent']);self.assertFalse(m['soundtrack']['verified'])
                    self.assertEqual(m['soundtrack_quality_issue'],'selected soundtrack is effectively silent')
                    self.assertEqual(m['frames'],90)
                self.assertEqual(rows[1]['review_status'],'automatic soundtrack re-audition; technical comparison only')

    def test_mock_verified_alternative_wins_and_its_exact_recording_locks_next_trial(self):
        with tempfile.TemporaryDirectory() as d:
            final,calls,rows,auditioned,failed_id,alt_id,_=self.scenario(Path(d),count=3,
                reports=[self.rejected(),self.simulated_verified(.2),self.simulated_verified(.1)])
            self.assertEqual(calls[1]['excluded'],(failed_id,))
            self.assertEqual(calls[1]['selected'],alt_id)
            self.assertEqual(Path(calls[2]['path']).name,'z-alternative.wav')
            self.assertEqual(calls[2]['start'],.125)
            self.assertIsNone(calls[2]['excluded'])
            self.assertEqual(final['excerpt']['start_sample'],6000)
            self.assertEqual(final['excerpt']['selection']['id'],alt_id)
            self.assertEqual(final['competition']['winner'],2)
            self.assertFalse(final['degraded'])
            self.assertEqual(rows[2]['proposal']['locked_excerpt_clock'],dict(frames=90,fps=30,samples=144000))
            self.assertEqual(auditioned.count('a-first.wav'),1)
            self.assertNotIn('b-alias.wav',auditioned)

    def test_no_alternative_retry_does_not_forget_failed_bytes_if_silent_variant_leads(self):
        reports=[self.rejected(),self.rejected(),self.rejected()]
        for row,cost in zip(reports,(.3,.2,.1)):row['watch']['mean_cost']=cost
        with tempfile.TemporaryDirectory() as d:
            final,calls,rows,auditioned,failed_id,_,_=self.scenario(Path(d),alternative=False,count=3,reports=reports)
            self.assertEqual([x['selected'] for x in calls],[failed_id,None,None])
            self.assertEqual([x['excluded'] for x in calls],[None,(failed_id,),(failed_id,)])
            self.assertEqual(auditioned,['a-first.wav'])
            self.assertTrue(final['degraded'])
            self.assertTrue(all(x['degraded'] for x in rows))

    def test_explicit_and_verified_but_too_quiet_locks_do_not_change(self):
        for label,options,supplied,first in (
                ('named',dict(song='first'),False,self.rejected()),
                ('timestamp',dict(song='first',song_from='time',song_at=.125),False,self.rejected()),
                ('start',dict(song_from='start'),False,self.rejected()),
                ('uploaded path',{},True,self.rejected()),
                ('clip music',dict(clip_music=True),False,self.rejected()),
                ('verified quiet',{},False,dict(self.simulated_verified(),lufs=-35.)),
                ('unknown decode',{},False,dict(self.rejected(),silent=None))):
            with self.subTest(case=label),tempfile.TemporaryDirectory() as d:
                final,calls,rows,_,failed_id,_,_=self.scenario(Path(d),supplied=supplied,opts=options,
                    reports=[first,self.rejected()])
                self.assertEqual(Path(calls[1]['path']).name,'a-first.wav')
                self.assertEqual(calls[1]['selected'],failed_id)
                self.assertEqual(calls[1]['start'],.125 if label=='timestamp' else 0.)
                self.assertIsNone(calls[1]['excluded'])
                self.assertNotIn('soundtrack_reaudition',rows[1]['proposal'])
                self.assertTrue(final['degraded'])

    def test_retry_cannot_accept_failed_bytes_or_spoofed_identity(self):
        for force,forged in ((True,False),(False,True)):
            with self.subTest(force=force,forged=forged),tempfile.TemporaryDirectory() as d:
                final,calls,rows,_,failed_id,_,_=self.scenario(Path(d),force_failed=force,forged=forged,
                    reports=[self.rejected(),self.simulated_verified()])
                self.assertEqual(calls[1]['excluded'],(failed_id,))
                self.assertEqual(len(rows),1)  # mismatched candidate cannot reach the mocked positive gate
                self.assertEqual(final['competition']['winner'],0)
                self.assertTrue(final['degraded'])
                self.assertEqual(final['competition']['failed_trials'],[dict(trial=2,error_type='ValueError')])

    def test_stale_restored_failed_recording_is_rerendered_not_reused(self):
        with tempfile.TemporaryDirectory() as d:
            final,calls,rows,_,failed_id,alt_id,store=self.scenario(Path(d),saved=True,
                reports=[self.rejected(),self.simulated_verified()])
            self.assertEqual(final['competition']['resumed_trials'],[0])
            self.assertEqual(len(calls),1);self.assertEqual(calls[0]['n'],1)
            self.assertIsNone(calls[0]['path']);self.assertEqual(calls[0]['excluded'],(failed_id,))
            self.assertEqual(calls[0]['selected'],alt_id)
            self.assertEqual(final['competition']['winner'],1)
            self.assertFalse(final['degraded'])

    def test_template_source_only_and_explicit_internal_lock_are_not_retry_authority(self):
        previous=dict(degraded=True)
        evidence=dict(self.rejected(),soundtrack_required=True)
        for options,supplied in ((dict(template='reference'),None),(dict(original=True),None),
                                 (dict(automusic=False),None),(dict(_locked_start=0.),None),
                                 (dict(_locked_sound={'title':'locked'}),None),({},'user-file.wav')):
            with self.subTest(settings=options,supplied=supplied):
                self.assertFalse(competition._unsupported_automatic(previous,evidence,options,supplied))
        self.assertTrue(competition._unsupported_automatic(previous,evidence,{},None))

    def test_fingerprint_guard_wont_read_outside_authorized_library(self):
        import hashlib,numpy as np
        from studio import score,picker
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);library=root/'library';library.mkdir();outside=root/'outside.wav';outside.write_bytes(b'local dummy')
            sound=dict(title='fixture',source='authorized local library',id=hashlib.sha256(outside.read_bytes()).hexdigest())
            reference,excerpt=score.excerpt(dict(start=0.,audio=np.zeros((48000,2),np.float32)),1.,sound)
            result=dict(music=True,mode='montage',_music_path=str(outside),sound=sound,excerpt=excerpt,_reference=reference)
            with mock.patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)),\
                 mock.patch.object(picker,'fingerprint',side_effect=AssertionError('outside source must not be read')) as read:
                self.assertIsNone(competition._automatic_recording_id(result,root));read.assert_not_called()
                inside=library/'local.wav';inside.write_bytes(b'local dummy')
                wrong=dict(result,_music_path=str(inside),excerpt=dict(excerpt,selection={'id':'f'*64}))
                self.assertIsNone(competition._automatic_recording_id(wrong,root));read.assert_not_called()
