# EditorAI 9.31 development build

**9.31 Windows startup** — Extract the complete ZIP first. For first use, double-click `setup_editor_bot.bat`. It starts the editor after successful pairing. If already configured, use `start_editor_bot.bat`. Errors stay visible for two minutes when opened from Explorer. For persistent output, type cmd in the folder address bar, press Enter and run `start_editor_bot.bat`. Keep tokens and pairing codes private.
[Review release and installation](RELEASE.md) · [All builds](https://github.com/awadaad/auto-ai-edit/branches)

Extract 9.30 into a fresh folder to get the Windows package repair and seven-stage startup display. Existing 9.29 setup carries forward. A fresh Windows installation requires the 9.30 package plan.

[One-time setup and owner commands](UPDATES.md) explain the new launcher. After setup, double-click to update and start automatically. Use /versions in your private Telegram chat to pin, roll back or follow latest. Existing pins stay in effect.

The editor now compares rendered transitions against decoded audio and can test one targeted clean cut. Automatic scores use original local synthesis. Explicit soundtracks take precedence. Check for a degraded status when the mix cannot be verified. See [the reproduction commands](evaluation/README.md#926-critique-and-soundtrack-reproduction).

Fast montages now use attack-aware cuts and multi-frame opening review. See [the comparison protocol](evaluation/README.md) to reproduce the Telegram replay or prepare anonymous ballots against 9.24 and independent human submissions. The original 9.24 ZIP and the media kits are separate downloads.

The Telegram editor and local CLI now share a candidate comparison pipeline. Read [limitations](KNOWN_ISSUES.md) before connecting accounts. This build is for private evaluation.

## Windows 11

1. Revoke the exposed bot token via BotFather's /revoke. Keep the replacement private. Never launch the original batch file.
2. Extract this release into a new folder. Follow [Windows setup](UPDATES.md) and run `start_editor_bot.bat setup` from Command Prompt only if setup has not already succeeded. Keep the token and any pairing code private.
3. Double-click start_editor_bot.bat for ordinary use. Send a subject or brief. Use /status and /cancel for jobs, /again to vary an edit, /feedback for history and /study for optional research.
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
