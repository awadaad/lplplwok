"""One private, parentless review branch per release. No credentials or history imported."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
REPO = 'awadaad/auto-ai-edit'
URL = 'https://github.com/' + REPO + '.git'
FILES = set("""
.gitignore .env.example updater.py compatibility.json tests/test_updater.py UPDATES.md AGENTS.md ARCHITECTURE.md BENCHMARKS.md CHANGELOG.md
IMPLEMENTATION_STATUS.md KNOWN_ISSUES.md MODEL_REGISTRY.md PROJECT_SPEC.md
README.md RELEASE.md ROADMAP.md benchmark.py editor_ai.py launch.py
reference_benchmark.py publish_review.py start_editor_bot.bat requirements.txt windows.txt
studio/__init__.py studio/competition.py studio/critic.py studio/dashboard.py
studio/momentum.py studio/runtime.py studio/score.py studio/timing.py
tests/test_av.py tests/test_blind.py tests/test_bot.py tests/test_critic.py
tests/test_momentum.py tests/test_studio.py evaluation/README.md evaluation/audit_mix.py
evaluation/blind.py evaluation/creative.py evaluation/fixture.py evaluation/frame_tail.py
evaluation/holdout.py evaluation/measure.py evaluation/paired.py evaluation/replay.py
""".split())


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def run(cwd, *cmd):
    return subprocess.check_output(cmd, cwd=cwd, text=True).strip()


def inventory(folder):
    return {f.relative_to(folder).as_posix():hashlib.sha256(f.read_bytes()).hexdigest()
            for f in folder.rglob('*') if f.is_file()}


def scan(folder):
    # No network verification of potential findings. Never echo candidate secrets.
    report = json.loads(run(folder,'detect-secrets','scan','--no-verify','--all-files','.'))
    findings = [(name, x['line_number'], x['type']) for name,rows in report['results'].items() for x in rows]
    require(not findings, f'Scanner findings: {findings}')
    patterns = [r'\d{7,}:[\w-]{30,}',r'github_pat_[\w]{30,}',r'gh[pousr]_[\w]{30,}',
                r'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----',r'https?://[^/\s]+:[^/\s]+@',
                r'(?im)^\s*(?:set\s+)?(?:TELEGRAM_BOT_TOKEN|GH_TOKEN|GITHUB_TOKEN|AWS_SECRET_ACCESS_KEY)\s*=\s*\S+']
    for name in inventory(folder):
        data = (folder/name).read_text(encoding='utf-8')
        require('\0' not in data and not any(re.search(p,data) for p in patterns), 'Blocked file '+name)


def destination(cwd, branch):
    repo = json.loads(run(cwd,'gh','api','--hostname','github.com','repos/'+REPO))
    require(repo['id']==1500521373 and repo['full_name']==REPO and repo['private'] is True
            and repo['visibility']=='private' and repo['permissions']['push'] and not repo['archived']
            and repo['clone_url']==URL and repo['default_branch']!=branch, 'Destination mismatch or no push')
    require(run(cwd,'git','ls-remote','--get-url',URL)==URL,'Unexpected URL rewrite')
    require(not run(cwd,'git','ls-remote','--heads',URL,'refs/heads/'+branch),'Branch already exists')


def verify(cwd, parent):
    venv = parent/'venv'
    subprocess.run([sys.executable,'-m','venv',venv],cwd=cwd,check=True)
    python = venv/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    env = {k:v for k,v in os.environ.items() if not k.startswith(('EDITOR_', 'TELEGRAM_', 'GH_', 'GITHUB_', 'PYTHON'))}
    env.update(EDITOR_DATA=str(parent/'data'),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for args in ('-m pip install -q -r requirements.txt','-m pip check','launch.py --doctor',
                 'editor_ai.py --selftest','-m unittest discover -s tests','reference_benchmark.py',
                 'evaluation/frame_tail.py','benchmark.py'):
        print('Checking',args,flush=True)
        subprocess.run([python,*args.split()],cwd=cwd,env=env,check=True,timeout=1800)


def release(publish):
    require(sys.version_info[:2]==(3,12) and not sys.flags.optimize,'Use unoptimized Python 3.12')
    require(not any(k in os.environ for k in ('GIT_DIR','GIT_INDEX_FILE','GIT_WORK_TREE','GIT_OBJECT_DIRECTORY',
            'GIT_COMMON_DIR','GIT_ALTERNATE_OBJECT_DIRECTORIES','GIT_NAMESPACE')), 'Remove Git overrides')
    version=re.search(r'^VERSION = "(\d+\.\d+)(?:\.0|(\.\d+))?-dev"',(ROOT/'editor_ai.py').read_text(encoding='utf8'),re.M)
    require(version,'Invalid dev version')
    branch='builds/'+version[1]+(version[2] or '')+'-dev'
    require('/tree/'+branch in (ROOT/'RELEASE.md').read_text(encoding='utf8'),'Update RELEASE.md')
    for sub in ('','tests','studio','evaluation'):
        for p in (ROOT/sub).glob('*.py'):
            require(p.relative_to(ROOT).as_posix() in FILES,'Review unlisted Python file '+p.name)
    with tempfile.TemporaryDirectory(prefix='editor-review-') as name:
        tmp=Path(name)
        if publish:
            destination(tmp,branch)
        stage=tmp/'stage'
        stage.mkdir()
        for item in sorted(FILES):
            src=ROOT/item
            require(src.is_file() and src.resolve()==src,'Missing file or symlink '+item)
            (stage/item).parent.mkdir(exist_ok=True,parents=True)
            (stage/item).write_bytes(src.read_bytes())
        hashes=inventory(stage)
        (stage/'SHA256SUMS').write_bytes(''.join(f'{hashes[k]}  {k}\n' for k in sorted(hashes)).encode())
        expected=inventory(stage)
        require(set(expected)==FILES|{'SHA256SUMS'},'Unexpected files')
        git=lambda *args:run(stage,'git','-c','core.hooksPath='+str(tmp/'nohooks'),'-c','core.autocrlf=false',*args)
        git('init','-q','--template=','-b',branch)
        git('add','--',*sorted(expected))
        git('-c','user.name=EditorAI Release','-c','user.email=editorai@users.noreply.github.com',
            'commit','--no-gpg-sign','-qm','EditorAI '+branch+' verified source snapshot')
        sha=git('rev-parse','HEAD')
        require(git('rev-list','--parents','HEAD')==sha,'Unexpected history')
        require(set(git('ls-tree','-r','--name-only',sha).splitlines())==set(expected),'Tree mismatch')
        clean=tmp/'clean'
        git('archive','--format=zip','-o',str(tmp/'export.zip'),sha)
        with zipfile.ZipFile(tmp/'export.zip') as archive:
            archive.extractall(clean)
        require(inventory(clean)==expected,'Export differs from staged files')
        scan(clean)
        from updater import verify as check_package
        check_package({p:(clean/p).read_bytes() for p in expected},branch.split('/')[1],sha)
        print('Scanned root commit',sha,'files',len(expected),'branch',branch,flush=True)
        verify(clean,tmp)
        require(inventory(clean)==expected,'Test changed release files')
        if not publish:
            return
        destination(tmp,branch)
        ref='refs/heads/'+branch
        # A parentless commit cannot fast-forward any different existing tip.
        git('-c','push.followTags=false','push','--no-follow-tags','--recurse-submodules=no',URL,sha+':'+ref)
        require(run(tmp,'git','ls-remote','--heads',URL,ref).split()==[sha,ref],'Remote SHA mismatch')
        tree=git('rev-parse',sha+'^{tree}')
        commit=json.loads(run(tmp,'gh','api','--hostname','github.com','repos/'+REPO+'/git/commits/'+sha))
        require(commit['tree']['sha']==tree and not commit['parents'],'Remote commit mismatch')
        remote=json.loads(run(tmp,'gh','api','--hostname','github.com','repos/'+REPO+'/git/trees/'+tree+'?recursive=1'))
        blobs={x['path']:x['sha'] for x in remote['tree'] if x['type']=='blob'}
        require(not remote['truncated'] and remote['sha']==tree
                and set(blobs)==set(expected),'Remote tree mismatch')
        for path, oid in blobs.items():
            require(git('rev-parse',sha+':'+path)==oid,'Remote blob mismatch '+path)
        print('Verified',len(blobs),'files',sha,remote['sha'],URL[:-4]+'/tree/'+branch)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--publish',action='store_true')
    release(parser.parse_args().publish)
