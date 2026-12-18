# Installing and switching EditorAI builds

Extract 9.28 once in a new folder and launch start_editor_bot.bat there. The 9.27 launcher never replaces its own updater.py. Selecting a newer engine through an older launcher leaves that launcher unchanged. Existing GitHub login and data paths still work. Do not copy it over your existing installation. Close any old bot before starting this one. Back up your editor data separately. Never use a launcher containing a token.

## Windows setup

1. Install Python 3.12 with the Windows py launcher, Git for Windows, GitHub CLI and FFmpeg including ffprobe. Check `py -3.12 -V`, `git --version`, `gh --version`, `ffmpeg -version` and `ffprobe -version` in a fresh terminal. See MODEL_REGISTRY.md for Ollama. Install Deno for online discovery.
2. Run `gh auth login --hostname github.com --web --git-protocol https` once with an account that can read the private repository. Use browser login. No credentials go in scripts or Git URLs.
3. Double-click start_editor_bot.bat. Press Enter to install and launch the latest compatible version. Allow disk space and time for a separate Python environment, including CUDA packages, per version. Enter your replacement Telegram token at the hidden prompt. Pair from Telegram as described in README.md.

The menu shows available versions, current selection and previous activation. A follows latest, P asks for an exact version, R rolls back and pins, Q exits. Selection commands install and save, then exit. Reopen and press Enter to launch. From the launcher folder in Command Prompt you can also use

    start_editor_bot.bat status
    start_editor_bot.bat run
    start_editor_bot.bat pin 9.26-dev
    start_editor_bot.bat rollback
    start_editor_bot.bat auto
    start_editor_bot.bat doctor

Only run starts Telegram. Doctor checks the active installation with temporary data. Auto checks on launch, tries up to five newer builds in descending numeric order and keeps the current verified copy if none passes. A pinned run and rollback need no GitHub connection. Offline startup requires a previously installed copy. Online features still require their own connections. For an unmanaged installation without GitHub use the manual environment in RELEASE.md and run python launch.py with the desired EDITOR_DATA.

## Storage and recovery

The stable launcher stays in the extracted folder. Each commit has separate app and runtime directories under %LOCALAPPDATA%\EditorAI-versions. The launcher holds a single-user lock during setup and bot operation. It atomically replaces selection.json after verification. After interruption, close previous installers and retry from this launcher. Once the incoming package passes verification, the launcher checks its exact commit directory against all saved installations. It moves only an unregistered directory to a unique unfinished-*/<commit> folder in the version store. It never uses the old runtime for installation. Only a fresh health-checked copy becomes active. If Windows blocks the move, close processes using that directory, check write access and retry. A failed cleanup may leave files for the next retry. A failed switch preserves the saved selection. Use rollback for a verified previous copy.

Keep enough space for both the preserved and new runtime. No automatic backup pruning occurs. Do not delete selection.json, rename managed installations or run anything in preserved directories. If the selection file is damaged, restore a trusted backup of that file and its matching versions before retrying.

## Setup failures

- A list of remote versions confirms the release lookup worked. Only sign in again if the lookup reports a sign-in issue. For other access errors check gh auth status locally, account access to this private repository and Git for Windows.
- Python environment creation needs Python 3.12 with venv and write access. For PyTorch CUDA installation verify 64-bit Python, space on the installation and temporary drives and access to download.pytorch.org. For editor dependency installation check PyPI connectivity and available wheels. Each package stage can take up to an hour.
- For dependency consistency failures retry a fresh install and report repeated conflicts. For startup failures check ffmpeg -version and ffprobe -version in a new terminal. For a failed editor self-test keep the previous working build and report the version and stage. Doctor checks an already selected build.
- Share only the launcher stage, version and exit code. Keep tokens, authentication output, raw package logs and personal paths private.

Data stays under %LOCALAPPDATA%\EditorAI or your original absolute EDITOR_DATA. Use the same path for all launches. Switching code does not restore data or migrate schemas. The launcher accepts schema 1 and assumes unmarked legacy data is schema 1. A conflicting editor-schema.txt blocks startup. Use separate Windows profiles for independent users.

## Trust boundary

Updates trust private repository maintainers, GitHub authentication, local tools and package indexes. The launcher fixes the repository identity, resolves builds/*-dev to a commit and reads regular Git blobs by ID. It checks paths, full SHA256SUMS coverage, engine and declared compatibility, remembers installed commit IDs and checks cached source on launch. Only the exact original 9.26-dev snapshot is accepted without compatibility.json. A changed installed ref cannot replace its saved copy. Runtime packages and local state are outside the source manifest. Checksums do not authenticate authors. No publisher signature or sandbox is provided. Keep repository write access restricted. A future incompatible bootstrap requires a separate reviewed launcher download.
