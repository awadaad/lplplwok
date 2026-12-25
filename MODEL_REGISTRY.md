# Model registry

These are inherited candidates. No model weights ship with this build. The official Qwen metadata endpoint returned HTTP 403 here. No current model ranking or license clearance has been established.

| Component | Purpose | Deployment status |
|---|---|---|
| Qwen3-VL through local Ollama | Visual analysis, direction and comparison | Automatic selection considers only installed local 4B, 8B and 30B tags compatible with measured GPU memory. The reported 3080 Ti would normally select the already installed 8B. If GPU memory discovery is unavailable, an installed 8B can be tried rather than assuming a smaller GPU or downloading 4B. These are heuristics, not quality rankings. |
| faster-whisper | Speech timing | Active Windows speech worker, using complete already provisioned local model directories or cached snapshots only. Missing models are reported; no automatic model download. Validate actual speech and CUDA runtime separately. |
| SigLIP, CLIP and aesthetic head | Semantic and framing features | Optional. Benchmark retrieval and bias separately. |
| YuNet, SFace, buffalo_l | Face detection and recognition | Optional controlled assets. Check identity consent, terms and commercial restrictions before deployment. |
| MediaPipe, PP-HumanSeg, RVM | Subject masks | Existing optional detector paths. MediaPipe Tasks and PP-HumanSeg development admission checks exact pre-provisioned local bytes, with bundled legacy MediaPipe accepted. RVM remains a separate approved-asset path. Validate actual temporal mask quality. |
| OpenCV DIS and RIFE | Motion estimation and interpolation | DIS available on CPU. RIFE is default-off, requires an explicitly approved local v4 executable/model, exact-frame validation and a known-middle interpolation gate; no runtime or weights bundled. See [RIFE validation](RIFE_VALIDATION.md). |

Ollama must run locally on 127.0.0.1 port 11434. The normal editor can start an installed local service, but never automatically installs Ollama or pulls model weights. Install an approved local tag explicitly using the existing prerequisite/setup workflow and Ollama's manual model installation; then send `/ai on` to retry. Set EDITOR_AI_MODEL to a local library name with an explicit tag to require that exact installed tag. An explicit or previously selected tag (and an explicit EDITOR_MODEL_SHA256 pin) never silently substitutes a different model. Without an explicit selection the editor prefers installed 30B on at least 22,000 MiB, 8B on at least 11,000 MiB or when the memory query is unavailable, and 4B on smaller measured GPUs, allowing smaller compatible installed candidates without downloading. A missing or unsuitable model is reported and the built-in technical path remains available.

The editor verifies the manifest against the local API and hashes referenced blobs under OLLAMA_MODELS or the default user store. Set EDITOR_MODEL_SHA256 to an independently verified digest for stronger provenance. Otherwise the first locally reported digest is trusted and cached. The check runs on initialization, not every request. `/diagnostics` distinguishes the service's read-only tag endpoint, selected installed model, locally verified files/digest, and the last observed parseable or failed text/visual requests for the same verified model bytes. A parseable response is not proof of correct visual reasoning or an edit superior to human work. Model checks and file verification never initiate inference or a download from `/diagnostics`. Use a separate data directory for model experiments. Custom stores and Ollama versions require compatibility checks.

For optional legacy downloads, EDITOR_ASSETS points to an administrator-maintained JSON object. Keys are yunet, sface, buffalo_l (ZIP), humanseg, selfie_segmenter, rvm and aesthetic. Each maps to an object containing url (direct HTTPS), sha256 (lowercase hexadecimal) and license_approved (boolean true after review). No approved mirror was supplied. Existing locally installed weights are trusted. These checks do not cover every library-managed download.

### Verified local segmentation assets (development)

MediaPipe Tasks and PP-HumanSeg no longer download models during ordinary
source analysis or rendering. The legacy installed MediaPipe `solutions`
resource path remains available, without claiming an independent weight
digest for its package-bundled resource. For external masks, the default
admission checks the publisher metadata below and passes the exact verified
bytes to the detector buffer (not a file reopened after hashing).

| Local cache filename | Reviewed default size / SHA-256 |
|---|---|
| `selfie_segmenter.tflite` | 249,537 B / `191ac9529ae506ee0beefa6b2c945a172dab9d07d1e802a290a4e4038226658b` |
| `pphumanseg.onnx` | 6,163,938 B / `552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24` |

The [Google LiteRT community Selfie-Square model card, pinned revision](https://huggingface.co/litert-community/MediaPipe-ImageSegmenter-Selfie-Square/blob/051d3732aad8fd018433520029e00ade7463aaea/README.md)
identifies Apache-2.0 and states byte identity with the original Google
float16 `/1/` artifact (GCS generation `1683436453600523`). The existing
[OpenCV Zoo PP-HumanSeg model metadata](https://github.com/opencv/opencv_zoo/tree/main/models/human_segmentation_pphumanseg)
provides the previously recorded PP-HumanSeg size/digest. No model bytes
were downloaded or independently rehashed for this code change. Use a
separately approved provisioning action to place the exact file in the
editor cache. An administrator may set `EDITOR_ASSETS` entries named
`selfie_segmenter` or `humanseg` for a different reviewed compatible local
artifact, with an HTTPS provenance URL, `license_approved: true` and
lowercase SHA-256. A malformed entry or mismatching explicit pin is refused,
not silently replaced with the default. Neither registry nor default entry
triggers a render-time fetch; the existing approved `fetch_asset` helper
remains available to separately authorized provisioning work. Self-contained
regular local files up to 32 MiB are accepted only on digest match.

If MediaPipe cannot initialize with a verified local model, its fallback is
already verified local PP-HumanSeg; when neither can initialize, the
mask-dependent path abstains, and ordinary HOG/technical observation remains
available. An invalid per-frame confidence mask is an abstention, not a
detected person or a request to download another model. A
read-only `/diagnostics` status reports the loaded mask backend or
unavailability without paths or inference quality claims. Actual native
mask boundaries, off-center subjects and temporal stability still need
held-out consented footage validation. Other explicitly approved legacy
asset retrieval paths are unchanged.

CLIP and SigLIP development runtime loads now use a complete explicitly
provisioned local model directory (`EDITOR_SIGLIP` for a custom SigLIP) or
the standard existing model cache for the selected repository. The
[Hub cache-only resolver](https://huggingface.co/docs/huggingface_hub/package_reference/file_download)
returns a specific snapshot, and that same local directory is given to
both [Transformers loaders](https://huggingface.co/docs/transformers/v4.49.0/en/main_classes/model)
with local-only resolution, no auth token and remote code disabled. Model
loading keeps weights-only deserialization; adapter redirects are rejected
rather than silently selecting another base model. The CLIP aesthetic
head (`laion_aesthetic_l14.pth` in the local editor cache) must already be
present; explicitly provision it using the reviewed asset registry/helper
outside rendering. The approved registry function for other legacy assets
remains unchanged. There are no automatic CLIP/SigLIP metadata refreshes,
model or head downloads during an edit. Missing or incompatible local files
retain the existing technical scoring fallback, and `/diagnostics` reports
unchecked, unavailable, locally loaded, or last feature-batch status without
printing local paths. Restart after approved provisioning. A local cache
presence/load is not a verified model checkpoint digest, rights clearance,
native GPU inference or creative-quality result. Other legacy optional
library-managed model paths remain separate.

Optional RTMLib (not part of managed packages) now admits only the existing
balanced YOLOX-m and COCO17 RTMPose-m pair after explicit local asset review.
The [upstream Body implementation](https://github.com/Tau-J/rtmlib/blob/main/rtmlib/tools/solution/body.py)
selects remote model defaults, and its [base loader](https://github.com/Tau-J/rtmlib/blob/main/rtmlib/tools/base.py)
can initiate a download. The editor instead uses the low-level local-file
constructors and the same original input sizes (640x640 detector, 192x256
pose). No model defaults, remote URLs, archive extraction, or package
installation are invoked by this path.

| `EDITOR_ASSETS` approval key | Exact existing extracted graph filename |
|---|---|
| `pose_yolox_m` | `yolox_m_8xb8-300e_humanart-c2c7a14a.onnx` |
| `pose_rtmpose_m` | `rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.onnx` |

Each record must have a reviewed direct HTTPS provenance URL, the full
lowercase SHA-256 of the **extracted single-file ONNX graph**, and
`license_approved: true` after model/data terms review. The [RTMLib model
license guidance](https://github.com/Tau-J/rtmlib#license) is distinct from
permission to use the trained weights commercially. The library author's
mirrored [detector archive](https://huggingface.co/Tau-J/RTMPose/blob/main/rtmposev1/onnx_sdk/yolox_m_8xb8-300e_humanart-c2c7a14a.zip)
(SHA-256 `a000224fd8ba283202bc62d4a5fcdfe353adb9f468777dbac1ea2ada2093adde`)
and [pose archive](https://huggingface.co/Tau-J/RTMPose/blob/main/rtmposev1/onnx_sdk/rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.zip)
(SHA-256 `f7fbb6c5c11a1bb70f3d445e4ddec5d144ea89ad5649c081ef976f9b24a0b741`)
provide archive provenance; these are **not** extracted graph digests. No
extracted pose digest or permission is assumed. The known cache filename
alone is not verification. Independently validate the extracted graphs and
explicitly provision them outside rendering as needed. Place them in the
editor cache or retain the exact RTMLib cache filenames at
`$TORCH_HOME/hub/checkpoints` (default `$XDG_CACHE_HOME/rtmlib/hub/checkpoints`
or `~/.cache/rtmlib/hub/checkpoints`). Existing editor-cache files take
precedence; invalid preferred files abstain. No arbitrary cache search or
archive processing occurs. Both graphs are copied and hashed in a private
disposable directory before either constructor runs; these copies are
removed after initialization. The approved original assets remain untouched.
Missing or invalid inputs retain ordinary technical scoring; no extra
gesture bonus is invented. Zero person detections are not passed to RTMPose's
whole-image fallback, and malformed/nonfinite results abstain. `/diagnostics`
distinguishes disabled, unchecked, unavailable, pair loaded, no person,
valid finite observations or failure without printing private paths. Restart
after separately approved provisioning. Actual native inference, speed,
accuracy, dataset rights and improved creative performance are not established
by these offline controls. This does not certify every legacy model path.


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
  and terms. The development speech worker now resolves named models from
  the existing cache only, checks model.bin, config.json, tokenizer.json
  and vocabulary files are present, and supplies the checked local directory
  to the pinned loader. This prevents its normal online model resolution
  and separate missing-tokenizer fallback (see the [v1.2.1 loader](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/transcribe.py)
  and [cache resolver](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/utils.py)).
  Presence is not independent digest/licensing verification. Explicitly
  provision a reviewed complete local model before using speech analysis.
  The separated runtime still defaults to Small INT8 on CPU and Large-v3
  FP16 on GPU, using only existing files; it decodes via FFmpeg sample
  buffers, avoiding PyAV file decoding. The resolver currently chooses PyAV 19, so direct decoder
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
  Existing CLIP/SigLIP cache contents still require independent provenance
  validation even though their development runtime will not download weights.
  License metadata is not media-use or dataset clearance.

Target Windows uses CUDA 12.4 Torch 2.6 and GPU ORT 1.20.2. Keep the CPU
review process in a separate environment so its ORT package cannot replace
the editor's GPU package. Windows binary-wheel availability verified for
the pinned evaluation packages only; require native startup, peak RAM/VRAM
with Ollama unloaded or sequentially scheduled, and no loss of CPU/GPU
rendering reliability before any automatic integration.


## Visual model feasibility: verified CPU pilots, optional research only

**SAM 2.1 Hiera-Tiny.** Native [Meta source](https://github.com/facebookresearch/sam2/tree/2b90b9f5ceec907a1c18123530e92e794ad901a4), commit `2b90b9f5ceec907a1c18123530e92e794ad901a4`. <!-- pragma: allowlist secret -->
Official [Apache-2.0 checkpoint revision](https://huggingface.co/facebook/sam2.1-hiera-tiny/blob/ad429d648aafb089fac35b0acc4c0390207e8189/sam2.1_hiera_tiny.pt), 38.9M parameters, 156,008,466 bytes; the publisher's SHA-256 `7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69` matched. <!-- pragma: allowlist secret -->
Native loader uses weights-only deserialization. CPU test environment: Python
3.12.16, Torch 2.6.0+cpu, torchvision 0.21.0+cpu, NumPy 2.2.6, OpenCV
4.12.0.88, hydra-core 1.3.2, iopath 0.1.10, three Torch/OpenCV threads;
`SAM2_BUILD_CUDA=0`. The current managed Windows Torch/CUDA versions meet the
upstream numerical prerequisites (Python >=3.10, Torch >=2.5.1, torchvision
>=0.20.1), not a demonstrated native Windows install. Meta's instructions
recommend WSL on Windows. Do not silently add WSL or another heavy runtime.

Baseline: [OpenCV Zoo PP-HumanSeg, Apache-2.0](https://github.com/opencv/opencv_zoo/tree/main/models/human_segmentation_pphumanseg),
`human_segmentation_pphumanseg_2023mar.onnx`, 6,163,938 bytes; published LFS
SHA-256 `552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24` matched. <!-- pragma: allowlist secret -->
Baseline mirrors the existing RGB resize to 192×192, [-1,1] normalization,
OpenCV DNN, softmax and resize. This ONNX emits two normalized probabilities;
the existing extra softmax remaps confidence but preserves its 0.5 decision
threshold. RVM and MediaPipe were not tested.

**Depth Anything V2 Small.** Exact [native source](https://github.com/DepthAnything/Depth-Anything-V2/tree/a561b849ebae10a6f5ef49e26c83cbbcd36c71bf) at commit `a561b849ebae10a6f5ef49e26c83cbbcd36c71bf`; [official checkpoint revision](https://huggingface.co/depth-anything/Depth-Anything-V2-Small/blob/14cf9f3d82acd6b6c9b43fa50b79a639a4e69c8d/depth_anything_v2_vits.pth). <!-- pragma: allowlist secret -->
24,785,089 parameters, 99,218,434 bytes, publisher SHA-256
`715fade13be8f229f8a70cc02066f656f2423a59effd0579197bbf57860e1378` matched. <!-- pragma: allowlist secret -->
Only Small in the official relative-depth V2 weight family is Apache-2.0;
larger relative models are CC BY-NC 4.0. CPU Python 3.12.16, Torch 2.6.0+cpu,
torchvision 0.21.0+cpu, OpenCV 4.12.0.88, three CPU threads, no xFormers;
weights-only local load, default input size 518. Outputs are relative inverse
depth (larger means nearer), not meters, object identities or confidence guarantees.

**Decision:** Neither model is deployed or promoted to an automatic effect
backend. SAM2 can improve known-target boundaries, but misses off-center
targets with naive prompts and can discard foreground. Depth Small has
promising rankings but confidently permits ambiguous or incorrect occlusion
orders. The permissive, independent-ground-truth pilot evidence is recorded
in BENCHMARKS.md. A research-only motion sanity check also exposed SAM2
foreground-recall regression; its noncommercial source data are excluded.
No model dependencies, weights, media or new effect paths ship with these
docs. Before integration, prove identity-grounded prompting, subject recall,
occlusion/temporal consistency and rendered visual quality on new authorized
moving inputs, then separately validate the 3080 Ti/16 GB Windows pilot,
peak VRAM/RAM, time limits, cancellation and clean fallback.


## Current stack adoption audit (development)

These are code-path statuses, not a claim that every optional library was
installed or executed on the target Windows GPU.

| Component | Actual integration |
|---|---|
| Qwen/Ollama | Active local direction and visual comparison when the installed, verified tag is available; built-in path if absent. No automatic pull. |
| FFmpeg/ffprobe, NVENC | Core probe/decode/render; select NVENC/AMF/QSV only after the actual current output geometry, frame rate, pixel format and master H.264 flags pass an eight-frame silent encode and decoded-count/profile check. If none pass, verify libx264 with the same gate; fail clearly if even CPU is unusable. |
| OpenCV, PySceneDetect | Core frames, tracking, masks and CPU DIS; optional AdaptiveDetector on longer clips with dense-cut fallback. Import failure does not install packages. |
| MediaPipe and PP-HumanSeg | Active optional person-mask path; exact approved cached model bytes only (or installed legacy bundled resource), no implicit download. Clean/maskless fallback and explicit readiness reporting when unavailable. RVM's separate approved-asset path is unchanged. |
| Faster-Whisper | Active speech attempt on audio-bearing input; the isolated Windows worker uses only existing complete local models. The import/VAD smoke does not prove speech model inference. Missing speech evidence is explicit; a requested talk edit is not silently turned into a montage when recognition failure prevented timing. |
| CLIP/SigLIP | Optional production frame/aesthetic feature paths, now local-cache-only with the paired model and processor from the same existing snapshot. Missing assets abstain; approved explicit provisioning remains separate. Native cached SigLIP availability was observed, not independent retrieval or aesthetic-quality proof. RTMLib is a separate optional local approved-pair path; do not claim the entire editor is cache-only. |
| RIFE | Optional production shot path, default off; explicit verified local executable/model and actual interpolation checks, DIS fallback. |
| Librosa, FAISS | Opt-in evaluation code only; no production dependency or automatic adoption. Current soundtrack measurements are numerical; reference retrieval is not a mandatory FAISS stack. |
| SAM2, Depth Anything | Separate CPU model feasibility experiments; not active production segmentation/depth backends. |
| Demucs, Real-ESRGAN | Research/licensing and dependency feasibility only. No admitted weights or active separation/upscaling integration. |
| ModernGL/GLSL | Optional separate layer compositor prototype, not a production render dependency; ordinary CPU composition remains active. |
| Blender | No automated production Blender path or validated render integration in this source. |
| SQLite, Telegram, GitHub | Active private local journal, reference/outbox evidence, managed Telegram handoff and verified version workflow. Mocked lifecycle and hosted checks are not live private-bot delivery or creative validation. |

Optional asset manifests may authorize specific downloads; this stack audit
does not convert them or arbitrary library-managed weights into trusted
provenance. Next substantive native evidence: with approved installed local
Whisper and Qwen, run a matched authorized speech/dialogue and montage job
through the real Windows worker, record peak RAM/VRAM, verify recognized
speech boundaries against a human annotation, decoded output, actual private
Telegram receipt and blinded human preference. Do not add a renderer or
heavy model merely to increase the package list.
