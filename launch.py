import os
from pathlib import Path
import sys
from studio.runtime import diagnose


def main():
    data = Path(os.getenv('EDITOR_DATA') or Path(os.getenv('LOCALAPPDATA') or Path.home())/'EditorAI')
    data.mkdir(parents=True,exist_ok=True)
    os.environ['EDITOR_DATA'] = str(data.resolve())
    if sys.argv[1:]==['--doctor']:
        diagnose(data)
        return 0
    print('Use start_editor_bot.bat for the single managed Telegram session.')
    return 1


if __name__ == '__main__':
    sys.exit(main())
