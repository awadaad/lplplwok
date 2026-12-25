# Known issues and release blockers

## Generated titles

The title filter checks formatting and whether numbers appear in the subject
or transcript. It does not fact-check nonnumeric claims, assess tone or verify
that recognized speech is accurate. The local-model test uses mock output.

## v10 subject and style direction

Local model suggestions and subject parsing have only been exercised with
mock responses. Agreement can still shorten a real name incorrectly. Subject
metadata, model frame descriptions and face references can be wrong.
Unverified output may show the wrong person or object. The best-effort
identity warning is not an identity guarantee. The visual model cannot be
validated on this host. No public release has been built from this work.

## v10 portrait framing

The three framing probes use nearby 15 Hz source frames. Their rectangle
estimates can miss thin edges, fast changes, occlusions or later overlays.
A single bright object can be a distractor. A face box cannot establish
identity or the relevance of a music cue. When the evidence is unclear,
the ordinary crop can still be wrong. Some close shots still clip wing tips
in the Orbit test. Tracking can still fail on a cut inside a shot.

## Preview delivery

Pending previews are stored locally until Telegram accepts them. If Telegram
accepted an upload but the acknowledgement is lost, the retry may send it
again. Retrying requires the bot to be running and can use disk space while
the network is unavailable. Missing or corrupt outbox files require local
attention. The outbox uses OS file permissions and is not encrypted.

## Deployment and evaluation

- The original batch file exposed a Telegram credential. Revoke through BotFather. The private backup and original attachments remain sensitive. Only explicit setup accepts a hidden prompt. Avoid placing tokens in shell history.
- No live Telegram, Windows installation, NVIDIA, Ollama or online discovery validation. Model availability, memory budgets, driver combinations and license terms are unverified. Dependency ranges are not a reproducible Windows lockfile.
- Automated search cannot establish download or reuse rights. Restrict testing to authorized media. External URLs, legacy model-generated searches and file handlers need further security review before untrusted use. Avoid shared bot accounts. Public HQ serving requires explicit opt-in and may create an external tunnel.
- Some underlying vision and speech integrations still degrade to alternatives after errors. Review logs. Missing verified optional assets can disable identity or matte features. Ollama initialization is required when AI is enabled, but later response failures can fall back to heuristics. No complete quality-preserving hardware policy exists yet.
- Core rendering still uses process-global format and model state. Concurrent jobs in the same process are unsafe. Some legacy paths use the installation directory. The launcher separates primary data by OS user. Trial metadata, study results and chat state are stored locally without application encryption.
- Accepted edit and study jobs use a local SQLite journal. Crash recovery retries an interrupted job from the beginning and may disable suspected components with a warning. A crash after delivery and before the journal is cleared can cause duplicate delivery. The updated supervisor acknowledges ordinary Telegram updates after engine handoff. Older launchers still acknowledge before dispatch and can lose a request before journal insertion. Pending albums and option-only messages remain in memory. A failed candidate is recorded and other candidates are attempted; if all fail the job fails. Failed optional repairs retain the original candidate. Trial reports persist, but completed media in temporary folders may be pruned. No transactional stage resume, signed update or automatic rollback.
- Technical comparison is heuristic. Intentional holds may be penalized. The contact-sheet critic cannot hear audio or see full motion. A tie can retain the first candidate. The selected result can still contain warnings. A replaced shot can retain soundtrack choices from the earlier shot. Exact internal action recognition on real clips remains unverified.
- Reduced-resolution synthetic testing establishes plumbing only. The supplied features cannot reconstruct or independently verify the original videos. Real visual quality, originality and viewer preference remain unknown.

## 9.25 scope

The attack detector can confuse strong non-drum sounds with intended accents. Four gray thumbnails approximate readability and movement. They do not establish narrative value, emotional effect or subject identity. The next shot can change after the opening review. Aggregate cut brightness changes reflect scene changes as well as transitions. QC flags can miss perceptual defects. The original launcher version label was left untouched deliberately.

Blind input hashes detect identical bytes and changes to locked assets. They cannot verify independent authorship, rights or near-duplicate content. The organizer must protect the private assignment key, check the submissions and collect real votes. No human-made matching videos were attached. Existing reference metadata cannot be substituted for an independently commissioned edit.

The held-out Tide 9.25 master decoded to 239 video frames with eight seconds of audio. This one-frame difference remains in the master. The blind packet builder normalizes playback copies only. Investigate duration accounting on separate development fixtures before the next release.

## 9.26 critique limits

- A transition with purposeful defocus or a flash can score poorly. Grayscale edge loss and audio transients cannot establish narrative value, emotional impact, subject continuity or typography quality. The new action is limited to simplifying a transition. It does not invent new text, track titles behind people or decide when a new caption is creatively warranted.
- The locally synthesized catalog contains two musical arrangements. It avoids third-party audio in the default automatic path. Named requests and user media still require usage permission. A matching local video filename is a retrieval signal, not identity verification.
- Sample matching is a diagnostic. Four of seven half-second windows must exceed 0.30 normalized correlation at a consistent delay within a 100 ms search. A repetitive melody can cause a false match and extreme ducking or time stretching can cause rejection. A hash binds the selected uncompressed excerpt, not the lossy output bytes.
- The frame-tail fixture isolates a reproducible FFmpeg failure mechanism. The preserved Tide master has not been re-edited. This does not establish a unique historical root cause. The old 9.25 notes describe the archived version.

## 9.27 managed updates

The managed launcher requires manual prerequisites and authenticated access for new versions. It retains full environments, lacks publisher signatures, and cannot restore data after a schema migration. Health checks exclude live services, model loading and GPU execution.

## 9.28 installation recovery

The original interruption cause remains unknown. Recovery retains unfinished folders and requires extra disk space. Windows file locking, batch execution, GPU dependencies and antivirus interference still need Windows validation.

## 9.29 Telegram supervisor

The supervisor pauses polling during synchronous setup, download and drain. The original 9.29 supervisor acknowledged ordinary edit updates before dispatch. Current development code moves acknowledgement after handoff, but historical launchers retain the earlier behavior. The drain covers render jobs and pending albums. Independent background research threads and transient in-memory options are outside this barrier. Local programs under the same OS identity are trusted. A compromised local account can circumvent these controls.

## 9.30 Windows installation and startup

Fresh 9.26–9.29 Windows installs lack a required GPU wheel. Windows DLL loading, native batch execution, DPAPI, actual CUDA inference and speech model downloads require local verification. Per-call speech workers may increase model reload time. The stage heartbeat indicates waiting, including possible network stalls. Package dependencies remain partly unpinned.

## 9.33 song picker

The Internet Archive and Openverse integrations depend on provider access and metadata accuracy. CC0 labels do not independently establish ownership. Searches may return no compatible MP3s. The analysis cap is four minutes per catalog track. No claim is made about global chart coverage, live trends or artistic quality.

## 9.34 song timing and Telegram progress

Exact times refer to the loaded recording. Releases with different introductions can differ. The software rejects insufficient remaining duration. A matching title and duration cannot guarantee timed lyric alignment. Repetition and local lyric judgments are proxies. With no usable lyrics or aligned references, selection relies on audio. No live Windows or Telegram test was performed. A heartbeat reports elapsed time and the latest stage, without guaranteeing network progress.

## 9.35 Windows administrator launch

The local Windows launcher requests standard UAC elevation before starting the supervisor. Existing installations require the new extracted launcher. Tests simulate the Windows API, cancellation, reentry, profile mismatch and paths containing spaces. Native UAC and DPAPI access after elevation require Windows validation. Elevated processes have broader access to the PC.

## 9.36 console pause protection

Extract the full 9.36 ZIP once and use its start_editor_bot.bat. Engine updates leave the launcher unchanged. Normal and elevated Windows launches disable QuickEdit for the session, restore the original console mode on exit and send progress to a separate thread. A paused display may skip older messages. Use /status in Telegram to check the current step. The worker and installer subprocesses run without an attached console. Pairing remains interactive.

Linux tests simulated Windows console flags and a blocked writer with 500 updates. Native Windows behavior remains unverified. Closing the window, Ctrl+C, operating system suspension and sleep can still interrupt work.

## 9.37 background operation and model recovery

Windows UAC, actual console independence and the affected Ollama store still need native validation. A model warning means no Qwen reasoning or Qwen visual review for that job. Technical evaluation cannot establish artistic quality.

## 9.38 Ollama manifest compatibility

Follow Ollama's active manifests-v2/ollama.com path before legacy names. A compatibility anchor can differ from the API digest. Keep existing pins, check the selected manifest and verify local child manifests and layer contents. Test fixtures cover different legacy and active bytes, a corrupt layer, and missing or modified referenced manifests. Native Qwen inference remains unverified. A 9.37 launcher can update the engine without replacement. Check /versions and /diagnostics after a new edit.

## 9.39 FFmpeg frame decode compatibility

The quality check still uses -xerror, so any real decode error in a rendered candidate stops the edit. The Telegram message shows only the source location, not FFmpeg output. Verified with FFmpeg 6.1 on Linux only. Newer Windows FFmpeg builds, the affected PC and its exact failure remain unverified. If /diagnostics reports a decode failure again, run the candidate through ffmpeg -xerror locally to see the reason.

## 9.40 status window

The window shows launcher status only. Edit progress stays in Telegram /status. Status updates are best effort. Windows can refuse a replace while the window reads the file, so the next beat retries and a long quiet period shows a note rather than an error. Closing the window no longer stops the bot. Use /stopbot. Ctrl+C in the window can make cmd ask whether to terminate the batch job. That prompt only concerns the window. The window runs with standard rights and reads a file written by the elevated supervisor in the same profile. Native Windows execution is unverified.

## V1 limitations

A consistently moving object can still be the wrong subject. Appearance
changes, crowded scenes, missed cuts, camera rotation and long disappearances
can break the motion estimate. The controlled measurements use a generated
car, fixed zoom and known timing. They do not measure identity or viewer taste.

## Windows prerequisite bootstrap

WinGet IDs and installation behavior have not been tested on native Windows.
Package availability, permissions, PATH refresh, installer prompts, disk
capacity, application licenses and NVIDIA drivers require validation on the
target machine. Executable version checks do not prove FFmpeg codec support,
GPU inference, model operation or Telegram connectivity. The helper does not
change the launcher's builds-only selection.

## Local v10 pilot

The pilot shares chat settings, queued work and outputs with the managed editor. Keep the console open and stop via /stopbot before changing launchers. Each changed manifest uses another runtime directory and consumes disk space. Local checksums detect damage but do not establish provenance. Windows installation, driver behavior, model inference, live messaging and real footage remain unverified.

## Core source evidence limits

Group-level visual model decisions and aggregate quality are advisory, not
identity proof. Byte equality is intentionally conservative: near-duplicate
re-encodes may remain and still need reliable shot-level duplicate detection.
The final gate checks existing identity observations, not the actual rendered
face, and does not establish that an unverified subject is correctly depicted.
Real-world identity/recall, semantic ordering, aesthetic choices and preference
remain release blockers.

## Narrative direction
A model's three selected still frames cannot establish a full causal story,
the exact action or whether an edit feels emotional. Anchor retention measures
source-window fidelity only. Evaluate more varied footage and a running local
model, whole-video critique and matched blind human preferences before release.

## Reference intelligence limits
Public metadata can be inaccurate and does not prove a clip is successful
because of its editing. Local metadata and filename terms are not semantic
video embeddings. Online visual analysis is capped and requires reuse metadata
and video-only access; many popular examples will have no measured profile.
Cross-style summaries are illustrative, not evidence that a technique fits
the current subject. A still frame cannot establish motion or sound. The index
does not bypass provider access controls, fetch external reference audio or
claim that a raw view count measures human preference.

## Authorized soundtrack selection limits
An empty authorized recording library cannot satisfy a requested soundtrack.
Provide the exact recording or populate the local library once; the program
does not fetch protected songs or fabricate a substitute. Tags and tempo are
not proof a track is aesthetically ideal, so low heuristic confidence is
explicit. Automatic auditions inspect a bounded sample of recordings and up to
four minutes per track, not a guarantee of every possible excerpt.

## Temporal critic limits
Four observed frames per sampled shot and measured pixel motion/audio energy
are not equivalent to watching and listening. A visual peak can be camera
motion or an effect, and an onset can be a sound effect rather than a beat.
Model-directed repairs currently simplify eligible decorated transitions;
retiming, semantic shot replacement and mix redesign require separate
validated repair actions. Real local multimodal inference and blinded human
preference remain unverified.

## Source action evidence
Affine background compensation can overestimate a complex camera transform
or fail under parallax and crowded foreground motion. Low-confidence residuals
are intentionally not used for anchoring. Detected times describe a measured
motion change rather than necessarily the semantically intended action.

## Motivated effects
The alternate treatment currently selects from a small validated action set.
It does not invent a new compositing effect or establish that a sampled still
justifies a particular aesthetic decision. A nominated reveal may still be
rejected by framing coverage. Independent calibrated model and viewer testing
is necessary to distinguish good taste from a technically clean effect.

## Durable resume limits
Stage checkpoints cover completed source acquisition and completed
master/preview, not partially decoded clips or partially rendered candidates.
Native crash during an intermediate stage can still require repeating it.
A lost Telegram delivery acknowledgement can cause duplicate delivery.
Metadata and artifacts remain private local files; no claim of exactly-once
external transport or actual GPU/power-loss testing is made.

## Rhythm contrast
Duration diversity and beat alignment cannot establish musical taste. Holds
are bounded heuristics rather than semantically verified anticipation/payoff;
the baseline remains available and human preference is still unmeasured.

## Matched study limitations
Exact hashes cannot prove semantic corpus separation, real human authorship,
source rights or honest reviewers. The organizer must verify these independently.
The statistical gate measures the preregistered case distribution, not all
editing genres; no genuine independent ballots have been collected.

## Temporal action grounding
Three sampled frames and residual motion are not a full video-understanding
model or evidence of real-world facts. Advice may still misclassify events;
it cannot eliminate clips or override identity or source-window constraints.
Real Qwen temporal labeling and independent viewer preference are unverified.

## Foreground-preserving layer limitations
A valid matte shape and temporal overlap do not prove subject identity or
complete hair/clothing coverage. The conservative gate can omit the effect
entirely on fast or crowded shots. Model-driven actual footage and preference
tests are still needed; the fixture provides a controlled alpha, not real
model output.

## Source analysis reuse constraints
The 96 MiB job-local cache may evict large analyses; source fingerprints
incur bounded disk reads. Only unchanged raw observations are reused;
candidate-specific planning and actual rendering remain independent work.
The cache does not survive a crash and successful real-world ASR and target
GPU speed are not benchmarked here.

## Intermediate candidate recovery limitations
A crash midcandidate still repeats that candidate, and optional postselection
repair state is not persisted. A restored winner may skip optional repairs;
its independently decoded QC and soundtrack checks still apply. Changed or
unavailable source/recording/configuration and unsupported long excerpts
invalidate reuse. The test simulates interruption between rendered masters,
not abrupt power loss on the target machine.

## Real reference coverage and preference
Index capacity does not establish a learned real corpus. Model content
descriptions can be mistaken; lexical matches are not verified identities.
Private videos must be locally authorized, and external analysis must avoid
unapproved audio. The live pilot must inspect actual matched examples and
demonstrate a grounded planning change, then use held-out blind comparisons to
measure preference; a controlled style-prior change is not a quality win.

## Cloud real-model constraints
Cloud CPU visual inference is not representative of the user's GPU. Silent
reference and rendered-video checks do not establish musical synchronization
or elite social-edit preference. Distinguish model decisions from fallbacks.

The first CPU pilot's thinking model hit the 240-second visual request timeout
and returned no usable descriptions. Its real numeric reference profile test
passed; no render completed. CPU instruct-model testing is separate from target
GPU quality and does not change the default production model.

### Actual CPU vision and story defects
The 4B instruct pilot succeeded where the thinking tag timed out, but one
static opening remained and the alternate lost its hook when repaired.
Do not infer human preference from this engineering outcome. New repairs
must retain established story anchors or explicitly leave the fault unresolved.
Reference labels can mislead models, so diagnostic times are now passed
outside the pixels; model observations still need independent validation.

### Measured static-tail repair scope

The real story-safe run still had a static opener despite anchor retention.
The next pacing repair is only eligible for clean linear explicitly silent
windows; source availability, a narrative anchor within the bad interval,
timed effects, and audio or text can make trim impossible. No speed or
music changes are made merely to reduce a technical stillness score.
Actual model and independent preference checks remain necessary.

### Curated reference limits

Reviewed silent masters still need rights validation per source. Sparse
windows may miss turning points between samples; they are not whole-video
rhythm analyses. Neither curator selection nor visual model descriptions
prove popularity or creative quality. The real pacing test's unresolved
static opener remains flagged; the next reference expansion does not
claim to fix it or validate soundtrack creativity.

### Narrative calibration remains unresolved

Real order-swapped tests with three authored silent works failed 4B visual
comparison, 8B endpoint recognition (one of three), and a separate 4B
text-only reasoning pass over the 8B observations (zero of three matched
pairs). Do not deploy these as a creative preference judge. The genuine
silent full-render gate also retained static opening footage despite a
successful controlled retime replay. Both experimental changes were withheld.

The latest fit-motion repair is intentionally limited to an untimed
silent establishing hook with a single retained source anchor and a
clean eligible source. It may abstain if a later collision cannot safely
move. Do not equate the controlled three-shot replay with a clean full
editor result or human creative preference.

Actual sampled anchor evidence measures logical source time at the reader,
with native-frame tolerance, rather than a visual identity or semantic
verification. The independently decoded story-order test uses known
source times, not an AI-derived judge. Arbitrary inter-source chronology,
visual occlusion by effects and creative preference remain unverified.

- Static-background and persistent-edge heuristics cannot establish
  whether source media is a screen capture or contains an unwanted
  watermark. Treat their observations as advisory; a calibrated semantic
  classifier and independently labeled diverse controls remain needed.

- Even real model responses to sparse frame contact sheets may mistake
  the diagnostic grid for the editor's visual layout. The seven new
  profiles retain only subject description from the model, plus independent
  measured visual features. All seven abstain on full-work pacing.

- A clean render does not prove a good narrative. The real shuffled family
  journey pilot failed chronology and missed the known newborn sample.
  The false terminal cutoff and motion-ranked evidence coverage have been
  addressed; the model's story reply and actual rendered outcome still need
  independent validation. A held photographic image can also need explicit
  creative evaluation distinct from accidental frozen video.

## Explicit chronology is a bounded continuity check

The three model-selected anchor **sources** are not ground-truth dates or proof that every nearby image belongs to a particular event. Only clear chronological instructions on untimed, silent montages with up to 16 shots enter the planner: either exactly three input sources with distinct grounded anchor sources or the sole input with three strictly increasing, actually observed anchor timestamps. Source timestamps are not independent evidence of factual event order in pre-edited footage. Conflicting nonlinear instructions, unseen material, mixed repeated anchor sources, dialogue, timed treatments and ambiguous model results are not silently forced into order. A lack of feasible safe windows remains visible in the report. The compact audit measures the primary source reader, not the semantic correctness of composites or what viewers prefer.

## Reference cohorts are declared, not inferred

The grouping field is optional reviewed provenance; related examples without
a group still behave as before. Thus ungrouped work-count or vote-unit counts
do not establish statistical independence. Cohort selection keeps the best
eligible representative, rather than automatically blending contradictory
techniques or inventing a missing measurement. Metadata search and explicit
individual review may still expose related works. A large measured query
with declared groups scans all matching rows rather than letting an event
consume the pre-ranking cap; test larger corpora before index optimization.

## Semantic reference retrieval is review-only

Textual similarity can find previously missed synonyms but also mistakes
related subject areas for specific unseen events. The independent small
holdout admits one unsupported wildlife brief and misses half the positive
requests at the conservative threshold. No automatic trust, media retrieval,
reference-profile promotion, style decision, identity assertion, or model
training follows from a review candidate. The same 22 works appear in both
query splits, and a larger independently annotated corpus, different
creators, languages and absent-subject controls are needed. The review
utility has a 10,000-record exact search limit, batches document encoding,
and does not maintain or validate a persistent vector cache yet.

## Additional video-only source coverage limits

The numeric-only batch covers a limited set of reviewed product, craft, sports, fashion, travel and cooking visual works. It does not establish a viral-performance or dialogue/narrative benchmark. Four measured files with no detectable internal cut in their sampled windows were held outside the seed. Numerical scene changes are not a guarantee of edit intention; no model or soundtrack analysis was performed. Two related Mahema works share an explicit cohort and never provide repeated style votes.

### Sparse reference observation scope

Reference still selection now covers the measured window, but sampled stills
cannot establish continuous motion, audio, transition intensity, exact
source-frame PTS, or overall editing quality. Content descriptions, static
text/colour and perceived visible strengths remain advisory observations;
legacy search terms can misclassify content and are not identity validation.
Time coordinates identify the selected decoder-grid samples. The original
seed and existing indexed observations remain for audit/retrieval, while
unobservable motion/effect guesses are excluded from director advice. No
actual model quality gain or human preference has been demonstrated.

## Source-cut provenance and time quantization

The corrected window penalty bypasses only a trailing partial bin added
solely by a sufficiently later exact cut. If coarse observations overlap,
exact timing is missing or uncertain, or an actual cut lies inside the
window, the prior conservative penalty remains. This does not certify
that every scene transition is detected or that every good source moment
is selected.

## Partial rendered visibility evidence

A known strobe that fully replaces the source picture cannot earn
source-picture retention merely from its reader clock. Other renderer
effects, grading, crop, foreground layers and subtitles can still obscure
semantic details. Non-erasure is not a recognition or visibility guarantee.
The audit neither bans intentional effects nor independently certifies that
every source-time anchor is perceptually readable.

### Pairwise visual critic scope

Swapped-position confirmation guards simple order effects but cannot
establish model accuracy or human aesthetics. Final confirmation of a
nontechnical winner only considers completed candidates within the fixed
technical-best window, and otherwise retains the deterministic technical
leader (earliest completed trial breaks exact metric ties). It may abstain
on useful but conflicting preferences, and does not discover unrendered
alternatives or prove a global optimum. Four-candidate jobs can require up
to four extra visual inference requests; the default two-candidate job
requires none beyond the existing reversed pair. Real Qwen position bias,
GPU memory, completion time and held-out human preference remain unverified.

### Black-frame measurement scope

Unplanned contiguous true-black runs are detected only after removing the
actual planned black-hit, fade, break and card intervals. The existing
minimum .2 s duration and low-detail pixel criterion remain. The legacy
explicit reference-dark shot exemption is retained. The shot-repair guard
uses measured per-shot black spans when available; the previous behavior
is retained for historical records without spans. Detection is not semantic
judgment of low-light composition, and does not guarantee discovery of
sub-threshold flashes or intentional but unmarked blackouts. Candidate
visual preference, end-to-end Windows rendering and general perceptual
quality still require separate validation.

### Repeated-shot evidence limits

Five low-resolution decoded picture samples and signed motion residuals
conservatively confirm near-duplicate sequences. Shared backgrounds, short
or near-static shots, and insufficient motion abstain; the separate freeze
check is unchanged. This may miss re-edited, mirrored, heavily graded or
retimed duplicates. Exact planner callback provenance protects a single
validated pair only, not unrelated repeats or corruption in that shot.
No claim of semantic action recognition, intentionality in unmarked motifs,
or real-model/human aesthetic calibration follows.

### Matched soft-shot evidence limits

A pre-encode intended-raster sample only validates its corresponding decoded
frame, not every frame or the original camera's focus. Intended in-picture
blur and contrast changes may retain the matched evidence even when other
shots have more texture. Invalid/missing references, uncertain texture or
retention, unsupported exact seeks and later ASS overlays use the established
relative-detail path. The separate speed-ramp, dialogue, card and edge-shot
exceptions remain. New severe-loss checks require strong matched evidence;
not all visually unappealing sources or brief blur events are identifiable.
No claim of human aesthetic calibration or model improvement is made.

## Exact descriptive source reuse is narrow

The per-competition memory cache reuses only complete source descriptions
with identical source evidence and request settings. The existing admitted
manifest digest and current tag are checked; this does not add a per-frame
rehash of multi-gigabyte model weights. Decoder-grid ordinals identify
sample configuration, not native source PTS. Name-bearing or uncertain
observations and incomplete replies retry normally. A model's description
is advisory visual text, not verified identity or proof of historical facts.
All candidate-specific judgments and creative choices are independent; actual
GPU time saved and human preference remain unmeasured.

### Creative evidence versus technical QC

The `ai` tag continues to identify available model configuration, and
`degraded` continues to mean the selected soundtrack is missing or unverified.
Neither field certifies model reasoning or artistic quality. `creative_evidence`
records bounded validated advice, model availability/pause, applicable
three-beat direction, and actual reader-observed anchor retention; older
uninstrumented results abstain. A full treatment must retain all intended
anchors and any recorded action points in order. A valid rule-based fallback,
short, talk, template or intentionally silent edit remains deliverable.
Per-trial evidence and saved result summaries survive checkpointing; visual
comparison evidence is separate. This does not substitute for visual review,
real model reliability checks, or genuine blinded human comparisons.

### Matched playback identity limits

The human-panel evidence gate now requires a sealed, distinct decoded
presentation inventory. Exact normalized frame and PCM-block identity is
checked without storing source or playback images/audio. Different color
interpretation, dimensions, clocks or PCM block boundaries conservatively
remain distinct. This is not a fuzzy near-duplicate detector. The separate
freeze-time source inventory now detects exact native-frame metadata remuxes
across supplied tuning/held-out groups, ignoring audio and container clocks.
It cannot establish that cropped, resized, trimmed, resampled, recompressed
or otherwise visually modified footage came from a different session.
Unsupported/local non-self-contained streams, corrupt or oversized media,
and exceeded decode limits remain explicitly unverified; incomplete coverage
cannot pass a human-panel claim. The organizer must independently verify unseen sessions, same supplied
inputs, genuine independent skilled editors/reviewers, authorized material
and that author-visible cues are absent. An older assignment key without
decoded identity evidence cannot be promoted to a new human-panel claim.
No actual human preference results have been collected by this test.

### Whole-sequence comparison scope

The optional global visual comparator now requires an endpoint-inclusive
decoded sequence overview with complete writer shot-window representation,
verified sample schedule/clock and matching sheet hash. A sequence over the
48-tile budget with omitted shots remains a technical-only comparison, never
claimed as a complete model review. The high-resolution midpoint diagnostic
is not model-facing; a separate, at most eight-frame time-spanning exact
color subset and native-area grayscale sequence remain within a fixed
1.7-million-pixel pair cap. The compact model prompt has a 9,500-byte cap;
these byte/pixel limits are workload proxies, not proof of remaining context
tokens. Even when all shot windows are sampled, unsampled events, small
text, fine identity features, motion and audiovisual timing require separate
evidence or abstention. Actual native comparative response reliability still
needs verification. The existing local transition critic remains distinct. No model
quality or human preference is inferred from silent controls.
