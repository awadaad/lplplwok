# Program-by-program audit ledger

This complements PIPELINE_AUDIT.md: inventory every directly used program and
model, question whether it improves the final edit, and verify its boundaries,
cost and fallback. "Installed" or "import succeeds" is not "quality validated."
The owner explicitly requires landscape 1920×1080 at 60 fps by default, with portrait opt-in. Quality takes priority over resource savings: use all justified processing and memory, remove only demonstrably redundant work. The original candidate stack is preserved in SOFTWARE_STACK.md; optional
research alternatives are not silently enabled. Evidence below is scoped to
the stated experiment, not the whole editor or all human-quality cases.

| Component and purpose | Question tested / actual evidence so far | Next acceptance question |
|---|---|---|
| Python 3.12 / Windows installer / launch and GitHub | Exact hosted Windows installs, health checks, actual same-slot readiness, status owner and cancellation; package integrity and source manifests. | Exact final release on target OS and GPU; no stale launcher or implicit update failures. |
| Telegram API worker / supervisor | Durable intake, duplicate queue, isolated owner controls, confirmed vs unknown delivery and process shutdown. | Real owner token-free private end-to-end live flow when authorized; measurable stage progress not invented. |
| yt-dlp / YouTube metadata | Real local silent section transport, partial retries only missing, no stale glob, byte binding, access restrictions, no false playlist retrieval. | Authorized external provider availability and exact user intent, not inferred rights; explicit links and B-roll tests. |
| FFprobe + FFmpeg decoder | Byte/source clock, frame geometry, sparse and exact decode, independent output verification. | Actual nonzero-start/VFR source timestamps must match exact picture ordinal; no fabricated timing. |
| OpenCV, NumPy, SciPy | Actual cut, picture/motion, crop, cadence, grade, temporal metrics and compositing controls. | Distinguish rapid action, subtle intentional holds and true duplicate/replayed windows. Test memory at unchanged sample quality. |
| PySceneDetect + dense cut detector | Actual pinned 0.6.7.1 native-frame VFR correction and content-bound cache: 6/6 vs 5/6 VFR hard cuts, six false nominal events removed; stale cache no longer reused. Proposed short expansion rejected on actual false safe-window exclusions. | Extend independent heldout cut/intentional effect benchmarks across real authorized footage; no default short activation without net quality gain. |
| Pillow | Preview and critic picture aspect, padding, duplicate images and exact evidence hashes. | Ensure every model view preserves true frame geometry, chronology and real pixels. |
| YuNet, SFace, optional buffalo_l | Identity gallery must bind actual independently named entity or user image; advisory thumbnail clusters cannot establish identity. Controlled synthetic marker tracking and exact receipt tests. | Real consented independent subjects, lookalikes, pose/occlusion and camera cuts; measure recall and wrongly confirmed people. |
| SigLIP / CLIP / optional aesthetic head / Transformers | Local asset admission and optional feature path; metadata retrieval negatives and held-out relevance; no real face proof from similarity. | Actual visual semantic gain on matched genre/source/action, no duplicate embeddings if not beneficial. |
| Qwen3-VL / Ollama | Exact native 8B Thinking vs Instruct, schema/time/actual source facts and correct vs incorrect order; separate same-model requests are correlated. Actual family story still fails scoped provenance before factual calls. | Correct evidence-bound story and semantic abstention; actual unseen both orderings and independent critic. Verify 12GB VRAM/load serially. |
| Faster-Whisper / CTranslate2 / Silero VAD | Local-only complete model, import/voice detection/worker IPC and explicit missing speech evidence. Identified unchecked invalid word and sentence timestamps in controlled decoded-audio test. | Bound word times to actual decoded source clock, preserve valid words; actual authorized spoken-dialogue recognition, word alignment, GPU/CPU cost and mixed-language recall. |
| Existing beat/phrase and score engine / SciPy; Librosa candidate | Numeric sample clock, audible-window lock logic, exact section identity and zero-array memory tests. | Genuine authorized recordings with independently annotated accents, structural timing and listening comparisons; no invented beats or songs. |
| Demucs candidate | Not deployed; weight and Windows compatibility gate. | Only add if consented stems show perceptible intelligibility and clean transitions vs current source mix with acceptable resources. |
| MediaPipe / optional PP-HumanSeg, RVM / ONNX Runtime | Exact verified asset gate and fallback abstention; no native broad mask benchmark. | Moving subject, overlapping person, hair/edges and temporal mask stability vs precise holdout. |
| SAM2 and Depth Anything candidates | Research controls show cases of gain but known recall/ambiguous-order failures; never default enabled. | Positive identity and temporal occlusion quality, actual native resources and matched rendered benefit. |
| DIS / RIFE | Optional RIFE exact known-middle and loading gate, CPU fallback, no bundled weights. | Real decimated held-out frames, subject deformation, text and motion artifact rate vs DIS. |
| Real-ESRGAN candidate | Not loaded; test harness for held-out detail, weight/Windows gate. | Detail preservation without invented face/text; acceptable latency and VRAM. |
| OpenCV CPU composition / ModernGL and GLSL candidate / Blender candidate | Actual frame-accurate crop, transition direction, captions/title, overlays and story anchors; optional GPU/3D not presumed useful. | Use actual matched rendered visual improvement and stable geometry/alpha/time/resource; avoid effort for effects that don't improve edit. |
| FFmpeg encoder / NVENC / torch CUDA | Native RTX3080Ti actual 1080p60 landscape and portrait encoder probes; actual host decoded outputs; audio-only QC removes redundant video decode with identical metrics. | Native exact final full job with GPU/CPU fallback, resource peaks and frame/bitclock consistency. |
| SQLite / exact NumPy retrieval / optional FAISS | Durable trial, queue, identity/technique evidence and checkpoint; FAISS exact 400/400 top-3 parity, no measured benefit for present corpus. | Larger lawful reference set, diverse actual independent genres, transaction/fault recovery; choose index if real speed benefit. |
| psutil, requests and system subprocesses | Scoped process control, bounded network timeouts, current installed model and GPU info, exact native probes. | Full end-to-end time/RSS/VRAM by stage on target, not attributing system RAM to the editor alone. |

For any directly used dependency not listed here, add its concrete purpose and
actual call path before declaring the audit complete. For each stage keep a
baseline, specific failure, fix, held-out negative controls, actual measured
result and unresolved acceptance evidence. The final gate remains independent
human preference on matched real authorized sources, not a feature count.
