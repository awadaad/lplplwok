# EditorAI 9.36 development build

## 9.36 console pause protection

Extract the full 9.36 ZIP once and use its start_editor_bot.bat. Engine updates leave the launcher unchanged. Normal and elevated Windows launches disable QuickEdit for the session, restore the original console mode on exit and send progress to a separate thread. A paused display may skip older messages. Use /status in Telegram to check the current step. The worker and installer subprocesses run without an attached console. Pairing remains interactive.


## 9.36 Windows administrator launch

Extract the complete 9.36 ZIP once into a new trusted local folder. Engine updates leave the old launcher in place. Double-click `start_editor_bot.bat` and approve the Windows UAC prompt with the same account used for pairing. A different profile or data folder stops the launch. An already elevated session proceeds directly. Cancelling leaves the editor stopped. Setup and diagnostic commands keep their existing permissions. After pairing, setup starts the bot through the same elevation path.

The editor, downloaded updates and media processing tools inherit administrator rights. Only use trusted files and keep Telegram owner access private. Keep the launcher in a trusted folder.

**9.36 Windows startup** — Extract the complete ZIP first. For first use, double-click `setup_editor_bot.bat`. It starts the editor after successful pairing. If already configured, use `start_editor_bot.bat`. Errors stay visible for two minutes when opened from Explorer. For persistent output, type cmd in the folder address bar, press Enter and run `start_editor_bot.bat`. Keep tokens and pairing codes private.
[Review release and installation](RELEASE.md) · [All builds](https://github.com/awadaad/auto-ai-edit/branches)

Extract 9.36 into a fresh folder to get the Windows package repair and seven-stage startup display. Existing 9.29 setup carries forward. A fresh Windows installation requires the 9.30 package plan.

[One-time setup and owner commands](UPDATES.md) explain the new launcher. After setup, double-click to update and start automatically. Use /versions in your private Telegram chat to pin, roll back or follow latest. Existing pins stay in effect.

The editor now compares rendered transitions against decoded audio and can test one targeted clean cut. Automatic music compares recordings marked CC0 and falls back to original local arrangements. Explicit soundtracks take precedence. Check for a degraded status when the mix cannot be verified. See [the reproduction commands](evaluation/README.md#926-critique-and-soundtrack-reproduction).

Fast montages now use attack-aware cuts and multi-frame opening review. See [the comparison protocol](evaluation/README.md) to reproduce the Telegram replay or prepare anonymous ballots against 9.24 and independent human submissions. The original 9.24 ZIP and the media kits are separate downloads.

The Telegram editor and local CLI now share a candidate comparison pipeline. Read [limitations](KNOWN_ISSUES.md) before connecting accounts. This build is for private evaluation.

## Telegram music and progress

Send `Lucia Caminos 15s song: Artist - Title` for automatic section choice. Append `from 1:05.125` or `from 65.125s` for a precise offset into that recording. Use `from the start` for zero. If the remaining music is too short, request an earlier start or shorter duration. For a particular master, upload the audio first and send `Lucia Caminos 15s from 1:05.125`. Save a default with `/song Artist - Title from 45s`. A one-off time or `best part` overrides the saved offset. Check with `/song` and clear with `/nomusic`. Use `/status` for stage and elapsed time, and `/cancel` to stop the active job. Restart the launcher for updates. Check the active version with `/versions`.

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

## Automatic song picker

Send a brief such as “fast football edit” or “slow emotional piano edit”. With automatic music and research enabled, the editor uses relevant edit metadata and footage motion to guide an Internet Archive and Openverse search. It compares eligible recordings, scores excerpts and reports the winning title, BPM and start time. A trend is evidence of use only. The picker requires CC0 metadata for external recordings. Review the source before publishing.

A saved song, upload or explicit music instruction takes precedence. Use /nomusic to clear saved music, /automusic on to enable picking and /research off to skip new catalog and reference searches. Offline selection uses matching cached recordings or compares three newly synthesized alternatives. Use /automusic off to disable automatic picking. A Telegram /musicresearch request reports usage evidence separately.
