# Changelog

## 10.0-dev managed candidate identity

- Assign engine 10.0.0-dev and launcher/build 10.0-dev without changing
  bootstrap protocol 3, data schema 1, package bounds, existing version refs
  or owner settings. Publication remains subject to exact integrated gates;
  the version identity does not establish creative preference.

## v10 development checkpoint — landscape as the standard

- Default to 1920×1080 at 60 fps for new jobs and unqualified Auto jobs.
- Preserve explicit saved/per-brief portrait choices. A deliberately selected
  portrait template controls aspect only in Auto; reference research and
  generated learned-style templates cannot override it.
- Expose the same format choice in Telegram and the CLI. Verified actual
  silent 1920×1080 and 1080×1920 H.264 outputs: each 180 decoded frames at
  60 fps with identical silent decoded audio. Controlled visuals and plan;
  this is a format regression test, not a human preference result.

## v10 development checkpoint: matched human panel

Preregister distinct rehearsal and human-panel modes. Reject confounded genre/editor allocations before rendering, report per-editor wins, reviewer agreement and side preference, and reject silent tracks in sound cases. No human preference result is implied.

## v10 development checkpoint — verify actual sampled narrative anchors

- Record nearest logical source samples during rendering rather than crediting nominal source ranges alone.
- Reject missing or reversed directed story phases and protect sampled anchors through shot and transition revisions.
- Verify original and reversed source-time order against independently decoded frames of reviewed silent visual works.

## v10 development checkpoint — preserve wide composition during motion repair

- Try a bounded fit-layout retime for an independently flagged, silent establishing hook with a retained anchor.
- Preserve source framing, exact anchor timestamp and shot duration; move at most one eligible unanchored same-scene window to prevent re-use.
- Reject the repair unless decoded quality improves, the affected freeze disappears and retained story evidence survives.

## v10 development checkpoint — seven additional creator-authored visual references

- Add seven measured silent short films, animation and travel works, bringing the seed to fifteen distinct works.
- Preserve all existing profiles and omit unverified descriptions or pacing.

## v10 development checkpoint — diversified compact visual reference seed

- Bundle eight distinct measured works, including four new travel, nature, transformation and visual-storytelling references.
- Retain valid model observations for two new works and explicitly mark the other two as numeric-only, with separate source-matched provenance.
- Preserve existing records during seed upgrades and distinguish observed holds from validated pacing.

## v10 development checkpoint — evidence-aware reference pacing

- Distinguish inter-cut shot durations from window-edge holds and count actual detected cuts.
- Require at least three bounded intervals spanning half the inspected footage before adapting shot pace.
- Keep legacy curated visual descriptions and palettes while abstaining on their unverified pace, without changing user databases.

## v10 development checkpoint — subject names and generated titles

- Stop interpreting a person's name as a preset command and remove automatic person-name category shortcuts.
- Validate optional model-generated title fields and reject unsupported numeric claims.
- Reuse the validated text across candidate renders.
- Choose moment roles from subject evidence instead of the selected visual preset.

## v10 development checkpoint — Telegram handoff

- Advance the supervisor offset after an ordinary update has reached the engine.
- Persist the bot and update IDs atomically with the queued job to suppress replayed submissions.
- Keep existing launcher control-command behavior.

## v10 development checkpoint — preview retry

- Save failed Telegram previews locally and retry with bounded backoff.
- Keep retry traffic separate from the render worker and check recipient authorization.
- Show pending preview count in status.

## v10 development checkpoint — durable queue

- Persist accepted edit and study jobs before enqueueing and restore unfinished jobs on startup.
- Claim jobs once per worker run and record completion after the job returns.
- Preserve the latest crash marker atomically and report queue storage errors.

## v10 development checkpoint — subject and creative direction

- Apply validated local-model style suggestions to unspecified settings and reuse them across candidates.
- Preserve user choices and reject invalid or duplicate model frame labels.
- Separate a trailing description from a subject only after two matching local-model answers.
- Default short-form jobs to portrait and preserve explicit formats.
- Distinguish non-person subjects, mark unverified matches and retain uninspected sources.
- Point updater and publication checks at the renamed repository and allow its authorized public visibility.

## v10 development checkpoint — failed candidate recovery

- Keep an already completed candidate if a later render or inspection fails. Record the failed attempt and report it in progress. Cancellation still stops the job.

## v10 development checkpoint — shot repair

- Preserve the original render when a repair introduces new detected defects or does not improve the measured result.

## v10 development checkpoint — subject context, rhythm and review

- Remove the D1 artist shortcut. Use occupation and distinct title votes before soundtrack hints.
- Reject sustained note onsets during fast cut refinement. Match music words at word boundaries.
- Require visual agreement after reversing candidate order and expose review status in history.
- Add opt-in resource measurements for an isolated, generated replay.

## v10 development checkpoint — Telegram briefs

- Separate names from style requests and protect literal names with subject quotes.
- Honor mixed styles and effect exclusions through render retries. Keep song offsets intact.
- Record the actual preset and palette for each candidate in trial history.

## v10 development checkpoint — adaptive framing

- Compare the original camera with two pullback sizes using the same subject
  and timing. Show the choice and reason in local history.
- Stop the portrait tracker at the shot boundary. Recover slow, sustained
  movement in narrow crops while rejecting single-frame jumps.
- Add fixed-shot render controls and optional trial capture for offline
  Telegram replay. The 9.40 launcher and release channels are unchanged.

**9.31 Windows startup** — Extract the complete ZIP first. For first use, double-click `setup_editor_bot.bat`. It starts the editor after successful pairing. If already configured, use `start_editor_bot.bat`. Errors stay visible for two minutes when opened from Explorer. For persistent output, type cmd in the folder address bar, press Enter and run `start_editor_bot.bat`. Keep tokens and pairing codes private.

## 9.26.0-dev

- Added alternative pickup timing, measurement of rendered transitions against decoded attacks, and one bounded trial of a simpler cut with regression checks.
- Added local original scores, subject-based input matching, selected-excerpt verification and degraded delivery warnings. Automatic music no longer assumes trending uploads are cleared for synchronization.
- Removed the shortest-stream cutoff from master encoding. Added an independent 239-frame regression fixture and disabled synthetic duplicate frames in QC decoding.
- Preserved prior releases and held-out evidence.

## 9.25.0-dev

- Score four opening samples and compare the exit with the next shot. Skip the automatic fade on immediate attacks in eligible fast montages.
- Refine cut positions against measured attacks, keep supported final cuts and limit transition overlap and flash intensity.
- Record incoming transition parameters in existing trial history. Added offline Telegram replays, generated fixtures, engineering measurements, frozen case manifests and blind ballot tooling. The Windows launcher is unchanged.

## 9.24.0-dev

- Replaced credential-bearing launcher and removed executable chat updates, rollback commands and browser-cookie access. Disabled public HQ links by default.
- Added sequential candidate renders, structured local direction, visual tie-breaking, decoded technical checks, SQLite history and a local dashboard.
- Fixed per-shot rounding drift and added bounded optical-flow event anchoring on eligible speed ramps.
- Added startup diagnostics, model manifest and blob verification, optional licensed asset retrieval, controlled timing tests, reference evaluation and synthetic pipeline regression.

## 9.23.0 intake

Original Python editor, Windows launcher and reference feature database preserved privately.

## 9.27 managed updates

Added managed install, numeric latest selection, exact pinning, offline cached launch, doctor and rollback. Corrected remote tree verification and added package compatibility checks. Rendering behavior is unchanged from 9.26.

## Publication tooling after 9.27

Added atomic publication to main and an immutable version branch in the release command. The tooling branch leaves all 9.27 runtime files unchanged.

## 9.28 installation recovery

Preserve unfinished unregistered installations under the launcher lock, report setup stages and distinguish access failures from installation errors. Existing users need the new extracted launcher to get these fixes.

## 9.29 Telegram supervisor

Added a stable supervisor for automatic startup and Telegram-only changes, a separate setup action, Windows current-user DPAPI storage, replay protection and a queue drain before worker replacement. Bumped bootstrap protocol to 2.

## 9.30 Windows installation and startup

Repaired Windows GPU wheel selection, separated speech and editor environments and removed duplicate OpenCV packages. Added installation import and provider checks, seven-stage progress, quiet-operation heartbeats and bounded diagnostic output. Bootstrap protocol 3 requires a fresh launcher extraction.

## 9.32 Windows speech repair

The Windows CTranslate2 4.6.0 import uses pkg_resources. In an isolated test of that import block from the Windows wheel, setuptools 84.2.1 failed and 80.9.0 passed. Pin 80.9.0 in the speech environment. Keep real voice detection mandatory and identify import and inference failures separately. Windows native execution remains unverified. If already paired, launch the extracted 9.32 start_editor_bot.bat directly. Earlier unpinned speech environments may still fail.

## 9.33 song picker

Added automatic song discovery, context and section ranking, recent-track penalties, cache validation, Telegram selection details and adaptive original arrangements. Named music and uploads keep priority.

## 9.34 song timing and Telegram progress

Named and uploaded songs default to section ranking. Exact millisecond input, saved offsets, bounds errors, signed delay checks and limiter compensation. Protected the worker against Windows console encoding errors. Added elapsed time, search steps and independent Telegram progress updates.

## 9.35 Windows administrator launch

The local Windows launcher requests standard UAC elevation before starting the supervisor. Existing installations require the new extracted launcher. Tests simulate the Windows API, cancellation, reentry, profile mismatch and paths containing spaces. Native UAC and DPAPI access after elevation require Windows validation. Elevated processes have broader access to the PC.

## 9.36 console pause protection

Extract the full 9.36 ZIP once and use its start_editor_bot.bat. Engine updates leave the launcher unchanged. Normal and elevated Windows launches disable QuickEdit for the session, restore the original console mode on exit and send progress to a separate thread. A paused display may skip older messages. Use /status in Telegram to check the current step. The worker and installer subprocesses run without an attached console. Pairing remains interactive.

## 9.37 background operation and model recovery

Start the Windows supervisor with CREATE_NO_WINDOW and disconnected standard streams. Add /stopbot, /diagnostics, model verification progress, recovery without Qwen and source locations for unhandled failures.

## 9.38 Ollama manifest compatibility

Follow Ollama's active manifests-v2/ollama.com path before legacy names. A compatibility anchor can differ from the API digest. Keep existing pins, check the selected manifest and verify local child manifests and layer contents. Test fixtures cover different legacy and active bytes, a corrupt layer, and missing or modified referenced manifests. Native Qwen inference remains unverified. A 9.37 launcher can update the engine without replacement. Check /versions and /diagnostics after a new edit.

## 9.39 FFmpeg frame decode compatibility

Fix the post-render quality check stopping with CalledProcessError in the frame decode. The decode now asks FFmpeg for every frame with -fps_mode passthrough and falls back to -vsync 0 only when an FFmpeg build rejects the first option, so both older and newer FFmpeg releases work. Other FFmpeg failures are still raised unchanged. The 9.38 launcher is unchanged and can update the engine without replacement. Tests cover both option names, a real decode that keeps every frame, and an unrelated decode error that is not retried. A genuine decode error in a rendered file would still stop the edit, and the cause on the affected PC remains unconfirmed.

## 9.40 status window

The window opened by start_editor_bot.bat stays visible as a read-only status window. The supervisor still runs hidden without a console. It only updates memory. A separate daemon thread writes a bounded launcher-status.json snapshot in the versions folder every 1.5 seconds and swallows its own errors. The window reads that file, never takes the launcher lock and never contacts Telegram. Text selection, Pause, Ctrl+C or closing the window can only affect the window. Reopening the window while the bot runs needs no administrator prompt. Windows lock files are now unlocked explicitly before their handle closes.

## v10 development checkpoint — V1

- Follow a persistent foreground object through short obstructions and reuse
  scene tracks for fast cuts. Preserve the face-prior path on short shots.
- Add Transit, a generated driving sequence with frame annotations, decoded
  crop registration and a plain-text Telegram replay.

## Windows prerequisites development checkpoint

- Add an explicit WinGet bootstrap for Python and external editor tools.
- Check availability, skip working programs and report incomplete installation.
- Keep Python package provisioning and model downloads in the managed launcher.

## Candidate recovery development checkpoint

- Attempt remaining candidates after a failed render or inspection and keep an
  indexed record of every failure.
- Keep an inspected original when an optional transition repair fails.

## Local v10 pilot

Added start_v10.bat for running the extracted development source without GitHub release lookup. Existing managed startup remains available.

### v10 core source evidence checkpoint
- Preserve uncertain and mixed-quality sources for shot-level evaluation.
- Audit original input IDs, byte-identical duplicates and final shot usage.
- Prevent unchecked neighbor extensions and validate verified identity after
  planning and repair. Keep a completed render if optional repair fails.

### v10 grounded narrative direction checkpoint
- Direct hooks, payoffs and resolutions from eligible numbered source frames.
- Preserve story anchors through assignment, clip timing and optional review;
  report actual retention after render.
- Evaluate the real renderer with a controlled director reply.

### v10 reference index checkpoint
- Replace global averaging of previously watched edits with relevant, diverse
  metadata and measured technique retrieval.
- Index local authorized references by content hash without retaining copies.
- Bound visual-only permitted reference sampling and store only compact metrics.
- Give the director measured technique profiles and distinguish cross-style
  examples from brief matches.

### v10 narrative repair and main checkpoint policy
- Preserve narrative anchors during repeat repair when an unanchored counterpart
  can resolve the defect. Keep hard QC and audit pre/post repair retention.
- Give diverse sources a fair first look and test independent moving patterns.
- Mirror tested development checkpoints onto main. Release publisher accepts
  only explicitly recorded, exact verified first-parent development ranges.

### v10 authorized soundtrack direction
- Resolve exact authorized local recordings; refuse missing or ambiguous names.
- Audition relevant and exploratory existing tracks, rank excerpts against
  emotional energy and phrase timing, record reasons and confidence.
- Preserve exact source samples; remove external audio downloader and musical
  synthesis fallback. No available recording means an explicit missing-music
  status rather than fabricated replacement.

### v10 temporal critic and cumulative revision
- Timecoded decoded-output motion and nearby audio-onset evidence, with cut
  edges excluded and no alignment fabricated for silence.
- Reuse decoded frames to show temporal samples alongside color contact sheets.
- Validate a model's targeted transition repair recommendation. Compare and
  retain up to three cumulative improvements without replacing earlier good
  renders on rejection.

### v10 source-action timing checkpoint
- Robust distributed affine camera compensation and residual motion support.
- Reject cut-adjacent, boundary and isolated weak flow artifacts before sync.
- Require identity and source-window cleanliness after non-ramp alignment.

### v10 motivated effects
- Give the alternative creative treatment grounded shot-level camera,
  transition and effect options using sampled footage and reference evidence.
- Validate a maximum of three specific changes and keep the baseline candidate.
- Allow a nominated existing composition only where the measured event and
  framing safeguards permit it. Do not invent timing or bypass exclusions.

### v10 durable stage recovery
- Stable per-job work directories and atomic source/render/delivery checkpoints.
- Verify request fingerprint, engine snapshot and artifact hashes before reuse.
- Resume completed render or verified acquisition rather than redoing it.
- Recheck recipient permission and avoid duplicating a queued preview.
- Preserve original local/verified library footage; safely retain temporary
  sources for /again. Fix metadata-only reference caption and missing audio.

## v10 development checkpoint — rhythmic contrast
- Offer bounded, measured holds instead of mechanically uniform beat cuts.
- Protect structural accents and retain the unmodified comparison candidate.
- Record duration diversity and deliberate holds in the candidate ledger.

## v10 development checkpoint — matched human preference validation
- Preregister exact build, independent briefs, source hashes and reviewer roster.
- Validate portrait/landscape masters and decoded cadence; blind two-way playback.
- Seal mappings, reject mismatched inputs and incomplete preference conclusions,
  and calculate a conservative case-level statistical gate across genres.

## v10 development checkpoint — temporal action grounding
- Sample ordered before/middle/after source frames for a bounded alternative.
- Require measured local events for claimed action payoffs; reject camera-only
  and ambiguous payoff observations.
- Use advisory role choices in shot planning and retain the evidence ledger.

## v10 development checkpoint — foreground-preserving layered effects
- Ground depth focus and background tone in eligible shot-specific direction.
- Restrict effects to background with conservative soft subject protection;
  exclude foreground colors from blur and avoid incompatible effect stacking.
- Rerender clean if the frame-local matte becomes missing, unstable or useless.

## v10 development checkpoint — job-scoped source analysis reuse
- Share verified raw decoded source measurements between alternative cuts;
  keep candidate-specific identity, labels and shot scoring independent.
- Reuse successful speech observations without sharing mutable state.
- Reject changed source bytes, invalidate settings/asset changes and bound RAM.

## v10 development checkpoint — intermediate candidate restart recovery
- Save complete candidates bound to exact request, engine, source, settings,
  and authorized soundtrack bytes before comparing alternatives.
- Re-decode saved candidates and verify their original soundtrack excerpts.
- Resume missing alternatives, rebuild preview, and explicitly disclose
  unavailable optional live repair state rather than executing saved code.

## v10 development checkpoint — searchable local reference evidence
- Index compact local visual descriptions and aliases in addition to original
  filenames; migrate existing measured profiles without decoding sources again.
- Revisit previously unlabelled profiles when the vision model is available;
  retain good numeric evidence if that enrichment fails.
- Rotate bounded ingestion attempts to avoid starvation by unreadable files.

## v10 development checkpoint — real-model visual pilot
- Respect the sound-effect switch when no music is present.
- Make reference criticism evidence-based rather than assume popularity or quality.
- Add an isolated, genuine local-model pilot for explicitly authorized silent real footage.

- Skip redundant reference redecodes while the local vision circuit is paused.
- Record failed reference gates without aborting independent render evidence.

## v10 development checkpoint — story-safe decoded repair
- Remove diagnostic labels from reference images and distinguish tile timing
  metadata from video captions.
- Prefer anchor-preserving sustained-motion windows and try repairs separately.
- Reject any repair that loses a retained story event or measured impulse.
- Preserve intended silence during visual comparison and repair; prioritize
  retained story evidence when technical integrity is equal.

### Static-tail pacing and defect severity (development)

- Record actual frozen duration as well as affected shot counts; accept
  independently measured partial improvements only with no new/worsened faults.
- For clean, linear untimed silent shots, test an earlier cut that preserves
  the story anchor and the next shot's source-time mapping. Verify the
  expanded source window and restore the original if QC is not better.
- Correct obsolete documentation about automatic soundtrack synthesis.

### Curated visual-only references (development)

- Import reviewed silent video files with provenance and one record per
  source hash. Measure bounded start/middle/end windows for longer works,
  rather than silently treating opening footage as an entire edit.
- Give the local model a single diagnostic grid with actual source times.
  Reuse compact technique summaries after the original temporary files
  are removed. Distinguish sparse visual evidence from full-work or audio evidence.

- Bundle four independently measured, public silent visual reference profiles
  with provenance. The CLI and Telegram engine import missing profiles
  once into their selected data directory, without downloading source media
  or replacing an existing reference record.

### Source-quality evidence (development)

- Do not silently downgrade useful source windows because still scenery
  resembles a screen recording in a motion heuristic, or persistent
  scenery edges resemble an overlay. Surface observations separately.
- Keep measured physical quality penalties and test real same-source
  lower-resolution controls.

### Expanded creator reference library and precise relevance (development)

- Add seven independently measured silent visual works across travel,
  showreel, food, action and wildlife; keep 22 compact unique works.
- Store actual visual-model subject descriptions only when contact-sheet
  results do not reliably distinguish real editing structure.
- Exclude incidental one-term overlaps from a stronger measured brief
  match, preventing unrelated examples from altering the style prior.

- V10 development: distinguish genuinely near-black terminal footage from
  quiet or dark closing pictures; expose eligible closing moments to the
  story director without forcing a selection. The real family-story pilot
  exposed accidental removal of a visible newborn reveal. Invalidate raw
  analysis memo configurations from before this change.

- V10 development: added a standalone, genre-specific public metadata
  discovery CLI. Offline permissioned records and temporary official
  API searches never enter measured-reference or music/style priors.

## v10 development checkpoint: keep connective shots in intended order

For explicitly chronological silent requests, use the three grounded model anchor sources to constrain the entire edit, not just its three named moments. The editor keeps the cut schedule and anchors, moves only eligible filler, and leaves nonlinear briefs alone. Render verification records compact source-reader measurements for every shot. Unknown evidence is not a pass.

## v10 development checkpoint: balance explicitly related measured references

- Preserve individual measured source counts and searchability. Only a
  reviewed optional source-group slug supplied at measurement/import can
  combine related works for style-prior voting.
- Select one best-ranked profile per explicitly grouped event. General
  inspiration cannot reintroduce siblings of a selected group. Keep existing
  creator caps and all ungrouped behavior.
- Report distinct measured works, explicit cohorts, grouped/ungrouped work
  counts and potential vote units without treating discovery rows as evidence.

## v10 development checkpoint: optional semantic reference review

- Compare exact lexical and locally embedded metadata on fixed paraphrase
  and absent-subject queries. Preserve measured-vs-discovery separation and
  explicit abstention.
- Supply a review-only command with validated model/tokenizer hashes and
  read-only measured-index access. No automatic style changes or weights
  bundled. Benchmark exact vector search before choosing dependencies.

## v10 development checkpoint: additional measured visual edits

- Admit ten additional creator-reviewed, genuinely video-only works with observed internal cuts from a 14-source successful numeric-only run; hold four zero-cut sample records outside the edit library.
- Preserve 49 previous records, use the Mahema Productions cohort, and enforce bounded pace eligibility without synthetic audio or model descriptions.
- Verify exact title retrieval, unchanged negative controls, cohort counts and the frozen original22 semantic lexical control.

## v10 development checkpoint: strict chronology within a sole source

- Admit the explicitly chronological, untimed silent one-input case only when three grounded source timestamps strictly increase.
- Reuse the bounded nonoverlapping source-window planner and actual reader audit; preserve immutable anchors, shot clocks and nonlinear treatments.
- Measure the decoded source marker in correct, reversed, fixed and intentional nonlinear controls, with identical silence and clean mechanical QC.

## v10 development checkpoint: avoid false source-window exclusions

- Preserve provenance distinguishing coarse observations from bins added
  solely by exact cut timestamps.
- Correct a trailing partial-bin penalty only when its verified exact cut
  lies wholly outside the queried time window; keep all other exclusions.
- Verify matched actual decoded silent sources and observed grounded
  storyboard cards, including the legitimate interior-cut control.

## v10 development checkpoint: distinguish sampled anchors from erased output

- Record nearest raw source sample independently of a known renderer
  full-picture strobe replacement.
- Do not credit an anchor or measured impulse if its only in-tolerance
  samples were erased; keep intentional effects and visible neighboring
  samples eligible.
- Validate on matched actual decoded marker controls and protect visible
  story evidence through rank and repair acceptance.
