"""Stable per-user bootstrap. Only verified Git blobs become executable files."""
import time
import threading
import secrets
import urllib.request
import urllib.error
import contextlib
from collections import deque
import errno
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile

REPO = 'awadaad/lplplwok'
URL = 'https://github.com/' + REPO + '.git'
LEGACY = '635399a81c5308bae1246bd36b3bf496c4dcbff1'  # pragma: allowlist secret -- verified 9.26 Git commit ID
LEGACY_HASH = 'f549084ff8da28a07f48bfd59829af230d8f9c21a99ece66500b2b77d32277c5'  # pragma: allowlist secret -- verified 9.26 SHA256SUMS digest
VERSION = re.compile(r'(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})(?:\.([1-9]\d{0,5}))?-dev',re.ASCII)
SHA = re.compile('[0-9a-f]{40}')
# Source Git blob limits shared by retrieval and every package verifier,
# including the publisher and extracted pilot. Include SHA256SUMS itself.
MAX_RELEASE_FILES = 256
MAX_RELEASE_BYTES = 16_000_000
REQUIRED = set('start_editor_bot.bat launch.py editor_ai.py requirements.txt windows.txt studio/__init__.py studio/runtime.py studio/competition.py studio/momentum.py studio/timing.py studio/critic.py studio/dashboard.py studio/score.py RELEASE.md README.md'.split())


class Failure(Exception):
    pass


class LauncherBusy(Failure):
    """The real launcher/engine guard lock is already owned."""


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


LAUNCHER='10.0-dev'
WINDOWS=os.name=='nt'


# Keep console I/O out of the supervisor's polling, installation and drain paths.
_display = None
NO_CONSOLE = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def announce(*parts, end='\n', flush=False):
    display = _display
    if display is None:
        print(*parts, end=end, flush=flush)
    else:
        display(' '.join(map(str, parts)) + end)


# WinGet Gyan.FFmpeg 9.1 portable package: the official community manifest
# identifies this nested x64 directory and hashes the ZIP, not the binaries.
# These two executable fingerprints were observed and tested on the approved
# installation. They authorize only this exact fallback, never all FFmpeg
# versions. The ordinary configured PATH remains the normal trusted route.
FFMPEG_FALLBACK_PARTS=('Microsoft','WinGet','Packages',
    'Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe','ffmpeg-9.1-full_build','bin')
FFMPEG_FALLBACK_SHA256={
    'ffmpeg':'3ab4a9c404504ebff6662d6a48661db952f88ee7fb7d5949a711cad7a763b2cf',  # pragma: allowlist secret -- observed executable checksum
    'ffprobe':'ff181a5b52664aae7a9f673c3a718440706b33511e8a3e38064ff4f21f1a7bed',  # pragma: allowlist secret -- observed executable checksum
}


def _regular_native(path,directory=False):
    info=path.lstat()
    if (getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT or
            not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
        raise ValueError('Unexpected native program path')
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def recover_ffmpeg_path(environ=None):
    """Use ordinary PATH, or recover the exact known WinGet pair in this process only.

    Never crawl package caches, choose a newer unknown executable, alter system
    settings or fetch a binary. Verify *both* expected bytes before executing
    either version probe. A verified installed source package is not proof of
    its publisher signature; the fallback is restricted to the observed pair.
    """
    env=os.environ if environ is None else environ
    original=env.get('PATH','')
    tools=('ffmpeg','ffprobe')
    try:
        if all(shutil.which(tool,path=original) for tool in tools):
            return 'configured'
        raw=env.get('LOCALAPPDATA')
        if not raw:
            return 'unavailable'
        folder=Path(raw)
        if not folder.is_absolute():
            return 'unavailable'
        _regular_native(folder,directory=True)
        for part in FFMPEG_FALLBACK_PARTS:
            folder=folder/part
            _regular_native(folder,directory=True)
        programs={tool:folder/(tool+'.exe') for tool in tools}
        records={}
        for tool,exe in programs.items():
            before=_regular_native(exe)
            if not 0<before[2]<=512*1024*1024:
                return 'unavailable'
            with exe.open('rb') as binary:
                digest=hashlib.file_digest(binary,'sha256').hexdigest()
            if digest!=FFMPEG_FALLBACK_SHA256[tool] or _regular_native(exe)!=before:
                return 'unavailable'
            records[tool]=before
        # Prepend the pair atomically only after both resolve to the checked
        # directory, rather than a stale alias, CWD executable or different
        # tool. Windows path case/spelling can differ: use same-file identity.
        proposed=str(folder)+(os.pathsep+original if original else '')
        for tool,exe in programs.items():
            resolved=shutil.which(tool,path=proposed)
            if not resolved or not Path(resolved).samefile(exe):
                return 'unavailable'
        probe_env={k:v for k,v in env.items() if not k.upper().startswith(
            ('GH_','GITHUB_','GIT_','TELEGRAM_','PYTHON','EDITOR_','SSH_'))}
        probe_env['PATH']=proposed
        for tool,exe in programs.items():
            if _regular_native(exe)!=records[tool]:
                return 'unavailable'
            result=subprocess.run([str(exe),'-version'],cwd=folder,env=probe_env,
                       stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                       timeout=10,check=False,creationflags=NO_CONSOLE)
            banner=result.stdout.splitlines()[:1] if isinstance(result.stdout,bytes) else []
            expected=tool.encode()+b' version 9.1-full_build-www.gyan.dev'
            if (result.returncode or not banner or
                    not re.match(re.escape(expected)+rb'(?:\s|$)',banner[0]) or
                    _regular_native(exe)!=records[tool]):
                return 'unavailable'
        env['PATH']=proposed
        return 'recovered'
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        return 'unavailable'


def require_windows_media_tools():
    if not WINDOWS:
        return
    state=recover_ffmpeg_path()
    if state=='recovered':
        announce('Recovered the verified installed Gyan FFmpeg 9.1 and ffprobe for this session. No new download.',flush=True)
    elif state!='configured':
        raise Failure('FFmpeg and ffprobe are not on PATH and the known installed package could not be verified. '
                      'Repair the WinGet aliases or put your trusted FFmpeg bin on PATH, then retry. No editor runtime download started.')


@contextlib.contextmanager
def buffered_display(write):
    """Bound stale output while Windows is holding a selection or Pause."""
    global _display
    from collections import deque
    pending = deque(maxlen=128)
    ready = threading.Event()
    def submit(line):
        pending.append(line)
        ready.set()
    def pump():
        while True:
            ready.wait()
            ready.clear()
            while pending:
                line = pending.popleft()
                if line is None:
                    return
                try:
                    write(line)
                except OSError:
                    return
    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    _display = submit
    try:
        yield
    finally:
        _display = None
        submit(None)
        thread.join(timeout=.5)


@contextlib.contextmanager
def console_guard():
    """Scope QuickEdit changes to the attached window, including the UAC child."""
    if os.name != 'nt':
        yield
        return
    import ctypes as c
    from ctypes import wintypes as w
    kernel = c.WinDLL('kernel32', use_last_error=True)
    kernel.GetStdHandle.argtypes = [w.DWORD]
    kernel.GetStdHandle.restype = w.HANDLE
    kernel.GetConsoleMode.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
    kernel.SetConsoleMode.argtypes = [w.HANDLE, w.DWORD]
    kernel.WriteConsoleW.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD, c.POINTER(w.DWORD), w.LPVOID]
    inp = kernel.GetStdHandle(-10)
    out = kernel.GetStdHandle(-11)
    original, mode = w.DWORD(), w.DWORD()
    changed = (kernel.GetConsoleMode(inp, c.byref(original)) and
               kernel.SetConsoleMode(inp, (original.value | 0x80) & ~0x40))
    def write(line):
        # Avoid holding Python's stdout lock while the terminal is paused.
        text = line.replace('\n','\r\n')
        units = len(text.encode('utf-16-le')) // 2
        kernel.WriteConsoleW(out, text, units, c.byref(w.DWORD()), None)
    try:
        if kernel.GetConsoleMode(out, c.byref(mode)):
            with buffered_display(write):
                yield
        else:
            yield
    finally:
        if changed:
            kernel.SetConsoleMode(inp, original.value)


# The bot never owns a console. Its window is a separate read-only viewer of one bounded
# snapshot file, so selecting text, Pause, Ctrl+C or closing the window only affects the viewer.
# The supervisor only updates memory. One daemon thread owns every status file operation.
STATUS = 'launcher-status.json'
STATES = ('starting','running','updating','recovering','stopping','stopped','failed')
FRESH = 10
_status = None


def clean(text, limit=300):
    """Printable, single line and bounded. Status text is displayed, never interpreted."""
    text = ''.join(ch if ch.isprintable() else ' ' for ch in str(text))
    return ' '.join(text.split())[:limit]


def status_path(home=None):
    return Path(home or os.getenv('LOCALAPPDATA') or Path.home()).resolve()/'EditorAI-versions'/STATUS


class StatusFeed:
    """Best-effort snapshot for the window. A slow disk, a locked file or no window at all
    can never delay or fail the supervisor."""
    def __init__(self, path, interval=1.5):
        self.path = path
        self.interval = interval
        self.lock = threading.Lock()
        self.done = threading.Event()
        self.lines = deque(maxlen=20)
        self.seq = 0
        self.fields = dict(v=1, run=secrets.token_hex(4), launcher=LAUNCHER, started=time.time(),
                           state='starting', summary='', net=None, live='')
        self.thread = threading.Thread(target=self.pump, daemon=True)

    def record(self, text):
        """announce() sink. A line ending in a carriage return is progress that replaces itself."""
        text = str(text)
        line = clean(text)
        with self.lock:
            if text.endswith('\r'):
                self.fields['live'] = line
            elif line:
                self.seq += 1
                self.lines.append([self.seq, line])
                self.fields['live'] = ''

    def set(self, **fields):
        with self.lock:
            self.fields.update({k: clean(v) if isinstance(v, str) else v for k, v in fields.items()})

    def snapshot(self):
        with self.lock:
            return dict(self.fields, updated=time.time(), seq=self.seq, lines=list(self.lines))

    def write(self):
        try:
            data = json.dumps(self.snapshot()).encode()
            folder = safe(self.path.parent)
            folder.mkdir(parents=True, exist_ok=True)
            temp = safe(folder/(STATUS+'.tmp'))
            temp.write_bytes(data)
            os.replace(temp, safe(self.path))
        except (OSError, ValueError, Failure):
            pass  # The viewer may be reading the file. Retry on the next beat.

    def pump(self):
        while True:
            self.write()
            if self.done.wait(self.interval):
                self.write()
                return

    def start(self):
        self.thread.start()

    def close(self, state):
        self.set(state=state, live='')
        self.done.set()
        if self.thread.is_alive():
            self.thread.join(timeout=2)


def publish(**fields):
    feed = _status
    if feed is not None:
        feed.set(**fields)


def read_status(path):
    """A validated snapshot or None. Never raises and never trusts the file's text."""
    try:
        with safe(path).open('rb') as handle:
            raw = handle.read(65537)
        snap = json.loads(raw) if len(raw) <= 65536 else None
    except (OSError, ValueError, RecursionError, Failure):
        return None
    if not isinstance(snap, dict) or snap.get('v') != 1 or snap.get('state') not in STATES:
        return None
    times, rows = (snap.get('updated'), snap.get('started')), snap.get('lines')
    if not isinstance(rows, list) or not all(type(t) in (int, float) and math.isfinite(t) for t in times):
        return None
    lines = [(row[0], clean(row[1])) for row in rows[-20:] if isinstance(row, list) and len(row) == 2
             and type(row[0]) is int and isinstance(row[1], str)]
    net = snap.get('net')
    return dict(state=snap['state'], updated=float(times[0]), started=float(times[1]),
                run=clean(snap.get('run', ''), 16), summary=clean(snap.get('summary', '')),
                live=clean(snap.get('live', '')), net=net if isinstance(net, bool) else None, lines=lines)


def set_title(text):
    if WINDOWS:
        with contextlib.suppress(OSError, AttributeError):
            import ctypes
            ctypes.windll.kernel32.SetConsoleTitleW(text)


LABELS = dict(starting='Starting', running='Running', updating='Switching versions. Queued edits finish first',
              recovering='Version recovery controls only. No editing worker is running',
              stopping='Stopping after active and queued edits finish', stopped='EditorAI stopped',
              failed='EditorAI stopped with an error')


def watch(path, launched=True, wait=90, grace=8, poll=1.0, linger=5, now=time.time, sleep=time.sleep,
          title=set_title, out=None, launched_after=None):
    """Read-only status window. It never takes the launcher lock, touches the version store,
    starts processes or contacts Telegram, so nothing done to this window can reach the bot."""
    def emit(text):
        with contextlib.suppress(OSError, ValueError):
            announce(text, flush=True)
    write = out or emit
    def show(text):
        write(time.strftime('%H:%M:%S') + '  ' + text)
    write(f'EditorAI {LAUNCHER} status window')
    write('The bot runs in the background. Closing this window does not stop it.')
    write('Stop it with /stopbot in your private Telegram chat. Use /status there for edit progress.')
    show('Waiting for the background process to report.' if launched else
         'EditorAI is already running. Connecting to it.')
    begin = seen = now()
    earliest = begin - 5 if launched_after is None else launched_after
    run, last, shown, net, quiet, titled = None, 0, None, None, False, None
    try:
        while True:
            snap, at = read_status(path), now()
            fresh = (snap is not None and -60 < at - snap['updated'] <= FRESH and
                     not (launched and run is None and snap['started'] < earliest))
            if fresh and snap['run'] != run:
                if run is not None:
                    show('A new background process took over.')
                run, last, shown, net = snap['run'], 0, None, None
            if run is None:
                if at - begin > (wait if launched else grace):
                    show(f'No status from the background process after {wait} seconds. Startup errors appear '
                         'in a Windows dialog or in the administrator window. Check /status in Telegram.'
                         if launched else
                         'Another EditorAI launcher or diagnostic is running without a status window. If an '
                         'older EditorAI runs in the background, send /stopbot in your private Telegram chat, '
                         'wait until it reports that it stopped, then start start_editor_bot.bat again.')
                    return 1
            elif fresh:
                seen = at
                if quiet:
                    quiet = False
                    show('Updates resumed.')
                for seq, text in snap['lines']:
                    if seq > last:
                        last = seq
                        show(text)
                if (snap['state'], snap['summary']) != shown:
                    shown = snap['state'], snap['summary']
                    extra = ' · ' + snap['summary'] if snap['state'] in ('running','recovering') and snap['summary'] else ''
                    if snap['state'] != 'starting':
                        show(LABELS[snap['state']] + extra)
                if snap['net'] is not None and snap['net'] != net:
                    if snap['net'] is False:
                        show('Telegram unreachable. Retrying.')
                    elif net is False:
                        show('Telegram reachable again.')
                    net = snap['net']
                if snap['state'] == 'stopped':
                    show('Double-click start_editor_bot.bat to start it again.')
                    sleep(linger)
                    return 0
                if snap['state'] == 'failed':
                    return 1
            elif not quiet and at - seen > FRESH:
                quiet = True
                show(f'No update from the background process for {int(at - seen)} seconds. It may be busy, '
                     'the PC may have slept, or it stopped. Check /status in Telegram.')
            if run is None:
                text = 'starting'
            else:
                text = (snap['live'] if fresh and snap['live'] else LABELS[shown[0]] if shown else 'starting')
                text += ' · no update' if quiet else ' · Telegram offline' if net is False else ''
            text = f'EditorAI {LAUNCHER} · {text}'
            if text != titled:
                titled = text
                title(text)
            sleep(poll)
    except KeyboardInterrupt:
        if shown is None or shown[0] not in ('stopped','failed'):
            show('Status window closed. The bot keeps running.')
        return 0


def supervisor_running(root):
    """True while another launcher holds the lock. Never creates files."""
    try:
        if not (root/'launcher.lock').is_file():
            return False
        with locked(root):
            return False
    except Failure:
        return True
    except OSError:
        return False


def show_or_start(profile, start):
    """Show the running supervisor, or start one and show it. None if start() declined."""
    path = status_path(profile)
    launched_after = time.time()
    if supervisor_running(path.parent):
        return watch(path, launched=False)
    # Another launcher can claim the lock between inspection and startup.
    # Never unlink its status. A new viewer ignores earlier run timestamps.
    if start():
        return watch(path, launched_after=launched_after)


@contextlib.contextmanager
def phase(index,version,label,interval=None):
    """Stage count tracks the workflow, never inferred download completion."""
    start=time.monotonic()
    stop=threading.Event()
    interactive=_display is not None or sys.stdout.isatty()
    prefix=f'[{index}/7] {version} | {label}'
    def emit(status,final=False):
        elapsed=int(time.monotonic()-start)
        line=f'{prefix} | {elapsed//60:02d}:{elapsed%60:02d} {status}'
        announce(line,end='\r' if interactive and not final else '\n',flush=True)
    def pulse():
        delay=interval or (2 if interactive else 15)
        tick=0
        while not stop.wait(delay):
            tick+=1
            emit('waiting'+'.'*(1+tick%3))
            if not interactive and not interval:
                delay=min(120,delay*2)
    emit('starting',True)
    thread=threading.Thread(target=pulse,daemon=True)
    thread.start()
    status='failed'
    try:
        yield
        status='done'
    except KeyboardInterrupt:
        status='cancelled'
        raise
    finally:
        stop.set()
        thread.join()
        emit(status+'     ' if interactive else status,True)


def execute(args, cwd, timeout=60, env=None, stage=None):
    tool=args[0]
    label=stage or ('GitHub release lookup' if tool=='gh' else 'Git download')
    try:
        # File-backed capture avoids blocked pipes and keeps verbose pip output out of RAM.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            result=subprocess.run(args,cwd=cwd,env=env or environment(tool in ('git','gh')),
                creationflags=NO_CONSOLE,stdin=subprocess.DEVNULL,stdout=out,stderr=err,timeout=timeout)
            if result.returncode:
                def tail(f):
                    f.seek(max(0,f.tell()-8192))
                    return f.read(8192)
                raise subprocess.CalledProcessError(result.returncode,args,tail(out),tail(err))
            if stage:
                out.seek(max(0,out.tell()-8192))
            else:
                out.seek(0)
            return out.read()
    except FileNotFoundError:
        hint={'gh':'Install GitHub CLI (gh) and reopen the terminal.',
              'git':'Install Git for Windows and reopen the terminal.'}.get(tool,
              'Python executable missing. Check Python 3.12 and the managed runtime.')
    except subprocess.TimeoutExpired:
        hint=f'Timed out after {timeout} seconds. Check connectivity and retry.'
    except subprocess.CalledProcessError as err:
        # Only match fixed signatures. Never echo commands, credentials, paths or child output.
        detail=((err.stderr or b'')+(err.stdout or b'')).lower()
        speech_errors={31:'Missing pkg_resources. Use the repaired speech environment in 9.32-dev.',
                       32:'CTranslate2 import failed. Check the Microsoft Visual C++ x64 runtime.',
                       33:'Faster-Whisper or audio decoder import failed.',
                       34:'Silero voice detection failed during ONNX inference.'}
        if stage=='Whisper import and voice detection' and err.returncode in speech_errors:
            hint=speech_errors[err.returncode]
        elif b"no module named 'pkg_resources'" in detail:
            hint='Missing pkg_resources. Use 9.32-dev or newer.'
        elif b'dll load failed' in detail or b'winerror 126' in detail:
            hint='Windows DLL load failed. Check the Microsoft Visual C++ x64 runtime.'
        elif tool=='gh' and any(x in detail for x in (b'gh auth login',b'http 401',b'bad credentials')):
            hint='Sign in with gh auth login --hostname github.com --web --git-protocol https.'
        elif tool in ('git','gh'):
            hint='Check network access, gh auth status and repository permissions.'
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
        allowed_visibility = ((info.get('private') is True and info.get('visibility') == 'private') or
                              (info.get('private') is False and info.get('visibility') == 'public'))
        check(info.get('id') == 1500521373 and allowed_visibility
              and info.get('full_name') == REPO and info.get('clone_url') == URL,
              'Wrong GitHub repository or visibility')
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
            check(0<len(entries)<=MAX_RELEASE_FILES,'Invalid tree size')
            files={}
            total=0
            for line in entries:
                meta,path=line.split(b'\t',1)
                name=filename(path.decode('ascii'))
                mode,kind,oid,size=meta.split()
                check(mode==b'100644' and kind==b'blob','Non-regular Git entry blocked')
                total+=int(size)
                check(total<=MAX_RELEASE_BYTES and name not in files,'Oversized or duplicate release')
                files[name]=git('cat-file','blob',oid.decode())
            return files


def verify(files,version,sha):
    number(version)
    check(SHA.fullmatch(sha),'Invalid SHA')
    check(0<len(files)<=MAX_RELEASE_FILES,'Invalid tree size')
    check(sum(map(len,files.values()))<=MAX_RELEASE_BYTES,'Oversized release')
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
        protocol=cfg.get('bootstrap')
        check(protocol in (1,2,3) and cfg.get('python')=='3.12','Incompatible launcher or Python')
        if protocol>=2:
            check({'engine_bridge.py','updater.py'}<=files.keys(),'Incomplete supervisor package')
        if protocol==3:
            check({'speech.txt','cuda.txt','studio/speech.py','studio/runtime_smoke.py'}<=files.keys(),
                  'Incomplete split runtime package')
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
            raise LauncherBusy('Editor or updater already running. Wait for it to exit.') from None
        try:
            yield
        finally:
            if os.name=='nt':
                # Windows can release a closed handle's lock late. The window's check is
                # followed at once by the supervisor taking this lock, so unlock explicitly.
                with contextlib.suppress(OSError):
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)


def python(slot):
    return slot/'runtime'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def modern(slot):
    return (slot/'app'/'speech.txt').is_file()


def speech_python(slot):
    return slot/'speech'/'Scripts'/'python.exe'


def provision(slot):
    cfg=slot/'app'/'compatibility.json'
    version=json.loads(cfg.read_text())['version'] if cfg.exists() else '9.26-dev'
    split=WINDOWS and modern(slot)
    with phase(4,version,'Create Python 3.12 runtime'):
        for name in (['runtime','speech'] if split else ['runtime']):
            execute([sys.executable,'-I','-m','venv',str(slot/name)],slot,180,stage='Python environment creation')
    def packages(exe,label,requirements,*extra):
        with phase(5,version,label):
            execute([str(exe),'-I','-m','pip','--isolated','install','--only-binary=:all:',
                     '--disable-pip-version-check','--no-input','--progress-bar','off',*requirements,*extra],
                    slot/'app',3600,stage=label)
    if WINDOWS:
        packages(python(slot),'Download and install PyTorch CUDA',
                 ['-r','cuda.txt'] if split else ['torch','torchvision'],
                 '--index-url','https://download.pytorch.org/whl/cu124')
    packages(python(slot),'Download and install editor dependencies',
             ['-r','windows.txt' if WINDOWS else 'requirements.txt'])
    if split:
        packages(speech_python(slot),'Download and install isolated speech dependencies',['-r','speech.txt'])


def health(slot):
    with tempfile.TemporaryDirectory() as d:
        env=environment()
        env.update(EDITOR_DATA=d,EDITOR_AI='off',EDITOR_VISION='off')
        def run(exe,label,*args):
            announce('  '+label,flush=True)
            return execute([str(exe),'-B',*args],slot/'app',180,env,stage=label)
        run(python(slot),'Dependency consistency check','-m','pip','check')
        if WINDOWS and modern(slot):
            run(speech_python(slot),'Speech dependency consistency check','-m','pip','check')
            run(speech_python(slot),'Whisper import and voice detection','-I','studio/speech.py','--smoke')
            status=run(python(slot),'Vision imports and ONNX execution','-I','studio/runtime_smoke.py')
            last=status.strip().splitlines()[-1:]
            check(last in ([b'CUDA_OK'],[b'CPU_ONLY']),'Provider result missing')
            announce('  CUDA computation verified.' if last==[b'CUDA_OK'] else
                  '  WARNING: CUDA unavailable to PyTorch. Only CPU execution verified.',flush=True)
        run(python(slot),'Startup check (verify ffmpeg and ffprobe on PATH)','launch.py','--doctor')
        run(python(slot),'Editor self-test','editor_ai.py','--selftest')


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
    if WINDOWS and modern(slot):
        check(safe(slot/'speech').is_dir() and safe(speech_python(slot).parent).is_dir() and
              safe(speech_python(slot)).is_file(),'Missing speech runtime')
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
        announce('Preserved unregistered install in EditorAI-versions/'+backup.name+'/'+sha)
        slot.mkdir()
    return slot


def prepare(root,source,version,sha,installed):
    with phase(2,version,getattr(source,'label','Fetch source from GitHub')):
        files=source.files(sha)
    with phase(3,version,'Verify commit package and compatibility'):
        record=[version,sha,verify(files,version,sha)]
        if WINDOWS and b'onnxruntime-gpu==1.20.1' in files['windows.txt'].splitlines():
            raise Failure('Historical Windows GPU wheel unavailable. Choose 9.30-dev or newer.')
    slot=reserve_slot(root,sha,installed)
    try:
        for name,data in files.items():
            dest=slot/'app'/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:
                f.write(data)
        provision(slot)
        with phase(6,version,'Health checks'):
            health(local(root,record))
            local(root,record)
    except BaseException:
        try:
            shutil.rmtree(safe(slot))
        except (OSError,Failure):
            announce('Cleanup incomplete. Close other installers and retry. The next attempt will preserve leftovers.')
        raise
    return record


def manage(action,version,source,root,data,activate=None):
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
    initially_installed=set(installed)
    active=state['active']
    selection=state['selected']
    available={}
    online=False
    if action not in ('rollback','doctor') and not (action=='run' and selection!='auto'):
        try:
            with phase(1,LAUNCHER,'Launcher checking GitHub releases'):
                available=source.releases()
            online=True
        except Failure as err:
            announce(err,'Using verified local builds only.')
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            announce('Release lookup failed. Check the connection and GitHub response. Using local builds only.')
    def show():
        announce('Saved active:' if action=='status' else 'Active:',state['active'] or 'none',' Selected:',state['selected'],
              ' Previous:',state['previous'] or 'none')
        announce('Available:',', '.join(sorted(set(available)|set(installed),key=number,reverse=True)) or 'none',
              '' if online else '(cached list)')
    if action=='status':
        show()
        return state,available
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
    started=None
    # Automatic startup may advance through the bounded candidate list even if
    # a package passed disposable health checks but cannot initialize its real
    # worker. Only a conclusively reaped PRE-accept child permits that retry.
    # Interactive version switches and pinned starts keep their old semantics.
    retry_cold=action=='run' and selection=='auto' and activate is not None
    for v in candidates:
        try:
            if v in installed:
                record=installed[v]
                check(record[0]==v and available.get(v,record[1])==record[1],'Previously seen ref changed')
                with phase(3,v,'Verify installed source'):
                    slot=local(root,record)
                if v!=active:
                    with phase(6,v,'Health checks'):
                        health(slot)
            else:
                check(v in available,'Version is not installed or available')
                record=prepare(root,source,v,available[v],installed)
            if retry_cold:
                slot=local(root,record)  # Verify again after any health/provisioning work.
            installed[v]=record
        except (Failure,OSError,KeyError,ValueError,TypeError) as error:
            reason=str(error) if isinstance(error,Failure) else (
                file_issue(error) if isinstance(error,OSError) else 'Invalid release metadata.')
            announce('Cannot activate',v,reason)
            if selection!='auto':
                raise Failure('Pinned version unavailable. Selection unchanged.') from None
            continue
        if retry_cold:
            try:
                with phase(7,v,'Launch editor and wait for readiness'):
                    activate(slot,v,record=tuple(record))
                    # If the child has started, any source re-verification
                    # failure is NOT a retryable cold-start failure. Let the
                    # supervisor restore the saved engine or fail closed.
                    local(root,record)
            except WorkerColdStartFailure as error:
                announce('Cannot activate',v,str(error),'Trying another eligible build.')
                # Record only the checked package, not activation. Retain the
                # local cache if a later candidate successfully starts so the
                # next startup doesn't repeat its full dependency download.
                continue
            started=v
        target=v
        break
    if not target:
        if not online:
            raise Failure('No verified local installation. Resolve the release lookup issue above and retry.')
        if not candidates:
            raise Failure('Connected to GitHub but no versioned builds were found.')
        raise Failure('Installation failed. Fix the stage reported above, then reopen the launcher to retry.')
    if action=='auto' and (not online or not available or candidates and target==active):
        raise Failure('Update check failed. Selection unchanged.')
    check(installed[target][0]==target,'Cached version mismatch')
    if started!=target:
        if active==target and selection=='auto':
            with phase(3,target,'Verify installed source'):
                slot=local(root,installed[target])
        else:
            slot=local(root,installed[target])
        if active==target and selection=='auto' and action!='doctor':
            announce('Local fallback. Keeping' if not online or candidates else 'Up to date. Keeping',active,flush=True)
        if activate:
            with phase(7,target,'Launch editor and wait for readiness'):
                activate(slot,target,record=tuple(installed[target]))
                local(root,installed[target])
    if active!=target:
        state.update(active=target,previous=active)
    if (active!=target or state['selected']!=selection or
            (retry_cold and set(installed)!=initially_installed)):
        state['selected']=selection
        save(path,state)
    show()
    if action=='doctor':
        with phase(6,target,'Health checks'):
            health(slot)
        announce('Startup health check passed for',target)
        return 0
    return state


def _launch_paths(home=None):
    check(sys.version_info[:2]==(3,12),'Python 3.12 required')
    home=Path(home or os.getenv('LOCALAPPDATA') or Path.home()).resolve()
    data=Path(os.getenv('EDITOR_DATA') or home/'EditorAI').resolve()
    root=safe(home/'EditorAI-versions')
    check(not data.is_relative_to(root) and not root.is_relative_to(data),'Keep data and versions separate')
    return root,data


def _main_locked(action,source,root,data):
    """Shared CLI/background work. Caller owns the real launcher lock."""
    if action in ('run','doctor'):
        require_windows_media_tools()
    if action in ('doctor','status'):
        manage(action,None,source or Github(),root,data)
        return 0
    with locked(safe(root/'engine-guard')):
        pass
    if action=='setup':
        return setup(root,data)
    return serve(root,data,source or Github())


def _main_result(invoke):
    try:
        return invoke()
    except Failure as err:
        announce(err)
    except KeyboardInterrupt:
        announce('Interrupted. Reopen the launcher to retry.')
    except OSError as err:
        announce(file_issue(err))
    except (ValueError,TypeError,KeyError,EOFError,IndexError) as err:
        announce('Could not verify local installation:',type(err).__name__)
    return 1


def main(argv=None,source=None,home=None):
    argv=sys.argv[1:] if argv is None else argv
    if len(argv)>1 or (argv and argv[0] not in ('run','setup','doctor','status')):
        announce('Use setup, run, status or doctor. Version changes are available only in Telegram.')
        return 1
    action=argv[0] if argv else 'run'
    def invoke():
        root,data=_launch_paths(home)
        with locked(root):
            return _main_locked(action,source,root,data)
    return _main_result(invoke)


# The supervisor owns the sole Telegram poll and the repository client.
# Tokens never go into the worker arguments, selection file or diagnostic output.
def protect(raw, decrypt=False):
    import ctypes as c
    from ctypes import wintypes as w
    class Blob(c.Structure):
        _fields_=[('size',w.DWORD),('ptr',c.c_void_p)]
    buf=c.create_string_buffer(raw)
    src=Blob(len(raw),c.addressof(buf))
    out=Blob()
    fn=c.windll.crypt32.CryptUnprotectData if decrypt else c.windll.crypt32.CryptProtectData
    check(fn(c.byref(src),None,None,None,None,1,c.byref(out)),
          'Windows credential protection failed. Run setup under the installing Windows account.')
    try:
        return c.string_at(out.ptr,out.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(out.ptr))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class Telegram:
    def __init__(self,token):
        check(re.fullmatch(r'[1-9][0-9]{4,15}:[A-Za-z0-9_-]{20,128}',token),
              'Missing or invalid bot configuration. Run start_editor_bot.bat setup.')
        self.token=token
        self.bot=int(token.split(':')[0])
        self.client=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

    def call(self,method,*,request_timeout=35,**payload):
        req=urllib.request.Request('https://api.telegram.org/bot'+self.token+'/'+method,
            json.dumps(payload).encode(),{'Content-Type':'application/json'})
        try:
            with self.client.open(req,timeout=request_timeout) as res:
                result=json.load(res)
                if result.get('ok'):
                    return result['result']
        except urllib.error.HTTPError as err:
            if err.code in (401,404):
                raise Failure('Bot authentication failed. Run setup again.') from None
            if err.code==409:
                raise Failure('Another poller or webhook is active. Stop it before running this launcher.') from None
        except Exception:
            pass
        raise Failure('Telegram unavailable. Check connectivity and retry.')

    def send(self,owner,text):
        try:
            self.call('sendMessage',chat_id=owner,text=text[:4000])
        except Failure:
            announce('Telegram notification unavailable.')

    def poll(self,offset):
        return self.call('getUpdates',offset=offset,timeout=2,limit=1,
                         allowed_updates=['message','callback_query'])


def private_sender(msg):
    sender=msg.get('from') or {}
    chat=msg.get('chat') or {}
    uid=sender.get('id')
    if (type(uid) is int and uid>0 and sender.get('is_bot') is False and
            chat.get('type')=='private' and chat.get('id')==uid and
            not any(k in msg for k in ('forward_origin','forward_date','forward_from','sender_chat',
                     'forward_sender_name','via_bot','business_connection_id','edit_date','document','caption','photo',
                     'video','audio','voice','animation','sticker','video_note'))):
        return uid


def setup(root,data,pilot=False):
    import getpass
    token=os.environ.get('TELEGRAM_BOT_TOKEN','')
    if not token and os.name=='nt':
        check(sys.stdin.isatty(),'Run setup from an interactive Windows terminal.')
        token=getpass.getpass('Telegram bot token (hidden): ').strip()
    api=Telegram(token)
    check(api.call('getMe')['id']==api.bot,'Unexpected Telegram identity.')
    cache=safe(data/'.editor_cache')
    cache.mkdir(parents=True,exist_ok=True)
    config=safe(cache/'config.json')
    cfg=json.loads(config.read_text(encoding='utf8')) if config.exists() else {}
    owner=cfg.get('owner')
    check(owner is None or (type(owner) is int and owner>0 and cfg.get('owner_chat')==owner),
          'Inconsistent existing owner. Restore the original paired configuration.')
    binding=safe(root/'telegram.json')
    old=json.loads(binding.read_text()) if binding.exists() else {}
    check(not old or (old['data']==str(data) and old['owner']==owner),'Existing owner binding differs.')
    offset=old.get('offset',cfg.get('offset',0)) if old.get('bot',api.bot)==api.bot else 0
    if owner is None:
        code=secrets.token_hex(12)
        announce('Send this private message to your bot within five minutes: /start '+code,flush=True)
        until=time.monotonic()+300
        while owner is None:
            check(time.monotonic()<until,'Pairing expired. Run setup again.')
            for update in api.poll(offset):
                offset=update['update_id']+1
                msg=update.get('message') or {}
                if msg.get('text')=='/start '+code:
                    owner=private_sender(msg)
                    if owner:
                        break
    cfg.update(owner=owner,owner_chat=owner,offset=offset)
    save(config,cfg)
    info=dict(owner=owner,bot=api.bot,data=str(data),offset=offset)
    if os.name=='nt':
        info['protected']=protect(token.encode()).hex()
    save(binding,info)
    if pilot:
        api.send(owner,'Paired. Starting the v10 pilot now.')
        announce('Paired. Starting the local pilot.')
    else:
        api.send(owner,'Setup complete. Start EditorAI, then send /versions for owner controls.')
        announce('Paired. Start start_editor_bot.bat normally.')
    return 0


class WorkerUnavailable(Failure):
    """Private pipe ended or returned invalid protocol data."""


class WorkerColdStartFailure(Failure):
    """The unaccepted worker was conclusively reaped before recovery began."""


class Engine:
    """One child, with an inherited private pipe and a fixed acknowledgement protocol."""
    def __init__(self,slot,data,token,owner):
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(
            ('GH_','GITHUB_','GIT_','PYTHON','TELEGRAM_','SSH_'))}
        env.update(EDITOR_DATA=str(data),GIT_TERMINAL_PROMPT='0',GIT_CONFIG_GLOBAL=os.devnull,
                   GH_CONFIG_DIR=str(slot.parent/'no-github-credentials'))
        bridge=Path(__file__).resolve().with_name('engine_bridge.py')
        self.p=subprocess.Popen([str(python(slot)),'-I','-B',str(bridge)],cwd=slot/'app',
            env=env,creationflags=NO_CONSOLE,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.cold_start(token,owner)

    # Long enough for cold native imports. Never apply this to recovery, queued
    # renders, message processing or graceful drain of an already accepted child.
    COLD_START_SECONDS=180

    def cold_start(self,token,owner):
        seen=threading.Event()
        reply=[]
        reader=None
        def read_checkpoint():
            try:
                reply.append(self.p.stdout.readline(32))
            except (OSError,ValueError):
                pass
            finally:
                seen.set()
        try:
            self.p.stdin.write(json.dumps({'token':token,'owner':owner,'cold_start':1}).encode()+b'\n')
            self.p.stdin.flush()
            # Windows anonymous pipes do not support select(). Kill before
            # closing a pipe the reader is using, then join the single reader.
            reader=threading.Thread(target=read_checkpoint,daemon=True)
            reader.start()
            if not seen.wait(self.COLD_START_SECONDS):
                raise Failure('Editor worker cold start timed out before recovery. Check the native runtime and retry.')
            check(reply==[b'initialized\n'],'Editor worker initialization failed. Check dependencies and pairing.')
        except (OSError,Failure,KeyboardInterrupt) as error:
            # The bridge is parked before job recovery and cannot run a job or
            # delivery until the supervisor grants the private start message.
            self.p.kill()
            self.p.wait()
            with contextlib.suppress(OSError):
                self.p.stdin.close()
            if reader is not None and reader.ident is not None:
                reader.join()
            self.p.stdout.close()
            if isinstance(error,KeyboardInterrupt):
                raise
            reason=str(error) if isinstance(error,Failure) else (
                'Editor worker initialization failed. '+file_issue(error))
            # Only mark a cold failure after the child has been killed and
            # reaped and the private pipe closed; never classify a live or
            # accepted worker as safe to retry during automatic startup.
            raise WorkerColdStartFailure(reason) from None
        reader.join()
        # This second acknowledgement is normal operational readiness; restored
        # jobs may now exist, so the cold-start deadline no longer applies.
        self.exchange({'start':True})

    def exchange(self,request):
        try:
            self.p.stdin.write(json.dumps(request).encode()+b'\n')
            self.p.stdin.flush()
            if self.p.stdout.readline(32)==b'ready\n':
                return
        except (OSError,ValueError):
            pass
        self.close()
        raise WorkerUnavailable('Editor worker unavailable. Verify dependencies and pairing with setup.')

    def idle(self):
        """Query an idle worker without handing it another update."""
        try:
            self.p.stdin.write(b'{"query":"idle"}\n')
            self.p.stdin.flush()
            response=self.p.stdout.readline(32)
        except (OSError,ValueError):
            response=b''
        if response==b'blocked\n':
            raise Failure('Worker queue could not be verified. No version switch performed.')
        if response not in (b'idle\n',b'busy\n'):
            raise WorkerUnavailable('Editor worker unavailable during queue inspection.')
        return response==b'idle\n'

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        result=self.p.wait()
        self.p.stdout.close()
        return result


class Control:
    restart = 'start_editor_bot.bat'
    def __init__(self,root,data,source,api,info):
        self.root,self.data,self.source=root,data,source
        self.api,self.info=api,info
        self.owner=info['owner']
        self.engine=self.slot=self.challenge=None
        self.drain_target=None
        self.recovering=False
        self.recovery_summary=''

    def send(self,text):
        self.api.send(self.owner,text)

    def close(self):
        if self.engine:
            old,self.engine=self.engine,None
            result=old.close()
            check(result in (None,0),'Worker exited unexpectedly. Version change stopped.')

    def wait_idle(self,version):
        # Remain the single poller. Forward ordinary updates to the existing
        # worker until it confirms idle; never skip or acknowledge a new edit
        # just because a version change is pending.
        self.drain_target=version
        try:
            if self.engine.idle():
                return
            announce('Waiting for current edits and queued jobs to finish before switching.',flush=True)
            self.send('Version change to '+version+' prepared. Waiting for current and queued edits. '
                      'You can still use /status and /cancel on your active editor. '
                      'New edit requests will use the current version and may delay switching.')
            while True:
                for update in self.poll_updates():
                    self.dispatch(update)
                if self.engine.idle():
                    return
        except WorkerUnavailable:
            # Never keep a dead/invalid pipe as the saved active worker.
            # Normal close still drains accepted jobs before any replacement.
            self.close()
            raise
        finally:
            self.drain_target=None

    def activate(self,slot,version,*,record,responsive=True):
        # Bind the original checked record, not a fresh digest computed from
        # files after the (possibly long) wait for the editing queue. A changed
        # but self-consistent manifest is still not the selected release.
        expected=tuple(record)
        def verified_slot():
            try:
                check(len(expected)==3 and expected[0]==version and expected[1]==slot.name,
                      'Selected installation record mismatch')
                current=local(self.root,expected)
                check(current.samefile(slot),'Selected installation directory changed')
                return current
            except (Failure,OSError,ValueError,TypeError,KeyError,AttributeError):
                raise Failure('Candidate source verification failed before launch. Selection unchanged.') from None
        if self.engine and slot==self.slot:
            verified_slot()
            # Mode-only changes to the current slot still need a live worker
            # acknowledgement. A busy reply is valid: no replacement or drain
            # is required. A truthy Engine object can outlive its child process.
            try:
                self.engine.idle()
            except WorkerUnavailable:
                self.close()  # clear/reap before restoring the saved selection
                raise
            return
        if self.engine:
            if responsive:
                self.wait_idle(version)
            # Recheck after the last idle acknowledgement, before closing a
            # working editor. Do not stop it for a now-invalid candidate.
            slot=verified_slot()
            # No further normal updates go to this worker after its private
            # idle response, so normal EOF drain cannot race queued admissions.
            self.close()
        # Close may wait for process termination. Check again at the actual
        # launch boundary. Keep the existing post-start recheck as well.
        slot=verified_slot()
        self.engine=Engine(slot,self.data,self.api.token,self.owner)
        self.slot=slot

    def switch(self,action,version=None):
        path=self.root/'selection.json'
        marker=safe(self.data/'editor-schema.txt')
        check(not marker.exists() or marker.read_text().strip()=='1','Incompatible user data schema.')
        try:
            return manage(action,version,self.source,self.root,self.data,self.activate)
        except (Failure,OSError,ValueError,TypeError,KeyError):
            if not path.exists():
                raise
            # A candidate may have failed to start, or the atomic state write failed.
            state=json.loads(safe(path).read_text())
            validate_selection(state)
            check(state['data']==str(self.data) and state['schema']==1,'Storage mismatch.')
            active=state['active']
            if active and (not self.engine or self.slot.name!=state['installed'][active][1]):
                slot=local(self.root,state['installed'][active])
                with phase(7,active,'Local fallback to saved editor'):
                    self.activate(slot,active,record=tuple(state['installed'][active]),responsive=False)
            if action=='run' and self.engine:
                announce('Update unavailable. Running the verified saved selection.')
                return state
            raise

    def enter_pinned_recovery(self):
        """Owner controls only when the saved pin cannot run, not an activation."""
        # Fixed source pilots do not manage release choices or recovery pins.
        if type(self) is not Control or self.engine is not None:
            return False
        try:
            state=json.loads(safe(self.root/'selection.json').read_text(encoding='utf8'))
            validate_selection(state)
            marker=safe(self.data/'editor-schema.txt')
            check(state['data']==str(self.data) and state['schema']==1 and
                  (not marker.exists() or marker.read_text().strip()=='1'),'Incompatible saved data.')
            pin=state['selected'];previous=state['previous']
            check(pin!='auto' and previous and previous!=pin,'No distinct saved rollback build.')
            check(type(self.owner) is int and self.owner>0 and self.info.get('owner')==self.owner and
                  type(self.api.bot) is int and self.info.get('bot')==self.api.bot,'Invalid paired owner or bot.')
            config=safe(safe(self.data/'.editor_cache')/'config.json')
            cfg=json.loads(config.read_text(encoding='utf8'))
            check(type(cfg.get('owner')) is int and type(cfg.get('owner_chat')) is int and
                  cfg['owner']==cfg['owner_chat']==self.owner,'Paired editor owner differs.')
            # Reuse the normal verified, disposable health check; never start
            # the previous worker or mutate selection while entering recovery.
            record=state['installed'][previous]
            slot=local(self.root,record)
            with phase(6,previous,'Check saved rollback build for recovery controls'):
                health(slot)
                local(self.root,record)
            me=self.api.call('getMe',request_timeout=10)
            check(type(me.get('id')) is int and me['id']==self.api.bot,'Cannot verify paired Telegram bot.')
        except (Failure,OSError,ValueError,TypeError,KeyError,AttributeError):
            return False
        self.recovering=True
        self.challenge=None
        self.recovery_summary='Saved pin '+pin+' unavailable; verified rollback candidate '+previous
        publish(state='recovering',summary=self.recovery_summary,net=True)
        announce('No editing worker. '+self.recovery_summary+'. Use Telegram /versions for owner recovery controls.')
        self.send('No editing worker is running. Your saved pin '+pin+' could not start; it is unchanged. '+
                  'The previous build '+previous+' passed its local checks but has not started. '+
                  'Send /versions for confirmed /rollback, /pin or /latest choices. Saved jobs stay queued. '+
                  'New edit requests are not accepted until an editor starts; resend them afterwards.')
        return True

    def describe(self,state):
        if self.recovering and self.engine is None:
            return ('No editing worker running | saved pin '+state['selected']+
                    ' | previous '+(state['previous'] or 'none'))
        return ('Active '+state['active']+' | mode '+state['selected']+
                ' | previous '+(state['previous'] or 'none'))

    def owner_recovery_update(self,update):
        """Identify the paired owner's private message or callback, including media."""
        msg=update.get('message') or {}
        callback=update.get('callback_query') or {}
        if msg:
            sender=msg.get('from') or {};chat=msg.get('chat') or {}
        elif callback:
            sender=callback.get('from') or {};chat=(callback.get('message') or {}).get('chat') or {}
        else:
            return False
        uid=sender.get('id');cid=chat.get('id')
        return (type(uid) is int and type(cid) is int and uid==cid==self.owner and
                sender.get('is_bot') is False and chat.get('type')=='private')

    def recovery_notice(self,msg):
        """Confirm owner notice before consuming an update with no editor to admit it."""
        text=(msg.get('text') or '').strip().lower()
        if private_sender(msg)==self.owner and text in ('/status','/help','/diagnostics'):
            notice='No editing worker is running. Saved jobs stay queued. Send /versions to select a verified version.'
        else:
            notice=('No editing worker is running. Your request was not accepted or queued. '
                    'Saved jobs stay queued; please resend this request and any attachments after activating a version with /versions.')
        try:
            result=self.api.call('sendMessage',request_timeout=10,chat_id=self.owner,text=notice)
            chat=result.get('chat') or {}
            message=result.get('message_id')
            if (type(chat.get('id')) is int and chat['id']==self.owner and chat.get('type')=='private' and
                    type(message) is int and 0<message<2**63):
                return True
        except Failure as err:
            if not str(err).startswith('Telegram unavailable'):
                raise
        except (OSError,TypeError,ValueError,AttributeError):
            pass
        announce('Recovery notice not confirmed. The Telegram update remains unacknowledged; retrying.')
        time.sleep(3)
        return False

    def normalize_owner_command(self,msg):
        """Accept Telegram's addressed commands only for our verified bot."""
        if private_sender(msg)!=self.owner or not msg.get('text'):
            return None
        parts=msg['text'].split()
        if not parts:
            return None
        command,separator,name=parts[0].lower().partition('@')
        if not re.fullmatch(r'/[a-z0-9_]{1,32}',command):
            self.send('Invalid command. Send /help for valid commands.')
            return None
        if separator:
            if not re.fullmatch(r'[a-z0-9_]{5,32}',name):
                self.send('Invalid bot name in command. Send '+command+' without @.')
                return None
            if not getattr(self,'username',None):
                try:
                    me=self.api.call('getMe')
                    check(me.get('id')==self.api.bot and
                          re.fullmatch(r'[A-Za-z0-9_]{5,32}',me.get('username') or ''),
                          'Unable to verify addressed bot identity.')
                    self.username=me['username'].lower()
                except (Failure,OSError,TypeError,KeyError,AttributeError):
                    self.send('Bot identity unavailable. Send '+command+' without @.')
                    return None
            if self.username!=name:
                self.send('That command names a different bot. Send '+command+' here without @.')
                return None
        return ' '.join([command,*parts[1:]])

    def controls(self,msg):
        if private_sender(msg)!=self.owner:
            return
        text=msg['text']
        if text in ('/versions','/version'):
            self.challenge=None
            try:
                state,remote=manage('status',None,self.source,self.root,self.data)
                installed=sorted(state['installed'],key=number,reverse=True)
                versions=sorted(set(remote)|set(installed),key=number,reverse=True)
                summary=self.describe(state)
            except (Failure,OSError,TypeError,ValueError,KeyError,AttributeError):
                self.send('Version information unavailable. Current edits remain active. '
                          'Check the launcher storage and status, then retry /versions.')
                return
            code=secrets.token_hex(4)
            self.challenge=(code,time.monotonic()+300)
            # Keep actionable commands above potentially long release lists
            # (Telegram messages are truncated to 4000 characters).
            self.send(summary+'\nUse one command within five minutes. Replace VERSION with an exact name.'+
                      '\n/pin VERSION '+code+'\n/rollback '+code+'\n/latest '+code+
                      '\nInstalled: '+(', '.join(installed[:30]) or 'none')+
                      (f' (latest 30 of {len(installed)})' if len(installed)>30 else '')+
                      '\nCandidates checked on selection: '+(', '.join(versions[:30]) or 'none')+
                      (f' (latest 30 of {len(versions)}; any exact published version may be requested)'
                       if len(versions)>30 else '')+
                      ('' if remote else '\nNo remote versions listed; use verified local builds.'))
            return
        parts=text.split(' ')
        action={'/pin':'pin','/rollback':'rollback','/latest':'auto'}.get(parts[0])
        if (not action or len(parts)!=(3 if action=='pin' else 2) or
                not self.challenge or self.challenge[1]<time.monotonic() or
                parts[-1]!=self.challenge[0] or
                (action=='pin' and not VERSION.fullmatch(parts[1]))):
            self.send('Invalid or expired request. Send /versions for a new code.')
            return
        self.challenge=None
        if self.recovering and not self.engine:
            self.send('Checking this recovery request. Saved jobs remain pending until a verified editor starts.')
            publish(state='recovering',summary='Checking confirmed version; no editing worker yet')
        else:
            self.send('Checking this request. Any queued edits will finish before switching.')
            publish(state='updating')
        try:
            result=self.switch(action,parts[1] if action=='pin' else None)
            check(self.engine is not None,'No editor worker started.')
        except (Failure,OSError,ValueError,TypeError,KeyError) as err:
            if not self.engine:
                if self.recovering:
                    publish(state='recovering',summary=self.recovery_summary)
                    self.send('Change failed. No editing worker started; the saved selection is unchanged. '
                              'Send /versions for a new code, or /stopbot to stop recovery controls.')
                    return
                self.send('Activation failed. Check the launcher diagnostics before restarting.')
                raise
            was_recovering=self.recovering
            self.recovering=False
            if was_recovering:
                publish(state='running',summary='Verified saved editor restored; send /versions')
            else:
                publish(state='running')
            # Announce only stable reason text; exception details may contain
            # local paths, private credentials or untrusted service responses.
            known=('No previous verified build','Update check failed. Selection unchanged.',
                   'Pinned version unavailable. Selection unchanged.',
                   'Worker queue could not be verified. No version switch performed.',
                   'Editor worker unavailable during queue inspection.',
                   'Worker exited unexpectedly. Version change stopped.',
                   'Candidate source verification failed before launch. Selection unchanged.')
            reason=str(err) if isinstance(err,Failure) and str(err) in known else (
                file_issue(err) if isinstance(err,OSError) else 'Check the launcher status for the failed stage.')
            self.send('Change failed. The saved version remains active. '+reason+' Send /versions to try again.'+
                      (' New Windows installs need 9.30-dev or newer.' if os.name=='nt' else ''))
            return
        self.recovering=False
        publish(state='running',summary=self.describe(result))
        self.send('Verified. '+self.describe(result))

    def dispatch(self,update):
        uid=update['update_id']
        if type(uid) is not int or uid<self.info['offset']:
            return

        def advance():
            updated=dict(self.info,offset=uid+1)
            save(safe(self.root/'telegram.json'),updated)
            self.info['offset']=uid+1

        msg=update.get('message') or {}
        text=msg.get('text') or msg.get('caption') or ''
        # All process/version controls belong to the supervisor. Never forward
        # addressed, malformed, non-owner or media-caption variants to an engine.
        version_command=bool(re.match(r'^/(versions?|pin|rollback|latest|stopbot)(?:\s|@|$)',text.strip(),re.I|re.ASCII))
        if self.recovering and not self.engine and not (version_command and private_sender(msg)==self.owner and msg.get('text')):
            # Media captions and forwarded commands cannot activate versions.
            # No engine exists to admit owner updates. A confirmed explicit
            # notice is required before acknowledging any such update; never
            # claim a job was queued or accept an unverified upload.
            if self.owner_recovery_update(update) and not self.recovery_notice(msg):
                return 'retry'  # do not advance or consume a later update in this batch
            advance()
            return
        if version_command:
            advance()
            command=self.normalize_owner_command(msg)
            if command is None:
                return
            if self.drain_target is not None:
                self.send('Version change to '+self.drain_target+' is already pending. '
                          'Send /status to check current work or /cancel to request cancellation. '
                          'Retry version or stop controls after the switch reports its result.')
                return
            if command.split()[0]=='/stopbot':
                if command!='/stopbot':
                    self.send('Use /stopbot without arguments to finish current and queued edits, then stop.')
                    return
                self.send('Stopping recovery controls. Saved jobs remain queued.' if self.recovering and not self.engine else
                          'Stopping after active and queued edits finish.')
                return 'stop'
            self.controls(dict(msg,text=command))
            return
        # No addressed ordinary command may bypass verified username routing
        # into old workers that blindly strip @suffix. Preserve original media
        # and brief handling for messages without an addressed command token.
        if re.match(r'^/[^\s@]+@',text.strip()):
            if not msg.get('text'):
                sender=msg.get('from') or {};chat=msg.get('chat') or {}
                if (sender.get('id')==self.owner and sender.get('is_bot') is False and
                        chat.get('id')==self.owner and chat.get('type')=='private'):
                    self.send('Addressed commands must be separate text messages. Resend the upload or album with an edit caption.')
                advance()
                return
            command=self.normalize_owner_command(msg)
            if command is None:
                advance()
                return
            # Normalize only verified plain owner text; keep the original
            # update ID for durable job admission and all other fields intact.
            update=dict(update,message=dict(msg,text=command))
        if msg or update.get('callback_query'):
            self.engine.exchange({'updates':[update]})
        advance()

    def poll_updates(self):
        try:
            updates=self.api.poll(self.info['offset'])
            publish(net=True)
        except Failure as err:
            if not str(err).startswith('Telegram unavailable'):
                raise
            publish(net=False)
            time.sleep(5)
            updates=[]
        if not updates and self.engine:
            self.engine.exchange({'updates':[]})
        return updates

    def run(self):
        try:
            if os.environ.get('EDITOR_LAUNCHER_VERSION')==LAUNCHER:
                self.send(f'EditorAI launcher {LAUNCHER} · running in the background. Closing its status window '
                          'does not stop it. Checking updates and starting the editor…')
            try:
                state=self.switch('run')
            except (Failure,OSError,ValueError,TypeError,KeyError):
                if not self.enter_pinned_recovery():
                    raise
            else:
                publish(state='running',summary=self.describe(state))
                self.send(self.describe(state)+'\nOwner controls: /versions · /diagnostics · /stopbot · /help (also works if the menu is outdated)')
            while True:
                for update in self.poll_updates():
                    result=self.dispatch(update)
                    if result=='retry':
                        break
                    if result=='stop':
                        recovering=self.recovering and not self.engine
                        if not recovering:publish(state='stopping')
                        self.close()
                        self.send(('EditorAI recovery controls stopped. Saved jobs remain queued. ' if recovering else 'EditorAI stopped. ')+
                                  f'Double-click {self.restart} to start it again.')
                        return 0
        finally:
            self.close()


def serve(root,data,source,control=Control):
    path=safe(root/'telegram.json')
    check(path.is_file(),'First use: double-click setup_editor_bot.bat once to configure Telegram.')
    info=json.loads(path.read_text())
    check(info['data']==str(data) and type(info['owner']) is int and info['owner']>0 and
          type(info['offset']) is int,'Invalid binding. Check EDITOR_DATA and run setup.')
    token=(protect(bytes.fromhex(info['protected']),True).decode() if os.name=='nt'
           else os.getenv('TELEGRAM_BOT_TOKEN',''))
    api=Telegram(token)
    check(info['bot']==api.bot,'Bot identity changed. Run setup.')
    return control(root,data,source,api,info).run()


def request_admin(parameters):
    """Use the Windows consent dialog with the same interpreter, without a shell."""
    import ctypes
    from ctypes import wintypes
    launch=ctypes.WinDLL('shell32',use_last_error=True).ShellExecuteW
    launch.argtypes=[wintypes.HWND,wintypes.LPCWSTR,wintypes.LPCWSTR,
                     wintypes.LPCWSTR,wintypes.LPCWSTR,ctypes.c_int]
    launch.restype=ctypes.c_ssize_t
    return launch(None,'runas',sys.executable,subprocess.list2cmdline(parameters),
                  str(Path(__file__).resolve().parent),1)>32


def is_admin():
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def launch_background():
    """Only the short-lived consent parent is attached to a console."""
    if not NO_CONSOLE:
        return main([])
    subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--background'],
                     cwd=Path(__file__).resolve().parent, creationflags=NO_CONSOLE,
                     close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
    return 0


def background():
    if not WINDOWS or not is_admin():
        return 1
    os.environ['EDITOR_LAUNCHER_VERSION']=LAUNCHER
    recent=[]
    result=1
    global _display, _status
    try:
        profile=Path(os.getenv('LOCALAPPDATA') or Path.home()).resolve()
        root=safe(profile/'EditorAI-versions')
        # Only the actual launcher-lock owner may publish the shared status.
        # A concurrent consent/spawn can arrive after the viewer's preflight.
        # A losing process must not replace the live owner's status or open
        # an error dialog for an otherwise healthy editor.
        with locked(root):
            feed=StatusFeed(root/STATUS)
            def record(line):
                recent.append(line.strip())
                del recent[:-6]
                feed.record(line)
            _display, _status = record, feed
            try:
                feed.start()
                def invoke():
                    checked_root,data=_launch_paths(profile)
                    check(checked_root==root,'Launcher installation directory changed.')
                    return _main_locked('run',None,root,data)
                try:
                    result=_main_result(invoke)
                except Exception as exc:
                    record('Launcher stopped: '+type(exc).__name__)
                    result=1
            finally:
                _display=_status=None
                feed.close('failed' if result else 'stopped')
    except LauncherBusy:
        return 0  # There is another real lock owner; the viewer can follow it.
    except Failure as exc:
        recent.append(str(exc));result=1
    except OSError as exc:
        recent.append(file_issue(exc));result=1
    except Exception as exc:
        recent.append('Launcher stopped: '+type(exc).__name__);result=1
    if result:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,'\n'.join(recent)[-1600:] or 'Launch failed.',
                                          'EditorAI '+LAUNCHER,0x10)
    return result


def startup(argv):
    """Elevate Windows bot launches once, before taking the installation lock."""
    child=len(argv)==3 and argv[0]=='--admin-launch'
    if not WINDOWS or (not child and argv not in ([],['run'])):
        return main(argv)
    profile=Path(os.environ.get('LOCALAPPDATA') or Path.home()).resolve()
    data=Path(os.environ.get('EDITOR_DATA') or profile/'EditorAI').resolve()
    try:
        if child:
            if not is_admin() or profile!=Path(argv[1]) or data!=Path(argv[2]):
                announce('Elevation requires the same Windows account and EditorAI data folder.')
                return 1
            return launch_background()
        # This console only views the hidden supervisor. Reopening it never needs elevation.
        if is_admin():
            result=show_or_start(profile,lambda: launch_background()==0)
            return 1 if result is None else result
        def consent():
            announce('Approve the Windows administrator prompt for EditorAI.',flush=True)
            return request_admin(['-I','-B',str(Path(__file__).resolve()),'--admin-launch',str(profile),str(data)])
        result=show_or_start(profile,consent)
        if result is not None:
            return result
    except OSError:
        pass
    announce('Administrator request cancelled or unavailable. EditorAI did not start.')
    return 1


if __name__=='__main__':
    if sys.argv[1:]==['--background']:
        sys.exit(background())
    # Pairing needs synchronous prompts. Both normal and elevated runs guard output.
    guard = contextlib.nullcontext() if sys.argv[1:]==['setup'] else console_guard()
    with guard:
        result=startup(sys.argv[1:])
    if WINDOWS and result and sys.argv[1:2]==['--admin-launch']:
        announce('EditorAI stopped. This window stays open for two minutes.',flush=True)
        time.sleep(120)
    sys.exit(result)
