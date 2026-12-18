# EditorAI 9.27-dev review release

[All private review branches](https://github.com/awadaad/auto-ai-edit/branches) · [This build](https://github.com/awadaad/auto-ai-edit/tree/builds/9.27-dev)

Engine 9.27.0-dev. Download the ZIP from this branch or clone this branch into a fresh user directory. The root commit contains the editor, studio modules, session-only Telegram launcher, dependency definitions, tests, procedural fixture generators and documentation. SHA256SUMS inventories every other tracked file. Verify with `sha256sum -c SHA256SUMS` on a byte-preserving checkout. This release introduces [version selection and managed installation](UPDATES.md) with bootstrap protocol 1.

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

The offline benchmark generates temporary source video and music. See README.md for normal Windows setup and evaluation/README.md for optional experiments. For a fresh offline CPU diagnostic supply authorized local media and set EDITOR_AI=off. The Telegram bot requires a new private token from BotFather entered at the hidden prompt. No .env file is required. The sample lists optional process settings only.

Normal AI use requires local Ollama from ollama.com and model downloads. Managed installation uses GitHub CLI, Git, PyPI and the official PyTorch CUDA wheel index. Deno from deno.com supports online discovery. See MODEL_REGISTRY.md for model integrity, storage, license and optional mirrors. Optional RTMPose requires rtmlib from PyPI and its OpenMMLab models under their terms. Use a separate compatible ONNX environment for this optional path. GPU, Windows, model provisioning and live messaging are unverified. Default music uses local synthesis. Bring only licensed media for real projects.

The original 57-edit reference database, historical builds, private media, model weights, caches and credentials are excluded. The renderer uses built-in transition choices without private data. Historical measurements and previous generated edits in the notes are provenance, not exact reproduction guarantees. The reference benchmark uses synthetic data when the local database is absent. Reference-conditioned behavior and historical results require separately authorized data. No synthetic reference records enter runtime.

## Maintainers

Install detect-secrets 1.5.0 from PyPI on PATH in an isolated tooling environment. Run `python publish_review.py` for local checks or add `--publish` for the one-time release after verification. Git and the GitHub CLI must already have authorized access. No credential setup is performed. The tool builds an isolated parentless commit, scans its exact export offline, installs and tests a separate extraction, verifies the destination, creates a new review branch and checks the remote commit and files. An existing version is never reused. Each release requires its own version and updated manifest. Future publication runs during Codex build work, not as a background service.
