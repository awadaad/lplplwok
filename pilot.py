"""Run a trusted extracted development snapshot in a foreground supervisor."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path.insert(0, str(HERE))

import updater as u
from publish_review import FILES


class Snapshot:
    label = 'Read extracted development snapshot'

    def __init__(self, folder):
        self.payload = {}
        for name in sorted(FILES | {'SHA256SUMS'}):
            path = folder
            for part in u.filename(name).split('/'):
                path = u.safe(path / part)
            self.payload[name] = path.read_bytes()
        self.digest = hashlib.sha256(self.payload['SHA256SUMS']).hexdigest()
        self.key = self.digest[:40]
        self.version = json.loads(self.payload['compatibility.json'])['version']
        u.verify(self.payload, self.version, self.key)

    def files(self, key):
        u.check(key == self.key, 'Unexpected snapshot')
        return self.payload

    def install(self, root):
        # Same slot depth as published engines so the bridge shares engine-guard.
        marker = u.safe(root / ('pilot-' + self.key + '.json'))
        expected = [self.version, self.key, self.digest]
        if marker.exists():
            u.check(json.loads(marker.read_text()) == expected, 'Unexpected pilot record')
            return u.local(root, expected)
        selection = u.safe(root / 'selection.json')
        installed = {}
        if selection.exists():
            state = json.loads(selection.read_text(encoding='utf8'))
            u.validate_selection(state)
            installed = state['installed']
        record = u.prepare(root, self, self.version, self.key, installed)
        u.check(record == expected, 'Snapshot changed during installation')
        u.save(marker, record)
        return u.local(root, record)


class PilotControl(u.Control):
    restart = 'start_v10.bat'

    def switch(self, action, version=None):
        u.check(action == 'run', 'Pilot version changes are disabled.')
        marker=u.safe(self.root/('pilot-'+self.source.name+'.json'))
        record=json.loads(marker.read_text(encoding='utf-8'))
        u.check(isinstance(record,list) and len(record)==3 and record[1]==self.source.name,
                'Unexpected pilot activation record.')
        self.activate(self.source,record[0],record=tuple(record))
        return self.source.name[:12]

    def describe(self, state):
        return 'EditorAI v10 pilot · local snapshot ' + state

    def controls(self, msg):
        if u.private_sender(msg) == self.owner:
            self.send(self.describe(self.source.name[:12]) +
                      '\nTo change builds, send /stopbot and start the desired launcher.')


def run(home, folder, data, check_only=False):
    u.check(sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8,
            'Use 64-bit Python 3.12.')
    root = u.safe(home / 'EditorAI-versions')
    u.check(not data.is_relative_to(root) and not root.is_relative_to(data),
            'Keep data and versions separate.')
    with u.locked(root):
        with u.locked(u.safe(root / 'engine-guard')):
            u.require_windows_media_tools()
            schema = u.safe(data / 'editor-schema.txt')
            u.check(not schema.exists() or schema.read_text().strip() == '1', 'Unsupported data schema')
            snapshot = Snapshot(folder)
            slot = snapshot.install(root)
            if check_only:
                u.health(slot)
                with u.phase(7, snapshot.version, 'Render two synthetic cuts and verify audio and frames'):
                    u.execute([str(u.python(slot)), '-B', 'benchmark.py'], slot/'app', 1800,
                              stage='Offline render check')
                return 0
            if not u.safe(root / 'telegram.json').exists():
                u.setup(root, data, pilot=True)
        u.announce('Running v10 pilot. Keep this window open. Send /stopbot before closing.')
        return u.serve(root, data, slot, control=PilotControl)


if __name__ == '__main__':
    try:
        u.check(sys.argv[1:] in ([], ['--check']), 'Only --check is supported.')
        home = Path(os.getenv('LOCALAPPDATA') or Path.home()).resolve()
        data = Path(os.getenv('EDITOR_DATA') or home / 'EditorAI').resolve()
        sys.exit(run(home, HERE, data, bool(sys.argv[1:])))
    except u.Failure as err:
        print(err)
    except OSError as err:
        print(u.file_issue(err))
    except (ValueError, KeyError, TypeError, IndexError, EOFError):
        print('Invalid snapshot or local configuration. Check the extracted files and pairing.')
    sys.exit(1)
