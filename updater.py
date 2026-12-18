"""Stable per-user bootstrap. Only verified Git blobs become executable files."""
import argparse
import contextlib
import errno
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile

REPO = 'awadaad/auto-ai-edit'
URL = 'https://github.com/' + REPO + '.git'
LEGACY = '635399a81c5308bae1246bd36b3bf496c4dcbff1'  # pragma: allowlist secret -- verified 9.26 Git commit ID
LEGACY_HASH = 'f549084ff8da28a07f48bfd59829af230d8f9c21a99ece66500b2b77d32277c5'  # pragma: allowlist secret -- verified 9.26 SHA256SUMS digest
VERSION = re.compile(r'(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})(?:\.([1-9]\d{0,5}))?-dev',re.ASCII)
SHA = re.compile('[0-9a-f]{40}')
REQUIRED = set('start_editor_bot.bat launch.py editor_ai.py requirements.txt windows.txt studio/__init__.py studio/runtime.py studio/competition.py studio/momentum.py studio/timing.py studio/critic.py studio/dashboard.py studio/score.py RELEASE.md README.md'.split())


class Failure(Exception):
    pass


def check(ok, reason):
    if not ok:
        raise Failure(reason)


def number(version):
    m = VERSION.fullmatch(version)
    check(m, 'Expected a version such as 9.27-dev')
    return tuple(map(int,m.groups('0')))


def safe(path):
    check(not path.is_symlink() and not path.is_junction(), 'Link or junction blocked')
    return path


def filename(name):
    parts = name.split('/')
    check(len(name)<=160 and all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) and not p.endswith('.')
          and not PureWindowsPath(p).is_reserved() and p.lower()!='.git' for p in parts),
          'Unsafe release path')
    check(name.endswith(('.md','.py','.bat','.txt','.json')) or name in ('.gitignore','.env.example','SHA256SUMS'),
          'Unexpected file type')
    return name


def environment(github=False):
    env={k:v for k,v in os.environ.items() if not k.startswith(('GIT_',
         'TELEGRAM_', 'PYTHON','EDITOR_'))}
    if not github:
        env = {k:v for k,v in env.items() if not k.startswith(('GH_','GITHUB_'))}
    env.update(GH_PROMPT_DISABLED='1',GIT_TERMINAL_PROMPT='0',PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    return env


def file_issue(err):
    if err.errno==errno.ENOSPC or getattr(err,'winerror',None)==112:
        return 'Disk full. Free space on the installation and temporary drives, then retry.'
    if isinstance(err,PermissionError) or getattr(err,'winerror',None) in (32,33):
        return 'Access denied or files in use. Close other installers and check folder permissions.'
    return 'Filesystem error. Check free space, write access and file locks, then retry.'


def execute(args, cwd, timeout=60, env=None, stage=None):
    tool=args[0]
    label=stage or ('GitHub release lookup' if tool=='gh' else 'Git download')
    try:
        return subprocess.run(args,cwd=cwd,env=env or environment(args[0] in ('git','gh')),stdin=subprocess.DEVNULL,
            capture_output=True,timeout=timeout,check=True).stdout
    except FileNotFoundError:
        hint={'gh':'Install GitHub CLI (gh) and reopen the terminal.',
              'git':'Install Git for Windows and reopen the terminal.'}.get(tool,
              'Python executable missing. Check Python 3.12 and the managed runtime.')
    except subprocess.TimeoutExpired:
        hint=f'Timed out after {timeout} seconds. Check connectivity and retry.'
    except subprocess.CalledProcessError as err:
        # Only match fixed signatures. Never echo commands, credentials, paths or child output.
        detail=((err.stderr or b'')+(err.stdout or b'')).lower()
        if tool=='gh' and any(x in detail for x in (b'gh auth login',b'http 401',b'bad credentials')):
            hint='Sign in with gh auth login --hostname github.com --web --git-protocol https.'
        elif tool in ('git','gh'):
            hint='Check network access, gh auth status and private repository permissions.'
        elif b'no space left' in detail or b'winerror 112' in detail:
            hint='Free space on the installation and temporary drives before retrying.'
        elif b'winerror 206' in detail or b'long path' in detail:
            hint='Check the Windows long path setting and restart before retrying.'
        elif b'permission denied' in detail or b'winerror 5]' in detail:
            hint='Close other installers and check write permissions.'
        elif b'no matching distribution' in detail or b'resolutionimpossible' in detail:
            hint='Package resolution failed. Verify 64-bit Python 3.12 and compatible wheels.'
        else:
            hint='See the stage guidance in UPDATES.md and retry.'
        hint=f'Exit {err.returncode}. '+hint
    except OSError as err:
        hint=file_issue(err)
    raise Failure(label+' failed. '+hint) from None


class Github:
    def api(self,suffix):
        with tempfile.TemporaryDirectory() as d:
            raw=execute(['gh','api','--hostname','github.com','repos/'+REPO+suffix],d,20)
        return json.loads(raw)

    def releases(self):
        info=self.api('')
        check(info['id']==1500521373 and info['private'] is True and info['visibility']=='private'
              and info['full_name']==REPO and info['clone_url']==URL,'Wrong GitHub repository or visibility')
        result={}
        for item in self.api('/git/matching-refs/heads/builds/'):
            prefix='refs/heads/builds/'
            v=item['ref'].removeprefix(prefix)
            if not item['ref'].startswith(prefix) or not VERSION.fullmatch(v):
                continue
            obj=item['object']
            check(obj['type']=='commit' and SHA.fullmatch(obj['sha']) and v not in result,'Invalid GitHub ref')
            result[v]=obj['sha']
        return result

    def files(self,sha):
        check(SHA.fullmatch(sha),'Invalid commit ID')
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                return execute(['git','-c','core.hooksPath='+str(Path(tmp)/'disabled'),
                    '-c','http.followRedirects=false','-c','credential.helper=',
                    '-c','credential.helper=!gh auth git-credential',*args],tmp)
            git('init','-q','--bare','--template=')
            check(git('ls-remote','--get-url',URL).decode().strip()==URL,'Git URL rewrite blocked')
            git('fetch','-q','--no-tags','--depth=1',URL,sha)
            check(git('rev-parse','FETCH_HEAD^{commit}').decode().strip()==sha,'Commit mismatch')
            entries=git('ls-tree','-rlz',sha).split(b'\0')[:-1]
            check(0<len(entries)<=256,'Invalid tree size')
            files={}
            total=0
            for line in entries:
                meta,path=line.split(b'\t',1)
                name=filename(path.decode('ascii'))
                mode,kind,oid,size=meta.split()
                check(mode==b'100644' and kind==b'blob','Non-regular Git entry blocked')
                total+=int(size)
                check(total<=16000000 and name not in files,'Oversized or duplicate release')
                files[name]=git('cat-file','blob',oid.decode())
            return files


def verify(files,version,sha):
    number(version)
    check(SHA.fullmatch(sha),'Invalid SHA')
    names={filename(n).lower() for n in files}
    check(len(names)==len(files) and REQUIRED|{'SHA256SUMS'}<=files.keys(),'Incomplete or colliding release')
    manifest=files['SHA256SUMS']
    actual={n:hashlib.sha256(data).hexdigest() for n,data in files.items() if n!='SHA256SUMS'}
    expected={}
    for line in manifest.decode('ascii').splitlines():
        digest,sep,name=line.partition('  ')
        check(sep and name not in expected,'Invalid checksum record')
        expected[name]=digest
    check(expected==actual,'Release manifest mismatch')
    fingerprint=hashlib.sha256(manifest).hexdigest()
    if version=='9.26-dev':
        check(sha==LEGACY and fingerprint==LEGACY_HASH,'Unrecognized legacy release')
    else:
        check('compatibility.json' in files,'Missing compatibility declaration')
        cfg=json.loads(files['compatibility.json'])
        check(isinstance(cfg,dict) and cfg.get('version')==version,'Version mismatch')
        check(cfg.get('bootstrap')==1 and cfg.get('python')=='3.12','Incompatible launcher or Python')
        check(cfg.get('data_schema')==1,'Incompatible user data schema. Only schema 1 is supported.')
    engine='.'.join(map(str,number(version)))+'-dev'
    check(re.search(rb'^VERSION = "'+re.escape(engine.encode())+b'"',files['editor_ai.py'],re.M),'Engine mismatch')
    return fingerprint


@contextlib.contextmanager
def locked(root):
    root.mkdir(exist_ok=True,parents=True)
    with safe(root/'launcher.lock').open('a+b') as handle:
        handle.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise Failure('Editor or updater already running. Wait for it to exit.') from None
        yield


def python(slot):
    return slot/'runtime'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def provision(slot):
    print('Creating Python 3.12 environment...',flush=True)
    execute([sys.executable,'-I','-m','venv',str(slot/'runtime')],slot,180,stage='Python environment creation')
    pip=[str(python(slot)),'-I','-m','pip','--isolated','install','--only-binary=:all:']
    if os.name=='nt':
        print('Installing PyTorch CUDA wheels. Large downloads can take up to an hour.',flush=True)
        execute(pip+['torch','torchvision','--index-url','https://download.pytorch.org/whl/cu124'],slot,3600,stage='PyTorch CUDA installation')
    print('Installing editor dependencies...',flush=True)
    execute(pip+['-r','windows.txt' if os.name=='nt' else 'requirements.txt'],slot/'app',3600,stage='Editor dependency installation')


def health(slot):
    with tempfile.TemporaryDirectory() as d:
        env=environment()
        env.update(EDITOR_DATA=d,EDITOR_AI='off',EDITOR_VISION='off')
        for label,args in (('Dependency consistency check',['-m','pip','check']),
                           ('Startup check (verify ffmpeg and ffprobe on PATH)',['launch.py','--doctor']),
                           ('Editor self-test',['editor_ai.py','--selftest'])):
            print(label+'...',flush=True)
            execute([str(python(slot)),'-B',*args],slot/'app',180,env,stage=label)


def save(path,state):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as out:
        json.dump(state,out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name,path)


def local(root,record):
    version,sha,expected=record
    number(version)
    check(SHA.fullmatch(sha),'Invalid cached commit')
    slot=safe(root/sha)
    app=safe(slot/'app')
    files={}
    for f in app.rglob('*'):
        if safe(f).is_dir():
            continue
        check(stat.S_ISREG(f.lstat().st_mode),'Invalid cached file')
        files[f.relative_to(app).as_posix()]=f.read_bytes()
    check(verify(files,version,sha)==expected,'Cached release changed')
    check(safe(slot/'runtime').is_dir() and safe(python(slot).parent).is_dir() and python(slot).is_file(),'Missing runtime')
    return slot


def validate_selection(state):
    installed=state['installed']
    check(isinstance(installed,dict),'Invalid selection file. Restore a known good selection before retrying.')
    for key,record in installed.items():
        number(key)
        check(isinstance(record,list) and len(record)==3 and record[0]==key and
              SHA.fullmatch(record[1]) and re.fullmatch('[a-f0-9]{64}',record[2]),
              'Invalid installation record. No recovery attempted.')
    for name in ('active','previous'):
        check(state[name] is None or state[name] in installed,'Incomplete selection. No recovery attempted.')
    check(state['selected']=='auto' or state['selected']==state['active'] in installed,
          'Invalid pin. No recovery attempted.')


def reserve_slot(root,sha,installed):
    """Called under launcher.lock after validating the exact incoming package."""
    check(SHA.fullmatch(sha) and all(rec[1]!=sha for rec in installed.values()),
          'Commit already belongs to a recorded installation. No files moved.')
    slot=safe(root/sha)
    try:
        slot.mkdir()
    except FileExistsError:
        mode=safe(slot).lstat()
        check(stat.S_ISDIR(mode.st_mode) and not getattr(mode,'st_file_attributes',0) &
              stat.FILE_ATTRIBUTE_REPARSE_POINT and not slot.is_mount(),
              'Blocked unexpected file or link at installation location. No files moved.')
        try:
            backup=Path(tempfile.mkdtemp(prefix='unfinished-',dir=root))
            slot.rename(backup/sha)
        except OSError as err:
            raise Failure('Could not set aside unfinished install. '+file_issue(err)) from None
        print('Preserved unregistered install in EditorAI-versions/'+backup.name+'/'+sha)
        slot.mkdir()
    return slot


def prepare(root,source,version,sha,installed):
    files=source.files(sha)
    record=[version,sha,verify(files,version,sha)]
    slot=reserve_slot(root,sha,installed)
    try:
        for name,data in files.items():
            dest=slot/'app'/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:
                f.write(data)
        provision(slot)
        health(local(root,record))
        local(root,record)
    except BaseException:
        try:
            shutil.rmtree(safe(slot))
        except (OSError,Failure):
            print('Cleanup incomplete. Close other installers and retry. The next attempt will preserve leftovers.')
        raise
    return record


def start(slot,data):
    env={k:v for k,v in os.environ.items() if not k.startswith(('GH_','GITHUB_', 'GIT_', 'PYTHON'))}
    env.update(EDITOR_DATA=str(data),PYTHONUTF8='1')
    while True:
        rc=subprocess.call([str(python(slot)),'-B','launch.py'],cwd=slot/'app',env=env)
        if rc!=3:
            return 0 if rc==42 else rc


def manage(action,version,source,root,data):
    path=safe(root/'selection.json')
    try:
        state=json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError:
        state={
            'active':None,'previous':None,'selected':'auto','installed':{},'schema':1,'data':str(data)}
    validate_selection(state)
    check(state['data']==str(data),'Different EDITOR_DATA. Use the original data directory.')
    marker=safe(data/'editor-schema.txt')
    check(state['schema']==1 and (not marker.exists() or marker.read_text().strip()=='1'),
          'Incompatible user data schema. No switch or launch performed.')
    installed=state['installed']
    active=state['active']
    selection=state['selected']
    available={}
    online=False
    if action not in ('rollback','doctor') and not (action=='run' and selection!='auto'):
        try:
            available=source.releases()
            online=True
        except Failure as err:
            print(err,'Using verified local builds only.')
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            print('Release lookup failed. Check the connection and GitHub response. Using local builds only.')
    def show():
        print('Active:',state['active'] or 'none',' Selected:',state['selected'],
              ' Previous:',state['previous'] or 'none')
        print('Available:',', '.join(sorted(set(available)|set(installed),key=number,reverse=True)) or 'none',
              '' if online else '(cached list)')
    if action in ('status','menu'):
        show()
        if action=='status':
            return 0
        choice=input('[Enter] Start  [A] Follow latest  [P] Pin version  [R] Roll back  [Q] Quit > ').strip().lower()
        if choice=='q':
            return 0
        action={'':'run','a':'auto','p':'pin','r':'rollback'}.get(choice)
        check(action,'Unknown choice')
        if action=='pin':
            version=input('Version (e.g. 9.26-dev) > ').strip()
    if action=='rollback':
        version=state['previous']
        check(version,'No previous verified build')
    if action in ('pin','rollback'):
        number(version)
        selection=version
    if action=='auto':
        selection='auto'
    if action=='doctor':
        check(active,'No installed version')
        candidates=[]
    elif selection=='auto':
        candidates=sorted((v for v in available if not active or number(v)>number(active)),
                          key=number,reverse=True)[:5]
    else:
        candidates=[selection]
    target=active
    for v in candidates:
        try:
            if v in installed:
                record=installed[v]
                check(record[0]==v and available.get(v,record[1])==record[1],'Previously seen ref changed')
                slot=local(root,record)
                if v!=active:
                    health(slot)
            else:
                check(v in available,'Version is not installed or available')
                print('Fetching and verifying',v,flush=True)
                record=prepare(root,source,v,available[v],installed)
            installed[v]=record
            target=v
            break
        except (Failure,OSError,KeyError,ValueError,TypeError) as error:
            reason=str(error) if isinstance(error,Failure) else (
                file_issue(error) if isinstance(error,OSError) else 'Invalid release metadata.')
            print('Cannot activate',v,reason)
            if selection!='auto':
                raise Failure('Pinned version unavailable. Selection unchanged.') from None
    if not target:
        if not online:
            raise Failure('No verified local installation. Resolve the release lookup issue above and retry.')
        if not candidates:
            raise Failure('Connected to GitHub but no versioned builds were found.')
        raise Failure('Installation failed. Fix the stage reported above, then reopen the launcher to retry.')
    if action=='auto' and selection!=state['selected'] and (not online or candidates and target==active):
        raise Failure('Update check failed. Existing pin unchanged.')
    check(installed[target][0]==target,'Cached version mismatch')
    slot=local(root,installed[target])
    if active==target and selection=='auto' and action!='doctor':
        print('No newer compatible verified build activated. Keeping',active)
    if active!=target:
        state.update(active=target,previous=active)
    if active!=target or state['selected']!=selection:
        state['selected']=selection
        save(path,state)
    show()
    if action=='doctor':
        health(slot)
        print('Startup health check passed for',target)
        return 0
    if action=='run':
        return start(slot,data)
    print('Selection saved. Use run to launch.')
    return 0


def main(argv=None,source=None,home=None):
    cli=argparse.ArgumentParser(description='EditorAI version manager')
    cli.add_argument('action',nargs='?',default='menu',choices=['menu','run','doctor','status','auto','pin','rollback'])
    cli.add_argument('version',nargs='?')
    args=cli.parse_args(argv)
    if bool(args.version)!=(args.action=='pin'):
        cli.error('Only pin requires a version')
    try:
        check(sys.version_info[:2]==(3,12),'Python 3.12 required')
        home=Path(home or os.getenv('LOCALAPPDATA') or Path.home()).resolve()
        data=Path(os.getenv('EDITOR_DATA') or home/'EditorAI').resolve()
        root=safe(home/'EditorAI-versions')
        check(not data.is_relative_to(root) and not root.is_relative_to(data),'Keep data and versions separate')
        with locked(root):
            return manage(args.action,args.version,source or Github(),root,data)
    except Failure as err:
        print(err)
    except KeyboardInterrupt:
        print('Interrupted. Reopen the launcher to retry.')
    except OSError as err:
        print(file_issue(err))
    except (ValueError,TypeError,KeyError,EOFError,IndexError) as err:
        print('Could not verify local installation:',type(err).__name__)
    return 1


if __name__=='__main__':
    sys.exit(main())
