"""Install and verify external Windows programs for EditorAI.

Python packages and model weights are provisioned by the managed launcher.
This tool does not read Telegram configuration or invoke the launcher.
"""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys

# Exact WinGet community source IDs; never accept package names from Telegram.
PROGRAMS = (
    ('Git', 'Git.Git', 'git', ('--version',)),
    ('GitHub CLI', 'GitHub.cli', 'gh', ('--version',)),
    ('FFmpeg', 'Gyan.FFmpeg', 'ffmpeg', ('-version',)),
    ('ffprobe', None, 'ffprobe', ('-version',)),
    ('Deno', 'DenoLand.Deno', 'deno', ('--version',)),
    ('Ollama', 'Ollama.Ollama', 'ollama', ('--version',)),
)


def recover_installed_ffmpeg(environ):
    """Reuse the extracted launcher's exact fallback, never a cache-sourced module."""
    if all(shutil.which(tool,path=environ.get('PATH','')) for tool in ('ffmpeg','ffprobe')):
        return 'configured'
    source=Path(__file__).resolve().with_name('updater.py')
    try:
        if source.is_symlink() or source.is_junction() or not source.is_file():
            return 'unavailable'
        # Same trusted extracted source that the BAT invokes; explicit path
        # works with -I and doesn't import a same-named module from elsewhere.
        return runpy.run_path(str(source))['recover_ffmpeg_path'](environ)
    except (OSError,ValueError,TypeError,KeyError):
        return 'unavailable'


def refresh_path(environ=os.environ):
    """Refresh PATH after WinGet installs without writing any persistent settings."""
    if os.name == 'nt':
        import winreg
        paths = []
        for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'),
                          (winreg.HKEY_CURRENT_USER, 'Environment')):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    paths.append(winreg.QueryValueEx(handle, 'Path')[0])
            except OSError:
                pass
        links = os.path.join(environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Links')
        ollama = os.path.join(environ.get('LOCALAPPDATA', ''), 'Programs', 'Ollama')
        environ['PATH'] = os.pathsep.join([environ.get('PATH', ''), links, ollama] + paths)
        environ['PATH'] = os.path.expandvars(environ['PATH'])
        recover_installed_ffmpeg(environ)


def executable_works(executable, args, run=subprocess.run, which=shutil.which):
    path = which(executable)
    if not path:
        return False
    try:
        result = run([path, *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     timeout=30, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def install_programs(install=False, run=subprocess.run, which=shutil.which, refresh=refresh_path, out=print):
    """Return False if any required executable is missing after the attempt."""
    refresh()
    if sys.version_info[:2] != (3, 12) or struct.calcsize('P') != 8:
        out('Python 3.12, 64-bit is required.')
        return False
    if install and not which('winget'):
        out('Windows Package Manager (winget) is missing. Install or repair App Installer first.')
        return False
    for label, package, executable, args in PROGRAMS:
        if executable_works(executable, args, run, which):
            out(label + ': available')
            continue
        if not install or package is None:
            out(label + ': missing or not working')
            continue
        out('Installing ' + label + ' with WinGet...')
        try:
            result = run([which('winget'), 'install', '--id', package, '--exact', '--source', 'winget',
                          '--silent', '--disable-interactivity', '--accept-package-agreements',
                          '--accept-source-agreements'], timeout=1800, check=False)
            if result.returncode:
                out(label + ': installer exited with code ' + str(result.returncode))
        except (OSError, subprocess.TimeoutExpired):
            out(label + ': installer failed or timed out')
        refresh()
    missing = [label for label, _, exe, args in PROGRAMS if not executable_works(exe, args, run, which)]
    if missing:
        out('Still unavailable: ' + ', '.join(missing) + '. Check WinGet output and rerun.')
        return False
    out('External programs are available. Python libraries and local models are installed separately by the launcher.')
    out('A detected GPU driver does not prove CUDA or Ollama inference is working.')
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true', help='Install missing programs using WinGet')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('This prerequisite installer requires Windows.')
    return 0 if install_programs(install=args.install) else 1


if __name__ == '__main__':
    sys.exit(main())
