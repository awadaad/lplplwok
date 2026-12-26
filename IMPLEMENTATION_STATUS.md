# Implementation status

## Matched acceptance gate

New human-panel studies require a preregistered crossed genre/editor design; rehearsals cannot establish human preference. Compare actual held-out exports from the same authorized sources, budget and brief, not internal critic scores or view counts. See evaluation/README.md. No real panel ballots or expert preference wins are established.

**Development build 10.0.0-dev.** See README.md for background startup and owner controls. The offline synthetic montage path is verified on Linux. No professional creative quality claim is supported yet.

| Area | Current evidence |
|---|---|
| Intake | Three supplied files backed up, checked and audited. No raw reference videos or earlier archives supplied. |
| Edit pipeline | Real analysis, planning, mixing, FFmpeg encoding, repair, selection, preview export and dashboard exercised with two trials. |
| Timing | Cumulative frame allocation regression fixed. Bounded ramp correction tested with known timing. Real action detection accuracy unknown. |
| Memory | SQLite trial history, existing ratings, reference features, study archives and footage library. No validated autonomous technique promotion. |
| Local reasoning | Existing Ollama integration plus constrained alternate pace and contact-sheet comparison. Schema tests only. |
| Deployment | Replacement launcher, hardware report, model digest validation and opt-in asset registry. Linux diagnostics and synthetic blob corruption tested. Windows, actual model stores and GPU untested. |
| Network | Telegram pairing, queue, delivery, discovery and music retrieval retained. Offline Telegram /local dispatch and preview handoff exercised with generated media. No real credentials used or live jobs executed. |
| Missing | Rights enforcement, durable stage resume, complete model scheduling, independent audio-semantic critique, full compositing engine, blind studies and safe update distribution. |

Read BENCHMARKS.md before interpreting results and KNOWN_ISSUES.md before deployment.


## 9.25 evidence

- Fast montage planning now checks transients, compares opening frames and limits transition duration and stacked flashes. The existing per-trial repair, technical comparison, SQLite reports and preview handoff remain in use.
- Orbit used two trials per version. The selected opening source moment stayed the same. Contrast appeared sooner and three additional cuts coincided with known accents.
- Anonymous packet generation and tallying are implemented. The held-out inputs are generated, distinct from Orbit and hash-frozen. Human edits and real votes are absent. No artistic preference result exists.

## 9.26 development update

The current build includes bounded decoded-output critique and a single creative revision, distinct same-music treatments, local original scoring, a missing-music status, and a frame-tail regression fixture. Two actual repair attempts were accepted. Rejection conditions were unit tested. See BENCHMARKS.md and evaluation/README.md. Windows, GPU acceleration, online discovery, subject identity, learned aesthetic critique, real-world preference and new scene-integrated typography remain unverified or unfinished. Earlier sections refer to previous builds.

## 9.27 managed updates

The Linux launcher installed and health-checked the authenticated 9.26 snapshot with disposable data. The automated suite exercises version switching and failures with simulated repositories. Windows and live Telegram require separate testing.

## Publication tooling after 9.27

The publisher now validates main history, atomically creates new release pairs and verifies both refs via GitHub. Version selection still reads builds/* only.

## 9.28 installation recovery

The Linux menu reproduced the two-directory first-install failure against published GitHub builds. Fresh environments passed health checks after recovery of both directories. The stable extracted launcher needs one manual replacement.

## 9.29 Telegram supervisor

The supervisor starts verified engines and persists selection after their readiness signal. Existing 9.27 and 9.28 workers accepted the pipe protocol in Linux tests. Telegram transport was simulated. Native batch, DPAPI, Windows locks, GPU and live pairing remain unverified.

## 9.30 Windows installation and startup

The Windows 3.12 x64 wheel plans resolved. Linux editor and speech environments passed pip check and CPU probes. No Windows, NVIDIA, live Telegram or transcription model execution was available. Older installed engines keep their original packages.

## 9.32 Windows speech repair

The Windows CTranslate2 4.6.0 import uses pkg_resources. In an isolated test of that import block from the Windows wheel, setuptools 84.2.1 failed and 80.9.0 passed. Pin 80.9.0 in the speech environment. Keep real voice detection mandatory and identify import and inference failures separately. Windows native execution remains unverified. If already paired, launch the extracted 9.32 start_editor_bot.bat directly. Earlier unpinned speech environments may still fail.

## 9.33 song picker

Automatic music now uses reference evidence, licensed catalog search, waveform analysis and original fallback. Live catalog access was blocked by the test network. Provider behavior and real-world editorial quality need verification.

## 9.34 song timing and Telegram progress

Tested private command dispatch, a simulated Windows cp1252 output stream and the worker through a controlled footage search failure. The original build failed before the search. Tested section ranking with generated evidence, plus real FFmpeg decoding and timestamp selection on Linux. No live owner session, online footage guarantee or validated preference score.

## 9.35 Windows administrator launch

The local Windows launcher requests standard UAC elevation before starting the supervisor. Existing installations require the new extracted launcher. Tests simulate the Windows API, cancellation, reentry, profile mismatch and paths containing spaces. Native UAC and DPAPI access after elevation require Windows validation. Elevated processes have broader access to the PC.

## 9.36 console pause protection

Extract the full 9.36 ZIP once and use its start_editor_bot.bat. Engine updates leave the launcher unchanged. Normal and elevated Windows launches disable QuickEdit for the session, restore the original console mode on exit and send progress to a separate thread. A paused display may skip older messages. Use /status in Telegram to check the current step. The worker and installer subprocesses run without an attached console. Pairing remains interactive.

Linux tests simulated Windows console flags and a blocked writer with 500 updates. Native Windows behavior remains unverified. Closing the window, Ctrl+C, operating system suspension and sleep can still interrupt work.

## 9.37 background operation and model recovery

The Telegram screenshot identifies two ValueError failures. Both stages precede the same model verification call. The exact exception on the affected PC remains unknown. Tested failed verification and a full fallback render using generated footage.

## 9.38 Ollama manifest compatibility

Follow Ollama's active manifests-v2/ollama.com path before legacy names. A compatibility anchor can differ from the API digest. Keep existing pins, check the selected manifest and verify local child manifests and layer contents. Test fixtures cover different legacy and active bytes, a corrupt layer, and missing or modified referenced manifests. Native Qwen inference remains unverified. A 9.37 launcher can update the engine without replacement. Check /versions and /diagnostics after a new edit.

## 9.39 FFmpeg frame decode compatibility

Fix the post-render quality check stopping with CalledProcessError in the frame decode. The decode now asks FFmpeg for every frame with -fps_mode passthrough and falls back to -vsync 0 only when an FFmpeg build rejects the first option, so both older and newer FFmpeg releases work. Other FFmpeg failures are still raised unchanged. The 9.38 launcher is unchanged and can update the engine without replacement. Tests cover both option names, a real decode that keeps every frame, and an unrelated decode error that is not retried. A genuine decode error in a rendered file would still stop the edit, and the cause on the affected PC remains unconfirmed.

## 9.40 status window

117 unit tests passed on Linux with Python 3.12. They include a status writer blocked on disk for five seconds without delaying the supervisor, write failures, links, hostile status files, stale heartbeats, a file left by an earlier run, an older background launcher, reopening without elevation and the elevation paths. Deliberately broken variants that held the feed lock during disk writes or let the window take the launcher lock failed those tests. In two-process runs a suspended window and a window blocked on a full output pipe left 30 simulated stages at 1.54 seconds against 1.5 expected. Native Windows console behaviour, UAC, SetConsoleTitleW and file sharing between elevated and standard processes remain unverified.

## EditorAI 10 experiment 1 — private development branch

That earlier experiment retained the 9.40 engine version and bootstrap protocol; it was not a managed release.
Both CLI and Telegram reach make_edit, competition.compete and render_candidate.
The existing renderer already has time remapping, person masks and transition analysis.
Keep those paths for comparisons while developing the new compositor.

The first change separates explicit aura, hard, sad, emotional and smooth edit phrases
from subject lookup. For example, "Lucia Caminos aura edit" previously searched for
"Lucia Caminos edit" and enabled glow. The new planner uses measured motion, face size
and detail as soft preferences in role assignment. Glow remains an explicit option.
A role plan needs sufficient candidate footage and can still be revised downstream.
The heuristics cannot infer a person's emotions, confidence or identity.

When the technical rank matches and average join costs differ by at most 0.05,
the local visual judge can choose either candidate. The threshold is experimental.
The judge gets ordered sheets and measured audio and detail summaries. It still
cannot watch full motion or hear the recording. If comparison is unavailable the
technical ranking applies. Each trial logs the style and comparison status when
applicable. Only the selected master gets a Telegram preview after any repairs.

## T1 — source clock

The renderer tries measured event/beat combinations after bounding the source span.
It keeps the 55–165% local speed limits, rounds absolute beat frames once and reports
the anchor status in each timeline. Vertical crops sample the same source clock as
the decoded frame during holds, reversals and ramps. Background motion can still
distract the tracker. Prioritize visible subjects before adding camera effects.

## V1a — portrait framing

At 15 Hz the portrait tracker now looks for one sustained, solid contrast region in
sparse scenes without a face prior. Reject thin streaks, competing regions, long
gaps and repeated jumps. Smooth within tracks, allowing one abrupt relocation with
at least five supporting samples on either side. Use the existing optical-flow
path when uncertain. Clips from 0.4 seconds now qualify for tracking.
A bright moving background object can still fool this heuristic. V1 remains open
for independently annotated position errors, occlusions and real-world footage.

## C1 and I1 — first keyframed composition

The portrait crop path now supports a two-layer pullback once per eligible
aura or hard montage. It uses a detected attack with enough lead and tail.
No event means no added composition. A bounded cubic Bézier track controls
each of camera scale, opening height, foreground zoom and background gain.
The wider panel and diffused backing share one decoded source frame. The
effect replaces ordinary zoom and impact shake on its shot. Existing transition
motion still applies. Templates, dialogue shots, cards and censored shots are
excluded. Set EDITOR_REVEAL=0 for the prior path.

This is a CPU OpenCV implementation. It does not expose a generic layer editor,
semantic shot selection or GPU compositing. A detected transient may be unrelated
to the action. Human judgment and testing on diverse material remain necessary.

## C2 and V1b — adaptive framing

On eligible shots the renderer projects the same subject rectangle through
the ordinary camera, a medium pullback and the wide pullback. It checks late
opening, peak and hold at the retimed source positions. It reuses up to three
192×108 tracker frames. No extra video decode or full render pass is needed
for this decision. An existing face prior requires a single confident local
face detection. Otherwise a dominant isolated contrast region can qualify.

The tightest readable pullback must retain at least 96% of the estimated
rectangle in all three views, improve the peak by five percentage points and
gain six points on average. Uncertain evidence keeps the ordinary camera.
An accepted pullback replaces zoom and impact shake. A rejected one leaves
both alone. The local dashboard shows the choice and reason. Each trial
records the proposed time, evidence and available estimates under
`timeline[].reveal_review`. Only applied effects retain `reveal_s`.
Replacement footage gets a fresh decision. A transition-only repair keeps
the camera fixed. `EDITOR_REVEAL=0` disables the review and the effect.

Tracking now stops at the source span. Slow, sustained travel across a
narrow crop can qualify when the full-width movement is small.

## V1 — foreground tracking

For portrait crops with no face prior the fallback tracker can align small
grayscale previews using background corners and find persistent moving regions
against the temporal median. It compares size, luminance, contrast polarity
and position before bridging a brief disappearance. Conflicting tracks defer
to existing motion analysis. The tracker buffers at most eight seconds at
15 Hz. Eligible shots under 1.5 seconds can reuse a path from the same
detected 1.5–4 second scene within a render. This optional pass can cost
another thumbnail decode. No new model weights or network calls are required.
Short shots with a face prior now receive motion scores of the correct length.

## D1 — creative briefs

The free-text route used to include “edit” in a name, interpret cinematic as
landscape inside a style phrase and enable effects after a negation. The shared
style parser now selects a primary intent and preserves dark and cinematic
modifiers. CLI topics use the same style grammar. Telegram also accepts an
explicit literal subject. Trial history includes preset and palette.
The original D1 name override was removed in the follow-up below. This is a bounded grammar. Verify
unusual names, real media retrieval and the Windows GPU path separately.

## Direction, accents, review and profiling

Occupation evidence is available before music selection. Distinct normalized
source titles can establish a category with at least two votes, a unique
leader and 30% coverage. B-roll is excluded. The same rules handle unknown
names. Explicit presets and intent remain separate from category inference.
Category keywords and vehicle brands remain. Person names are not used as
category shortcuts. Names alone cannot guarantee identity or a correct genre. The local dashboard shows the basis.

Fast cuts can use an RMS decay test to ignore sustained onsets. The critic
compares eligible contact sheets twice, reversing measurements with images.
The second vote must identify the same underlying cut. Votes and status stay
in the SQLite trial record. Optional resource sampling runs in offline replay.
No model change or new runtime dependency was required.

## Shot repair selection

A replacement render is now kept only when at least one measured defect is removed and no new defects are detected. Otherwise the previous video and timeline are restored. QC heuristics can miss subjective quality regressions.

## Candidate failure recovery

If a later candidate fails during rendering or independent inspection, the job retains the earlier completed candidate and records the error type in trial_failures. A first-candidate failure is reported normally. Cancellation is never treated as a recoverable failure. This does not resume a job after a process crash.


## Local direction and subject routing

The local model can suggest one supported preset, pace and palette from the
brief and observed frame labels. Explicit preset, intent, pace, palette
modifiers and exclusions take precedence. Candidate two reuses the suggestion
or the failed-attempt marker. Invalid output falls back to existing analysis
with a progress message. The model cannot select files, issue commands or
change effect exclusions. A model-directed synthetic replay uses a mock model.

Before online subject search, an ambiguous trailing descriptor can be removed
only when two local model replies agree and exactly partition the heuristic
name. Literal subjects and unavailable or conflicting responses keep their
original search. Model agreement does not prove a name is correct.

New short-form jobs and Auto fallback default to landscape 1920×1080 at 60 fps.
Explicit saved and per-job formats override it. Auto may adopt a deliberately
selected portrait template; ordinary reference research and learned styles
do not set export aspect. Existing explicit portrait choices remain valid.
Non-human Wikidata subjects bypass face reference checks.
If a face reference is missing, the editor reports an unverified result rather
than claiming identity. It no longer discards source clips using a cluster of
the most frequent faces when the local model is unavailable. Subject screening
keeps sources for which the model saw no frames. None of these steps establishes
that footage depicts the requested subject.

The update client and publisher now target the owner's renamed public
repository by its unchanged ID, name and URL. Older extracted launchers still
contain the earlier private-repository check. No validated new build has been
published, so the change is not yet available through their update menu.


## Durable job queue

The bot records a job in a local SQLite journal before putting it on the worker
queue. On restart, queued and interrupted jobs are requeued in their original
order. A claimed job cannot be claimed a second time until recovery. The journal
entry is removed after the worker finishes, including cancellation or a
reported failure. An atomic running marker carries the most recent job data.
The managed worker's drain still waits for the queue. The journal stores
request text, subject names and media identifiers locally.

Restart repeats the entire job rather than resuming individual stages. A
crash after Telegram delivery but before completion is recorded can deliver
the same job twice. The updated supervisor advances the Telegram offset after ordinary
updates return from the engine. A persistent accepted-update ledger suppresses
duplicate job submissions if the acknowledgement is lost. Incomplete albums and
pending option-only messages remain memory-backed.


## Preview delivery recovery

A failed preview upload is copied to a local outbox and retried by a separate
thread without rendering again. The outbox survives process restart, checks
the recipient is still authorized and uses a separate HTTP session. Retries
back off to at most one every 15 minutes. A success removes the journal row
and stored preview. The full-quality master stays in the edits folder.
The status command includes a pending-preview count. Disk or metadata errors
can still prevent a retry. The tests use simulated Telegram transport.


## Telegram handoff acknowledgement

For ordinary updates, the current supervisor saves the new offset after the
engine handles the update. The engine atomically records the bot ID, Telegram
update ID and queued job. Replaying the same update is idempotent even after
the job completes. Launcher control commands retain their existing handling.
The ledger contains bot IDs and update numbers, and grows with accepted jobs.
The tests simulate a lost worker acknowledgement after the job was saved.

This protection requires both updated launcher and engine. Incomplete albums,
option-only messages and legacy engines still have separate recovery gaps.
An update that the handler explicitly rejects can be acknowledged without
a job. Telegram upload acknowledgement loss can still cause duplicate video.


## General subject names and generated text

Person names are no longer hardcoded as category or preset shortcuts. A legacy
named style remains available only through an explicit preset. When metadata
or the local model is unavailable, the editor falls back to general footage
and soundtrack analysis. Moment-role planning uses subject evidence
instead of inferring football solely from the velocity preset. Unknown
subjects use general motion-based roles.

Generated intro text, captions and hashtags pass field, length and link checks.
Numbers must occur in the subject or transcript. The prompt asks the local
model not to invent facts. Validated text is reused across candidates after
rechecking against the current source transcript. This avoids an additional
model call. These safeguards cannot verify nonnumeric claims or establish that
a transcript is correct.

## Windows prerequisites development checkpoint

A WinGet bootstrap installs missing external tools and checks executables.
Managed Python environments and model downloads remain the launcher's job.
Unit tests simulate package installation and failures on Linux. No Windows
installer, driver, GPU, actual downloads or live Telegram test was performed.
The managed launcher still selects published builds, not the v10 branch.

## Candidate recovery development checkpoint

Failed candidate renders or inspections are recorded and remaining candidates
are attempted. Completed candidates remain eligible even if another fails.
An optional transition repair that fails retains the original render. Explicit
cancellation still propagates. This does not add checkpointed stage resume or
establish that the retained candidate meets the user's creative goal.

## Local v10 pilot

The foreground start_v10.bat uses a verified local source copy, the same launcher and worker locks, existing pairing and data, and its own runtime record. It leaves published version pins alone and disables version switching during pilot operation. Run pilot.py --check for a synthetic render before pairing.

## Core source evidence (development checkpoint)

Source-level AI and aggregate quality judgments no longer eliminate potentially
usable windows. Distinct sources remain eligible; only byte-identical copies
are consolidated. A trial records numeric input IDs, quality and group advice,
selection status and selected shot counts. Identity-verified treatments reject
missing/out-of-bounds observations and unsafe neighbor extensions. The final
planned source windows are checked again before rendering and after repairs.
An optional failed shot repair restores the completed candidate. This is
conservative eligibility, not proof of actual identity or artistic merit.

## Grounded narrative direction (development checkpoint)

For suitable original montages, the local director sees up to twelve numbered
candidate source frames with measured motion and shot eligibility. It selects a
hook, payoff (at a measured musical drop or strong interior slot), and resolution.
Selections must use distinct eligible IDs and chronological order within a clip.
The assignment reserves those source moments, avoids accidental displacement,
and tracks which anchors actually survive review and rendering. Defect repair
remains higher priority than preserving a weak anchor. Invalid or unavailable
model output uses the existing role planner. The judge receives actual anchor
retention as context, not a quality score. No live local-model or human preference
validation has been done.

## Reference index checkpoint
A private SQLite index stores canonical source IDs, title/style terms, creator
and engagement metadata, and compact visual/audio technique summaries. Research
expands across a rotating set of genres, retrieves relevant creator-diverse
examples, and remembers measured profiles separately from discovered metadata.
Authorized local files are content-hash indexed without copying; public
reference sampling requires explicit reuse metadata, strictly video-only
formats, bounded temporary memory and time. No external reference soundtrack
is fetched. Local audiovisual measurements can include audio timing.
The director receives measured techniques, not video files or inferred audio.
A 5,004-record synthetic exercise and mocked discovery are tested; the actual
live catalog, creator normalization, quality labels and reference license
metadata are not independently validated.
The existing study and teaching link paths also use metadata-first indexing and
at most four permitted silent samples per run rather than downloading a large
audiovisual batch. Explicit teaching is a preference signal, not fabricated
popularity. Relevant measured style contributes to the owner's learned taste
instead of permanently locking the editor to the first examples.

The Windows narrative test exposed a repeat repair losing a resolution
anchor on hue-only variations of one synthetic texture. The repeat-pair
repair now prefers an unanchored counterpart where feasible, and the
director's visual shortlist includes distinct sources. Independent moving
patterns validate anchor retention. Windows retest is required. The owner's
December 24 publication instruction makes main a verified development mirror;
published builds remain immutable. Exact known development ranges preserve
the release publisher's fail-closed history checks.

## Authorized soundtrack selection checkpoint
Named requests resolve an exact recording from the owner-authorized local
library or uploaded audio. Automatic selection ranks metadata and musical
analysis, auditions a bounded diverse shortlist, evaluates section energy
against the requested treatment, avoids recent recordings, deduplicates
identical bytes and records all audition outcomes. Invalid or absent audio is
reported; a weak heuristic match is identified rather than silently discarded.
The render retains sample-level excerpt provenance and waveform verification.
No protected external audio is retrieved by soundtrack selection and there is
no oscillator-composed musical fallback. The automatic benchmark uses existing
nonmusical calibration pulses and a retimed copy in a disposable authorized
library. Actual creative music preference still needs real authorized inputs.
Remote footage acquisition now explicitly selects video-only streams and will
not fall back to muxed online recordings. Original dialogue and music can be
used from supplied or authorized local recordings. The synthetic timestamp
test verified source sample 150192 and zero-sample offset in both master and
preview; actual audio rights and creative song preference remain separate.

## Temporal critic and iterative revision checkpoint
The independent decoder now supplies each candidate's timecoded intra-shot
motion, detail, near-still fraction and nearby audio energy-onset offset. Cut
edges are excluded from internal-event measurement. A grayscale four-sample
temporal sheet reuses decoded QC frames; the color midpoint sheet remains
available for framing and grade. The director's second-order critic receives
both plus actual measured observations. Order-reversed voting and technical
rank eligibility remain mandatory; no audio hearing or full-motion comprehension
is claimed. It may propose a clean cut only at a measured decorated join.
The editor tests up to three repairs by default, accumulates only accepted
changes, retains earlier renders on rejection and verifies unchanged audio,
duration and no new defects. All attempted revisions and reasons are journaled.

## Source action timing checkpoint
Visual impulse detection removes widespread affine camera motion, rather than
only median translation. It discounts frame-border and isolated weak residuals,
does not invent acceleration through scene cuts or padded read boundaries,
and rejects measured cut-adjacent events. Non-ramp realignment must retain
verified identity and a clean source window. A decoded synthetic camera-only
control has no selected impulse, while a moving object retains an event near
its annotated stop. Real semantic action, small/occluded targets and varied
camera motion remain evaluation tasks.

## Motivated effects checkpoint
The alternative treatment gives the local creative director a bounded choice
of actual eligible shot-level techniques. It receives sampled source frames,
story phase, measured motion, timecoded musical hit evidence, present camera
and transition choices, and compact reference profiles. It may soften a
camera move, clean a join, restrain automatic flashes, place a punch only on
a strong measured accent or nominate a feasible layer reveal. Exact indices,
actions and reasons are validated. Source intervals and duration are unchanged;
explicit exclusions and template/dialogue/card protection remain. Reveal
nominations still require the existing projection/subject coverage check.
Changes happen before audio mixing, and baseline/alternative render and
decoded QC still compete. A controlled model fixture exercised an actual
directed camera move. Real taste and live Qwen output remain unverified.

## Durable stage checkpoint checkpoint
Journalled jobs now have a stable private work directory and atomic,
request/version-bound, hash-verified checkpoints for acquired sources,
completed master/preview, and delivery receipt. Native restart can skip
acquisition and/or rendering when exact artifacts still exist. A changed
request, engine manifest or file invalidates the checkpoint rather than
reusing stale work. Completed results can be delivered without running the
model again; already queued preview delivery is not re-enqueued. Recipient
authorization is checked again. Uncertain Telegram acknowledgement remains
at-least-once, not guaranteed exactly-once. A source from the user's local
input or verified library is never moved; only our temporary acquired clips
are copied for /again. Pending-job work is protected from age-based pruning.

## Deliberate rhythm contrast
Candidate-only rhythm shaping identifies uniform cut runs and selectively holds
through weaker accents, preserving actual cut times, phrase/section/drop
boundaries, build acceleration and deliberate even/flicker treatments.
The original candidate still competes; the critic receives the measured
duration distribution and the trial records each removed boundary.

## Matched preference protocol
The new offline evaluation module compares AI and independently authored human
edits using locked same-input briefs, paired playback, unique reviewer rosters,
and independent case-level preferences. This is separate from automated QC.
It changes no editor score and creates no votes; real study recruitment,
qualified human submissions and actual blinded ratings are still required.

## Temporal source grounding
A bounded alternate candidate now gathers three ordered, clean source frames
from diverse eligible moments. The local multimodal editor observes
preparation, culmination, reaction, resting detail or context; a payoff
requires an independently measured local-motion event near the middle frame.
Unknown, conflicting and malformed observations remain unclassified.
Validated roles are advisory boosts, not source exclusions; shot-level
identity and QC still apply. The selected payoff prefers corroborated
action timing when independently reproduced, and retention is separately
measured through revisions. Baseline direction remains available.

## Foreground-preserving layers
A nominated depth-focus or background-tone treatment is limited to one
eligible, otherwise clean person shot in the alternative. The renderer
checks the raw matte each frame, protects plausible foreground and feathered
edges, and uses background-only normalized convolution or subtle tone
separation. No stale alpha is reused. Insufficient, jumping, multi-subject
or interrupted mattes invalidate the entire treatment; any painted frames
are rerendered clean before candidate QC. A source change drops the
nomination. Rendered comparison controls passed; real matte quality and
viewer taste remain unverified.

## Job-scoped analysis reuse
The competition fingerprints authorized sources and uses a bounded in-memory
memo for raw video/audio analysis and successful transcription. Each trial
gets a pristine copy before any labels, identity scoring, window rejection or
story decisions; content changes invalidate the comparison and model asset
or settings changes require new analysis. Failed/empty ASR is retried.
The memo is cleared at competition exit; it never creates a persistent copy
of source data or embeddings. Restart recovery still uses verified stage
checkpoints and does not yet recover incomplete candidate renders.

## Intermediate candidate recovery
Durable queued edits can now recover completed candidate masters in addition
to acquired sources and the selected master/preview. The candidate record
is atomic, bounded JSON with exact authorized file hashes; no saved Python
objects, speech embeddings or audio copies. Restore requires the same
engine/request/options/source bytes and an unchanged currently authorized
soundtrack. The original source excerpt is re-decoded and must match its
hash; the independent video/audio critic reruns. Missing candidates render
normally; if the restored master wins, its unresumable optional repair
closure is not recreated. Actual controlled restart and rejection tests
passed; a physical crash and real Telegram/GPU still need validation.

## Searchable reference evidence
Measured local visual descriptions and renamed-file aliases now participate in
reference retrieval. The metadata and measured counts remain separate; only
relevant measured profiles influence numeric style priors. Bounded scans can
progress beyond failed files, and a formerly unlabelled profile can be enriched
when the local model becomes available. The model descriptions are advisory, not
verified identity labels. Actual supplied references and local model behavior
remain a target-PC pilot acceptance gate.

## Cloud-first real visual pilot
An isolated reproducible pilot measures actual silent local references and
uses genuine model replies with four independently selected source windows.
Sound effects disabled means they remain disabled even without music.
A no-audio engineering gate does not validate audio aesthetics, live Telegram,
GPU performance or human preference.

## Real cloud model milestone and story-safe repair
Verified genuine Qwen3-VL:4b-instruct responses and two independently decoded
real silent footage candidates on hosted CPU. The initial result had an
unresolved static opening and one alternate lost an intended story anchor
during repair. Story-safe bounded repair and reference-image labeling fixes
are now in development; independent viewer comparison, target GPU and
musical/Telegram validation remain separate.

## Anchor-preserving pacing repair

The actual story-safe repair checkpoint passed with all anchors retained in
both real renders, but a static opener remained. In the next checkpoint,
technical comparisons include measured frozen duration; bounded pacing
repair may trim a static tail and extend the following eligible source
window without changing total duration or sound. The feature is limited to
untimed, silent clean cuts to avoid altering music, dialogue or overlays.
The controlled real-render test passes; repeat the genuine model pilot.

## Curated reference expansion

An offline manifest-driven importer uses only explicitly reviewed video-only
masters, records source URL, attribution, rights, hash and sample windows,
and retains no media copies. Related curated visual summaries participate
in real reference retrieval, including model-observed content and measured
pacing. Larger works are sampled in three bounded sections, not purported
to have been watched in full. Actual hosted corpus measurements have been completed.

The reviewed seed currently contains fifteen actual sampled visual works,
not thousands of measured edits. Import is local and idempotent.
A larger, diverse corpus and held-out comparisons remain outstanding.

## Fit-layout diagnosis

The prior full actual model run still failed its static-opening gate.
Instrumented rendering traced movement loss to fit framing, not a held
source reader. A controlled real source replay validates anchor-preserving
linear retime with non-overlapping windows while retaining wide framing.
Full genuine model validation remains necessary; no change to music,
explicitly timed source material or narrative critic capability.

## Actual source-time story evidence

The full silent visual pilot passed the fit-motion repair. Story audit now
distinguishes planned window membership from retrieved native/interpolated
source-time samples and validates output phase order, including under
source-end time stretching. This validates execution of a chosen arc,
not semantic understanding, cropped-subject visibility or human preference.

### Source quality evidence separation

Limited moving area and persistent edge measurements are no longer
treated as proven UI or overlay defects. Source review records separate
quality advisories without letting ambiguous clues bias every source
window. Real NASA source excerpts and lower-resolution paired controls
verify the distinction. This does not claim semantic overlay detection.

### Reviewed visual breadth

The bundled library now contains 22 real measured visual works, including
seven newly measured creator works with actual Qwen subject descriptions.
The other inferred model technique claims were withheld, and insufficient
bounded-shot evidence yields no tempo prior. The exact source edition and
review provenance are retained without storing any source videos.
Measured retrieval excludes weak one-term matches when stronger evidence
exists. The remaining major gaps include much larger stylistic coverage,
valid musical timing evidence, and matched independent viewing tests.

- Closing-picture evidence: the exact real pregnancy excerpt retains its
  visible newborn moment (previous 7.75 s cutoff, observed black at 9.75 s).
  The creative director can inspect it without overriding clean-shot or
  identity gates. Semantic chronology and outcome selection remain unproven.

### Genre metadata discovery (standalone)

The separate discovery CLI supports 16 query buckets and an optional
official YouTube metadata-only search. It has no default credential,
stores no data from the online search, and imports only independently
permissioned non-API metadata into its own bounded local index. No new
measured profiles, media access, automatic director inputs, or creative
claims. See DISCOVERY.md for operation and limits.

## Whole-timeline anchor-source progression

After the grounded model plan and first edit review, the silent-montage path can choose an ordered set of nonoverlapping source windows near observed story-sheet pictures. The original source presentation order is irrelevant. Story anchors and output timings are immutable. Reader evidence from the actual render is checked after later repairs, and the trial report distinguishes a complete consistent sequence from a violation or missing evidence. No model or dependency changed.

## Explicit cohort diversity

Trusted measured registrations and checksum-validated seed imports accept an
optional stable source-group identifier. Related works remain in the measured
library; only style selection and general inspiration diversify by explicit
group. Existing ungrouped references remain independent potential vote units
without any assertion of statistical independence. No group is inferred from
titles, tags or creator resemblance, and no discovery-only data can set one.

## Optional semantic reference review

A real CPU text model improves first-match relevance and abstains on most
unsupported genre requests in a separate measured-metadata holdout. The
read-only explicit reviewer returns one provenance-bearing candidate or
abstains/unavailable. Discovery-only rows never enter its search; no model,
dependency, automatic style prior or media payload is added to the engine.
The FAISS scale comparison does not justify a runtime dependency. Separate
native Windows and true visual-semantic holdouts remain open.

## Additional numeric-only edited reference evidence

A successful reviewed video-only batch measured 14 source editions. Ten with observed cuts in sampled windows enter the seed; four remain held out, not classified as unedited whole works. The current inventory is 59 distinct measured works, 39 prior verified model content descriptions, 10 adequately bounded pacing profiles, two declared cohorts over six works, and 55 potential style votes including 53 ungrouped works. New numeric-only profiles contain no model inference, audio timing, dialogue or popularity claims. The original 49 records and frozen original22 semantic benchmark are preserved.

## Sole-source observed timestamp progression

The narrow chronology pass now also handles a single input with three strictly increasing, observed model anchors. It does not infer factual event order inside an authored film, alter an anchor or impose progression on nonlinear briefs or mixed repeated-source timelines. The independent decoded time-marker control reproduces and fixes a three-second backwards filler move while preserving all anchor samples and timings and a clean technical render.

## Boundary-aware source window eligibility

An actual measured clean candidate was hidden by a coarse final scene bin
marked solely for an exact cut after the window. The narrow fix preserves
exact marker provenance and recovers that observed picture for the
creative director; a matched actual interior-cut source, unknown evidence,
bad windows, stillness and wrong identity remain excluded.

## Known renderer-erased story anchors

Directed source-time evidence now distinguishes an actual reader sample
from the same sample replaced by a renderer strobe. The matched decoded
marker test proves that previously retained payoff evidence can disappear
entirely, and the corrected rank and repair guard no longer credit it.
The original source clock remains recorded. Effects outside intentionally
grounded moments are not suppressed, and visible in-tolerance neighbors
can support the anchor. Arbitrary semantic visibility remains unverified.

## Independent transition direction

Camera transitions now preserve direction separately at each end of a shot;
a downstream cut cannot overwrite the incoming half of an earlier whip.
Paired decoded silent masters verified both screen directions and unchanged
source times, with exact same-direction and hard/flash controls. Existing
single-direction plans remain compatible. See BENCHMARKS.md for measured
results and limits.

## Cut-safe fast retime shutter

Fast native-frame averaging stops at the latest unsupported temporal scene
boundary rather than dissolving unrelated source pictures. Actual decoded
constant-speed and ramp controls preserve their frame counts and native source
times, and remove the cross-cut mixture. Continuous motion and deliberate
rewind/stutter controls are unchanged; the existing DIS/RIFE interpolation
routes are not modified. See BENCHMARKS.md for evidence and limitations.

## Kinetic subtitle viewport

Potentially oversized positioned kinetic ASS captions are now measured with
the actual local font renderer and kept within the output canvas by minimal
translation or proportionate reduction. Explicit words, timing, emphasis and
safe positions remain intact. Conservative layout is retained if a bounded
probe is unavailable. Actual silent portrait/landscape encoded controls
recovered missing emphasized glyphs; classic caption generation is unchanged.
See BENCHMARKS.md for measured evidence and scope.

## Global visual effect clock

Global layers use the actual sequential output frame clock instead of
unquantized per-shot planned starts. Paired decoded silent masters verified
both lingering and prematurely removed one-frame overlay errors at fractional
joins, unchanged timed source samples and a byte-identical frame-aligned
control. Shot-local effects and retime decisions remain unchanged. See
BENCHMARKS.md for evidence and scope.

## Local thinking-capable model response reliability

Real isolated native 8B diagnostics exposed completion-budget exhaustion and
invalid final structure, not a CUDA or encoder failure. Explicit measured
style/story/tile schemas, useful first-token budget, bounded length retry,
final-only parsing, preserved partial tile observations and service/content
failure separation address those failure paths without model substitution.
Optional title failure cannot suppress subsequent creative direction.
See BENCHMARKS.md for actual synthetic response counts and limits. Full
creative pipeline reachability and independent preference still require
separate verification.

## Compact native story instruction

A real identical-card comparison on the installed 8B produced a validated
final story answer only after shortening the instruction, without changing
any image, candidate metadata, schema or independent eligibility checks.
Hosted/fixture story request recognition accepts both historical and compact
prefixes. The earlier native render still lost two requested source-time
anchors before rendering; measured response validity is separate from
retention and creative preference. See BENCHMARKS.md.

## Delivered preview feedback and creative fixes

Review branch review/feedback-delivery. New verified preview ratings use
the bot, chat and acknowledged message to resolve the exact trial. Registration
precedes upload so retries can be rated after restart. Recognized corrections
are bounded per chat and frozen at queue admission. Existing transition
statistics remain separate. Free-form notes do not retrain the local model.

The director can show all legal ID triples on its existing retry when the
menu has at most 16 choices. Larger menus are omitted to avoid truncation.
The story validator remains authoritative. The timeline reserves the drop
before secondary peaks. Short titles use duration-relative animation and
limit foreground occlusion. Full and single-person matte requests have
distinct cache keys.
