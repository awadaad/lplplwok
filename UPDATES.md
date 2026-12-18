# Installing and switching EditorAI builds

Keep the extracted 9.27 folder as your launcher. Do not copy it over your existing installation. Close any old bot before starting this one. Back up your editor data separately. Never use a launcher containing a token.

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

The stable launcher stays in the extracted folder. Each commit has separate app and runtime directories under %LOCALAPPDATA%\EditorAI-versions. The launcher holds a single-user lock during setup and bot operation. It atomically replaces selection.json after verification. An interrupted install can leave an unselected commit directory. With all bots closed, move only the orphan directory outside the version store after checking that its SHA is absent from selection.json. Then retry. Do not edit cached source. If an active copy fails integrity checks, roll back to a clean installed build. Keep the previous runtime for rollback.

Data stays under %LOCALAPPDATA%\EditorAI or your original absolute EDITOR_DATA. Use the same path for all launches. Switching code does not restore data or migrate schemas. The launcher accepts schema 1 and assumes unmarked legacy data is schema 1. A conflicting editor-schema.txt blocks startup. Use separate Windows profiles for independent users.

## Trust boundary

Updates trust private repository maintainers, GitHub authentication, local tools and package indexes. The launcher fixes the repository identity, resolves builds/*-dev to a commit and reads regular Git blobs by ID. It checks paths, full SHA256SUMS coverage, engine and declared compatibility, remembers installed commit IDs and checks cached source on launch. Only the exact original 9.26-dev snapshot is accepted without compatibility.json. A changed installed ref cannot replace its saved copy. Runtime packages and local state are outside the source manifest. Checksums do not authenticate authors. No publisher signature or sandbox is provided. Keep repository write access restricted. A future incompatible bootstrap requires a separate reviewed launcher download.
