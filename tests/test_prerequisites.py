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


if __name__ == '__main__':
    unittest.main()
