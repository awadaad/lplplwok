import contextlib
import io
import subprocess
import sys
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import updater as u


class Source:
    def __init__(self):
        self.refs={}
        self.trees={}
        self.offline=False

    def add(self,v,schema=1):
        tree={name:b'' for name in u.REQUIRED}
        engine='.'.join(map(str,u.number(v)))+'-dev'
        tree['editor_ai.py']=f'VERSION = "{engine}"'.encode()
        tree['compatibility.json']=json.dumps(dict(version=v,python='3.12',bootstrap=1,data_schema=schema)).encode()
        tree['SHA256SUMS']=''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n' for name,data in tree.items()).encode()
        sha=hashlib.sha1(tree['SHA256SUMS']).hexdigest()
        self.refs[v]=sha
        self.trees[sha]=tree
        return tree

    def releases(self):
        if self.offline:
            raise u.Failure('No access')
        return dict(self.refs)

    def files(self,sha):
        return self.trees[sha]


class Updates(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.data=self.home/'EditorAI'
        self.data.mkdir()
        (self.data/'my-edit').write_bytes(b'preserve')
        self.root=self.home/'EditorAI-versions'
        self.state=self.root/'selection.json'
        self.source=Source()
        self.source.add('9.27-dev')
        def provision(slot):
            p=u.python(slot)
            p.parent.mkdir(parents=True)
            p.touch()
        self.enterContext(patch.dict(os.environ,EDITOR_DATA=str(self.data)))
        self.enterContext(patch.object(u,'provision',side_effect=provision))
        self.health=self.enterContext(patch.object(u,'health'))
        self.start=Mock()

    def call(self,*args,ok=True):
        # Exercise the internal manager under its normal lock. Local CLI authorization
        # and Telegram dispatch are covered by test_supervisor.py.
        try:
            with u.locked(self.root):
                u.manage(args[0],args[1] if len(args)>1 else None,self.source,self.root,
                         self.data,self.start if args[0]=='run' else None)
        except (u.Failure,OSError,KeyboardInterrupt) as err:
            if ok:
                raise
            print(err if isinstance(err,u.Failure) else 'Interrupted')
        else:
            self.assertTrue(ok)

    def info(self):
        return json.loads(self.state.read_text())

    def test_auto_pin_rollback(self):
        self.call('run')
        self.source.add('10.2-dev')
        self.source.add('10.10-dev')
        self.source.add('11.1-dev',schema=2)
        self.call('run')
        self.assertEqual(self.info()['active'],'10.10-dev')
        self.call('pin','9.27-dev')
        self.call('run')
        self.assertEqual(self.info()['active'],'9.27-dev')
        self.call('auto')
        self.assertEqual(self.info()['active'],'10.10-dev')
        self.source.offline=True
        self.call('rollback')
        self.assertEqual(self.info()['selected'],'9.27-dev')
        self.assertEqual((self.data/'my-edit').read_bytes(),b'preserve')

    def test_offline_auth_and_lock(self):
        self.call('auto')
        self.source.offline=True
        self.call('run')
        self.start.assert_called_once()
        with u.locked(self.root):
            self.call('auto',ok=False)
        self.call('pin','9.28-dev',ok=False)
        self.assertEqual(self.info()['selected'],'auto')

    def test_first_auto_start_tries_next_after_pre_recovery_cold_failure(self):
        self.source.add('9.28-dev');self.source.add('9.29-dev')
        self.start.side_effect=[u.WorkerColdStartFailure('cold initialization failed'),None]
        self.call('run')
        state=self.info()
        self.assertEqual(state['active'],'9.28-dev')
        self.assertIsNone(state['previous'])
        self.assertEqual(state['selected'],'auto')
        self.assertEqual([x.args[1] for x in self.start.call_args_list],['9.29-dev','9.28-dev'])
        self.assertEqual(set(state['installed']),{'9.29-dev','9.28-dev'})

    def test_auto_cold_failed_package_cached_after_successful_saved_fallback(self):
        self.call('run')
        self.source.add('9.28-dev')
        self.start.reset_mock()
        self.start.side_effect=[u.WorkerColdStartFailure('cold initialization failed'),None]
        self.call('run')
        state=self.info()
        self.assertEqual((state['active'],state['previous'],state['selected']),('9.27-dev',None,'auto'))
        self.assertEqual(set(state['installed']),{'9.27-dev','9.28-dev'})
        self.assertEqual([x.args[1] for x in self.start.call_args_list],['9.28-dev','9.27-dev'])
        # Package passed all byte/health checks before the cold failure. On a
        # later start, reverify/health-check it, not another full wheel install.
        self.start.reset_mock();self.start.side_effect=None
        with patch.object(self.source,'files',side_effect=AssertionError('unexpected redownload')):
            self.call('run')
        self.start.assert_called_once()
        state=self.info()
        self.assertEqual((state['active'],state['previous'],state['selected']),('9.28-dev','9.27-dev','auto'))
        self.assertEqual((self.data/'my-edit').read_bytes(),b'preserve')
        self.assertFalse(list(self.root.glob('unfinished-*')))

    def test_all_cold_candidates_fail_without_claiming_an_active_installation(self):
        for v in range(28,36):self.source.add(f'9.{v}-dev')
        self.start.side_effect=u.WorkerColdStartFailure('cold initialization failed')
        self.call('run',ok=False)
        self.assertEqual([x.args[1] for x in self.start.call_args_list],
                         ['9.35-dev','9.34-dev','9.33-dev','9.32-dev','9.31-dev'])
        self.assertFalse(self.state.exists())

    def test_post_accept_or_unverified_queue_failure_is_not_a_cold_retry(self):
        self.source.add('9.28-dev');self.source.add('9.29-dev')
        self.start.side_effect=u.WorkerUnavailable('ready failed after accepted')
        self.call('run',ok=False)
        self.assertEqual([x.args[1] for x in self.start.call_args_list],['9.29-dev'])
        self.assertFalse(self.state.exists())
        self.start.reset_mock()
        self.start.side_effect=u.Failure('Worker queue could not be verified. No version switch performed.')
        self.call('run',ok=False)
        self.assertEqual([x.args[1] for x in self.start.call_args_list],['9.29-dev'])
        self.assertFalse(self.state.exists())

    def test_post_start_source_reverification_failure_is_fail_closed(self):
        self.source.add('9.28-dev');self.source.add('9.29-dev')
        def tamper(slot,version,*,record):
            self.assertEqual((record[0],record[1]),(version,slot.name))
            (slot/'app'/'launch.py').write_bytes(b'tampered after ready')
        self.start.side_effect=tamper
        self.call('run',ok=False)
        self.assertEqual([x.args[1] for x in self.start.call_args_list],['9.29-dev'])
        self.assertFalse(self.state.exists())

    def test_pinned_start_never_tries_another_version_after_cold_failure(self):
        self.call('pin','9.27-dev')
        before=self.state.read_bytes()
        self.source.add('9.28-dev')
        self.start.side_effect=u.WorkerColdStartFailure('cold initialization failed')
        with patch.object(self.source,'releases',side_effect=AssertionError('pinned startup must remain local')):
            self.call('run',ok=False)
        self.assertEqual([x.args[1] for x in self.start.call_args_list],['9.27-dev'])
        self.assertEqual(self.state.read_bytes(),before)

    def test_incompatible_downgrade(self):
        self.source.add('10.0-dev')
        self.source.add('9.28-dev',schema=0)
        self.call('auto')
        previous=self.state.read_bytes()
        self.call('pin','9.28-dev',ok=False)
        (self.data/'editor-schema.txt').write_text('2')
        self.call('rollback',ok=False)
        self.assertEqual(previous,self.state.read_bytes())

    def test_health_failure(self):
        self.call('auto')
        previous=self.state.read_bytes()
        self.source.add('9.28-dev')
        self.health.side_effect=u.Failure('startup failed')
        self.call('run')
        self.start.assert_called_once()
        self.assertEqual(previous,self.state.read_bytes())
        self.assertFalse((self.root/self.source.refs['9.28-dev']).exists())

    def test_invalid_tree(self):
        for name in ('../escape','C:/bad','a\\x','CON.py','payload.zip','a:stream','/etc/file','a./test.py'):
            with self.assertRaises(u.Failure):
                u.filename(name)
        v='9.27-dev'
        for change in ('deleted','tampered','extra'):
            tree=self.source.add(v)
            if change=='deleted':
                del tree['requirements.txt']
            elif change=='tampered':
                tree['launch.py']=b'tampered'
            else:
                tree['extra.py']=b'unlisted'
            self.call('auto',ok=False)
            self.assertFalse(self.state.exists())
        self.health.assert_not_called()

    def test_package_limits_match_git_fetch_at_exact_boundaries(self):
        version='9.27-dev'
        tree=self.source.add(version)
        sha=self.source.refs[version]
        def manifest(payload):
            payload.pop('SHA256SUMS',None)
            payload['SHA256SUMS']=''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n'
                                          for name,data in payload.items()).encode()
            return payload
        def fetch(payload):
            # Exact Git ls-tree and cat-file protocol, mocked transport only.
            entries=b''.join(f'100644 blob {hashlib.sha1(data).hexdigest()} {len(data)}\t{name}\0'.encode()
                             for name,data in payload.items())
            with patch.object(u,'execute',side_effect=[b'',u.URL.encode(),b'',sha.encode(),entries,*payload.values()]):
                return u.Github().files(sha)
        tree['metadata.json']=b'""'
        for n in range(256-len(tree)):
            tree[f'metadata-{n}.json']=b'{}'
        manifest(tree)
        extra=16_000_000-sum(map(len,tree.values()))
        tree['metadata.json']=b'"'+b'x'*extra+b'"'
        manifest(tree)
        self.assertEqual(len(tree),256)
        self.assertEqual(sum(map(len,tree.values())),16_000_000)
        self.assertEqual(fetch(tree),tree)
        self.assertEqual(u.verify(tree,version,sha),hashlib.sha256(tree['SHA256SUMS']).hexdigest())
        # Independently exceed each bound, with correct self-consistent hashes.
        over_count=manifest(dict(tree,**{'metadata.json':b'{}','extra.json':b'{}'}))
        self.assertEqual(len(over_count),257)
        self.assertLess(sum(map(len,over_count.values())),16_000_000)
        over_bytes=manifest(dict(tree,**{'metadata.json':tree['metadata.json']+b' '}))
        self.assertEqual(len(over_bytes),256)
        self.assertEqual(sum(map(len,over_bytes.values())),16_000_001)
        for payload,reason in ((over_count,'Invalid tree size'),(over_bytes,'Oversized')):
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(u.Failure,reason):fetch(payload)
                with self.assertRaisesRegex(u.Failure,reason):u.verify(payload,version,sha)

    def test_bad_cache(self):
        self.call('auto')
        app=self.root/self.info()['installed']['9.27-dev'][1]/'app'
        (app/'launch.py').write_bytes(b'tampered')
        self.call('run',ok=False)
        self.start.assert_not_called()

    def test_reject_git_link(self):
        with patch.object(u,'execute',side_effect=[b'',u.URL.encode(),b'',u.LEGACY.encode(),
                  b'120000 blob fake 3\tlaunch.py\0']):
            with self.assertRaisesRegex(u.Failure,'Non-regular'):
                u.Github().files(u.LEGACY)

    def test_wrong_repository(self):
        with patch.object(u.Github,'api',return_value={'id':1}):
            with self.assertRaises(u.Failure):
                u.Github().releases()

    def test_renamed_public_and_private_repository_identity(self):
        for private, visibility in ((False, "public"), (True, "private")):
            good = dict(id=1500521373, private=private, visibility=visibility,
                        full_name=u.REPO, clone_url=u.URL)
            with patch.object(u.Github, "api", side_effect=[good, []]):
                self.assertEqual(u.Github().releases(), {})
            for changes in (dict(id=1), dict(full_name="another/repo"),
                            dict(clone_url="https://example.com/a.git"),
                            dict(private=not private)):
                with patch.object(u.Github, "api", return_value=dict(good, **changes)):
                    with self.assertRaises(u.Failure):
                        u.Github().releases()

    def test_unpin_failure_preserves_pin(self):
        self.call('pin','9.27-dev')
        self.source.offline=True
        self.call('auto',ok=False)
        self.call('run')
        self.assertEqual(self.info()['selected'],'9.27-dev')

    def test_verify_health_and_pinned_run_offline(self):
        self.call('pin','9.27-dev')
        with patch.object(self.source,'releases',side_effect=AssertionError('unexpected network')):
            self.call('doctor')
            self.call('run')
        self.start.assert_called_once()

    def test_incomplete_dependency_install(self):
        with patch.object(u,'provision',side_effect=u.Failure('no packages')):
            self.call('run',ok=False)
        self.start.assert_not_called()
        self.assertFalse(self.state.exists())

    def orphan(self,v='9.27-dev'):
        slot=self.root/self.source.refs[v]
        (slot/'runtime').mkdir(parents=True)
        (slot/'app').mkdir()
        (slot/'app'/'SHA256SUMS').write_bytes(b'old')
        return slot

    def capture(self,*args,ok=False):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.call(*args,ok=ok)
        return out.getvalue()

    def test_two_unregistered_slots_and_repeat(self):
        older=self.orphan()
        self.source.add('9.28-dev')
        newer=self.orphan('9.28-dev')
        (newer/'runtime'/'torch').mkdir()
        self.call('run')
        self.assertTrue((older/'app'/'SHA256SUMS').exists())
        self.assertEqual(self.info()['active'],'9.28-dev')
        self.call('pin','9.27-dev')
        self.call('rollback')
        self.call('run')
        self.assertEqual(self.info()['active'],'9.28-dev')
        backups=list(self.root.glob('unfinished-*/*'))
        self.assertEqual({x.name for x in backups},{older.name,newer.name})
        for x in backups:
            self.assertEqual((x/'app'/'SHA256SUMS').read_bytes(),b'old')
        self.assertTrue(any((x/'runtime'/'torch').exists() for x in backups))
        self.assertEqual((self.data/'my-edit').read_bytes(),b'preserve')

    def test_locked_orphan_and_rename_failure(self):
        slot=self.orphan()
        with u.locked(self.root):
            self.call('auto',ok=False)
        with patch.object(Path,'rename',side_effect=PermissionError('sensitive-path')):
            out=self.capture('run')
        self.assertIn('Could not set aside',out)
        self.assertNotIn('sensitive-path',out)
        self.assertNotIn('gh auth login',out)
        self.assertFalse(self.state.exists())
        self.assertEqual((slot/'app'/'SHA256SUMS').read_bytes(),b'old')
        self.call('run')

    def test_abort_cleanup_and_retry(self):
        with patch.object(u,'provision',side_effect=KeyboardInterrupt), \
             patch.object(u.shutil,'rmtree',side_effect=PermissionError):
            out=self.capture('auto')
        self.assertIn('Cleanup incomplete',out)
        self.assertFalse(self.state.exists())
        self.call('auto')
        self.assertEqual(len(list(self.root.glob('unfinished-*/*'))),1)

    def test_interrupted_save_retains_active(self):
        self.call('auto')
        before=self.state.read_bytes()
        self.source.add('9.28-dev')
        with patch.object(u.os,'replace',side_effect=PermissionError):
            self.call('auto',ok=False)
        self.assertEqual(self.state.read_bytes(),before)
        self.call('auto')
        self.assertEqual(self.info()['previous'],'9.27-dev')
        self.call('rollback')
        self.assertEqual(self.info()['active'],'9.27-dev')

    def test_damaged_selection_or_unexpected_slot(self):
        slot=self.orphan()
        self.state.write_text(json.dumps(dict(installed={},active='9.27-dev',previous=None,selected='auto')))
        self.call('auto',ok=False)
        self.assertTrue((slot/'runtime').exists())
        self.assertFalse(list(self.root.glob('unfinished-*')))
        self.state.unlink()
        self.source.add('9.28-dev')
        bad=self.root/self.source.refs['9.28-dev']
        bad.write_bytes(b'keep')
        self.call('pin','9.28-dev',ok=False)
        self.assertEqual(bad.read_bytes(),b'keep')

    def test_unverified_source_leaves_orphan(self):
        slot=self.orphan()
        self.source.trees[slot.name]['editor_ai.py']=b'tamper'
        self.call('auto',ok=False)
        self.assertEqual((slot/'app'/'SHA256SUMS').read_bytes(),b'old')

    def test_recorded_slots_never_moved(self):
        self.call('auto')
        self.source.add('9.28-dev')
        self.call('auto')
        with u.locked(self.root):
            installed=self.info()['installed']
            for record in installed.values():
                with self.assertRaises(u.Failure):
                    u.reserve_slot(self.root,record[1],installed)
                self.assertTrue(u.local(self.root,record).is_dir())
        self.assertFalse(list(self.root.glob('unfinished-*')))

    def test_install_failure_is_not_auth(self):
        with patch.object(u,'provision',side_effect=u.Failure('Editor dependency installation failed')):
            out=self.capture('run')
        self.assertIn('Editor dependency installation failed',out)
        self.assertIn('Installation failed',out)
        self.assertNotIn('gh auth',out)
        self.start.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_missing_gh_and_auth_redaction(self):
        self.source=u.Github()
        for error,expected in [(FileNotFoundError(),'Install GitHub CLI'),
                (subprocess.CalledProcessError(1,['gh'],stderr=b'HTTP 401 private-text'),'gh auth login'),
                (subprocess.CalledProcessError(1,['gh'],stderr=b'private-text'),'network access')]:
            with patch.object(u.subprocess,'run',side_effect=error):
                out=self.capture('run')
            self.assertIn(expected,out)
            self.assertNotIn('private-text',out)

    def test_real_child_exit_redacted(self):
        with self.assertRaises(u.Failure) as raised:
            u.execute([sys.executable,'-c','import sys; print("private-text");sys.exit(8)'],
                      self.home,stage='Editor self-test')
        self.assertIn('Editor self-test failed. Exit 8',str(raised.exception))
        self.assertNotIn('private-text',str(raised.exception))

    def test_health_failure_preserves_working_copy(self):
        self.call('auto')
        before=self.state.read_bytes()
        self.source.add('9.28-dev')
        self.orphan('9.28-dev')
        self.health.side_effect=u.Failure('Dependency consistency check failed')
        out=self.capture('run',ok=True)
        self.assertIn('Dependency consistency check failed',out)
        self.assertEqual(self.state.read_bytes(),before)
        self.assertEqual(self.start.call_args.args[0].name,self.source.refs['9.27-dev'])

    def test_link_to_data_rejected(self):
        self.root.mkdir()
        link=self.root/self.source.refs['9.27-dev']
        try:
            link.symlink_to(self.data,target_is_directory=True)
        except OSError:
            self.skipTest('Creating directory symlinks requires OS permission')
        self.call('auto',ok=False)
        self.assertTrue(link.is_symlink())
        self.assertEqual((self.data/'my-edit').read_bytes(),b'preserve')
        self.assertFalse(self.state.exists())
