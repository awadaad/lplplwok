# Installing and switching EditorAI builds

## One-time Windows setup

1. Close old launchers and wait for edits to finish. Extract 9.29 into a fresh user-writable folder and keep it. An older launcher cannot update itself to this supervisor. Keep your original EDITOR_DATA setting, Windows account and version store. The existing active version, previous version, installed builds and any earlier local pin carry over. Use /latest with a fresh code in Telegram to release a pin.
2. Install Python 3.12 with the Windows py launcher, Git for Windows, GitHub CLI and FFmpeg including ffprobe. Use Ollama and Deno for AI and discovery. Keep your existing GitHub sign-in. For first access run `gh auth login --hostname github.com --web --git-protocol https` with private repository read access.
3. In Command Prompt in the extracted folder run `start_editor_bot.bat setup`. Use a replacement bot token from BotFather if the original was ever exposed. Enter it at the hidden prompt. Setup verifies the bot and stores the token protected by Windows DPAPI for this Windows user. It can also import an existing process token. Never put secrets in a batch file. Non-Windows test hosts require TELEGRAM_BOT_TOKEN supplied by a trusted environment on every run.
4. Setup keeps an existing paired private owner. For an unpaired installation it prints a five-minute /start command. Send that command privately to your bot. Protect that code. Run setup again only for configuration changes such as token rotation. Never share telegram.json or the editor configuration.

## Ordinary launch

Double-click start_editor_bot.bat. No prompts, menu or pause. With no pin, the supervisor checks the latest compatible verified release and starts the editor. It tries up to five newer candidates. A pinned restart uses the installed copy. GitHub outages and failed upgrades leave the verified saved selection available. A first installation needs network access. Telegram requires connectivity for messaging. A second launcher or setup is blocked while the first runs. Stop old copies on other computers and disable conflicting webhooks separately.

Local commands are limited to setup, run and the read-only status and doctor diagnostics. Run diagnostics with the bot closed. The separate editing CLI still handles local media. Only this launcher manages bot sessions.

## Owner commands in a private Telegram chat

Send `/versions` or `/version` to see the running build, mode, previous activation, installed versions and candidates. The response includes a single-use code and command templates. Substitute the current code for CODE below. Request a fresh code after every change or after five minutes.

| Command | Effect |
|---|---|
| `/pin 9.28-dev CODE` | Select that exact version after verification and keep it across launches. Substitute another listed version as needed. |
| `/rollback CODE` | Check and pin the previous local installation. |
| `/latest CODE` | Follow the latest compatible build now and on later launches. |

Only direct text from the paired private owner can request these changes. Edit permissions do not grant version access. The supervisor handles the same commands with older engines, including 9.27 and 9.28. It accepts no custom sources, file-based updates or callback buttons for releases. Wait for the verified activation message. A request can pause message processing while downloading, checking and waiting for running edits, queued jobs and pending media albums to finish. Telegram buffers new messages during that time. A stalled job can delay switching indefinitely. Process restart and shutdown commands are disabled in managed sessions.

## Storage and recovery

The stable launcher stays in the extracted folder. Each commit has separate app and runtime directories under %LOCALAPPDATA%\EditorAI-versions. The launcher holds a single-user lock during setup and bot operation. It atomically replaces selection.json after verification. After interruption, close previous installers and retry from this launcher. Once the incoming package passes verification, the launcher checks its exact commit directory against all saved installations. It moves only an unregistered directory to a unique unfinished-*/<commit> folder in the version store. It never uses the old runtime for installation. Only a fresh health-checked copy becomes active. If Windows blocks the move, close processes using that directory, check write access and retry. A failed cleanup may leave files for the next retry. A failed switch preserves the saved selection. Use the Telegram rollback command for a verified previous copy.

Keep enough space for both the preserved and new runtime. No automatic backup pruning occurs. Do not delete selection.json, rename managed installations or run anything in preserved directories. If the selection file is damaged, restore a trusted backup of that file and its matching versions before retrying.

## Setup failures

- A list of remote versions confirms the release lookup worked. Only sign in again if the lookup reports a sign-in issue. For other access errors check gh auth status locally, account access to this private repository and Git for Windows.
- Python environment creation needs Python 3.12 with venv and write access. For PyTorch CUDA installation verify 64-bit Python, space on the installation and temporary drives and access to download.pytorch.org. For editor dependency installation check PyPI connectivity and available wheels. Each package stage can take up to an hour.
- For dependency consistency failures retry a fresh install and report repeated conflicts. For startup failures check ffmpeg -version and ffprobe -version in a new terminal. For a failed editor self-test keep the previous working build and report the version and stage. Doctor checks an already selected build.
- Share only the launcher stage, version and exit code. Keep tokens, authentication output, raw package logs and personal paths private.

Data stays under %LOCALAPPDATA%\EditorAI or your original absolute EDITOR_DATA. Use the same path for all launches. Switching code does not restore data or migrate schemas. The launcher accepts schema 1 and assumes unmarked legacy data is schema 1. A conflicting editor-schema.txt blocks startup. Use separate Windows profiles for independent users.

## Trust boundary

Updates trust private repository maintainers, GitHub authentication, local tools and package indexes. The launcher fixes the repository identity, resolves builds/*-dev to a commit and reads regular Git blobs by ID. It checks paths, full SHA256SUMS coverage, engine and declared compatibility, remembers installed commit IDs and checks cached source on launch. Only the exact original 9.26-dev snapshot is accepted without compatibility.json. A changed installed ref cannot replace its saved copy. Runtime packages and local state are outside the source manifest. Checksums do not authenticate authors. No publisher signature or sandbox is provided. Keep repository write access restricted. A future incompatible bootstrap requires a separate reviewed launcher download.
