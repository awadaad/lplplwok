"""Offline installer plan and failure behavior; no packages are installed."""
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import windows_prerequisites as p


class PrerequisiteTests(unittest.TestCase):
    def run_plan(self, present, install=True, failures=()):
        calls, messages = [], []
        def which(name):
            return name if name == 'winget' or name in present else None
        def run(command, **kwargs):
            calls.append(command)
            if command[0] == 'winget':
                package = command[command.index('--id') + 1]
                if package not in failures:
                    for _, pkg, exe, _ in p.PROGRAMS:
                        if pkg == package:
                            present.add(exe)
                            if exe == 'ffmpeg':
                                present.add('ffprobe')
                return SimpleNamespace(returncode=1 if package in failures else 0)
            return SimpleNamespace(returncode=0)
        with patch.object(p.sys, 'version_info', (3, 12, 0)), patch.object(p.struct, 'calcsize', return_value=8):
            ok = p.install_programs(install, run=run, which=which, refresh=lambda: None, out=messages.append)
        return ok, calls, messages

    def test_installs_only_missing_with_fixed_ids_and_detects_ffprobe(self):
        ok, calls, _ = self.run_plan({'git'})
        installs = [c for c in calls if c[0] == 'winget']
        self.assertTrue(ok)
        self.assertEqual([c[c.index('--id') + 1] for c in installs],
                         ['GitHub.cli', 'Gyan.FFmpeg', 'DenoLand.Deno', 'Ollama.Ollama'])
        self.assertTrue(all('--exact' in c and '--source' in c for c in installs))

    def test_failed_install_returns_failure(self):
        ok, _, messages = self.run_plan(set(), failures={'Ollama.Ollama'})
        self.assertFalse(ok)
        self.assertTrue(any('Still unavailable: Ollama' in m for m in messages))

    def test_check_does_not_install(self):
        ok, calls, _ = self.run_plan(set(), install=False)
        self.assertFalse(ok)
        self.assertFalse(any(c[0] == 'winget' for c in calls))

    def test_missing_ffprobe_after_ffmpeg_is_reported(self):
        existing = {exe for _, _, exe, _ in p.PROGRAMS} - {'ffprobe'}
        ok, calls, messages = self.run_plan(existing)
        self.assertFalse(ok)
        self.assertFalse(any(c[0] == 'winget' for c in calls))
        self.assertTrue(any('Still unavailable: ffprobe' in m for m in messages))

    def test_probe_timeout_is_missing(self):
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired('program', 30)
        self.assertFalse(p.executable_works('git', ('--version',), timeout, lambda _: 'git'))

    def test_rejects_wrong_python_before_install(self):
        with patch.object(p.sys, 'version_info', (3, 13, 0)):
            self.assertFalse(p.install_programs(True, run=lambda *a, **k: self.fail(),
                                                which=lambda _: 'winget', refresh=lambda: None, out=lambda _: None))


class KnownNativePathTests(unittest.TestCase):
    """Use disposable byte markers and fake process/API calls, never execute a binary."""

    PREFIX=('Microsoft','WinGet','Packages','Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe',
            'ffmpeg-9.1-full_build','bin')

    def setUp(self):
        import hashlib, os, tempfile
        from pathlib import Path
        import updater as u
        self.u=u;self.os=os;self.hashlib=hashlib
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.bin=self.root.joinpath(*self.PREFIX);self.bin.mkdir(parents=True)
        self.hashes={}
        for tool in ('ffmpeg','ffprobe'):
            exe=self.bin/(tool+'.exe');exe.write_bytes(('fixture-'+tool).encode())
            self.hashes[tool]=hashlib.sha256(exe.read_bytes()).hexdigest()
        self.other=self.root/'other';self.other.mkdir()
        self.environ={'LOCALAPPDATA':str(self.root),'PATH':str(self.other)}

    def which(self, tool, path=None):
        from pathlib import Path
        for folder in (path if path is not None else self.os.environ.get('PATH','')).split(self.os.pathsep):
            candidate=Path(folder)/(tool+'.exe')
            if candidate.is_file():return str(candidate)
        return None

    def run_probe(self,args,**kwargs):
        from pathlib import Path
        path=Path(args[0]);self.assertTrue(path.samefile(self.bin/(path.stem+'.exe')))
        self.assertEqual(args[1:],['-version'])
        return SimpleNamespace(returncode=0,stdout=(path.stem+' version 9.1-full_build-www.gyan.dev fixture\n').encode())

    def test_managed_start_recovers_known_installed_pair_before_worker(self):
        u=self.u
        def serve(root,data,source):
            # Both health subprocesses and the private worker inherit this
            # process PATH. Previously neither known binary was discoverable.
            child=u.environment()
            for tool in ('ffmpeg','ffprobe'):
                self.assertIsNotNone(self.which(tool,child['PATH']))
                from pathlib import Path
                self.assertTrue(Path(self.which(tool,child['PATH'])).samefile(self.bin/(tool+'.exe')))
            return 0
        with patch.dict(self.os.environ,self.environ,clear=True),patch.object(u,'WINDOWS',True), \
             patch.object(u,'FFMPEG_FALLBACK_SHA256',self.hashes,create=True), \
             patch.object(u.shutil,'which',side_effect=self.which),patch.object(u.subprocess,'run',side_effect=self.run_probe), \
             patch.object(u,'serve',side_effect=serve) as worker:
            self.assertEqual(u.main(['run'],source=object(),home=self.root),0)
        worker.assert_called_once()


    def recover(self,run=None,which=None):
        u=self.u
        with patch.object(u,'FFMPEG_FALLBACK_SHA256',self.hashes), \
             patch.object(u.shutil,'which',side_effect=which or self.which), \
             patch.object(u.subprocess,'run',side_effect=run or self.run_probe) as probe:
            status=u.recover_ffmpeg_path(self.environ)
        return status,probe

    def test_future_or_custom_configured_path_is_not_overridden(self):
        for tool in ('ffmpeg','ffprobe'):
            (self.other/(tool+'.exe')).write_bytes(b'configured future version')
        original=dict(self.environ)
        status,probe=self.recover()
        self.assertEqual(status,'configured');self.assertEqual(self.environ,original)
        probe.assert_not_called()

    def test_changed_hash_or_incomplete_pair_is_never_executed(self):
        ffprobe=self.bin/'ffprobe.exe';original=dict(self.environ)
        ffprobe.write_bytes(b'changed unverified bytes')
        status,probe=self.recover()
        self.assertEqual(status,'unavailable');self.assertEqual(self.environ,original);probe.assert_not_called()
        ffprobe.unlink()
        status,probe=self.recover()
        self.assertEqual(status,'unavailable');self.assertEqual(self.environ,original);probe.assert_not_called()

    def test_no_recursive_search_or_unreviewed_nested_version(self):
        self.bin.parent.rename(self.bin.parent.with_name('ffmpeg-9.2-full_build'))
        original=dict(self.environ)
        status,probe=self.recover()
        self.assertEqual(status,'unavailable');self.assertEqual(self.environ,original);probe.assert_not_called()

    def test_reparse_directory_or_binary_fails_closed_before_execution(self):
        import stat
        from pathlib import Path
        path_lstat=Path.lstat
        original=dict(self.environ)
        for blocked in (self.bin.parent,self.bin/'ffmpeg.exe'):
            def lstat(path,*a,**kw):
                value=path_lstat(path,*a,**kw)
                if path==blocked:
                    return SimpleNamespace(st_mode=value.st_mode,st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return value
            with self.subTest(path=blocked.name),patch.object(Path,'lstat',lstat):
                status,probe=self.recover()
            self.assertEqual(status,'unavailable');self.assertEqual(self.environ,original);probe.assert_not_called()

    def test_version_mismatch_and_samefile_check_prevent_path_mutation(self):
        original=dict(self.environ)
        def wrong_banner(args,**kw):
            value=self.run_probe(args,**kw)
            if args[0].endswith('ffprobe.exe'):
                value.stdout=b'ffprobe version 9.2-full_build-www.gyan.dev fixture\n'
            return value
        status,probe=self.recover(run=wrong_banner)
        self.assertEqual(status,'unavailable');self.assertEqual(self.environ,original)
        self.assertEqual(probe.call_count,2)
        other=self.other/'wrong-probe.exe';other.write_bytes(b'not the verified file')
        def wrong_lookup(tool,path=None):
            if path!=original['PATH'] and tool=='ffprobe':return str(other)
            return self.which(tool,path)
        status,probe=self.recover(which=wrong_lookup)
        self.assertEqual(status,'unavailable');self.assertEqual(self.environ,original);probe.assert_not_called()

    def test_successful_pair_recovery_is_process_only_and_scrubs_probe_credentials(self):
        self.environ.update(TELEGRAM_BOT_TOKEN='fixture-secret',GH_TOKEN='fixture-secret',EDITOR_DATA='fixture-private')
        original=dict(self.environ)
        def probe(args,**kw):
            self.assertFalse({'TELEGRAM_BOT_TOKEN','GH_TOKEN','EDITOR_DATA'}&kw['env'].keys())
            self.assertEqual(kw['timeout'],10)
            self.assertEqual(kw['cwd'],self.bin)
            return self.run_probe(args,**kw)
        status,run=self.recover(run=probe)
        self.assertEqual(status,'recovered');self.assertEqual(run.call_count,2)
        self.assertEqual(self.environ,dict(original,PATH=str(self.bin)+self.os.pathsep+original['PATH']))
        # A later config path lookup does not rehash or execute another probe.
        status,run=self.recover()
        self.assertEqual(status,'configured');run.assert_not_called()

    def test_unavailable_pair_fails_before_worker_or_dependency_download(self):
        u=self.u;(self.bin/'ffprobe.exe').unlink()
        with patch.dict(self.os.environ,self.environ,clear=True),patch.object(u,'WINDOWS',True), \
             patch.object(u,'FFMPEG_FALLBACK_SHA256',self.hashes), \
             patch.object(u.shutil,'which',side_effect=self.which),patch.object(u.subprocess,'run') as probe, \
             patch.object(u,'serve') as worker,patch.object(u,'provision') as install, \
             patch.object(u,'announce') as messages:
            self.assertEqual(u.main(['run'],source=object(),home=self.root),1)
            self.assertIn('No editor runtime download started',str(messages.call_args))
        worker.assert_not_called();install.assert_not_called();probe.assert_not_called()

    def test_prerequisite_installer_reuses_checked_pair_without_reinstall(self):
        u=self.u;calls=[]
        def which(tool,path=None):
            return self.which(tool,path) if tool in ('ffmpeg','ffprobe') else tool
        def run(args,**kwargs):
            calls.append(args)
            self.assertNotEqual(args[0],'winget')  # all programs already installed
            if kwargs.get('stdout')==subprocess.PIPE and args[0].endswith('.exe'):
                return self.run_probe(args,**kwargs)
            return SimpleNamespace(returncode=0)
        with patch.dict(self.os.environ,self.environ,clear=True),patch.object(u,'FFMPEG_FALLBACK_SHA256',self.hashes), \
             patch.object(u.shutil,'which',side_effect=which),patch.object(u.subprocess,'run',side_effect=run), \
             patch.object(p.runpy,'run_path',return_value={'recover_ffmpeg_path':u.recover_ffmpeg_path}) as load:
            self.assertTrue(p.install_programs(install=True,run=run,which=which,
                refresh=lambda:p.recover_installed_ffmpeg(self.os.environ),out=lambda _:None))
            from pathlib import Path
            self.assertTrue(Path(load.call_args.args[0]).samefile(Path(u.__file__)))
        load.assert_called_once()
        self.assertGreaterEqual(len(calls),2)

    def test_pilot_checks_media_tools_before_snapshot_install(self):
        import pilot
        u=self.u
        def snapshot(folder):
            self.assertEqual(self.os.environ['PATH'].split(self.os.pathsep)[0],str(self.bin))
            return SimpleNamespace(install=lambda root:self.root/'snapshot')
        with patch.dict(self.os.environ,self.environ,clear=True),patch.object(u,'WINDOWS',True), \
             patch.object(u,'FFMPEG_FALLBACK_SHA256',self.hashes), \
             patch.object(u.shutil,'which',side_effect=self.which),patch.object(u.subprocess,'run',side_effect=self.run_probe), \
             patch.object(pilot,'Snapshot',side_effect=snapshot) as source,patch.object(u,'setup'), \
             patch.object(u,'serve',return_value=0):
            self.assertEqual(pilot.run(self.root,self.root,self.root/'EditorAI'),0)
        source.assert_called_once()

    def test_bat_has_checked_known_python312_fallback_no_install(self):
        from pathlib import Path
        text=(Path(self.u.__file__).parent/'start_editor_bot.bat').read_text().lower()
        self.assertIn('if errorlevel 1 goto knownpython',text)
        self.assertIn('%localappdata%\\programs\\python\\python312\\python.exe',text)
        self.assertIn('"%editor_local_python%" -i updater.py %*',text)
        self.assertEqual(text.count("struct.calcsize('p') != 8"),3)
        self.assertNotIn('winget install',text)


if __name__ == '__main__':
    unittest.main()
