import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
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
        self.start=self.enterContext(patch.object(u,'start',return_value=0))

    def call(self,*args,ok=True):
        self.assertEqual(u.main(args,self.source,self.home),0 if ok else 1)

    def info(self):
        return json.loads(self.state.read_text())

    def test_auto_pin_menu_rollback(self):
        self.call('run')
        self.source.add('10.2-dev')
        self.source.add('10.10-dev')
        self.source.add('11.1-dev',schema=2)
        self.call('run')
        self.assertEqual(self.info()['active'],'10.10-dev')
        with patch('builtins.input',side_effect=['p','9.27-dev']):
            self.call('menu')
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
