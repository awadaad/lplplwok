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

## Reference observation provenance: byte binding is not cross-decoder calibration

Read-only audit of `e90f87a4cb1cf602af41906c316dc474f07965e6` found
that the 68 bundled works were derived from seven recorded source commits
and 14 validation runs. The visual numeric `measure_clip` implementation
is equivalent across those commits (the late `_sample_start` field affects
still observations, not the numeric features); 64 share the exact same
curated wrapper. The first four legacy censored cadence values already do
not reach the exposed curated pace profile. Source hashes, run IDs and
sampled windows are genuine evidence. The seed contains 58 model-observed
works, 19 with recorded nominal quarter-second still coordinates, and six
supported bounded cadence profiles. None of the 68 stores FFmpeg/ffprobe,
libswscale or OpenCV build identities, selected native stream/original PTS,
SAR, display rotation, or actual input/output color transform receipt.
This does **not** show that any measured work is wrong. It means comparable
cross-decoder numeric extraction has not been independently demonstrated.

`measure_clip` probes coded dimensions, then separately decodes implicit
stream/geometry/color defaults at 10 and 4 fps. Histogram event times and
sample times come from the resampled ordinal, not verified native PTS; raw
stdout alone does not establish a successful, complete native decode.
Long sampled windows use nominal seek offsets. A changed matrix/range,
SAR/rotation, resampling, or library implementation could alter palette,
motion, cut and bounded cadence estimates. In particular, the only measured
lowrider work's median saturation is 35.75163 (the per-window monochrome
classification threshold is 35; the final palette is a window mode), and
some admitted cadence coverages are 0.52222 and 0.54444 (threshold 0.5).
These illustrate finite margins, **not** observed cross-runtime flips.
Future reproduction should independently record exact decoder config and
stream geometry/color/clock/sample identities, then compare actual held-out
silent visual controls across relevant builds before changing a numeric
method or treating old/new extraction as interchangeable. Do not fetch
older sources lacking new independent authorization just to fill a receipt.
The current 68-source seed and legitimate descriptive knowledge are unchanged.

### Narrow future byte-binding review (no decoder/style changes)

Five independently written cache controls failed on the exact frozen source
(0.391 s): same-size/restored-mtime local replacement skipped remeasurement;
mutation inside the local measurement registered a profile under prior bytes;
legacy `build_ref_db` same-name/same-size distinct files measured only one;
legacy mutation registered a result; and a prior unreadable row prevented
successful retry. These use four-byte inert files and mocked `measure` /
`ref_cut_analysis`, **never** media, decoded performance or actual inference.

Fix: local ingestion rehashes each checked path, reserves a finite rotating
fingerprint budget (maximum of 16 or four times the measurement-attempt
budget, bounded by the available paths), and requires the same resolved
source SHA256+stat signature after a new observation before admitting it.
`measurement_byte_binding` describes successful pre/post byte checks only,
not decoder provenance or perfect immunity to a transient change-and-restore
inside a hostile observation. Save it atomically with the measured profile;
older direct imports remain usable but unbound. Historical work records
and their existing aliases remain, even if the currently named file has
changed or is no longer available. A checked path is not a cache hit on
size/mtime alone. `Index.retrieve`/`general_profiles` return stored keys and
compact observations, not source paths. `find_inspiration` aggregates the
stored digest-keyed historical observations without reopening their media.
The bounded scan is therefore for new observations and path association,
not an authorization shortcut for using current source bytes. This index
is not evidence of live file availability. Legacy cut observations are keyed
by actual SHA256 and need the same pre/post source binding. Failed/changed
reads never become successful cached observations. Only when a supplied
source is successfully measured does a matching ambiguous legacy filename/size
row move into preserved `historical_unbound_refs` history (not a second
independent vote); other legacy data is not reclassified or discarded, and
the previous complete cache survives an interrupted replacement. No new
pace, effect, audio or BPM claims, no change to style retrieval arithmetic,
no remeasurement of the seed.

Five original controls now pass, plus three preservation/rotation/no-write
controls. Focused network-denied reference index, cohort, enrichment and
unchanged retrieval/use/domain holdout suite: **38/38 passed, 1.141 s**.
No heavy suite, Windows run, real reference remeasurement, model, music or
cross-decoder visual equivalence claim. Remaining separate call paths:
explicit local study/direct registration without a prior binding, curated
registration after unbound caller measurement, remote licensed visual
metadata IDs, and legacy v1 templates without exact source/runtime receipts.
An observed source mutation check addresses the five specific defects, not
these broader protocol issues or the release's grounded-neighbor repair.
