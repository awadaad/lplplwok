# Benchmarks

## Blind preference: panel stress tests (simulations only)

On 12 independent case slots with three genres and three matched editor IDs, a simulated 10/12 win (one-sided exact p = 79/4096) passes the old arithmetic but ties one editor 2/4. The new panel arithmetic rejects it. A second fixture chooses A on all 72 ballots: counterbalancing yields zero strict case wins. The real media-path check uses synthetic portrait video and decoded silence; a silent track cannot satisfy a sound brief. No human editors or reviewers participated, no musical comparison was run, and these regression checks do not measure EditorAI's taste.

Reproduce with README.md commands. Tests used Linux, Python 3.12.14, NumPy 2.2.6, OpenCV 4.12.0.88, FFmpeg CPU encoding and no NVIDIA device. The container memory limit was 8 GiB. No Windows, model or human trials ran.

## Synthetic pipeline

benchmark.py creates an 18-second 480 × 270 test pattern and 48 kHz decaying tone pulses every half second. It runs the real montage path twice with a six-second brief, seeds 0 and 1, offline diagnostic settings, 30 fps and Telegram preview generation. Temporary outputs are removed. A repeat warning on the second candidate triggered a replacement and rerender. Both final ranks tied and the first candidate won.

| Measurement | First | Second |
|---|---:|---:|
| Decoded frames | 180 | 180 |
| Absolute target duration error | 0 ms | 0 ms |
| Audio/video decoded duration difference | 16 ms | 16 ms |
| Samples above full scale | 0 | 0 |
| Engine loudness | −10.6 LUFS | −10.6 LUFS |
| Engine true peak | −1.9 dBTP | −1.9 dBTP |

Independent shot rounding previously produced 179 frames on the second trial. The 16 ms stream duration difference is not a measurement of perceptual sync. Silence, frozen frames and clipping checks cannot establish emotional impact. Results may vary with codec and dependency versions.

## Timing and integrity

Ten unittest cases cover offline bot pairing and executable rejection, cumulative boundaries, constrained event remapping, detector plumbing, malformed model responses, ranking, corrupted model layers, reference inventory and an encoded marker. The marker moved from 0.55 source seconds to output frame 30 at 60 fps. The decoded AAC peak occurred at sample 24,000 at 48 kHz. This tests known anchors, without semantic recognition.

## Reference data

reference_benchmark.py trains the existing 25-neighbour transition estimator on 56 complete edits and evaluates the remaining edit, cycling through all 57. Top-one accuracy weighted by cuts was 865/2,224 (38.89%) against 793/2,224 (35.66%) for the training majority. Adjacent labels matched in 955/2,167 pairs (44.07%). The older code's negative relative result had no matching protocol available. These results concern estimated labels. Some input features are themselves measured around the transition, and creators may recur across folds.

## Human evaluation gate

Use licensed unseen footage grouped by creator and subject. Commission equally briefed human edits. Randomize and conceal provenance, counterbalance order and match playback conditions. Collect pairwise preference, replay intent and timestamped defect ratings with multiple independent viewers per pair. Pre-register exclusions and sample sizes, report uncertainty clustered by brief and viewer, and keep the final set out of tuning. Separately annotate ball contacts, occlusions, mask edges and music accents to measure absolute event error, interpolation defects, tracking drift and mask jitter.

## 9.25 Orbit comparison

The [reproduction guide](evaluation/README.md) specifies the frozen baseline, original generated media and offline Telegram command. The runs each used two full candidates and selected seed 0. Both masters contain eight seconds of H.264 and AAC, 240 frames and no decoded duration mismatch. The same 11.119 s source moment opens both. The new ranking retained it. The changed opening comes from removing the fade into an immediate musical attack.

| Measure | 9.24 | 9.25 |
|---|---:|---:|
| Dark frames among the first six | 5 | 0 |
| Mean spatial luma SD in first 200 ms | 13.21 | 63.06 |
| Cuts within one frame of a known drum accent | 6/6 | 9/9 |
| Distinct interior drum accents with a cut | 6/15 | 9/15 |
| Median absolute pixel change at cuts, 8-bit luma | 142.80 | 44.21 |
| Final shot duration | 2.433 s | 1.500 s |
| QC repeat / frozen warnings | 0 / 0 | 0 / 0 |

measure.py rounds cumulative timeline boundaries to output frames and compares them with the synth generator's kick and snare times. The editor never sees the event file. Alignment describes planned frame boundaries relative to the input score. It does not measure ball contact, mixed-output latency or the visual apex of a transition. The small mean timing difference follows from adding three exactly aligned cuts. Both alignment rates are 100%. More accents are used, with no demonstrated improvement in timing precision.

A dark opening frame has mean grayscale value below 10 on a 0–255 scale. Median cut change compares the decoded frames immediately before and at each boundary. Darkness and brightness changes are engineering observations. Smaller changes or more cuts need not improve viewer preference. No votes were collected.

Sixteen unit tests passed including timing, opening scoring, transition pairing, holdout tamper detection and a simulated three-way ballot test. The six-second offline render and the 57-reference benchmark also passed. The two-way pilot used actual encoded videos. Its form JavaScript passed a syntax check, and dummy ballot data was discarded.

## 9.26 critique and repair

All tests used original generated graphics and audio, CPU rendering and offline Telegram transport. Orbit is a development fixture. No held-out case was re-edited. The seven design-chat references were not available as video files in this workspace. No person evaluated these outputs in a blind study.

| Same-music treatment | Shots | Opening | First source time | Mean join penalty |
|---|---:|---:|---:|---:|
| A, immediate | 10 | 0.50 s | 11.12 s | 0.3659 |
| B, anticipation | 9 | 1.00 s | 21.10 s | 0.5350 |
| A with one clean cut | 10 | 0.50 s | 11.12 s | 0.2974 |

A and B use identical 384,000-sample Pulse excerpts per channel and different source timelines. Seed 0 won the initial comparison. At 5.000 s, the zoom coincided with a strong attack but obscured the subject. Removing it reduced the local detail-loss proxy from 0.660 to 0.069 and the local penalty from 0.7275 to 0.0979. The rendered audio hash was unchanged. Each delivered master has 240 frames and no repeated or frozen shots flagged by QC. A smaller penalty indicates less measured obscuration, not an artistic verdict.

The plain subject test sent Orbit 8s fast without an attached track. It selected Overdrive, locally composed from original oscillator and noise signals. A dip at 3.067 s was removed after the penalty fell from 1.3509 to 0.2244. An independent re-composition matched the selected excerpt hash. All seven windows of the final decoded AAC exceeded 0.62 normalized correlation. The explicit Pulse run also passed. Disabling the composer produced a non-silent effects-only master at −10.6 LUFS. It was marked degraded and failed waveform verification as intended.

FFmpeg 7.1.5 reproduced the timing defect on a separate eight-second test pattern with AAC and three fixed B-frames. The legacy shortest-stream cutoff yielded 239 decoded frames and removing it yielded 240. This reproduces the symptom without revising the historical Tide result.

The 19 unit tests include simulated regressions and negative audio controls. The original two-candidate six-second benchmark passed with 180 frames each. The unchanged reference benchmark reproduced 865 correct labels versus 793 for the majority baseline.

## 9.27 managed updates

Python 3.12 Linux discovery ran 30 tests including 11 updater tests. Run python -m unittest discover -s tests. The synthetic version tests substitute provisioning and startup. No creative improvement is claimed.

## Publication tooling after 9.27

Run python -m unittest discover -s tests -p test_publication.py for disposable Git tests. These exercise the command parser and real Git transactions with substitute GitHub metadata and gate outcomes. The full clean release check runs the actual scanner and render suite separately.

## 9.28 installation recovery

The 9.27 menu reproduced two FileExistsError failures and incorrect sign-in advice without selection.json. The corrected Python entry point preserved both directories, installed 9.27 and 9.26, rolled back and retained a disposable data marker. Removing FFmpeg from PATH failed doctor without changing the saved selection. Run python -m unittest discover -s tests -p test_updater.py for failure injection.

## 9.29 Telegram supervisor

Run python -m unittest discover -s tests -p test_supervisor.py. Disposable tests simulate owner pairing, automatic setup boundaries, startup, upgrades, pinned restarts, invalid inputs, callbacks, replay, busy workers and failures. Separate CPU tests launched the actual 9.27 and 9.28 runtimes and exercised pin, rollback and latest using a substitute Telegram transport.

## 9.30 Windows installation and startup

The Windows x64 CPython 3.12 binary-only pip dry runs separately resolved windows.txt and speech.txt. Windows-target uv resolution included platform markers and confirmed one OpenCV distribution and one ONNX distribution per relevant environment. The cu124 index supplied Torch 2.6.0 and torchvision 0.21.0. Reproduce in a disposable checkout with

    python -m pip --isolated install --dry-run --ignore-installed --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312 -r windows.txt
    python -m pip --isolated install --dry-run --ignore-installed --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312 -r speech.txt
    uv pip compile --python-platform x86_64-pc-windows-msvc --python-version 3.12 --only-binary=:all: cuda.txt --default-index https://download.pytorch.org/whl/cu124
    python -m unittest discover -s tests -p test_install.py

Two fresh Linux virtual environments separately installed windows.txt and speech.txt, excluding CUDA Torch. Both passed pip check. The vision test imported MediaPipe, OpenCV, scikit-learn, Transformers, scene detection and GPU ONNX Runtime and evaluated a generated Add graph on CPU. The CUDA provider appeared in the list. Actual CUDA execution remains unverified. The speech test ran Faster-Whisper voice detection on one second of synthetic silence. Linux doctor and editor self-test passed. A redirected 300-second quiet fixture emitted a heartbeat at 15 seconds and stopped on SIGINT. No human footage or account credentials were used for these tests.

## 9.32 Windows speech repair

The Windows CTranslate2 4.6.0 import uses pkg_resources. In an isolated test of that import block from the Windows wheel, setuptools 84.2.1 failed and 80.9.0 passed. Pin 80.9.0 in the speech environment. Keep real voice detection mandatory and identify import and inference failures separately. Windows native execution remains unverified. If already paired, launch the extracted 9.32 start_editor_bot.bat directly. Earlier unpinned speech environments may still fail.

## 9.33 song picker

Run python benchmark.py --automatic for offline motion, music selection, two candidate renders and waveform checks. Generated MP3 tests simulate provider responses and exercise decoding, cached reuse and tamper rejection. At seed 42 the eight-second fast football brief chose Ember at 16.23 seconds. Slow emotional chose Relay at 5.16 seconds. This is a functional comparison, not a preference study.

## 9.34 song timing and Telegram progress

Run `python benchmark.py --timestamp` to generate a deterministic pulse and noise track. At 3.129 s the expected sample is 150192. The initial local render had 96 samples of limiter delay. With latency compensation both six-second candidates and the re-encoded preview measured zero offset at all seven windows. The test allows one sample. Production exact requests require four strong matches within 1 ms. The local historical reference benchmark measured 865 correct nearest-neighbour labels across 2224 cuts from 57 edits. It does not evaluate music quality. The published package excludes those references.

## 9.35 Windows administrator launch

The local Windows launcher requests standard UAC elevation before starting the supervisor. Existing installations require the new extracted launcher. Tests simulate the Windows API, cancellation, reentry, profile mismatch and paths containing spaces. Native UAC and DPAPI access after elevation require Windows validation. Elevated processes have broader access to the PC.

## 9.36 console pause protection

Extract the full 9.36 ZIP once and use its start_editor_bot.bat. Engine updates leave the launcher unchanged. Normal and elevated Windows launches disable QuickEdit for the session, restore the original console mode on exit and send progress to a separate thread. A paused display may skip older messages. Use /status in Telegram to check the current step. The worker and installer subprocesses run without an attached console. Pairing remains interactive.

Linux tests simulated Windows console flags and a blocked writer with 500 updates. Native Windows behavior remains unverified. Closing the window, Ctrl+C, operating system suspension and sleep can still interrupt work.

## 9.37 background operation and model recovery

The worker test used generated video and a simulated Telegram request, forced ValueError in model verification, rendered two candidates and reached sendVideo with a warning. Model tests simulate a completed pull and a repeat attempt with a corrupt layer, verify successful pinning, and reject a changed tag. Windows process flags and the owner stop path are tested with mocks. No live Telegram or Windows session was used.

## 9.38 Ollama manifest compatibility

Follow Ollama's active manifests-v2/ollama.com path before legacy names. A compatibility anchor can differ from the API digest. Keep existing pins, check the selected manifest and verify local child manifests and layer contents. Test fixtures cover different legacy and active bytes, a corrupt layer, and missing or modified referenced manifests. Native Qwen inference remains unverified. A 9.37 launcher can update the engine without replacement. Check /versions and /diagnostics after a new edit.

## v10 experiment 1 — intent and selection

Base e59aca5 on Linux, CPython 3.12.16, NumPy 2.2.6, OpenCV 4.12.0 and
FFmpeg 7.1.6 with libx264. 121 tests passed. The reference smoke test
used six synthetic records (240 cuts). The regular and --timestamp
benchmarks passed with one preview after selection. The latter verified
the preview at source sample 150192. The final opening change was tested
on Orbit, plus the unit suite.

Generate Orbit once with python evaluation/fixture.py KIT. Set
EDITOR_REPLAY_BRIEF to "/local 1 8s aura edit from start". From this branch run
python evaluation/replay.py BASE KIT before and python evaluation/replay.py . KIT after,
where BASE is the unmodified checkout. Run python evaluation/measure.py KIT/accents.json before after.
The Telegram transport is intercepted. Both candidates use the same local track.

| Selected output | 9.40 | Branch |
|---|---:|---:|
| Seed | 1 | 0 |
| First source time in seconds | 21.100 | 11.119 |
| Cuts within one frame of a known drum accent | 7/8 | 7/8 |
| Mean cut error in ms | 29.79 | 29.79 |
| Dark frames in first six | 0 | 0 |
| Decoded frames at 30 fps | 240 | 240 |
| Preview stages logged | 2 | 1 |

An intermediate version had five dark opening frames. Removing the default
fade on immediate attacks for aura and hard briefs corrected that case.
Deferring preview encoding alone left the intermediate master byte-identical.
Both final masters verified the soundtrack and had zero decoded duration gap.
Timing did not improve. This generated 640x360 flight sequence tests plumbing,
not face recognition, taste or preference. No live Telegram, Windows, NVIDIA,
Qwen, speech model or human trials ran. Visual voting tests used mock responses.

## T1 — source timing

125 tests passed on Linux CPU after fixing nonzero shot offsets. The six-reference
synthetic smoke run and offline render completed. Compare with 0bafb55 using the
previous Orbit protocol. For 360x640 set EDITOR_REPLAY_BRIEF to
"/local 1 8s aura edit vertical from start" with the new replay script for both.
One previously rejected anchor was recovered in the alternate landscape candidate.
The landscape winner was byte-identical. Both vertical winners had 240 frames,
7/8 aligned cuts, no flagged repeats or freezes, and six dark opening frames.
Visual inspection found the craft frequently outside the crop, including the opening.
The technical metrics missed this. No real media or GPU validation.

## V1a — vertical Orbit replay

See evaluation/README.md for the matched source and track protocol against
f397353. 129 unit tests passed on Linux CPU. Reference smoke used six generated
records. The offline two-candidate benchmark passed. In both 360x640 replays,
240 frames decoded, 7/8 cuts were within a frame of an accent, the soundtrack
excerpt matched, and decoded audio and video durations agreed.

| Observation | T1 | V1a |
|---|---:|---:|
| Selected seed | 1 | 0 |
| First six frames below mean luma 10 | 6 | 0 |
| Frames with a bright central patch | 98 | 232 |
| Same measure in first second | 9 | 30 |

An intermediate tracker rejected an entire shot for one abrupt movement, scoring
171 frames. Splitting sustained tracks restored the ending. Decoded samples showed
the craft much more often. Some wing tips still leave the frame. The patch test
can be fooled by unrelated light. Different candidate selection, grades and
shot lists prevent isolating the tracker effect. No measured improvement in
beat timing or human preference. No native Windows, NVIDIA or live model test.

## C1 and I1 — wide reveal vs 66caf73

137 unit tests passed on Linux CPU. The six-reference synthetic test and
offline benchmark passed. For the portrait replay described in evaluation/README.md
both versions selected seed zero with identical source windows and identical
decoded audio hashes. Both masters contained 240 frames at 30 fps. Cut frames
were 15, 30, 47, 75, 107, 120, 143 and 167. The bright-core count stayed at
232/240, including the first 30 frames. No repeated or frozen shots flagged.

The first version sliced through the craft and placed the peak between drums.
The final version expands the framing continuously over a diffuse backdrop,
using a measured attack. Scheduled peak frame 90 matched the 3.000 s drum.
At that timestamp the rendered wide view showed both wings where the previous
crop clipped them. This is a generated sequence and a single style. It tests
the animation and timing only. Artistic preference and GPU performance remain
unmeasured. No real Telegram credentials or downloaded media were used.

## C2 and V1b — paired camera checks

Linux x86-64 CPU, Python 3.12.16, OpenCV 4.12, NumPy 2.2.6, FFmpeg 7.1.6,
libx264. All 150 unit tests, the six-reference synthetic test and the
two-candidate offline benchmark passed. The frame-tail test decoded 240
frames on the current path and 239 on the legacy path.

Three fixed two-second Orbit shots used the same generated music, source
windows and push-in, with a cue at 0.500 s. Each file decoded to 60 frames
at 360×640. The decoded audio hashes agreed across all conditions.

| Source start | Camera choice | Observation |
|---|---|---|
| 12.25 s | Clean | All three probes already fit. The MP4 matched the disabled effect byte for byte. |
| 3.00 s | Medium | At the peak, estimated rectangle coverage rose from 71.8% to 100%. Both wings were visible in the rendered frame. |
| 1.00 s | Clean | The bright center patch appeared in 11/60 frames on 46e2f12 and 60/60 after limiting tracking to this shot. The MP4 matched the new disabled control. |

The boundary result also held with the effect disabled on both revisions.
It isolates the tracker change. An intermediate version lost the center of
a slower subject in the full replay. Accounting for crop width and rejecting
jitter restored the framing in decoded samples.

For the full simulated Telegram replay, both current settings selected seed 0
with matching source windows, decoded audio and cut frames. Each master had
240 frames, 7/8 cuts within one frame of an accent, 232 bright center frames
and no flagged repeats or freezes. The medium pullback peaked at frame 90,
3.000 s. Its peak estimate was 82.3% clean and 100% with the panel. In the
unselected seed, quality control replaced a source window only with the
effect disabled. Exclude that pair from direct camera comparisons.

The estimates use rectangles before final effects. The center patch count
is a separate Orbit-only decoded brightness check. These development cases
provide no evidence of real-world identity accuracy or human preference.
Windows, CUDA, live Telegram and real model inference remain untested.

## V1 — Transit against 1873647

Linux CPU with Python 3.12, OpenCV 4.12 and FFmpeg 7.1.6. The 156 unit
tests, reference smoke, offline benchmark and fixed Orbit comparisons passed.
See evaluation/README.md for the Transit commands. The four generated 3 s
scenes used seed 73, 30 fps and 540×960 output. Error is mean horizontal
distance from frame center in percent of portrait width. It can exceed 100
when the target is outside the crop.

| Scene | Clear frames | Previous error | V1 error | Fully outside before / after |
|---|---:|---:|---:|---:|
| Night | 90 | 52.77 | 0.51 | 33 / 0 |
| Day | 90 | 5.11 | 0.25 | 0 / 0 |
| Overpass | 66 | 78.88 | 0.62 | 33 / 0 |
| Viaduct | 68 | 128.37 | 0.59 | 52 / 0 |

All 360 frames registered. Exclude 46 partially or fully obstructed frames.
The first stable recovery started on the first fully exposed frame in both
V1 cases. The previous tracker never recovered on Overpass and took 67 ms
on Viaduct before losing the car again. These are development examples.
The initial short-cut replay still showed empty road, which prompted
scene-level reuse. The separate simulated Telegram run exercises two
candidates and preview delivery. No native Windows, NVIDIA, live Telegram,
real footage or human preference evaluation.

## D1 — creative briefs

Linux CPU, Python 3.12.16 and libx264. Use isolated EDITOR_DATA and the
generated Orbit and Transit assets from evaluation/README.md. Reproduce in a
POSIX shell with fresh output directories.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    python evaluation/fixture.py ../fixture
    python evaluation/transit.py generate ../kitV1
    python evaluation/replay.py . ../kitV1 ../D1transit
    EDITOR_REPLAY_MIXED=1 python evaluation/replay.py . ../kitV1 ../D1final
    EDITOR_REPLAY_BRIEF='/local 1 8s aura edit vertical from start' python evaluation/replay.py . ../fixture ../D1orbit

162 tests passed. The synthetic reference benchmark produced 198/240 correct
nearest-neighbor classifications and 161/240 majority matches. The offline
benchmark completed two renders. Optional vision and speech models were unavailable.

| Replay | Presets across trials | Selected trial | Selected shots | Portrait dimensions |
|---|---|---:|---:|---|
| Transit hard | velocity both | 1 | 10 | 540 × 960 |
| Transit dark cinematic aura, no flashes | aura and dark palette both | 2 | 9 | 540 × 960 |
| Orbit aura | aura both | 1 | 9 | 360 × 640 |

Each selected export had 240 frames and eight seconds of audio and video
according to ffprobe. All six trial soundtracks passed verification. The
hard replay repaired an unplanned source cut on its second trial. The mixed
replay checks both timelines for flash and dip transitions and verifies matching
excerpt hashes. Synthetic inputs and intercepted Telegram delivery test routing
and rendering only. Human preference, photosensitivity, online sourcing and
performance on the owner's PC remain untested.

## D1 follow-up, A1, Q1 and P1

Linux x86-64, Python 3.12.16, CPU libx264. Use isolated temporary data.
The test suite passed 169 tests. The synthetic reference benchmark got
198/240 nearest-neighbor and 161/240 majority classifications. The normal,
timestamp and automatic music benchmarks passed. The timestamp preview
matched at all seven points with zero sample delay.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    python benchmark.py --timestamp
    python benchmark.py --automatic
    EDITOR_PROFILE=1 EDITOR_REPLAY_MIXED=1 python evaluation/replay.py . ../kitV1 ../advTransit
    EDITOR_PROFILE=1 EDITOR_REPLAY_BRIEF='/local 1 8s aura edit vertical from start' python evaluation/replay.py . ../fixture ../advOrbit

Reuse the generated D1 assets. These runs overlapped other tests and renders.
Timings describe this run only. Both jobs rendered two 240-frame candidates,
verified both soundtracks, tested a revision and produced a preview. Both
comparisons were outside the technical tolerance. No live visual model ran.

| Fixture | Job seconds | Inclusive render seconds | Sampled peak tree RSS MiB |
|---|---:|---:|---:|
| Transit | 76.594 | 53.822 | 659.2 |
| Orbit | 67.529 | 35.011 | 464.7 |

The initial profiling attempt hit the offline guard when processor discovery
tried to spawn a system utility. Architecture and logical thread count now
use local calls. NVIDIA telemetry was unavailable. The Windows probe parser
and missing tool path have simulated tests. No Windows timing or VRAM claim.

AccentTests uses 24 seeds at each of 16 and 48 kHz. Compare the same input
against studio/momentum.py at 3a0b3a3. Sustained harmonic false triggers
fell from 48 to zero. Both detectors matched 144 of 144 decaying drum events
within 35 ms. This controlled case does not measure real singing, fast rolls
or dense mixes. BlindReviewTests uses mock replies for swapped images and
evidence, refusals, fixed-position votes, missing models and timeouts.
Independent human agreement remains unknown.

## Shot repair selection

On Linux with Python 3.12.16 and CPU FFmpeg, 170 unit tests passed.
The reference benchmark returned 198/240 nearest-neighbor and 161/240
majority matches. The standard synthetic render benchmark completed.
The repair regression tests check improvements, unchanged results and newly
introduced defects. Detected defects remain heuristics, not human judgments.

## Candidate failure recovery

On Linux, Python 3.12.16 and CPU FFmpeg, the recovery regression simulates
an I/O failure after a complete first candidate and verifies that the output
is retained and the error type is journaled. It separately verifies that
cancellation propagates. The full suite passed 171 tests. The reference and
synthetic rendering benchmarks also ran.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_MIXED=1 python evaluation/replay.py . ../kitV1 ../resilience-replay

Failures before any complete candidate, process crashes and hardware errors
still require separate recovery and testing. This is not a Windows or live
Telegram result.

## Grounded direction, subject routing and renamed repository

Tests ran on Linux with Python 3.12.16 and CPU FFmpeg. The local model and
online retrieval were simulated. The fixture footage and score were generated
by the project. Reproduce with fresh generated Transit and Orbit directories.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_AUTOFORMAT=1 EDITOR_REPLAY_DIRECTOR=1 python evaluation/replay.py . ../kitV1 ../creative-director-final
    EDITOR_REPLAY_AUTOFORMAT=1 EDITOR_REPLAY_SEARCH_SUBJECT=object python evaluation/replay.py . ../kitV1 ../creative-object
    EDITOR_REPLAY_AUTOFORMAT=1 EDITOR_REPLAY_SEARCH_SUBJECT=unknown python evaluation/replay.py . ../kitV1 ../creative-unknown
    EDITOR_REPLAY_BRIEF='/local 1 8s hard edit from start' python evaluation/replay.py . ../fixture ../creative-landscape

The direction replay supplied a mock model response, verified a single call
and checked that both candidates used its preset and palette. Object and
unknown-source replays intercepted search, checked identity-reference routing
and required an unverified warning in the video caption. Each produced two
candidates with verified soundtracks and an eight-second, 240-frame portrait
export. The explicit-landscape replay exported 640 × 360. The portrait fixtures
exported 540 × 960. The default does not establish that the subject, creative
direction or song suits a real clip.

Model schema tests reject invalid tile indices, non-finite scores, duplicate
labels and invented subject splits. Tests include simulated cancellation and
conflicting responses. Updater and publisher tests use disposable local Git
repositories and simulated public/private metadata. They do not prove a
Windows launcher can connect or that a model gives good creative advice.

## Durable queue

Linux, Python 3.12.16 and CPU FFmpeg. The full suite passed 190 tests. A
subprocess test killed the real bot worker during a simulated running job
with another job queued, then restored both in order and drained them. Other
tests cover a stale marker, duplicate claims, cancellation completion,
unserializable data and storage failure. These tests use disposable local data.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_WORKER=1 EDITOR_REPLAY_MIXED=1 python evaluation/replay.py . ../kitV1 ../durable-worker-final

The worker replay sent one simulated Telegram preview, cleared the journal
after completion and produced a 540 × 960 video with 240 frames and eight
seconds of audio. Both candidates' soundtracks passed verification. The
subprocess test killed a process, not the computer. Native Windows shutdown,
disk failure, Telegram delivery and the supervisor acknowledgement gap remain
untested.

## Preview upload retry

Linux, Python 3.12.16 and CPU FFmpeg. The full suite passed 196 tests.
Six focused outbox tests cover persistence, bounded retry, a missing file,
corrupt metadata, recipient authorization and eventual simulated success.
The transport is simulated, with no Telegram credentials.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_WORKER=1 EDITOR_REPLAY_MIXED=1 EDITOR_REPLAY_RETRY=1 python evaluation/replay.py . ../kitV1 ../delivery-verified

The worker replay rendered two candidates, simulated one failed preview upload,
restored the saved preview after temporary work cleanup and delivered it on
the next simulated attempt. The outbox was empty afterward. Both soundtracks
were verified and the final video contained 240 frames. A real network outage,
Windows filesystem failure and lost server acknowledgement remain untested.

## Telegram handoff acknowledgement

Linux, Python 3.12.16 and CPU FFmpeg. The full suite passed 201 tests.
The supervisor tests simulate an engine failure before acknowledgement and
verify the saved offset stays unchanged. A second test saves a real queued job,
simulates a lost worker acknowledgement, replays the same update and checks
that exactly one queued job remains. Journal tests cover replay after job
completion, separation by bot ID, and rollback if job insertion fails.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_WORKER=1 EDITOR_REPLAY_MIXED=1 EDITOR_REPLAY_RETRY=1 python evaluation/replay.py . ../kitV1 ../dispatch-worker

The combined simulated worker replay rendered two candidates, retried a failed
preview upload and verified both soundtracks. The final video had 240 frames.
These tests do not establish native Windows or real Telegram behavior. Incomplete
albums, option-only messages and legacy launchers retain separate recovery gaps.

## General subjects and generated text

Linux, Python 3.12 and CPU FFmpeg. The full automated suite passed 209 tests.
The following replay uses simulated Telegram and a fake local model, with the
normal editing pipeline and generated fixture media.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_AUTOFORMAT=1 EDITOR_REPLAY_DIRECTOR=1 EDITOR_REPLAY_TITLE=1 EDITOR_REPLAY_WORKER=1 python evaluation/replay.py . ../kitV1 ../captions-clean

Both candidate soundtracks passed verification. The selected portrait output
contained 240 frames and eight seconds of video and audio. The fake model was
called once for title suggestions across both candidates, and an unsupported
number in its response did not appear in the simulated preview caption. These
checks do not establish factual accuracy for nonnumeric claims, transcription
accuracy, real model behavior or creative quality on real footage.

An exploratory subject-visibility preference was compared against the same
synthetic car fixture before the subject-role routing correction. Both runs
selected the same source spans, so the preference and its temporary test harness
were removed. This observation does not establish how visibility scoring would
perform on real footage or with the corrected routing.

## Windows prerequisite bootstrap

The full suite passed 215 tests on Linux. Offline tests simulate tool discovery, WinGet arguments, success,
failed installation, a missing ffprobe, incompatible Python and a timed-out
probe. They do not execute WinGet or install software. No native Windows test
was available for this checkpoint.

## Candidate recovery

Linux CPU, disposable local data and simulated Telegram. The suite passed 221 tests. Focused tests cover
first and middle failures, all attempts failing, a failed optional repair and
cancellation. The injected-failure replay intentionally raises an OSError
before the first candidate render and lets the second candidate render normally.
The second candidate was selected and a preview was sent through simulated transport.

    python -m unittest discover -s tests
    python reference_benchmark.py
    python benchmark.py
    EDITOR_REPLAY_AUTOFORMAT=1 EDITOR_REPLAY_DIRECTOR=1 EDITOR_REPLAY_TITLE=1 EDITOR_REPLAY_WORKER=1 EDITOR_REPLAY_FIRST_FAILURE=1 python evaluation/replay.py . ../kitV1 ../candidate-failure-replay

The model and Telegram transport are simulated, and source footage is generated.
This does not validate real Windows, GPU failures or human artistic preference.

## Local v10 pilot

Linux, Python 3.12. Run `python -m unittest discover -s tests` and `python reference_benchmark.py`. Five pilot tests exercise initial pairing, existing binding and pin preservation, tampering, installation failure, lock exclusion and check-only operation with simulated dependencies and Telegram.

A disposable Linux harness substituted a virtual environment using existing packages for network installation. The first attempt lacked system dependencies for requests. Including the installed system packages fixed the fixture. The real pilot check then passed pip check, doctor, self-test and benchmark.py (two synthetic renders, 180 frames each). The actual engine bridge started, acknowledged an empty poll and drained cleanly. The harness used no Telegram credentials and was not retained. On Windows run `py -3.12 -I -B pilot.py --check` to exercise native provisioning. This test does not measure creative quality.

## Core source evidence checkpoint (Linux, Python 3.12)
- The focused director tests assert that a mixed-quality clip and model-excluded
  group remain available, distinct clips survive, and byte-identical copies are
  consolidated. Missing identity samples, out-of-bounds windows and unsafe
  neighbor extensions are rejected. These are logic tests, not human ratings.
- The offline synthetic two-candidate run rendered 180 frames per candidate,
  verified the pulse track and selected a cut with no flagged black, frozen,
  flashcut, soft or repeated shots. A synthetic reference classifier smoke
  test exercised 240 cuts; no inference on real reference edits is claimed.

## Grounded narrative direction
Run `python benchmark.py --story-fixture` (three synthetic test patterns,
nonmusical pulse fixture, controlled model reply, actual render, no network).
Before reserving anchor windows and protecting eligible anchors from purely
heuristic similarity replacements, the selected candidate retained only one
of three intended moments. After the fix, the selected candidate retained all
three, verified the audio and decoded 180 frames with no flagged QC defects.
This is a controlled narrative-wiring test, not a taste or real AI benchmark.

## Reference index
`python -m unittest discover -s tests -p test_references.py`: 8 tests.
5,004 synthetic metadata records; creator-diverse query results; index under
8 MiB; different sources remain distinguishable; local duplicates measured
once; permitted visual-only sample reused from compact profile. An unlicensed
record never enters the sampling path. All online metadata/sampling mocked;
no external music or third-party media retrieved. No creative-quality claim.
A real silent synthetic video also exercises decoded motion/cut measurements
and compact storage without raw frames. The owner-taste blend test ensures
the original examples do not override relevant measured evidence indefinitely.

## Windows narrative regression follow-up
The initial native Windows runs passed installation, ordinary synthetic render,
17 director tests and 8 reference tests, then failed the stricter narrative
fixture: selected hook/payoff survived but resolution was replaced. The control
used hue variants of identical source patterns; luma duplicate detection
correctly reported repeated pictures. Repeat QC now records both endpoints
and prefers replacing an unanchored counterpart; hard defects and genuinely
conflicting anchors can still require replacement. Candidate frame sampling
and per-phase cards are source-diverse. The positive control now uses three
independently moving patterns, and the Linux selected render retains all three
anchors before and after repair with no flagged QC defects. This does not
assert that anchors must survive genuine defects on arbitrary footage.

## Authorized soundtrack checkpoint
`python benchmark.py --automatic` now tests two existing nonmusical calibration
recordings (one retimed copy), no external audio or synthesized music. The
Linux run auditioned both, retained the selected sample excerpt for alternate
cuts, independently decoded 180 frames and verified the soundtrack and A/V
duration. Named track tests reject missing/ambiguous names, test precise
offsets and deduplicate matching bytes. Older original-score results above
are historical, not reproducible by reconstruction.
`python benchmark.py --timestamp` also passed on Linux: 3.129 seconds equals
150,192 samples at 48 kHz, with zero measured delay across seven windows in
both master and preview. Remote video-only selection is checked with a mocked
transport; no network audio retrieval was performed.

## Temporal critic and iterative revision
Focused tests exercise 40 ms known motion-to-onset offset, exclusion of a
synthetic cut edge, silence, bounded temporal sheet dimensions, order-reversal
comparison, invalid model proposals, and a three-round repair that accepts
rounds one and three while rejecting round two's changed audio. Controlled
tests prove wiring and preservation, not recognition of human-level action or
aesthetic superiority. Offline renders now assert actual decoded shot evidence.

## Source-action timing
A decoded synthetic pure camera pan/stop initially produced a false impulse.
After distributed affine camera compensation, edge-artifact rejection and
temporal support gating, it produces none on Linux. A separate local moving
object under the same camera motion retains a strongest event within 0.14 s of
its known stop. Pure affine translation/zoom/rotation is removed in tests,
local residual motion is preserved, missing/cut regions and artificial read
boundaries do not invent impacts, and a known source cut cannot serve as a
ramp anchor. The encoded marker audio/video timing control still passes.
These are controlled physical proxies, not semantic action recognition.

## Windows cleanup regression
Both native temporal/action runs passed normal installation and rendering, but
the new multi-round test held its SQLite inspection connection open until
temporary-directory cleanup (Windows WinError 32). Use explicit closing plus
transaction contexts in the affected tests/replay utilities. No media or
quality gate was weakened; the actual competition closes its journal.

## Motivated effects
The controlled director fixture now exercises a genuine alternative's
eligible shot-specific effect decision before the mixer and renderer, retains
the decision in the trial ledger and decodes the final alternatives. All
three story anchors remain in the selected render. Unit tests reject invented
indices/operations and over-budget modifications, preserve user flicker
choices and actual shot clocks, and verify that a layer reveal nominee must
remain eligible. No real model aesthetic performance is claimed.

## Durable stages
Controlled restart tests preserve verified acquired sources and completed
master/preview without reacquiring or rendering. Modified bytes, different
request/engine and unverified payload references are rejected. Local originals
survive source preservation, pending job work survives pruning, and revoked
recipients do not receive a saved preview. Existing transport simulation and
Windows cleanup checks still apply; live Telegram acknowledgement and actual
power-loss recovery are not verified.
A disposable simulated Telegram worker also completed an eight-second local
edit from silent test-pattern footage and a supplied nonmusical pulse WAV,
decoded both candidates, tested a targeted repair, produced one preview and
drained its journal. This does not exercise live Telegram or a real song.
It also identified a monotone-pacing warning, a useful next creative target.

## Deliberate rhythm contrast
The same synthetic eight-second worker replay with a supplied nonmusical pulse
now keeps the unmodified baseline (16 half-second shots) and tries a shaped
alternative. Its 15-shot pre-shaping dominant duration fraction was 0.867
(longest uniform run 12); the 13-shot shaped version measured 0.692 (run 4),
with two deliberate one-second holds. The shaped alternative won this fixture
with no flagged QC defects. The story fixture also retained all three
grounded anchors before and after repair. This measures timing variety, not
audience preference or artistic merit on real music.

## Matched preference protocol
A real local portrait 360x640 60-fps two-second silent playback test checks the
frozen protocol, format, anonymous packet encoding and matching playback
hashes. Simulated ballot tests cover counterbalanced orders, insufficient
sample size, missing votes, conservative ties, tampering and the exact
case-level decision rule. Synthetic ballot fixtures test the arithmetic only;
they are not viewer feedback or evidence that AI beats humans.

## Temporal source observations
The decoded camera-pan-stop / local-action-stop control now passes both
three-frame rows through a deliberately overconfident controlled model
answer. The camera-only payoff is rejected for lack of independent residual
motion; the local stop is accepted near its known one-second location.
The real alternative story render records a controlled same-source temporal
observation, retains all three story anchors and its directed effects.
These establish evidence routing and guardrails, not real Qwen semantic
accuracy or human preference.

## Subject-preserving layered treatment
A real local 30-fps, silent moving-background control renders three variants
through the ordinary FFmpeg editor path: clean, guarded depth focus with a
controlled foreground alpha, and a matte deliberately interrupted midshot.
All decode to 30 frames. The guarded version retains the subject interior
within a 3-level mean pixel difference after encoding and changes background
by more than 5 levels. The interrupted variant is rerendered clean and its
decoded frames equal the clean control exactly. Pixel-level controls cover
background tone too, no foreground-color bleed, and reject nonfinite, full,
multiple or jumping mattes. This tests compositing, not a real segmentation
model's accuracy or aesthetic preference.

## Candidate source-analysis reuse
The actual two-candidate controlled story render now reports the first pass
analyzed all three private test sources and the second reused all three raw
observations. The temporal director, actual rendering, decoded comparison,
and selection/repair still run independently; grounded story anchors remain.
Tests mutate candidate scores, arrays and word records and confirm reuse
returns pristine copies, rejects changed source bytes, does not cache failed
ASR, and bounds memory. No real GPU performance claim is made.

## Intermediate candidate restart
The controlled actual story render interrupts the competition after the
first complete, independently decoded master. A fresh competition reads the
verified candidate, re-decodes its video/audio and checks the exact excerpt
against its currently authorized recording. Only the missing second
candidate renders; both are ranked normally, all three story anchors remain,
and the selected preview exists. Tampered master/source/music bytes, changed
settings, revoked library access and wrong excerpt bytes fail closed.
This is a fault-injected restart boundary, not a physical power-loss or live
Telegram/GPU test.

## Reference retrieval and actual influence gate
The 5,004-row capacity test contains synthetic metadata and **zero measured**
profiles. Separate controlled tests verify that measured local content can
match a brief even with an opaque filename, a renamed copy retains the same
content identity, and a previously measured unlabelled reference can be
enriched when the local vision model is ready. Four failed early files no
longer starve the next eligible reference. With a controlled football
description, the style path changes a 2.0-second prior shot to 1.025 seconds
and the palette to film; the unrelated architecture brief retains the prior
shot and does not receive a matching measured profile. These are controlled
retrieval/planning tests, not real model understanding, verified identities,
creative preference, or a populated library of successful edits.

At the target-PC pilot, use two verified, contrasting authorized references in
a disposable index, independently supplied footage, an identical brief, seed,
model and authorized soundtrack (or silence). Compare metadata-only against
measured profiles, and an unrelated brief; inspect the actual director context
and timecoded plan delta. Report deduplicated indexed, measured, matched and
actually used counts separately. Keep real reference files, descriptions and
private test outputs out of the public repository. Reserve other material for
held-out viewer preference evaluation.

## Real local-model pilot (reproducible protocol)
Use evaluation/cloud_pilot.py with two separately sourced silent reference
files and four authorized source windows; start local Ollama with a verified
model. The pilot measures reference matches and an unrelated control, records
actual model-response counts, renders two alternatives, decodes the final audio
and video, and exposes story/effect decisions and faults. The CPU configuration
and short-form silent NASA footage are a constrained engineering test, not
proof of taste, target-GPU performance, or superiority to human editors.
No generated soundtrack, external protected music, or private source uploads.

### First durable CPU run: diagnostic failure
Hosted run 51612717216 used the verified Qwen3-VL:4b thinking model.
Both NASA references were decoded, measured and retrieved for the engineering
brief; zero matched the unrelated football brief. The 2.0-second prior changed
to 2.325 seconds (palette mono to violet). However, the actual vision requests
timed out/returned empty; no genuine content descriptions or renders were
completed. The Windows engineering smoke run passed. Retry with the explicitly
tagged 4B instruct model on CPU, not a reduction in production GPU settings.
Record every failed gate while allowing the subsequent independent render test.

### Genuine cloud model and render, then story-safe repair
Run 51616460823 succeeded with verified Qwen3-VL:4b-instruct on hosted CPU:
all 17 actual model requests returned JSON, two genuine local reference
profiles matched the engineering brief (zero matched football), and two
12-second, 360-frame silent portrait candidates decoded with a 10.67 ms
audio/video gap. The selected candidate used six shots across four source
windows, retained all three narrative anchors, and had no black frames,
unplanned cuts, blur or repeated pictures flagged. A static opening shot
remained; the alternate's QC repair improved frozen-shot count but lost its
hook. The model also confused analysis labels with reference captions.
Both are real defects, not evidence of human-superior taste. Windows exact
source run 51616479292 and all 303 unit tests passed.

This checkpoint removes diagnostic text from reference frames, passes time
metadata separately, tests independent bounded repairs, prefers sustained
source motion while preserving retained source-time anchors and impulses,
and distinguishes explicitly intended silence from missing audio. The cloud
pilot now checks for narrative anchor regression after rendered repairs and
reports any remaining static/frozen shot. Repeat the exact real pilot to
measure actual improvement, not just passing unit tests.

### Story-safe repair verified on real footage; static-tail pacing experiment

Run 51623035107 on exact checkpoint 103c0206 returned 17 valid genuine
Qwen replies. Both references were correctly described without falsely
attributed diagnostic captions; related style prior changed, unrelated did
not. Both decoded 360-frame candidates retained all three narrative anchors.
The selected opener still held 2.00–3.30s (1.3 seconds), and the alternative
held 1.00–1.50s (0.5 seconds). All proposed window swaps were rejected, none
discarded an anchor. Exact Windows run 51623043080 and 307 tests passed.
A new controlled silent two-source render verifies that trimming a static
tail at an anchor-safe boundary eliminates the independently measured
1.47–2.80s hold, keeps both narrative anchors, 120 frames, and identical
decoded audio. This is a technical fixture, not evidence of human taste.
Repeat genuine Qwen cloud pilot before promoting the new change.

### Real model severity-aware pacing and curated reference sampling

Run 51629249661 returned all 17 valid model decisions. Both edits
retained all anchors and independently decoded to 360 frames and 10.67 ms
A/V gap. All window swaps were safely rejected; the winning opening still
held for 1.3 seconds, and 1.9 seconds of flagged hold intervals were measured
across the alternate's defective shot. The earlier-cut path did not run
on those real proposals. The controlled silent render demonstrated the
path on eligible input only. Windows 51629258701 and 311 tests passed.

Next reference checkpoint supports curated visual-only works with explicit
source URL, creator, review/rights URL, source SHA256, measured time windows
and actual AI observations. For works longer than 40s it measures 12s from
the beginning, middle and end; one source counts once. Sparse profiles
omit unobserved full-work arcs and audio techniques. The local operator
manifest imports preauthorized video-only files; media is not downloaded
or copied by the importer. Actual human-edited silent sources on a hosted
pilot will test coverage after the raw files are removed.

Hosted Linux run 51641779304 and Windows run 51641795024 passed
the 316-test curated reference checkpoint. Qwen3-VL:4b-instruct described
four actual human-edited silent works: three NASA concert visual masters
and a Guadeloupe fortress montage. All four used three measured 12-second
windows; no audio techniques were inferred. Two nominal audio streams
were verified to be digitally silent (peak zero), then removed. Retrieval
after removing all source videos matched one relevant work for each of
the planetary and fortress briefs; the unrelated football brief matched
zero and its style prior was unchanged. These are sparse samples, not
evidence of elite short-form editing quality.

The bundled JSON preserves the measured records and attribution, without
raw images, video, audio or model weights. Bootstrap validates its hash
and scope, inserts missing records once without overriding any existing
user profile, and omits diagnostic-grid descriptions from creative advice.

## Curated pacing scope regression

A silent 72-second controlled master has uninterrupted start/end sampling windows and one middle window with one-second cuts. The old median of window durations was 12 seconds; the new profile retains observed edge holds, cut density and bounded interval coverage, but abstains from adapting pace. A no-cut 12-second master also abstains; a 12-second master with genuine one-second cuts contributes a one-second prior. Tests exercise actual FFmpeg-decoded frames, editor retrieval, unchanged unrelated briefs and both fresh and persisted seed rows. This validates measurement and planning inputs, not final edit preference.

## Expanded bundled visual evidence (eight works)

Hosted run 51653499841 measured six silent works using bounded-shot evidence, without model inference. Five abstained on pace; the 35.9-second Aberfeldy montage had five bounded shots, 66.295% coverage and a 4-second median. The prior scoped visual-model experiment 51651038301 produced usable descriptions for Aberfeldy and the pregnancy timelapse; four other descriptions were unknown, so that experiment was not promoted. The two valid observations match the exact measured SHA-256 and actual sampling windows. Amsterdam and makeup examples retain measured pixels only, explicitly without model descriptions. The original four seed records retain their original provenance and are not re-counted. This expands source diversity, not evidence of elite human preference.

## Expanded visual reference breadth (fifteen works)

Hosted run 51669582166 measured seven distinct rights-reviewed silent
creator-authored works: Steun, Lovey Dovey Witches, Elegy, Flying the Coop,
Sign Me Up!, Your Precious Moon and Oksval Nesodden. No model observations
were generated. Six abstained on pacing; Your Precious Moon had six bounded
shots, 53.684% coverage and a 2.35-second median. All seven matched their
briefs after removal of source media; an unrelated football prior was
unchanged. This is measured visual variety, not popularity, music analysis
or human editing superiority. Separate narrative calibration using real
8B frame observations and 4B text reasoning (51669372731) failed all three
order-swapped pairs; no critic change was deployed.

## Actual fit-layout opener diagnosis and controlled repair

Diagnostic hosted run 51673916863 measured motion at the source reader,
camera warp and final frame. The actual opening selected a fit layout
with a 2:1 strip, no tracking, and a centered wide view: 480 x 270 source
scaled into a 480 x 854 portrait. The pre-encode motion fell below the
full-canvas threshold after the slam. The reader was not stuck.
A real three-shot NASA replay reproduces the selected 1.30s static opening
using its exact source start, duration, camera, grade and anchor.
Simply cropping removed the flag but lost telescope context in the source,
so this repair preserves the strip. A 1.5x linear retime keeps anchor
6.125s at the same output moment; a single later unanchored same-scene
window moves 0.938s forward to prevent new overlap. The replay has 216
frames before and after, identical decoded silent audio, two retained
story anchors and no flagged faults after repair. Other cases abstain
on timed effects, identity-sensitive sources, protected anchors, source
bounds or scene changes. This is a controlled three-shot replay, not an
elite creativity result or a successful full model run.

## Actual sampled source-time story retention

The verified full Qwen pilot (51679996441) accepted the wide-fit repair
in both candidates. The selected complete 360-frame edit had no flagged
frozen, black, flash-cut, repeated or soft shots, 10.67 ms audio/video
length gap, and three planned anchors retained. The alternate still had
a 0.53-second static shot and was not selected. Seventeen real model
requests parsed. This does not certify narrative meaning or taste.

The earlier anchor audit used nominal source intervals, so it could
credit a point never actually retrieved after source-end time stretching
or a reversed output order. The new reader reports logical native or
interpolated source sample times, including actual repeated-frame and
buffer fallback indices; the renderer records only nearest source-time
evidence for the directed points. A planned interval is not enough.
A real decoded synthetic test detects a lost source-end event and an
actual one-frame shift from time stretching, with unchanged frame count
and silent audio for reversed vs ordered edits.

Three distinct rights-reviewed video-only authored works (Daniel Murillo,
Ksenia Pechinina, Millie Alexandra) were rendered as ordered and reversed
three-moment selections. The actual independent decoded image match
identified all 18 expected frames as closest to their predetermined
source moments (minimum normalized luminance similarity 0.9931).
All three ordered arcs retained their sampled anchors; all reversed
arcs failed the directed phase-order guard. Each render had 90 frames
and identical silent audio in its pair. The source hashes and times
are pinned. This tests deterministic retention of a specified arc, not
recognition of narrative meaning, visual quality, or creator preference.
No model was used for this test.

## Source-quality false-positive correction

The verified full Qwen story-order run (51685844909) selected a complete
360-frame edit with three actual source-time anchors, no flagged frozen,
black, unintended cuts, repeated or soft shots, 10.67 ms AV gap, no sound,
and 17 parsed real model calls. All 325 regression tests and the three
independently decoded ordered/reversed cases passed. Hosted Windows
validation (51685852919) passed. This does not certify narrative meaning.

That pilot exposed incorrect source quality deductions: still scenery and
a moving telescope against the clean room produced "screen recording /
borders" and "watermark / overlay" flags despite the measured picture
filling the original canvas. At the sampled six-second moments, three
source excerpts visibly contain the room and equipment, not app UI or
superimposed watermarks. Existing motion-area and persistent-edge metrics
are observations, not proof of those causes.

The local real source-quality probe on three original silent NASA excerpts
(854x480, 30 fps) reported old material layout/overlay deductions for
all three. Their previous pilot clip scores were 0.395, 0.395 and 0.565.
The revised quality model reports 0.79 for each and preserves the uncertain
observations as separate advisories. Each same-source 428x240 re-encode
scores 0.44 and retains the measured resolution reason. The genuinely
measured compression, sharpness, exposure, effective frame rate and
picture-area resolution deductions remain. This is a conservative
abstention, not a validated watermark or UI classifier. Actual final
render validation remains a separate gate.

## Diverse authored visual references and relevance controls

The source-quality checkpoint passed exact hosted Linux run 51691742555
and Windows run 51691749840. All 327 tests passed. Four full-resolution
NASA excerpts were assessed without false layout/overlay deductions;
each paired 240p control still received a lower physical-quality score.
The actual model's selected 360-frame silent edit retained all three
sampled story anchors with no flagged visual defects; 17 genuine
Qwen model requests parsed.

Hosted reference measurement run 51696226720 expanded the reviewed
creator corpus from 15 to 22 distinct works. Seven complete independent
numeric passes and seven genuine Qwen3-VL:4b-instruct observations matched
the exact same temporary video-only hashes and sample windows. The
additional works cover cinematic travel (DreamDuo Films), production
showreel (Bright Side Network), food montage (SETHLUI.com), mountain
documentary (Amit Haware), coastal timelapse (Dhilung Kirat), sports
adventure (Lucas Brunelle), and wildlife (RoutineRebel). Source edition,
credit, license, checksums, and selection provenance are in the seed.
The Italy source is the 720p silent transcode, and the two explicitly
audio-removed clips had nominal tracks verified sample-for-sample zero
before lossless video-only remux. No source footage is bundled.

Each work used three 12-second visual windows. All seven abstained from
a shot-duration prior: bounded-shot coverage was 0–48.611%, below the
required 50% or minimum shot count. All seven real model descriptions
were parsed, but each also misidentified the diagnostic contact sheet
as a grid layout, so the seed retains only their content descriptions,
not guessed effects, transitions, text, or grid structures. This is
compact measured visual evidence, not proof of popularity, auditory
timing, complete source structure, human preference or superior taste.

As the real corpus grows, incidental term overlap can corrupt prior
selection: "Bright Side Network showreel" matched an unrelated nature
montage solely on "bright" and inherited its pace; "Guadeloupe fortress
architecture" matched two additional works solely on "architecture".
A measured candidate now needs at least two matching terms and half
of the strongest match whenever a multi-term match exists. Weak
examples remain available as cross-style inspiration, not as measured
brief-match priors. The previously matched single-term cases remain
available when no stronger match exists.

### Real narrative failure and closing-picture admission

A complete cloud CPU pilot on three independently shuffled excerpts from
Daniel Murillo's CC BY 3.0 silent pregnancy timelapse (run 51706700944)
produced two mechanically clean 12-second candidates, but no validated
story treatment. The selected sequence was early, late, early, middle,
middle; neither candidate displayed the independently inspected newborn
sample at 8.582 s in the late excerpt. This is a different genre from the
NASA engineering pilot, not an unseen reference work. Diagnostic run
51711445856 reproduced the failure: the old tail cutoff was 7.75 s in
an 11.767 s source, before the visible newborn hold. The genuine 4B model
recognized the parents holding a baby when shown that frame individually.
Both contact-sheet story calls timed out at 240 s during the diagnostic;
the separate text-order request was suppressed by the resulting AI backoff.
The original pilot parsed both story replies but rejected their treatments.
Semantic planning is unresolved.

The paired actual-source probe now trims only sustained, observed near-black
terminal frames (9.75 s for the same excerpt). The earlier quiet closing
picture remains eligible, with an advisory rather than an outro assumption.
For both actual resolution durations 1.478 and 0.817 s, the low-ranked
8.625 s moment is eligible, covers the known newborn sample, and does not
cross the measured source cut or the near-black tail. Removing the black
terminal section produces a 9.0 s clip which is not hard-trimmed. Closing
observation cards remain subject to identity, clean-window and repair
constraints. This demonstrates access to missing evidence, not that the
model chooses it or that a rendered family narrative succeeds.

### Genre discovery isolation

5,000 synthetic permissioned metadata candidates across 16 query buckets
verify capacity, identity deduplication, and scoped retrieval. Tests cover
expiry, transactional rejection of oversized batches, unknown/invalid
counts, exact creator diversity, per-scope freshness, and the actual
offline import and reporting CLI. An opt-in API contract test uses a mock
transport; it is not a live API or viral-quality benchmark. A cross-path
test uses the actual 22-work seed and checks that an exact-subject catalog
lead changes neither its measured retrieval count nor its style prior.
The catalog contributes zero measured works in these tests.

### Selected soundtrack excerpt and measured action timing

A paired, audio-free regression at 30 fps uses a 12 s song-window offset.
After the planner trimmed the list of beats, the old retimer replaced all
their measured strengths with 1. It chose 0.400 s (onset strength 0.01)
instead of 0.600 s (strength 0.9). The corrected source-clock lookup chooses
0.600 s, and the bounded curve maps source motion at 0.520 s to exactly frame
18 with unchanged endpoints. The old code also offered anchors on all-zero
or wrong-offset grids; the corrected code offers none. Same-frame phrase/drop
labels can break near ties only between supported attacks. Speech shots,
cards, stutters and rewinds bypass the retimer. The 0.04 full-track normalized
onset floor, -60 dBFS silence guard and structural bonuses are engineering
heuristics, not perceptual thresholds validated on music.

A separate numeric audition gives the highest section score to a recording
whose loud passage is entirely outside the proposed excerpt. It used to win;
now the picker checks the actual excerpt. An integrated automatic audition
rescues a measured phrase at 6 s from the same authorized recording instead
of its silent 0 s hook. A separate two-recording case keeps the quieter
alternative with one interior audible bin, or returns no track if neither
qualifies. Explicit song starts are not relocated.
RMS is the existing 0.5 s mono measurement; it can miss sub-bin transients,
quiet recordings or stereo material that cancels when downmixed. It is not
evidence of artistic suitability or of verbatim source-preservation after mix.
Focused tests: `tests/test_av.py::SoundtrackEvidenceTests` and
`tests/test_picker.py::Picker` (numeric excerpt cases). No media was acquired
or generated, no soundtrack was heard, and no preference claim follows.

Next: use only existing owner-authorized recordings and matched footage,
including sparse music, syncopated rap, overlapping dialogue, stereo ambience
and intentional silence. Mark source excerpts, speech intervals and intended
hits independently; compare baseline and challenger on offset errors,
false accents, preserved speech, rendered peak and blind listening. Audit the
delivered AAC against the exact excerpt and compare against a skilled editor
using the same media and brief. The present checks do not replace that gate.

## Five-shot continuity control (synthetic silent visuals)

Run `python -m unittest discover -s tests -p test_director.py`. The control deliberately retains three correct anchors but inserts an early-source filler after a later one, reusing footage from the opening. It encodes two five-second cuts with the real CPU renderer and independently reads a moving marker's vertical band in each shot of the final MP4s. Both exports contain 75 frames and intentional silence; the baseline fails full-timeline continuity and the bounded rewrite passes. All three anchors remain sampled in both. Other controls shuffle source IDs, block every clean replacement, use incompatible briefs and damage a reader trace. This is a pipeline regression check, not a real-model or human preference result.

### Paired replay on a real family film

The two actual Qwen3-VL:4B story selections and timelines from [run 51717137084](https://github.com/awadaad/lplplwok/actions/runs/51717137084) were replayed against the checksum-verified, video-only CC BY 3.0 source by Daniel Murillo. Analyze the three source excerpts in deliberately shuffled order (parent-film offsets 25, 0, 12 seconds); lock the recorded anchors/schedules, run the chronology pass, and encode each unchanged and revised cut with the same neutral 320×180 treatment and silent master. Source reader samples mapped back to the known parent-film clock give an independent chronology control.

| Prior timeline | Backward jumps before | After | Final newborn sample, unchanged |
|---|---:|---:|---:|
| Selected, 5 shots | 27.119 s | None | Source 8.619469 s, output frame 338 |
| Alternative, 6 shots | 18.760 s and 9.438 s | None | Source 8.616526 s, output frame 347 |

All four exports had 360 decoded frames, silence and all three rendered anchors. Each neutral replay still flagged one frozen shot and two flashcuts; those faults were unchanged, not counted as fixed. This reused prior genuine model decisions, not fresh inference, the original cosmetic render or blind viewer ratings. No source media are packaged.

### Integrated six-lane and Telegram command checkpoint

Reviewed and integrated separately tested genre discovery, whole-timeline
continuity, geometry-correct temporal review, sound-evidence timing, balanced
human-panel protocol, startup recovery and Telegram command reliability.
The exact combined Linux test suite discovered 384 cases; 377 eligible cases
passed with Python socket connections denied. Seven historical fixtures that
create non-silent audio were deliberately not run; the new timing evidence
uses numeric arrays. No protected music was fetched, no user media or live
Telegram session was used. Hosted model/render and Windows checks remain
separate requirements; the reference catalog has no effect on measured style
priors. See SOFTWARE_STACK.md for the original component checklist.

Hosted Windows run 51722397157 executed all 377 eligible tests; two test-fixture portability defects prevented a pass: an unrelated SQLite fixture retained its connection past temporary-directory cleanup, and a remake assertion compared short Windows path text with the same canonical source file. Explicit connection close and same-file identity checks retain the original test assertions without changing production code. Re-run the exact corrected snapshot before promotion.

### Additional measured product, motion design and travel references

Hosted run 51722658103 measured seven independently attributed, exact
video-only editions and produced seven actual Qwen 4B content descriptions.
The reviewed seed expands from 22 to 29 works (20 model-described). Four
short product/animation pieces had no detected hard cuts; the other three
had too little eligible bounded-shot coverage to contribute a pacing
prior. None supplies evidence of music, popularity, perfect editing, or
human preference. Only genuine content descriptions and bounded numerical
visual features are bundled; unverified grid layouts/effects are excluded.
Original 22 records are unchanged. No source footage is retained.

The expanded 29-reference snapshot passed 378 eligible offline regression
tests, including fresh import, preserving existing owner records, exact
title retrieval, and no unrelated football-penalty match. The existing
metadata-only catalog remains unable to change measured style priors.

## Explicit measured reference cohorts

Four numeric curated-profile fixtures represent related coverage of one event;
one independent measured work and one discovery-only row use the same search
terms. All five measured works retain their distinct identities, four compose
one declared cohort, and the independent work is ungrouped. Each related work
remains retrievable using its own subject terms. The measured prior selects
two representatives: the related group's best-ranked 0.5-second pace and
the independent work's 2.5-second pace. The median is 1.5 seconds (rather
than the repeated event's 0.5 seconds). The general inspiration pass excludes
siblings in the already represented cohort. No real videos, effects, music,
or model calls are used by this test.

A separate 2,002-row numeric database control places 2,001 related rows ahead
of an independent match. Both measured and general retrieval still include
the independent match, despite the old preselection cap. Invalid group syntax,
discovery metadata pretending to supply a group, conflicting updates and
seed bootstrap over an existing owner record are negative controls. The
original ungrouped seed retains its behavior and source identities. These are
reference-index and aggregate-statistics tests, not aesthetic quality results.

### Related sports-highlight works

Four Team Navy 2017 Warrior Games day highlights were independently measured
on exact authorized video-only editions in run 51723095884. Three received
valid actual Qwen descriptions; a placeholder for day five was discarded,
and an unverified outcome assertion was removed from day seven. All four
remain separately searchable and count as four measured works, but the
explicit event cohort contributes one measured style vote. None has enough
bounded-shot coverage to infer a pacing prior. The bundle now contains
33 measured works, 23 described and 30 independent style-vote units.

## CPU edge compositing correction (isolated review)

Run `python tests/test_alpha_fringe.py --probe` and
`python tests/test_alpha_fringe.py`. These execute the exact production
`fx_eyestrip` and `fx_card` function bodies against constructed BGR
pictures and a deterministic landmark geometry fixture, with no model or
audio. An independent double-precision four-source-pixel sampler computes
the expected color and coverage at the same transforms, including the
existing shadow and card border. The BGR math stays in the current encoded
sample space, not linear-light or HDR.

On Linux OpenCV 4.12.0 / NumPy 2.2.6, compare exact 93d91f1 before this
two-line correction against this review:

| Format | Fractional eye-strip edge pixels | Legacy edge MAE / maximum | Corrected edge MAE / maximum |
| --- | ---: | ---: | ---: |
| 192×320 portrait | 842 | 22.95012 / 73 | 0.19200 / 3 |
| 240×240 square | 1038 | 19.51670 / 82 | 0.17309 / 2 |
| 320×192 landscape | 1415 | 18.97385 / 80 | 0.18068 / 2 |

The former second coverage multiplication darkened an already-premultiplied
zero-border warped color. Adding that color directly removes the double
attenuation without changing transform, blur, shadow, composition order or
canvas. The completed card edge is concealed by its white border on these
small controls, with zero measured edge error both before and after;
the test does not claim that completed-card appearance improved. The eye
strip controls show the visible unbordered edge correction. This is actual
effect-function replay, not an end-to-end video, real face detector, human
preference result, or GPU/Windows test. No optional GL dependency is added.

### Opt-in Librosa beat analysis feasibility, December 25

The isolated cloud Linux CPython 3.12.16 environment installed Librosa
1.0.1, NumPy 2.2.6, SciPy 1.16.3 and Numba 0.61.2 from the official package
index. Both this dependency set and the current speech.txt resolved as
binary Windows CPython 3.12 x64 wheels without installation. This is resolver
evidence, not a native Windows import or GPU test.

A genuine Librosa 1.0.1 beat tracker was run offline on a 1,000-element
numeric feature array. It estimated 119.681 BPM and reported 21 supported
events and 21 predicted grid points. Cold package/feature evaluation took
3.95 s, process peak RSS 235 MiB (single-thread limits). A forced silent
240 s stereo feature extraction from an all-zero buffer took 0.77 s warm
and returned no measured onset; process peak RSS across the sequential
probe was 570 MiB. The usual comparator avoids even importing Librosa on
silence. These are CPU stress and API tests, not musical accuracy or
subjective listening. No authorized music library was available in this
cloud environment and no media, non-silent sound, or weights were produced
or retrieved.

`evaluation/audio_models.py` is a private local, explicitly invoked
analysis comparison, NOT wired into normal editing jobs. It requires an
authorized local music library, exact SHA256 of a recording, bounded
48 kHz sample window and whitelist-only local FFmpeg input. It reports
only metadata/measurements, including the sample offset and excerpt hash.
It checks both the incumbent and challenger on the same decoded window,
distinguishes estimated grid points from observed onset evidence, requires
local level for an accent, and optionally evaluates manually annotated
beat times relative to the excerpt using one-to-one matching (50 ms
tolerance). No sound outputs, production timing changes, model downloads,
external samples or automatic promotion. Unknown/failed measurements never
count as a good score. It does not annotate phrases, judge musical taste,
or prove that a delivered mix preserves the exact recording.

When a permissible recording and independent beat annotations are available,
use a disposable Python 3.12 evaluation environment with the existing
CPU editor dependencies, and add the reviewed optional pins (do not
change a working Windows runtime):

```
python -m pip install --only-binary=:all: librosa==1.0.1 numpy==2.2.6 numba==0.61.2 scipy==1.16.3
python evaluation/audio_models.py "existing-local-recording.wav" --sha256 <verified-file-digest> --start-sample 0 --samples 576000 --annotations <relative-beats-json>
```

Set EDITOR_MUSIC_LIBRARY to the expressly authorized folder first.
The optional test uses actual Librosa only if the reviewed version is
already present. Evaluate held-out licensed or owner-authorized recordings
of different structures, accents, silence, vocal passages, and tempo changes.
Compare annotation error, missing and false accents, retained story payoffs
and blind matched edits. Do not automatically install or substitute any
additional audio model or use a package demo recording as a benchmark.

Recovery note: the earlier package installation/real Librosa numerical
probe above was performed before the cloud workspace reset. The comparator
and its tests were reconstructed from that agent's prior code and retested
against published base 93d91f1. The recovered environment has no Librosa:
eight focused tests passed, with the actual Librosa test deliberately
skipped. No package, model or media was downloaded during recovery.

### Ground-truth visual enlargement controls (December 25)

Run `python evaluation/upscale.py` in the existing CPU environment.
No external images, footage, weights, audio, or model code are requested.
The original 512 x 384 visual control includes tiny glyphs, architecture
lines, fine texture and a drawn face-like geometry with known contours.
Input variants were independently downsampled by 2x and 4x with area
sampling, either clean or blurred then JPEG-compressed at quality 55.
OpenCV linear, bicubic and Lanczos4 received exactly the same inputs.
These are interpolation controls; they do not replay the full moving-camera
renderer or prove actual facial identity/OCR fidelity. No Real-ESRGAN
candidate is measured or integrated.

For the 4x area control, whole-image PSNR (dB) was 21.578 linear,
21.802 bicubic and 21.792 Lanczos4. Text-edge F1 was respectively
0.700, 0.676 and 0.640, showing how sharper interpolation can score nearly
identically globally while losing local glyph shape. On 2x clean area,
Lanczos4 had the highest whole PSNR (23.923), but text MAE was worse
(7.417 versus 6.955 bicubic). For 4x blurred/JPEG, face-like region
edge F1 was 0.755 linear, 0.639 bicubic, and 0.613 Lanczos4.
These are drawn feature proxies; none measure a real person's identity.
Do not globally select an upscaler from one score or this fixture.

With identical Lanczos4 full-frame versus 32-pixel independently stitched
LR tiles, seam-band MAE was 1.116 on the 4x clean control and 1.690 on
4x blurred/JPEG. Four LR pixels of context produced exactly identical
output to full-frame on all four tested controls; context requirements
for neural models are still unknown. A deliberately altered glyph region
and a shifted face-like geometry reveal localized errors even when the
whole image otherwise matches. A flat reference with artificial edges
does not receive an edge score of success.

CPU whole-frame interpolation took approximately 0.10-0.30 ms linear
or bicubic and 1.56-1.98 ms Lanczos4 in these small Linux/OpenCV controls;
peak process RSS for the complete sequential comparison was 67.87 MiB.
These are not full-HD render benchmarks or neural model timings.

The evaluator accepts paired precomputed images and an optional same-method
tiled result, and records dimensions/scale constraints and output SHA256,
region-wise MAE, PSNR, luma SSIM, tolerant edge precision/recall/F1 and
seam error, without model loaders or network access. The exact upstream
Real-ESRGAN weight rights and SHA digest are unverified, and binary-only
Windows resolution of BasicSR 1.4.2 failed. See MODEL_REGISTRY.md.
Six focused visual tests passed. No actual upscaler improvement, real
face-preservation, motion consistency or human preference claim was made.
The existing editor remains unchanged.

### Integrated recovered commander, reference and visual safeguards

The preceding published runtime passed 377 eligible tests on hosted Linux
and Windows, Windows installation/health checks, and two independent
actual Qwen 4B visual editing pilots. The selected family-story timeline
was [1,1,2,0,0,0], with the final newborn evidence at source 8.616526 s.
Both selected outputs decoded 360 silent frames with all three retained
anchors and no reported freeze, black-frame, flashcut, softness or repeat
faults. The separate alternative visual trial contained a freeze and was
not selected. These are engineering and narrative gates, not human-panel
preference results.

The new combined snapshot passed 444 of 446 eligible offline checks,
with two intentionally skipped optional-package checks (Librosa and
ModernGL); seven historical non-silent audio-generating fixtures were
excluded. It includes the newly measured sports cohort and product seed,
durable album restart recovery, scoped job listing/cancellation, responsive
version-drain control, read-only reference evidence, explicit unavailable
delivery review, alpha-edge correction, optional RIFE safety and optional
visual/audio benchmark validators. Real model/Windows/pipeline and live
Telegram validations remain separate. No reference media or weights are
bundled. No superiority or GPU performance claim is made.

## Metadata semantic retrieval challenger

The frozen 22-work measured corpus is tested against 16 calibration queries
and a separate 36-query holdout (22 supported paraphrases and 14 unsupported
requests, labels written before inference). These labels are judgments of
the existing titles, tags and recorded subject descriptions, not evidence
that the exported films satisfy the briefs. No media or external inference
was accessed. The 384-dimensional MiniLM ONNX model and tokenizer hashes
are checked. Only calibration sets the top-score and top-two-gap gates
(.35 and .025); the holdout is not used to retune them.

| Held-out method | Correct first (22 positive requests) | Wrong first (36) | False accepts (14 negatives) | Abstentions (36) |
|---|---:|---:|---:|---:|
| Existing measured SQLite lexical | 5 | 14 | 8 | 17 |
| Raw dense nearest neighbor | 20 | 16 | 14 | 0 |
| Thresholded dense | 11 | 1 | 1 | 24 |
| Lexical-first, dense fallback | 9 | 14 | 8 | 13 |

The review-only model finds paraphrases such as "beauty product application
routine" and abstains on an unsupported JDM drift montage. Its remaining
negative false accept suggests a measured penguin documentary for "documentary
on shark hunting seals." Therefore similarity is not subject confirmation,
and no measured style priors or production planner behavior are changed.

Linux Python 3.12 CPU; MiniLM int8 ONNX Runtime 1.20.1, tokenizers 0.21.1,
NumPy 2.2.6. Across two runs, warm dense query p50 0.86–0.89 ms versus
lexical ~0.06 ms, cold model startup 0.13–0.18 s, embedding the 22 records
0.03–0.05 s, process peak RSS before synthetic scale test 117–120 MiB.
These are not full editor or concurrent GPU memory measurements.

An exact CPU FAISS 1.11.0 IndexFlatIP matched NumPy's first three normalized
vector neighbors in all 400 seeded synthetic scale queries (100 queries at
each of 22, 1,000, 10,000 and 50,000 384-float vectors). Representative
median search times, FAISS versus NumPy, were 0.002/0.004 ms, 0.019/0.023 ms,
0.197/0.269 ms, and 2.220/2.054 ms respectively. The 50,000 vectors
occupy 73.24 MiB excluding index/model/metadata overhead. Neither speed nor
accuracy justifies an additional production index dependency at this scale.
Windows CPython 3.12 x64 wheels were fetched for these four exact packages;
native installation, AVX2, transitive compatibility and concurrent use have
not been validated on target hardware. Reproduce in evaluation/README.md.

Recovery validation: the original model and FAISS measurements above precede
the cloud workspace reset. The recovered source reproduced the frozen corpus
digest, 16/36-query lexical controls and all six review-only safety tests.
No model or index binaries were downloaded, and no new dense inference
or vector-scale timings were claimed during recovery.

### Expanded creator visual references and frozen semantic calibration

Hosted run 51722581531 successfully measured 17 exact visual editions and
returned 17 actual model descriptions. This bundle accepts the 16
independently reviewed WebM editions; the Ogg forensic reconstruction is
held outside the bundle because the original metadata review was
ambiguous, despite the run's stream gate. The new bundle contains 49
measured works and 39 genuine content descriptions. Only one of the 16
new works has sufficient bounded-shot coverage and count for pacing.
NASA Johnson Style is a muted visual performance montage; the agency's
2013 press release reported over four million views at the time, not
current popularity or independent proof of editing quality. Source:
https://www.nasa.gov/news-release/nasa-johnson-style-most-watched-video-on-reel-nasa-channel/.
The original 33 records remain byte-preserved. The optional semantic
evaluation independently re-isolates the original exact 22-source corpus
and checks its text digest before scoring; it does not retune against the
expanded reference set or become an automatic style prior.

Hosted Windows run 51727965503 reached all 446 eligible checks, with
two fixture-only failures: canonical paths compared unequal to their
8.3 short-name aliases for the same recording and RIFE fixture. Same-file
identity assertions preserve the security and digest checks without
changing production code or relaxing the gate. The corrected exact
snapshot must pass Windows before promotion.

The 49-work candidate passed 451 of 453 eligible local checks (two
intentional optional-package skips). The frozen semantic corpus digest
was reproduced; the two path identity fixes passed targeted reruns.

### Numeric-only genre reference admission (run 51728394314)

[Hosted job 159911419578](https://github.com/awadaad/lplplwok/actions/runs/51728394314/job/159911419578) completed successfully using the reviewed source archive at 93d91f1542e44298d590013483ea82185b774c3f (public commit; pragma: allowlist secret). The job checked the exact source SHA-1, true video-only stream inventory (any audio stream disqualified the file before processing), and matching original and analyzed SHA-256. All fourteen sources had compact numeric measurements; no model was invoked. Ten showed detected internal cuts in sampled windows and have explicitly reviewed creator/edition provenance, so ten enter the measured edit reference library. Four are held out because the sampled windows detected none, not because the whole works were proven unedited.

| Accepted work | Detected cuts in sampled windows | Valid bounded median shot seconds |
|---|---:|---:|
| Lowrider film Giveitup 51 japan | 1 | — |
| Using a Power Rack (product presentation) | 6 | — |
| POWER Workout (traditional athletics documentary) | 2 | — |
| FASHION STREET STYLE BY VŨ ĐĂNG KHOA | 2 | — |
| Louis Vuitton - Artisanat d'art | 13 | 1.45 |
| Louis Vuitton Savoir-faire | 15 | 1.15 |
| Freeride Skateboarding & Downhill Slides | 9 | — |
| UCF Surf Team at Typhoon Lagoon | 14 | 2.3 |
| Moodfilm - Fryslân - no audio | 4 | — |
| How to Make an Apple Crumble | 3 | — |

Only three new profiles satisfy both the minimum three bounded shots and 0.5 coverage criterion. Neither the fitness demonstration nor traditional athletics documentary is labeled a viral gym hype edit. The reviewed metadata and limited numeric observations do not establish choreography, editorial intention, dialogue, narrative quality, identity, music or popularity. Both separate Mahema Productions films share the explicit cohort `mahema-productions`. The library becomes 59 distinct measured works, 39 genuine model-content observations from previous runs, 10 supported numeric pacing profiles, two explicit groups, six grouped works, 53 ungrouped works and 55 potential style vote units. All original 49 records remain byte-preserved as the append-only prefix; every new work remains individually searchable and the two Mahema works cast at most one style vote.

The four held-out measurements below are the actual logged numeric profiles and sample windows. Reisbrennen's source has pre-existing borders; ABU RAMI's missing dialogue limits narrative evidence. Neither these nor the two other zero-cut samples are included in the measured edit seed. No media or audio bytes are bundled.

```json
{"title":"Speed City KL - Saturday Night Drift Assault","source_duration":124.04,"sample_windows":[[0,12],[56.02,68.02],[112.04,124.04]],"profile":{"dur":36,"hits":0,"cuts":0,"bw":0.375,"lum":57.6051,"sat":88.54768,"hue":108.17838,"aspect":1.77778,"pace_shots":0,"pace_coverage":0,"observed_hold_max":12,"cut_density":0,"palette":"violet","format":"landscape"},"assessment":"Creator-described night drift highlights; Vimeo license reviewed 2020-01-31.","source_page":"https://commons.wikimedia.org/wiki/File:Speed_City_KL_-_Saturday_Night_Drift_Assault.webm","source_sha1":"a9a50e709b9e5372403408ca3f906d46b984377b","source_sha256":"0ab1b6f90cb800b1d8d5e8dfcb4e4c31f09323aaf334ffc3cf2b1fb9bf76d944","hash_note":"public source digests; pragma: allowlist secret"}
{"title":"Reisbrennen Event Germany","source_duration":142.76,"sample_windows":[[0,12],[65.38,77.38],[130.76,142.76]],"profile":{"dur":36,"hits":0,"cuts":0,"bw":0.775,"lum":85.19797,"sat":17.31449,"hue":29.83594,"aspect":1.77778,"pace_shots":0,"pace_coverage":0,"observed_hold_max":12,"cut_density":0,"palette":"mono","format":"landscape"},"assessment":"Creator-produced event film, Vimeo license reviewed 2019-12-13; pre-existing borders, no soundtrack inference.","source_page":"https://commons.wikimedia.org/wiki/File:Reisbrennen_Event_Germany.webm","source_sha1":"4e94214ed4ef9acd2ad1481e78a83f07e9ae8d47","source_sha256":"9abf55cf7aafe308eaddf6418a23651c8ce63946b9647db5c80a370438bf8936","hash_note":"public source digests; pragma: allowlist secret"}
{"title":"In the West of London","source_duration":151.48,"sample_windows":[[0,12],[69.74,81.74],[139.48,151.48]],"profile":{"dur":36,"hits":0,"cuts":0,"bw":0.7,"lum":28.01871,"sat":63.50935,"hue":15.56114,"aspect":1.33333,"pace_shots":0,"pace_coverage":0,"observed_hold_max":12,"cut_density":0,"palette":"gold","format":"landscape"},"assessment":"Original film school commission responding to silent archive films; Vimeo reviewed 2019-12-09.","source_page":"https://commons.wikimedia.org/wiki/File:In_the_West_of_London.webm","source_sha1":"81d63267229445d734696705c82bd09f09692c79","source_sha256":"b56603aba64be6cef7444195f9dc32eb40919e0b68078c3e0b3f7e2ecf6a820a","hash_note":"public source digests; pragma: allowlist secret"}
{"title":"ABU RAMI","source_duration":1054.76,"sample_windows":[[0,12],[521.38,533.38],[1042.76,1054.76]],"profile":{"dur":36,"hits":0,"cuts":0,"bw":0.3,"lum":38.7351,"sat":52.50526,"hue":81.7701,"aspect":1.77778,"pace_shots":0,"pace_coverage":0,"observed_hold_max":12,"cut_density":0,"palette":"violet","format":"landscape"},"assessment":"Independent Lebanese narrative short, review of creator Vimeo grant; visual-only edition, missing dialogue limits narrative evidence.","source_page":"https://commons.wikimedia.org/wiki/File:ABU_RAMI.webm","source_sha1":"f3ab233be15b6e5e9b3667127256ff8098593a5a","source_sha256":"e41e11f280ce10934bbb4a4debc8e8ee58c974c04fb05e5df9ddc0142eacac6e","hash_note":"public source digests; pragma: allowlist secret"}
```

### Cut-accent corroboration regression

A feature-only four-second cut planner fixture at source offset 10 s
contains four measured kick/snare attacks (excerpt times 0.50, 1.00,
1.50 and 2.00 s) and uncorroborated vocal/bass cues at 0.63 and 1.13 s.
On runtime 5263a74, those inferred cues certified themselves as strong
hits. Two cuts moved 130 ms from the measured attacks; the reported 4/7
hit count actually included only 2/7 cuts within one 60 fps frame of a
measured percussion hit. The correction retains all four measured
attack timestamps and reports 4/7. The remaining grid-based cuts are
not counted as measured hits. Within-60-ms cues still reinforce existing
strong percussion; weak, absent or hi-hat-only percussion cannot be
promoted by an inferred cue. The regression uses only numeric analyzer
features, no waveform, music, generated sound or audio decoding. It does
not establish musical taste, detector accuracy or perceptual quality.


### Independent visual-model feasibility (permissive inputs; no deployment)

Evidence below is recovered from the completed, checksum-verified CPU model
experiments and their contemporaneous numeric results. The temporary cloud
workspace containing original experiment artifacts is no longer available;
this documentation records the observed results, not a new rerun. No source
images, derived masks, models, dataset archives, rendered footage or profiles
are included. These are engineering feasibility tests, not human preference
results or guaranteed-unseen model training data.

#### SAM2.1 Hiera-Tiny paired instance masks

[Open Images validation dataset](https://storage.googleapis.com/openimages/web/download.html)
and its [CC BY 4.0 Google annotations](https://storage.googleapis.com/openimages/web/factsfigures.html)
supply independent single-person instance masks. The three photos below
are individually Flickr-license-reviewed on Wikimedia Commons, CC BY 2.0.
Exact original bytes matched both Commons' SHA-1 and Open Images' original
MD5/size, and spatial alignment was reviewed before inference.

| Validation ID / original source | Credit |
|---|---|
| `06a750ab18d6c617` [Naval Service Dive Team](https://commons.wikimedia.org/wiki/File:Naval_Service_Dive_Team_(13062306065).jpg) | Irish Defence Forces |
| `7571f21c28d4f46d` [Paralympics 2012 - 42](https://commons.wikimedia.org/wiki/File:Paralympics_2012_-_42_(8006348798).jpg) | Garry Knight |
| `ceacbb1603b960ec` [Flyball race at Bark in the Park](https://commons.wikimedia.org/wiki/File:Flyball_race_at_%22Bark_in_the_Park%22.jpg) | Don DeBold |

Photo SHA-1s in the above order: `72f16dbfbc64da6da893b1f59a9da185b7ccfc8f`, `8d7e3a8fb437cc896af1c6dec941a89e53241c04`, `f9b8a6931a6b067fd526dffa9e0606eb622b1c12`. <!-- pragma: allowlist secret -->
Model provenance in MODEL_REGISTRY.md. Three CPU threads, image/annotation
max side 960 px (960×800, 960×539, 960×638); annotation nearest-neighbor
resize. Use PP threshold 0.5 and one SAM2 image-predictor mask per prompt,
never annotation pixels as inference prompts. Give both known-target methods
the same coarse image-observed rectangle fixed before model output:
PP clipped to rectangle, SAM2 box-conditioned. Automatic control uses
center-prior connected component of the baseline as the first SAM2 box.
Measure intersection/union J, foreground recall and boundary F using four-pixel
matching tolerance, not an official leaderboard metric.

| Source case | PP→SAM2 J, known target | PP→SAM2 foreground recall | PP→SAM2 boundary F (4 px) | Automatic PP→SAM2 J |
|---|---:|---:|---:|---:|
| Dive team | .696 → .914 | .728 → .921 | .469 → .755 | .000 → .000 |
| Paralympics | .000 → .674 | .000 → .942 | .000 → .683 | .000 → .000 |
| Flyball | .685 → .700 | **.944 → .700** | .280 → .312 | .429 → .431 |

Two controlled transformations per image (±12 px horizontal, ±6 px vertical,
exposure factors 0.86 and 1.12) tested agreement after inverse warping over
common support. Known-target SAM2 boundary agreement .822–.895 compared to
PP .669–.763 on its two nonempty baseline cases. A stable wrong mask is not
success; these transformed stills do not establish true video stability.
Original PP inference 22–30 ms, SAM2 encoding plus two prompts 1.71–2.25 s,
model build 1.04 s, sampled total process RSS peak 1,154.9 MiB. No GPU or
Windows performance was measured. Separate noncommercial research-only motion
sanity check also found a foreground-loss regression; not product evidence.
**Reject default adoption**: flyball lost 24.4 percentage points of foreground
recall despite improved IoU, and automatic centering missed two off-center
targets. Next prove identity-grounded prompts and complete real moving-subject
recall/edge stability against PP, MediaPipe and RVM.

#### Depth Anything V2 Small relative order from real sensor-aligned frames

[Sturm et al., TUM RGB-D benchmark](https://www.cvg.cit.tum.de/_media/spezial/bib/sturm12iros_ws.pdf)
describes the CC BY 3.0 color/depth captures. Two official image/measurement-only
archives, not their audiovisual variants:
- [freiburg1_xyz](https://webshare.cvg.cit.tum.de/g/rgbd/dataset/freiburg1/rgbd_dataset_freiburg1_xyz.tgz), desk with camera translation, observed archive SHA-256 `a0236d97b8c30cd93b653656d2b6c293ff7c982a4130ef2a1a8beecdb124ef98`. <!-- pragma: allowlist secret -->
- [freiburg3_sitting_static](https://webshare.cvg.cit.tum.de/g/rgbd/dataset/freiburg3/rgbd_dataset_freiburg3_sitting_static.tgz), seated people with intermittent motion, observed archive SHA-256 `6239d4b7f6edcab719b51c76434acdc238d03dad666758b51e6046992a7c3914`. <!-- pragma: allowlist secret -->

Model provenance above. Three preselected windows near 10/50/90% of each
sequence, two actual 640×480 images three capture frames apart (~0.1 s);
12 real images total. Nearest sensor timestamps differed at most 12.15 ms
and 0.46 ms respectively. TUM 16-bit measured depth (5,000 units per meter)
defines reference order only; no model metric conversion or calibration.
7×7 patches required >=95% valid measured pixels, median 0.35–6 m and small
interquartile spread. Sample 1,800 unique unordered patch pairs per frame.
Separated measured orders >=max(0.12 m, 15% nearer range); ambiguous
<=max(0.06 m, 5% nearer range); intermediate not scored in this contrast.
Normalize predicted order within the frame using 5th–95th percentiles;
prototype eligibility requires >=0.08 relative margin, locally coherent
predictions and >=95% near/far pixel classification by the midpoint split.
For temporal control, RGB forward/backward optical flow links real points
and rejects inconsistent track/depth observations; compare sensor-confirmed
stable order and require candidate agreement in both frames. Thresholds set
before inference. Pair counts are correlated patch diagnostics, not
independent subjects or creative comparisons.

| Sequence (six frames each) | Relative orders correct / separated | Single-frame confident correct / wrong | Ambiguous falsely eligible / all ambiguous |
|---|---:|---:|---:|
| Desk translation | 7998/8060 | 7339 / 7 | 202/1199 |
| Seated people | 6880/6942 | 5823 / 4 | 126/1640 |

| Sequence (three actual temporal pairs each) | Order correct in both / stable separated | Raw sign flips | Confident stable correct / wrong or flip | Stable ambiguous falsely eligible / ambiguous |
|---|---:|---:|---:|---:|
| Desk translation | 3439/3460 | 6 | 3175 / 0 | 40/644 |
| Seated people | 3575/3654 | 45 | 2881 / 0 | 69/776 |

Inference 1.06–1.31 s/image on three CPU threads, model load 0.75 s, sample
total process RSS peak 739.1 MiB, no GPU. Combined raw relative rank was
14,878/15,002 correct (~99.2%) on separated patches; 11 single-frame confident
reversals and 328/2839 ambiguous false enables persisted. Two-frame gate
removed observed confident reversals on surviving tracks but still falsely
enabled 109/1420 near-equal pairs. Difficult tracks, invalid sensor depths and
large motion were excluded, limiting generalization. Clean/no-depth baseline
abstains on every comparison and cannot corrupt foreground; candidate enables
some genuine orders but also wrong or ambiguous occlusions. **Do not activate
depth compositing from depth rank/margin or two-frame stability alone.** Next
gate independently annotated moving-subject occlusion edges vs actual rendered
clean treatment, reliable identity/mask support, and target GPU resources.
No claim of metric depth, deployment or human creative superiority follows.

### Additional gaming and animated artist visual evidence

Run 51732073820 verified exact SHA-1, source byte count, source duration and
video-only streams for three separately reviewed editions. Its conditional
dance control (Good Foot Studio Vogue) had no detected cuts in the three
bounded windows and is held outside the measured edit bundle, not presumed
unedited across its complete duration. Alto's Adventure official game
trailer (17 observed cuts, bounded coverage .24722) and the explicitly
silent Caravan Palace animated video (5 cuts, .22778 coverage) contribute
visual color/cut metadata only. Neither has sufficient bounded-shot
coverage for a pace prior, no music was fetched or analyzed, and no
actual model content description was produced. Total: 61 measured works,
39 described, 57 independent potential style votes, 10 supported paces.

### Reference still observation coverage and evidence boundaries

A matched 20-second silent visual control has ten rapid source color changes
in its first two seconds, then a held green middle and blue ending. The
actual baseline decoder at the verified runtime produced 11 histogram change
events, but the original reference selector showed only six monochrome
frames from 0.25–1.5 s. It omitted both later colors. The revised selector
reserves five timeline coverage anchors and fills up to four additional
cut-adjacent positions, or the largest remaining gaps. The same decoded
control now supplies nine stills spanning 0–19.75 s, including the green and
blue regions. Existing curated window samples retain their supplied offsets.
Invalid timestamp coordinates or ambiguous model results abstain; the
numeric visual profile survives.

The identical visual/numeric input with conflicting title and view metadata
produces byte-identical model request data. Model-generated coordinates,
transition and effect intensity numbers cannot enter new observations; the
selected decoder-grid timestamps are retained as bounded source-second
coordinates, not claims about exact original PTS. Historical indexed/seed
observations remain intact; the director's reference advice receives measured
metrics and advisory still descriptions without guessed motion/transition
values or fabricated zeroes. This does not change numeric style priors or
reference retrieval. Three focused regression tests exercise real silent
pixels, metadata independence, scope validation and legacy advice projection.
No model inference, media acquisition, new dependencies or human-preference
result; independent real-model validation and matching remain necessary.

### Winning source-soundtrack excerpt regression

`choose_music` is the candidate selector for explicitly requested music
from local source footage. On runtime 5263a74 it discarded the target-aware
winning section and returned the preparer's earlier default timing. A
feature-only 16 s recording and 6 s edit fixture had a drop at source 2 s.
The intrinsic start was 2 s; target-aware scoring selected 0 s, retaining
the two-second build and the drop at 33% of the edit. The old return
incorrectly kept source 2 s (no interior edit-clock drop). The corrected
return commits source 0 s and edit-clock drop 2 s, and records the selected
section reason. A separate 12 s / 4 s fixture chose source 4 s instead of
the intrinsic source 0 s: the old return offset was wrong by 192,000
samples (4 s at 48 kHz), now exactly aligned to the selected source window.
Both fixtures verify relative beat/strength data; the second also verifies
beat kinds, phrase and downbeat timestamps. Later lead recalculation cannot
replace the committed excerpt. These are numeric analyzer fixtures only;
no sound, waveform, song download, authorized recording playback or audio
decode. They establish the correct selected time base, not music detector
accuracy, subjective fit, or human-editor superiority.

### Integrated 61-work and output-quality checkpoint

The preceding 33-work published runtime passed both real Qwen visual
pilots: all four candidate videos decoded 360 silent frames with no
reported freeze, black-frame, flashcut, softness or repeat faults. The
family winner retained all three distinct story anchors, complete source
order [1,2,0,0,0], and the newborn sample at source 8.619469 s. NASA
selected three ordered source-time anchors and 17/17 valid model calls.
The exact corrected Windows fixture snapshot passed 446 eligible checks
(including two optional skips), installation and health.

The new integrated 61-work snapshot has 61 distinct measured works,
39 model-described, 57 potential independent votes and 10 supported
pace profiles. It passed 476 of 478 eligible offline checks (two
intentional optional Librosa/ModernGL skips, seven historical
non-silent-audio-generating fixtures excluded). This includes full-picture
review sheets, vertical typography visibility, independent hit
corroboration, exact winning source excerpt offsets, deterministic
queued preferences/remake identity, bounded title-independent still
observation, and independently reviewed numeric-only seed expansion.

The original 22-work semantic and separately preregistered 49-work
genre holdouts remain frozen. The latter exposed a serious lexical
relevance gap: 16/28 positives correct-first, 19/28 top-three, 10/12
absent cases falsely admitted. It remains a failed creative relevance
gate to improve, not evidence of human superiority or a tuned threshold.
Re-isolation of the exact 49-record prefix reproduces its original
metrics; no added works alter its labels. Real hosted render and Windows
validation of this new snapshot remain required. No livestream, owner
PC, actual authorized audio recording, or human preference has been
verified by these offline controls.

Hosted Windows run 51733548302 reached all 478 eligible tests. Eight
reference test fixtures opened the new Unicode-rich public seed using
the Windows default CP1252 decoder; all eight failed at the same UTF-8
byte before their assertions. Production bootstrap already reads JSON
bytes and validates the exact digest. The corrected fixtures use explicit
UTF-8; the source seed and all runtime files remain unchanged. The exact
corrected candidate must rerun the native Windows gate.

### Published 61-reference checkpoint and native target hardware

The 61-work snapshot completed both hosted genuine Qwen3-VL:4B
model-driven visual editing pilots. The family selected [1,1,2,0,0,0]
source progression, with all three retained source-time anchors and the
newborn reveal sampled at 8.616526 s; both family candidates decoded
360 silent frames with no reported technical faults. NASA selected a
clean 360-frame silent candidate with three retained source-time
anchors (17/17 valid model calls); the frozen alternate was not selected.
The corrected UTF-8 test-only snapshot completed the exact hosted Windows
install/health and all 478 eligible tests (476 passes, two optional skips).

An isolated native check of the preceding published 33-work checkpoint
on the target RTX 3080 Ti/12 GiB Windows system verified:
- PyTorch 2.6.0+cu124, CUDA available; 256×256 GPU matrix computation
  produced exactly the expected value 256.
- Existing Qwen3-VL:8B identified an in-memory red-square visual control.
  The editor's own structured model request returned the correct
  JSON color response in 5.03 s after the local model was available.
- FFmpeg 9.1's h264_nvenc encoded 30 silent test frames, zero duplicate
  or dropped frames, exit zero. The test was 320×180, not a 1080p speed
  or resource-capacity benchmark.
- Exact public source manifest verified 118/118 files; 66 native
  visual/director/AV controls passed with AI downloading disabled,
  excluding the historical non-silent marker fixture.

These verify actual target components and native controls, not the
complete Telegram delivery workflow, 1080×1920/60 fps performance,
authorized soundtrack listening, or comparative human creative taste.
No existing installation, private data, or model weights were modified.

### Sole-source timestamp continuity: decoded before/after and nonlinear control

The recent hosted family pilot [run 51727945560](https://github.com/awadaad/lplplwok/actions/runs/51727945560/job/159909940351) rendered both trials cleanly. The selected source sequence was [1,2,0,0,0]; the selected final source windows started at 0, 2.75 and 7.8861358 seconds in the same late excerpt. All three named anchors were sampled, including the newborn at source 8.619469 seconds, output frame 338. Those observations support the existing three-source check, not an independent viewer preference result or proof that every model call succeeded.

A remaining objective defect appears when the entire edit uses one source: even three valid increasing model anchor timestamps cause the three-distinct-source admission check to abstain. A clean filler rewind and a forward-order control both received the same unverified chronology penalty. A procedural 12-second silent visual contains an independently decoded moving timestamp marker. Both original five-shot controls had 75 output frames, identical silence, all three original anchor samples (output frames 7, 37, 67), and no black, frozen, flashcut, soft or repeat flags.

| Actual decoded shot midpoint marker seconds | Chronology | Story penalty |
|---|---|---:|
| Original rewind: 1.429, 3.429, 5.429, 2.476, 10.476 | unverified | 1 |
| Original forward control: 1.429, 3.429, 5.429, 7.429, 10.476 | unverified | 1 |
| Bounded corrected edit: 1.429, 3.429, 5.429, 7.048, 10.476 | consistent | 0 |
| Explicit nonlinear control: 1.429, 3.429, 5.429, 2.476, 10.476 | not requested | 0 |

The new sole-source case requires three actual observed cards with strictly increasing timestamps in the only input and the existing explicit sequential, untimed silent brief gate. It keeps all anchors, shot clocks and fixed windows, and selects eligible nonoverlapping filler using the existing bounded global path. The corrected render again had 75 frames, identical silence, the same sampled anchors and no technical flags. The already ordered control remains unchanged, and the nonlinear control deliberately retains the rewind. Missing, duplicate, non-increasing, unobserved, extra-source and overlapping fixed-anchor inputs fail closed rather than invent chronology. The final gate verifies compact actual source-reader evidence, not just planned intervals. Reproduce in `tests/test_director.py`. No new Qwen inference, real media download, or expert preference claims accompany this test.

### Prevent false exclusion from a coarse scene-bin boundary

Matched 720p silent procedural sources contain the same visible red event
at 1.625 seconds, in the intended [1.125, 2.125] source window. They differ
only in hard full-picture cut timing. The actual dense decoder measures
2.200 seconds for the cut wholly after the window and 2.067 for the cut
inside the matched negative. Both candidate locations have per-step
quality .944 and strong measured movement; the red event occupies about
0.9% of the decoded observation frame. A separate complete decoded
window confirms the large picture change occurs inside only the negative.

| Source window | Actual cut time | Exact clean check | Prior penalty / storyboard | Corrected penalty / storyboard |
|---|---:|---|---|---|
| Cut wholly after window | 2.200 s | clean | 1.5 / excluded | 0 / observed, eligible |
| Actual cut inside window | 2.067 s | not clean | 1.5 / excluded | 1.5 / excluded |

Both exact timestamps were quantized into analysis bin 8. Previously the
merged coarse-bin penalty contradicted the exact clean-window decision
and hid the valid picture from all three grounded story phases. The
corrected path records bins added solely by exact detections, and ignores
only a marked final partial bin whose entire exact cut evidence is outside
the queried window by at least 40 ms. Independently observed coarse flags,
unverified provenance, near and interior cuts, bad windows, stillness and
person identity exclusions remain conservative. The same actual card
images and candidate set reach the story adapter; a bounded fixture reply
can now choose the correct marker payoff, while the actual-cut control
cannot. No new model inference, soundtrack, final creative preference,
or population-level semantic accuracy is claimed.

### Anchor source-time proof versus known renderer erasure

A matched 90-frame silent procedural export contains a distinct observed
payoff marker at source 1.5 s, output frame 45; the actual source marker
contrast is 186.92. A bounded strobe replaces the full picture with
black or white over the seven frames carrying that marker. Prior
source-reader-only evidence still declared the payoff retained with exact
source time and story penalty zero, despite decoded marker contrast of
zero. This is separate from chronology, which may remain correct.

| Actual decoded control | Marker contrast at reveal | Reader proof | Corrected retained / story penalty |
|---|---:|---|---|
| Visible marker | 187.95 | exact | true / 0 |
| Full-picture replacement over marker | 0 in all seven marker frames | exact | false / 1 |
| Strobe away from marker | 187.95 | exact | true / 0 |
| One-frame strobe at exact anchor | zero at exact erased frame; visible adjacent in-tolerance frame | exact | true / 0 |

All controls keep the same shot clocks, source windows, 90 decoded frames
and identical intentional silence. The long strobe also independently
flagged a flashcut; it is not claimed to be a technically clean render.
The corrected audit retains the nearest raw source-reader sample and
separately considers nearest non-erased and explicitly erased samples
after the renderer's full-picture strobe branch. A payoff-erasing effect
stays permitted but is no longer credited as source-picture retention;
a visible in-tolerance adjacent sample can still pass. The measured
impulse evidence has the same distinction. The existing candidate rank
now charges the erased story phase and the repair guard rejects losing
an already retained visible phase. The code only detects the known
full-picture replacement, not arbitrary semantic occlusion, grading,
caption or crop correctness. No model or real media was downloaded;
this is a decoded pipeline regression, not expert creative preference.

### Directed subject filler: symbolic insert allowance

On exact baseline `5263a74`, a seven-second silent, non-looping marker montage
with three independently decoded red subject sources and one clean blue
symbolic-insert source had 15 confirmed clean one-second subject windows.
The grounded hook/payoff/resolution selections survived identity enforcement,
montage review and rendering, but two unanchored shots still used blue inserts
despite an explicit zero insert allowance. The decoded output sequence was
`[subject, insert, subject, subject, insert, subject, subject]`: technical
QC notes were empty. The later role planner had bypassed the original
quota-aware candidate selection.

Restore that existing allowance on the realized source windows of directed
subject edits, before intentional callbacks, A/B flicker and looping effects.
Replace only excess explicitly labelled inserts, and only with independently
confirmed non-b-roll footage passing full-window identity, cut, quality and
non-overlap checks. Preserve the actual output durations, story targets, and
allowed symbolic inserts. Leave any shortage visible in `story.insert_budget`
without choosing unconfirmed, rejected or reused footage to fill it. This
is not a generalized semantic relevance or motif detector; it does not claim
a hard quota after subsequent deliberate motifs or independent repairs.

The matched corrected seven-shot output decoded all red subject markers at
zero allowance, and retained exactly one blue insert at allowance one. Each
105-frame output retained all three rendered anchor observations (baseline
and zero-allowance control: output frames 7, 52 and 97); QC notes were empty.
Unknown identity and deliberately rejected windows correctly retained the
existing inserts instead of inventing a substitute. Sources are retained,
not removed from the candidate pool. The fixed cut grid and bounded known-card
reply isolate selection from rhythm and unavailable vision inference; all
motion, quality, source cuts, and red/blue marker identity come from actual
decoded procedural visuals. No protected media, model downloads, or music
were used, and this is not a human preference proof.

### Longer directed edits: optional replay versus grounded resolution

Exact baseline `5263a74` had a six-shot threshold in the optional seamless
visual loop: it rewrote the last shot to precede the opening source window,
possibly moving the opening too, without checking directed anchor evidence.
The same decoded silent procedural inputs and grounded numbered-card choices
(source 0 at 2.125 s, source 1 at 5.875 s, source 2 at 5.125 s) retained the
three phases in a five-second loop-styled edit and a seven-second non-loop
control. At seven seconds with the loop style, the optional splice erased the
resolution. The subsequent ordinary identity/quality review merged the end
into a two-second replacement and did not recover the selected event.
Technical QC remained clean but actual `story_lost` was one.

Independent full-picture texture fingerprint matching of the final 15 decoded
output frames confirmed the failed long version displayed source 2 frames
57–70, rather than the intended ending window frames 70–84 at 15 fps. The
actual target frame 77 appeared earlier, at output frame 36, not in the
resolution. The shorter control instead retained the selected resolution at
output frame 67, and the longer non-loop control at frame 97.

The visual loop now proposes both endpoint changes without mutating the plan,
then applies the existing retained-story guard. A conflicting proposal is
withheld and recorded in `story.visual_loop`; both grounded endpoints remain
unchanged. Audio/no-fade loop styling, output duration, nonlinear shot choices
and nondirected visual loops are unaffected. A transactional test confirms a
would-be relocated hook is not partially changed on rejection. No restriction
is added to the same loop in an ungrounded treatment.

The corrected seven-second loop-styled render retained the exact non-loop
control's timeline, decoded 105 frames and all three rendered anchor samples.
Its last 15 decoded frames independently matched source frames 70–84 with
minimum normalized texture correlation above 0.99; the selected resolution
was observed at output frame 97, `story_lost=0`, QC notes empty. A nondirected
control still rendered the source-continuity loop. Fixed cut slots and the
bounded known-card reply isolate the allocation bug from model inference;
source identity, visual motion, cut/quality features and source-frame matching
are measured from actual decoded procedural pictures. No protected media,
model downloads or music were used. This is a story-evidence regression test,
not a claim of human preference.

### Combined story integration on corrected 61-work snapshot

The five prior source-window, chronology, rendered-anchor, insert-budget and
visual-loop review patches were applied together on the exact corrected
61-work base `0041a113d552b94002e07ca0e2fff8e7d3279577`. All original 61 seed
records and all existing reference, contact-sheet, color, typography,
transport and timing changes were preserved. Runtime hunks applied without
conflicts; the independent appended test and documentation sections were
combined, and the previous chronology scope paragraph was updated exactly.
No protected media, model downloads or music were used.

The combined local suite ran 487 eligible checks, with 485 passed and two
optional-package checks skipped (Librosa and ModernGL). Seven historical
non-silent audio-generating fixtures were excluded as in the earlier runs.
The actual decoded controls all passed together: sole-input timestamp rewind,
exact-cut boundary eligibility, strobe-replaced anchors, allowed versus
excess symbolic inserts, and short/long optional replay source-time matching.
The longer optional replay control retained one allowed insert in both
matched treatments while preserving the exact resolution. This checks
integration regressions, not elite human preference, model performance,
Windows runtime readiness or live Telegram success.

### Independent whip direction at successive joins (visual-only)

The audited `5263a74` planner stored one mutable `tdir` on both sides of
adjacent shots. A second join could overwrite the middle shot's incoming
camera direction, even when it was only a flash. Keep separate incoming and
outgoing directions; older plans with only `tdir` retain their camera behavior.
Normal reference-vote and heuristic planners, the forced drop route, and the
template planner now agree on the per-join assignment. This does not change
the chosen transition type, strength, length, source or cut timing.

Paired Linux renders used three constructed silent 320×180, 60fps sources with
a bright vertical landmark moving vertically. The actual frame writer, reader,
long shutter blur and libx264 encoder ran; the test replaced the audio
master/mux boundary with video-only output. Both versions decoded 144 frames
with identical source-time traces (48 per shot, relative 0–0.78333s). Measured
landmark displacement over the last four frame intervals before and first
four after each join, in decoded pixels:

| Intended first whip | Legacy outgoing / incoming | Corrected outgoing / incoming |
|---|---:|---:|
| Left | -47.47 / +60.60 | -47.51 / -60.45 |
| Right | +46.53 / -60.48 | +46.48 / +60.60 |

The unintended reversal disappeared in both mirrored cases. The following
opposite-direction join's measurements were unchanged; same-direction whip
and hard/flash-only controls were decoded byte-identical across the entire
master. This is a bounded continuity regression, not evidence that a selected
whip suits unfamiliar footage or that the edits beat human work. Three
focused tests passed. Reproduce with `python -m unittest discover -s tests -p test_transition_direction.py -v` on an isolated silent test installation.

### Fast retime shutter at a source cut (visual-only)

The `5263a74` stream reader averaged trailing native frames for fast playback
without the decoded-scene guard already used by DIS and RIFE. It could mix a
previous scene into the first frame of the new one. The fast shutter now stops
at the first adjacent frame pair with an unsupported scene-continuity check;
this leaves timing, other interpolation, and intentional edit effects alone.

Paired Linux renders used constructed silent 192×108, 60fps sources with a
moving landmark, an eight-bit native frame code and a known source hard cut.
The real frame writer, reader, DIS fallback and libx264 encode ran. Only the
audio master/mux boundary was substituted with video-only output; optional
RIFE inference was disabled for this test. Source background decoded luma
was 62 before and 181 after the cut. In the first new-scene output frame:

| Treatment | Native/output frame | Legacy luma | Corrected luma |
|---|---:|---:|---:|
| Constant 3.2× | 96 / 30 | 99 | 179 |
| Integrated variable-speed ramp | 54 / 81 | 120 | 179 |

Both corrected frames decoded the exact native time-code index. The old/new
reader traces were identical (60 and 108 output frames respectively), and
background luma outside the two-frame cut window was unchanged. Continuous
fast-motion masters were decoded byte-identical with and without deliberate
stutter/rewind, including repeated and backward source samples. An A-B-A
control also rejects blending across the latest boundary despite a similar
earlier picture. Three focused tests passed. Reproduce with
`python -m unittest discover -s tests -p test_fast_shutter.py -v`.

The existing visual continuity heuristic is conservative, not a complete cut
classifier; abrupt within-scene motion can also shorten the trailing shutter.
These controls verify a specific unwanted dissolve, not all scene detection,
actual RIFE/NVIDIA performance, or improved creative preference.

### Kinetic subtitle viewport (decoded silent controls)

The `5263a74` kinetic ASS generator positions a block at x=.27/.73 on
landscape and center on portrait, regardless of its glyph width. Long words
could be cut off. Width estimates from a different installed typeface are
unsafe: on this Linux runtime the default Impact request fell back in libass
to OpenAI Sans, while the separate Pillow font finder returned Bebas Neue.
The viewport fit therefore measures potentially oversized blocks with the
actual local libass provider, using silent quarter-resolution overscan and
explicit line breaks at full animation scale. Batches contain at most 24
frames; safe estimated blocks bypass the subprocess, and unavailable probes
use conservative local estimates. Translate first; only reduce the whole
block proportionally if it physically cannot fit. Keep text, per-word font
sizes, reveal times, red emphasis, and already-safe animation unchanged.

Paired Linux libass/libx264 visual controls used authored placeholder words
"Uncharacteristically Electroencephalographically", an Arial Black request
(the local provider selected its fallback), and the actual supported output
rasters. Ink retention compares each word's decoded mask area against an
unclipped wide overscan reference rendered at that variant's font scale;
proportional shrink is therefore not misreported as missing letters.

| Output | Emphasized word legacy retention | Corrected retention | Final scale |
|---|---:|---:|---:|
| 1920×1080, subject left | 82.13% | 99.46% | 100% |
| 1920×1080, subject right | 80.82% | 99.47% | 100% |
| 1080×1920 | 63.47% | 101.33% | 57% |

Small values over 100% reflect chroma/codec mask threshold differences.
All corrected words stayed inside the picture at early/late reveals, the red
word did not appear before its authored start, and short controls produced
byte-identical ASS and decoded frames without probing. Classic captions are
unchanged. A forced unavailable-probe control retained both words without
clipping, but used a more conservative smaller size. The measured one-block
layout overhead was 65–74ms on this Linux host. Three focused checks passed;
run `python -m unittest discover -s tests -p test_kinetic_viewport.py -v`.
No claim is made about arbitrary fonts/scripts, extremely oversized words,
subject occlusion after repositioning, Windows font rendering, or human
preference. No user media or soundtrack was accessed.

### Absolute visual layer clock (decoded silent controls)

The `5263a74` renderer sampled global overlays at the unquantized planned
shot start plus local frame time, even when cumulative frame allocation put
the actual cut slightly earlier or later. Global visual effects now use the
written output frame index divided by FPS. Shot-local camera, retime and
transition clocks, selected source windows, and frame allocation are unchanged.

Paired Linux renders used a constructed 320×180, 60fps silent moving marker
source, the actual TypeLayer typography compositor, frame writer, libx264
encoder, and independent ffprobe presentation timestamps. The authored fully
opaque visual layer had an explicit end timestamp, separate from the
fractional first-shot duration. At output frame 42 (actual PTS 0.700 s):

| Planned first shot / layer end | Legacy layer clock | Legacy bright ink pixels | Corrected ink pixels |
|---|---:|---:|---:|
| 0.479 / 0.700 s | 0.695667 | 1083 (unwanted) | 0 |
| 0.488 / 0.701 s | 0.704667 | 0 (missing) | 1083 |

Both joins are allocated at output frame 29 (0.483333 s); the corrected
layer clock is exactly 0.700 s at frame 42. Each pair preserves all 72
encoded frames, independently decoded PTS, and actual source reader traces.
The final visible frame changes from 42 to 41 in the first case, and from 41
to 42 in the mirrored case. A frame-aligned 0.500 s join produced a
byte-identical decoded master. The test only substitutes a video-only mux
for the audio master boundary and reconstructs the legacy global-clock input
at the unchanged layer compositor. No soundtrack or model is involved.
One focused regression passed; run `python -m unittest discover -s tests -p test_effect_clock.py -v`. This verifies global effect timing, not creative
choice, arbitrary subtitle timing, or human preference.

### Combined post-61-work visual review

The five independent corrections above (source-to-active-picture tracking in
`evaluation/README.md`, per-join camera direction, cut-safe fast shutter,
kinetic ASS viewport, and global visual frame clock) were reapplied together
to the corrected 61-work checkpoint `0041a113`. No reference profiles,
creative-selection policies, TypeLayer vertical bounds, alpha compositing,
or full-picture critic-sheet implementation were replaced. All five paired
visual regressions and the neighboring existing typography, critic-sheet,
alpha and RIFE safeguards ran together: 26 focused tests passed on Linux.
The source-time/crop coordinate conversion remains separate from the global
output-time conversion. This remains a review checkpoint, not a release or
an independent human-preference validation.

### Fixed technical window and multi-candidate visual comparison

A deterministic mock judge exercised the actual `compete`, `review_pair`, and
`compare_sheets` path, using valid disposable color-marker PNG sheets and
measured-rank fixtures. The existing swapped-order gate correctly mapped
images and evidence, but pair-local eligibility allowed cost drift: with
A=.10, B=.14, C=.18 and identical hard ranks, both orientations confirmed
B>A then C>B. The old tournament chose C, .08 worse than the technical
leader and outside the intended .05 margin. With a deterministic cyclic
judge A>B, B>C, C>A, the old tournament chose C/A/B for orders ABC/BCA/CAB,
even though every individual pair passed swapped-order confirmation.

The fixed window is always anchored to the best completed technical rank.
The ratchet control now selects B=.14; C is excluded without a model query.
All six permutations of the cyclic control select the technical leader A
(.10); both images and numeric evidence are checked against the mapped trial
identity in every simulated request. A nontechnical provisional winner
must have swapped-order confirmed wins over every other eligible completed
candidate, using cached pairs (including failed/abstained comparisons),
stopping at the first missing confirmation or loss and selecting the technical
leader instead. No extra inference when the technical leader already wins.
The four-way transitive control retains true mocked champion D using at
most five pairs/ten visual requests (three initial, two confirmations); the
usual two-candidate comparison still takes at most two requests. No new
models are loaded; retain only the provisional and technical leaders as full
render results, with lightweight evidence for other completed candidates.

Explicit null-winner uncertainty and optional reviewer exceptions fall back,
while cancellation propagates. The hard story/QC controls permit zero
reviewer calls and reject attempts to override technical gates directly.
Six focused regression tests passed through this interface. The tests use
mocked judges and numeric controls, not actual Qwen inference, new media or
soundtrack generation. This does not measure real positional bias, taste,
creative superiority, or human preference.

### Decoded black-frame scope and repair regression

Five new visual-only regression tests encode moving 120-frame, 30 fps
control masters, independently decode every frame, and verify exact black
frame counts with the existing pixel criterion (mean <5 and standard
deviation <3). All controls have no audio stream. The prior QC exempted an
entire dark run by its midpoint, or any blackout in a shot containing one
planned black hit. A planned six-frame hit plus an unrelated 12-frame
blackout later in the same shot gave no black, freeze or flashcut flag.
The corrected QC masks only the planned hit and flags the actual later
2.10–2.50 s defect. Planned hit alone remains clean. A .9 s black opening
previously escaped its midpoint exemption; the legacy .5 s allowance now
leaves a measured .4 s residual. Production passes actual opening/closing
fade timing (and real end-card interval) from the renderer; loops do not
invent fades. Breaks and card/reference-dark spans preserve their declared
scope. Low-light moving detail remains distinct from true black. A six-frame
unplanned run split across a cut flags both three-frame intersections; a
five-frame run stays below the existing .2 s threshold. Fractional shot
boundaries use the same cumulative frame allocation as the renderer.

The matched repair control independently decodes .3 s black on each of two
shots, then removes the first while worsening the second to 1.1 s. The exact
prior `qc_render` and `accept_shot_repair` accepted the changed render, because
only one defective shot remained. The corrected per-shot duration guard
rejects this regression, and accepts removal of the first defect when the
second remains .3 s. Existing freeze, flashcut, story and other hard gates
are unchanged. No model inference, media acquisition or audio generation;
these are direct rendered-picture and repair-gate controls, not evidence
of subjective quality or human preference.

### Decoded repeated-shot false-positive control

The old repeat gate compared only one normalized grayscale midpoint. On
actual silent decoded 45-frame shots, a fixed textured background and
moving square traversing left-to-right versus right-to-left produced a
midpoint correlation of .9998. The previous QC reported `(0,2)` as a
repeat and the existing director targeted the genuinely distinct later
shot for repair, despite no other faults. The identical A/B/A sequence was
also (correctly) detected. A second, smaller six-pixel subject control
produced whole-frame correlations .9785–.9998 at all five temporal samples,
yet the signed motion residual correlations were only 0.000–.327. Thus
checking additional stills alone would not distinguish that action.

The corrected gate retains the .96 midpoint prefilter, then checks five
bounded actual decoded samples using renderer frame allocation. All five
picture comparisons must agree, and at least two meaningful signed motion
residuals must match; static or short evidence abstains instead of silently
ordering source replacement. The 16-pixel opposite-motion control has no
other faults or repair target, the smaller control also abstains (all
picture similarities exceed .96), and both true duplicate controls remain
detected. A mildly regraded exact duplicate is also retained as a positive
control. This is measured motion evidence only, not inferred actions or
identity. No additional frame decode or model request.

The existing planner's deliberate 3–4-shot musical callback now records
its original anchor and actual source-window coordinates. A repeat is
exempted only for that exact, still-valid pair; stale or duplicate markers
do not authorize blanket exceptions. Actual decoded intentional callback,
reassigned source window, duplicated provenance, and a corrupt callback
with an unrelated true-black fault verify the intended distinction. Hard
QC and story repair gates remain independent. Four visual-only regression
tests passed. No source media, model inference, soundtrack generation,
subjective editing-quality or human-preference claim.

### Matched intended-picture detail versus cross-scene texture

The prior soft-shot QC used a single midpoint's Laplacian variance relative
to the unrelated edit-wide median. On a clean seven-shot visual-only control,
the intended moving smooth portrait-like geometric subject had Laplacian
variance 340.501 and its decoded master 348.444 (no measurable raw detail
loss). The unrelated textured-shot median was 4456; the old detector flagged
shot 3 as soft and the director targeted it for replacement, with zero other
faults. The corrected decoder preserves the shot instead of treating its
legitimate texture as blur.

The actual renderer records one numeric detail/contrast sample for each
eligible interior shot after its intended camera, motion blur, glow and
other in-picture effects, immediately before encoding. It uses the same
160×90 raster as the existing QC. Compare the exact decoded frame against
that sample only with verified output frame/geometry and matching source
window. Contrast-normalised detail distinguishes deliberate contrast changes
from severe information loss. No source frames are retained, and unresolved
seeks, stale references, later ASS overlays and existing exclusions keep the
legacy path. The matched gate vetoes relative softness only when detail is
preserved, and reports a hard fault for independently demonstrated severe loss.

Paired silent visual controls:

| Intended picture | Raw detail before → after | Contrast-normalized retention | Corrected soft QC |
| --- | ---: | ---: | --- |
| Clean low-texture portrait | 340.501 → 348.444 | 1.0216 | preserved |
| Deliberately softened picture | 41.744 → 53.747 | 1.3001 | preserved |
| Post-filter contrast scale, no blur | 340.501 → 68.205 | 0.9980 | preserved |
| Severe injected blur | 4496.468 → 6.153 | 0.0231 | detected |

The severe-loss test has only three shots, hence no legacy five-interior-shot
median; it still triggers the existing soft-shot repair target. Four decoded
visual-only tests passed (including invalid frame/source/geometry controls),
and the existing silent story-render control confirms the actual renderer
records its correct global midpoint index, while preserving the original
first/last-shot exemptions. This measures a pixel-level engineering gate,
not whether a source is inherently well focused, actual model inference, or
human creative preference.

### Combined rendered-QC and visual-selection review

Integrated the four reviewed changes above onto the 61 measured visual work
checkpoint `0041a113d552b94002e07ca0e2fff8e7d3279577`, preserving the existing
full-picture contact-sheet layout, reference observation, creative story gates,
source chronology, beat and delivery changes. The two merge conflicts were
adjacent repeated-picture/matched-sharpness code and the independent color
midpoint/detail helpers; both measured pathways and the full-picture review
remain intact. Earlier individual benchmark observations remain local engineering
evidence, not a held-out human preference result.

### Whole-recording tail bound for scored song windows

A numeric 12 s analyzer fixture with an 8 s requested excerpt has a
last legal start of 4.0 s, a median beat interval of 0.55 s and a
measured drop at source 6.1 s. The valid 3.9 s pre-drop estimate snapped
forward to 4.2 s on runtime 5263a74. The invalid window ranked highest
using truncated features, emitted an empty-slice warning, and a named
best-part request reported 4.2 s before silently clamping to 4.0 s
(200 ms / 9,600 samples). Automatic audition discarded that invalid
window and chose source 2.3 s. The corrected scorer retains the valid
3.9 s estimate, scores the full window at its actual sample-grid offset,
and both named best-part and automatic selection use 3.9 s; the
edit-clock drop is 2.2 s. A 7.5 s request still uses the valid 4.2 s
downbeat, and an explicit timestamp at the exact 4.0 s limit stays fixed.
An additional fractional-sample tail control verifies offsets are rounded
into the legal source interval rather than beyond the end. Four focused
numeric tests exercise these boundaries and matching relative strength and
beat metadata. No waveform, recording, music generation, external media
or audio decode was used; this does not evaluate musical taste or accuracy
of the underlying beat/drop detector.

### Exact soundtrack mix window and gain-reference regression

The 5263a74 mixer used a 200 ms processing tail as extra source samples
when measuring the soundtrack peak, although those samples were discarded
before delivery. A silent spy recording showed that the mixer requested
9,600 more source samples than `score.excerpt` recorded in the provenance.
A separate mocked **peak-feature** control gives the wanted excerpt a
numeric peak of 0.10 and the unrelated discarded tail a peak of 0.80.
The old normalization queried the 0.80 peak (nominal gain 1.125);
the corrected mixer queries only the selected interval (nominal gain
9.0), removing a possible 18.06 dB pre-master soundtrack gain error.
This does not predict final decoded loudness. The actual controls remain
all-zero PCM, not generated musical/audio content. The mixer now reads
exactly the same rounded sample count as excerpt provenance and uses
zero padding for its existing processing buffer. It preserves exact
endpoints in both montage and talk modes, plus silence when the recording
is shorter, without changing ducking, fades, or mastering filters.
Three focused regressions failed before the correction and pass after it;
the existing no-music silent-source check also passes. No recording was
opened, music generated, or non-silent audio encoded; musical quality
and real decoded loudness remain untested here.

### Retimed speech-caption source-clock boundaries

A numeric dialogue shot occupies edit time 0.40–1.90 s and resamples one
second of source time into 1.5 s. On 5263a74, a word wholly removed by the
source trim was captioned, the tolerated partial first word began before
the shot, and the 80 ms word-display floor plus caption holds could cross
its end. Actual generated ASS metadata recorded cinematic caption
0.38–2.47 s and classic final caption 1.84–2.17 s, including unrelated
montage frames; the cinematic text included the removed word. Another
control showed a classic caption group containing a word from the next
source shot before that shot began. The corrected word mapping intersects
its linear audio-resample interval with the audible shot, retains the
three actually accepted words and leaves input text unchanged. Both
caption styles now end by 1.90 s and start no earlier than 0.40 s; groups
never carry different-shot words. ASS centisecond boundaries round
inward (0.4049–0.9059 s becomes 0.41–0.90 s), and an accepted short
boundary-limited tail cue remains scheduled without requiring another
shot; its animation is bounded accordingly. Four focused authored-text
and numeric-timestamp tests failed before and pass after. No recording,
protected lyric, speech model, audio generation or visual render was
used in these controls; these checks establish emitted caption timing,
not ASR accuracy, perceived legibility or aesthetic preference.

### Explicit source-only soundtrack precedence

On 5263a74, `original`, `nomusic` and `ownsound` set the source-sound
option but the Telegram worker still supplied an earlier uploaded song
path to the renderer. The ordinary phrasing `no music` or `without music`
also failed to set that option. Queuing a source-only edit could append
and consume a pending song or exact timestamp, and a visual template
could introduce its own recording despite the explicit source-only brief.
Five mocked entry-point regressions exposed these paths. The correction
suppresses the saved uploaded path only for the explicit source-only
job, preserves the saved preference for later eligible jobs, and leaves
one-off pending music choices/timestamps intact through single-job and
durable album admission. `no music` uses the existing source-only policy
without reinterpreting a quoted hook or explicit song title. An explicit
named song still overrides a saved upload. The visual template retains its
8 s duration in the source-only control but its soundtrack is not loaded;
ordinary template-sound use is unchanged. Source-only means retaining the
source's available audio, not muting it. All five focused tests pass after
the correction, with fake file metadata, mock render calls and numeric
analysis data only. No recording, protected track or lyric, model,
non-silent audio generation or media retrieval was used. This is request
precedence verification, not audible/rendered quality evidence.

### Final Telegram preview preserves the selected master audio and clock

The 5263a74 competition verified the selected HQ master, then accepted the
Telegram preview without independently checking its audio or timeline. A
silent/black 1.03 s control encoded 31 picture frames and decoded 50,176
stereo samples from both files. The old preview's second AAC encode
changed its declared audio duration from 1.030 to 1.045 s (15 ms), even
though decoded all-zero PCM bytes coincidentally matched. Explicit first
video/audio stream mapping and AAC stream copy preserve the original
clock, 31 frames and exact decoded sample hash and count. The preview
reserves the already-mastered audio bitrate rather than cheaply
re-encoding it. Before delivery, an independent decoder and container
clock check now compare the actual preview with the selected HQ: decoded
audio hash (including sample length), picture frame count, relative
audio-video start and both declared durations. Clock tolerance is one
48 kHz sample. Mock negative controls for missing/short audio, truncated
picture, a 50 ms audio start shift and 15 ms duration drift previously
inherited successful master status; none can be delivered now. A failed
preview retains the selected HQ before the optional encode. If it is
within a conservative 45 MiB delivery budget and independently passes the
same checks, send that unchanged HQ; otherwise report that the HQ remains
saved without delivering unchecked preview bytes. Intentional silence is
accepted when present on both verified streams, not when the stream is
missing. Four focused cases and the existing winner-only preview test
pass. The only actual encoded control is silence and black picture; no
non-silent audio, song, recording, protected media or model was used.
This establishes transport integrity, not real song alignment accuracy or
creative/human preference superiority.

### Explicit sound-effect opt-out takes precedence

On 5263a74, `original 8s no sfx`, `without whoosh` and `sfx off` each set
`sfx=True` and triggered the hit, whoosh, riser and sub-effect functions in
a controlled mix. The leftover negative word could even alter a subject
(`Driver edit without whoosh` became `Driver without`). The corrected
parser isolates explicit exclusions after song names and quoted hooks,
sets the existing single SFX gate to false, and prevents a contradictory
positive effect token from re-enabling it. Ten negative phrases and four
conflicting-token controls now invoke zero effect functions with or without
selected music. The three ordinary opt-in controls retain their existing
mock effect calls. Quoted and literal song text, source-only options and
subject identity remain unchanged. The effect mocks output only zeros and
all mix controls remain silent; no actual effect generation, non-silent
audio, recording or model was used. Three focused regressions (15 failing
base subcases) and the existing silent-source SFX-disabled test pass.
This verifies user intent and invocation boundaries, not perceived mix
quality or creative superiority.

### Combined sound lane on the 61-reference checkpoint

The six independent tail-bound, mix-window, speech-caption, original-sound,
preview-clock and SFX fixes were integrated onto 0041a113 without replacing
its already verified beat corroboration or source-excerpt selection. The
admission snapshot's existing worker precedence and fingerprint validation
remain authoritative: a source-only queued edit bypasses the admitted
recording without consuming its pending timestamp, a subsequent music job
uses its original admitted file and exact timestamp despite later preference
changes, and a new job uses the newly selected file. The combined regression
asserts these boundaries using dummy file metadata and real admission/worker
methods. Existing 61-reference and typography tests are retained. Individual
numeric, silent and mock controls remain separate from any real musical or
human preference evidence.

### Exact descriptive source observation reuse (not creative choice reuse)

On published `0041a113`, the named-subject screening pass asks Qwen to
visually describe each sampled source group and then independently decide
which groups appear relevant. With four actual silent procedural inputs in
three groups, two candidate passes encoded and submitted the exact same
three descriptive packets twice. The instrumented local-model boundary
observed six descriptive calls plus two independent group judgments: eight
calls total. The duplicate JPEG/prompt/timeout packet hashes matched exactly.

With the bounded per-competition observation memo, the same decoded inputs
and deterministic model-boundary fixture made three descriptive calls plus
two still-independent group judgments (five total; three calls avoided,
37.5% fewer in this screening path). The independent group replies were
intentionally different: candidate advisory `[0,1]`, then `[2]`; both matched
the uncached control. Exact actual pixel hashes, ordered content fingerprints,
source duration/decoder-grid/sample ordinals, subject/reference pixels,
prompt and serialized model-request settings, and admitted local-model digest
are part of the key. Current Ollama tag digest is checked with the verified
admission digest before reuse; stale/unavailable model checks, changed request
modes, changed evidence, partial or failed responses, explicit name assertions
or uncertain descriptions are not reused. Only complete descriptive packets
qualify, never the independent group identity/relevance judgment, source tile
hype scores, creative director, critic or repair choice. The old per-job
bounded memory store supplies isolated copies and clears at job completion;
no pixels or responses are stored persistently.

The matched mock-boundary elapsed times were approximately 0.39 s uncached
and 0.42 s cached, including real local decoding. This demonstrates reduced
inference requests, **not** a GPU stopwatch improvement or subjective quality
claim. The actual savings depend on complete unambiguous exact repetition
in the named-subject screening path and the local model's inference latency.
The ordinary tile-label path still asked independently and differing hype
scores remained distinct. Own footage, no-name briefs and single-candidate
jobs do not acquire a new source memo. Model weights were not downloaded,
and no protected media or music were used.

### Creative evidence is independent of model readiness and technical output

The owner-PC silent synthetic pilot on the earlier `5263a74` checkpoint
completed two candidates, 270 decoded frames in nine seconds, and technically
clean output. The configured model tag was `qwen3-vl:8b` and `degraded` was
false, but only 3 of 10 observed model calls returned valid responses; both
creative-director calls failed, no story-anchor alignment was recorded, and
the selection used technical QC. Model presence was not creative success.

New offline controls reproduce that result shape with a configured/paused
model, invalid grounded story replies, no validated comparison, intentional
silence and a technically usable master. The result and both trial journal
rows report `creative_evidence.status=fallback` while `degraded=false`.
Validated style or alternate-pacing advice without a complete story is
`partial`, not a directed success. A valid three-phase treatment with actual
source-reader observations for all three selected anchors is `directed`;
missing, only planned, reversed, or otherwise unverified observations cannot
receive that status. Accepted repairs re-evaluate alignment on the retained
master. This checks source-time retention, not whether the intended subject
remains visually unobscured, storytelling quality, or human preference.
The mocked Telegram delivery assertion confirms the fallback and technical
selection are visible in the preview caption instead of "Local AI helped".
No protected media, model downloads, live Telegram sends or new inference
were performed for these controls.

### Retained dialogue priority over opted-in sound effects

On 0041a113 the soundtrack used a 50 ms attack / 400 ms release speech
sidechain, but optional whoosh, hit, riser and sub effects bypassed it.
With sustained measured foreground RMS >= .04, montage music's settled
relative gain was .23/.85 (−11.35 dB) while the effect gain remained 1
relative to its requested level. A .38 nominal hit peak at the existing
.5 montage effect level implied .19 before final mastering, compared to
.05141 at the same relative foreground attenuation now. This is arithmetic
on existing code constants and measured-RMS controls, not audible evidence.
The correction uses the existing speech detector's gain envelope on the
same edit sample clock for all four effects, keeping their requested gains
in gaps and retaining their original timing. Talk edits work even without
music; original-sound montages sidechain only successfully retained marked
dialogue, not unrelated source sound. Silence, no-effects preference, the
voice signal itself and soundtrack gain law are unchanged.

Five focused controls use only numerical RMS/gain arrays, silent mocked
media and effect-call spies: attack/recovery, all four effect paths, absolute
pre-roll/tail gain clipping, actual accepted dialogue intervals, and talk
without music. The existing silent-source/no-effect test also passes. No
recording was accessed, no sound generated, and no new dependency added.
Real speech intelligibility, overlapping music/effects and device playback
quality remain to be judged on authorized recordings, not these tests.

### Exact assignment of eligible grounded moments in short arcs

On the combined-story review base `382e60155dfded7ad541da9a5ef7a00935a481bc`,
a finite `10000` assignment penalty could lose to the ordinary quality score
scale. An actual silent, moving 320×192 procedural source had valid one-second
windows at penalty 1.2 and all measured candidate scores negative (maximum
about −0.333). The valid displayed quieter opening card was at 0.875 s, relative
motion 0.48; the independently selected payoff/resolution were 2.125/4.375 s.
Despite the directed status, the old three-shot solver replaced the opening
with a higher-motion source moment at 6.375 s. The actual three-second output
had clean technical QC but `story_lost=1`; independent decoded-frame texture
matching located first-shot source frames 89–103, not the requested frame 13.

Reserve validated anchor rows and distinct columns exactly in the assignment
subproblem. Initial assignment, capacity correction and optional visual
near-duplicate reassignment solve only the remaining rows/columns. Do not
change ordinary free-shot scores, capacity preferences, eligible windows,
model prompt, pace, chronological vs nonlinear policy or fallback when a
valid grounded treatment is unavailable. The fixed slots retain the model's
actual eligible moments rather than using a larger magic cost constant.

The matched corrected quiet-opening output decoded source frames 6–20 for
its first shot, and retained the selected three observed phases at output
frames 7, 22 and 37. Independent full-picture matching had minimum first-shot
correlation above 0.997; source frame 13 matched the actual opening event.
A separate valid stronger-motion alternate using source times
2.125/4.375/6.375 remained distinct and retained all three phases. Both
45-frame controls had `story_lost=0` and empty technical QC notes. A separate
solver stress used real source candidates with an explicitly synthetic
duplicate signal to trigger all four assignment passes; each solved only
its two unreserved slots and kept the grounded selections. That synthetic
signal is a structural test, not a measured model perception result.

The fixed cut grid and bounded known-card replies isolate assignment from
unavailable model inference; frame source identity/time, motion, quality and
eligibility were independently measured from actual decoded procedural
pictures. No protected media, model downloads or music were used. This is
not a claim that the alternate is better than expert human editing.

### Genre-scoped soundtrack trend evidence

A metadata-only control on 0041a113 identified cross-genre contamination:
two football observations of a fictional song, uploaded 180 days ago and
last checked 120 days ago, had relevance score .218, medium confidence,
and phonk/trap direction. Adding three one-day-old unrelated car observations
(with 100 million fixture views each) incorrectly changed the football
score to .778, confidence to high, newest use to one day and verification
age to zero. `picker.direction` then added techno to the football brief;
numeric local auditions flipped from the stronger neutral recording (1.1)
to the unrelated techno-tagged candidate (1.183 vs prior 1.0).

The corrected `music_db_rank` scopes all age, reach, recent-channel,
platform and last-observed metrics to the same eligible subject/category
observations as its relevance score. Missing relevant verification dates
remain unknown, not filled from a different genre. The contaminated fixture
now returns exactly its original football metrics and neutral winner;
the genuine car relevance remains high on car requests. Three regression
controls cover this ranking-to-audition path, genuine recent subject and
category support, missing dates, and exclusion of unrelated or avoided songs.
These are metadata and numeric analyzer features only; no external access,
media acquisition, playback, generation or actual soundtrack taste claim.
Correct metadata labels and blind perceived fit still require validation.

### Native local 8B structured-answer diagnostics (synthetic only)

The exact published 61-work request code (`0041a113`, same request path as
`5263a74`) remembered a single successful request style across unrelated
calls, used a 1400-token first completion cap, accepted internal thinking as
if it were final JSON, and paused the entire AI after two invalid requests.
A real owner-authorized, isolated RTX 3080 Ti pilot had only 3 parsed model
returns from 10 requests, no validated story anchors, then a 10-minute
fallback pause despite technically clean NVIDIA render/decoder output.

Bounded sequential localhost tests on that PC used its already installed
Ollama 0.40.17 and exact `qwen3-vl:8b` 8.2B Q4_K_M model ID prefix
`9cf69da2b16d`, no pulls, weights changes, user footage, audio or live bot.
Context 8192, temperature 0.2; model-reported VRAM 6331 MiB, observed GPU
8314 MiB total/93% utilization during the first request. The inputs were
in-memory 1/9 numbered tiles of authored red circles, blue squares and green
triangles, eligible synthetic story cards, and grounded synthetic style/title
contexts. Only final-response validity, counts, latency and termination
metadata were recorded; no internal draft text was retained or parsed as a
result. Model unmounted after each diagnostic batch.

| Request | Legacy evidence | Explicit schema evidence |
|---|---|---|
| 9-tile label | `think:false`/generic JSON, cap 1400: length, 0 final chars; default/generic cap 3000: 1601 tokens, all 9 valid and 9/9 subject truths | `think:false`/schema cap1400 also length, 0 final; cap3000 seeds12/34: 2555/2508 tokens, all 9 valid and 9/9 subject truths, 24.07s including load/21.88s warm |
| 9-tile story | cap1400: final JSON not valid against the card schema; default/generic cap3000: length, 0 final chars | schema cap1400: valid; schema cap3000 seeds12/34: 1142/1243 tokens and valid 3 eligible anchors, 10.13/11.86s warm |
| Style enum | default/generic cap3000: valid, 2876 tokens/24.68s | schema cap1800: length, 0 final; cap3000 seeds12/34: valid, 990/1216 tokens, 10.74s including load/9.28s warm |
| One image | separate exact legacy one-image pilot valid | schema: exact color/shape, 76 tokens/1.38s warm |
| Optional title | prior native pilot repeatedly returned no validated title | explicit schema cap3000 then5800: both length and 0 final chars, 27.66/54.47s; not cured by budget alone |

Observed `think:false` did not suppress this installed model's thinking; it
is not treated as a guarantee or a substitute for reasoning quality. Results
vary even with a fixed seed; typed validity is not semantic or human creative
judgment. The protocol now starts with cap3000 per request, uses explicit
validated label/style/story schemas, allows one context-bounded larger retry
(up to5800) on a reported length stop, and retains valid partial numbered
observations if the full retry fails. A responsive empty/invalid/unfinished
answer cannot globally pause the AI. Only consecutive service failures do;
optional titles use one bounded attempt and the existing grounded validator.
Only complete final content is parsed, with independent caller validation.
No model defaults, installation, reference or rendering policy was changed.
Eight new offline request regressions and 66 existing targeted checks passed;
full native same-pipeline replay remains a separate validation gate.

### Exact presented-playback identity in matched studies

A real local 360x640, 60-fps, 120-frame, two-second silent visual control
exposed a missing gate in `0041a113d552b94002e07ca0e2fff8e7d3279577`. A
metadata-only remux of one master's cut produced different source SHA-256
hashes and valid test attestations. Old packaging accepted it as the two
authors and produced byte-identical anonymous playback files. Independent
FFmpeg decode checks found both the same RGB frame stream hash
`84aa5fbdb13866bcdde006fb084f76b0825fb3edded7630d062982133d58364c`
and the same silent PCM stream hash
`b80948c1aae775acd3f549b180473333463df14d22586c06aa46c921502bb9b0`.

The revised packer checks exact decoded yuv420p frames and float PCM blocks,
including rational presentation times and stream interpretation, after
neutralization. It rejects that within-case duplicate and separately rejects
repeated decoded masters across two held-out cases with four distinct
submitted container hashes; neither negative publishes any packets. An
otherwise matching cut with a 24x24 visual insertion on one frame passes as
distinct, and the original blue/red control has matching decoded identities
for both counterbalanced anonymous copies. No fuzzy similarity threshold is
used. The private key seals a unique decoded-identity inventory; a missing
legacy inventory cannot allow a human-panel threshold even with numerical
majorities, and duplicated inventory is rejected. Reproduce the controls
with `python -m unittest discover -s tests -p test_matched.py -v`. All files
in these tests are local silent synthetic controls; ballots are explicitly
simulated arithmetic fixtures, not independent human reviews.

### Attack onset deduplication and rendered cut clock

The production `momentum.attacks` compared a candidate's later energy crest
against already backtracked onset timestamps, before resolving the new
candidate's onset. Two numeric 5 ms RMS controls on 0041a113 demonstrate
opposite errors. In the first, the 82nd crest passed the 16-bin separation
check against onset 65, but backtracked to onset 80. The returned 0.325 s
and 0.400 s events were only 75 ms apart, violating suppression. In the
second, a real measured-bin candidate at onset 65 was rejected because
its crest 66 was only 75 ms from stronger onset 81, although the two
reported onset times would be 80 ms apart. The actual `momentum.refine`
then snapped a planned 0.330 s cut to output 0.400 s at 60 fps, 75 ms
away from the earlier measured onset 0.325 s. Comparing the final onset
indices restores that candidate and the cut now lands on frame 20
(0.333333 s, 8.33 ms offset): the nearest output frame, a 4-frame error
reduction in this timing control. Strength ranking, transient filtering,
existing spacing threshold and excerpt-relative time base are unchanged.

Three focused controls exercise both asymmetries, the production cut
refinement, nonzero excerpt offsets and genuine silent measurement. The
RMS arrays are numerical features returned by a measurement mock on
all-zero inputs; no musical or speech signal, recording, soundtrack
acquisition or playback was generated or used. The existing silence and
protected-intro timing cases also pass. This demonstrates clock correctness,
not onset accuracy for actual music or audience preference.

### Integrated local-AI memo evidence boundary

The local protocol and job-only source-description memo share the exact request
body builder. Only a validated final response whose actual accepted-body digest
equals the initial request digest can populate that key. Larger-budget or
compatibility retries never seed an initial-request memo entry. Failed and
partial responses cannot seed it. The digest is transient and no image, prompt,
or hidden reasoning is logged. Local replay covers the matching accepted body,
changed prediction budget, failed/hidden-only responses, and a distinct retry.

### Numeric identities in informal Telegram briefs

Exact published `0041a113` parsed every bare integer of five or more as
length. This silently truncated identifying words in real user-style English
and Dutch requests. The actual Telegram admission and authorized local
collection/renderer handoff were tested with eight distinct silent procedural
marker clips, including both correct complete names and truncated-name decoys.
The baseline routed `Maak een edit van 50 Cent 20s` to the **Cent** clip,
`Porsche 911` to **Porsche** and a clamped 180-second request,
`Audi RS 6 Avant 12s` to **Audi RS Avant**, and both sad/hard `21 Savage`
requests to **Savage**. With `50 Cent song: Fixture Title`, it also changed
an unchanged configured 24-second duration to 50 seconds. Independent actual
marker pixels from each selected local file established that the wrong source
bytes reached the planner boundary, not just wrong displayed labels.

Defer bare-number interpretation until recognized options and explicit
lengths have been separated. Retain numeric identifiers before or within
subject words, outside the permitted bare duration range, or alongside an
explicit length. Retain the existing settings-only and trailing bare duration
shorthand (`Tupac 30 fast`); explicit `30s` disambiguates a duration before a
subject, and the existing `subject:"..."` syntax disambiguates unusual trailing
numeric identities. For example, an ambiguous `30 Tupac` now preserves the
entire potential subject rather than guessing that 30 is duration. The
ordinary protected song-title and timestamp parsing remains unchanged.

All six matched corrected admissions routed the exact authorized complete-name
clip; decoded marker colors independently distinguish them from decoys.
Explicit 20/12/16-second lengths remained exact and the no-length Porsche
and song-title requests kept the configured 24 seconds. Both 21 Savage
briefs used the same correct footage but the actual style chooser retained
distinct cinematic versus velocity choices from sad/hard intent. No AI,
external media acquisition or music fetch was used: these are actual parser,
job admission, authorized collection resolution and planner-option checks
with a controlled stop before rendering, not evidence that a produced edit
is preferred by viewers. General multilingual free-form understanding and
ambiguous trailing bare numbers are not claimed solved.

### Required soundtrack audibility in candidate selection

On 0041a113 the production candidate competition considered only normalized
waveform verification for `degraded`. Its renderer already warned about
required soundtrack output below −30 LUFS, but this warning did not affect
selection. A control with an explicitly named recording, both candidates
reporting seven .99 normalized matches, no silent peak flag or other
technical faults, and −52 vs −12 LUFS selected the −52 LUFS file because
its visual cost was .1 vs .3. It falsely returned `degraded=False`.
The normalized match remains meaningful as provenance, not as output level.

The corrected gate uses the existing −30 LUFS warning threshold for known
loudness, separately from waveform verification and the decoded silence
flag. A valid audible alternate now wins before visual scores, a sole bad
candidate stays explicitly degraded with its reason in the audit and final
message, and a visual-only repair cannot clear or reintroduce a mix fault.
No soundtrack level requirement is imposed on original-source-only speech
or intentional source silence; explicitly requested music without verified
output still fails. Unknown loudness remains unknown; this change does not
establish loudness compliance in the absence of a measurement.

Five focused controls drive actual competition selection/repair with mocked
numeric reports and dummy file bytes, including boundary values, verified
but effectively silent evidence, absent music, source-only dialogue and
intentional silence. No waveform, recording, audio playback or soundtrack
acquisition/generation was performed; real authorized audio and perception
remain unvalidated. This is a gate on known failed output, not proof of
musical taste or an automatic remaster.

### Exact native source identity across tuning and held-out groups

On reviewed `d87abf07fdc3be0ad693444b83156e763146730a`, an actual silent
360x640, 60-fps, 120-frame generated visual source had file SHA-256
`6cf4069ec3d89c6bc6f9edf1d77c7c68d6ae76187da0f5d4d74b507fd83d13b1`.
Its metadata-only held-out remux had a different file SHA-256
`6969061822b1d6583b62cf836d889422fb7a03a62f2c1fd52e307792e4f658eb`,
but the same complete decoded native visual stream hash
`431931ee0140f243e80bd6212dc86c625e9f2ca428c58c589331542d1c1cf025`.
The previous exact-file-hash freeze accepted both.

The new audited freeze rejects this actual tuning→held-out remux and a
separate actual held-out→held-out remux under distinct source-group IDs; no
frozen study file is written. Independently generated blue/red silent visual
sources admit a complete sealed inventory linked to each supplied file SHA.
The full native-frame sequence is hashed without resizing, time or audio
comparison, or fuzzy similarity. An artificial two-frame budget on the same
120-frame clips records unverified rather than claiming prefix equivalence.
A changed file during decoding, an earlier case changed while a later case
is decoded, and incomplete real-panel source coverage all reject. Historical
keys without source evidence can preserve numerical arithmetic but cannot
pass the human-panel gate. The source and playback guards are independent.
Reproduce with `python -m unittest discover -s tests -p test_matched.py -v`.
These are local silent synthetic controls and protocol fixtures, not a
completed independent reviewer study or proof of genuine source authorship.

### Known style-before-subject grammar and explicit negation

On exact numeric-identifier review `e5c9e7ab96f0b8c9d1b2f65700159f26e4f1c4f7`,
recognized Dutch style-before-subject instructions still included the
connector in the subject name, and supported captions/effects could be
silently enabled by unrecognized negative wording. Ten matched English and
Dutch Telegram briefs were routed through actual job admission and authorized
local collection selection using distinguishable silent procedural clips and
polluted-name decoys. Nine of ten baseline briefs selected a decoy. For
example, `Maak een hard edit voor 21 Savage 20s no flashes` selected **voor
21 Savage**, `Maak een cinematic edit van Tupac zonder captions 15s`
selected **van Tupac zonder** and enabled captions, and `Make a cinematic
edit of Tupac without captions 15s` selected **Tupac without** and enabled
captions. `zonder aura` was interpreted positively, enabling aura. The
ordinary no-flash setting and a Van Gogh control were already correct where
applicable.

Recognize the existing known style clause and explicit Dutch request's
lowercase `van`, `over`, `voor` or `op` connector, including known excluded
styles. Preserve genuine name particles, bare names, ambiguous uppercase
connectors and literal subject syntax. Normalize explicit `no`, `without`
and `zonder` caption variants to the existing negative option rather than
leaving them in subject text. Recognize `zonder` for existing supported
negative styles/effects; no generalized "no effects" semantics or new
translations of arbitrary style adjectives are invented. The English
style-before-subject behavior, numeric identifiers, explicit durations,
quoted hooks and isolated song names remain supported.

Corrected job admission selected all ten exact authorized subjects, confirmed
by independently decoded marker colors. The affected caption negatives were
false, Dutch negative aura was disabled with the existing no-glow/exclusion,
no-flash stayed true, excluded cinematic remained excluded and selected a
non-cinematic style, all requested durations remained exact, and the same
Van Gogh control still selected Van Gogh. Existing downstream effect
constraints consumed the parsed negative aura/flash settings; the song title
`Artist - Without Captions` remained a recording name, not an instruction.
These are actual parser, authorized source resolution and planner-option
checks with controlled stop before rendering; no protected media, model
calls or music were used. General multilingual understanding, ambiguous
unmarked names and a global no-effects instruction are not claimed solved.

### Explicit pre-drop break across a text card

The integrated 2b1995b renderer already uses its transmitted frame clock
for ordinary picture breaks. An independent synthetic silent render with
fractional durations .518/.957/.700 s (30 fps, allocated 16/28/21 frames),
loop-style fades disabled and requested break [1.025,1.475) confirmed both
linear and velocity-ramp pictures correctly dim frames 31–44. A card in
the middle shot still bypassed that global break: only frame 44 dimmed,
leaving all thirteen preceding card frames visible during the cutout.
The card branch now applies the same requested picture-break gain on
`done/FPS` before sending its raw picture; no change to the prior global
clock fix, cut allocation, source speed, or audio processing.

Five independently decoded, entirely silent 65-frame renders verify the
linear/ramp/card blackout interval, identical decoded silent audio hashes
across the three variants, and a card with an independently applied ASS
caption with/without the break. The outside-break mean pixel error was
0.000, bright subtitle-mask intersection-over-union 1.000 at 1.133 s,
and the in-break card background median fell from 35 to 1. Subtitle overlay
remained readable by this pixel-visibility control; no claim of OCR or
human preference. The visual fixture is local synthetic imagery and the
only audio is silence. No music, recordings or effects were acquired or
generated. Native hardware and actual music break perception remain
separate validation requirements.

### Explicit multi-source chronological coverage

Hosted family pilot run 51739350917/job 159946375331 retained its three
selected source-time anchors, but the selected candidate repeated source 0
for payoff and resolution despite a distinct, eligible source 2 contact-sheet
card. Its observed timeline `[1,0,2,0,0]` failed the independent narrative gate;
source progression had no complete three-source anchor order. For an explicit
chronological brief with exactly three input sources, eligible displayed cards
now enable a distinct-source assignment constraint only when feasible. The
schema and independent validator reject repeated-source answers; all-zero IDs
with `insufficient visual evidence` are a valid abstention but never a directed
story. Feasible source permutations are not chronology evidence; the visual
model must establish the meaning/order from pictures and brief. Nonlinear,
sole-source, larger or ineligible source sets retain the ordinary validator.
The recorded candidate's card/response control, local transport retry replay,
and actual decoded silent three-source moving-marker controls cover repeated,
valid distinct, abstained and nonlinear choices. These deterministic controls
verify eligibility/assignment, not visual-model perception or human preference;
the hosted real-family gate must be rerun before claiming creative improvement.

### Native production story request: paired compact equivalent

An isolated actual two-alternative 9 s silent production replay on source
checkpoint `670e1abf` (integrated `ab8f3c7` plus typed request and installed
model readiness reviews) produced two clean NVENC renders at 480×854/30 fps.
Four of ten model calls returned complete final JSON, two of six explicitly
typed calls passed their validators; sixteen actual requests included twelve
length stops. Both story requests failed after bounded 3000/5800 budgets,
although initial footage labeling and style selection succeeded on retries.
No global pause occurred. Comparative review was unavailable; the chosen
270-frame silent master won technical QC only. Both story treatments
honestly fell back. This replay used the same three constructed silent clips
as the earlier 3/10 baseline, but not a proven identical earlier brief/seed;
no strictly matched end-to-end preference or speed claim is made.

A fresh paired native story probe recreated the failed second-trial setup
(seed43, cinematic/slow), its observed empty label/temporal/effect/title
outcomes, and actual production card generation. The original and compact
instructions used the exact same three cards (all six feasible arcs), image
and Data hashes, structured schema and independent validator. No candidate
or measured evidence was removed. Original instructions 918 chars / 1495
prompt tokens, compact 608 chars / 1443 prompt tokens:

| Tested request | First cap3000 | Retry cap5800 | Total |
|---|---|---|---:|
| Original | length, 0 final chars | length, 0 final chars | 85.05s, invalid |
| Compact | length, 0 final chars | stop at3860 completion tokens, valid final | 68.94s, valid |

Only the instruction text is changed; exact source-card metadata, image,
eligibility, distinctness, within-source order and final-response validation
remain authoritative. The real accepted compact reply selected hook source1
at .875s, payoff source2 at1.125s, resolution source0 at2.125s. Actual render
source order [1,2,0], all270 frames, silent and clean decoded QC. However the
first two planned source windows started at1.632986s and1.852743s,
respectively, already excluding the chosen events. Independent source-reader
checks therefore retained only the resolution (2.132136s, output frame231,
.007136s error). This is a separate downstream planning loss on that earlier
base, not proof of successfully realized narrative. The compact response is
one actual paired success, not general model reliability or human quality.
The model was unloaded after the isolated test. No raw internal reasoning,
private media, weights, or soundtrack was retained or downloaded.

### Windows exact-identity and SQLite fixture portability

The actual Windows hosted validation run 51740741829, job 159950818108,
reported four decoded-playback controls failing before hashing because the
installed FFmpeg rejected `vsync` (`Unrecognized option 'vsync'`). It also
reported WinError 32 removing `trials.sqlite3` from the creative-status
fixture. The competition's runtime closes its own database in `finally`;
the fixture's SQLite transaction context did not close its separate reader.

Both native source and normalized audio/visual framehash paths now prefer
`-fps_mode passthrough`, with `-vsync 0` only if FFmpeg explicitly rejects
`fps_mode`. The same deadline, actual decoded frame/PCM hashes and existing
coverage gates remain; other errors and timeouts never select a fallback.
The fixture explicitly closes its reader before its temporary directory
is removed. Local targeted matched and creative-status controls, including
modern/legacy option rejection and unchanged silent duplicate/positive
controls, verify the logic. Native Windows confirmation is a separate gate;
these local controls do not certify a hosted Windows run.

### Endpoint-inclusive actual sequence evidence for candidate review

On checkpoint `2b1995b39908a92e475e3a3cef3a77ff47ec5514`, two actual
encoded silent 60-frame, 30-fps, two-second visual controls had identical
first 59 decoded frames but distinct final picture locations. Both old
color midpoint JPEGs and old four-sample temporal JPEGs were byte-identical;
numerical review evidence was also identical. The old actual two-order
comparator nevertheless admitted a controlled model reply claiming that the
unseen ending resolved better. This demonstrates the review evidence gap,
not a measured Qwen failure or artistic preference.

Candidate comparison now uses a separate chronological overview of actual
decoded frames, including frame 0, the actual last frame, and a representative
from every writer-allocated shot when the 48-tile budget permits. It spends
spare tiles on the largest unsampled interval (adaptive four-per-shot and
approximately four-per-second target, maximum 48), preserving the existing
portrait/landscape tile geometry and four total model images per pair. For
the two-second control, nine actual samples include the closing picture;
independently measured bright endpoint pixels occupy distinct final-tile
locations, and the controlled reversed-order comparator receives the exact
new image bytes and time/shot coverage. The complete sample plan, frame
counts, sample timestamps, max gap, decoded duration and sheet SHA-256 are
bound and recorded; missing, stale, indistinguishable or incomplete
sequence evidence abstains before asking the model. A control with 47
one-frame inserts plus a last shot preserves all 48 writer-owned shot
windows, while a 60-shot/48-tile control explicitly cannot justify global
visual selection. Numerical QC and the existing independent story/hard
comparison gates remain unchanged. The separate prior temporal sheet is
still used by the local transition-repair path. Sparse views cannot certify
unsampled activity, audio, creative quality or human viewer preference.

### Measured accents constrain learned transition vocabulary

On 01ddd285, six genuinely analyzed synthetic silent visual clips and a
numeric 4.8 s breakdown (`.01` for every beat strength, −45 dB RMS bins,
no percussion or measured transient events) produced six shots. The
ordinary planner called all six cuts strong hits because a relative
percentile of its scheduler weights included an opening sentinel of 1.
A reference vocabulary control with 100% flash then selected three
flash/hit transitions at 0.8, 1.6 and 2.4 s despite zero strong accent
support and five intended breathe roles. Reference probability alone is
not measured evidence. The corrected planner checks actual final boundary
frames against source-matched beat strengths, measured kick/snare events,
or measured attacks within one frame. It uses absolute strength floors
as well as relative priority, never inferring strength from opening,
phrase or drop labels. A moderate .4 onset can still guide ordinary
movement but cannot certify a strong hit. Learned flash on timed music
requires .55 measured support (the existing clean-joins threshold) and
respects quiet holds unless flicker was explicitly requested. Visual-only
non-flash/flash choices, explicit template treatment, and deliberate
opening/drop emphasis remain available.

The weak fixture retains all six cuts and reduces strong-hit labels 6→0,
learned flash/hit joins 3→0. A genuine .95 matched beat at 1.6 s in the
mid section still yields exactly one learned flash/hit, and an intentional
structural drop keeps its original whip/flash at 1.6 s without a false
strong-hit claim. Numeric controls also verify source excerpt offsets,
absolute/relative mismatch, silent-RMS veto, hat-only/cue-only exclusion,
and no support from a measured onset beyond one frame. Matched independent
silent renders of 144 frames restore the three observed old flash choices
for comparison. At the three cut frames, mean luminance was
222.41→56.62, 220.51→47.76, 223.98→64.38; decoded silent audio hashes
and frame counts were identical. The old bright interruptions are thus
removed on this deliberately quiet control. This is measured exposure and
planning evidence on synthetic visuals/numeric features, not a real
soundtrack analysis or human preference result. No audio signal beyond
silence, protected media, or recordings were generated or acquired.

### Measured reference pacing survives automatic preset selection

An actual seed-61 offline retrieval and decoded silent 28-second source control
reproduced an ignored pacing input: Nature montage around Aberfeldy (measured
4.0 seconds, existing retrieval bound 2.5) and Louis Vuitton Savoir-faire
(measured 1.15 seconds) both selected the same automatic lyric fallback with
seed 2. The old preset overwrote both inputs with 2.8 seconds: an identical
24-second unmetered cut schedule of eight shots, median 3.247 seconds.
When preset and original pace are automatic, the selected preset now retains
35% of the existing learned pacing prior, bounded to ±25% of its nominal
cadence. This is a conservative treatment choice, not a calibrated taste
metric. The matched controls now reach the actual montage planner with
2.695 and 2.2225 second targets; the deterministic cut generator schedules
9 shots (median 3.028 seconds) and 10 (median 2.536). Complete planned
24-second timelines differ. The exact reference titles, provenance, source
analysis, automatic preset selection and cut generator are real; optional
vision models are omitted and no media/model acquired. Explicit lyric preset
or explicit fast pace retain their previous cadence; the measured pregnancy
reference with no supported shot length retains the old 2.8-second target.
Unsupported/no-pace/metadata-only reference profiles, templates, preset effects,
intro timing, soundtrack landmarks, hard identity/quality gates and cut
constraints are not changed. This establishes real influence on unmetered
planning, not better artistic preference or music synchronization.

### Exact recording and sample interval across candidate recovery

On 2e664e8 two individually valid candidate checkpoints from the same
request could refer to different authorized same-title recordings and
sample intervals with an identical decoded-excerpt hash. The actual
competition checked only that hash. A disposable silent-reference mock
stored candidate 0 from recording A at sample 4 and candidate 1 from
recording B at sample 48004, both 48000 samples with the same SHA-256.
Both checkpoint loads individually verified; the previous competition
restored both and chose candidate 1 for its numerically lower visual cost,
thereby replacing the chosen recording and shifting the excerpt one second.
Equal PCM is meaningful content evidence but cannot identify its recording
and source-clock interval (for example repeated identical material).

The corrected comparison lock requires the same resolved local recording
path, exact start sample, sample count and SHA-256. A valid restored but
mismatched recording/range is discarded and rerendered under the existing
locked recording and sample start; a newly rendered mismatched candidate
is rejected before decoded QC/ranking, preserving the completed choice.
Matching legitimate checkpoints remain reusable without rerender. The
private path is used only for the in-process comparison, not added to
candidate reports or the selected public result.

Four focused controls cover path-only/offset-only/both mismatch recovery,
legitimate same-excerpt resume, fresh wrong recording/range/count/digest,
resolved path aliases and malformed sample fields; the existing checkpoint
source/file/revocation tests also pass. All recordings are dummy bytes,
all reference arrays are silent, and waveform verification/visual cost
values are mocked numerical reports. No authorized music file or protected
music was accessed, played or generated. Real recording/excerpt fidelity
and musical preference still require authorized local material.

### Relative-dark source eligibility, not absolute-black relaxation

Actual matched decoded 1280×720 silent 12-second controls (eight-second
bright textured opening, four-second darker chapter) isolated an erroneous
source-window exclusion. The visible moving textured reveal at 9.625s had
mean window luma 35.96, source median 143.23, p95 124–125, measured detail
131–143 (existing detail floor 38.5), qbin .944, motion 8.8–9.5 and no
interior cut. The old relative-to-source rule gave it a black-picture penalty
3.0 and omitted it from `collect_cands`. The new narrow exception permits only
the relative-darkness term to be withheld when every real, unpadded window
bin independently measures luma ≥24, highlights p95 ≥108, existing detail
floor and ≥12% genuine locally dark two-scale texture inside the picture.
A dark neighborhood excludes bright-overlay edges; this matters: a moving
bright-title-only control had mean39.75, p95=167, detail2198–2257, qbin .944
and no card flag, so the first highlights/detail-only experiment falsely
admitted it. Its actual dark textured area was below .001; the corrected
bound excludes it, the dim/underexposed control (p95 34–35), and the actual
black tail. The visible control had dark texture about .24; penalty now 0.0,
its candidate reaches the real director contact sheet and an explicitly mocked
pixel-grounded resolution is retained by assignment. Unknown/truncated
support, failed repair, known bad/card/frozen frames, wrong identity, absolute
black and sampled black gaps retain exclusions. The extra texture measurement
is limited to potentially dark, highlighted frames, never inferred from
padding or semantic labels. This establishes decoded source eligibility
rather than viewer preference or proof of unobserved between-sample events.

### 2026-12-25 native compact story retention and hosted visual gate

On the owner's existing RTX 3080 Ti 12 GiB test environment, exact isolated review
`65cc4070baa99399412603f241d82d5caef375a7` (parent `5b501f9` plus compact
story and chronological coverage) used the same three previously generated
silent clips, same seed43/brief, identical actual displayed card data and
image digests. The upstream unavailable advisory stages were replayed as
absence, not fabricated model outputs. A fresh genuine Qwen3-VL:8b model
response passed the actual story validator (first prediction limit3000
returned no final; same-schema bounded5800 retry returned validated final
at4002 completion tokens, 62.67s overall). It chose source1@.875s hook,
source2@1.125s payoff and source0@2.125s resolution. Unlike the preceding
native compact-only render, which retained only the resolution
(1/3), the later hard grounded assignment retained all three through
independent reader-traced output samples, absolute errors 8.33, 8.33 and
7.14ms at output frames26/134/231. Decoded output: 270 frames,9.000s,
480x854, H264 NVENC, intentional silence; no freeze/black/flashcut/soft/repeat
fault, correct source sequence[1,2,0]. Total replay92.21s; model unloaded,
existing installed editor unchanged. This validates actual story choice and
retention on one controlled case, not full fresh upstream inference or
human preference.

Hosted exact `2b1995b` Linux visual pilot run51740796559 job159950992781
completed success: pinned Qwen3-VL:4b-instruct, 17/17 parsed genuine model
responses, both alternatives directed with three independently retained
anchor phases, selected 12s clean decoded edit, no degradation. The
shuffle-family chronology gate remains separate and cannot be inferred
from this visual pilot.

Windows2025 exact `d75853a` source targeted run51743634106/job159960142784
verified manifest and all 28 real matched/creative-status tests with Gyan
FFmpeg9.1 and Python3.12.10; no skips, failures or network attempts. Both
native source and presented-master exact decoded identity controls pass,
and SQLite fixture releases its DB handle. Full integrated Windows gate
still needed. The earlier real Windows cleanup/rollback/pin targeted
protocol gate run51741526034 passed eight tests after the CRLF fixture fix.
No user media or credentials in these results.

### Bounded model-facing color and sequence evidence

The observed native nine-second, 480x854, 30-fps comparative model request
(5/3-shot candidates) used color sheets 1920x717 and 1152x717 and temporal
sheets 409x835 and 409x503: 2,749,866 total pixels. Its actual reported input
was 5,831 tokens; all 2,361 remaining context tokens went to thinking with no
final response. These observed token counts are from the earlier native
inference, not this offline control.

The dedicated model-facing color view now samples at most eight actual
encoded frames from the time-spanning sequence, including both endpoints,
via exact FFmpeg presentation-order frame selection. The grayscale view
keeps its entire writer-shot coverage and endpoint schedule at native-QC
area, correct display aspect, and up to 48 tiles instead of cosmetic
upsampling. On actual local silent portrait controls matching that native
9s/270-frame and 5/3-shot geometry, total images decreased from 2,749,866
to 1,365,092 pixels (50.36% reduction); there were eight color and 37
sequence samples per candidate, still covering every writer shot. Exact
raw decode hashes and unchanged master SHA bind both sheets, independently
verified by redecoding the selected frames; the high-resolution user
contact sheet is unchanged and is not sent to the model. Independently
observed control glyphs retained at least 94 bright pixels in every color
sample, color marker normalized error <= .00234, grayscale <= .00639. This
only validates these known visible markers, not fine text or real identity.

The same four model images per pair now have a maximum 1.7 million pixels
(850,000 per candidate) and a 9,500-byte UTF-8 prompt budget, verified before
the request. The controlled compact prompt was 4,564 bytes; numeric measured
rows reconstruct exactly from compact tables with explicit absent columns.
Exceeding either budget, missing/stale/mismatched sequence or color records,
insufficient coverage or exact indistinguishability abstains rather than
selecting a purported creative winner. The model sees exact time/frame
coverage and tile resolution, and must abstain on microtext, small identity
details, unobserved action, audio or fine effects beyond visible resolution.
This is measured pixel/context reduction and local silent control evidence,
not an exact token estimate, actual Qwen success, or human preference. A
native comparative inference re-run on the same pair remains necessary.

### Independent thumbnail identity corroboration

The no-trusted-photo branch previously counted individual matching face
fingerprints, not independent thumbnail packets. On reproducible numerical
128-dimensional fingerprint controls (no recognition of real people), it
returned a verified-reference vector for two video IDs with one repeated
face detection, three video IDs with identical decoded thumbnail pixels, and
three independently different thumbnails each containing the same two
incompatible recurring face vectors. The last case selected the first vector
arbitrarily. The thumbnail-only route now counts at most one representative
per distinct video ID **and** exact decoded-pixel digest, requires at least
three independent matching packets, and abstains if multiple incompatible
clusters each have that support. All three false-verification controls now
abstain; unequal competing three/four-packet clusters also abstain. A
three-distinct-packet single-coherent-cluster control remains valid, a rival
appearing in only one packet does not defeat it, and an owner-supplied
reference retains its existing priority over unrelated thumbnail fingerprints.
The actual production source admission path with numeric analysis controls
retains both uncertain sources for individual review, reports identity
unverified, and does not synthesize identity evidence when the thumbnail
route abstains. Existing verified per-window identity gates still reject
unconfirmed portions. This validates independent evidence accounting, not
actual person recognition or certainty about a name. Visually similar but
pixel-different re-encoded thumbnails remain a limitation and may still
count separately; this change detects exact decoded-pixel duplicates.

### Explicit original sound retains source-window pacing and audio

On 80f0d01, a single 15-second, loud source with little/no reported speech
could be promoted to an independent soundtrack even when the brief was
"no music", "original", or "ownsound". The promotion ignored the classified
crowd/ambience/music type. A mocked detector offering an unsupported
0.5-second grid and a four-second excerpt caused the actual cut scheduler
to make 16 uniform half-second shots instead of eight variable untimed
shots (seed 7, eight-second edit, 1.1-second nominal visual pace).
This was not measured musical structure. The independent soundtrack also
bypassed the selected source windows in the original-only mixer.

The implicit promotion is removed. Original sound, including any music
already within the source footage, stays on the selected source intervals,
and the existing unmetered planner is used. A separately requested
"use clip music" still takes the existing soundtrack selection path;
an explicit no-music instruction wins if both options appear.
Metadata-only crowd, ambience and music controls now reach the actual
unmetered scheduler; a silent-stream and a no-stream control remain
unmetered. The actual decoder reads the two selected silent source
windows at offsets 9 and 2 seconds, rather than a continuous excerpt
beginning at 4 seconds. The 1.8-second mix contains 86,400 stereo samples,
all zero; absent source audio is not read. This verifies source selection
and cut/mix-clock behavior for these controls, not audible synchronization
under nonlinear visual retiming, real music recognition, or viewer
preference. No non-silent audio, protected recordings or models were
generated, downloaded or accessed.

### Compact full-coverage native footage labels

The installed local Qwen3-VL:8B on RTX 3080 Ti was tested on the same nine
actual sampled visual tiles from three authored, silent geometric source
clips. The earlier full native production replay had a failed nine-tile
request despite the schema and retry. A fresh matched request pair on
checkpoint 65cc4070 demonstrates that shortening instructions can reduce
local inference work without dropping any observation. The actual input
image bytes were identical (SHA-256 of the base64 JPEG text
f87aa3b14a4e1fdd57b319fcb7ddc71d2aae45fbc3e7c2e0179cb7a5a146f426).
Both the existing and compact requests returned all nine numbered rows
with all six validated fields, the same nine visible-subject, scene type,
subject-size and usability classifications, and bounded hype values.
Prompt length fell from 694 to 578 characters, prompt-evaluation tokens
1230 to 1194, measured completion tokens 2921 to 1869, and local call
time 27.12 to 14.97 seconds. Both completed on their first request; this
is a single matched native timing observation, not a population-wide
speed guarantee. The compact production prompt retains exact subject
and reference-photo identity instructions, all tile numbers, types,
hype range, size definitions and unusable-frame guidance; the image
sampling, schema, independent validator, partial-evidence handling and
downstream scoring are unchanged. No hidden thinking was used as
evidence. Synthetic visible-subject agreement is not a calibrated
identity, aesthetic quality or human viewer preference measure.

### Explicit nonlinear same-source presentation

A real decoded silent single-source control isolated a creative-direction
contradiction. The user-style brief "Open on the ending, then flash back to
the beginning and return to the middle reveal" correctly disabled the
explicit chronology gate, but the original compact story validator required
same-source timestamps to increase anyway. Eligible displayed moments at
5.625 → 1.625 → 3.625 seconds were rejected and the fallback instead selected
1.625 → 6.625 → 5.625. The actual explicitly nonlinear request now relaxes
only same-source presentation order: duplicate times/cards, unobserved or
phase-ineligible IDs, identity, clean source windows, hard anchor assignment,
output ordering and decoded retention remain enforced. The prompt and
independent local-response validator use the same narrow opt-in; generic,
negated, merely descriptive or conflicting chronology instructions do not
enable it. An actual short montage and render using distinct eligible source
cards retained all three flashback-view anchors at 6.375, .875 and 2.125s.
Independent decoded visual matching identified source frames `[96,13,32]`
at output frames `[7,22,37]` (15fps), all within one frame of observed source
centers; technical QC and retained-story checks passed. The same reversed
card reply with ordinary, chronological and negated-flashback briefs remains
non-directed, and ordinary increasing alternatives still render completely.
This deterministic visual-marker control and local transport replay validate
requested presentation order, not actual model perception or viewer taste.

### Verified selected-window silence in source-only edits

On 80f0d01, two otherwise identical actual source-only three-second renders
used the same six-second visual source and the same two 1.5-second source
windows at offsets .35 and 3.2 seconds. One input container had no audio
stream, the other had an all-zero AAC stream. Both yielded 90 frames of
decoded video and identical silent output PCM. The existing rank penalized
the latter (first hard-rank component 1 instead of 0), solely because the
container advertised audio.

The correction retains existing no-stream intent and only extends silence
proof for explicitly source-only montage settings with no expected music
or effects and no requested talk mode. The actual input decoder must report
successful, error-free decoding and supply the complete selected source
window, whose measured peak before resampling, fades and mixing must be
below the existing decoded silence threshold (1e-5). Proof is bound to the
source ID, start/span and output placement/duration; post-mix replacement
or retiming of a different window cannot inherit this evidence. Inputs that
are not selected do not override evidence from selected windows. The
finished master still needs independent decoded silence and all other QC
checks; a silent export or a silence classifier label alone proves nothing.

Both matched three-second masters now have the same decoded audio hash and
rank (0,0,0,0,0,0,0.0,0). The silent-stream controls explicitly asking for
talk, sound effects or an unavailable automatic soundtrack remain flagged
(first hard-rank component 1); the soundtrack-required check still fails.
Numeric evidence checks reject nonzero peak above the established limit,
NaN/Inf, decoder errors, short/missing windows and changed source/timing;
all locally decoded or mocked PCM in this validation is silence. No
non-silent audio generation, protected recordings, downloaded models or
human-preference result is implied.


### Decoded velocity-ramp return-motion freeze guard

The existing quarter-second endpoint-only freeze check falsely labelled
continuous periodic motion as a pipeline freeze. A directly authored
silent, motion-softened rotating-wheel fixture used the actual integrated
`time_map` velocity curve, including its 0.28x plateau, at 30 and 60fps.
Lossless 4-second decoded controls (120/240 frames) measured median plateau
quarter-lag change 0 at both rates despite adjacent-frame median changes
55.777/36.397 (8-bit gray levels). Old QC marked the genuine motion frozen,
including with the correct ramp flag; the narrow fix preserves both shots.
An ordinary lossy x264 30fps control independently measured quarter-lag
0.447 and adjacent 55.723 and was falsely frozen at 1.07–2.27s; corrected QC
reports no freeze. In the exact same timeline, injected 1.05-second holds
still trigger hard frozen-shot repair at both rates, including a single
intervening changed picture and uniform periodic exposure pulses. Only
three strong (`>=2` gray levels), non-overlapping, spatially centered
within-window differences can negate a `<0.5` endpoint-only freeze;
ambiguous, weak and too-short evidence retains the previous decision.
Black, flashcut, repeat and detail classifications are unchanged in the
paired fixtures. These synthetic decoded controls isolate temporal aliasing,
not model quality, authentic wheels/audio or human preference.

### Native temporal evidence rejects tile-label placeholders

Using the four actual three-frame windows from the same authorized
synthetic visual pilot, the existing full-row request returned no final
JSON after its two attempts (82.61 s). A compact equivalent with a typed
schema also exhausted both attempts (85.44 s). Splitting two rows did
not make that packet finish; the first single-row request did finish,
but its accepted final observation was role=establish, before='1a',
after='1c'. Those are the visible tile labels, not descriptions of the
source picture. The independent temporal validator had incorrectly
admitted that semantic placeholder as evidence. The production guard
now rejects bare numbered tile/frame/image IDs, directional labels,
numeric-only and empty/generic placeholders, while preserving literal
descriptions that contain labels plus real visual content, Unicode
descriptions, and legitimate unchanged/resting detail observations.
A second native single-row answer called a payoff with before='3a: red
square left of blue circle' and after='3c: red square left of blue
circle'. The measured impulse was real, but the stated descriptions were
identical except for the tile labels. The guard now also removes a bare
leading frame-ID prefix when comparing literal content for payoff,
build and reaction, so an ID change cannot assert a subject action.
Actual changed descriptions and unchanged establishment/breathe details
retain their original text and evidence.
Both exact native responses are covered by offline regressions. No
source candidate is discarded by this advisory validator, and the
existing measured-motion requirement for a payoff is unchanged. The
packet-splitting experiment is not enabled as a production change; its
native semantic reliability was not demonstrated. This is measured
false-evidence rejection, not proof of better temporal understanding.

### Native effect direction: image labels are not plan indices

The actual synthetic alternative's effect evidence contained one
eligible card at plan index 0, displayed as image tile 1, with only
gentle_push and gentle_pull allowed. The old generic request returned
parseable but invalid final JSON (14.78 s); a compact request plus an
exact per-card schema also initially returned invalid output, and its
retry did not finish. An explicitly clarified compact request on the
identical image/card/context packet preserves up to three meaningful
eligible effects, distinguishes card.tile from card.index, requires
distinct plan indices, and states the existing one-reveal/one-foreground
limits. The schema bounds each row to its card's exact plan index and
allowed operations, and the same independent validator remains final
authority. The first 3000-token attempt exhausted its budget; the
5800-token retry returned a validated final answer with one allowed
gentle_push at index 0 (1333 prompt tokens, 2571 completion tokens,
25.83 s on the successful attempt, 58.31 s total). Input image SHA-256
of base64 JPEG text was identical:
71c7f2d9eb89e1fb51727ec85b66341beb55f50a42fadb4aef56c13f9cea16ac.
This is one real native bounded decision where the prior alternatives
abstained, not a population-wide reliability/latency claim. An
intentional empty adjustment list remains valid; no ungrounded effect
is accepted and no timing/source/shot order is modified by this request.
The matched decision is not evidence that the effect improves viewer
preference; actual rendering and independent QC remain required.

### Source-only visual revision requires a fresh, identical audio attestation

The 7bd93c1 critic rejected a numerically improved visual join even when
the source-only candidate had a non-silent decoded mix, an identical
output audio hash and no expected independent soundtrack. The guard
required verified independent soundtrack evidence for every non-silent
master. Simply accepting all non-silent original-sound outputs would
not prove their source or selected interval and would weaken the guard.

A source-only montage with no soundtrack, explicit effects or requested
talk may now produce a private input-window attestation from successful,
complete actual mixer decodes. It binds the admitted source file identity
(resolved path, SHA256 and stat signature), selected source start/span,
output start/duration, consumed sample count and SHA256 of the actual
decoded PCM. The normal multiple-candidate execution reuses the admitted
fingerprint; a single-candidate job verifies it before analysis. All
selected streams must have complete receipts or confirmed absent audio,
and at least one must contain measured signal for a non-silent source-only
repair. The report exposes only an opaque digest, number of windows and
signal status, never a path or PCM. A changed input, missing decoder
receipt or changed post-mix selected interval cannot inherit proof.

The actual visual revision rechecks the attestation against its own
edited source windows and the admitted source identity before and after
rendering. The competition independently decodes both masters and still
requires bit-identical output audio hashes, equal freshly verified
source-window attestation, no independent soundtrack requirement or
quality issue, and the original picture/story/technical quality gates.
A restored checkpoint has no executable revision closure and never gains
a fresh proof by copying an old report.

Numeric/mock competition evidence: clean join cost .7 to .1 was rejected
before and is accepted only with matching fresh source attestation and
output audio hash; absent/changed attestation or changed output hash keeps
the original. Real all-zero AAC source-only control also runs the actual
visual revision and verifies the same source-window attestation and
decoded output audio hash, and changing the source identity blocks the
revision. The same receipt cannot certify changed source, start, span,
placement or duration; equal source bytes at another path are not the
same admitted identity. Missing soundtrack, talk, opted-in effects and
intentional silence retain their independent gates. This does not
independently validate audible synchronization or prove preference on
non-silent footage; all actual decoded PCM in the tests is silence and
the non-silent measurements are numeric mocks only. No protected audio
or model was acquired.


### Portrait optional-text reservation through actual compositing

Optional lyric selection already excluded *sung* phrases crossing titles,
spoken dialogue or cards, but both real paint paths extended the display
past singing without preserving the selected reservation. In a silent
480×854/30fps H.264 authored placeholder visual probe, words `GLOW QUARTZ`
finished at .90s and explicit title `ARRIVAL` began at 1.0s; selection
accepted the eligible phrase, yet the learned punch word `QUARTZ` remained
at .44–1.64s. Actual production TitleFX → TypeLayer composition erased
1824 of 5627 independently rendered title-core pixels at 1.3s (67.64%
retained). Carrying the selected busy intervals to punch and ASS lyric
event ends caps only optional readability dwell (QUARTZ now .44–1.0s),
without changing the original word, reveal, font, placement or title.
Corrected independently decoded glyph retention at 1.3s is 99.77%; prior
unreserved lyric glyph counts remain within 4% for the matched encoded
controls. For ASS, a fractional dialogue start1.003s no longer inherits
a selected phrase's 1.20s tail: it ends at the inward1.00s boundary and
the decoded spoken-caption frame at1.1s is byte-identical to the actual
caption-only control. Full requested lyrics and reservations not reached
by an optional display remain unchanged. The reservation is restricted to
already-known selected text intervals; this does not assert arbitrary
subject occlusion detection, musical alignment or human preference.


### Exact native source-frame cadence at integral retime boundaries

The integrated source clock `time_map` has a floating-point boundary defect:
source-frame targets infinitesimally below an integer were floored one frame
earlier. This produced actual repeated and skipped output pictures even
when the rational cadence was precisely one source frame per output frame.
Three independently frame-coded silent visual sources were encoded, then
rendered by the actual ShotReader and writer (60fps, 4s, 240 frames each).
Decoded marker IDs matched the reader trace on every frame before and after.

| Native FPS / speed | Old wrong source frame IDs | Old repeats / skips | Corrected wrong IDs |
|---|---:|---:|---:|
| 50 / 1.2× | 133 of 240 | 3 / 2 | 0 |
| 60 / 1× | 1 of 240 (frame123) | 1 / 1 | 0 |
| 30 / 2× | 1 of 240 (frame123) | 1 / 1 | 0 |

Only targets within `1e-7` of an integer source-frame position are snapped;
that is at most 6.7 nanoseconds of source time at the renderer's minimum
15fps native rate. A 36,000-frame integrated 1.2×/50→60 clock had drift up
to about1.17e-8 frames, all corrected. The real 1.3×/50→60 fractional
noninterpolated output retains the exact floor of the rational 13/12 advance;
actual 0.5×/30→60 optical-flow decoded output is pixel-identical and source
traces equivalent before/after. The prior fast-shutter audit now compares
its legacy shutter blending and new scene-safe blending on the *same*
corrected clock, preserving actual cut, clean-motion and rewind/stutter
controls. No change to integrated speeds, meaningful fractional targets,
RIFE, scene safety or output durations. This is measured cadence accuracy,
not an assertion of subjective creative superiority.

### Original-sound velocity ramp shares the picture source clock

On e6bc4d7, actual visual ramp source times were nonlinear while the
original-only mixer read the same source span linearly. A normal 1.8 s
ramp at 60 fps (peak .45) reached visual source position .8332 s relative
to the shot at frame 77, while the linear input resample read 1.3600 s:
526.8 ms of source-coordinate mismatch. A 2.4 s ramp reached 702.3 ms
maximum error. These are numeric source-read positions, not synthesized
sound or a measured audible waveform.

Eligible original-source non-dialogue montage ramps now share the actual
bounded visual time map with audio interpolation. The cumulative picture
writer frame clock, including fractional planned joins, maps the existing
absolute output sample positions to the same source-time knots. The
existing exact mix sample length, requested source span, source-end
protection and per-shot fades remain intact; unavailable tail samples
are not manufactured by stretching a shorter decode. Both the writer
and mixer cap the eligible map to the actual selected source interval.
Dialogue/talk and sources classified as speech or substantial mixed
speech, cards, pulse/anchor/time-reversal treatments and independent
soundtracks keep their existing separate behavior. Rolled-over source
audio proof binds the actual ramp frame interval and peak in addition
to its earlier admitted source and selected interval; changed time
treatment cannot inherit that receipt.

For 30 and 60 fps numeric controls, each shared output frame instant
now matches the visual source-read position within two 48 kHz sample
periods rather than the measured half-second mismatch, including
a source-end-limited case. An actual three-second all-zero AAC source-only
render with a fractional .37-second prior cut instrumented the real
ShotReader and mixer: all overlapping ramp frame/sample instants match
within two sample periods, 90 frames are decoded and the WAV contains
exactly 144,000 stereo samples, all zero. The actual subsequent visual
revision retains the same source-window attestation and decoded output
audio hash. No additional soundtrack, sound effects or non-silent
audio were generated or fetched. These are source-clock and silent
pipeline controls, not audible pitch-quality, exact native-frame
decoder timing, dialogue-ramp semantics or human preference evidence.
Other temporal treatments and pre-existing post-mix replacement
semantics are not established by this test.


### Native sample aspect versus display framing at a portrait cut

Actual square-pixel working geometry matters independently of the encoded
sample count. A matched silent visual fixture authored the *same* moving
circle and two internal landmarks in display space, once as 320×240 samples
with SAR2:1, and once as native 640×240 square pixels. Two 1.8s shots were
rendered by the actual moving subject tracker and portrait180×320/30fps
writer (108 decoded frames, no audio). Old metadata ignored SAR, squeezing
the first subject to median width/height .50575, area2897.5 visible pixels;
the square-pixel reference shot was aspect1.0, area5879. Correct display
normalization before rotation gives the first shot aspect1.01149, area5805
(98.74% of the matched reference area). The actual moving crop now follows
the same center (90.74–92.16 vs the reference90.74–92.17 output pixels), with
clear margin and unchanged source-time traces and source hashes. Ordinary
square-pixel control geometry stays unchanged. Direct AI frame grabs also
preserve the declared display shape instead of losing SAR in raw BGR.
The 320×120 SAR1:2 control becomes 320×240 working geometry but still
reports native quality120 pixels; a real display-matrix rotation yields
240×320 working geometry and 120×320 native samples, preserving orientation.
Missing, malformed or extreme ratios retain the square-pixel fallback;
valid non-square geometry has bounded expansion/aspect. Native resolution
and display dimensions remain separately reported. This establishes decoded
shape preservation across source formats, not person identity or viewer taste.

### Post-mix picture repair cannot substitute a different retained source window

On 38071f5, an actual source-only three-second edit selected a static
first source at .35 s and a moving second source at 3.2 s, both with
all-zero AAC streams. The actual mixer decoded just those two input
windows. QC found the static first shot frozen for 0–1.5 s, and a
controlled picture-repair proposal replaced it with the moving source
at .2 s. The actual rerender passed the picture freeze check and the old
repair loop accepted it, but the new .2 s source window had never been
decoded into the mix: source selection and prepared audio no longer
corresponded. The source attestation correctly stopped certifying the
new window, but did not previously prevent delivery of the stale mix.

The post-mix repair guard now checks both original and proposed source
windows, including output timing. If a changed window contributes
retained original sound, spoken-line audio/captions, or an opted-in
crowd/ambience bed, the repair is withheld unless its original source
interval is unchanged. The source-bed definition is shared with the
actual mixer; a separately selected soundtrack with no retained source
sound remains independent of the picture window. The existing talk
repair exclusion stays intact. A silence classifier or a silent render
cannot attest that an unprocessed new audio window is identical.

In the actual matched audio-bearing control, the proposed replacement
is withheld before rerender; the original .35 s source window, prepared
mix and unresolved 0–1.5 s frozen-picture QC remain intact, with the
explicit repair-history reason that source sound/captions need to be
rebuilt. In the matched no-audio-stream visual control, the same
controlled replacement is independently rendered and the genuine
freeze is cleared. Both masters have 90 decoded frames and silent
output. Numeric controls cover original sound in either window,
unchanged visual effects, independent soundtrack, crowd/mixed bed
selection, explicit dialogue/talk and output placement. This is a
fail-closed safety gate, not a reconstruction of source-dependent
repairs or evidence of improved artistic quality for the unresolved
shot. All actual test audio is silence; no protected track, recording
or model was retrieved or generated.

### Transactional remix of a verified source-only replacement

The fail-closed 7dd2d57 repair guard preserved original audio but left an
otherwise fixable frozen picture whenever changing the selected original
source would require a new mix. A narrow repair can now rebuild both
picture and retained source audio together. It is intentionally limited
to source-only montages with no independent soundtrack, SFX, dialogue,
actual captions/title, template or music breaks and supported source
clocks. Every chosen source must have its admitted identity and complete
selected-window receipt; absence of audio must be confirmed. Speech,
unsupported temporal effects, one-frame audio windows, and incomplete
source or clock proof remain outside the remix path.

The proposed source mix is written to a separate WAV, with exactly the
original requested sample count and a shared picture-source time map
for eligible linear and ramp windows. The actual source identity,
selected window, output placement, source-time curve and decoded input
receipt are rechecked after rendering. Both original and proposed
masters are independently decoded: the frame count and decoded audio
sample count must match, allowing at most one AAC frame of codec padding
relative to the exact WAV duration. The expected signal-versus-silence
state must stay the same and agree with both delivered outputs, with no
full-scale overshoot, new reported audio dropout, missing audio check or
unsupported true peak. The existing picture and story quality gates
still must accept the same proposed render. Only then does the exact
new WAV replace the original mix and its newly verified receipt become
active. On failure, the old WAV, original rendered master, original
selected window and unresolved quality evidence remain available; later
visual revisions use the active verified mix only.

Actual controlled evidence: a source-only three-second edit with a
fractional 1.47-second static first shot and its genuine 1.47-second
freeze can now accept a replacement from the moving second source at
.2 s, after actually decoding that new window and rebuilding both
selected inputs. The previous render and replacement contain 90 frames
and the committed WAV exactly 144,000 stereo samples, all zero.
The source-window attestation changes to the replacement, the real
freeze clears, and a subsequent actual visual-only revision retains the
new attestation and identical decoded-audio hash. A truncated
replacement input decode, a mocked decoded sample-count mismatch,
an actual non-improving visual replacement, and a mocked final WAV
promotion failure each retain the same independently decoded original
picture and audio and unresolved freeze. The no-audio-stream visual
repair remains unaffected. Numeric controls verify signal-presence,
exact frame/sample count, peak and dropout gates and the shared linear
source-read positions at overlapping picture-frame/sample instants.
Actual input and output PCM in these tests is silence, and signal
presence/peak rejection fixtures are numeric metadata only. This
demonstrates transactional source selection, visual QC and timing, not
audible preference or perceived pitch quality on real source sound.


### Confirmed contiguous source crop continuity across a plain join

Two adjacent 1.2s windows of the exact same source, actual source and writer
clocks contiguous, with matching static camera program and no transition,
need not visually jump merely because independent trackers reset. On a
silent authored 640×360 moving rectangle, actual 180×320/30fps portrait
writer output (72 frames) showed a marker-center discontinuity 97.5→86.5px
at the plain join, despite source motion continuing normally. A bounded
whole-run observation (the actual two windows, not the entire source),
validated for full decoded thumbnail coverage, consecutive visual
continuity and the existing unique moving-region tracker, produces
90→90px and retains the visible rectangle. With a real authored nine-frame
occlusion straddling this same join, the old crop showed only189 bright
marker pixels at the last visible frame, then reappeared at83.5px. The
shared track retains3339 marker pixels before and after the gap, at90px;
exactly the same nine source frames remain occluded (nothing synthesized).
Source frame traces, timing, crop geometry, camera programs and source
selection remain unchanged. Actual slower ambiguous tracking, known source
cut, unexpected decoded hard scene change despite empty cut inventory, and
an explicitly placed zoom transition all retain byte-identical decoded
fallback output. Different source/moments, nonintegral writer windows,
face/anchor, intentional transition/treatment/retime, mismatched camera
settings or unverified continuity are ineligible. Existing known-scene
tracking stays unchanged. This demonstrates measured cross-shot crop
continuity at the supported plain joins, not identity inference, reliable
detection of every unsampled cut or human preference.

### Automatic local auditions budget distinct recordings, not aliases

On cd838292, the local picker selected twelve relevant files and eight
seeded exploratory files before computing exact content fingerprints.
With 64 byte-identical phonk aliases and one distinct authorized local
recording (seed 1), all twenty shortlisted files pointed to the same
recording identity. The actual automatic-music pipeline auditioned only
the alias. It returned no soundtrack when that alias had no supported
audible excerpt, and selected the same recent recording again when
the alias was playable, despite the existing repeat penalty. The
distinct local alternate was never evaluated.

The bounded shortlist now fills its twelve relevance slots and the
remaining space in the twenty-recording audition budget with distinct
full-byte fingerprints. It preserves the existing ranked ordering and
seeded exploratory sampling when ordinary distinct files are present.
A duplicate or unreadable file does not use a distinct decode slot;
the ranked scan is capped at 96 file probes and the exploratory scan at
64, with progress and an explicit cap notice when unchecked files
remain. It neither claims skipped files are duplicate nor invents
music if no authorized viable recording is found.

In both actual automatic-music controls, the picker now auditions
exactly two recording identities and selects the distinct alternate's
actual local path and SHA256. The actual section scorer commits its
supported four-second source offset, six-second selected duration,
relative two-second drop, and matching excerpt-relative measured beat
grid; subsequent lead changes do not replace the fixed excerpt.
Thirty distinct local entries retain the prior twelve-plus-eight
sampling sequence and the same path representatives; an unreadable
fingerprint is backfilled. A 1,000-alias mocked inventory is bounded
to 160 fingerprint probes and one rejected audition with no fabricated
fallback. Missing-library, exact named recording, ambiguity, recent
replay and measured audible-window behavior retain their independent
gates. These controls use inert local placeholder bytes and numerical
analyzer metadata only, not decoded or generated non-silent audio.
They demonstrate candidate coverage and exact selected-section
provenance, not preference for any real song or artist.


### Exact anchor visibility through transition shutter geometry

A real authored 960×360/60fps moving isolated-region source was rendered
into a silent portrait180×320/30fps three-shot master. The directed payoff
and measured impulse sampled source .20s at output frame30 (exact reader
clock). The decorated incoming whip displaced the entire region out of the
output in every actual camera/shutter projection: ordinary clean framing
retained1.0, maximum of all15 effect projections0.0, every inverse viewport
inside source (no reflected substitute). Old reader-only anchor evidence
reported both moments retained despite decoded frame30 having zero marker
pixels and zero contrast. The detector now records `transition-crop` and
exact join1 with separately retained reader evidence; both anchor and
impulse correctly fail in the decorated master. Independently decoded
clean counterpart has2150 marker pixels and213 gray levels of contrast.
A real zoom and actual whip away from the anchor both keep retained
anchors; an ambiguous partially visible projection, reflected border or
already clipped normal framing abstains. No full-scene or identity claim
is inferred from the isolated region or a local single-face observation.
The real competition loop prioritizes the proved join instead of guessing
from local taste, and keeps its clean rerender only after existing audio,
frame-count, near-static, no-new-defect, join-cost, source-progression and
story-preservation gates, plus actual recovery of the nominated anchor and
impulse. In the actual paired silent controls it selects the exact clean
master with the original audio hash and story loss1→0; no simulated
preference or model vote. Intentional effects away from the anchor are not
changed by the detector, and no global transition intensity is reduced.

### Color matching excludes already discarded picture padding

On d4e92cdf, cross-shot color matching sampled the whole decoded source
thumbnail even when the real render removed the admitted analysis crop.
Near-black compressed letterbox/pillarbox pixels at 13–17 luma can survive
its existing extreme-pixel exclusion, making otherwise identical visible
images receive different exposure and channel gains.

An authored silent control uses identical moving 180×320/30 fps active
picture in unboxed and 90px-per-side intensity-16 padded lossless sources.
The existing analyzer independently returned the conservative normalized
crop (0.229167, 0, 0.770833, 1); real centered portrait writer geometry
then shows the same active picture. On three one-second shots, decoded
mean absolute active-channel difference changed from 36.6777 to 5.9959
levels, an 83.65% reduction. The unboxed dark swatch [63,73,86] (BGR)
previously jumped to [102,115,133] on the padded shot; it now reads
[72,82,95]. The highlight [210,213,218] previously became [235,241,251],
now [212,215,220]. All 90 writer frames, logical source-time traces and
source byte fingerprints are retained.

The correction scopes the existing thumbnail estimator to the validated
normalized picture crop already used by the renderer; missing, invalid
or inadequate-area crop evidence keeps the original sampling. Original
matching equations, gain limits, camera, tone curves and explicit looks
are unchanged. Actual unboxed dark/film contrast controls are
pixel-identical decoded before and after. Residual difference is expected
with the analyzer's conservative crop and sampling/encoding; the test does
not claim perfect color matching, HDR tone mapping or human preference.
No external media, music or learned model was used.

### Measured RMS alternate when no structural candidate covers real sound

On 86942bdd, automatic audition could only rescue an audible alternate
from the existing phrase/downbeat/drop candidates. A 20-second numeric
analyzer record with no available structural candidate except its
silent opening had a genuinely measured, fully audible 8–14-second
window. The actual automatic picker rejected the authorized recording
for a calm montage, whether or not its accent map was available; it
also rejected the same later window with valid measured beat support
for a hard treatment. The usable later interval was never considered.

Only after all existing structural candidates fail the measured
audibility gate, the picker may now select one RMS-backed source
interval. The search uses complete finite half-second measurement
bins within the first 240 seconds of actual automatic-analysis data
and the legal full excerpt/sample range, with a majority of measured
audible bins, evidence near the opening, two consecutive audible bins
and no unexplained silence longer than one second. A solitary peak,
missing data or unsupported tail cannot authorize a recommendation.
The fallback score is its measured coverage, with no phrase, chorus or
drop bonus; it is always reported as low confidence. A hard/highly
timed or explicitly metered requested treatment rejects an RMS-only
unmetered candidate. Existing measured structural selections are
unaffected, including purposeful quiet builds.

The actual numeric automatic-music controls now commit exactly the
eight-second source offset and six-second excerpt on the authorized
local recording, with a measured low-confidence RMS reason and no
claimed structural drop or phrase. Where no sufficiently supported
within-window beat pairs exist, relative beats, kinds and strength
vectors are empty and no measured BPM is reported. Actual supported
beat pairs remain available in the separate metered control, but
unverified structural timing is still omitted. The RMS evidence and
unmetered planning policy survive actual locked-candidate replay and
subsequent section-length/lead handling. Replay rechecks the same
locked source sample against the new measured RMS evidence and,
where claimed, the within-window beat evidence. Missing measurement
rejects the candidate instead of relocating it or fabricating timing.
An explicit named timestamp of 4.125 seconds remains unchanged.
Numeric controls reject isolated
energy, disjoint/long silent gaps, incomplete/nonfinite measurement,
out-of-analysis windows and malformed or unsupported beat evidence.
No audio or music was generated or accessed; the controls use only
analyzer feature arrays and inert authorized-library identity bytes.
This verifies legal excerpt candidate coverage and honest timing
claims, not the artistic value of a real recording.

### Timed requests consider genuinely metered RMS alternates

On 6c439341, two equally audible six-second intervals in the same
numeric analyzer record were legal RMS alternates: 8–14 seconds was
unmetered; 20–26 seconds had twelve measured beat-strength pairs.
The only structural candidate was the silent opening. A calm edit
correctly chose eight seconds, but an energetic brief, a rapid
cut rate, and an explicitly metered style all chose that same
unmetered interval and then rejected the recording, overlooking
its supported later interval.

Only for a brief whose existing audition gate requires meter, the
bounded RMS candidate scan now ranks intervals with measured
within-window beat support ahead of otherwise legal unmetered
intervals. Coverage, complete-bin requirements and stable earliest
tie-breaking remain unchanged within each class. If none have
support, the best unmetered interval still fails the same gate.
The actual picker controls now commit source sample 960000 (20
seconds at 48 kHz), not the unsupported earlier window, for all
three timed treatments, both with equal RMS coverage and with one
isolated quiet bin in the later interval. Calm selection remains
exactly source sample 384000 (8 seconds); explicit named time
4.125 seconds remains unchanged. Fresh same-window replay retains
the evidence, low confidence and no claimed phrase/drop. A timed
request with no measured supported beat interval still rejects
the recording. The 240-second numeric search used no beat probes
for an ordinary brief and at most 469 beat checks for a six-second
timed interval; one local run took 3.9/11.1 ms respectively. This
is a bounded numeric selection correction, not proof of actual
recording suitability or musical taste. No music, audio or user
recording was accessed or generated.

### Continuing explicit title across a source-discontinuous join

On fcae663f (replayed with the admitted-picture color correction), a
continuing intro word cached the first shot's vertical band until its end,
even if the next plain source join introduced a salient region underneath
the actual glyphs. An authored silent 480×854/30 fps, two-source, 42-frame
portrait control moved one isolated green region from the lower picture
to the title band on writer frame 21. The explicit ARRIVAL word held its
original .36-height placement. On post-join frames 21–38, decoded white
core overlapped 3,373–3,549 target pixels, and minimum green-region
retention was 82.505%.

The correction inspects the actual emitted core alpha only at the first
writer frame of a plain source-discontinuous join while the same word
continues. A locally available face detector (no model acquisition) or the
existing unambiguous isolated-region geometry can justify a move only
when material overlap is present and an existing normal title band
clears all protected rectangles while the full core stays inside the
picture. It translates all alpha layers together, keeps reveal timing,
word, font, glow/shadow and scale, and then holds the band until another
eligible join. No new placement is inferred on ambiguous/no-overlap
evidence, intentional transitions or foreground-matte requests.
Placement state resets at each actual render so repair attempts cannot
inherit a prior moved band.

The actual decoded control moves to .240562-height at frame 21. Minimum
green-region retention is 99.589%, maximum white-core overlap is one
codec-edge pixel (down from 3,549) and minimum white-core pixel count
retention is 99.526%. Pre-join decoded mean absolute pixel difference is
under .2 levels (encoding context); all 42 logical source-time samples,
source byte fingerprints and title timing remain unchanged. A second
actual render with the same title object is decoded pixel-identical.
Actual safe non-overlap, two-component ambiguity and intentional zoom
controls remain decoded pixel-identical to their original placement.
A separate mid-gray fixture with explicitly injected annotated local
face bounds (not a learned face-detection result) also restores the
subject under the same geometry gate, with no inference/download call
added except the bounded local-only check.

This is evidence for avoiding the supported known collision at plain
joins, not tracking every moving subject within a shot, face model
accuracy, complete social-platform UI safe zones or human preference.
No external media, music or learned model was acquired.

### The named recording's requested best part needs measured audio

On 36544dac, the default best-part choice for a named authorized
recording returned its source start when detailed accent analysis
was unavailable, even if measured RMS bins showed its opening was
silent and its 8–14-second interval was fully audible. A structural
selector could similarly prefer a silent opening despite a real
audible structural alternate. The recording was not wrong; its
chosen source interval was.

For best-part mode only, choose the highest ranked existing
structural candidate with actual within-window audible evidence.
If none qualify, use a legal measured RMS-only alternate under the
same bounded rules, carrying its low confidence and metered/unmetered
evidence into the soundtrack receipt. Never substitute a recording.
The actual named-track resolver and real render planning controls
now pass source sample 384000 (8 seconds at 48 kHz), preserving the
recording's path and identity; locked replay restores that same
interval and rejects missing fresh evidence before planning rather
than shifting it. Numeric checks preserve a quiet but measured
opening, the real structural phrase alternate at 6 seconds, a
short audible recording's full length, and the explicit start and
4.125-second timestamp. Re-selecting an explicit or ordinary
structural window removes stale RMS evidence. Missing measurement,
an isolated peak or no legal audible alternate produce an honest
unavailable error in best mode rather than a silent recommendation.
No new audio was generated or accessed; the actual pipeline was
exercised with inert authorized fixture identity files and numeric
analyzer outputs. This verifies choice and exact source evidence,
not actual music quality.

### Candidate replay uses the completed, verified excerpt duration

On 6eb40a8, the competition passed the original requested duration
to every candidate even when its first completed master was shorter
because of the available footage. A numeric source control reproduced
the new RMS evidence failure: a ten-second request first selected
20–30 seconds of the named recording, then its six-second footage cap
selected 12–18 seconds. The actual first planning path used the
shorter interval. Replaying 12–22 instead failed its fresh RMS guard,
even though the actual locked 12–18-second interval remained valid.
The same competition loop also passed ten seconds when its first
verified explicit-timestamp master was six seconds. The regression
test fails both branches against the original production competition.

When the completed leader has a verified audible soundtrack, valid
recording/range/digest identity, and a full selected source sample
count exactly agreeing with both declared duration and independently
decoded picture frame count, subsequent candidates now use that
verified duration rather than the pre-cap request. The source start,
identity and sample count are not relocated. The actual competition
and planning controls, using numeric analyzer and decoder receipts,
now pass ten seconds to the first trial and precisely six seconds to
its challenger (180 frames at 30 fps, 288000 source samples).
Both the RMS-only source start at 12 seconds and the explicit
timestamp at 4.125 seconds arrive unchanged. A challenger with the
same source digest but a mismatched decoded clock or effectively
silent audio cannot beat that leader. An incorrect restored clock
is re-rendered; a genuinely matching restored candidate is reused.
No duration override is authorized from short/padded source samples,
missing or silent waveform evidence, mismatched declared/decoded
clocks or excess audio/video discrepancy. These are numeric
receipt and planning controls, not actual audible music-quality
validation; no new audio or recording was generated or accessed.

### Recurrent short blackouts under an explicit no-flash brief

On b62889b2, the residual blackout QC required each contiguous run to
last at least .2 seconds; the source and output cut logic could also miss
a flash that returned to the same picture. An actual authored silent
60fps visual source with native black frames 57, 135 and 189 escaped
both the 30fps dense cut and 4fps coarse source analyzers (no detected
cuts; non-strict window penalty 1.2). The plain 240-frame renderer
preserved all three single-frame blackouts. Previous decoded QC reported
no black, unplanned cut, freeze, repeat or soft picture defect despite
the explicit no-flash request. Actual shoulder-to-black jumps were
approximately 125.8 levels, return differences approximately 3, and
ordinary local motion approximately 2.9.

The additional gate is enabled only by the explicit no-flash/flicker
brief. It first removes precisely the same intended dark intervals as
the existing long-run gate. At least two independent short residual
black runs in the same writer-owned plain shot must each have real
visible textured shoulders, enough ordinary local decoded motion
evidence, the existing flashcut jump threshold (22 or five times local
median, whichever is larger), return below half the smaller jump, and
the existing .96 repeated-picture likeness threshold. It abstains on
a lone brief blackout, unrelated picture shoulders, cut boundaries,
planned effects/template/transition ambiguity or insufficient evidence.
The existing .2-second long-run threshold and ordinary creative flash
policy are unchanged.

The portable test independently decodes native frame-index bars to
select frames omitted by that installed FFmpeg's two source analysis
rates. With the local 60fps source, omissions 55, 133 and 189 survived
the real writer at .9167s, 2.2167s and 3.15s, each one frame (.0167s).
Their decoded jumps were 125.841, 125.838 and 125.735; returns 2.889,
2.895 and 2.988. Ordinary QC remains unchanged, while explicit
no-flash QC records exactly three recurrent blackout spans on shot 0
and admits it to the existing repair gate. An actual clean alternate
window in the very same source file, with matching 240-frame output
clock and verified silent output, removes all three defects and is
accepted by the existing measured shot-repair rule. The independently
hashed source file is unchanged. This control exercises the repair
gate, not automatic choice of a particular replacement by a model.

Actual decoded controls retain exact planned black hits/breaks, ordinary
creative flashes, intentional transitions, known cut boundaries,
visible dark texture and ambiguous unrelated returns. They also show
that a third recurrent blink must not be traded for removal of a
different blackout shot merely because .033 seconds falls within a
previous .04-second duration tolerance. The separate verified
recurrence count may not increase in either shot or transition
acceptance, without changing audio/story or the existing long-run
gates. Scope is measured recurring residual dark interruptions under
an explicit brief, not classification of source intent, detection of
all single frames, white flashes, every styled transition or human
preference. No external media, music or learned model was used.

### Anonymous ballot contents must match their assigned packet

On b04ddbd the matched-study page exported only preference letters and
the independence declaration. The tally trusted a ballot's filename to
identify its assignment. In a synthetic 12-case, six-reviewer-per-case
preregistered panel control, the incomplete 71-of-72 ballots correctly
produced 11 case wins, incomplete evidence and a false human-panel
threshold. Copying one existing same-order ballot to the missing
assignment's filename falsely completed 72 votes, 12 case wins and
a true human-panel threshold. No new response existed.

The new sealed anonymous-packet ballot schema places the packet's
existing random code inside the exported JSON and verifies it against
the assigned filename before decoding votes. Copied same-order or
opposite-order ballots, missing codes and mismatched codes reject
rather than filling the missing assignment. Legitimately identical
answer patterns in separately bound packets remain admissible; the
control retains the full 36 A/36 B counterbalance. The page carries no
reviewer identifier, author label or order mapping. Legacy unbound
keys still reproduce raw counts and explicitly named numerical
thresholds but cannot authorize the human-panel or generic preference
threshold. The external key digest seals the binding schema; the code
is not a signature, proof of honest authorship or authentication of a
viewer, so organizer verification of independent real reviewers is
still necessary. All ballots were synthetic protocol fixtures; no
actual ratings, recruitment, music, recordings or media were acquired.

### Retained A/B playback bytes must still match their sealed assignment

On 7af62b0, even the new anonymous-code binding could not reveal an
altered retained playback packet. In a synthetic 12-case, six-reviewer
panel with valid packet-code bindings, altering one retained A.mp4
changed its SHA-256 from the sealed case/side playback hash. Tally
still reported complete votes, 12 case wins and a true human-panel
threshold because it never checked those retained copies.

Tally now hashes each retained A.mp4 and B.mp4 next to its assigned
packet code against the sealed case/author hash after undoing the
private presentation mapping. A complete synthetic panel with all
144 copies matching retains its calculated threshold. Changing one
copy leaves 143/144 matching, one mismatch, and the same complete
12/12 case-win arithmetic, but blocks human-panel and generic
preference authorization. Missing copies and missing/invalid sealed
playback inventories likewise leave the explicitly numerical fields
visible without authorizing the human claim.

A separate actual 360x640 60-fps silent visual playback control
establishes four exact valid retained copies across both presentation
orders. Replacing a copy with the correct byte-identical counterpart
remains valid; changing trailing bytes of one real file records one
mismatch; renaming it records one missing file; swapping its A/B
paths records two mismatches. Restoring the exact copies returns all
four matches. No new audio, music or protected media was acquired;
the real control is silent generated visual material and all votes
are synthetic bookkeeping fixtures. Retained-file verification is
not proof that a reviewer actually watched that copy, or proof of
the reviewer's identity, independent judgment or the authors' skill.

### Read-only grounded chronology in timed candidate selection

On b04ddbd2, the progression setup was coupled to permission to reorder
untimed source windows. A plan with beat metadata, a timed effect, audio
or dialogue could therefore remain wholly unverified even when the
three actual selected anchor sources and their observed scene windows
were sufficient to evaluate progression. Retaining three anchors in the
right order did not establish the order of every filler shot.

An independent authored silent stage fixture has explicit APPROACH,
CONTACT and COMPLETE picture labels, with source indices deliberately
shuffled (2→0→1), inspected source-time anchors and independently measured
source cuts. Six one-second timed slots use the exact same six source
windows and 3/3 anchors, with identical verified silent AAC and no black,
frozen, unplanned-cut, repeat or soft QC faults. Every actual decoded
frame confirms the backward sequence [0,2,1,0,1,2], versus monotone
[0,0,1,1,2,2]. The original treatment guard declines both plans because
beat metadata is present: both receive unverified chronology and the
same hard rank/story warning count. Their actual measured join costs
are .1332 and .2926 respectively, so the real old competition selects
the cheaper but earlier-stage-backtracking master despite the explicit
chronological instruction.

The correction separates the existing grounded policy setup from its
optional source-window solver. Only an explicit positive chronological
brief, complete observed anchor identities/scene support and the
existing supported three-distinct-source or sole-source scope may
establish an audit. Timed plans attach only reader-audit metadata; their
source windows, cuts, duration, speeds, beats, camera, audio and effects
remain intact. Every actual sampled source window must stay within the
observed scene region; unsupported windows abstain instead of deriving
a stage from source ordinal. Planned local stutter/rewind or callback
timing is unverified, not relabeled as semantic backtracking, while any
independently supported earlier-stage return still counts. Ordinary
montage and explicit nonlinear requests are not audited under this
chronological requirement. No scoring weights or technical/audio hard
gate ordering changed.

On the exact a554dc replay, the same decoded pair and costs yield
measured chronology violation versus consistent, story warning counts
1 versus 0, and the real competition now selects the monotone master.
The same existing progression-preservation gate rejects replacing
that consistent master with the backtracking candidate. An actual
intentional local rewind stays intact and records local temporal
uncertainty; removing inspected evidence for fillers 1 and 3 produces
unverified chronology, not a guessed violation. All 180 frames and
source byte fingerprints remain unchanged by the audit.

Completed candidate and rendered snapshots additionally retain the
chronology report. Explicit chronological montage candidate resumes
require a valid report (or honest unverified status); a missing report
must not silently lower the resumed candidate's measured story warning.
The actual two selected masters, saved through CandidateStore and
independently re-decoded on resume, select the same monotone master.
Removing the chronology report makes the corresponding explicit
candidate ineligible for restore. Engine-manifest and source/master
byte checks remain in force.

This establishes the supported anchor-source/timestamp sequence, not
independent factual event semantics, learned-model competence or human
preference; stage annotations in this control are authored ground truth,
not inference results. No external media or non-silent audio was used.

### The blinded presentation page itself needs a sealed identity

On 94eddd1, exact A/B playback hashes and anonymous ballot-code binding
still allowed a retained packet's index.html to be edited without
detection. In a synthetic complete crossed panel, adding a line
revealing Entry A's author to an otherwise correct original packet
left the A/B hashes, code and all ballots unchanged. Tally still
reported complete evidence, 12 case wins and a true human-panel
threshold, despite the altered presentation.

Packing now seals the exact byte hash of every generated anonymous
page (the frozen brief, neutral presentation and assigned-code export
logic). Before authorizing a blind preference threshold, tally
independently checks the retained index.html in every assigned packet
against that key's externally recorded inventory. In synthetic arithmetic
tests all 72 unchanged pages retain the calculated gate. Revealing
an author or changing the frozen brief on one page leaves all 144
media copies valid and the same complete 12/12 case-win arithmetic,
but reports 71/72 matching pages and withholds human/generic
authorization. Copying another packet's page, removing it, or
supplying an absent/duplicated page inventory likewise abstains.
Restoring the original exact page restores the calculated gate.
The page contains no reviewer identity or author assignment; hashes
do not establish what a person actually watched, independent reviewer
identity or genuine editorial skill. All ratings were synthetic
protocol controls; no real reviewers, music or protected media were
acquired.

### Impossible build and overlapping declared roles cannot enroll

On b02625d, the matched-study intake accepted any 40 lowercase hex
characters as its exact AI commit, including Git's null object
(forty zeroes). It also allowed the same exact build identifier
to be declared as a human editor or a reviewer. In the first role
collision, both AI and human submission attestations could have the
same author field. In separate synthetic crossed 12-case panels,
each invalid declaration independently produced complete 12/12
case-win arithmetic and a true human-panel threshold despite the
sealed packet, page and ballot checks. The null object cannot name
an actual commit; the identical role declarations are ambiguous.

Validation now rejects the null Git object and exact AI-build/editor
or AI-build/reviewer identifier collisions, in addition to the
existing editor/reviewer exclusion, before freezing. Tally also
validates the frozen protocol again: synthetic historically sealed
keys with these invalid declarations cannot authorize a threshold.
A consistent non-null build declaration, distinct human editors and
reviewers, and distinct AI and human attestation author fields
remain admissible. This does not verify existence of an arbitrary
non-null Git SHA, that the AI engine actually executed that commit,
or that different pseudonyms refer to distinct independent people.
The organizer verifies those facts separately. All comparison votes
and input identities were synthetic protocol controls; no actual
human ratings, recordings or media were acquired.

### Footage discovery: thumbnail similarity is not duplicate footage
A bounded offline candidate-ranking reproduction used authored synthetic cover
pixels and distinct fictitious video IDs/channels. The previous hard thumbnail
dHash distance <=6 veto discarded a distinct candidate sharing a cover, could
admit the same video ID twice if cover art differed, and could admit uncertain
footage after prematurely losing higher-relevance sources. All four new targeted
regressions failed before the change and passed after it. Within each existing
relevance tier, prefer different cover hashes first, then consider deferred
similar covers within the same download/channel budget. Exact repeated video
IDs are excluded; shared cover art is only advisory. Actual downstream clip
identity/content checks remain separate. This does not establish duplicate
content from cover similarity, actual source availability or human-level quality.

### Explicit narrative evidence is not rewarded for being absent

On c1dc354, candidate selection's legacy story warning summed only
returned anchor rows. An unvalidated/fallback story with no anchor rows
therefore had story_lost=0, could beat a partially grounded alternative
with one actual missed anchor, or tie a complete one. The local-model
status correctly said fallback, but the measured choice did not reflect
a positively requested narrative. The matched earlier native request was
"cinematic geometric shape study, establish action then resolution"; its
Thinking run returned no grounded anchors. No model capability claim is
made by the following correction.

A narrow positive instruction gate recognizes explicit narrative
construction, including that establish→resolution instruction, direct
story/arc requests and existing explicit chronology. Mere subjects,
genre/style words, ordinary montage, bare flashbacks, negated story
instructions, literal quoted subjects/hooks and the verbatim song field
are excluded. A positively requested nonlinear story can still request
structured evidence, without imposing chronology.

The existing three editor-selected anchor checks are measured separately
as required narrative evidence, not fictitious lost identities. For
explicit narrative, rows need actual source-time retention, the
independently decoded writer-frame clock and consistent anchor/shot
ownership, known phase/order and measured action-point evidence. Missing
or nominal rows remain unverified. Legacy story_lost remains unchanged;
the explicit-only rank uses the greater of measured anchor failures and
unverified required checks (not their sum). For explicit chronology,
verified source-order consistency, unknown evidence and proven
backtracking form separate increasing risk tiers before narrative evidence;
unknown is not success. The tier applies only when chronology is actually
requested, and still follows the existing audio/video, blackout/freeze
and clipping safety gates. Generic/nonlinear-only montage's relative rank
is unchanged. Fresh production renders bind the original brief, and
competition rebinds it independently on fresh/resumed candidates. Optional
repair cannot discard verified required evidence or hide a known
chronology violation by losing its report.

Actual procedural silent 180-frame controls use independently authored
APPROACH/CONTACT/COMPLETE stage sources, exact observed source windows and
silent AAC. Old fallback returned no anchors and story_lost 0, versus
actual two retained anchors with 1 measured missed anchor, and complete
three retained anchors with story_lost 0. Old selection chose fallback
against each (actual fallback/complete join costs .1332/.2926). The new
explicit narrative gate selects partial and complete respectively; ordinary
montage and bare nonlinear/flashback montage retain the old selection.
Known consistent / unknown / measured backwards source order tier 0/1/2
is verified on actual decoded stage sequences. A selected three-anchor
candidate with proven backwards order does not beat unknown chronology
solely from more anchors; a technically safe verified consistent candidate
wins. Inserting a real 12-frame blackout at output 45–56 outside the
grounded anchor frames demonstrates that hard technical safety still
selects the clean fallback. It remains deliverable, not mislabeled as
verified narrative. Actual out-of-range and wrong-shot nominal anchor
rows cannot gain required-evidence credit.

New acknowledged /review receipts optionally retain only numeric/enum
required narrative evidence and chronology status, separate from legacy
measured warnings, with no source identifiers, prompt or model prose.
Previously stored receipt shape and report text remain unchanged.
Explicit fallback reports the requested structure as unverified, for
example 0/3 editor anchor checks, rather than inventing lost identities
or claiming successful story construction. These checks do not prove
semantic narrative quality, factual event dates, learned-model competence
or human preference. No external media or non-silent audio was used.


### Acquired footage: observed-shot labels and sampled usable-window receipts

A deterministic, authored 640×480, 30 fps, six-second **silent** visual
control has a title in the first second, followed by detailed moving action.
Actual dense decode found the source cut at 1.000 s. Four real sparse
1.5-second samples showed the title first (mean luminance 15.20), then
action (approximately 102). The correctly annotated title had a bad-frame
label. The former projection over its entire sampling interval gave the
clean action window 1.125–1.625 s a +3 rejection penalty even though
per-bin quality was 0.79, card evidence absent and actual motion present.
The candidate midpoint 1.375 s was excluded. Same-shot label propagation
now gives that exact window zero penalty and restores the candidate; the
title itself remains rejected. Positive/negative identity, face scale and
hype are not projected across exact cuts; coarse cut bins and ambiguous
near-cut sample times remain unknown. Trusted face-track verdicts and crop
locations are likewise scoped rather than smeared across an adjacent shot.
No actual model inference was performed: pixel decode and controlled label
inputs isolate propagation, not recognition accuracy.

`acquisition_receipt` exposes a conservative **local** sampled lower bound
for the discovery coverage controller. It requires the caller's exact
canonical video ID and locally verified SHA-256, actual probe duration,
unpadded decoded quality bins (no exception defaults) and disjoint
minimum-half-second windows which pass the existing strict planner,
identity and clean-cut gates. The caller must bind the analysis and
receipt to the same immutable returned file before/after decode; these
are not verified remote source-clock positions. Overlapping source
sections/exact duplicates must be unioned by the caller. The quality
evidence is only observed 4-fps screening, not dense per-frame cleanliness
or artistic merit. The receipt never deletes a source or changes the
ordinary later planner's access to uncertain material.

On the authored control, metadata title, official-channel and preview
evidence alone gave zero verified relevant seconds. A separately
annotated, actual action interval [1,6] produced exactly 5.0 local
eligible seconds rather than the raw 6.0; missing/padded/failed quality,
low quality, an unverified/out-of-bounds scene or invalid digest gave
zero. A deterministic confirmed-track annotation test on the same decoded
source counted [1.75,5.0] (3.25 s) strictly between consecutive matching
observations; probable, non-reference, unobserved, cross-cut, and sparse
model-positive identities did not count. Only an explicit person-name-only
request may use trusted identity as relevance. Even confirmed track
windows cannot count without the caller's independent name/entity binding
of the actual reference gallery; a recurring thumbnail co-star cluster
is insufficient. A new identity attempt clears previous provenance, and
the reference flag must be set after this actual check. Any nonhuman or
scene/action-specific brief requires independently verified source-local
relevance intervals; without an actual verifier the receipt abstains.
These controls do not establish native recognition of real people,
nonhuman semantic coverage, creative preference, or human-level editing.
No downloads, audio, generated music, new dependencies or external model
calls were involved.

### Reuse exact admitted source metadata across candidate renders

On 26d4d78, production candidate admission re-ran FFprobe for every
source on the second candidate even when its existing per-competition
memo reused all raw source analysis. A six-source control (real silent
three-second clips, controlled planner stop and numeric raw analyzer
fixture) executed six metadata subprocesses on the first candidate
and six more on the second, while raw analysis ran six times and
source-byte hashes ran twelve times in total.

Metadata reuse now shares only complete, successful admitted probes
inside the existing private bounded memo. The first probe precedes
the full source hash, so newly rejected, too-short or oversized media
do not incur that cost. For admitted sources, the probe is tied to
the same resolved path and unchanged stat signature before the fresh
source-byte fingerprint; the second candidate rehashes the complete
source once again before cache reuse. The key includes the actual
FFprobe executable's SHA-256, refreshed each candidate, its resolved
path/stat identity and the precise metadata command/parser schema.
Failed or incomplete probes and unverifiable tool configurations are
not shared. The memo copies metadata before candidate-specific
cut/box/audio fields are attached and releases all entries on job
completion.

The paired six-source controlled-planning run now executes six
metadata subprocesses total, retaining twelve complete source hashes
and six raw analyses. On one local control, the second planning
stage fell from about 280 ms to 1.2 ms; this is a measured isolated
admission-path result, not a whole-render or GPU speed estimate.
Two actual CPU-rendered three-second silent candidates with four
local generated visual sources retain all four source review rows,
the identical selected source windows and timeline, identical
90-frame decoded picture and silent audio hashes, and the same
source quality/advisory values. Only the explicit metadata/raw
reuse flags differ. The second render performs zero further source
metadata subprocesses; independent output-master checking is not
removed. All eight complete source fingerprints and four original
raw analyses remain.

Focused controls reject changed source bytes even with restored
modification time and a source changed during its first probe;
same source bytes with a new stat identity can be shared after a
fresh fingerprint. Changed FFprobe executable bytes/path invalidate
the entry. A failed parseable probe re-probes and then accepts its
successful replacement; ineligible/oversized inputs are never
fingerprinted just to cache metadata. Candidate mutations cannot
poison a later copy. No external footage, soundtrack or model was
acquired and no non-silent audio was generated. This verifies
metadata efficiency and preserved source/output evidence, not
identity/model accuracy or creative preference.


### Acquired footage: independently smooth local chapter in a mixed-cadence source

The global effective-frame-rate estimate previously applied one minimum
cadence factor to every quality bin, including genuinely smooth later
footage. A directly encoded 640×480, 30 fps, 12-second silent H.264
authored control has visually moving material throughout, with repeated
five-frame cadence for the first 9 s and distinct moving frames over
the last 3 s. Actual decoded 360-frame playback showed early duplicate
transition share 0.774468 and late 0.0, with clean blockiness approximately
1.006 and meaningful late motion. Global effective FPS 9.50495 and qclip
0.495 correctly flag the mixed source, but formerly every qbin inherited
0.495. The independently annotated clean late interval [9.25,10.5] had
zero verified usable seconds; the strict local window also carried a +1
quality deduction despite no duplicate frames there.

Only when the existing global check detects low cadence and the actual
short source is at most 20 s, the new bounded fixed-30fps playback decode
measures local motion. The expected full decoded playback sample count
must agree with the source duration (one-frame tolerance). Each recovered
quarter-second bin independently needs at least six actual differences
and enough distinct motion, supported by a full one-second neighbourhood
with at least 29 actual differences, at least 22 distinct frames/sec and
meaningful median motion using the existing repeat/motion thresholds.
There is no inferred recovery for quiet pictures, missing/truncated
decodes, partial edge support, or genuinely repeated frames. The whole
clip quality and reason stay unchanged; the existing resolution,
compression, detail and lighting factors still apply. Every unsupported
qbin is byte-identical to the original score, preserving actual choppiness.

On the exact authored compressed control the real early qbins remained
0.495, global qclip 0.495 and effective FPS 9.50495 unchanged. Observed
smooth late bins changed 0.495 → 0.79, strict penalty 1 → 0 and the
verified receipt counted exactly [9.25,10.5] = 1.25 seconds instead of
0; no original-source offset or additional raw duration was counted.
Actual truncated/quiet sample controls could not qualify; fake numeric
flags, low resolution, blocking, murky light and blur did not escape the
quality floor. This is measured local temporal quality, not semantic
verification or artistic preference. No remote media/model downloads,
audio, generated music, new dependencies or external inference used.


The cadence observation clock is fixed 30fps for the established
22-effective-FPS picture quality floor; it is **not** the configurable
output FPS or proof of 60fps native uniqueness. A follow-up actual edge
control found that the first implementation's centered one-second
neighbourhood needlessly lost support for the final two bins of this
same smooth chapter. It had real preceding one-second evidence, not
missing or unknown source pixels. Shift the same full one-second
neighbourhood within the true source duration when an edge would
truncate it. Do not extrapolate or pad actual differences, relax the
minimum-count/motion thresholds, or change any other quality gate.
On the exact same 360-frame silent control the final two qbins recover
0.495 → 0.79; independently annotated closing interval [10.5,12]
formerly counted [10.5,11.5] (1.0s), now exactly [10.5,12] (1.5s).
Earlier repeating bins remain byte-identical; actual truncated and
quiet decode controls still abstain. No source-clock extension or
creative/semantic superiority assertion.

### Confirmed library registration reuses exact admitted geometry

On 0ca06318, the primary admission cache eliminated second-candidate
FFprobes, but confirmed-source library registration still probed
each eligible source again. An actual local four-source silent
control with synthetic confirmation evidence (two new confirmed
clips, one already in the library and one B-roll clip) made four
admission probes plus two registration probes on the first candidate,
then two more registration probes on the second even though the
library-add mock skipped duplicate entries.

Registration now reads the already admitted complete geometry only
when the exact resolved source path and fresh candidate fingerprint's
stat signature remain unchanged. The real registration path now
makes four probes total across both trials, with eight complete
source hashes and four original raw analyses unchanged. Both trials
offer precisely the same two confirmed source entries, dimensions,
duration, confirmed seconds and quality values; library and B-roll
exclusions and the existing library-add decision/policy are unchanged.
The source review records which geometry was reused. An incomplete
or failed metadata observation or absent fingerprint still requires
an ordinary fresh probe. A source changed after identity confirmation
fails before library registration rather than copying stale
geometry/identity evidence. The control uses real silent video
files with mocked confirmation, not evidence of actual face/person
recognition. No footage download, model or soundtrack was accessed.

### Avoid retaining full soundtrack buffers and overlapping cache copies

On c454b7b the exact selected waveform reference was a NumPy slice,
holding the full decoded recording backing storage until the candidate
result was released. Candidate revisions already use the selected mixed
audio file and do not need that whole recording retained in the reference.
The private memo also allocated its isolated new entry before evicting
old entries to make room, temporarily holding both the full old LRU
budget and the new stored copy.

The selected reference now owns only its exact available sample range
(copying a view when necessary, not copying an already owning contiguous
array). Its SHA-256 is computed directly from the same contiguous bytes
without a separate tobytes allocation; source start, sample count,
selection metadata and each sample are unchanged, including short or
empty ranges. With two separate all-zero numeric 240-second stereo
float32 backing buffers and two six-second references, the exact old
function retained both backing arrays and increased local process RSS
by 177.98 MiB. The production correction retained only the 4,608,000
selected bytes, released both backing arrays, and increased RSS by
4.43 MiB: approximately 173.55 MiB less retained memory in that control.
The exact SHA-256 for each six-second reference was unchanged
(0d2039545940e7775d22c8d82079282c91be29af0203faa77e2bff78a67bed0f).

The memo now reserves the same LRU space before copying an admitted
value, dropping the evicted object reference immediately rather than
retaining it in a local variable. With a 96 MiB budget, two existing
40 MiB numeric arrays and a new 48 MiB array, independent local
process measurements put the previous peak RSS at 201.07 MiB and the
revised peak at 160.75 MiB. Both retain the same 88 MiB final cache,
same LRU keys (recent, new), identical raw return and isolated cache
copy; final RSS delta is the same 136.04 MiB. A failed copy returns
the actual new analysis uncached, leaves the reserved LRU space free,
and recomputes on the next request rather than retaining a partial
or old result. Existing quality, source hashing, model freshness
and candidate render paths are unchanged.

These are isolated RSS and object-retention controls on local Linux
processes with zero-valued numeric arrays, not a measurement of the
owner's Windows memory, music performance or total application/RAM
use. No non-silent audio, actual recording or external media was
generated or accessed. The two measured savings are separate cases,
not an assertion that both peaks coincide.

## Speech timestamp and decoded-PCM evidence (development)

The existing Faster-Whisper adapter accepted unchecked model-provided timing.
An independently encoded two-second all-zero WAV decoded to exactly 32,000
16-kHz mono samples. On that actual decoded source, a controlled model double
returned two valid words, a sentence/word from -4 to 99 seconds, and a word
with NaN start. The old adapter admitted all four words and both sentences:
these invalid times could contaminate speech-duration, story/caption and
music/voice timing calculations. This is a pipeline-contract regression
fixture, not actual recognition of speech in silence or a model-accuracy test.

The corrected adapter keeps independently valid timed words/sentences and
rejects nonfinite, reversed or materially outside-source time intervals.
It uses the minimum of declared positive finite duration and actual decoded
sample duration. A tiny <=25ms rounded terminal timestamp is clipped to the
observed end; the existing minimum caption duration never extends past it.
Invalid confidence becomes zero rather than invented assurance. A partial
result emits an explicit notice through the managed speech worker, is labeled
partial in source review and is not shared as complete cached speech evidence.
All-invalid intervals report speech unavailable rather than proving silence.
A real FFmpeg invalid-file decode also reports unavailable and never feeds
partial or missing PCM into the model. The nine targeted SpeechLocalModels
tests pass, including the actual silent decoded boundary, partial worker
notice, missing local model and explicit talk-mode refusal. This does not
prove actual speech recognition quality or GPU performance; use a separately
authorized spoken-dialogue holdout for those questions.

### Raw portrait quality analysis avoids duplicate full frame stacks

On b111012 the raw video quality analyzer retained up to 240 separate
float32 downsampled quality frames, stacked another complete copy,
then made another full list and stacked copy of Sobel/hypot edge
frames. The original source frames and all original sampling and
quality formulas are needed, but those repeated allocations are not.

Quality samples now go directly into one bounded growable stack at the
same positions, rate, dtype and resolution. The metadata duration is
only an allocation hint: if the decoder yields more actual frames,
grow to the existing 240-sample cap; if it yields fewer, only the filled
rows enter quality calculations. Release lighting samples after their
stack/geometry calculation and populate the identical Sobel edge stack
row by row. Free the original sampled stack and its final row view
before computing the same percentile in now-discarded edge storage.
No quality, subject or motion threshold is changed and no source frame
or quality sample is dropped.

An isolated local process executed the actual raw analyzer with 480
deterministic 360x640 synthetic visual frames at the original 4-fps
analysis grid (240 quality pictures). Exact previous vs new results for
**all** returned raw fields have the same canonical SHA-256
b47a3d27265ecb94a0485fb0cbe14cd0c9e4acd75c1e293b6e59abeed0399b94,
including 480 motion/quality observations, q_content 1.0, q_wm
0.9895833333333334 and the same picture box. Peak process RSS fell
from 497.44 MiB to 371.48 MiB (approximately 126 MiB lower), with
near-identical starting RSS (121.19 and 121.23 MiB); times were
1.762 and 1.631 seconds on that control. A separate exact-formula
test covers letterboxing, under/overestimated metadata duration,
fewer than six quality samples, and 482 actual frames with precisely
the same initial 240 quality-sample cap and all 482 raw observations.

A separate actual local silent portrait render pair uses the exact
previous and new raw analyzers with identical two sources, fixed
three-second picture plan and same render settings. Both source
review rows and selected timeline are identical, both decode 90
frames, and the complete decoded RGB byte SHA-256 is identical
(3bb0ea5db1c7671d01602412370c0ae6a0e70f17dcb65a552047c2d8f5ca4a41).
Decoded silent audio hash is also identical
(b1407a10b6eb268a871cd104a767f27d3895e5f06208b6c2a8aadef58932c8ec).
These tests used synthetic silent/visual inputs only; no model,
recording, external footage or non-silent audio was acquired.
Memory measurements describe the isolated local process, not the
owner's machine or universal editing quality.


### Acquired footage: exact direct dense visual overlap without discarding candidates

Two independently authored, silent visual control families each contained
distinct file SHA values and source IDs, 6 s/180 decoded 30fps frames per
source, one original and the same action re-encoded/resized and cropped.
The original development control had actual strict clean receipt [0,6]
for all variants, with minimum qbins .944/.8425/.8425. Exact SHA/ID-only
coverage incorrectly reported 12 s from two sources and reached the
12 s/2-source stop target for both duplicate pairs. A same-background,
same-object but genuinely different motion sequence and exact reverse
sequence also gave valid clean receipts, so broad perceptual similarity
or a static thumbnail was not a safe filter.

Frozen conservative dense thresholds were fixed from the development
proof: every compared sampled frame mean absolute color difference ≤3
and 99th-percentile max-channel difference ≤28; substantial changing
pixels need ≥90% localized symmetric motion support, normalized directed
motion delta error ≤0.35 and dynamic appearance error ≤10, with motion
distributed across the interval. A fixed horizontal crop requires unique
registration correlation ≥.985 and alternative margin ≥.025, and
abstains on significant movement outside the shared picture. Matching
intervals must be at least 2 s, use the same local sample clock and
qualified bounds, and bind exact acquired bytes before/after decode.
The nominal avg/r frame-rate metadata must be present, agree and be
≤30.5; default/unknown or higher rates abstain. The actual complete 30fps
sample clock is **not** a proof of all native frames or remote source PTS.
The original equal-clock gate did not attempt shifted intervals. Dynamic
crop, extreme crop, static/ambiguous motion and partial/unknown
observation are not promoted to duplicates. The narrower subsequently
measured full shorter-window containment is described below.

Development re-encode min motion support .986, normalized delta max .060,
dynamic error max1.60; fixed crop correlation .9993, unique margin .268,
outside motion0, support min .963, delta max .293, dynamic error max8.73.
Genuine different-action and reverse controls had support min0, delta
≈2, dynamic error 75/78, p99 diff154/152 vs duplicate≤23. All true
duplicate pairs matched, neither genuine temporal negative did.

On an independently held-out authored rotating object, different
background/trajectory/crop x314, all five actual local sources had
qualified [0,6], min qbin≥.79 and clean strict penalty0. Both original
direct re-encode/crop edges matched (re-encode support .990196, delta
.044024, dynamic error1.48; crop support .971963, delta .153371, dynamic
error5.29, unique crop margin .111); a **single changed frame** and a
separate moving event outside the matching crop produced *zero* edges.
A+B and A+crop now count 6s/1 source, not 12s/2; A+the genuine distinct
source counts 12s/2. All five receipts remain qualified and all five
candidates are kept, with 18s/3 independent source IDs after duplicate
window discount. A cache capacity of one still retains the actual
original anchor rather than caching/evicting it for reuploads; later
matching crops are individually proved against that same anchor. A
reupload's lexical source ID cannot displace it. An explicit actual
A-B/B-C edge chain without A-C preserves C: no indirect inference.
Stale bytes/windows, untrusted metadata group, missing rate/probe and
truncated samples do not qualify. Only direct exact local window edges
are counted, not whole files/genres.

The real adaptive gather with controlled provider search/transport and
author-supplied literal fixture relevance initially acquired two actual
silent same-action files. It retained both but did not stop at the old
false 12s/2 target; it acquired the genuinely distinct third file and
then reached the actual 12s/2 independent target, all three returned.
On the held-out five-source cost probe, actual observer time per packet
0.29–0.46s, total 2.21s including local metadata/digest binding; only
three independent packets retained 18.98 MiB pixel data (48 MiB retained
cap, additional bounded transient decode/work buffers). No pictures
persisted. This is concrete duplicate diversity and adaptive route
evidence, not real provider/media availability, semantic model accuracy
or human editing superiority. No remote media, protected music, audio,
model downloads or new dependency was used.

### Process-lifetime optical-flow coordinate retention (visual-only)

The original flow interpolators retained two dense float32 coordinate arrays
for every decoded source geometry in a global, unbounded dictionary. The
renderer derives decode dimensions from each input crop, not just the two
output formats. A single 3840×2160 pair occupies 63.28 MiB and remains live
between shots, candidate renders and jobs. Both interpolation methods now
cache at most 16 immutable pairs of broadcast row/column coordinates. For the
same 3840×2160 shape this is exactly 24,000 bytes. The coordinate arithmetic
against dense flow still yields the same dense float32 remap maps; each actual
optical-flow, occlusion consistency, image sampler, alpha and resolution is
unchanged. The reduced-resolution consistency calculation uses these same
axes rather than allocating another dense coordinate pair.

Measured two independent Linux CPU processes using NumPy 2.2.6, OpenCV 4.12.0,
1 OpenCV/OMP/BLAS thread and deterministic visual-only images. For each of
1280×720, 1920×1080, 1080×1920, 1600×900, 3840×2160 and 1440×1080, a seeded
low-resolution texture is bilinearly resized, given a colored rectangle and
translated (+3.2, −1.7 pixels) with a replicated border. Both production
interpolators compute actual DIS flow and remap at alpha .29 and .68, retaining
only the live application's caches between shapes. All 24 full RGB SHA-256
results are identical (same shapes and uint8 dtype); no scene-change fallback
was used. Python GC and Linux `malloc_trim(0)` separate live retention from
allocator reserve after each geometry; RSS was sampled from `/proc/self/status`,
and the process high-water mark was read from `getrusage`:

| Local control | Prior dense cache | Broadcast bounded cache |
|---|---:|---:|
| Exact live coordinate arrays across the measured dimensions | 124.80469 MiB | 0.09644 MiB |
| Initial RSS | 57.04 MiB | 57.04 MiB |
| Final retained RSS after collection/trim | 197.48 MiB | 72.54 MiB |
| Process peak RSS | 1217.38 MiB | 1085.46 MiB |
| Actual flow/remap/digest time (single run, same operations) | 3.664 s | 2.622 s |

Regression controls compare all actual flow intermediates and remapped output
pixels for both methods on three smaller aspect ratios and three interpolation
fractions; the full-size axes test also proves eviction, immutability and exact
float32 map arithmetic. This is measured process/cache behavior, not a claim of
Windows allocator behavior, model RAM, total PC RAM, or improved creative
quality. In particular, Ollama's 15-minute keepalive is deliberate model reuse,
managed Windows Whisper runs in an isolated child that exits, optional vision
and ONNX/MediaPipe models are lazily retained for reuse, and per-render RVM
recurrence resets per shot. YuNet is currently cached per input dimension;
actual model weights are not provisioned in this control, so no measured model
RAM savings or detector replacement is claimed. No protected media, actual
music, generated non-silent audio or optional model downloads were used.


### Acquired footage: unique contained shorter window on the actual local playback clock

A shorter separately encoded reupload can have different local start/end
times even when all its footage came from a longer qualified anchor.
Actual authored 6 s/180-frame anchor and two 4 s/120-frame separately
encoded trims (local source offsets 0.8 s and 1.6 s) each received a real
qualified whole-window receipt, with minimum qbins .944 and .8425,
respectively. Existing equal-window-only coverage incorrectly counted
14s / 3 source IDs and met the 12s / 2-source headroom target.

Only an entire new shorter same-aspect qualified window may be proved
inside an already retained longer qualified interval. All bounds must
be exact on the observed fixed-30fps local sample lattice. Five actual
endpoint/interior frames prune impossible integer offsets using the
identical strict appearance gate; >8 preliminary offsets abstain, otherwise
each candidate receives the full dense visual/motion comparison. Exactly
one full match is required. The source-bound direct edge records the
actual longer qualified interval, matched subinterval, shorter whole
interval, signed local sample offset, exact source SHA and sampled-picture
proof digest. The longer window cannot be suppressed by this directional
edge. This has no inferred remote original PTS, no per-frame warp or
timing search across unsupported geometry, no partial overlap discount
and no transitive duplicate collapse.

Actual decoded controls found exactly one offset for each trim: 24 and
48 local playback frames, matched anchor [0.8,4.8] and [1.6,5.6] against
short [0,4], respectively. Full 120-sample motion support min 1.000 and
.990654; normalized directed delta max .038186 and .039582, observed
dynamic appearance error max1.44 and1.25. Existing false 14s/3 sufficient
coverage becomes6s/1 insufficient, **entire** longer anchor retained and
all three qualified candidate clips unchanged. Direct observation cost
approximately .30–.32s per actual 4s trim on the cloud control.

The same actual authored object with different path had no eligible
offset; a one-frame-only genuine changed action and deliberate visible
occlusion both passed sparse preliminary offset24 but failed the dense
verification. Repeating an actual qualifying 2s sequence twice in a 4s
anchor yielded two valid full offsets0/60 and therefore explicitly
abstained, rather than choosing an arbitrary timestamp. A forged offset,
out-of-bounds matched subinterval or absent longer anchor cannot suppress
the shorter. Actual equal-clock crop/re-encode and adaptive gather
controls remain unchanged. No external media/retrieval, audio/music
generation, new model/dependency, remote PTS assertion or human
preference claim.

### Terminal shot-reader buffer release (visual-only landscape)

The active streaming reader still preserves its 24-frame recent history, full
resolution, source-time sampling, shutter blend, interpolation and optional
RIFE output. When the shot ends, however, the former `close()` closed only the
FFmpeg decoder. `_render_once` retains its reader variable while drawing a
subsequent text card and waiting for the final encoder, so all recent frames,
flow fields, optional dense in-betweens and fallback image stayed live despite
being unusable. Terminal close now releases these pixel buffers even if
closing the decoder raises, is idempotent, preserves scalar source timing
receipts, and rejects accidental post-close frame retrieval. No active buffer
is reduced and no model is unloaded between clips.

Two independent Linux CPU processes decoded the same local, audio-free
FFmpeg `testsrc2` landscape control at 2688×1512, the representative decoded
size for a 4K native source cropped into a 1080p landscape render. Each reader
retrieved 36 native frames at 30 fps followed by a real fractional DIS sample
(35.45/30 seconds). All 37 decoded BGR images and exact source clocks match;
concatenated BGR SHA-256:
`aeaebc7637db7b129093df022cb62285ce7ca2c95c254d0245f330cd1b5e05a1`.
The same 24 recent decoded frames and two dense flow fields exist immediately
before close. The closed reader object is deliberately kept alive across the
measurement, matching its render/card/finalization lifetime. After Python GC
and Linux allocator trim, the process RSS and exact live array size are:

| Local control | Prior terminal close | Release terminal buffers |
|---|---:|---:|
| Initial RSS | 55.95 MiB | 55.98 MiB |
| RSS before close | 419.55 MiB | 419.64 MiB |
| Exact live reader arrays before close | 352.71 MiB | 352.71 MiB |
| RSS after close with reader still alive | 407.88 MiB | 66.86 MiB |
| Exact live reader arrays after close | 352.71 MiB | 0 MiB |
| Process peak RSS | 491.78 MiB | 491.66 MiB |

Actual landscape render regression independently decodes a 48-frame 192×108
output with a 36-frame source shot followed by a 12-frame card, comparing the
former decoder-only close with the production terminal close. Every decoded BGR
byte and all 36 actual source-time observations match, and the previous 24-frame
reader buffer is now empty while the card is drawn. Weak-reference controls also
prove that optional dense interpolation and flow arrays are retired, even on a
decoder-close exception. The large-control peak is intentionally unchanged:
useful active work still has full resources. This verifies redundant retention
only, not Windows system RAM or human creative preference. No actual or generated
non-silent audio, external media, optional model downloads, or owner PC access.

### Early anticipation must preserve supported accents and phrases (numeric + silent visual controls)

The alternate montage treatment previously deleted the cut immediately before
its highest early scheduler weight. This could delete another observed strong
hit, an existing phrase/section boundary, or simply delete a cut from an
unsupported regular grid. The subsequent contrast pass could not restore a
boundary already removed. The early pickup now uses the same independent
source-clock / output-frame / known-RMS evidence used for final-render accent
validation. It needs a measured kick/snare or independently measured excerpt
attack for its payoff; a prior strong measured attack or exact source-matched
beat, phrase/section/drop edge, protected intro or build cannot be discarded.
A quieter legitimate pickup is still possible. The pickup does not move any
cut timestamp, change the selected recording or change the locked excerpt.
Template, retained dialogue and intentional flicker timings are not modified
by this pickup. No scheduling-derived strength or inferred structural label
creates a measured payoff.

An eight-second numeric analyzer control uses exact source offset 10.125 s and
measured percussion strengths .85 at edit time 2.0 s and 1.0 at 2.5 s, with
an existing phrase/section start at 2.0. The actual montage cut generator
contains both. The previous optional pickup deletes 2.0, losing one of two
supported accents. The revised production path retains both and instead
holds through the weaker 1.0 s cut into the first measured accent. With only
the 2.5 s measured payoff, the existing legitimate pickup through 1.5 s is
unchanged. With only a scheduled grid, a wrong source-time event, an event
several output frames away, an unsupported hi-hat/weak event, or a known silent
source bin, the optional pickup abstains. Existing phrase/section boundaries
and strong exact source-matched prior beats are independently protected.

Full silent visual control: three locally constructed 12-second 192×108
landscape source files, actual raw analysis, ordinary montage planner and
FFmpeg frame writer (audio mux disabled for this visual-only test; no soundtrack
samples). At 30 fps the old writer's first joins are 0, 15, 30, 75; revised joins
are 0, 15, 60, 75. Both encode exactly 240 frames and all other join frames match.
The real measured phrase/attack cut frame 60 is now present along with frame 75;
actual source reader observations exist for all frames. Source offset 10.125 s,
locked state and 8-second output clock remain unchanged. Actual visual BGR byte
hashes differ intentionally because the shot boundaries differ (prior
`53b3e77c73996c613d355361422d2cf95895a91a47356956f7f0abd13e64faba`, revised
`d1422037684c8dd8ddf4fd92384c686a6262e9abc62fda6703c1ce759a7d7759`).
These are timing/visual writer controls, not audible music, actual genre
matching, human preference or a guarantee of elite creative quality. A true
listening and matched-human acceptance run needs independently authorized
recordings and actual human viewers; no external protected music, user PC,
recordings or generated non-silent audio was used here.


### Creative craft: preserve the observed reveal through a safe linear source-cut repair

A technically clean replacement is not necessarily a good edit. On three
authored silent 640×360/30fps sources the actual grounded director sheet
contains distinct red opening, gold reveal and blue resolving pictures.
Deterministic, independently checked visual control selections (not a real
model or preference score) select source1 at 2.625s for the gold payoff.
Actual dense source decoding finds a cut at 2.100s. The original clean
nominal card [2.125,3.125] is eligible, but the existing action-fast
treatment expands its linear source span to 1.3s, centered
[1.975,3.275]. This crosses the source cut. The generic hard source-cut
repair ranked other moments and considered the invalid old window
occupied, moving the payoff to source0 at 2.60s: another red shot.
A nearby actual [2.100,3.400] clean same-source window with quality
penalty0 still contained the physically observed gold event and supported
measured local visual impulse; no replacement was needed.

The narrowly grounded first opportunity now seeks the *nearest* clean
same-scene window of the existing linear duration/speed/span on the
existing source, bounded by actual cut/identity/quality and occupied
non-overlap constraints. Only already retained exact story/visual
impulse times qualify; a generic score cannot substitute different
content. The invalid current window cannot obstruct its own repair.
No timeline slots, speed, duration, audio, deliberate chronology or
other shots change. Unsupported nonlinear/time-effect clocks
(ramp/pulse/rewind/stutter/loop/ref-still), missing/ambiguous support and
impossible safe windows do not authorize a nominal-span shift or unsafe
retention. The existing hard-safe fallback remains honest about lost
creative evidence when no feasible anchored repair exists.

Actual matched neutral 90-frame/3-second silent landscape renders
demonstrate the meaningful difference independently of technical
self-scores. Old generic repair retained 2/3 actual reader-observed
anchors and had **zero** gold payoff pixels (red share .0781) even
though decoded technical QC reported no defects. New clean anchored
repair retains all3, with gold payoff pixel share .049283, and the same
no-defect QC. The selected source reader sampled 2.633333s for
target2.625 (error .008333s); independently matched decoded source
frame79/expected79 (normalized image similarity .970244).
The actual independently measured source-local visual impulse at
2.458333s also remains displayed; matched independent decoded source
frame74/expected74. Output cut clocks and unchanged other shot fields
agree, source cut and quality constraints pass in the actual repaired
span. This is measured retention of real supporting visual content,
not an assertion that the rendering is aesthetically better than humans.

Two actual failure controls ensure the hard gate wins. A second real
cut at3.300 leaves only the 1.2s gold scene: no legal 1.3s anchored
window. The original hard-safe alternative is used, all windows clean,
actual output has no gold reveal and correctly reports 2/3 retained.
An independent synthetic identity-marker stamp is visibly present only
in actual 4fps bins9,10,11: nominal card identity share .60 qualifies,
but no expanded window can achieve .60 (the proposed same-scene span
has .50). The anchored repair abstains, alternative confirmed footage
passes the identity gate and actual rendered story again honestly
reports 2/3. Both actual fallback renders remain technically clean.
No real face recognition, music/model generation, external media,
new dependency, or human preference comparison was performed.

### Score exact legal context-window starts before selection (numeric evidence)

The automatic and explicitly named **best-part** selectors already normalize
candidate starts onto legal source sample coordinates. The former additional
fuzzy deduplication nevertheless kept the earliest candidate within 100 ms,
*before* assessing that candidate's song/context evidence. Thus an exact
nearby phrase or lyric boundary could never win, even if measured vocal
continuity clearly favors it. Retain all distinct legal source sample starts
through ordinary section ranking and subsequent fitting. The exact sample
set still collapses identical offsets and excludes out-of-range intervals;
no new musical metric, extra recording access, fabricated beat/chorus,
change to a selected start or relocation of a named timestamp is involved.

Numeric control of one 12-second fixture recording, four-second requested
window: original downbeat 6.000 s, independently supplied phrase/context
line 6.090 s, equal measured energy 0.65 throughout. The prior candidate
enumeration retained only 6.000 s and 0, even though its existing scorer marked
6.000 as `starts mid-vocal`. The same existing scorer, when allowed to
consider 6.090, yields:

| Legal candidate | Existing vocal-continuity feature around the start | Existing section fit |
|---|---:|---:|
| 6.000 s | 0.90 (mid-vocal penalty) | 1.53 |
| 6.090 s | 0.45 (no mid-vocal penalty) | 1.88 |

Revised production `song_sections` / `track_fit` and automatic `picker.audition`
select 6.090 s (exact source sample 292320 at 48 kHz) from the same fixture
recording. The opposite vocal-continuity control still selects the original
6.000 downbeat, so this is not a later-start preference. The actual ranked
window application rebuilds relative beats, strengths and phrase at 0.000 and
keeps the fixed interval through subsequent lead adjustments. Named `best`
selects that same evidence-backed candidate; explicitly requested start 0.000,
time 6.000 and fractional time 6.015 remain unchanged, as does a locked
replay. Existing tail snapping and full-duration legal sample controls pass.
No waveform or recording was generated, decoded, retrieved or listened to;
these are numerical analyzer-feature controls, not audible improvement or
human preference evidence.


### Grounded neighbour merge: actual source event preservation

A safety fallback may need to merge an unanchored slot that has no confirmed
replacement into its preceding or following shot. The previous fallback can
jump to a completely different scene of that neighbour merely because the
longer window fits there, discarding an already grounded story event. The
new initial opportunity selects a feasible enlarged window in the **same
observed continuous source shot**, preserving every already-retained anchor
and measured impulse in the linear source span. It refuses overlapping
source windows, uncertain cut boundaries, poor quality, unconfirmed identity,
nonlinear or beat/hit-timed slots and a filler with its own story target; the
existing safe fallback remains available when retention is impossible. It never
changes merge duration, speed, output clock or other slots to manufacture a
story success. The rendered reader/visibility and story-order gates still
apply independently.

`tests/test_grounded_neighbor_merge.py` independently authors silent motion
sources with a visible synthetic subject marker, a red opening scene, gold
payoff, blue resolution and a different green scene, plus wrong-identity
filler. The actual deterministic three-beat card selection is a controlled
fixture, not a model-quality or real-person identity claim. Actual decoded cut
observations and independent stamp annotations constrain every source window.
Both masters use the actual renderer, all-zero audio, and exactly 75 frames
at 30 fps (2.5 seconds). Only the new preservation opportunity is toggled:

| Actual rendered measure | Former generic merge | Retained neighbour merge |
|---|---:|---:|
| Opening source interval (s) | 3.05–3.95 | 0.06–0.96 |
| Confirmed replacement / merge count | 0 / 1 | 0 / 1 |
| Retained directed story moments | 2/3 | 3/3 |
| Visible red opening pixel fraction over merged slot | 0.0000185 | 0.0732793 |
| Unintended green event pixel fraction | 0.0743503 | 0 |
| Decoded QC notes | 0 | 0 |

The retained opening target is 0.625 source seconds. Actual reader/display
receipt reports 0.620 s at output frame 28 (5 ms error); independent decoded
image matching finds source frame 19 with correlation 0.9136 versus 0.7306
for the next-best frame. Unchanged payoff and resolution have identical
source and output frame receipts. Two locally impossible actual controls shorten the
first continuous scene to 0.8 seconds (required merged span 0.9), or confirm
synthetic subject identity only in two of four local sample bins. Neither
can authorize a merge into the original preceding event. The previous
preceding-first fallback used the confirmed clean late scene, with two
retained story moments, no red opening falsely claimed, and no decoded QC
notes; the subsequent paired audit below tests the other existing direction. Additional controls
abstain for ungrounded/timed/occupied windows and anchored fillers. This is
specific objective preservation evidence, not proof of model taste or human
preference. No external media or non-silent generated/protected audio used.


### Grounded neighbour merge: bounded alternate untimed cut

The locally impossible cases above exposed a remaining real choice: the
following neighbour can have a complete safe enlarged window that preserves
its own event while leaving the preceding original event intact. For an
unanchored filler with no safe standalone replacement, reconsider the previous
merge direction only when **both original adjacent events are grounded and
already safe**, their three slots form a contiguous linear untimed span, the
preceding direction would actually select a generic safe window that loses an
existing anchor, and the following direction has an independently eligible
same-shot complete enlarged window containing its own anchor. The same normal
merge path and complete-window identity/cut/occupancy checks perform the
merge. Adjacent protected timing (beats, phrase/drop, measured visual impulse,
nonlinear time-map, title/caption or boundary effects) makes this alternate
choice abstain. No new cuts, arbitrary preference score or forced unsafe merge.
The local *untimed* cut may move; the total output writer clock remains fixed.

Actual decoded paired video-only source fixture results from
`tests/test_grounded_neighbor_merge.py` (both outcomes 75 frames/2.5 seconds,
all-zero audio, no QC notes, actual original/merged windows cut-clean and
confirmed identity 1.0, window penalty 0.0 in the retained alternatives):

| Actual rendered measure | Former preceding-first | Safe following direction |
|---|---:|---:|
| Story moments retained (short/identity control) | 2/3 both | 3/3 both |
| First cut, untimed (s) | 1.5 | 0.5 |
| Red opening first 15 frames, short | 0.0000046 | 0.0735231 |
| Red opening first 15 frames, thin identity | 0.0000093 | 0.0737454 |
| Gold payoff middle 45 frames, short | 0.0241806 | 0.0725008 |
| Gold payoff middle 45 frames, thin identity | 0.0241890 | 0.0725282 |

The payoff retains the same actual source sample 0.620 s (0.625 s target,
5 ms error) and its untimed output frame moves from 51 to 46. The recovered
red opening is actually shown from source sample 0.620 s at output frame 11
(short) or 6 (thin identity). Resolution is unchanged at output frame 66
with the same source clock and displayed receipt. This is a genuine
visible tradeoff, not a claim that the anchor's old absolute output frame
was preserved. The control with *both* adjacent original scenes too short
(0.8 s each for a required 0.9 s span) has no eligible alternate; it retains
the unchanged confirmed/clean previous generic fallback, 2/3 demonstrated
story moments and no artificial red opening. Protected impulse, beat, drop,
boundary effect, timing discontinuity and unsupported anchor controls abstain.
All tests use procedural silent visuals and a controlled valid director reply,
not model inference or human preference evidence. No external media or
non-silent/protected music generated or downloaded.


## Reference-use flow: keep the measured visual brief separate from discovery

Exact historical baseline `9190f08d7b27ac806c1f15548f5f76baef436262`, tree
`bb385dc3db1cccd5702a91ec5e1b6ef9bafe6e48`, frozen 68-source seed unchanged.
The paired protocol and acceptable source indices (4 calibration and 20
fresh held-out cases) were committed to local bytes before either run or
runtime changes; archived `evaluation/reference_use_holdout.json` (exact bytes
embedded in `tests/test_references.py` for package compatibility) SHA256
`592cc4f4a36f2fae0dd97ed1bf13b5a009f6e6054edbff943255e2ac50d2c209`.
Synthetic unrelated song labels and speculative discovery queries are text
inputs only. All network/model/media reads are forbidden or mocked. The
actual SQLite retrieval, measured aggregate, reference style, make_style,
choose_edit_style, bounded preset pacing, title/story/effect prompt builders
and candidate evidence are evaluated. Mock model answers abstain; these are
routing/creative-input controls, not rendered preference comparisons.

The historical direct candidate ranking incorrectly included soundtrack and
speculative search terms before scene admission. E.g. unrelated gym/source
terms displaced lowrider (49) from first rank; travel suppressed the real
football practice source (66); wildlife instead of visible drumming (63);
Kendrick Lamar incorrectly received a fantasy-game prior (64). This happened
even though discovery-only metadata itself was never a measured profile.
Also unrelated cross-style `general_profiles` were supplied with numeric
fields to automatic story/effect/candidate prompts, and broad discovery titles
to the title model. Simply labeling these advisory was insufficient to keep
unrelated evidence out of these actual model inputs.

Narrow correction: the direct measured candidate query and scene gate use
only topic + requested visual query. Discovery keeps its separate broader
lookup; the reference audit still displays labeled cross-style and withheld
scene context. Existing measured-only mode and positive direct-brief match are
required at automatic prompt projection. No unrelated or scoped-only source
or discovery title may appear as an applicable measured technique. The direct
numeric pace/palette route and explicit preset/pace user choices are unchanged;
no new semantic thresholds, model, prior strength or identity claim. General
cross-genre craft analogies are not inherently bad; they remain available for
explicit review, not an automatic quantitative/style target. Independently
validated scene-applicable advisory utility could be added separately.

| Frozen result | Baseline clean → perturbed | Correction clean → perturbed |
|---|---:|---:|
| Relevant first (13 positive) | 13 → 5 | 13 → 13 |
| Relevant top3 (13 positive) | 13 → 10 | 13 → 13 |
| Direct false admits (7 absent) | 0 → 3 | 0 → 0 |
| Unmatched direct votes (all cases) | 2 → 17 | 2 → 2 |
| Non-direct rows in story/effect/critic prompts | 182 → 171 | 0 → 0 |
| Non-direct reference titles in title prompts | 75 → 149 | 0 → 0 |

In the 20 held-out pairs, baseline same direct vote list 5/20, same aggregate
5/20, same make_style fields 10/20, same selected preset 17/20 and same
bounded preset pace 18/20. Correction **20/20 for all**, and 20/20 for all four
reference prompt-data routes. Calibration direct invariance 1/4 → 4/4. The
clean direct vote lists were identical before and after the correction.
Two residual direct lexical animation votes remain unmatched by the declared
acceptable labels on the clean and corrected animal-nightclub case; no ranking
tuning or claim of perfect semantic retrieval. No new corpus count.

Case-by-case direct measured reference indices (exact frozen seed order):

| Held-out case | Baseline clean | Baseline perturbed | Corrected clean & perturbed |
|---|---|---|---|
| classic-street-car | [49] | [50, 49] | [49] |
| car-specific-drift | [] | [] | [] |
| exact-new-car-model | [] | [49] | [] |
| gridiron-rehearsal | [66] | [] | [66] |
| soccer-penalty | [] | [] | [] |
| basketball-fans | [67] | [67] | [67] |
| basketball-slam-dunk | [] | [] | [] |
| board-motion | [55] | [0, 55] | [55] |
| resistance-demo | [50] | [50, 48] | [50] |
| clothing-presentation | [52] | [20, 52] | [52] |
| geometric-motion | [25] | [25, 21] | [25] |
| apple-process | [58] | [60, 58] | [58] |
| visible-drum-performance | [63] | [19] | [63] |
| animal-nightclub-animation | [59, 33, 65] | [16] | [59, 33, 65] |
| mobile-game-promo | [60] | [60, 2] | [60] |
| cycling-adventure | [24, 17] | [67, 17, 24] | [24, 17] |
| country-river-sheep | [4] | [4, 59, 9, 65] | [4] |
| new-artist-name | [] | [64] | [] |
| rap-scene-missing | [] | [] | [] |
| unseen-underwater-scene | [] | [37, 11] | [] |

Raw JSON receipt SHA256 (generated by the evaluator; full receipts can be
regenerated from exact revision using the script and frozen cases):
* Baseline `71a7757c312ea39c49fef29cd767c11cb97c17180644c2a4ecb3783df3d3b6fb`.
* Proposed `06e9aeccf8fae7a72801dd0157adaf61b3e720f11d55de6f80c522776204ff90`.

Reproduction: the standalone evaluator and frozen label file remain preserved
on exact review commit `7d6d1f4079376f07b754dc08c26d8deb4b1ac0aa`. Copy those
files to a separate historical checkout to rerun baseline with
`PYTHONPATH=. python evaluation/reference_use_flow.py --out /tmp/reference-use.json`.
For this compatible packaged version, `tests/test_references.py` embeds the
identical label bytes and the same evaluator with only the source-reader/name
adapted: `python -m unittest discover -s tests -p test_references.py` exercises
all 24 frozen controls, or import `evaluate_reference_use_flow` from that test
module to obtain the complete receipt. No new release file is required.
The existing actual authorized silent planning control also verifies different
valid nature vs luxury cadence priors reach the timeline, and explicit preset/
pace suppress automatic cadence. Model perceptual acceptance and expert human
preference are still unproven, as is a broad corpus across missing genres.

### Retry an unsupported automatic soundtrack, not an explicit or verified choice

Competition previously locked the first completed candidate's `_music_path`
whenever an excerpt receipt existed, even if fresh decoding proved that the
required soundtrack was silent or unverified. A second creative treatment
therefore replayed the same unsupported automatic source. A bounded candidate
may now re-audition **only** after a measured degraded, required, unverified
automatic local-library result. It must recheck the selected file's exact
fingerprint against the authorized library, its excerpt selection ID and
owned decoded source-reference digest. Each failed exact recording hash is
excluded in the next normal authorized-library audition (including same-byte
aliases); it cannot occupy another distinct-recording slot. The existing
bounded scan, candidate and adaptive continuation policies stay unchanged.
There is no new external acquisition, synthesized fallback or substitution
outside that authorized catalog. Explicit named/uploaded song, timestamp or
start, clip music, reference template, source-only sound and existing internal
locks keep their exact previous path. A verified correspondence that is too
quiet remains locked as a mix problem, not a reason to change the recording.
Unknown decoder state, conflicting IDs/receipts, and a path outside the library
cannot authorize a retry.

Actual decoded control uses two distinct generated all-zero stereo WAV files
and an identical-byte alias, plus a locally constructed 90-frame visual master
with all-zero AAC. The first audition is provisionally favored by *mocked
numeric analyzer metadata only*. The old competition invokes `first.wav`
twice at the original 0.000-second lock. Both actually decoded trial results
are silent, with soundtrack verification false (all seven distributed
correlation values exactly zero). The revised actual production automatic
picker path skips the failed recording fingerprint and its alias, tries the
other authorized file with no old offset lock, and independently decodes the
new output. Since that control is also silent, both candidates remain degraded
and there is no fabricated successful result or visual-preference comparison.
With no distinct alternative, the no-music trial is also degraded for the
required soundtrack, and further configured candidates retain the failed
fingerprint exclusion rather than accidentally replaying it.

A separate clearly **mocked numerical verification** control demonstrates the
ranking and replay path: a distinct supported alternative can win the required
soundtrack gate, and the next ordinary candidate must retain its exact
recording, 0.125-second start (source sample 6000), 144000 selected samples and
90-frame/30 fps clock. A stale checkpoint for the failed identity rerenders;
repeated failed bytes, spoofed IDs or source receipts are rejected before
comparison. Actual verified-but-quiet and explicit-lock scenarios keep the
original recording. Comparisons across a retry's different recordings use the
technical/actual-audio gate only, not matched creative-preference votes. The
positive simulated metrics are a software-control assertion, **not an audible
recording or model/human quality measurement**. Real authorized soundtrack
listening and matched-human acceptance remain separate requirements.
No protected media, generated non-silent audio or owner PC access was used.


## Rapid visual event rate is not verified effect identity or interior beat evidence

Two independently frozen silent-control audits, no music, audio array,
protected media, external models or network. First uses the exact production
10Hz histogram feature and authored 60fps picture-only sources. Calibration
and separate held-out semantically distinct controls use known native frame
schedules; all 12 decoded files verified exactly one video stream, zero audio
and removed after measurement. Frozen source/control bytes SHA256
`5fc2db0c177abeab4bdd32215ba9812be7586d7735d9362c971a8f81a8c00c08`
embedded verbatim in `tests/test_transition_direction.py`.

| Actual control | Observed histogram event rate/s | Legacy pressure `clip(rate/2,.1,.9)` |
|---|---:|---:|
| cal-full-flash | 0.333333 | 0.166667 |
| cal-hard-insert | 0.333333 | 0.166667 |
| cal-occluder | 0.333333 | 0.166667 |
| cal-hold | 0.000000 | 0.100000 |
| other-full-flash | 0.500000 | 0.250000 |
| other-hard-insert | 0.500000 | 0.250000 |
| other-occluder | 0.500000 | 0.250000 |
| long-normal-insert | 0.000000 | 0.100000 |
| single-native-frame-aligned | 0.000000 | 0.100000 |
| single-native-frame-shifted | 0.333333 | 0.166667 |
| local-subject-flash | 0.000000 | 0.100000 |
| different-continuous-hold | 0.000000 | 0.100000 |

The deliberate flash, hard cutaway, and continuous occluder share *identical*
candidate boundaries/rates in both sets. One-native-frame flashes at
60/180 entirely missed; the same flashes shifted by two native frames yielded
0.33333/s on this decoder's sampling phase. Localized subject flash missed.
No authored effect identity, flash absence, or percussive synchronization can
be inferred from that heuristic. 60 of actual 68 measured visually licensed
references have zero such measured events in their sampled scope, 8 positive,
max 0.37037/s; the legacy rate maps to .1–.185185. Do not equate 0 with absence
throughout a source, or .185185 with fraction of beats that deserve an effect.
The numeric mapping is retained solely as a low-rate restraint heuristic
rather than abruptly removing it and changing .1 to generic .55. No change to
seed, permission, style selection, prior strength or explicit user intent.

The second independent actual planner test uses exact durable source
`8c6f56a811ab0d96629fac811b42407a49cf899b` before this patch, three decoded
authored silent visual clips, identical fixed shot boundaries, ten frozen
synthetic *numeric* event metadata conditions (not actual audio or rendered
sound), real source analysis and ordinary plan_montage. Frozen exact controls
SHA256 `c9c1278fb68036d3833feaa5e50e7436feac07ade37b536dc70d8d24f34eec8c`,
also embedded verbatim. Source times, cut durations, joins, roles and energy
were identical across every baseline/candidate pair. Per-case selected
interior effect time in seconds / independent event strength:

| Case | Baseline | Narrow gate |
|---|---|---|
| join-only-max-real68 | 1.80 look / 0.02 | none |
| later-supported-max-real68 | 1.80 look / 0.02 | 2.16 look / 0.95 |
| first-supported-max-real68 | 1.80 look / 0.75 | 1.80 look / 0.75 |
| no-interior-higher-visual-control | 1.80 look / 0.02 | none |
| later-supported-higher-visual-control | 1.80 look / 0.02 | 2.16 look / 0.95 |
| later-stronger-than-first | 1.80 look / 0.75 | 2.16 look / 0.95 |
| weak-joins-no-admit | none | none |
| explicit-flicker-retain | 1.80 look / 0.02 | 1.80 look / 0.02 |
| quiet-metadata-abstain | none | none |
| low-prior-no-new-hit | none | none |

The baseline treated strong join strength as sufficient for a weak interior
beat and selected earliest available grid entries even if later genuinely
supported. The narrow candidate keeps the existing count/intensity budget and
strong join requirement, but only allows an automatic non-flicker interior
decoration on a separately supported frame (same existing >=.55 floor and
source-clock matcher as joins), favoring stronger then earlier. Explicit
flicker is untouched, low propensity still cannot invent another decoration,
weak and quiet joins abstain, all 10 actual counts never increased. This does
not change intentional drop/intro effects, existing user exclusion controls,
style selection, actual audio/recording selection, or any other shot/effect.

Exact actual raw receipt SHA256s (reproducible from embedded controls/helper
functions in existing transition tests; encoder digests can be platform
specific, no raw source media retained):
* histogram_hits_results: `c67f4a7fca013a1d93c674061d9c3359c21bba4cc61db26bef2de49fcd160122`.
* interior_baseline: `54deb6f270e9d16fa5160eb795e30b43a7063a23bd89263cbe6a72b9bc76c72e`.
* interior_proposed: `fe2303a541c3a380dfa267330aa747a670935a111524669de56e34ba45f55262`.

No perceptual or audible preference or human-level editor result is inferred
from these synthetic numeric timing fixtures. Model/content truth and final
visual effect quality remain distinct production gates.

## Explicit visual user domain: real car-night / rap-artist residuals

The exact corrected compact reference-use source `fc39a6d3d6420a2e832965e827cccfcdd73b652c`
still admitted a Bangkok night-market meal video alongside the actual lowrider
car example on “cinematic car night edit”; “Tupac rap artist edit” admitted
unrelated animated nightclub and fashion-contest references via the generic
artist term. The ordinary lexical and existing explicit action/scene guards
were insufficient for these real user briefs. No verified night-car specific
or Tupac/rap artist scene is present in the measured 68.

New actual user visual-brief guard only (not a change to historical lexical
research, scene-only evaluator, ranking or threshold). Explicit automotive
primary domain requires primary source title/tag automotive context **and**
actual sampled automotive content for curated/licensed evidence. Incidental
cars in a skateboard shot, generic noun/night words, discovery metadata, and
unobserved external title/tag labels cannot supply an applicable direct vote.
Explicit owner reference naming is an owner choice, not visual identity proof.
Clear mixed-sport/secondary car cues and style/audio analogy do not force car-
only coverage. A role explicitly requested as a rap artist subject, portrait,
tribute, etc. has no separate affirmed source-bound role evidence and abstains;
no particular name or identity shortcut, soundtrack/style/inspired-by cue
preserved. Existing action-specific drift/pit/dunk/rap performance sports gates
remain. Withheld rows are retained content-only in audit, not story/effect/
critic prompts or direct color/pace/effect votes. Lowrider provides broad car
context, not assertion of a nighttime drive or exact model. No new reference
or viral quality proof.

Frozen independent real68 cases before candidate evaluation (2 calibration
actual-user-brief failures +22 held-out cases), exact bytes SHA256
`5772d197e1e93642461fa751cda54a080011e8250939248c5ba48cb9f81d2e05`
embedded verbatim with the actual `parse_opts`/`find_inspiration`/style
benchmark helper in `tests/test_references.py`. No media/model/network. No
ranking or threshold tuning. The prior 24-case complete reference-use receipt
remains byte-identical SHA256 `06e9aeccf8fae7a72801dd0157adaf61b3e720f11d55de6f80c522776204ff90`.

| Frozen set | Relevant first / top3 (positives) | False accepts (absent) | Unmatched / explicitly blocked slots |
|---|---|---|---|
| calibration before | 1/1 / 1/1 | 1/1 | 3 / 3 |
| calibration after | 1/1 / 1/1 | 0/1 | 0 / 0 |
| holdout before | 12/13 / 13/13 | 4/9 | 18 / 3 |
| holdout after | 13/13 / 13/13 | 0/9 | 5 / 0 |

Case direct measured indices in the frozen seed:

| Case | Before | After |
|---|---|---|
| actual-car-night | [49, 21] | [49] |
| actual-tupac-role | [59, 52] | [] |
| night-car-presentation | [39, 49, 21] | [49] |
| lowrider-detail | [49] | [49] |
| classic-automobile | [49] | [49] |
| cars-urban | [49] | [49] |
| auto-with-rap-sound | [49] | [49] |
| auto-unavailable-pit-scene | [] | [] |
| named-artist-tribute | [] | [] |
| hiphop-portrait | [59, 52] | [] |
| rapper-biography | [17] | [] |
| emcee-montage | [61, 9, 15, 6] | [] |
| tribute-to-role | [61, 9, 15, 6] | [] |
| role-performance | [] | [] |
| style-inspired-fashion | [52] | [52] |
| sound-not-subject | [52] | [52] |
| gym-inspiration | [50, 51] | [50, 51] |
| skateboard-incidental-car | [55] | [55] |
| animated-style | [59, 65, 33, 46] | [59, 65, 33, 46] |
| football-practice | [66] | [66] |
| basketball-supporters | [67] | [67] |
| basketball-no-dunk | [] | [] |
| drift-no-scene | [] | [] |
| visual-other-no-car | [21, 9] | [21, 9] |

All 13 held-out positives retained (first improves 12→13), old exact 24
unchanged, generic style/audio and incidental-sport controls unchanged. The
five remaining unmatched slots persist in gym/animation/night-market style
contexts; no claim of perfect semantic retrieval. Same-genre car context alone
is not exact night-scene observation. The verified rap and elite/viral same-
brief source gaps remain. No generated or decoded music, no model verdict,
no artistic preference claim.

Exact actual baseline/proposed JSON receipt hashes (reproducible through the
embedded evaluator):
* user_domain_baseline: `3c551437fbc0ae2b3bdaf2e90fcd0ce893f5b5e9b2b7c7f7a3c5b5915a4340be`.
* user_domain_proposed: `cc5f897920ee147589fc21e4bf368ab62b0c2eaa25d058b2e15d3f37cec109d1`.


### Grounded neighbour: actual fractional-picture proof, not raw-still equivalence

The existing 75-frame silent authored neighbour-merge regression genuinely
retains its selected red source moment. Its independent single-native-still
correlation is nevertheless an inappropriate absolute pixel-equivalence
proxy for an explicitly interpolated 0.6× shot. Unchanged frozen e90f87a4
hosted offline run 51779946778 failed the old 0.90 singleton assertion
(0.831364989) despite real red recovery, correct nearby native locator,
clean QC and retained required story. Diagnostic-only hosted run
51781863549/job 160082924923 on Ubuntu24.04, FFmpeg 6.1.1, OpenCV4.12.0,
NumPy2.2.6 reproduced the unchanged legacy failure (0.838375807 versus
0.646159768 next-best; margin 0.192216). The prior local FFmpeg7.1.6 result
was 0.913632333 versus 0.730632901. Neither correctly equates an interpolated
image to one raw native still. Both actual diagnostic platforms used the
same independently full CFR-resampled reader-sized input pictures, unique
ordinals 18/19, flow weight 0.8, and identical actual returned raster SHA
`fb9b86ec5575a44c1560c40a3ed996301950b247f367416cf7e8c5f3ddb7953d`.
Their actual preencoder raster SHA was also identical:
`84fb0dc0859ee203c0fd9cf3ba84c490326f49f04b1251644c81a386d04f3977`.
Hosted output-to-exact-preencoder correlation 0.963076, local 0.993162;
actual red marker remained visible and wrong old green scene rejected.
The diagnostic never converted the legacy failing assertion into a release
pass. Resolution and grading/codec/interpolation raster differences are a
measurement issue here, not evidence that a different native moment was used.

This test-only correction retains the old singleton nearest ordinal and
>0.10 uniqueness check and logs its original absolute 0.90 pass/fail.
It requires **actual native PTS and direct passthrough full decoding (no FPS
filter)** independently, at the observed 448×252 reader geometry, and unique
exact hashes of both pictures consumed by the real optical-flow call,
with the independently weighted physical target time within half a native
frame interval. The actual returned interpolation, observed camera/LUT/film transform and
captured preencoder raster must agree exactly. Independently decode and
verify the final master's actual 75 CFR PTS and exact target displayed
frame bytes (same as the original frame-index decode), and require >0.90
correlation with the exact intended preencoder raster and >0.10 uniqueness
margin against its captured neighbouring writer rasters. The existing
red/green visible marker (both the merged region and the exact displayed
anchor frame versus the wrong-old frame), incorrect-scene negative,
2/3→3/3 actual story, source logical receipt, unchanged other anchors and clean hard QC remain.
No weaker threshold is substituted; exact native picture identity is not
claimed for a fractional blend.

Actual short local corrected target on exact frozen runtime (FFmpeg7.1.6):
source SHA `4988cd2653cd90759f829e24e5cbc9df8eee5c65e3324c38b67cdc777ba72c8d`,
actual independently indexed zero-origin 120 native CFR frames, bracket
ordinals 18/19 at actual 0.600000/0.633333333 s uniquely match the real
interpolator inputs:

- `54a7400494e76bf9618a840dd909d85f817aeb98b9a7ab93691b7e0fd2402264`
- `f88046af27c0ec66f7a87bc6e131093c80ac806483156c32123ee004f358107d`

Real 0.8 interpolation means independently weighted physical source time
0.626666667 s (1.667 ms error from target 0.625 s), distinct from the
logical displayed reader receipt 0.620 s. Writer frame 28 (actual PTS
28/30), output matched correlation 0.993162, next-neighbour 0.735975,
margin 0.257187; legacy singleton 0.913632 and margin 0.182999. The 1-test
actual local run completed in 6.350s, zero network attempts. Those measured
values also clear the final explicit writer uniqueness threshold (>0.10).
The new exact corrected hosted targeted gate remains required; no production
reader/render code has changed and no human-preference claim is made. All
sources are procedural video-only and audio all-zero; no external media,
model or generated non-silent/protected music.


### Exact c4 Telegram acceptance follow-up: automatic soundtrack outcome

Parent: `c4ecaef49afe8f97091bf7f98eb08398a86f66be` (hermetic
Telegram transport, actual native render/preview and restart-safe delivery).
The parent fixture deliberately used an empty authorized local music folder.
The ordinary automatic brief returned a degraded silent edit, correctly
required a soundtrack, and never fabricated a recording. The owner-visible
result did not report the actual empty eligible inventory or an actionable
next step. An explicit source-only brief correctly accepted its proven
intentional silence. Neither actual review measured human music preference.

This review carries the existing narrowly scoped automatic-route correction
from `3f3fb9b37882de35d4952be3b91452488f11eae3` into that exact parent.
The existing first relevance/exploration batch remains unchanged when valid;
if no eligible recording is found, the picker continues across the remaining
distinct authorized local fingerprints until a completed eligible batch,
actual indexed exhaustion, or explicit cancellation/deadline. An initial
file-probe or inventory limit is not evidence that the full catalog failed.
The candidate and persisted result retain an explicit search outcome. A
missing folder, empty eligible inventory, unreadable catalog, exhausted
recordings or failed/incomplete search report distinct reasons rather than
a generic silent soundtrack warning. In particular, an empty existing
configured folder reports `authorized soundtrack library has no eligible
local audio files; add authorized recordings or upload an authorized
recording`. Explicit source-only or automatic-music-off settings remain
separate and intended silence is never mistaken for a successful automatic
soundtrack. Optional public usage metadata research cannot prevent selection
of actually available authorized local recordings.

15 scoped pure metadata/numeric regression controls passed in 0.168 s,
including a 32-hypothesis catalog with twenty failed early auditions and a
valid later candidate, exact fingerprint alias/exclusion/ordinary-order
controls, empty/missing/exhausted/read-error status, cancellation/deadline,
optional metadata failure, original/off intent, required-default status
and its persistence. These controls are inside the existing test_picker.py
file so the 256 tracked-blob launcher package limit remains satisfied.
No media generation, recording decode, external music or private PC access
occurred in these focused tests. Whole-runtime and repeated exact Telegram
hermetic acceptance were still required for this new review; actual local
owner catalog and audible artistic quality remain unverified.
