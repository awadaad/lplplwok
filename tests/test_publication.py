"""Exercise the CLI against disposable Git repositories. No network or user config."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import publish_review as pub
import updater


class Publish(unittest.TestCase):
    def git(self,*args):
        return pub.run(self.remote,'git',*pub.IDENTITY,*args)

    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.root=Path(tmp).resolve()
        self.remote=self.root/'remote.git'
        self.remote.mkdir()
        self.enterContext(patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',
                                     GIT_ALLOW_PROTOCOL='file'))
        self.git('init','--bare','--template=','-q','-b','main')
        empty=subprocess.check_output(['git','mktree'],cwd=self.remote,input=b'').decode().strip()
        self.base=self.git('commit-tree',empty,'-m','base')
        self.git('update-ref','refs/heads/main',self.base)
        self.git('update-ref','refs/heads/builds/9.27-dev',self.base)
        self.src=self.root/'source'
        self.src.mkdir()
        files=updater.REQUIRED|{'compatibility.json'}
        for name in files:
            path=self.src/name
            path.parent.mkdir(exist_ok=True)
            path.touch()
        self.enterContext(patch.multiple(pub,ROOT=self.src,FILES=files,URL=str(self.remote),BASE=self.base,
                              BASE_BUILDS={'builds/9.27-dev':self.base},api=self.api))
        self.gate=self.enterContext(patch.object(pub,'verify'))
        self.enterContext(patch.object(pub,'scan'))

    def api(self,cwd,path):
        if not path:
            return dict(id=1500521373,full_name=pub.REPO,private=True,visibility='private',
                        permissions={'push':True},archived=False,clone_url=pub.URL,default_branch='main')
        if path.startswith('/git/ref/'):
            return dict(object=dict(sha=self.git('rev-parse','refs/'+path[9:])))
        oid=path.split('/')[-1].split('?')[0]
        if '/commits/' in path:
            return dict(tree=dict(sha=self.git('rev-parse',oid+'^{tree}')),
                        parents=[dict(sha=x) for x in self.git('show','-s','--format=%P',oid).split()])
        entries=[]
        for line in self.git('ls-tree','-r',oid).splitlines():
            mode,kind,blob,name=line.split()
            entries.append(dict(mode=mode,type=kind,sha=blob,path=name))
        return dict(sha=oid,truncated=False,tree=entries)

    def cli(self,v='9.28'):
        (self.src/'editor_ai.py').write_text(f'VERSION = "{v}.0-dev"')
        (self.src/'RELEASE.md').write_text('/tree/builds/'+v+'-dev')
        (self.src/'compatibility.json').write_text(json.dumps(dict(version=v+'-dev',python='3.12',
                                                                data_schema=1,bootstrap=1)))
        with patch.object(sys,'argv',['publish_review.py','--publish']):
            pub.main()

    def refs(self):
        return self.git('show-ref','--heads')

    def test_publish_repeat_and_old(self):
        self.cli()
        saved=self.refs()
        self.cli()
        self.assertEqual(self.refs(),saved)
        self.assertEqual(self.git('rev-parse','main^1'),self.base)
        self.assertEqual(self.git('rev-parse','main^2'),self.git('rev-parse','builds/9.28-dev'))
        self.assertEqual(self.git('diff','main','builds/9.28-dev'),'')
        self.cli('9.29')
        saved=self.refs()
        with self.assertRaisesRegex(SystemExit,'older'):
            self.cli()
        self.assertEqual(self.refs(),saved)

    def _local_release_version(self):
        (self.src/'editor_ai.py').write_text('VERSION = "10.0.0-dev"')
        (self.src/'RELEASE.md').write_text('/tree/builds/10.0-dev')
        (self.src/'compatibility.json').write_text(json.dumps(dict(version='10.0-dev',python='3.12',
                                                                data_schema=1,bootstrap=1)))

    def test_local_release_gate_rejects_unfetchable_file_count(self):
        # Real stage + Git ZIP export, disposable local repo only. The scanner
        # and expensive runtime gate are intentionally mocked by setUp.
        self._local_release_version()
        base=set(pub.FILES)
        for n in range(256-len(base)):
            name=f'extra-{n}.json'
            (self.src/name).write_text('{}')
            base.add(name)
        self.assertEqual(len(base)+1,257)  # includes generated SHA256SUMS
        saved=self.refs()
        with patch.object(pub,'FILES',base):
            with self.assertRaisesRegex(updater.Failure,'Invalid tree size'):
                pub.release(False)
        self.gate.assert_not_called()
        self.assertEqual(self.refs(),saved)

    def test_local_release_gate_rejects_unfetchable_total_bytes(self):
        self._local_release_version()
        # Total includes checksum manifest and all other source files, not
        # just the size of the biggest single blob.
        (self.src/'large.json').write_bytes(b'"'+b'x'*15_999_998+b'"')
        saved=self.refs()
        with patch.object(pub,'FILES',set(pub.FILES)|{'large.json'}):
            with self.assertRaisesRegex(updater.Failure,'Oversized'):
                pub.release(False)
        self.gate.assert_not_called()
        self.assertEqual(self.refs(),saved)

    def test_authorized_public_destination_and_inconsistent_metadata(self):
        api = self.api
        def public(cwd, path):
            result = api(cwd, path)
            if not path:
                result.update(private=False, visibility="public")
            return result
        with patch.object(pub, "api", side_effect=public):
            self.cli()
        saved = self.refs()
        def inconsistent(cwd, path):
            result = public(cwd, path)
            if not path:
                result["private"] = True
            return result
        with patch.object(pub, "api", side_effect=inconsistent):
            with self.assertRaisesRegex(SystemExit, "Destination mismatch"):
                self.cli("9.29")
        self.assertEqual(self.refs(), saved)

    def test_failed_checks(self):
        saved=self.refs()
        self.gate.side_effect=SystemExit('failed gate')
        with self.assertRaisesRegex(SystemExit,'failed gate'):
            self.cli()
        self.assertEqual(self.refs(),saved)

    def test_collision(self):
        self.cli()
        saved=self.refs()
        (self.src/'README.md').write_text('different bytes')
        with self.assertRaisesRegex(SystemExit,'collision'):
            self.cli()
        self.assertEqual(self.refs(),saved)

    def test_changed_main(self):
        other=self.git('commit-tree','main^{tree}','-p','main','-m','unexpected change')
        self.gate.side_effect=lambda *_:self.git('update-ref','refs/heads/main',other)
        with self.assertRaisesRegex(SystemExit,'changed during'):
            self.cli()
        self.assertEqual(self.git('rev-parse','main'),other)
        with self.assertRaisesRegex(SystemExit,'Unexpected main'):
            self.cli()
        self.assertNotIn('9.28',self.refs())

    def test_atomic_protection(self):
        hook=self.remote/'hooks'/'update'
        hook.parent.mkdir(exist_ok=True)
        hook.write_bytes(b'#!/bin/sh\n[ "$1" != refs/heads/main ]\n')
        hook.chmod(0o700)
        saved=self.refs()
        with self.assertRaisesRegex(SystemExit,'incomplete'):
            self.cli()
        self.assertEqual(self.refs(),saved)

    def test_version_only_recovery(self):
        self.cli()
        tip=self.git('rev-parse','builds/9.28-dev')
        self.git('update-ref','refs/heads/main',self.base)
        self.cli()
        self.assertEqual(self.git('rev-parse','main^2'),tip)
        self.assertEqual(self.git('rev-parse','builds/9.28-dev'),tip)

    def test_missing_published_ref(self):
        self.cli()
        self.git('update-ref','-d','refs/heads/builds/9.28-dev')
        saved=self.refs()
        with self.assertRaisesRegex(SystemExit,'changed build'):
            self.cli('9.29')
        self.assertEqual(self.refs(),saved)

    def test_no_atomic_support(self):
        self.git('config','receive.advertiseAtomic','false')
        saved=self.refs()
        with self.assertRaisesRegex(SystemExit,'incomplete'):
            self.cli()
        self.assertEqual(self.refs(),saved)

    def test_lost_verification(self):
        with patch.object(pub,'confirm',side_effect=SystemExit('no response')):
            with self.assertRaisesRegex(SystemExit,'no response'):
                self.cli()
        saved=self.refs()
        self.cli()
        self.assertEqual(self.refs(),saved)

    def test_exact_verified_development_range_allows_new_release(self):
        first=self.git('commit-tree','main^{tree}','-p','main','-m','verified stage one')
        second=self.git('commit-tree','main^{tree}','-p',first,'-m','verified stage two')
        self.git('update-ref','refs/heads/main',second)
        with patch.object(pub,'DEV_RANGES',{self.base:second}):
            self.cli()
            self.assertEqual(self.git('rev-parse','main^1'),second)
            self.cli('9.29')
            self.assertEqual(self.git('diff','main','builds/9.29-dev'),'')

    def test_unknown_development_tail_after_approved_range_rejected(self):
        first=self.git('commit-tree','main^{tree}','-p','main','-m','verified')
        second=self.git('commit-tree','main^{tree}','-p',first,'-m','unverified')
        self.git('update-ref','refs/heads/main',second)
        with patch.object(pub,'DEV_RANGES',{self.base:first}):
            with self.assertRaisesRegex(SystemExit,'Unexpected main development'):
                self.cli()
            self.assertEqual(self.git('rev-parse','main'),second)
