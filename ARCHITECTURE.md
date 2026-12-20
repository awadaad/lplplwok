# Architecture and intake audit

The original 9.23 Python file has 15,878 lines and 462 function definitions including methods and nested functions. The launcher has 256 lines. The JSON database contains reference features, without source media. All three original files were copied byte-for-byte outside the repository and checked against SHA-256 digests. The private backup contains an exposed credential and must never enter a release.

| Area | Decision | Evidence and boundary |
|---|---|---|
| Telegram, gathering and music | Retain and isolate | Bot.run_job resolves local files, messages and subject searches. Queue worker uses mutable process globals. Online sources need rights review. |
| Reference analysis | Retain and evaluate | RefDB uses rank-normalized features, nearest neighbours and tempo-conditioned style sampling. /study exports findings locally. Study reports are separate from accepted training data. |
| Timeline, sound and effects | Improve in place | render_candidate retains planning, music windows, audio mix, titles, crop decisions, effects, FFmpeg and one QC repair pass. studio.timing allocates frames and adds bounded event corrections to ramps. |
| Selection | New module | make_edit calls studio.competition.compete for both CLI and bot. Separate work directories prevent candidates overwriting each other. Candidate one uses the existing planner. Later trials change seed and may change pace when unspecified. |
| Critic | Expand | FFmpeg decodes gray frames and stereo PCM. Rank by silence and duration errors, freezes and black shots, overload, continuity, softness and holds. Exact ties retain the earlier render unless a valid local visual comparison selects the challenger. |
| Distribution | Replace | No original launcher, remote script installation, chat-initiated browser access or runtime pip repairs. updater.py owns setup and polling. launch.py supplies diagnostics. studio.runtime validates model layers. |
| Future rebuild | Separate execution and creative decisions | Move global video format, model caches, job state and network access into per-job services. Replace single-plan data dictionaries with versioned layered timelines. |

SQLite trials stores a job ID, zero-based trial, proposal, timeline, measurements and chosen flag. Dashboard regeneration reads the last 100 rows and escapes HTML. Winner publication uses a temporary file in the destination directory and atomic replacement. File publication and SQLite selection are separate operations. Existing crash recovery retries the job, without resuming partially encoded frames. Run one worker per data directory.

The new local director can choose a pace from a fixed set. Its text rationale is data. The visual reviewer returns a constrained two-way vote and reason. Neither can execute code. Existing model prompts and online retrieval remain separate legacy paths requiring a broader security review.

## 9.25 fast montage path

studio.momentum measures 5 ms audio power rises in the selected window. It refines unprotected boundaries before source selection, inserts at most one prominent accent into an eligible long gap and preserves an existing final cut with at least a beat remaining. A fast request or short automatic shot target can activate it. Templates, dialogue, scripted flicker and missing attacks bypass the new path.

The existing review shortlists twelve potential opening shots. Four source thumbnails now contribute sustained detail, early movement and visual difference from the next shot to the score. Existing identity and source-cut guards still apply. The selected shot is allowed to stay unchanged. Transition cleanup runs before the mix and modifies paired sides, suppresses crowded effects and caps camera and blur windows. Technical selection still uses the previous ranking. Human ballots are never loaded into the renderer.

## 9.26 output critique

The competition runner locks the first selected file and source window across alternatives. It retains a callback for the winning timeline, so a repair requires one new render without repeating research, choosing different footage or generating a different mix. The second treatment can remove a pickup boundary to sustain an angle until a stronger accent. Existing identity, template, title and defect repair logic runs before the creative comparison.

studio.critic decodes no planner scores. The competition decoder supplies downscaled frames and PCM. For each cut the critic compares visible detail around the boundary with nearby frames, penalizes extreme luminance and discounts the cost of large image changes near detected audio attacks. These are heuristic observations. Candidate ranking uses the average cost after soundtrack verification and technical checks. A local sheet review can break exact ties.

At most one eligible transition of the winning montage is replaced with a straight cut. Acceptance requires a cost drop greater than 0.08 at the target, lower average cost, no other measured join worsening by more than 0.05, identical decoded audio and frame count, verified soundtrack, no additional QC timestamps or holds, and no increase in duration mismatch or overload. A rejected render leaves the existing master in place. The budget is 1–4 candidates, up to one existing defect rerender per candidate, and one additional creative trial per job. EDITOR_REPAIR=0 disables the latter.

studio.score creates two original instrumental arrangements with seeded synthesis. Selection uses the subject and pace, independent of online trend popularity. Files and named requests take priority. For a montage requiring music, missing or unverifiable music yields a degraded result even when effects are loud. The chosen excerpt and per-window verification data remain local in the trial journal.

## 9.27 managed updates

The independent Python 3.12 updater resolves authenticated private builds once and validates source before provisioning isolated environments. Only a successful health check permits an atomic switch. See UPDATES.md for the state and trust boundaries.

## 9.28 installation recovery

After release verification, reserve the exact requested commit path under the per-user lock. Reject registered slots and links. Move stale unregistered directories intact to unique sibling backups before creating the final runtime path. Rebuilding at the final path avoids relocating virtual environments. Only replace selection.json after successful checks.

## 9.29 Telegram supervisor

The stable supervisor is the sole poller. It persists update offsets before dispatch. Direct private owner text with a five-minute single-use challenge maps to fixed operations. Only the supervisor resolves GitHub versions. The child receives a bot token and edit updates through stdin and can only acknowledge readiness through stdout. It receives no GitHub credentials from the environment. The stable bridge intercepts historical poll calls, flushes albums and places a sentinel behind pending jobs on EOF. The supervisor waits for child exit, checks readiness and source integrity, then atomically commits the new selection. An activation failure restores the saved selection. Locks protect the supervisor and draining engine independently. This is process separation under one trusted local account, without an OS sandbox.

## 9.30 Windows installation and startup

Windows deployment creates runtime and speech virtual environments per commit. The editor uses a fixed local script with JSON over pipes to retain word timings, voice detection, transcription prompts and progress. Speech loads CUDA libraries from the sibling Torch environment and exits after each transcription. Child setup output goes to temporary files. Only fixed diagnostic categories and a checked provider result reach the launcher. Heartbeats use monotonic elapsed time and a cancellable thread.

## 9.33 song picker

The render path reuses dated edit evidence, motion measurements, section scoring and decoded mix verification. studio/picker.py searches genre metadata, checks recording licenses and restricts audio hosts. It tries up to six new recordings and auditions up to eight cached or new MP3s. The cache keeps 48 content-addressed entries. Candidates share one locked excerpt. Trial records include selection evidence.

## 9.34 song timing and Telegram progress

The parser keeps song offset separate from target duration. The worker resolves overrides before passing options to the shared competition. Explicit time bypasses ranking and selects the nearest decoded 48 kHz sample. studio/sections.py contributes bounded scores to song_sections using timed lyrics, observed reference offsets and optional local model votes. Only validated lyric indices enter the score. Locked candidates reuse the selected sample. A background reporter coalesces Telegram updates during a job.

## 9.37 background operation and model recovery

The administrator launcher spawns an independent supervisor with CREATE_NO_WINDOW, disconnected standard handles and no inherited handles. The background process acquires the normal lock. Owner-only /stopbot drains the worker. /diagnostics reports source identifiers and controlled model errors without raw tracebacks.
