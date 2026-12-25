# Proposed audiovisual semantic assessor: preregistration, not implemented

Scope: independent preference over actual rendered audio and continuous picture,
using only existing user-supplied or expressly authorized local recordings and
footage. This is a future research/acceptance protocol, not an installed model,
a release feature, an inference result, or evidence of better-than-human editing.
No acquisition, composition, generated benchmark audio, actual media processing,
model download or participant recruitment was performed for this document.

## Why this is the next quality gate

Read-only review of published parent `6a4a298954157c5811c3aacd4762dfee8e212512`
and its subsequent staged automatic-soundtrack-rescue candidate (review commit
`6d0a7991a95b7f43c1ce31866ac78f5bedb40ee9`) found these limits:

- `editor_ai.py:_ai_payload` accepts text/images. `studio/competition.py:
  comparison_material,compare_material,evidence` offers sparse ordered decoded
  picture samples, near-onset motion observations and join counts. The prompt
  explicitly forbids inferring audio/full motion; identical visual material
  abstains before examining audio measurements.
- `studio/critic.py:watch,motion_evidence` measures 10 ms RMS increases,
  transition/detail changes and nearby gray-motion peaks, not the meaning
  of music, sung phrases or deliberate audiovisual anticipation.
  `studio/score.py:verify` independently checks sampled waveform provenance,
  not taste. `editor_ai.py:music_structure` uses bar/downbeat/energy heuristics;
  `section_context` and `studio/sections.py:evidence` can optionally use
  timed lyric-line IDs/brief matches during planning. This is useful, but it
  does not listen to the finished edit and verify phrase/emotional cohesion.
- The inspected seed contains 68 measured visual works (58 model-observed
  descriptions), **zero** profile fields for BPM, beat, sync, audio, music
  or phrase. Visual histogram hits are not audio evidence.
- `studio/picker.py:audition,pick` ranks distinct authorized recording bytes
  and legal excerpts using local measurements, metadata and freshness.
  `studio/competition.py:compete` then binds the provisional winner's
  recording/start/sample interval as soon as the first master exists, before
  the next visual candidate. `same_locked_excerpt` rejects a different
  restored/fresh candidate and the verified excerpt clock retains exact output
  length. This is correct for explicit choices and controlled same-music visual
  comparisons. It is not a joint automatic search for the strongest soundtrack
  and visual treatment. The automatic-rescue review only permits a different
  recording after a measured required soundtrack fails verification, not when
  the first valid soundtrack is artistically weaker. Its cross-recording
  comparison is explicitly technical-only.

Static counterexample/control: in an automatic job, two distinct authorized
recordings have full legal intervals and verified exports at the same duration;
first-ranked A is valid, while B fits a later planned emotional reveal better.
The second render receives A's explicit `music_path` and `_locked_start`,
so B cannot be rendered/compared; current visual review cannot establish the
preference even if both audio-only variants exist. This is a search-space
limitation, not a measured real-musical failure or permission to defeat locks.
For an expressly named recording/start or uploaded file, that same lock is
necessary and the control must continue to reject replacement/relocation.

## Minimal interface and admission

Future optional local read-only operation:

```
assess_pair(A, B, brief, policy) -> assessment_receipt
```

A and B refer to exact retained rendered masters under opaque randomized labels:
private local path, master SHA256, decoded frame count and rational fps/timebase,
audio sample count and sample-rate/timebase, decoded audio-to-picture origin,
selected authorized recording SHA256/excerpt SHA256/start_sample/samples,
source-clock/story receipts, declared audio intent, and existing QC outcomes.
Maintain raw technical facts separately from semantic opinions. Recheck
bytes/clocks immediately before and after the operation. Missing or ambiguous
provenance, changed media, wrong case or invalid hard gate means no preference.

Policy is a sealed record of authorized inputs and explicit choices: automatic,
named/owner-supplied recording, selected start/timestamp, template/clip sound,
source-only, silence, committed winner lock, required narrative/dialogue, length
and format. Explicit owner recording, start/time, original/source sound and
silence may never be overridden. A named best-part request may examine legal
intervals of that same recording only, before committing one exact interval;
never substitute a different recording.

Admission requires an actually tested backend capable of consuming synchronized
real audio **and time-contiguous picture** from the full rendered master. Input
the delivered mix as it is, including silence, dynamics and dialogue, not just
spectrograms, isolated images or transcripts. Verify full original frame/sample
coverage and timestamp mapping, disclose every backend transformation and
cross-window continuity limitation. Merely feeding all frames to a backend
which discards them, or stateless chunks without supported context across a
phrase, does not establish full-edit audiovisual judgment. Unsupported scopes
must abstain. No named model is presumed to support this interface or hardware.

Receipt, compact and local:

- backend/model immutable digest, reviewed license, configuration and exact
  authorized candidate receipts; coverage, exact processed clock and observed
  limitations; no private paths, raw audio, lyric text or media in public logs;
- `winner: A | B | null`; each of phrase continuity, emotional fit,
  actual action/payoff, dialogue clarity and arc resolution classified
  `A | B | tie | unobserved`;
- bounded relative evidence references with candidate ID, integer start/end
  frames and samples, observed reason, confidence scope and abstention code;
- raw model confidence is not calibrated confidence. Report calibration
  corpus/version, eligible independent case count, agreement count, confidence
  interval and held-out coverage for the applicable contrast/genre. No
  calibrated claim with missing or insufficient evidence.

Verify every evidence span against the actual candidate clock; ambiguous or
out-of-scope events cannot become facts. Repeat comparison in both presentation
orders; reverse-inconsistent, tie, unsupported, corrupted, unavailable,
budget-exceeded or inadequately calibrated result abstains and retains the
existing validated technical leader. Reversal is an order-sensitivity check,
not two independent judges. Hard provenance, signal, story, explicit user
intent, duration and technical gates always precede preference. No semantic
receipt may override them, generate music or repair an unauthorized source.

### Resource policy: 12 GB VRAM / 16 GB system RAM

Run local capability/available-memory checks on approved already provisioned
assets; no weights download, external audio fetch or cloud transfer of media.
Use a sequential model phase after render/other owned inference work, bounded
contiguous frame/sample queues with exact timestamps, stateful context where
validated, local temporary disk spool and cancellation cleanup. Never quietly
reduce quality, coverage, resolution, precision or context to fit memory.
Any alternative CPU/offload implementation must demonstrate the same required
capability and quality first. If full-evidence processing cannot fit measured
resources, report unavailable and retain the validated master; it remains an
unpassed semantic-quality gate. Measure peak actual host RAM, VRAM and elapsed
time on that hardware separately; do not infer them from the declared model size.

## Future automatic-only joint search (after assessor validation)

For a job where the owner delegated both recording and excerpt selection,
preregister a bounded audition of at least two distinct legal, independently
verified **existing** recording/interval candidates and two materially distinct
visual treatments, if available. Preserve source evidence, brief, length and
format and compare audio-only (same decoded picture) and visual-only
(same exact recording/excerpt and final decoded PCM) contrasts. Also judge
their joint full audiovisual edits; do not use unequal audio/visual inputs as
same-treatment proof. If there are insufficient valid alternatives, report
the actual search coverage; do not invent a track, force a poor alternative,
or weaken technical/rights checks.

Before the first commit of an automatic winner only, allow the validated
assessor to evaluate such eligible different authorized excerpts. Select by
hard gates then calibrated preference in the comparison window, preserving
the technical leader on abstention. Compare all eligible proposed treatments
under the same protocol; do not replace a confirmed winner via an isolated
order-dependent vote. Only after selecting the winner, lock its exact
recording, source sample interval and output frame clock for later repairs,
replays and previews. Existing explicit timestamp/start, owner-uploaded song,
template, source-only, silence and committed-lock controls remain unchanged.

## Preregistered validation, before any production preference override

1. Independently approve the rights and local authorized scope for every
   recording/clip, exact backend weights/license/runtime and data handling.
   Freeze a disjoint tuning set and 12 unseen independent source groups,
   four each in performance/rap, automotive/action and emotional narrative.
   Avoid reuse/near-duplicate leakage; do not publish audio/lyrics or private
   source material. Seal exact build/config, brief, source and recording
   hashes, actual 48 kHz sample intervals plus full decoded frame clocks.
   Annotate real beat/downbeat, phrase boundaries, meaningful sung/vocal
   events (local identifiers only), and visual action/payoff independently,
   using two trained annotators and adjudication of disagreement. Allow
   ambiguous/no-meter/no-phrase annotations; no generic grid as ground truth.

2. Create two matched contrasts per held-out group, using only existing
   authorized recordings/excerpts and authorized source edits:
   - **Audio-only:** exact same decoded picture, two valid existing song
     treatments or legal excerpts with similar playback loudness/format;
     meaningful phrase/emotional choice, including mid-phrase vs intact
     ending, and deliberate quiet build vs high energy where appropriate.
   - **Visual-only:** exact bit-identical decoded soundtrack/clock, same
     authorized source footage and narrative constraints, alternative
     payoff/phrase-conscious treatment versus ordinary beat-near editing.
     Include off-grid pickup/payoff, deliberate anticipation, variable
     tempo, dialogue and purposeful pauses. Do not equate closest hit or
     more flash/cuts with quality.
   - Controls: identical A/V under renamed metadata/reversed order, missing
     evidence, wrong audio clock/source, unintended silence, explicit
     song/start/committed lock, source-only/no-music controls. Duplicate
     evidence cannot win; invalid controls reject/abstain; legitimate
     no-music retains its intended silence or verified source sound.
   - Numeric evaluation remains distinct: optionally run the existing
     local-only `evaluation.audio_models` comparator with exact authorized
     file SHA256, start_sample, samples and local annotated times (existing
     50 ms one-to-one event tolerance). Record true peak, loudness, provenance,
     frame/sample clock and required narrative/identity integrity. These
     alone establish neither phrase fit nor audio-semantic reasoning.

3. Before opening held-out results, freeze backend, configuration, policy,
   calibration thresholds and axes. Obtain at least six genuine independent
   viewer/ listener judgments per contrast with balanced A/B vs B/A order,
   same playback display/volume, tie allowed, and no author/candidate labels.
   Rate phrase fit, emotion, deliberate visual payoff, dialogue clarity and
   overall. Keep case (not viewer votes, frame spans or overlapping pairs)
   as statistical unit. Use strict majority of all assigned viewers; a
   human tie, model abstention or no preference bit counts as non-agreement
   rather than excluding a difficult case.

4. Promotion criterion: at least 10 of 12 strict case-level agreements in
   **each** contrast family, strict majority within every genre, no
   invalid-control success or fabricated timestamp, no hard-gate regressions;
   report every result, coverage and case-level confidence interval. An
   agreement estimate applies only to the frozen tested scope, not universal
   taste or a probability of being correct on a new edit. The threshold is
   proposed in advance, not achieved. If fewer cases qualify or confidence
   cannot be calibrated, keep assessment research-only. Any future model,
   configuration or quality-changing transform requires fresh validation.

5. Separate product acceptance: `evaluation.matched` with 12 independent
   sounded cases, three crossed genres/three independently verified skilled
   editors, two editors per genre (two cases each), six fresh independent
   viewers per case (72), exact sealed masters/briefs/assets and packet
   bindings. Same authorized inputs and production constraints, 10/12 strict
   overall case wins (one-sided conditional sign p ≈ .0193) plus strict
   majority for each genre and each human editor; report sync/impact and
   uncertainty separately. The organizer must actually verify independence,
   expertise, rights, playback and source compliance beyond software hashes.
   This independent panel measures the owner's goal; the semantic-assessor
   calibration is not a substitute. No actual participants, votes, media or
   acceptance outcomes are asserted here.

No implementation or runtime/dependency changes are included. Keep this
protocol separate from the current frozen release and from numeric/silent
engineering regression evidence.
