"""No private files, models, Windows package downloads or network needed."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock, ANY

import updater as u
from studio import speech, runtime_smoke
from test_updater import Source


class Installation(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out=self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_quiet_child_heartbeat_before_completion(self):
        marker=self.home/'finish'
        code=("import time,pathlib; p=pathlib.Path('finish'); "
              "exec('while not p.exists(): time.sleep(0.01)')")
        def run():
            with u.phase(5,'9.30-dev','Quiet fixture',interval=.05):
                u.execute([sys.executable,'-I','-c',code],self.home,4,stage='Quiet fixture')
        thread=threading.Thread(target=run)
        thread.start()
        try:
            until=time.monotonic()+2
            while 'waiting' not in self.out.getvalue() and time.monotonic()<until:
                time.sleep(.01)
            self.assertIn('waiting',self.out.getvalue())
            self.assertTrue(thread.is_alive())
            self.assertNotIn('done',self.out.getvalue())
        finally:
            marker.touch()
            thread.join(6)
        text=self.out.getvalue()
        self.assertIn('[5/7] 9.30-dev',text)
        self.assertIn('done',text)
        self.assertNotIn('\r',text)
        self.assertNotIn('%',text)

    def test_noisy_failure_and_quiet_timeout(self):
        for code,timeout,reason in [
            ("import sys;print('sensitive'*200000);print('private'*200000,file=sys.stderr);sys.exit(2)",5,'Exit 2'),
            ('import time;time.sleep(10)',.15,'Timed out')]:
            with self.assertRaisesRegex(u.Failure,reason) as cm:
                with u.phase(5,'9.30-dev','Test',interval=.05):
                    u.execute([sys.executable,'-I','-c',code],self.home,timeout,stage='Test')
            for raw in ('sensitive','private',str(self.home)):
                self.assertNotIn(raw,str(cm.exception)+self.out.getvalue())
        self.assertLess(len(self.out.getvalue()),1500)
        self.assertIn('failed',self.out.getvalue())

    def test_cancel_stops_pulse(self):
        with self.assertRaises(KeyboardInterrupt):
            with u.phase(4,'9.30-dev','Dummy',interval=.02):
                raise KeyboardInterrupt
        result=self.out.getvalue()
        time.sleep(.05)
        self.assertIn('cancelled',result)
        self.assertEqual(self.out.getvalue(),result)

    def test_managed_windows_plan(self):
        (self.home/'app').mkdir()
        (self.home/'app'/'speech.txt').touch()
        (self.home/'app'/'compatibility.json').write_text('{"version":"9.30-dev"}')
        with patch.object(u,'WINDOWS',True),patch.object(u,'execute',return_value=b'CUDA_OK\n') as run:
            u.provision(self.home)
            u.health(self.home)
        commands=[c.args[0] for c in run.call_args_list]
        installs=[c for c in commands if 'install' in c]
        self.assertEqual([x[x.index('-r')+1] for x in installs],['cuda.txt','windows.txt','speech.txt'])
        self.assertNotEqual(installs[0][0],installs[-1][0])
        self.assertEqual(len([x for x in commands if 'check' in x]),2)
        self.assertTrue(any('studio/runtime_smoke.py' in x for x in commands))
        self.assertTrue(any('studio/speech.py' in x for x in commands))
        self.assertIn('CUDA computation verified',self.out.getvalue())

    def test_historical_block_before_slot_creation(self):
        source=Source()
        files=source.add('9.28-dev')
        files['windows.txt']=b'onnxruntime-gpu==1.20.1\r\n'
        with patch.object(u,'WINDOWS',True),patch.object(u,'verify',return_value='checked'), \
             patch.object(u,'reserve_slot') as reserve:
            with self.assertRaisesRegex(u.Failure,'Historical Windows GPU wheel'):
                u.prepare(self.home,source,'9.28-dev',source.refs['9.28-dev'],{})
            reserve.assert_not_called()

    def test_provider_must_not_fall_back(self):
        ort=Mock()
        ort.get_available_providers.return_value=['CUDAExecutionProvider','CPUExecutionProvider']
        ort.InferenceSession.return_value.get_providers.return_value=['CPUExecutionProvider']
        with self.assertRaisesRegex(RuntimeError,'fallback'):
            runtime_smoke.probe(ort,True)
        ort.InferenceSession.return_value.run.assert_not_called()

    def test_transcription_channel(self):
        fixture=self.home/'child.py'
        fixture.write_text('import sys,json\npath,dur,prompt,vad=json.loads(sys.stdin.readline())\n'
                           'print(json.dumps(dict(frac=0.5)))\n'
                           'print(json.dumps(dict(result=[[path],[prompt],"en"])))\n')
        progress=Mock()
        with patch.object(speech,'__file__',str(fixture)):
            result=speech.isolated(sys.executable,'name with spaces',1,progress,'lyrics',True)
        progress.assert_called_once_with(None,frac=.5)
        self.assertEqual(result,(['name with spaces'],['lyrics'],'en'))

    def test_windows_whisper_dependency_and_failure_codes(self):
        packages=(Path(u.__file__).parent/'speech.txt').read_text().splitlines()
        self.assertIn('setuptools==80.9.0',packages)
        for code,label in [(31,'pkg_resources'),(32,'CTranslate2'),(33,'Faster-Whisper'),(34,'Silero')]:
            with self.assertRaisesRegex(u.Failure,label):
                u.execute([sys.executable,'-c',f'raise SystemExit({code})'],self.home,
                          stage='Whisper import and voice detection')


class SpeechLocalModels(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(speech,'_WHISPER',{}))
        self.enterContext(patch.dict(os.environ,EDITOR_GPU_MODEL='large-v3',EDITOR_CPU_MODEL='small'))
        self.fake=Mock()
        self.cuda=Mock()
        self.cuda.get_cuda_device_count.return_value=1
        self.enterContext(patch.dict(sys.modules,{'faster_whisper':self.fake,'ctranslate2':self.cuda}))

    def model(self,name='small',tokenizer=True,vocabulary='vocabulary.txt'):
        folder=self.home/name;folder.mkdir()
        for file in ('model.bin','config.json',vocabulary)+(('tokenizer.json',) if tokenizer else ()):
            (folder/file).write_bytes(b'local metadata fixture; not model weights')
        return folder

    def test_missing_gpu_cache_uses_existing_cpu_model_without_remote_constructor(self):
        local=self.model(); remote=[]
        def resolve(name,**kwargs):
            self.assertEqual(kwargs,dict(local_files_only=True,use_auth_token=False))
            if name=='large-v3':raise OSError('cache miss')
            self.assertEqual(name,'small')
            return str(local)
        self.fake.download_model.side_effect=resolve
        model=Mock()
        def construct(name,**kw):
            if not kw.get('local_files_only') or not Path(name).is_dir():
                remote.append((name,kw.get('local_files_only',False)))
                raise OSError('fixture blocks implicit online resolution')
            return model
        self.fake.WhisperModel.side_effect=construct
        try:
            result=speech.get_whisper()
        finally:
            self.assertEqual(remote,[],'ordinary transcription attempted online model construction')
        self.assertEqual(result,(model,'cpu'))
        self.assertEqual([x.args[0] for x in self.fake.download_model.call_args_list],['large-v3','small'])
        self.fake.WhisperModel.assert_called_once_with(str(local.resolve()),device='cpu',compute_type='int8',local_files_only=True)
    def test_explicit_complete_gpu_path_uses_local_constructor_without_cache_lookup(self):
        local=self.model('local GPU snapshot',vocabulary='vocabulary.json')
        gpu=Mock();gpu.transcribe.return_value=(iter(()),None)
        self.fake.WhisperModel.return_value=gpu
        with patch.dict(os.environ,EDITOR_GPU_MODEL=str(local)):
            self.assertEqual(speech.get_whisper(),(gpu,'cuda'))
        self.fake.download_model.assert_not_called()
        self.fake.WhisperModel.assert_called_once_with(str(local.resolve()),device='cuda',compute_type='float16',local_files_only=True)

    def test_incomplete_cached_or_explicit_model_never_enters_tokenizer_fallback(self):
        incomplete=self.model(tokenizer=False)
        self.fake.download_model.return_value=str(incomplete)
        with self.assertRaises(speech.SpeechModelUnavailable):
            speech.get_whisper(force_cpu=True)
        self.fake.WhisperModel.assert_not_called()
        self.fake.download_model.assert_called_once_with('small',local_files_only=True,use_auth_token=False)
        self.fake.download_model.reset_mock()
        with patch.dict(os.environ,EDITOR_CPU_MODEL=str(incomplete)):
            with self.assertRaises(speech.SpeechModelUnavailable):
                speech.get_whisper(force_cpu=True)
        self.fake.download_model.assert_not_called()
        self.fake.WhisperModel.assert_not_called()

    def test_missing_local_model_is_explicit_not_a_claim_of_silence(self):
        self.fake.download_model.side_effect=OSError('empty cache')
        progress=Mock()
        with patch.object(speech,'_speech_audio',side_effect=AssertionError('no model; do not decode')) as decode:
            self.assertEqual(speech._transcribe('authorized-placeholder',10,progress),([],[],None))
        decode.assert_not_called()
        self.fake.WhisperModel.assert_not_called()
        progress.assert_called_once_with(speech.SPEECH_UNAVAILABLE,stage=True)

    def test_isolated_worker_unavailability_notice_keeps_original_result_contract(self):
        fixture=self.home/'child.py'
        fixture.write_text('import sys,json\njson.loads(sys.stdin.readline())\n'
                           'print(json.dumps(dict(notice="speech_unavailable")))\n'
                           'print(json.dumps(dict(result=[[],[],None])))\n')
        progress=Mock()
        with patch.object(speech,'__file__',str(fixture)):
            result=speech.isolated(sys.executable,'metadata only',1,progress,None,True)
        self.assertEqual(result,([],[],None))
        progress.assert_called_once_with(speech.SPEECH_UNAVAILABLE,stage=True)

    def test_actual_decoded_speech_clock_rejects_bad_model_times_but_retains_valid(self):
        import wave
        import numpy as np
        from types import SimpleNamespace as N
        path=self.home/'silent-duration-control.wav'
        with wave.open(str(path),'wb') as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000)
            f.writeframes(np.zeros(32000,np.int16).tobytes())
        self.assertEqual(len(speech._speech_audio(path)),32000)
        segments=[
            N(start=.3,end=.9,text='valid speech fixture',words=[
                N(start=.3,end=.5,word='valid',probability=.9),
                N(start=.65,end=.9,word='fixture',probability=.8)]),
            N(start=-4.,end=99.,text='invalid timestamp control',words=[
                N(start=-4.,end=99.,word='outside',probability=.9),
                N(start=float('nan'),end=.5,word='nonfinite',probability=.75)]),
            N(start=1.95,end=2.02,text='rounded end',words=[
                N(start=1.95,end=2.02,word='last',probability=.7)]),
        ]
        model=Mock();model.transcribe.return_value=(iter(segments),N(language='en'))
        progress=Mock()
        with patch.object(speech,'get_whisper',return_value=(model,'cpu')):
            words,sents,language=speech._transcribe(path,3.,progress)
        self.assertEqual([(w['w'],w['s'],w['e'],w['p']) for w in words],
                         [('valid',.3,.5,.9),('fixture',.65,.9,.8),('last',1.95,2.,.7)])
        self.assertEqual(sents,[dict(start=.3,end=.9,text='valid speech fixture'),
                                dict(start=1.95,end=2.,text='rounded end')])
        self.assertEqual(language,'en')
        self.assertTrue(all(0<=kw['frac']<=1 for _,kw in progress.call_args_list if 'frac' in kw))
        progress.assert_any_call(speech.SPEECH_PARTIAL,stage=True)
        model.transcribe.return_value=(iter(segments[1:2]),N(language='en'))
        progress.reset_mock()
        with patch.object(speech,'get_whisper',return_value=(model,'cpu')):
            words,sents,_=speech._transcribe(path,3.,progress)
        self.assertEqual((words,sents),([],[]))
        progress.assert_called_once_with(speech.SPEECH_UNAVAILABLE,stage=True)

    def test_failed_real_decode_is_unavailable_not_silence(self):
        path=self.home/'invalid.wav';path.write_bytes(b'Not a media file')
        progress=Mock();model=Mock()
        with patch.object(speech,'get_whisper',return_value=(model,'cpu')):
            self.assertEqual(speech._transcribe(path,3.,progress),([],[],None))
        model.transcribe.assert_not_called()
        progress.assert_called_once_with(speech.SPEECH_UNAVAILABLE,stage=True)

    def test_isolated_worker_transports_partial_timestamp_notice(self):
        fixture=self.home/'partial-child.py'
        fixture.write_text('import sys,json\njson.loads(sys.stdin.readline())\n'
                           'print(json.dumps(dict(notice="speech_partial")))\n'
                           'print(json.dumps(dict(result=[[{"s":0.1,"e":0.4,"w":"fixture","p":0.8}],[],"en"])))\n')
        progress=Mock()
        with patch.object(speech,'__file__',str(fixture)):
            result=speech.isolated(sys.executable,'metadata only',1,progress,None,True)
        self.assertEqual(result,([dict(s=.1,e=.4,w="fixture",p=.8)],[],"en"))
        progress.assert_called_once_with(speech.SPEECH_PARTIAL,stage=True)

    def test_requested_talk_edit_does_not_silently_render_montage_on_missing_speech_model(self):
        import editor_ai as e
        self.fake.download_model.side_effect=OSError('missing local cache')
        metadata=dict(has_audio=True,has_video=True,duration=8,w=640,h=360,fps=30)
        raw=dict(dur=8,words=[],sents=[],lang=None)
        progress=Mock()
        with patch.multiple(e,AI_MODE='off',AI=dict(ok=False,disabled=False),CACHE=self.home), \
             patch.object(e,'set_format'),patch.object(e,'media_info',return_value=metadata), \
             patch.object(e,'analyze',return_value=raw),patch.object(e,'transcribe',side_effect=speech._transcribe), \
             patch.object(e,'render',side_effect=AssertionError('must not render an unrelated montage')) as render:
            with self.assertRaisesRegex(e.UserError,'requested talk edit needs speech timing'):
                e.render_candidate(['metadata-only authorized source'],dict(mode='talk',ai=False),progress,self.home/'work')
        render.assert_not_called()
        self.fake.WhisperModel.assert_not_called()


class WindowsElevation(unittest.TestCase):
    def test_request_and_reentry(self):
        import updater as u
        with tempfile.TemporaryDirectory(prefix='Editor AI & ') as folder, \
             patch.dict(u.os.environ,LOCALAPPDATA=folder,EDITOR_DATA=folder+'/my data'), \
             patch.object(u,'WINDOWS',True), patch.object(u,'launch_background',return_value=0) as run, \
             patch.object(u,'is_admin',return_value=False) as admin, \
             patch.object(u,'request_admin',return_value=True) as request, \
             patch.object(u,'watch',return_value=0) as view:
            self.assertEqual(u.startup([]),0)
            run.assert_not_called()
            view.assert_called_once_with(u.status_path(folder),launched_after=ANY)
            args=request.call_args.args[0]
            self.assertEqual(args[:4],['-I','-B',str(Path(u.__file__).resolve()),'--admin-launch'])
            self.assertEqual(u.startup(args[3:]),1)
            admin.return_value=True
            self.assertEqual(u.startup(['--admin-launch',folder+'other',args[-1]]),1)
            run.assert_not_called()
            self.assertEqual(u.startup(args[3:]),0)
            run.assert_called_once_with()
            self.assertEqual(view.call_count,1)
            self.assertEqual(u.startup([]),0)
            request.assert_called_once()
            self.assertEqual(run.call_count,2)
            self.assertEqual(view.call_count,2)

    def test_reopen_window_without_elevation(self):
        import updater as u
        with tempfile.TemporaryDirectory() as folder, patch.dict(u.os.environ,LOCALAPPDATA=folder), \
             patch.object(u,'WINDOWS',True), patch.object(u,'is_admin',return_value=False), \
             patch.object(u,'request_admin') as request, patch.object(u,'launch_background') as run, \
             patch.object(u,'watch',return_value=0) as view:
            with u.locked(u.status_path(folder).parent):
                self.assertEqual(u.startup([]),0)
            request.assert_not_called()
            run.assert_not_called()
            view.assert_called_once_with(u.status_path(folder),launched=False)

    def test_cancel_and_diagnostics(self):
        import updater as u
        with patch.object(u,'WINDOWS',True),patch.object(u,'main',return_value=0) as run, \
             patch.object(u,'is_admin',return_value=False),patch.object(u,'request_admin',return_value=False) as request:
            self.assertEqual(u.startup(['run']),1)
            run.assert_not_called()
            for action in ('setup','status','doctor'):
                self.assertEqual(u.startup([action]),0)
                run.assert_called_with([action])
            request.assert_called_once()

    def test_windows_consent_api(self):
        import ctypes
        import updater as u
        with patch.object(ctypes,'WinDLL',create=True) as dll:
            launch=dll.return_value.ShellExecuteW
            launch.return_value=33
            args=['-I',r'C:\Editor AI & tools\updater.py','--admin-launch']
            self.assertTrue(u.request_admin(args))
            call=launch.call_args.args
            self.assertEqual(call[1:4],('runas',sys.executable,subprocess.list2cmdline(args)))
            launch.return_value=5
            self.assertFalse(u.request_admin(args))


class ConsoleGuardTests(unittest.TestCase):
    def test_paused_display_does_not_hold_supervisor(self):
        paused, resume, finished = threading.Event(), threading.Event(), threading.Event()
        output=[]
        def slow(line):
            paused.set()
            resume.wait(5)
            output.append(line)
        def work():
            with u.phase(1,'test','blocked console',interval=.01):
                for i in range(500):
                    u.announce(i)
                time.sleep(.04)
            finished.set()
        with u.buffered_display(slow):
            try:
                u.announce('initial')
                self.assertTrue(paused.wait(2))
                task=threading.Thread(target=work)
                task.start()
                self.assertTrue(finished.wait(2))
                self.assertFalse(output)
            finally:
                resume.set()
        self.assertIn('done',output[-1])
        self.assertLessEqual(len(output),129)
        self.assertIsNone(u._display)

    def test_windows_input_flags_and_restore(self):
        import ctypes
        kernel=Mock()
        kernel.GetStdHandle.side_effect=lambda n:n
        def get_mode(handle,ptr):
            ptr._obj.value=0x47
            return 1
        kernel.GetConsoleMode.side_effect=get_mode
        with patch.object(ctypes,'WinDLL',return_value=kernel,create=True),patch.object(u.os,'name','nt'):
            with self.assertRaises(KeyboardInterrupt):
                with u.console_guard():
                    kernel.SetConsoleMode.assert_called_once_with(-10,0x87)
                    u.announce('running')
                    raise KeyboardInterrupt
        self.assertEqual(kernel.SetConsoleMode.call_args.args,(-10,0x47))
        kernel.WriteConsoleW.assert_called_once()

    def test_redirected_stream(self):
        import ctypes
        kernel=Mock()
        kernel.GetConsoleMode.return_value=0
        with patch.object(ctypes,'WinDLL',return_value=kernel,create=True),patch.object(u.os,'name','nt'):
            out=io.StringIO()
            with contextlib.redirect_stdout(out),u.console_guard():
                u.announce('ready')
        self.assertEqual(out.getvalue(),'ready\n')
        kernel.SetConsoleMode.assert_not_called()


class BackgroundTests(unittest.TestCase):
    def test_no_console_handles(self):
        with patch.object(u,'NO_CONSOLE',0x08000000),patch.object(u.subprocess,'Popen') as proc:
            self.assertEqual(u.launch_background(),0)
        args=proc.call_args
        self.assertEqual(args.args[0][-1],'--background')
        self.assertEqual(args.kwargs['creationflags'],0x08000000)
        self.assertTrue(args.kwargs['close_fds'])
        for key in ('stdin','stdout','stderr'):
            self.assertEqual(args.kwargs[key],subprocess.DEVNULL)


class StatusWindowTests(unittest.TestCase):
    """The window is a separate read-only viewer. Nothing it does can reach the supervisor."""
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path=u.status_path(self.folder)
        self.lines,self.titles=[],[]

    def view(self,script,**kw):
        steps=list(script)
        calls=[0]
        def sleep(_):
            calls[0]+=1
            if steps:
                steps.pop(0)()
            elif calls[0]>len(script)+5:
                raise AssertionError('viewer did not finish')
        kw.setdefault('poll',0)
        kw.setdefault('linger',0)
        return u.watch(self.path,sleep=sleep,title=self.titles.append,out=self.lines.append,**kw)

    def step(self,feed,lines=(),**fields):
        def apply():
            for line in lines:
                feed.record(line+'\n')
            feed.set(**fields)
            feed.write()
        return apply

    def text(self):
        return '\n'.join(self.lines)

    def test_feed_is_bounded_and_printable(self):
        feed=u.StatusFeed(self.path)
        for i in range(500):
            feed.record(f'line {i}\x1b[31m\n')
        feed.record('x'*5000+'\n')
        feed.record('progress\x07\r')
        feed.write()
        snap=u.read_status(self.path)
        self.assertEqual(len(snap['lines']),20)
        self.assertTrue(all(len(t)<=300 and t.isprintable() for _,t in snap['lines']))
        self.assertEqual(snap['live'],'progress')
        self.assertLess(self.path.stat().st_size,16000)

    def test_progress_replaces_itself_and_final_lines_stay(self):
        feed=u.StatusFeed(self.path)
        feed.record('[1/7] 9.40-dev | Check | 00:01 waiting.\r')
        feed.record('[1/7] 9.40-dev | Check | 00:02 waiting..\r')
        snap=feed.snapshot()
        self.assertEqual((snap['live'],snap['lines']),('[1/7] 9.40-dev | Check | 00:02 waiting..',[]))
        feed.record('[1/7] 9.40-dev | Check | 00:03 done     \n')
        snap=feed.snapshot()
        self.assertEqual((snap['live'],snap['lines']),('',[[1,'[1/7] 9.40-dev | Check | 00:03 done']]))

    def test_supervisor_never_waits_for_the_disk(self):
        gate,entered=threading.Event(),threading.Event()
        real=os.replace
        def stuck(*args):
            entered.set()
            gate.wait(5)
            real(*args)
        with patch.object(u.os,'replace',stuck):
            feed=u.StatusFeed(self.path,interval=.01)
            feed.start()
            try:
                self.assertTrue(entered.wait(2))
                start=time.monotonic()
                for i in range(2000):
                    feed.record(f'line {i}\n')
                    feed.set(net=bool(i%2))
                self.assertLess(time.monotonic()-start,1)
            finally:
                gate.set()
                feed.close('stopped')
        self.assertEqual(u.read_status(self.path)['state'],'stopped')

    def test_write_failures_and_links_are_ignored(self):
        with patch.object(u.os,'replace',side_effect=PermissionError):
            feed=u.StatusFeed(self.path,interval=.01)
            feed.start()
            time.sleep(.05)
            self.assertTrue(feed.thread.is_alive())
            feed.close('stopped')
        self.assertIsNone(u.read_status(self.path))
        feed.write()
        self.assertEqual(u.read_status(self.path)['state'],'stopped')
        self.path.unlink()
        target=self.folder/'elsewhere.txt'
        target.write_text('keep')
        self.path.symlink_to(target)
        feed.write()
        self.assertEqual(target.read_text(),'keep')
        self.assertIsNone(u.read_status(self.path))

    def test_hostile_status_files_are_ignored(self):
        self.path.parent.mkdir(parents=True)
        now=time.time()
        for raw in (b'',b'{',b'[]',b'{"v":1}',b'['*60000,b'x'*70000,
                    json.dumps(dict(v=1,state='running',updated=float('nan'),started=now,lines=[])).encode(),
                    json.dumps(dict(v=1,state='hacked',updated=now,started=now,lines=[])).encode()):
            self.path.write_bytes(raw)
            self.assertIsNone(u.read_status(self.path))
        evil=dict(v=1,state='running',updated=now,started=now,run='\x1b]0;x\x07',summary='\x1b[2J',
                  live='a\rb',net='yes',lines=[[1,'ok\x1b[31m'],['2','bad'],[3],[4,5]])
        self.path.write_text(json.dumps(evil))
        snap=u.read_status(self.path)
        self.assertEqual([t for _,t in snap['lines']],['ok [31m'])
        self.assertIsNone(snap['net'])
        for value in (snap['run'],snap['summary'],snap['live']):
            self.assertTrue(value.isprintable())

    def test_viewer_follows_a_run_to_a_clean_stop(self):
        feed=u.StatusFeed(self.path)
        code=self.view([self.step(feed,['[1/7] 9.40-dev | Check | 00:00 starting']),
                        self.step(feed,state='running',summary='Active 9.40-dev | mode auto | previous none',net=True),
                        self.step(feed,net=False),self.step(feed,net=True),
                        self.step(feed,['Waiting for current edits and queued jobs to finish before switching.'],
                                  state='stopping'),
                        self.step(feed,state='stopped')])
        self.assertEqual(code,0)
        text=self.text()
        for expected in ('Closing this window does not stop it','[1/7] 9.40-dev | Check | 00:00 starting',
                         'Running · Active 9.40-dev','Telegram unreachable','Telegram reachable again',
                         'Waiting for current edits','Stopping after','EditorAI stopped','start it again'):
            self.assertIn(expected,text)
        self.assertNotIn('keeps running',text)
        self.assertEqual(text.count('Running · Active'),1)
        self.assertTrue(any('Telegram offline' in t for t in self.titles))

    def test_viewer_reports_failure(self):
        feed=u.StatusFeed(self.path)
        code=self.view([self.step(feed,['Editor worker unavailable. Verify dependencies and pairing with setup.']),
                        self.step(feed,state='failed')])
        self.assertEqual(code,1)
        text=self.text()
        self.assertLess(text.index('Editor worker unavailable'),text.index('stopped with an error'))

    def test_viewer_notices_silence_and_recovery(self):
        feed=u.StatusFeed(self.path)
        clock=[time.time()]
        def later():
            clock[0]+=30
        def wake():
            clock[0]=time.time()
            feed.write()
        code=self.view([self.step(feed,state='running'),later,wake,self.step(feed,state='stopped')],
                       now=lambda: clock[0])
        self.assertEqual(code,0)
        text=self.text()
        self.assertIn('No update from the background process for 30 seconds',text)
        self.assertLess(text.index('No update'),text.index('Updates resumed'))
        self.assertTrue(any(t.endswith('· no update') for t in self.titles))

    def test_viewer_ignores_a_file_left_by_an_earlier_run(self):
        feed=u.StatusFeed(self.path)
        feed.fields['started']=time.time()-3600
        clock=[time.time()]
        def later():
            clock[0]+=100
        code=self.view([self.step(feed,state='stopped'),later],now=lambda: clock[0])
        self.assertEqual(code,1)
        self.assertIn('No status from the background process',self.text())
        self.assertNotIn('EditorAI stopped',self.text())

    def test_new_viewer_ignores_recent_prior_terminal_without_deleting_it(self):
        clock=[time.time()]
        previous=u.StatusFeed(self.path)
        previous.fields['started']=clock[0]-.5
        previous.set(state='stopped');previous.record('Prior terminal fixture\n');previous.write()
        before=self.path.read_bytes()
        fresh=u.StatusFeed(self.path)
        launch_time=clock[0]
        fresh.fields['started']=launch_time+.1
        def new_run():
            # The viewer has not removed or mutated the competing status.
            self.assertEqual(self.path.read_bytes(),before)
            clock[0]+=.2;fresh.set(state='running',summary='New supervisor');fresh.write()
        self.assertEqual(self.view([new_run,self.step(fresh,state='stopped')],now=lambda:clock[0],
                                   launched_after=launch_time),0)
        self.assertIn('Running · New supervisor',self.text())
        self.assertNotIn('Prior terminal fixture',self.text())

    def test_attached_viewer_explains_an_older_launcher(self):
        clock=[time.time()]
        def later():
            clock[0]+=9
        self.assertEqual(self.view([later],launched=False,now=lambda: clock[0]),1)
        self.assertIn('already running',self.text())
        self.assertIn('/stopbot',self.text())

    def test_new_run_takes_over(self):
        first,second=u.StatusFeed(self.path),u.StatusFeed(self.path)
        code=self.view([self.step(first,['first run'],state='running'),
                        self.step(second,['second run'],state='running'),self.step(second,state='stopped')])
        self.assertEqual(code,0)
        text=self.text()
        self.assertLess(text.index('first run'),text.index('took over'))
        self.assertLess(text.index('took over'),text.index('second run'))

    def test_closing_the_window_leaves_the_bot_running(self):
        feed=u.StatusFeed(self.path)
        def close():
            raise KeyboardInterrupt
        self.assertEqual(self.view([self.step(feed,state='running'),close]),0)
        self.assertIn('The bot keeps running.',self.text())

    def test_viewer_never_touches_the_bot(self):
        blocked={name:Mock(side_effect=AssertionError(name)) for name in ('locked','manage','save','Telegram','Engine')}
        feed=u.StatusFeed(self.path)
        with patch.multiple(u,**blocked),patch.object(u.subprocess,'Popen',side_effect=AssertionError), \
             patch.object(u.subprocess,'run',side_effect=AssertionError), \
             patch.object(u.urllib.request,'urlopen',side_effect=AssertionError):
            code=self.view([self.step(feed,['ready'],state='running',net=True),self.step(feed,state='stopped')])
        self.assertEqual(code,0)
        for mock in blocked.values():
            mock.assert_not_called()

    def test_start_when_idle_and_attach_when_running(self):
        root=self.path.parent
        root.mkdir(parents=True)
        self.path.write_text('old')
        with patch.object(u,'watch',return_value=0) as view:
            started=Mock(return_value=True)
            self.assertEqual(u.show_or_start(self.folder,started),0)
            started.assert_called_once_with()
            # A second launch cannot clear an existing status snapshot.
            self.assertEqual(self.path.read_text(),'old')
            view.assert_called_once_with(self.path,launched_after=ANY)
            started.reset_mock()
            view.reset_mock()
            with u.locked(root):
                self.assertEqual(u.show_or_start(self.folder,started),0)
            started.assert_not_called()
            view.assert_called_once_with(self.path,launched=False)
            view.reset_mock()
            self.assertIsNone(u.show_or_start(self.folder,Mock(return_value=False)))
            view.assert_not_called()

    def test_preflight_race_cannot_clear_first_supervisors_status(self):
        root=self.path.parent;root.mkdir(parents=True)
        seen=[];real_check=u.supervisor_running
        with contextlib.ExitStack() as owner:
            def inspect(path):
                self.assertFalse(real_check(path))
                # Another supervisor claims the actual lock immediately
                # after the first viewer inspected it, then writes status.
                owner.enter_context(u.locked(path))
                feed=u.StatusFeed(self.path);feed.set(state='running');feed.record('First owner progress\n');feed.write()
                seen.append(self.path.read_bytes())
                return False
            with patch.object(u,'supervisor_running',side_effect=inspect),patch.object(u,'watch',return_value=0) as view:
                self.assertEqual(u.show_or_start(self.folder,Mock(return_value=True)),0)
            view.assert_called_once_with(self.path,launched_after=ANY)
            self.assertEqual(self.path.read_bytes(),seen[0])
            self.assertTrue(real_check(root))

    def test_windows_lock_is_released_explicitly(self):
        fake=Mock(LK_NBLCK=2,LK_UNLCK=0)
        root=self.folder/'versions'
        with patch.dict(sys.modules,msvcrt=fake),patch.object(u.os,'name','nt'):
            with u.locked(root):
                fake.locking.assert_called_once()
        self.assertEqual([c.args[1:] for c in fake.locking.call_args_list],[(2,1),(0,1)])
        fake.reset_mock()
        fake.locking.side_effect=OSError
        with patch.dict(sys.modules,msvcrt=fake),patch.object(u.os,'name','nt'):
            with self.assertRaises(u.Failure):
                with u.locked(root):
                    pass
            self.assertTrue(u.supervisor_running(root))

    def test_running_check_creates_nothing(self):
        missing=self.folder/'missing'
        self.assertFalse(u.supervisor_running(missing))
        self.assertFalse(missing.exists())

    def test_duplicate_background_cannot_overwrite_live_supervisor_status(self):
        import ctypes
        # A separate real process holds the launcher lock and publishes a
        # healthy status snapshot. No real bot, media, or installer is run.
        ready=self.folder/'owner-ready';release=self.folder/'owner-release'
        code="""import sys,time
from pathlib import Path
import updater as u
root,ready,release=map(Path,sys.argv[1:])
with u.locked(root):
    feed=u.StatusFeed(root/u.STATUS)
    feed.set(state='running',summary='Healthy first supervisor')
    feed.record('Existing dependency progress'+chr(13))
    feed.write();ready.touch()
    while not release.exists():time.sleep(.01)
"""
        owner=subprocess.Popen([sys.executable,'-B','-c',code,str(self.path.parent),str(ready),str(release)],
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            until=time.monotonic()+5
            while not ready.exists() and owner.poll() is None and time.monotonic()<until:time.sleep(.01)
            self.assertTrue(ready.exists(),'owner fixture failed to acquire launcher lock')
            before=self.path.read_bytes()
            self.assertEqual(u.read_status(self.path)['state'],'running')
            self.assertIsNone(owner.poll())
            with patch.dict(u.os.environ,LOCALAPPDATA=str(self.folder)),patch.object(u,'WINDOWS',True), \
                 patch.object(u,'is_admin',return_value=True),patch.object(ctypes,'windll',create=True) as win:
                self.assertEqual(u.background(),0)
            win.user32.MessageBoxW.assert_not_called()
            self.assertEqual(self.path.read_bytes(),before)
            self.assertIsNone(owner.poll())
            self.assertIsNone(u._status);self.assertIsNone(u._display)
        finally:
            release.touch()
            try:owner.wait(timeout=5)
            except subprocess.TimeoutExpired:owner.kill();owner.wait(timeout=5)

    def test_background_publishes_and_never_prints(self):
        import ctypes
        def work(action,source,root,data):
            self.assertEqual(action,'run')
            self.assertTrue(u.supervisor_running(root))
            u.announce('[1/7] 9.40-dev | Check | 00:00 starting')
            u.publish(state='running')
            return 0
        close=u.StatusFeed.close
        def close_while_owned(feed,state):
            self.assertTrue(u.supervisor_running(self.path.parent))
            return close(feed,state)
        with patch.dict(u.os.environ,LOCALAPPDATA=str(self.folder)),patch.object(u,'WINDOWS',True), \
             patch.object(u,'is_admin',return_value=True),patch.object(u,'_main_locked',side_effect=work), \
             patch.object(u.StatusFeed,'close',close_while_owned),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(u.background(),0)
        self.assertEqual(out.getvalue(),'')
        snap=u.read_status(self.path)
        self.assertEqual(snap['state'],'stopped')
        self.assertIn('[1/7] 9.40-dev | Check | 00:00 starting',[t for _,t in snap['lines']])
        self.assertIsNone(u._status)
        self.assertIsNone(u._display)
        with patch.dict(u.os.environ,LOCALAPPDATA=str(self.folder)),patch.object(u,'WINDOWS',True), \
             patch.object(u,'is_admin',return_value=True),patch.object(u,'_main_locked',side_effect=RuntimeError), \
             patch.object(ctypes,'windll',create=True) as win:
            self.assertEqual(u.background(),1)
        win.user32.MessageBoxW.assert_called_once()
        snap=u.read_status(self.path)
        self.assertEqual(snap['state'],'failed')
        self.assertIn('Launcher stopped: RuntimeError',[t for _,t in snap['lines']])

    def test_background_reports_invalid_data_once_real_lock_is_owned(self):
        import ctypes
        with patch.dict(u.os.environ,LOCALAPPDATA=str(self.folder),EDITOR_DATA=str(self.path.parent/'bad')), \
             patch.object(u,'WINDOWS',True),patch.object(u,'is_admin',return_value=True), \
             patch.object(u,'_main_locked') as work,patch.object(ctypes,'windll',create=True) as win:
            self.assertEqual(u.background(),1)
        work.assert_not_called();win.user32.MessageBoxW.assert_called_once()
        snap=u.read_status(self.path)
        self.assertEqual(snap['state'],'failed')
        self.assertIn('Keep data and versions separate',[t for _,t in snap['lines']])


class LocalVisionAdmission(unittest.TestCase):
    def setUp(self):
        from unittest.mock import MagicMock
        import editor_ai as e
        self.e=e
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(e,'CACHE',self.home))
        self.enterContext(patch.object(e,'_VIS',{}))
        self.enterContext(patch.dict(os.environ,EDITOR_VISION='',EDITOR_AESTHETIC='',
                                     EDITOR_SIGLIP='google/siglip-base-patch16-224'))
        self.torch=Mock()
        self.torch.cuda.is_available.return_value=False
        self.torch.no_grad.return_value=contextlib.nullcontext()
        self.enterContext(patch.object(e,'ensure_torch',return_value=self.torch))
        self.enterContext(patch.object(e,'ensure_pkg',return_value=True))
        self.hub=Mock();self.transformers=Mock()
        self.enterContext(patch.dict(sys.modules,{'huggingface_hub':self.hub,'transformers':self.transformers}))
        self.model=Mock();self.model.to.return_value=self.model;self.model.eval.return_value=self.model
        self.embedding=MagicMock();self.model.get_text_features.return_value=self.embedding
        self.proc=Mock()
        class Batch(dict):
            def to(self,device):return self
        self.proc.return_value=Batch(input_ids=Mock())
        self.mlp=Mock();self.mlp.to.return_value=self.mlp;self.mlp.eval.return_value=self.mlp
        self.torch.nn.Sequential.return_value=self.mlp
        self.torch.load.return_value={'layers.fixture':Mock()}

    def snapshot(self,repo,revision='a'*40):
        folder=self.home/('models--'+repo.replace('/','--'))/'snapshots'/revision
        folder.mkdir(parents=True)
        (folder/'config.json').write_text('{}')
        (folder/'model.safetensors').write_bytes(b'local metadata fixture; not model weights')
        (folder/'preprocessor_config.json').write_text('{}')
        return folder

    def test_existing_siglip_snapshot_never_constructs_model_from_online_id(self):
        repo='google/siglip-base-patch16-224'
        local=self.snapshot(repo)
        self.hub.snapshot_download.return_value=str(local)
        online=[]
        def construct(path,**kw):
            if path!=str(local.resolve()) or kw.get('local_files_only') is not True:
                online.append((path,kw.get('local_files_only',False)))
                raise OSError('fixture blocks legacy metadata lookup')
            return self.model
        self.transformers.AutoModel.from_pretrained.side_effect=construct
        self.transformers.AutoProcessor.from_pretrained.return_value=self.proc
        result=self.e.siglip()
        self.assertEqual(online,[],'cached SigLIP was still resolved from the network-facing model name')
        self.assertIsNotNone(result)
        self.hub.snapshot_download.assert_called_once_with(repo_id=repo,local_files_only=True,token=False)
        self.transformers.AutoModel.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False,weights_only=True)
        self.transformers.AutoProcessor.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False)
        self.assertIs(result[0],self.model);self.assertIs(result[1],self.proc)

    def test_existing_clip_snapshot_and_head_use_same_local_processor_and_model(self):
        repo='openai/clip-vit-large-patch14'
        local=self.snapshot(repo,revision='b'*40)
        head=self.home/'laion_aesthetic_l14.pth';head.write_bytes(b'local metadata fixture; not weights')
        self.hub.snapshot_download.return_value=str(local)
        self.transformers.CLIPModel.from_pretrained.return_value=self.model
        self.transformers.CLIPProcessor.from_pretrained.return_value=self.proc
        with patch.object(self.e,'fetch_asset',side_effect=AssertionError('runtime asset fetch')) as fetch:
            result=self.e.aesthetic()
        fetch.assert_not_called()
        self.assertIsNotNone(result)
        self.assertIs(result[0],self.model);self.assertIs(result[1],self.proc)
        self.hub.snapshot_download.assert_called_once_with(repo_id=repo,local_files_only=True,token=False)
        self.transformers.CLIPModel.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False,weights_only=True)
        self.transformers.CLIPProcessor.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False)
        self.torch.load.assert_called_once_with(str(head),map_location='cpu',weights_only=True)
        status=self.e.optional_vision_report()
        self.assertIn('CLIP aesthetic features: local model and head loaded',status)
        self.assertNotIn(str(local),status)
        self.assertNotIn(str(head),status)

    def test_cache_miss_is_skipped_without_remote_retry_or_private_path(self):
        self.hub.snapshot_download.side_effect=OSError('PRIVATE_CACHE_PATH_SENTINEL')
        before=dict(os.environ)
        with patch.object(self.e,'log') as logs:
            self.assertIsNone(self.e.siglip())
            self.assertIsNone(self.e.vision_describe([object()]))
        self.hub.snapshot_download.assert_called_once_with(repo_id='google/siglip-base-patch16-224',local_files_only=True,token=False)
        self.transformers.AutoModel.from_pretrained.assert_not_called()
        self.transformers.AutoProcessor.from_pretrained.assert_not_called()
        status=self.e.optional_vision_report()
        self.assertIn('local snapshot unavailable; optional semantic scoring skipped',status)
        self.assertNotIn('PRIVATE_CACHE_PATH_SENTINEL',status+str(logs.call_args_list))
        self.assertEqual(dict(os.environ),before)

    def test_explicit_local_model_path_uses_exact_directory_and_no_cache_request(self):
        local=self.home/'Explicit reviewed model with spaces';local.mkdir()
        (local/'config.json').write_text('{}');(local/'pytorch_model.bin').write_bytes(b'local metadata fixture')
        self.transformers.AutoModel.from_pretrained.return_value=self.model
        self.transformers.AutoProcessor.from_pretrained.return_value=self.proc
        with patch.dict(os.environ,EDITOR_SIGLIP=str(local)):
            self.assertIsNotNone(self.e.siglip())
        self.hub.snapshot_download.assert_not_called()
        self.transformers.AutoModel.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False,weights_only=True)
        self.transformers.AutoProcessor.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False)
        self.assertNotIn(str(local),self.e.optional_vision_report())

    def test_incomplete_or_adapter_redirect_snapshot_is_not_constructed(self):
        local=self.snapshot('google/siglip-base-patch16-224')
        self.hub.snapshot_download.return_value=str(local)
        (local/'model.safetensors').unlink()
        self.assertIsNone(self.e.siglip())
        self.e._VIS.clear()
        (local/'model.safetensors').write_bytes(b'local metadata fixture')
        (local/'adapter_config.json').write_text('{"base_model_name_or_path":"another/remote-model"}')
        self.assertIsNone(self.e.siglip())
        self.transformers.AutoModel.from_pretrained.assert_not_called()
        self.transformers.AutoProcessor.from_pretrained.assert_not_called()
        self.assertIn('optional semantic scoring skipped',self.e.optional_vision_report())

    def test_aesthetic_head_missing_does_not_trigger_runtime_asset_provisioning(self):
        with patch.dict(os.environ,EDITOR_ASSETS=str(self.home/'approved-registry-metadata.json')), \
             patch.object(self.e,'fetch_asset',side_effect=AssertionError('runtime asset download attempted')) as fetch:
            self.assertIsNone(self.e.aesthetic())
            self.assertIsNone(self.e.aesthetic_scores([object()]))
        fetch.assert_not_called()
        self.hub.snapshot_download.assert_not_called()
        self.transformers.CLIPModel.from_pretrained.assert_not_called()
        self.torch.load.assert_not_called()
        self.assertIn('local aesthetic head unavailable; scoring skipped',self.e.optional_vision_report())

    def test_diagnostics_reports_unchecked_models_without_looking_up_weights(self):
        bot=self.e.Bot.__new__(self.e.Bot);bot.send=Mock()
        with patch.object(self.e,'ai_status_report',return_value='Local reasoning fixture'):
            bot.command(1,{},'/diagnostics')
        text=bot.send.call_args.args[1]
        self.assertIn('SigLIP semantic features: not checked in this process',text)
        self.assertIn('CLIP aesthetic features: not checked in this process',text)
        self.hub.snapshot_download.assert_not_called()
        self.transformers.AutoModel.from_pretrained.assert_not_called()
        self.transformers.CLIPModel.from_pretrained.assert_not_called()

    def test_incomplete_processor_fails_locally_before_loading_large_model(self):
        local=self.snapshot('google/siglip-base-patch16-224')
        self.hub.snapshot_download.return_value=str(local)
        self.transformers.AutoProcessor.from_pretrained.side_effect=OSError('PRIVATE_PROCESSOR_PATH')
        with patch.object(self.e,'log') as logs:
            self.assertIsNone(self.e.siglip())
        self.transformers.AutoModel.from_pretrained.assert_not_called()
        self.transformers.AutoProcessor.from_pretrained.assert_called_once_with(str(local.resolve()),local_files_only=True,token=False,trust_remote_code=False)
        self.assertIn('optional semantic scoring skipped',self.e.optional_vision_report())
        self.assertNotIn('PRIVATE_PROCESSOR_PATH',self.e.optional_vision_report()+str(logs.call_args_list))

    def test_loaded_local_model_is_not_mislabeled_as_successful_visual_observation(self):
        import numpy as np
        local=self.snapshot('google/siglip-base-patch16-224')
        self.hub.snapshot_download.return_value=str(local)
        self.transformers.AutoModel.from_pretrained.return_value=self.model
        self.transformers.AutoProcessor.from_pretrained.return_value=self.proc
        self.assertIsNotNone(self.e.siglip())
        self.assertIn('visual observations not yet verified',self.e.optional_vision_report())
        self.proc.side_effect=OSError('PRIVATE_FEATURE_PATH')
        with patch.object(self.e,'log') as logs:
            self.assertIsNone(self.e.vision_describe([np.zeros((32,32,3),np.uint8)]))
        self.model.get_image_features.assert_not_called()
        status=self.e.optional_vision_report()
        self.assertIn('feature batch failed; continuing without optional observations',status)
        self.assertNotIn('PRIVATE_FEATURE_PATH',status+str(logs.call_args_list))


class LocalSegmentationAdmission(unittest.TestCase):
    def setUp(self):
        import types
        import editor_ai as e
        self.e=e
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(e,'CACHE',self.home))
        self.enterContext(patch.object(e,'_SEG',{}))
        self.enterContext(patch.dict(os.environ,EDITOR_ASSETS=''))
        self.mp=types.ModuleType('mediapipe')
        self.mp.Image=Mock();self.mp.ImageFormat=types.SimpleNamespace(SRGB='RGB')
        tasks=types.ModuleType('mediapipe.tasks')
        self.mpt=types.ModuleType('mediapipe.tasks.python')
        self.vision=types.ModuleType('mediapipe.tasks.python.vision')
        self.mpt.BaseOptions=Mock();self.mpt.vision=self.vision
        self.vision.ImageSegmenter=Mock();self.vision.ImageSegmenterOptions=Mock()
        self.vision.RunningMode=types.SimpleNamespace(IMAGE='image')
        self.mp.tasks=tasks;tasks.python=self.mpt
        self.enterContext(patch.dict(sys.modules,{'mediapipe':self.mp,'mediapipe.tasks':tasks,
            'mediapipe.tasks.python':self.mpt,'mediapipe.tasks.python.vision':self.vision}))

    def test_missing_tasks_model_never_attempts_unapproved_fetch(self):
        import requests
        fallback=Mock()
        with patch.object(requests,'get',side_effect=AssertionError('unapproved remote model request')) as fetch, \
             patch.object(self.e,'_pphumanseg',return_value=fallback):
            self.assertIs(self.e.person_segmenter(),fallback)
        fetch.assert_not_called()
        self.vision.ImageSegmenter.create_from_options.assert_not_called()

    def fixture_pin(self,name,raw):
        import hashlib
        from studio import runtime
        self.enterContext(patch.dict(runtime._SEGMENTATION_MODELS,{name:(len(raw),hashlib.sha256(raw).hexdigest())}))

    def test_exact_published_digest_path_loads_same_verified_tflite_bytes(self):
        import numpy as np
        raw=b'fixture model metadata only, not a model';self.fixture_pin('selfie_segmenter',raw)
        path=self.home/'selfie_segmenter.tflite';path.write_bytes(raw)
        # Even if the source changes after verification, Tasks sees only the
        # already verified buffer (not a path that would silently reopen it).
        def options(**kw):
            path.write_bytes(b'changed after admission')
            return Mock()
        self.mpt.BaseOptions.side_effect=options
        segmenter=self.vision.ImageSegmenter.create_from_options.return_value
        expected=np.full((4,4),.6,dtype=np.float32)
        mask=Mock();mask.numpy_view.return_value=expected
        segmenter.segment.return_value=Mock(confidence_masks=[mask])
        with patch.object(self.e,'_pphumanseg',side_effect=AssertionError('unexpected fallback')) as fallback, \
             patch.object(self.e,'fetch_asset',side_effect=AssertionError('unexpected fetch')) as fetch:
            func=self.e.person_segmenter()
            self.assertIsNotNone(func)
            self.assertIn('verified local MediaPipe model loaded',self.e.person_segmentation_report())
            np.testing.assert_array_equal(func(np.zeros((4,4,3),np.uint8)),expected)
        self.mpt.BaseOptions.assert_called_once_with(model_asset_buffer=raw)
        fallback.assert_not_called();fetch.assert_not_called()
        self.assertIn('returned a confidence mask (quality not established)',self.e.person_segmentation_report())
        self.assertNotIn(str(path),self.e.person_segmentation_report())

    def test_corrupt_default_digest_is_not_loaded_or_downloaded(self):
        import requests
        self.fixture_pin('selfie_segmenter',b'expected fixture')
        (self.home/'selfie_segmenter.tflite').write_bytes(b'changed! fixture')  # same size, different bytes
        with patch.object(requests,'get',side_effect=AssertionError('unapproved remote model request')) as fetch, \
             patch.object(self.e,'_pphumanseg',return_value=None):
            self.assertIsNone(self.e.person_segmenter())
        fetch.assert_not_called();self.mpt.BaseOptions.assert_not_called()
        self.assertIn('no verified local mask model; mask-dependent effects unavailable',self.e.person_segmentation_report())

    def test_explicit_approved_pin_uses_matching_local_bytes_without_fetch(self):
        import hashlib
        raw=b'alternate reviewed fixture bytes';(self.home/'selfie_segmenter.tflite').write_bytes(raw)
        registry=self.home/'registry.json';registry.write_text(json.dumps({'selfie_segmenter':dict(
            url='https://approved.invalid/compatible.tflite',sha256=hashlib.sha256(raw).hexdigest(),license_approved=True)}))
        with patch.dict(os.environ,EDITOR_ASSETS=str(registry)), \
             patch.object(self.e,'fetch_asset',side_effect=AssertionError('runtime provisioning')) as fetch:
            self.assertIsNotNone(self.e.person_segmenter())
        fetch.assert_not_called()
        self.mpt.BaseOptions.assert_called_once_with(model_asset_buffer=raw)

    def test_explicit_bad_pin_never_falls_back_to_matching_published_digest(self):
        import hashlib
        raw=b'published fixture';self.fixture_pin('selfie_segmenter',raw)
        (self.home/'selfie_segmenter.tflite').write_bytes(raw)
        registry=self.home/'registry.json'
        correct=hashlib.sha256(raw).hexdigest()
        for record in (dict(url='https://approved.invalid/model',sha256='a'*64,license_approved=True),
                       dict(url='https://approved.invalid/model',sha256=correct,license_approved=False),
                       dict(url='https://approved.invalid/model',sha256='invalid',license_approved=True)):
            with self.subTest(record=record):
                self.e._SEG.clear();registry.write_text(json.dumps({'selfie_segmenter':record}))
                with patch.dict(os.environ,EDITOR_ASSETS=str(registry)),patch.object(self.e,'_pphumanseg',return_value=None):
                    self.assertIsNone(self.e.person_segmenter())
        self.mpt.BaseOptions.assert_not_called()

    def test_verified_local_pphumanseg_fallback_passes_exact_onnx_buffer(self):
        import numpy as np
        raw=b'reviewed ONNX fixture bytes';self.fixture_pin('humanseg',raw)
        (self.home/'pphumanseg.onnx').write_bytes(raw)
        net=Mock();net.forward.return_value=np.zeros((1,2,192,192),np.float32)
        with patch.object(self.e.cv2.dnn,'readNetFromONNX',return_value=net) as loader, \
             patch.object(self.e,'fetch_asset',side_effect=AssertionError('runtime fallback download')) as fetch:
            func=self.e.person_segmenter()
            self.assertIsNotNone(func)
            mask=func(np.zeros((4,6,3),np.uint8))
        fetch.assert_not_called();loader.assert_called_once()
        self.assertEqual(loader.call_args.args[0].tobytes(),raw)
        self.assertEqual(mask.shape,(4,6));self.assertTrue(np.allclose(mask,.5))
        self.assertIn('verified local PP-HumanSeg loaded',self.e.person_segmentation_report())

    def test_unknown_pphumanseg_does_not_load_or_trigger_approved_registry_fetch(self):
        raw=b'unverified fallback bytes';(self.home/'pphumanseg.onnx').write_bytes(raw)
        registry=self.home/'registry.json';registry.write_text(json.dumps({'humanseg':dict(
            url='https://approved.invalid/model.onnx',sha256='a'*64,license_approved=True)}))
        with patch.dict(os.environ,EDITOR_ASSETS=str(registry)), \
             patch.object(self.e.cv2.dnn,'readNetFromONNX') as loader, \
             patch.object(self.e,'fetch_asset',side_effect=AssertionError('runtime provisioning')) as fetch:
            self.assertIsNone(self.e.person_segmenter())
        loader.assert_not_called();fetch.assert_not_called()
        self.assertIn('mask-dependent effects unavailable',self.e.person_segmentation_report())

    def test_existing_bundled_legacy_resource_remains_available(self):
        import types,numpy as np
        expected=np.ones((4,4),np.float32)*.6
        legacy=Mock();legacy.process.return_value=Mock(segmentation_mask=expected)
        factory=Mock(return_value=legacy)
        self.mp.solutions=types.SimpleNamespace(selfie_segmentation=types.SimpleNamespace(SelfieSegmentation=factory))
        with patch.object(self.e,'verified_segmentation_bytes',side_effect=AssertionError('no external model')) as verify:
            func=self.e.person_segmenter()
            np.testing.assert_array_equal(func(np.zeros((4,4,3),np.uint8)),expected)
        verify.assert_not_called();factory.assert_called_once_with(model_selection=1)
        self.assertIn('installed legacy MediaPipe resource loaded',self.e.person_segmentation_report())

    def test_invalid_confidence_mask_abstains_instead_of_fabricating_foreground(self):
        import numpy as np
        raw=b'reviewed TFLite fixture';self.fixture_pin('selfie_segmenter',raw)
        (self.home/'selfie_segmenter.tflite').write_bytes(raw)
        mask=Mock();mask.numpy_view.return_value=np.full((4,4),np.nan,dtype=np.float32)
        self.vision.ImageSegmenter.create_from_options.return_value.segment.return_value=Mock(confidence_masks=[mask])
        func=self.e.person_segmenter()
        self.assertIsNone(func(np.zeros((4,4,3),np.uint8)))
        self.assertIn('no valid confidence mask returned',self.e.person_segmentation_report())

    def test_diagnostics_does_not_initialize_segmentation_or_read_model(self):
        bot=self.e.Bot.__new__(self.e.Bot);bot.send=Mock()
        with patch.object(self.e,'ai_status_report',return_value='local AI fixture'), \
             patch.object(self.e,'verified_segmentation_bytes',side_effect=AssertionError('diagnostics must be read only')) as verify:
            bot.command(1,{},'/diagnostics')
        verify.assert_not_called()
        self.assertIn('Person segmentation: not checked in this process',bot.send.call_args.args[1])

    def test_incompatible_local_pphumanseg_output_is_not_admitted_as_a_mask(self):
        import numpy as np
        raw=b'reviewed-but-incompatible ONNX fixture';self.fixture_pin('humanseg',raw)
        (self.home/'pphumanseg.onnx').write_bytes(raw)
        net=Mock();net.forward.return_value=np.full((1,2,192,192),np.nan,dtype=np.float32)
        with patch.object(self.e.cv2.dnn,'readNetFromONNX',return_value=net):
            self.assertIsNone(self.e.person_segmenter())
        self.assertIn('no verified local mask model; mask-dependent effects unavailable',self.e.person_segmentation_report())


class LocalPoseAdmission(unittest.TestCase):
    def setUp(self):
        import editor_ai as e
        self.e=e
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='rtmo-path-fixture-')))
        self.cache=self.home/'editor-cache';self.cache.mkdir()
        self.torch_home=self.home/'torch-cache'
        self.hub=self.torch_home/'hub'/'checkpoints';self.hub.mkdir(parents=True)
        self.registry=self.home/'approved-assets.json'
        self.enterContext(patch.object(e,'CACHE',self.cache))
        self.enterContext(patch.object(e,'_POSE',{'model':None,'checked':False}))
        self.enterContext(patch.dict(os.environ,EDITOR_POSE='',EDITOR_ASSETS='',TORCH_HOME=str(self.torch_home)))
        self.rt=Mock();self.ort=Mock()
        self.ort.get_available_providers.return_value=['CPUExecutionProvider']
        self.enterContext(patch.dict(sys.modules,{'onnxruntime':self.ort,'rtmlib':self.rt}))
        self.enterContext(patch.object(e,'ensure_pkg',return_value=self.rt))
        self.rt.Body.side_effect=OSError('fixture blocks upstream default URL resolution')

    def test_missing_local_pair_does_not_invoke_upstream_default_downloader(self):
        with patch.object(self.e,'fetch_asset') as fetch:
            self.assertIsNone(self.e.pose_model())
        self.rt.Body.assert_not_called()
        self.rt.YOLOX.assert_not_called()
        self.rt.RTMPose.assert_not_called()
        fetch.assert_not_called()

    def approved_pair(self,folder=None):
        import hashlib
        folder=folder or self.hub
        payloads=[b'explicit detector fixture, not model weights',b'explicit pose fixture, not model weights']
        records={}
        paths=[]
        for (key,name),raw in zip(self.e._POSE_FILES.items(),payloads):
            path=folder/name;path.write_bytes(raw);paths.append(path)
            records[key]={'url':'https://example.invalid/fixture.onnx','sha256':hashlib.sha256(raw).hexdigest(),
                          'license_approved':True}
        self.registry.write_text(json.dumps(records))
        os.environ['EDITOR_ASSETS']=str(self.registry)
        return paths,payloads

    def test_exact_local_pair_constructs_low_level_balanced_models_from_verified_copies(self):
        paths,payloads=self.approved_pair()
        entries=[]
        det=Mock();est=Mock()
        def construct_det(path,**kw):
            self.assertEqual(Path(path).read_bytes(),payloads[0]);entries.append(Path(path))
            # Both inputs must already be copied and verified; later cache changes
            # cannot change the approved pose graph handed to RTMLib.
            paths[1].write_bytes(b'replaced after copying')
            return det
        def construct_est(path,**kw):
            self.assertEqual(Path(path).read_bytes(),payloads[1]);entries.append(Path(path))
            return est
        self.rt.YOLOX.side_effect=construct_det;self.rt.RTMPose.side_effect=construct_est
        self.ort.get_available_providers.return_value=['CUDAExecutionProvider','CPUExecutionProvider']
        with patch.object(self.e,'fetch_asset') as fetch:
            self.assertTrue(callable(self.e.pose_model()))
        fetch.assert_not_called();self.rt.Body.assert_not_called()
        self.rt.YOLOX.assert_called_once_with(str(entries[0]),model_input_size=(640,640),backend='onnxruntime',device='cuda')
        self.rt.RTMPose.assert_called_once_with(str(entries[1]),model_input_size=(192,256),to_openpose=False,backend='onnxruntime',device='cuda')
        for entry in entries:
            self.assertTrue(entry.is_absolute());self.assertNotIn(entry,paths);self.assertFalse(entry.exists())
        self.assertIn('loaded; gesture observations not yet verified',self.e.pose_report())

    def test_unapproved_pair_at_exact_legacy_cache_names_is_not_loaded(self):
        self.approved_pair();os.environ['EDITOR_ASSETS']=''
        self.assertIsNone(self.e.pose_model())
        self.rt.Body.assert_not_called();self.rt.YOLOX.assert_not_called();self.rt.RTMPose.assert_not_called()

    def test_missing_or_changed_graph_loads_neither_model(self):
        paths,_=self.approved_pair();paths[1].write_bytes(b'wrong graph')
        self.assertIsNone(self.e.pose_model())
        self.rt.YOLOX.assert_not_called();self.rt.RTMPose.assert_not_called()
        self.assertIn('approved local model pair unavailable',self.e.pose_report())
        self.assertNotIn(str(self.home),self.e.pose_report())
        self.e._POSE.update(checked=False,model=None);paths[1].unlink()
        self.assertIsNone(self.e.pose_model())
        self.rt.YOLOX.assert_not_called();self.rt.RTMPose.assert_not_called()

    def test_invalid_or_unlicensed_manifest_does_not_load_or_fall_back(self):
        self.approved_pair();valid=json.loads(self.registry.read_text())
        for key,value in [('license_approved',False),('sha256','abcd'),('url','http://example.invalid/fixture.onnx')]:
            self.e._POSE.update(checked=False,model=None)
            records=json.loads(json.dumps(valid));records['pose_rtmpose_m'][key]=value
            self.registry.write_text(json.dumps(records))
            with self.subTest(key=key):
                self.assertIsNone(self.e.pose_model())
                self.rt.YOLOX.assert_not_called();self.rt.RTMPose.assert_not_called();self.rt.Body.assert_not_called()

    def test_explicit_editor_cache_pair_is_admitted_without_legacy_cache(self):
        self.approved_pair(self.cache)
        self.assertTrue(callable(self.e.pose_model()))
        self.rt.Body.assert_not_called();self.rt.YOLOX.assert_called_once();self.rt.RTMPose.assert_called_once()

    def test_no_boxes_does_not_call_pose_estimator_or_claim_whole_image_gesture(self):
        self.approved_pair()
        import numpy as np
        det=Mock(return_value=np.empty((0,4)));est=Mock()
        self.rt.YOLOX.return_value=det;self.rt.RTMPose.return_value=est
        frame=np.zeros((80,120,3),np.uint8)
        self.assertEqual(self.e.pose_power(frame),0.0)
        est.assert_not_called();self.assertIn('no person detected',self.e.pose_report())
        # Incompatible/malformed boxes are an unknown observation, not a clean zero.
        for bad in ([[0,0,float('nan'),20]],[[20,30,10,5]],[[130,0,140,10]],[[10,20,30]]):
            with self.subTest(box=bad):
                det.return_value=bad;self.assertIsNone(self.e.pose_power(frame));est.assert_not_called()
                self.assertIn('inference failed',self.e.pose_report())

    def test_real_detector_boxes_and_finite_coco17_observations_are_used(self):
        self.approved_pair()
        import numpy as np
        det=Mock(return_value=np.array([[-10,1,80,70]]));est=Mock()
        self.rt.YOLOX.return_value=det;self.rt.RTMPose.return_value=est
        # Pure geometry fixtures, not a model inference or media generation.
        keypoints=np.full((1,17,2),20.,dtype=float);scores=np.full((1,17),.8)
        keypoints[0,5]=[30,40];keypoints[0,6]=[50,40]
        keypoints[0,9]=[1,5];keypoints[0,10]=[79,5]
        est.return_value=(keypoints,scores)
        frame=np.zeros((80,120,3),np.uint8)
        self.assertGreater(self.e.pose_power(frame),.5)
        self.assertIs(est.call_args.args[0],frame);self.assertEqual(est.call_args.kwargs['bboxes'],[[0.,1.,80.,70.]])
        self.assertIn('finite COCO17 observations',self.e.pose_report())
        # Exactly threshold confidences do not make a readable pose or crash.
        est.return_value=(keypoints,np.full((1,17),.3))
        self.assertEqual(self.e.pose_power(frame),0.0)
        for bad in ((keypoints[:,:16],scores), (keypoints,np.full((1,17),float('nan')))):
            est.return_value=bad;self.assertIsNone(self.e.pose_power(frame))

    def test_diagnostics_and_off_switch_do_not_load_or_check_models(self):
        bot=self.e.Bot.__new__(self.e.Bot);bot.send=Mock()
        with patch.object(self.e,'_stage_local_pose_pair') as stage,patch.object(self.e,'ai_status_report',return_value='Fixture'):
            bot.command(1,{},'/diagnostics')
            self.assertIn('RTMPose gesture evidence: not checked in this process',bot.send.call_args.args[1])
            os.environ['EDITOR_POSE']='off'
            self.assertIsNone(self.e.pose_model());self.assertIn('disabled by configuration',self.e.pose_report())
            stage.assert_not_called();self.rt.Body.assert_not_called();self.rt.YOLOX.assert_not_called()


class EncoderProfileAdmission(unittest.TestCase):
    def setUp(self):
        import editor_ai as e
        self.e=e
        self.enterContext(patch.multiple(e,W=1920,H=1080,FPS=60,_ENC=None,_ENC_PROFILE=None))

    def test_old_cheap_probe_can_pass_a_hardware_encoder_that_rejects_actual_settings(self):
        calls=[]
        def process(cmd,**kw):
            calls.append(cmd)
            if cmd[0]==self.e.FFPROBE:
                info={'streams':[{'codec_name':'h264','profile':'High','width':1920,'height':1080,
                                  'pix_fmt':'yuv420p','avg_frame_rate':'60/1','nb_read_frames':'8'}]}
                return subprocess.CompletedProcess(cmd,0,json.dumps(info).encode(),b'')
            encoder=cmd[cmd.index('-c:v')+1]
            # This strict test double models a driver that supports the legacy
            # cheap probe but not the production NVENC preset/frame rate.
            if encoder=='h264_nvenc' and '-preset' not in cmd:
                return subprocess.CompletedProcess(cmd,0,b'',b'')
            if encoder!='libx264':
                return subprocess.CompletedProcess(cmd,1,b'',b'profile unavailable')
            Path(cmd[-1]).touch()
            return subprocess.CompletedProcess(cmd,0,b'',b'')
        with patch.object(self.e,'sh',side_effect=process):
            self.assertEqual(self.e.pick_encoder(),'libx264')
        self.assertIn(self.e.master_args('h264_nvenc'),[c[c.index('-c:v'):c.index('-c:v')+len(self.e.master_args('h264_nvenc'))] for c in calls if '-c:v' in c])

    def test_auto_profile_cache_never_leaks_to_other_geometry_rate_or_explicit_override(self):
        def support(enc):return enc==('h264_nvenc' if self.e.W==1920 and self.e.FPS==60 else 'libx264')
        with patch.object(self.e,'_encoder_profile_passes',side_effect=support) as probe:
            self.assertEqual(self.e.pick_encoder(),'h264_nvenc');self.assertEqual(self.e.selected_encoder(),'h264_nvenc')
            self.assertEqual(self.e.pick_encoder(),'h264_nvenc');probe.assert_called_once_with('h264_nvenc')
            with patch.multiple(self.e,W=1080,H=1920):
                self.assertEqual(self.e.pick_encoder(),'libx264')
                self.assertEqual(self.e.pick_encoder(),'libx264');self.assertEqual(probe.call_count,5)
                with patch.object(self.e,'_ENC','libx264'),patch.object(self.e,'FPS',30):
                    self.assertEqual(self.e.pick_encoder(),'libx264');self.assertEqual(self.e.selected_encoder(),'libx264')
                    self.assertEqual(probe.call_count,5)
            with patch.object(self.e,'FPS',30):
                self.assertEqual(self.e.pick_encoder(),'libx264');self.assertGreater(probe.call_count,5)

    def test_successful_encode_with_wrong_decoded_profile_is_not_admitted(self):
        standard={'codec_name':'h264','profile':'High','width':1920,'height':1080,'pix_fmt':'yuv420p',
                  'avg_frame_rate':'60/1','nb_read_frames':'8'}
        output=standard.copy()
        def process(cmd,**kw):
            if cmd[0]==self.e.FFPROBE:
                return subprocess.CompletedProcess(cmd,0,json.dumps({'streams':[output]}).encode(),b'')
            Path(cmd[-1]).touch();return subprocess.CompletedProcess(cmd,0,b'',b'')
        with patch.object(self.e,'sh',side_effect=process):
            self.assertTrue(self.e._encoder_profile_passes('libx264'))
            for k,v in [('nb_read_frames','7'),('width',1080),('height',1920),('profile','Main'),
                        ('pix_fmt','yuv444p'),('avg_frame_rate','30/1'),('codec_name','hevc')]:
                with self.subTest(field=k):
                    output=standard.copy();output[k]=v
                    self.assertFalse(self.e._encoder_profile_passes('libx264'))

    def test_no_encoder_fails_early_without_unverified_cpu_claim(self):
        with patch.object(self.e,'_encoder_profile_passes',return_value=False) as probe:
            with self.assertRaisesRegex(RuntimeError,'No usable H.264 encoder.*1920x1080 at 60 fps'):
                self.e.pick_encoder()
            self.assertEqual([x.args[0] for x in probe.call_args_list],list(self.e._ENCODER_CANDIDATES))
            self.assertIsNone(self.e.selected_encoder())

    def test_real_cpu_silent_video_profile_and_decoded_frame_count(self):
        # Video-only generated black frames, no audio, models, or hardware probes.
        if not __import__('shutil').which(self.e.FFMPEG) or not __import__('shutil').which(self.e.FFPROBE):
            self.skipTest('FFmpeg/ffprobe not installed')
        for w,h in [(1920,1080),(1080,1920)]:
            with self.subTest(width=w,height=h),patch.multiple(self.e,W=w,H=h):
                self.assertTrue(self.e._encoder_profile_passes('libx264'))
