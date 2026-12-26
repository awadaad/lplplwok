# Roadmap and exit criteria

1. **Private pilot.** Validate installation in clean Windows profiles, resolve and lock CUDA and ONNX dependencies, measure peak RAM, VRAM and disk use. Exercise cancellation, restarts and Telegram delivery with a rotated private bot. Reject unauthorized sources and record rights evidence per asset.
2. **Reliable execution.** Persist jobs, artifact hashes and restartable stages. Add model scheduling, unload and offload policies, device selection and disk budgets. Verify process-kill recovery and signed updates with rollback.
3. **Grounded direction.** Benchmark reasoning, VLM, ASR, retrieval and action models on unfamiliar licensed scenes. Add semantic search, identity confidence and cross-source duplicate rejection. Generate competing story arcs with structured tool calls and distinct footage choices.
4. **Timeline and sound.** Build a layered, nested timeline with rational presentation timestamps, Bézier tracks, masks, typography, colour management, optical flow, occlusion handling and depth. Evaluate stems, ambient beds, transient placement, automated ducking and true peak across playback devices.
5. **Independent critique.** Decode every candidate for audio and visual event alignment, subject and continuity errors. Compare repaired segments with originals and retain only validated improvements. Calibrate on held-out human judgements.
6. **Optional learning.** Run resource-bounded idle experiments, maintain negative results and versioned techniques. Test unfamiliar footage and protect a sealed benchmark. Promote only repeatable gains. Restore prior policies on regression.
7. **Distribution.** Audit dependencies, asset terms, isolation and privacy. Test multi-user installations and publish blind preference results with uncertainty by genre and hardware.

## Following 9.26

Validate whether critic choices agree with blinded independent listeners and viewers. Include deliberate blur and flash controls, angle continuity and scene-integrated typography. Use new licensed material for tuning and preserve existing sealed cases. Keep an unmodified master in every comparison.

## 9.27 managed updates

Validate first install and rollback on Windows 11 with CUDA, constrain and verify dependency wheels, test interrupted installations, and add independent release signing before wider distribution.

## 9.34 song timing and Telegram progress

Blind-test song windows by genre against human choices. Measure timestamp agreement on multiple masters. Verify a Windows Telegram session with a slow network, interruption and recovery.

## 9.37 background operation and model recovery

Validate native Windows UAC, console selection, signed-in model storage and Qwen failure recovery on the affected machine.

## 9.40 status window

Validate on Windows 11: QuickEdit selection, Pause, Ctrl+C and closing the window during an active edit and a version switch, standard-user reads of the elevated status file, reopening without UAC and title updates.

## v10 branch priorities after the first experiment

1. Replay diverse licensed clips with matched soundtracks and hold back unseen subjects.
   Check identity, key actions and which choices survive post-planning repair.
2. Validate local visual comparisons on Windows, including reversed candidate order,
   ambiguous requests, failed model calls and human preference disagreements.
3. Build a composition layer with source-frame anchors, masks and keyframed transforms.
   Compare each change against the same source, timing and audio.
4. Profile decoding, model changes, compositing and encoding on the RTX 3080 Ti with
   16 GB host RAM. Reuse shared analysis only when inputs and settings match.
   Keep one active job until process-global format and model state are isolated.

## Shared v10 task board

Integration branch: `v10-creative-engine`. No open item below is assigned.
Use a topic branch containing the task ID. Add a row to the work log with
task, owner, branch, base commit and next check when claiming shared work.

| ID | Scope | Primary files or functions | Acceptance evidence |
|---|---|---|---|
| C1 (integrated) | Keyframed layer transforms | New composition module and unit tests | Bézier endpoints, bounded zoom, subframe sampling and deterministic 9:16 render |
| C2 (integrated) | Decide when to pull back | studio/composition.py, editor_ai.py, evaluation/framing.py | Matched camera choices and decoded controls, including a rejected effect |
| V1 (integrated) | Measure tracking drift | evaluation/transit.py and evaluation/measure.py | Separate moving target with known center, compare decoded crop error and occlusion recovery |
| D1 (integrated) | Ground creative briefs | studio/momentum.py and tests/test_momentum.py | Handle negation, combined styles and ambiguous names while preserving song offsets |
| A1 (synthetic tested) | Music accents | studio/sections.py and focused tests | Distinguish percussive hits from sustained vocals on unseen permitted audio |
| Q1 (logic integrated) | Evaluate visual judge | studio/competition.py and tests/test_studio.py | Compare swapped candidate order, missing model and refusal cases with recorded decisions |
| P1 (harness integrated) | Measure local hardware | New offline profiling harness | Report stage time, peak RAM and VRAM, device and fallback reasons on Windows |
| I1 (integrated) | Wire C1 into renderer | editor_ai.py render and camera | After C1, conserve duration, avoid double transforms and compare identical source inputs |

Next, run the profiler on Windows, evaluate the detector against annotated
licensed songs and compare visual votes to independent blind ratings.
Keep Transit and Orbit as regression controls.

### Work log

- Experiment 1, integrated at `0bafb55`. Brief parsing, shot preferences, comparative
  review eligibility and deferred preview encoding. See BENCHMARKS.md.
- T1, timing and crop synchronization, integrated by Codex.
  Scope includes studio/timing.py, editor_ai.py rendering functions and replay tests.
- V1a, integrated by Codex from f397353. Reproduction instructions in
  evaluation/README.md. V1 still needs independent drift and occlusion tests.
  Coordinate changes to the tracker with C1 so camera layers preserve framing.
- C1 and I1, integrated by Codex from 66caf73. First bounded two-layer composition.
  See evaluation/README.md.
- C2 and the V1b cut-boundary fix, integrated by Codex from `46e2f12` on
  `v10/C2-reveal-review`. The control revealed that post-roll could redirect a
  whole shot. Shortening the analysis window also exposed a slow-motion tracking
  miss. Both cases now have regression tests. See BENCHMARKS.md and
  evaluation/README.md for the two controls and full replay. V1 remains open.
- V1, Codex on v10/V1-occlusion-tracking from 1873647. See evaluation/README.md
  and BENCHMARKS.md. Future tracking work should test crowded real footage,
  distractors with similar appearance and recovery across longer obstructions.
- D1, Codex on v10/D1-creative-briefs from 6ede884. See BENCHMARKS.md for
  commands and outcomes. Future parser work should evaluate less structured
  language, multiple competing intents and song titles containing timing words.
- D1 follow-up, A1, Q1 and P1, Codex on v10/general-direction-audio-review
  from 3a0b3a3. See BENCHMARKS.md for results and evaluation/README.md for
  commands. Open validation needs real vocals, a working local visual model
  and Windows GPU access. Keep the 9.40 release in place until validated.


- Grounded direction, Codex on v10/grounded-direction from fccad22. See
  BENCHMARKS.md. Next compare local model choices and name splits against
  manually annotated unfamiliar subjects, test wrong-subject rates, and
  verify the renamed repository path on an actual Windows launcher.

- Durable queue, Codex on v10/durable-queue from f35d845. Next test native
  Windows power loss, verify the newer supervisor acknowledgement behavior,
  persist incomplete albums and add restartable stage artifacts. Delivery
  is at least once after an interrupted job, not exactly once.


- Preview retry, Codex on v10/durable-delivery from d41cbe5. Next validate
  real Telegram interruptions and Windows file recovery. A lost upload
  acknowledgement can still cause a duplicate.


- Reliable dispatch, Codex on v10/reliable-dispatch from 01a824a. The
  ordinary-update handoff and durable deduplication are tested with a
  simulated lost acknowledgement. Next validate a real supervisor and
  engine restart on Windows. Albums and pending options remain in memory.


- General names and generated titles, Codex on v10/grounded-text from 14f9b5e.
  Next evaluate title factuality and creative quality on unfamiliar authorized
  footage with a running local model and independent viewers.

## Windows prerequisite bootstrap

Validate clean and existing Windows installations, WinGet package availability,
PATH refresh, FFmpeg codecs, GitHub authentication, driver and CUDA execution,
model download and Telegram pairing before publishing a complete build.

## Candidate recovery

Validate failures on the target Windows PC and real media, including exhausted
disk space, GPU errors, cancellation, preview generation and network delivery.
Add restartable stage artifacts separately; a restarted job still begins again.

Work log: candidate recovery, Codex on `v10/candidate-recovery`, based on
`67f16e3340902aa0e9ea56cbf1f50f45c9b7be44`. Offline unit tests and simulated
Telegram replay cover injected failures. Next validate on Windows with real
media and investigate durable stage resume and preview-generation failure.

## Local v10 pilot

Codex, v10/local-pilot from 459aaa8. Validate start_v10.bat on clean and previously paired Windows profiles, profile a real standard landscape edit plus an explicit portrait control, and compare blind ratings across unfamiliar subjects.

## Core completion gates (owner's December 24 objective)

Success means a one-message edit repeatedly preferred to expert human editing,
not a passing installer or a heuristic score. Track these separate gates:

| Gate | Required evidence |
|---|---|
| Brief and research | Authorized reference corpus plus unseen subjects; factual context, intent and style validated without copying |
| Source eligibility | All inputs accounted for; uncertain clips revisited; annotated identity and usable-window recall; no loss from failed optional work |
| Story and treatment | Competing coherent narrative or emotional arcs with grounded shot roles, logical ordering and distinct pacing |
| Sound | Authorized recordings only; several suitable song/section auditions, exact source and sample provenance, measured beats and phrase/action alignment; missing recording reported, not fabricated |
| Visual direction | Subject readability, smooth speed curves, motivated effects and transitions, shot continuity and image quality on held-out footage |
| Critic and revision | Watch decoded motion, listen to existing audio, identify exact faults, compare revised outputs with no new defects; retain every candidate and rationale |
| Reliability | Fault injection and durable resume for each stage; real Windows GPU, safe updates and private Telegram delivery |
| Creative acceptance | Blind preference against independent skilled human edits on matched authorized media across diverse styles; no synthetic proxy substitutes |

Work log: core-source-evidence, based on e80a4d56. Scope: source-level
eligibility, stable trial evidence, final verified-identity windows and
optional shot repair preservation. Further work: annotated sources, richer
narrative treatments and audio-aware independent critique. Development only.

Work log: core-narrative-direction from e16d7f9. Grounded three-beat plan,
actual source-window reservation and final alignment audit. Next: richer
semantic visual reasoning, reference retrieval tailored to the brief, and
independent real creative-quality evaluation.

Work log: reference-index from dc19f22. Grow broad metadata and compact observed
technique memory instead of bulk-downloading videos. Relevance, diversity,
selective analysis and bounded caches are first steps. Next: semantic embedding
retrieval, richer technique clusters and quality/failure labels learned from
held-out results and blind preferences. Treat views as weak evidence.

Work log: authorized-music-selection from b779ec2. Library selection and
sample-verified source excerpts, with explicit missing/uncertain fit status.
Next validate real authorized recordings, sound direction across genres,
multimodal decoded critique and quality-preserving revision.

Work log: temporal-critic from 175c0bd. Decoded shot temporal evidence,
reversed comparison, bounded grounded repair proposals and cumulative
quality-preserving repairs. Next: semantic action and trajectory alignment,
stronger compositing and subject tracking, durable stage checkpoints,
independent real edit preference evaluation.

Work log: action-timing from 5cb24dc. More conservative source motion evidence
and decoded camera-only/local-action controls. Next ground exact action types
and payoffs with validated temporal model observations; don't confuse changes
in camera or light with subject events.

Work log: motivated-effects from a3993fb. Grounded creative choice of bounded
existing shot-level techniques, preserving baseline competition and composition
coverage safeguards. Next: richer layer/matte/text compositing and explicit
semantic action observations; build durable checkpoint/resume without redoing
completed work, and independently validate real viewer preferences.

Work log: durable-checkpoints from 4b34713. Atomic verified source-acquisition
and completed-render checkpoints plus delivery receipt. Next: per-candidate
and analysis-stage resume, fault injection at intermediate render boundaries,
target GPU profiling and matched quality tests.

Work log: rhythm-contrast from 321602e. Measured duration diversity and
bounded candidate-only holds; next validate across different real genres and
test preference with independent reviewers against matched human edits.

Work log: matched-evaluation from 009fde5. Direct blinded AI-versus-human
comparisons with preregistered formats, source hashes, roster and conservative
case-level gate. Next execute real independent matched comparisons; don't
confuse synthetic test ballots with viewer judgments.

Work log: action-grounding from ab93173. Bounded actual temporal rows plus
independent local action corroboration and anchor retention; next validate
real Qwen event recognition and expand motivated compositing and stage reuse.

Work log: layered-treatment from 2015d94. Foreground-preserving background
defocus and tone layers with whole-shot clean fallback. Next improve
intermediate work reuse without re-analyzing or rerendering successful
candidate stages, and actual local model integration/profile.

Work log: analysis-reuse from eaa06a1. Bound private per-job raw observation
reuse, independent candidate scores and exact source fingerprints. Next
persist verifiable intermediate candidate masters and safe restart selection;
real target machine validation remains necessary.

Work log: candidate-resume from df5bbaa. Recover completed, hash-verified
candidate masters and re-inspect before selection; no saved executable state
or copied audio. Next run the complete v10 development pilot on the target
Windows GPU with live local models, authorized real footage/recordings and
Telegram, followed by matched independent viewer comparison. Do not equate
synthetic engineering checks with the project's human-superiority goal.

Work log: reference-retrieval from 0058207. Fix opaque local names, aliases,
prior unlabelled measurements and ingestion starvation; test actual style
prior influence and unrelated-brief control. Next gate is the existing
target-PC pilot with two contrasting authorized references and matched
independent footage. Keep metadata counts distinct from measured examples and
actual reference use; hold out real preference cases.

Work log: cloud-real-pilot from f42e639. User requested testing without their
PC. Run reproducible genuine local-model and real silent footage tests on a
durable hosted runner, then inspect concrete failures and improve the engine;
keep target GPU/live Telegram and matched human preference gates distinct.

Work log: story-safe-repair from b2116e7. Actual cloud Qwen pass with 17
valid decisions and two full renders exposed static opener, narrative
repair regression, and false caption attribution. Fix those directly and
rerun real cloud test; no user-PC prerequisite.

Work log: static-tail pacing from 103c0206. Genuine rerun confirmed story
anchors and fixed reference labels, yet both openers remained partially
static. Test safe earlier cuts, severity-aware acceptance and identical
audio; validate on the same real model fixture, and separately measure
creative preference and broader reference coverage.

Work log: curated references from 8f842702. Verified duration-aware repair
and real render (remaining static opener), now expand genuine reference
coverage beyond two raw b-roll clips. Test multiple edited silent works,
provenance and compact replay after media removal. Continue diverse
authorized creative examples and independent matched human evaluation.

Work log for review/feedback-delivery from f83adb43. Receipt-linked feedback,
bounded automatic preferences, story retry guidance, payoff spacing, matte
isolation and short title readability. Next, rerun held-out family chronology
with real Qwen and verified source fixtures, then evaluate on the target
Windows GPU and private Telegram. Matched independent preference remains open.
