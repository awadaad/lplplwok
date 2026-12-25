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
        return render

    def test_bad_telegram_preview_cannot_inherit_master_audio_verification(self):
        for defect in ('missing audio','short audio','short video','shifted clock','long audio clock'):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as td:
                root=Path(td)
                render=self.scenario(root,defect)
                result=competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',original=True),None,root)
                self.assertTrue(os.path.samefile(result['preview'],result['path']))
                self.assertEqual(Path(result['path']).read_bytes(),b'verified HQ fixture')
                self.assertTrue(result['competition']['metrics']['intentional_silence'])
                self.assertEqual(result['competition']['preview_delivery']['status'],'verified HQ fallback')
                self.assertFalse(result['degraded'])

    def test_verified_silent_preview_stays_the_preview_not_hq_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            render=self.scenario(root,'none')
            result=competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',original=True),None,root)
            self.assertEqual(Path(result['preview']).name,'preview.mp4')
            self.assertEqual(Path(result['preview']).read_bytes(),b'preview fixture')
            self.assertEqual(result['competition']['preview_delivery']['status'],'preserved selected HQ audio and clock')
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
            competition.verify_preview(master,preview,dict(audio_hash=expected[1],frames=expected[3]))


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
