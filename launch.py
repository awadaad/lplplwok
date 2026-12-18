import getpass
import os
from pathlib import Path
import sys
from studio.runtime import diagnose


def main():
    data = Path(os.getenv('EDITOR_DATA') or Path(os.getenv('LOCALAPPDATA') or Path.home())/'EditorAI')
    data.mkdir(parents=True,exist_ok=True)
    os.environ['EDITOR_DATA'] = str(data.resolve())
    token = os.environ.pop('TELEGRAM_BOT_TOKEN','').strip()
    diagnose(data)
    if '--doctor' in sys.argv:
        return 0
    import editor_ai
    if not token:
        token = getpass.getpass('Telegram token (hidden, session only): ').strip()
    if not token:
        return 1
    while True:
        status = editor_ai.Bot(token).run()
        if status != 3:
            return status or 0


if __name__ == '__main__':
    sys.exit(main())
