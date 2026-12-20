"""No private files, models, Windows package downloads or network needed."""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock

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


class WindowsElevation(unittest.TestCase):
    def test_request_and_reentry(self):
        import updater as u
        with tempfile.TemporaryDirectory(prefix='Editor AI & ') as folder, \
             patch.dict(u.os.environ,LOCALAPPDATA=folder,EDITOR_DATA=folder+'/my data'), \
             patch.object(u,'WINDOWS',True), patch.object(u,'launch_background',return_value=0) as run, \
             patch.object(u,'is_admin',return_value=False) as admin, \
             patch.object(u,'request_admin',return_value=True) as request:
            self.assertEqual(u.startup([]),0)
            run.assert_not_called()
            args=request.call_args.args[0]
            self.assertEqual(args[:4],['-I','-B',str(Path(u.__file__).resolve()),'--admin-launch'])
            self.assertEqual(u.startup(args[3:]),1)
            admin.return_value=True
            self.assertEqual(u.startup(['--admin-launch',folder+'other',args[-1]]),1)
            run.assert_not_called()
            self.assertEqual(u.startup(args[3:]),0)
            run.assert_called_once_with()
            self.assertEqual(u.startup([]),0)
            request.assert_called_once()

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
