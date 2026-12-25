# Original software stack and completion checklist

The product is a local, autonomous creative studio: one Telegram brief,
original exceptional output, no normal manual editing, and demonstrated
preference over skilled editors on matched media. Target Windows, RTX 3080 Ti
12 GB VRAM, 16 GB RAM, 1080 x 1920 at 60 fps, with no mandatory paid AI API.
The original software suggestions are candidates, not evidence that every
package must be installed regardless of quality, security, or hardware costs.

| Original component | Current development evidence | Remaining integration / acceptance gate |
|---|---|---|
| Python 3.11 (original plan) | Windows dependency plans now use Python 3.12 x64 | Clean install, dependency compatibility, real runtime |
| python-telegram-bot | Existing custom Telegram API worker and supervisor; not that package | Validate every private owner command, upload, update, cancellation and restart on target |
| Qwen3 8B / Qwen3-VL 4B Q4 | Local Qwen3-VL through Ollama; actual hosted 4B inference, 8B tested separately, target 8B heuristic | Ground actions, coherent storytelling and independent creative comparison on target; compare different models on unseen cases |
| Ollama or llama.cpp | Ollama integrated, pinned model manifest checks; llama.cpp optional alternative not integrated | Verify target model, VRAM and sequential scheduling |
| yt-dlp | Existing authorized-media discovery integration | Verify rights explicitly; no unrestricted video/music downloads; keep discovery metadata separate from measured evidence |
| PySceneDetect | Windows dependency, existing scene cut function | Measure cut/frame error and false splits on held-out footage |
| OpenCLIP / CLIP / SigLIP | Existing optional SigLIP and aesthetic path; separate MiniLM text-only held-out comparison (see BENCHMARKS.md) | Compare actual image/text retrieval and missed payoff moments using verified frame-level rights and model provenance; avoid duplicate embedders |
| Faster-Whisper Small | Split speech runtime and model integration | Native Windows CUDA/CPU, word timing, actual authorized dialogue and caption readability |
| Librosa | Existing custom production analyzer; optional 1.0.1 local beat/onset comparator passes numeric and silence tests, Windows wheels resolve | Compare a local licensed/owner-authorized recording benchmark to existing beat/phrase detector; adopt only measured gain |
| Demucs | Not integrated; upstream weights research-only, archived Windows compatibility gap | Compare local authorized stem separation and dialogue/ducking against unseparated playback; measure intelligibility, artifacts and true peak |
| SAM 2.1 Hiera-Tiny | Optional research only: verified CPU paired mask trials found good known-target improvements but serious subject recall and centering failures | Prove identity-grounded prompting, subject recall and real motion/occlusion stability against existing mask models, native GPU resources and clean fallback. Do not default-enable |
| Depth Anything-class model | Optional research only: official Small (24.8M, Apache-2.0) completed CPU sensor-supervised relative order test; ambiguous pair eligibility remains unsafe. Larger V2 relative weights CC BY-NC 4.0 | Compare true moving-subject occlusion and rendered clean-vs-depth treatments, with identity/mask support and native GPU resources. Do not use rank/margin or two-frame stability as sole effect gate |
| RIFE | Optional trusted local executable + startup interpolation check; CPU DIS fallback | Real decimated-frame holdout, warped subject/text artifacts and GPU latency vs DIS |
| Real-ESRGAN | Visual-only ground-truth comparator implemented; exact weight rights/digest and Windows dependency compatibility unresolved, no model loaded | Match low-resolution source against original held-out detail; measure distortion of faces/text and no invented genuine detail |
| ModernGL / GLSL | Existing bounded CPU OpenCV compositing/animation engine, no full GPU shader engine | Implement validated bounded shaders/layers where actual rendered craft improves; test equal durations, stable aspect, mask edges and GPU budget |
| Blender | Not integrated | Optional controlled 3D compositions only where an objective visual limitation warrants it; test output, timing, memory and recovery |
| FFmpeg + NVENC | FFmpeg real render/decoding and GPU encoder probing; CPU hosted pilots passed | Same-master NVENC vs libx264 comparison on the owner's RTX, 1920x1080/60fps standard and explicit 1080x1920/60fps portrait frame count, quality, wall time and peak resources |
| SQLite | Durable jobs, trial reports, references, checkpoints and local metadata indexing | Fault injection, transaction integrity and privacy |
| FAISS CPU | Exact normalized-vector top-three matches 400/400 versus NumPy at 22–50,000 vectors; no meaningful scale gain for current use | Keep NumPy exact for opt-in metadata review; revisit indexes only if measured corpus scale and latency warrant it; preserve measured-prior boundaries |

Additional existing tools: OpenCV, NumPy/SciPy, Pillow, Torch/CUDA, ONNX
Runtime, YuNet/SFace and optional controlled face-recognition assets,
MediaPipe, Windows prerequisites, GitHub managed version supervisor. None
of the optional models listed as candidates are considered deployed merely
because a plan names them. Keep one heavy model loaded when possible and
require reviewed weights, compatible lockfiles, no secrets in published
code, no private media or model blobs in GitHub, and verified rollback.

Independent gates: brief/research, clip eligibility and identity, story and
treatment, authorized song choice and sample-accurate sound, visual craft,
actual decoded critic/revision, reliable Telegram/Windows operation and
blind expert preference. Technical tests and popular-edit metadata do not
prove creative superiority. Update this checklist with actual validated
status, not feature count.
