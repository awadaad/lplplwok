# Native story model comparison (isolated diagnostic only)

This is not a production model change. It tests visible-state recognition and
a tiny objective ordering problem, not editing taste, family-narrative
success, rendered quality or human preference. No real media/music download,
new model installation, telemetry or network destination other than the two
fixed local Ollama ports. No GPU may be used until the native GPU owner has
verified the complete model files and unloaded the previously resident model.
No editor or Telegram settings are modified.

## Reproduce

Use the same native Python environment with OpenCV, NumPy, FFmpeg and ffprobe,
existing pinned models and the same Ollama instance version. Prepare once in a
temporary folder outside the repo. Use the existing exact previous synthetic
geometric clips only if they remain available and their full SHA-256 values
match; otherwise omit the second case and label the smaller test. Historical
prior test used a broad nonexplicit brief; the second case here adds an
explicit factual stage-order instruction for objective scoring, not a retroactive
assertion about the original creative brief.

```powershell
python evaluation/native_story_model_compare.py prepare --out C:\Temp\story-input.json --geometry-dir "<existing-authorized-synthetic-sources>"
# Use the exact fixture_sha256 printed by prepare for both runs.
# GPU owner unloads all models before each run and verifies exact manifest/layers.
python evaluation/native_story_model_compare.py run --fixtures C:\Temp\story-input.json --fixture-sha256 <printed-digest> --port 11434 --model qwen3-vl:8b --out C:\Temp\story-thinking-receipt.json
# GPU owner unloads original; Instruct layer verification and readiness must precede use.
python evaluation/native_story_model_compare.py run --fixtures C:\Temp\story-input.json --fixture-sha256 <same-digest> --port 11435 --model qwen3-vl:8b-instruct-q4_K_M --out C:\Temp\story-instruct-receipt.json
python evaluation/native_story_model_compare.py compare C:\Temp\story-thinking-receipt.json C:\Temp\story-instruct-receipt.json
```

Preparation freezes local input bytes and exact ordered panels. Both native
runs pin the fixture SHA-256 and exact model manifest SHA-256. Every single
picture and panel carries an input checksum. The procedural 9-second, 15-fps,
640x360 silent box control is the exact earlier authored generator; the
independently decoded frame indices are 15, 60 and 105 at 1, 4 and 7 seconds.
The cloud reproduction using OpenCV 4.12.0/NumPy 2.2.6 reproduced all three
prior actual 4B model-input JPEG checksums byte-for-byte; codec drift on another
machine is explicitly recorded. Freeze once, not separately for each model.
For the optional previous geometric silent source, decoded native frames
64/30, 26/30 and 34/30 seconds independently verify the authored stage labels
APPROACH, CONTACT, COMPLETE and shape arrangements; a still cannot establish
actual touching/motion. Full input source hashes must match the prior exact
synthetic source. The tool does not acquire any media.

Final-only strict structured receipts separately record neutral factual
observations, typed factual attribute accuracy against predeclared source-time
truth, visibility-based selected row and actual source sample identities,
correctness under swapped panels, deliberate abstention on missing and
identical alternatives, response schema validity, elapsed seconds, token
counts, load duration and observed GPU/host used memory. The two positive
choices must map back to the same correct source sequence; consistency alone
is insufficient. Invalid replies never count as abstention. Neutral prose
observations are retained for independent human inspection, not automatically
judged factual merely because their schema is valid. The same seed 919,
8192 context, 3000-token output cap, temperature 0, think=false, exact prompts
and image bytes apply to both models. Earlier 4B comparisons used different
128-token budgets; do not compare latency directly. Thinking suppression is
requested, not assumed. No hidden reasoning accepted. Global GPU/host
memory is sampled approximately; it includes unrelated background use and
not necessarily instantaneous peaks. Ollama resident model size/VRAM is also
reported. No raw image, generated media, weights, credentials or private path
is included in receipts; keep the local fixture bundle off GitHub.

Only same-harness/same-input/same-options verified distinct-model receipts
may be compared. A strict synthetic pass is not approval to adopt a model.
Do not declare a winner from latency, syntax or this small synthetic check.
The untouched actual family gate, real visuals, clean rendering, operational
readiness and independent human preference studies remain separate.

Offline guard tests: `python -m unittest discover -s tests -p test_native_story_model_compare.py -v`.
Actual native model performance is pending GPU-owner execution.
