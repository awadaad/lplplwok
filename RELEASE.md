# EditorAI 10.0-dev review release

## 10.0 Windows startup and status window

Stop the old bot first with /stopbot in Telegram. Extract the entire new ZIP to a trusted local folder once. Engine updates leave the launcher in place, so the status window needs this launcher. If already paired, open the new start_editor_bot.bat and approve UAC with the same account. First-time users run setup_editor_bot.bat once. The window you opened stays visible as a read-only status window. It shows startup stages, the active version, Telegram reachability and launcher messages, with live progress in the title bar. The bot runs in a separate hidden process. Clicking, selecting text, Pause, Ctrl+C or closing the window only affect the window, never the bot or an edit. Close it at any time. Double-click start_editor_bot.bat again to reopen it. No administrator prompt appears while the bot runs. Background startup failures still appear in a Windows dialog. The editor and its tools inherit administrator rights.

Use /diagnostics for the launcher version, model issue and last failure. Use /status for progress and /cancel for the current edit. The private owner can send /stopbot to finish active and queued work and exit. Start the batch file again to restart. Sleep and shutdown still interrupt work.

If the local model cannot be verified, the editor warns the owner and continues with audio, motion and technical evaluation. It skips Qwen reasoning and visual review. After repairing the model, send /ai on and retry. Never clear a model pin without checking the replacement's provenance.

[All review branches](https://github.com/awadaad/lplplwok/branches) · [This build](https://github.com/awadaad/lplplwok/tree/builds/10.0-dev)

Engine 10.0.0-dev. Download the ZIP from this branch or clone this branch into a fresh user directory. The root commit contains the editor, studio modules, Telegram supervisor, dependency definitions, tests, procedural fixture generators and documentation. SHA256SUMS inventories every other tracked file. Verify with `sha256sum -c SHA256SUMS` on a byte-preserving checkout. Bootstrap protocol 3 and data schema 1 are unchanged. Keep old managed builds immutable. Use the [new launcher](UPDATES.md) from the full verified ZIP once to receive stable supervisor improvements and the current repository identity; installing an engine alone does not replace an older extracted launcher. Existing pairing, settings, pins and verified installations carry over. A new version is available to managed auto-update only after exact release verification and publication. This development version is not a claim of expert-human preference.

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

The publisher stages only reviewed files, generates SHA256SUMS, scans and verifies a clean export, installs dependencies in a temporary environment and runs diagnostics, tests and renders. The package verifier enforces the same existing source limits as the managed GitHub download: at most 256 regular Git blobs and 16,000,000 total uncompressed blob bytes, including SHA256SUMS. A staged package outside either bound is rejected before the runtime gate or publication, rather than producing a version the launcher cannot retrieve. These limits do not include installed runtimes, caches, data or models. They are unchanged from the launcher download contract. It records the initial remote refs and checks them again after the gate. From the reviewed 9.27 main promotion onward each release promotion must promote a newer, parentless builds/* snapshot with identical contents. Verified development updates also fast-forward main at the owner's request. Exact approved first-parent development ranges are recorded in DEV_RANGES before release; unknown changes stop publication. A normal release uses one atomic Git push for the new version and a two-parent main commit. Servers without atomic support fail closed.

A rerun checks an already published pair without moving either ref. If only the exact target snapshot exists, a rerun can complete its missing promotion after all checks. Changed contents under a published version, missing historical refs, unexpected main history, a rejected push or an unverified response require investigation. Compare git ls-remote --heads with the GitHub commit and tree API before retrying. Never reset remote history or weaken branch protections. A successful report requires GitHub verification of both commit IDs, parent lists and the common tree including every manifest entry.

## 9.34 song timing and Telegram progress

Current setup remains compatible. Restart in automatic mode, then check /versions for 9.34-dev. Existing pinned installations keep the selected build. This release adds contextual song sections, precise starts and safe worker progress reporting.
