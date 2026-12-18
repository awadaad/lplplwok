# EditorAI 9.28 development build
[Review release and installation](RELEASE.md) · [All builds](https://github.com/awadaad/auto-ai-edit/branches)

For interrupted installations, extract this release in a fresh folder and use its start_editor_bot.bat. Older launchers stay in their original folders. See [setup recovery](UPDATES.md#storage-and-recovery).

The editor now compares rendered transitions against decoded audio and can test one targeted clean cut. Automatic scores use original local synthesis. Explicit soundtracks take precedence. Check for a degraded status when the mix cannot be verified. See [the reproduction commands](evaluation/README.md#926-critique-and-soundtrack-reproduction).

Fast montages now use attack-aware cuts and multi-frame opening review. See [the comparison protocol](evaluation/README.md) to reproduce the Telegram replay or prepare anonymous ballots against 9.24 and independent human submissions. The original 9.24 ZIP and the media kits are separate downloads.

The Telegram editor and local CLI now share a candidate comparison pipeline. Read [limitations](KNOWN_ISSUES.md) before connecting accounts. This build is for private evaluation.

## Windows 11

1. Revoke the exposed bot token via BotFather's /revoke. Keep the replacement private. Never launch the original batch file.
2. Follow [Windows setup and version switching](UPDATES.md). Extract the launcher once into a fresh user directory. Open start_editor_bot.bat and press Enter. Windows installation remains untested.
3. Send the one-time pairing command printed on the PC in a private bot chat. Keep the code private. Send a subject or brief. Use /status and /cancel for jobs, /again to vary an edit, /feedback for history and /study for optional research.
4. The default launcher data folder is %LOCALAPPDATA%\EditorAI. Find masters in edits and open .editor_cache\dashboard.html for trial history. Telegram receives the preview. HQ file transfer depends on size limits. Public links are disabled by default.

Only process media you have permission to use. Discovery does not clear rights. Avoid public deployment until source licensing and authentication controls pass review.

## Local verification

Use Python 3.12 and FFmpeg with ffprobe, libx264 and AAC on PATH. In a virtual environment run

    python -m pip install -r requirements.txt
    python launch.py --doctor
    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py

The benchmark creates and removes its own test pattern, pulse track and render files. It requires no accounts. For a licensed local input, the CLI also accepts

    python editor_ai.py clip.mp4 --music song.wav --mode montage --length 15 --noinspo --out edit.mp4

The CLI uses the project directory unless EDITOR_DATA is set. The normal AI path needs a local Ollama installation. EDITOR_AI=off is an explicit diagnostic mode. It does not disable online media discovery. EDITOR_CANDIDATES accepts 1–4 and defaults to 2. EDITOR_FPS defaults to 60. See [model setup](MODEL_REGISTRY.md) and [test results](BENCHMARKS.md).
