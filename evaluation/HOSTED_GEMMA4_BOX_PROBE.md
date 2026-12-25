# Review-only hosted CPU Gemma4 alternative diagnostic

Exactly one architecture-diverse candidate may be evaluated only through the
separately approved disposable hosted workflow. No installed owner-PC software,
production defaults, editor flow or automated model selection is changed.
No external video/audio or protected media is acquired. No model/media files
or generated pictures are published or uploaded as workflow artifacts.
Only structured receipts from authored procedural silent frames are logged.

* Exact prior native comparison source: review commit
  `7455219b888ccd3c812fb7d7cb71190cadcd5dab`, same box generator,
  1/4/7 s decoded samples, exact historical JPEG checks; same four
  counterbalanced/missing/equal panels and facts.
* Gemma 4 12B QAT local GGUF tag `gemma4:12b-it-qat`, license Apache 2.0:
  [official model card](https://huggingface.co/google/gemma-4-12B-it),
  [official QAT](https://huggingface.co/google/gemma-4-12B-it-qat-q4_0-gguf),
  [registry tag](https://ollama.com/library/gemma4:12b-it-qat).
  Manifest SHA-256 `38044be4f923e5a55264ed7df4eaac2676651a905f735197c504045140c02bd3`.
  Exact model 6,975,877,728 bytes, BF16 vision/audio projector 175,115,264 bytes,
  license/params/config pin included; total 7,151,003,754 bytes.
  Verify current registry manifest matches frozen bytes before pulling and every
  blob's SHA and byte count twice. No mutable tag fallback. One 720-second cap
  across model downloads, one attempt each. No model or media artifacts.
* Pinned owner-compatible Ollama 0.40.17 Linux CPU isolated runtime
  [official release](https://github.com/ollama/ollama/releases/tag/v0.40.17),
  [pinned llama.cpp b12257](https://github.com/ollama/ollama/blob/v0.40.17/LLAMA_CPP_VERSION).
  Archive 1,545,470,208 bytes, sha256
  `1df9d6228bac5a22e420b242708c0d10e5b886db97bab99d446a41760f4e79af`
  confirmed from the release checksums and API. Unified Gemma4 multimodal
  crash fix was in [Ollama 0.30.5](https://github.com/ollama/ollama/releases/tag/v0.30.5).
  Extract only CPU runtime, disable GPU/cloud. Preflight >=12 GiB available
  RAM and at least 13,934,898,026 bytes (computed exact rule
  max(4×runtime archive, model+3×runtime archive)+2 GiB) free disk;
  recheck actual remaining disk before model bytes, available RAM again
  before inference. No retry/fallback on insufficient resources.
* Exact historic procedural fixture must reproduce all three prior JPEG hashes
  before any large download. 4K full same 10-call test, CPU protocol seed919,
  temperature0, think=false, 192-token cap (different from native 3000 cap;
  compare semantics with care, never CPU vs GPU latency), 1 simultaneous request,
  F16 KV, max four CPU threads. 120-second per request, 900-second combined
  inference budget. Record actual completed structured replies and explicit
  unattempted/capped calls, no fabricated model choices. Verify exact tag/pin
  and actual 4096 context CPU residency.
* Only if actual valid 4K response and confirmed CPU residency, unload the
  model and recheck RAM, run one identical representative positive panel at
  8192 context (not a complete second semantic gate). Record 8K residency,
  actual observed memory and latency, strict final-only response and
  mapped source evidence. 120-second individual/180-second combined cap.
* Full 4K strict synthetic gate plus 8K representative capacity/ordering is
  required to call this narrow probe passed. It is not proof of elite human
  preference or successful real-family narrative. No production adoption.
  Keep actual native 12GiB GPU residency separate from hosted CPU RAM.
* If the runner cannot accommodate the exact Gemma4 bundle, stop and report
  the lower-storage Qwen3.5 9B GGUF alternative (no automatic fallback);
  its pin and size are supplied for review only.

Offline tests: `python -m unittest discover -s tests -p test_hosted_story_alternative.py -v`.
The actual hosted result is pending. No body downloading or model inference
is performed by these tests.
