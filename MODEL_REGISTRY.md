# Model registry

These are inherited candidates. No model weights ship with this build. The official Qwen metadata endpoint returned HTTP 403 here. No current model ranking or license clearance has been established.

| Component | Purpose | Deployment status |
|---|---|---|
| Qwen3-VL through local Ollama | Visual analysis, direction and comparison | Existing defaults select 4B below 11,000 MiB, 8B at 11,000 and 30B at 22,000. These are heuristics. The reported 3080 Ti would normally select 8B. |
| faster-whisper | Speech timing | Windows dependency. Validate model downloads and CUDA runtime. |
| SigLIP, CLIP and aesthetic head | Semantic and framing features | Optional. Benchmark retrieval and bias separately. |
| YuNet, SFace, buffalo_l | Face detection and recognition | Optional controlled assets. Check identity consent, terms and commercial restrictions before deployment. |
| MediaPipe, PP-HumanSeg, RVM | Subject masks | Optional. Verify temporal stability and redistribution terms. |
| OpenCV DIS and RIFE | Motion estimation and interpolation | DIS available on CPU. RIFE is default-off, requires an explicitly approved local v4 executable/model, exact-frame validation and a known-middle interpolation gate; no runtime or weights bundled. See [RIFE validation](RIFE_VALIDATION.md). |

Ollama must run locally on 127.0.0.1 port 11434. Set EDITOR_AI_MODEL to a local library name with an explicit tag. The editor pulls missing tags, verifies the manifest against the local API and hashes referenced blobs under OLLAMA_MODELS or the default user store. Set EDITOR_MODEL_SHA256 to an independently verified digest for stronger provenance. Otherwise the first locally reported digest is trusted and cached. The check runs on initialization, not every request. Use a separate data directory for model experiments. Custom stores and Ollama versions require compatibility checks.

For optional legacy downloads, EDITOR_ASSETS points to an administrator-maintained JSON object. Keys are yunet, sface, buffalo_l (ZIP), humanseg, rvm and aesthetic. Each maps to an object containing url (direct HTTPS), sha256 (lowercase hexadecimal) and license_approved (boolean true after review). No approved mirror was supplied. Existing locally installed weights are trusted. These checks do not cover every library-managed download.

Check [Qwen model card](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct), [Ollama API](https://docs.ollama.com/api), [OpenCV Zoo](https://github.com/opencv/opencv_zoo) and [InsightFace](https://github.com/deepinsight/insightface) before locking versions. Compare challenger models on the same held-out inputs, recording memory, latency, schema validity, action timing, identity errors and blind ratings.

## 9.26

No new model dependency. The output critic is numerical and uses NumPy and SciPy on locally decoded frames and audio. No claim of multimodal model evaluation or human preference calibration. The two synthesized tracks contain only locally generated oscillator and noise signals.

## 9.30 Windows installation and startup

Managed Windows builds use CUDA 12.4 Torch 2.6.0 and torchvision 0.21.0, GPU ONNX Runtime 1.20.2, OpenCV contrib 4.12.0.88, MediaPipe 0.10.32 and PySceneDetect 0.6.7.1. The speech environment pairs Faster-Whisper 1.2.1 and CTranslate2 4.6.0 with CPU ONNX Runtime 1.20.1 for Silero VAD. Model choices are unchanged.

## 9.32 Windows speech repair

The Windows CTranslate2 4.6.0 import uses pkg_resources. In an isolated test of that import block from the Windows wheel, setuptools 84.2.1 failed and 80.9.0 passed. Pin 80.9.0 in the speech environment. Keep real voice detection mandatory and identify import and inference failures separately. Windows native execution remains unverified. If already paired, launch the extracted 9.32 start_editor_bot.bat directly. Earlier unpinned speech environments may still fail.

## 9.33 song picker

No new model or API key. Music ranking combines metadata, tempo, energy, phrase, drop and silence measurements with recent use and motion estimates.

## 9.34 song timing and Telegram progress

Existing local Whisper can provide candidate lyric phrases when synced lines are absent. Optional local reasoning selects at most three valid lyric IDs from the first 140 lines. No model or dependency added. Named-song research can query LRCLIB with the title. No recording is uploaded for transcription. Model quality and sung-word recognition still need live evaluation.

## 9.37 background operation and model recovery

First verified digests are recorded by atomic replacement. Keep explicit SHA-256 pins and verify all referenced layers. Transient missing files get one recheck. Model failures disable inference for the job and are reported to the owner. Retry after 60 seconds or send /ai on to retry on the next job.

## 9.38 Ollama manifest compatibility

Follow Ollama's active manifests-v2/ollama.com path before legacy names. A compatibility anchor can differ from the API digest. Keep existing pins, check the selected manifest and verify local child manifests and layer contents. Test fixtures cover different legacy and active bytes, a corrupt layer, and missing or modified referenced manifests. Native Qwen inference remains unverified. A 9.37 launcher can update the engine without replacement. Check /versions and /diagnostics after a new edit.

## v10 camera review

The face check reuses the locally installed YuNet detector on at most
three tracker frames per proposed reveal. It never requests a model
download. A missing detector, multiple faces or weak confidence preserve
the ordinary camera on shots with a face prior. Detector responses were
simulated in unit tests. The generated replays use contrast regions only.

## Soundtrack evaluation candidates (not installed by this change)

The timing and audibility checks use the existing numerical measurements.
Test an optional local Librosa beat/onset challenger against the existing
detector on the same held-out annotated recordings. Test Demucs only on
existing authorized recordings, comparing dialogue intelligibility and
separation artifacts against unseparated ducking; retain the unmodified
recording if separation loses. Evaluate the existing Faster-Whisper Small
speech path for actual speech boundaries and robustness to singing, not
just successful import. No candidate becomes a mandatory dependency on this
evidence. Measure peak host RAM/VRAM, runtime, model provenance and native
Windows compatibility separately. Missing audio, stems or model availability
must never trigger invented music or claims of listening.

### December 25 audio feasibility (opt-in evaluation only)

* Librosa 1.0.1 is ISC-licensed and supports Python 3.12. The current 1.1.0
  release requires Python 3.13 or newer. The reviewed optional comparator
  accepts only 1.0.1. Its binary-only Windows x64 CPython 3.12 resolution
  succeeded with NumPy 2.2.6, Numba 0.61.2, llvmlite 0.44.0, and SciPy
  1.16.3; its separate Linux package installation and real numerical
  beat tracker worked offline. None of these optional packages has been
  added to the editor installation. [Package metadata](https://pypi.org/project/librosa/1.0.1/),
  [current version metadata](https://pypi.org/project/librosa/),
  [Numba compatibility](https://numba.readthedocs.io/en/0.61.2/release/0.61.2-notes.html).
* Demucs source is MIT, but its original maintainer states that the
  pretrained weights are for scientific/research use; this is not a
  commercial model license. The archived upstream Windows guide also
  warns against TorchAudio versions newer than 2.1, and its serialized model
  loader expects a Python class and invokes torch.load. Torch 2.6 defaults
  to weights-only loading. Do not disable the safety default to make this
  work. The exact TorchAudio 2.6.0+cu124 Windows cp312 wheel exists, but this
  does not establish Demucs compatibility. The 2.6 TorchAudio Hybrid
  Demucs pipeline is a separate potential implementation, also awaiting
  independently verified model rights and digests. No separation package,
  weights or audio were fetched. Keep current unseparated ducking.
  [Code license](https://github.com/facebookresearch/demucs/blob/main/LICENSE),
  [weight terms](https://github.com/facebookresearch/demucs/issues/327),
  [v4 clarification](https://github.com/facebookresearch/demucs/issues/508),
  [Windows guide](https://github.com/facebookresearch/demucs/blob/main/docs/windows.md),
  [loader](https://github.com/facebookresearch/demucs/blob/main/demucs/states.py),
  [Torch serialization](https://docs.pytorch.org/docs/stable/notes/serialization.html),
  [TorchAudio pipeline](https://docs.pytorch.org/audio/2.6.0/pipelines.html).
* Faster-Whisper 1.2.1/CTranslate2 4.6.0 pinned speech wheels resolve for
  Windows x64 cp312. The official Small conversion is MIT, approximately
  486 MB (model repository revision 536b0662742c02347bc0e980a01041f333bce120).
  Before a real pilot, independently pin and verify all model-file digests
  and terms; existing model-name loading can automatically download
  weights and is not a verified offline provenance gate. Existing code
  separates this runtime and defaults to Small INT8 on CPU and Large-v3
  FP16 on GPU; it decodes via FFmpeg sample buffers, avoiding PyAV file
  decoding. The resolver currently chooses PyAV 19, so direct decoder
  compatibility remains a separate test. Native GPU needs CUDA 12 cuBLAS and
  cuDNN 9, not merely a successful CTranslate2 import.
  [Small model card](https://huggingface.co/Systran/faster-whisper-small),
  [pinned revision](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120),
  [runtime requirements](https://github.com/SYSTRAN/faster-whisper#requirements).

The published Demucs documentation reports approximately 7 GB of GPU memory
by default (3 GB minimum with compromises) and upstream Faster-Whisper reports
1,477 MB host RAM for CPU Small INT8, 4,525 MB GPU memory for a different
Large-v2 FP16 setup (not measurements of our target). On the 12 GB GPU /
16 GB host RAM workstation, schedule speech, any eventually approved
separation, vision reasoning and render sequentially in bounded workers;
exit each heavy worker and observe actual free VRAM and peak process-tree
RSS before starting the next. Do not reserve only a nominal model-size
estimate. Current measurements below are CPU analyses, not evidence that
the complete editor fits on the owner's GPU or that the music is better.

## Real-ESRGAN feasibility (no pretrained model admitted)

The original [Real-ESRGAN code license](https://github.com/xinntao/Real-ESRGAN/blob/master/LICENSE)
is BSD-3-Clause. This does not establish exact pretrained-weight rights.
The author's public issue tracker still has unanswered requests about the
weight terms for the released x2plus, x4plus and general-x4v3 checkpoints,
including [issue 677](https://github.com/xinntao/Real-ESRGAN/issues/677),
[1015](https://github.com/xinntao/Real-ESRGAN/issues/1015) and
[1018](https://github.com/xinntao/Real-ESRGAN/issues/1018).
Third-party license tags are not a clarification by the rights holder.
Official GitHub release API metadata (December 25, metadata only, no
asset file retrieved) reported:

| Official asset | GitHub asset ID | Bytes | Official digest |
|---|---:|---:|---|
| v0.2.5.0 realesr-general-x4v3.pth | 76259217 | 4,885,111 | null |
| v0.2.1 RealESRGAN_x2plus.pth | 42011922 | 67,061,725 | null |
| v0.1.0 RealESRGAN_x4plus.pth | 40831506 | 67,040,989 | null |

[Release metadata](https://api.github.com/repos/xinntao/Real-ESRGAN/releases/tags/v0.2.5.0),
[x2 metadata](https://api.github.com/repos/xinntao/Real-ESRGAN/releases/tags/v0.2.1),
[x4 metadata](https://api.github.com/repos/xinntao/Real-ESRGAN/releases/tags/v0.1.0).

No weights, executable bundles or new dependencies were downloaded or
installed. Native CPU/GPU model execution and weight license admission
are blocked, not asserted impossible. A binary-only CPython 3.12 x64
Windows resolver found the official Real-ESRGAN 0.3.0 wheel metadata but
no BasicSR 1.4.2 wheel. Its tagged upstream source imports
torchvision.transforms.functional_tensor, unavailable in the target
TorchVision generation. The [Real-ESRGAN loader](https://github.com/xinntao/Real-ESRGAN/blob/master/realesrgan/utils.py)
may download model paths and invokes torch.load without explicitly setting
weights_only. Resolve source/dependency compatibility in isolated workers
only after reviewing exact weight rights and digest; never disable
weights-only loading or trust an arbitrary pickle or portable executable.
[BasicSR tagged source](https://github.com/XPixelGroup/BasicSR/blob/v1.4.2/basicsr/data/degradations.py),
[package metadata](https://pypi.org/project/basicsr/1.4.2/),
[Torch serialization safety](https://docs.pytorch.org/docs/stable/notes/serialization.html).

Future approved model trial: use vetted tensor-only weights or an explicitly
weights-only load with a verified digest, fixed scale, bounded overlapping
tiles and exact output dimensions. Do not synthesize plausible text,
faces, identity, or detail as if it were authentic. Compare against
independently held-out high-resolution authorized originals, with actual
degradation controls, facial landmark/identity and OCR checks, time-series
flicker, tile seams, decoded render quality, blind human preference and
sequential host/GPU peak memory. A single-frame numerical control or a
sharper output alone is insufficient. No default processing change.

## Optional visual compositor experiment

A fixed GLSL 330 premultiplied-alpha layer compositor is available only as
an explicit evaluation prototype. ModernGL 5.12.0 and glcontext 3.0.0
(MIT package metadata and official package documentation) were installed
only in a disposable Linux evaluation directory; neither is a runtime
dependency and no additional weights are involved. A software EGL context
rendered paired visual controls. Windows WGL and RTX 3080 Ti performance,
color-managed delivery, and artistic benefit remain unvalidated. See
[evaluation/README.md](evaluation/README.md#optional-moderngl-alpha-correct-compositing-prototype).

## Optional semantic metadata review

- [Sentence Transformers all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2):
  Apache-2.0, text only, 384-dimensional sentence embeddings. Exact tested
  [upstream ONNX revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/onnx) (public revision, pragma: allowlist secret)
  supplies the 23,046,789-byte `model_quint8_avx2.onnx` plus `tokenizer.json`.
  The reviewed SHA-256 values are embedded in studio/semantic_retrieval.py;
  all files must match before the CPU session starts. No auto-downloads,
  pickle weights, media, API key, or GPU requirement. This is a separate
  opt-in evaluation process, not a required editor model.
- [FAISS](https://github.com/facebookresearch/faiss) is MIT-licensed;
  normalized inner product supports cosine search. The tested CPU flat
  index is exact, with no meaningful production latency gain at this scale.
  GPU FAISS is unnecessary; no new runtime index dependency.
- [OpenCLIP](https://github.com/mlfoundations/open_clip/blob/main/LICENSE)
  and [OpenAI CLIP](https://github.com/openai/CLIP/blob/main/LICENSE) code
  use MIT licensing; each weight checkpoint and dataset has separate
  provenance. CLIP's [model card](https://github.com/openai/CLIP/blob/main/model-card.md)
  describes intended research use and domain-validation limitations.
  Existing CLIP ViT-L/14 is an optional aesthetic input. Don't add another
  large runtime or infer quality from cosine similarity.
- The [Google SigLIP base checkpoint](https://huggingface.co/google/siglip-base-patch16-224)
  is tagged Apache-2.0 and matches the existing optional frame path.
  Neither its native Windows GPU memory use nor actual clip retrieval
  was tested here. Compare existing SigLIP/CLIP before considering
  OpenCLIP; freeze exact checkpoint, preprocessing, source allowlist and
  annotated frames, use the same held-out queries and quality controls.
  Existing library-managed weight downloads still require provenance
  validation. License metadata is not media-use or dataset clearance.

Target Windows uses CUDA 12.4 Torch 2.6 and GPU ORT 1.20.2. Keep the CPU
review process in a separate environment so its ORT package cannot replace
the editor's GPU package. Windows binary-wheel availability verified for
the pinned evaluation packages only; require native startup, peak RAM/VRAM
with Ollama unloaded or sequentially scheduled, and no loss of CPU/GPU
rendering reliability before any automatic integration.
