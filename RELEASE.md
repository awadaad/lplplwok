# EditorAI 9.36-dev review release

## 9.36 console pause protection

Extract the full 9.36 ZIP once and use its start_editor_bot.bat. Engine updates leave the launcher unchanged. Normal and elevated Windows launches disable QuickEdit for the session, restore the original console mode on exit and send progress to a separate thread. A paused display may skip older messages. Use /status in Telegram to check the current step. The worker and installer subprocesses run without an attached console. Pairing remains interactive.


## 9.36 Windows administrator launch

Extract the complete 9.36 ZIP once into a new trusted local folder. Engine updates leave the old launcher in place. Double-click `start_editor_bot.bat` and approve the Windows UAC prompt with the same account used for pairing. A different profile or data folder stops the launch. An already elevated session proceeds directly. Cancelling leaves the editor stopped. Setup and diagnostic commands keep their existing permissions. After pairing, setup starts the bot through the same elevation path.

The editor, downloaded updates and media processing tools inherit administrator rights. Only use trusted files and keep Telegram owner access private. Keep the launcher in a trusted folder.

**9.36 Windows startup** — Extract the complete ZIP first. For first use, double-click `setup_editor_bot.bat`. It starts the editor after successful pairing. If already configured, use `start_editor_bot.bat`. Errors stay visible for two minutes when opened from Explorer. For persistent output, type cmd in the folder address bar, press Enter and run `start_editor_bot.bat`. Keep tokens and pairing codes private.

[All private review branches](https://github.com/awadaad/auto-ai-edit/branches) · [This build](https://github.com/awadaad/auto-ai-edit/tree/builds/9.36-dev)

Engine 9.36.0-dev. Download the ZIP from this branch or clone this branch into a fresh user directory. The root commit contains the editor, studio modules, Telegram supervisor, dependency definitions, tests, procedural fixture generators and documentation. SHA256SUMS inventories every other tracked file. Verify with `sha256sum -c SHA256SUMS` on a byte-preserving checkout. Bootstrap protocol 3 requires the [new launcher](UPDATES.md). It reuses 9.29 configuration and supports verified installed protocol 1 and 2 engines.

## Installation and verification

Use Python 3.12 from python.org and FFmpeg with ffprobe, libx264 and AAC from ffmpeg.org or your OS package manager. In a clean terminal at the project root run the following. On Windows activate with `.venv\Scripts\activate.bat` instead of the second command.

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python -m pip check
    python launch.py --doctor
    python editor_ai.py --selftest
    python -m unittest discover -s tests
    python reference_benchmark.py
    python evaluation/frame_tail.py
    python benchmark.py

The offline benchmark generates temporary source video and music. See README.md for normal Windows setup and evaluation/README.md for optional experiments. For a fresh offline CPU diagnostic supply authorized local media and set EDITOR_AI=off. The Telegram bot requires a new private token from BotFather entered during explicit setup. No .env file is required. The sample lists optional process settings only.

Normal AI use requires local Ollama from ollama.com and model downloads. Managed installation uses GitHub CLI, Git, PyPI and the official PyTorch CUDA wheel index. Deno from deno.com supports online discovery. See MODEL_REGISTRY.md for model integrity, storage, license and optional mirrors. Optional RTMPose requires rtmlib from PyPI and its OpenMMLab models under their terms. Use a separate compatible ONNX environment for this optional path. GPU, Windows, model provisioning and live messaging are unverified. Automatic music searches CC0 catalogs with original instrumental fallback. Bring only licensed media for real projects.

The original 57-edit reference database, historical builds, private media, model weights, caches and credentials are excluded. The renderer uses built-in transition choices without private data. Historical measurements and previous generated edits in the notes are provenance, not exact reproduction guarantees. The reference benchmark uses synthetic data when the local database is absent. Reference-conditioned behavior and historical results require separately authorized data. No synthetic reference records enter runtime.

## Maintainers

This release includes the dual publisher. Advance the engine, compatibility file, release link and documentation before publishing a new version. The updater continues to use builds/* only.

Use Python 3.12 with Git, FFmpeg, detect-secrets 1.5.0 and authenticated GitHub CLI access. Run `python publish_review.py` for local checks. The production release entry point is `python publish_review.py --publish`. Run it for every complete build. No background service or GitHub Actions runner is required.

The publisher stages only reviewed files, generates SHA256SUMS, scans and verifies a clean export, installs dependencies in a temporary environment and runs diagnostics, tests and renders. It records the initial private refs and checks them again after the gate. From the reviewed 9.27 main promotion onward each first-parent commit must promote a newer, parentless builds/* snapshot with identical contents. Unknown changes stop publication. A normal release uses one atomic Git push for the new version and a two-parent main commit. Servers without atomic support fail closed.

A rerun checks an already published pair without moving either ref. If only the exact target snapshot exists, a rerun can complete its missing promotion after all checks. Changed contents under a published version, missing historical refs, unexpected main history, a rejected push or an unverified response require investigation. Compare git ls-remote --heads with the GitHub commit and tree API before retrying. Never reset remote history or weaken branch protections. A successful report requires GitHub verification of both commit IDs, parent lists and the common tree including every manifest entry.

## 9.34 song timing and Telegram progress

Current setup remains compatible. Restart in automatic mode, then check /versions for 9.34-dev. Existing pinned installations keep the selected build. This release adds contextual song sections, precise starts and safe worker progress reporting.
