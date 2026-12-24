import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import benchmark
import pilot
import updater as u


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'EditorAI'
        self.root = self.home / 'EditorAI-versions'
        self.root.mkdir()
        self.enterContext(patch.object(u, 'WINDOWS', False))
        self.enterContext(patch.object(u, 'Github', side_effect=AssertionError))
        def runtime(slot):
            exe = u.python(slot)
            exe.parent.mkdir(parents=True)
            exe.touch()
        self.install = self.enterContext(patch.object(u, 'provision', side_effect=runtime))
        self.health = self.enterContext(patch.object(u, 'health'))

    def test_paired_launch_reuses_slot_and_preserves_selection(self):
        selection = self.root / 'selection.json'
        sha = '1' * 40
        pinned = dict(active='9.40-dev', selected='9.40-dev', previous=None,
                      installed={'9.40-dev':['9.40-dev',sha,'2'*64]})
        selection.write_text(json.dumps(pinned))
        binding = dict(owner=11, bot=22, data=str(self.data), offset=7)
        (self.root/'telegram.json').write_text(json.dumps(binding))
        api = Mock(bot=22)
        api.poll.return_value = [dict(update_id=7,message=dict(text='/stopbot',
            chat=dict(id=11,type='private'), **{'from':dict(id=11,is_bot=False)}))]
        with patch.object(u,'setup',side_effect=AssertionError), patch.object(u,'Telegram',return_value=api), \
             patch.object(u,'Engine') as engine, patch.object(u,'protect',return_value=b'fixture'):
            binding['protected']='00'
            (self.root/'telegram.json').write_text(json.dumps(binding))
            engine.return_value.close.return_value=0
            api.poll.side_effect=[api.poll.return_value,AssertionError()]
            self.assertEqual(pilot.run(self.home,pilot.HERE,self.data),0)
            slot = engine.call_args.args[0]
            self.assertEqual(slot,pilot.Snapshot(pilot.HERE).install(self.root))
            self.assertEqual(json.loads(selection.read_text()),pinned)
            self.assertEqual(json.loads((self.root/'telegram.json').read_text())['offset'],8)
            self.install.assert_called_once()
            (slot/'app'/'editor_ai.py').write_bytes(b'changed')
            with self.assertRaises(u.Failure):
                pilot.Snapshot(pilot.HERE).install(self.root)

    def test_first_launch_pairs_then_serves_same_data(self):
        api = Mock(bot=22)
        api.call.return_value = {'id':22}
        api.poll.return_value = [dict(update_id=4,message=dict(text='/start fixture',
            chat=dict(id=11,type='private'), **{'from':dict(id=11,is_bot=False)}))]
        with patch.object(u,'Telegram',return_value=api), patch.object(u.secrets,'token_hex',return_value='fixture'), \
             patch.dict(u.os.environ,TELEGRAM_BOT_TOKEN='fixture'), patch.object(u,'protect',return_value=b'fixture'), \
             patch.object(u,'serve',return_value=0) as serve:
            api.poll.side_effect=[api.poll.return_value,AssertionError()]
            self.assertEqual(pilot.run(self.home,pilot.HERE,self.data),0)
            binding=json.loads((self.root/'telegram.json').read_text())
            self.assertEqual((binding['owner'],binding['bot'],binding['offset']),(11,22,5))
            self.assertEqual(serve.call_args.args[:2],(self.root,self.data))
            self.assertIs(serve.call_args.kwargs['control'],pilot.PilotControl)

    def test_check_does_not_pair(self):
        with patch.object(u,'setup',side_effect=AssertionError), patch.object(u,'serve',side_effect=AssertionError), patch.object(u,'execute') as execute:
            self.assertEqual(pilot.run(self.home,pilot.HERE,self.data,True),0)
            self.assertTrue(self.health.called)
            self.assertIn('benchmark.py',execute.call_args.args[0])

    def test_interrupted_install_never_marks_ready(self):
        self.health.side_effect = u.Failure('broken runtime')
        with self.assertRaises(u.Failure):
            pilot.run(self.home,pilot.HERE,self.data)
        self.assertFalse(list(self.root.glob('pilot-*.json')))

    def test_conflicting_worker_blocks_provisioning(self):
        with u.locked(self.root/'engine-guard'), self.assertRaises(u.Failure):
            pilot.run(self.home,pilot.HERE,self.data)
        self.install.assert_not_called()

class OfflineBenchmarkTests(unittest.TestCase):
    def test_windows_popen_supplies_explicit_resolved_executable(self):
        class Base:
            def __init__(self, args, bufsize, executable, *rest, **kwargs):
                self.executable = executable
        search = Mock(return_value=r'C:\Program Files\FFmpeg\ffmpeg.exe')
        popen = benchmark.explicit_windows_popen(Base, search)
        result = popen(['ffmpeg', '-version'])
        search.assert_called_once_with('ffmpeg')
        self.assertEqual(result.executable, r'C:\Program Files\FFmpeg\ffmpeg.exe')

    def test_windows_popen_rejects_unknown_ambiguous_or_script_commands(self):
        class Base:
            def __init__(self, *args, **kwargs):
                raise AssertionError('must not launch')
        search = Mock(return_value=r'C:\tools\ffmpeg.cmd')
        popen = benchmark.explicit_windows_popen(Base, search)
        for args in (['cmd.exe'], 'ffmpeg -version', ['ffmpeg'], []):
            with self.subTest(args=args), self.assertRaises(RuntimeError):
                popen(args)
        with self.assertRaises(RuntimeError):
            popen(['ffmpeg'], executable='cmd.exe')

    def test_missing_audit_executable_and_network_fail_closed(self):
        with self.assertRaises(RuntimeError):
            benchmark.offline('subprocess.Popen', (None, 'ffmpeg -version', None, None))
        with self.assertRaises(RuntimeError):
            benchmark.offline('socket.connect', (None, None))
        benchmark.offline('subprocess.Popen', ('ffmpeg.exe', [], None, None))

    def test_synthetic_fixture_transcript_is_explicitly_empty(self):
        self.assertEqual(benchmark.synthetic_no_speech('fixture.mp4', 18, None), ([], [], None))

    def test_dashboard_closes_database_before_render_cleanup(self):
        from studio import dashboard
        connection = Mock()
        connection.execute.return_value.fetchall.return_value = []
        with tempfile.TemporaryDirectory() as folder, patch.object(dashboard.sqlite3, 'connect', return_value=connection):
            dashboard.refresh(Path(folder))
            connection.close.assert_called_once()
