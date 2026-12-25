# Creative opportunity loss audit — independent, review-only

Baseline: `e90f87a4cb1cf602af41906c316dc474f07965e6`, tree
`fa551075b97c0a249f7e3d960b4c75a0cb359406`. The current release fixes
test/docs portability separately; none of those changes affect this runtime
audit. No production code is changed here. The success bar in
`PROJECT_SPEC.md` is one autonomous Telegram brief → an original, polished
edit independently preferred in blind comparisons over expert human work.
An install pass, measured anchor retention, clean QC, novelty, model advice,
or a numeric rank is not that result. Quality is more important than a
fixed render count; overnight work is acceptable. Keep authorization,
identity, cancellation, exact required timing/song and recovery constraints.

This is a stage-by-stage audit of the actual decision chain, not a claim that
every possible defect or artistic choice is now known. **Observed decision
defects** below are reproducible; proposed improvements remain hypotheses
until independent actual outputs and held-out comparisons verify them.
No private media, protected music, model calls, or video encoding/decoding
were used for the new controls. The explicit local probe
`evaluation/creative_opportunity_probe.py` runs the existing functions
with authored in-memory grayscale sequences and declared numeric analysis
records (not actual source-measurement claims). Eight controls passed in
under one second, network attempts zero. A separate existing actual silent
decoded control corroborates the midpoint issue. Do not report the probe as
eight real edits or eight human votes.

## Priority 0: obey the complete request before optimizing anything

**Observed P4, P8.** Telegram worker `editor_ai.py:19386` stores only the
first 500 characters of the brief. Normal style context at 16177 and story
at 16400 narrow it to 300. Competition at `studio/competition.py:789–790`
also slices its story requirement input to 500. A full 584-character
controlled brief starts its explicit chronology instruction at character
546: actual `story_brief_requirements` returns both flags true on the
full text, both false on the production truncation. The retained original
job text does not rescue the discarded downstream instruction. Separately,
actual `director.explicit_chronology` (290–298) returns false on "Tell the
story in chronological order. No flashbacks.", because it treats any
flashback mention as a nonlinear veto. The positive chronology-only control
is true; positive nonlinear request remains recognized. The forbidden
flashback is not a request for one.

**Decisive test/fix:** one bounded, validated authoritative brief record
from the actual job; preserve all supported constraints/quoted spans and
negations without forcing oversized raw text into each model prompt.
Pass relevant exact constraints to acquisition, planning, effects,
audio, repair and final requirement comparison. Both a required suffix
beyond 300/500 and a positive chronology with a negative flashback should
be honored on a real authored order/reveal control. Preserve quoted
song/subject names, contradictory-order abstention, explicit nonlinear
options, privacy and prompt-injection isolation; never interpret media text
as user instructions. First fix syntax/grounding, then evaluate actual
creative outcomes. No inference provider is trusted merely for sounding
confident.

## 1. Source admission versus effective shot availability

- Good safeguards: `editor_ai.py:15818–15842,15959–15971,16033–16084`
  records source admission and keeps mixed/uncertain footage for window-level
  checks; unknown subject clusters, still similarity and weak whole-clip
  quality should not discard sources. Exact duplicate bytes can be skipped.
  Keep verified identity and clean-source boundaries; never fill a named
  subject edit with wrong people. Current duration/confirmed-seconds
  limits (15832,16020–27) are availability restrictions, not a guarantee of
  adequate creative coverage. Real acquisition should continue to seek
  verified distinct useful windows when available, not equate any source
  with usable requested action.
- **Observed P1**: `collect_cands` (5367–5387) computes one median-width
  penalty before actual slot width is known (6403–6421). On a controlled
  exact safe window `1.75–2.00`, penalty zero at a .25s shot but penalty 4
  for the median 1.5s surrounding another bad interval, so the actual
  good center `1.875` is never in the long-width candidate pool. The real
  bad-window negative is still excluded by the short-window test.
  The user wants key brief action retained rather than a blanket score.
- **Static limits, unverified quality effect**: 4000 motion/general-score
  centers globally before role-specific assignment (6430); source capacity
  uses mean motion and typical width (5480–5486); 3×capacity+2 per source,
  minimum center distance max(.6, median), global pool about 400+
  (5818–5838). One high-ranked still per distinct source then only
  max(3×shots,60) observed stills (5863–5886); per phase four finalist
  cards, max twelve unique cards (5951–5971), and only four short semantic
  action windows from the alternative alone (5489–5529,5911–5923). A
  genuine low-motion action, quiet reaction, decisive close-up or brief
  shot may not reach the model at all. The special closing-tail coverage
  protects certain quiet/outro-advisory cases but not every quiet moment.

**Decisive test/fix:** compare exact same source inventory with differently
sized shot slots (short decisive event vs broad generic motion) and a
genuinely unsafe negative. Use source-bounded clean/identity intervals
and actual slot-duration eligibility before pruning; bounded adaptive
semantic refinement over role- and event-diverse actual observed windows.
Require actual decoded retention at expected source/output times,
unchanged intended audio/timeline and no new defects. Do not simply score
more frames, lower identity or permit bad windows. Log each offered, rejected,
unobserved and selected window with a reason; retain unobserved evidence as
unknown, not zero quality.

## 2. Source-specific repair and pre-render destructive heuristics

**Observed P2 (highest direct risk to already valid action)**:
`review_edit` (12127–12372) is a second editor before actual rendering.
At 12196–12219 a 32×18 single grayscale midpoint (`_shot_thumb`,
11974–11997), dot product >.93 or adjacent >.85, can directly replace a
selected window. In the new in-memory authored opposite-direction motion
case midpoint cosine 1.00000012, actual temporal duplicate detector
`critic.repeated_shot_evidence` returns no repeated pair (one unconfirmed
midpoint). True repeated motion positive yields (0,2). Yet actual
`review_edit` calls actual `replace_moment` and changes source 2 to source
4, reporting "repeated footage: 1 fixed"; final planned sources [0,1,4,3],
not [0,1,2,3]. Other slots have retained anchors to isolate the unanchored
loss. This is a decision-path example on in-memory arrays, not a new
rendered film. Existing real silent encoded/decoded tests
`tests/test_critic.py:362–388` independently prove same midpoint >.999
and opposite action must not be a repeated-shot fault; true repeats and a
graded repeat are detected. The downstream corrected QC cannot recover
what pre-render review already replaced.

**Observed P3**: actual `replace_moment` (12596–12650) uses .5s grid
for unanchored non-freeze, .25 for protected/special, default minimum
start .2. With exact source cuts .36/.86 and span .35s, actual attempted
.2 and .7 each crosses a cut; a verified legal alternative start .42
to .77 fits, but replacement returns False. Numeric bounds control, not
decoded source footage. Safe choice may be available even when fixed grid
says none.

**Static additional risks**: unconditional generic break of three shots
from one source if alternatives exist (12223–12235); hill climb rewards
movement/size/variety and pair similarity, not narrative continuity
(12237–12287); hook/ending shortlist uses only twelve proxy-score finalists
(12311–12329). Ending merges short penultimate/tail with no grounded
anchor unless measured final attack qualifies (12141–12166). These may
help many montages; the claim that they improve ALL intent styles is
untested. A coherent action series, repeated artistic motif or two-shot
resolution must not be automatically disfavored for similarity alone.

**Decisive test/fix:** source-clock-aligned multi-frame signed motion
evidence before destructive replacement; ambiguous midpoint evidence
retains a valid original alternative until actual decode. Preserve known
true duplicates and fail-closed hard defects, explicit motif/refrain and
grounded anchors; no fuzzy cross-source deletion. Enumerate source-bounded
legal start intervals including cut-safe endpoints/feasible interior
choices before coarse score ordering. A real silent same-background
opposite-action pair and same-motion/graded/identity-negative controls
must verify both source/output pictures and no regression. Separate
repaired plan/master from original instead of approving heuristic score
improvement as a preference.

## 3. Director concept authority and actual creative alternatives

`studio/director.py:92–131` allows only preset, pace, palette, and
applies a subset under explicit owner choices. `competition.direction`
(21–32) asks for contrasting pace + free-text intent, but only
`settings['pace']` is forwarded (871–875). Candidate alternate uses
seed+index and binary anticipation/immediate treatment (838,915);
prior style-direction and title suggestions are reused (879–884).
`editor_ai.py:16399–16407` builds story context from original intent,
brief, category, the binary treatment and reference snippets, not
the alternate concept sentence. The story schema (director 203–247)
forces three distinct eligible cards (hook/payoff/resolution) and
`plan_by_roles` fixes them at first / strongest interior / last slot
(5933–5939,6009–6036). Explicit three-source coverage has a real
abstention option; ordinary story request forces three choices or invalid
reply/fallback, even where an honest minimal or multiphase arc would
fit better. Three-source coverage is not semantic chronology; the
exact factual route is opt-in (5987–6008). Other cards/stills after
three selected anchors are assigned by generic role/energy, not independently
validated as a coherent full sequence. Reference summaries inspire, not
permission to clone or infer unseen motion.

**Actual historical baseline**, exact e90: controlled legal contrasting
intents RED DETAIL FIRST and GOLD ACTION FIRST, same pace/seed, yielded
the same actual story prompt and selected phase sources [0,1,2], times
[2.125,1.125,2.375], 180f/6s silent outputs with identical complete
decoded BGR digest
`9feef8c7784f3f1bac347d93c2146e6545ad03fcd2386252b554580e190249d8`,
identical silent PCM digest
`78f5fc567c479bbba33b00e407762b7450b3331104faac5ce555a30d2022f3d9`
and clean five QC lists. Controlled model replies, **not real model
understanding**. Independent gold/blue markers visible; hook color check
failed because both outputs were graded B&W. Do not report three-marker
success or a passed targeted run; byte-identical actual decoded output
establishes inert contrast, not creative quality. Future control must use
a grayscale-readable authored badge or fixed neutral palette.

**Inert preregistration — concept contract:** prepare evidence-bound,
structured alternative concepts on the same brief and verified eligible
source moments. Narrow initial opt-in (OFF) only flexible montage with
no explicit conflicting chronology/identity/style/song/pace requirements.
A bounded concept describes a visible distinct opening event or role,
subsequent payoff/contrast and actual eligible source/time witness, or
abstains. The chosen treatment must influence planner via a validated
field, not arbitrary prose; preserve explicit chronology and phase
requirements, measured accent clock, chosen recording/excerpt, requested
length/pace/aspect, rights and identity. Need actual retained independent
visible markers in decoded outputs, not just different seed or intent
string, and no new QC/story/audio faults. Negative controls: unsupported
or wrong source/time, identical concept, conflicting explicit instruction,
forged metadata, unknown identity, immutable song/clock and missing model.
Never force novelty or declare the more different output better. Expand
only after held-out actual evidence; compare independent blind preferences
with the same brief and sources.

## 4. Exploration policy and objective rescue limits

`competition.py:562–563,792–801,820–836,1012–1016`: default two
attempts, configurable only 1–4, adaptive max four, unconditional
single-plan talk/direct template. Additional objective attempt requires
two clock/audio-admissible candidates and narrowly specified evidence;
one objectively clear candidate ends rescue (684–696), except exact
duplicate complete byte-identical masters (741–780). Latest failure
stops extension. An unsupported automatic recording may be re-auditioned,
otherwise first selected recording/excerpt/actual length remains locked
(842–848,885–895,924–929). That lock is right for a fair matched picture
trial and explicit song/timestamp; it is not proof the first *automatic*
creative music choice is best. A separate authorized recording/excerpt
audition must justify a new matched concept family, not mix unfair
visual votes across unmatched music. This audit does not retrieve or
generate music.

**Observed P5**: controlled clock/audio-safe different picture records
with two reviewer abstentions: actual objective continuation returns
None ("existing objective gates clear in at least one candidate"),
exact duplicate continuation none. Actual `tests/test_adaptive_candidates.py`
already verifies clean objective early stop, real 3rd candidate rescue,
fixed-count cap, resume and max four. Those tests are correct evidence of
objective behavior and recovery, **not** of aesthetic saturation.
A third different concept could win blindly; current gate never asks.

**Decisive test/fix:** split objective rescue from creative search and
report each independently. Evaluate distinct legal grounded concepts at
plan level, preserve a candidate family with matched soundtrack/clock;
render and compare the plausible artistic finalists sequentially under
actual memory/cancellation/disk safeguards, with an explicit reason for
each skipped opportunity. Search limits should be configurable honest
resource/failure limits, not a fixed number interpreted as quality.
Do not endlessly churn indistinguishable seeds; stop on no further
grounded alternative or independently demonstrated preference saturation,
not merely clean QC. Preregister a withheld legal candidate C that
resolves a brief-specific opening/payoff weak point after safe A/B;
prove C actually produced and considered under a controlled response, and
separately obtain blinded expert preference before quality promotion.
Direct template must preserve explicit template contract; multiple talk
treatments could still explore coherent cuts/cadence while preserving
dialogue and duration. No invalid or nonexistent alternative may force
a retry, and no concurrent heavy-model use.

## 5. Rendered comparison eligibility and actual artistic evidence

**Observed P6**: `competition.rank` (264–271), then mean join cost
appended (966); `within_comparison_window` (291–299) requires entire
rank prefix identical and final numeric cost within .05. Thus
`near_static_s` is effectively hard, even for an independently safe
planned hold with no frozen/black defects. Controlled safe metrics
ranks differ only by .8s near-static: actual `review_pair` rejects as
outside window. Same hard/hold fields but .10 vs .16 mean cost similarly
rejects, model not called. `critic.watch` (7–36) is a geometry/energy
proxy (detail loss, washout, unaccented jump); an intentionally bold
cut or held reaction can be meaningful, and a one-shot edit has zero
join cost by definition. That is not calibrated preference. Numeric
control establishes gate behavior, not that any particular hold is
artistically better.

The safeguards in `review_pair` and `confirm_visual_selection`
(302–396) are essential: actual supplied-master evidence, strict winner
schema, swapped agreement, no ratcheting beyond a fixed comparison
window, abstention for inconclusive or conflicting pair. However, the
critic sees compact sparse frames and measurements, not continuous
video or soundtrack perception (`competition.py:399–413,1275–1312`);
visual color can be absent per shot, twelve motion rows sampled, pair
pixel cap and 9500-byte text cap. Review budget abstains correctly,
but technical fallback is not creative success. Prior actual native
Thinking runs filled 8192 context (5831+2361 and 6843+1349, all
thinking/no final); alternative combined ordered panel yielded valid
answers at ~1871 input tokens but reversed ordering selected left
in both directions. Independent mid-shot observations correctly
identified actual progression in that diagnostic; both cited swapped
votes still picked slot1. No improved ranking or real human preference
is established by the compact representation or response validity.

**Inert shadow eligibility preregistration:** keep hard verified clock,
audio/recording/rights/identity and actual unexpected black/freeze,
faint/obscured required action, chronology/anchor and other objective
faults. Never demote a genuine flaw merely to increase artistic choices.
Separate diagnostic stillness, join cost and stylistic measurements
from strict hard admission only in shadow. Require actual decoded
intentional hold evidence and safe non-hold counterpart; intentional
and accidental static, deliberate bright impact vs residual/unrequested
flash, true repeat vs recurring motif, bad audio/clock, missing identity,
missing event and chronology violation controls. Compare all
independently hard-safe alternatives even if diagnostic scores differ;
record which were omitted by old policy, don't promote based on proxy.
Test actual paired video+authorized audio where available and independent
reviewer reliability (swapped order, null, context exhaustion and
disagreement). No production selection change until held-out blind expert
preferences validate the new eligibility and criterion and hard negatives
remain barred. If evidence insufficient, abstain and present honest
technical fallback; no arbitrary score maximization or fake preference.

## 6. Repairs and selection order

**Observed P7:** `director.repair_targets` (741–760) slices soft[:2]
and flash[:max(2, n//6)] before caller excludes already rejected indices
(`editor_ai.py:16697`). If soft defects [1,3,5], first two have no legal
alternate windows (16769–73 marks two rejections without render), actual
pending list is empty; index 5 unattempted. This can leave genuine later
defects even when no render consumed and opportunity exists. The numeric
control establishes starvation; it does not assert third shot repair is
feasible without testing actual footage. Current repair caps four actual
renders/twelve proposals, two failures per target (16689–16699);
all actual source/clock/story/audio/QC acceptance remains meaningful
(16863–16908). Recompute *eligible* remaining targets before category cap
and use defect-weight/repairability, avoiding repeated impossible work.
Test an actual later recoverable defect alongside two unsupported
earlier slots, no new source/picture/audio faults, cancellation/rollback.

Competition only repairs the already selected master after other candidate
full results/closures released (1017–1032); optional model proposal is
only simplify one decorated transition (1315–1338); default 3 max5
repair rounds, one index attempted once (1037–1095). Alternate candidate
with a fixable transition never gets that opportunity before the final
choice, and after selected repair no independent final artistic
recomparison of the repaired master versus surviving rivals. A restored
checkpoint can lack its repair closure (1149–50). `critic.accept`
(60–83) demands identical `near_static_s` and audio hash; the actual
P6 controlled repair with equal clocks/hard defects/audio and cost
.7→.3 succeeds if near-static unchanged but rejects with reduced
near-static. This demonstrates a gate, not evidence that every
movement increase is good.

**Decisive test/fix:** preserve verified original master of each
credible safe/rescuable finalist, repair independently measured specific
faults and retest actual frames, anchor/identity/clock/audio. Candidate B
with lower quality due to a fixable actual transition vs A, B' repaired
and later comparison; show no hard regression and improvement by
independent actual criterion. Retain all chosen/unselected receipts.
Explicitly separate "repair proposed", "hard defect fixed",
"artistically preferred" and "cannot evaluate". Where same hard safety,
near-static intentional evidence needs shadow adjudication, not a
blanket override. No seek/cut/track/audio remix that violates explicit
user constraints. Rebind exact restored recipes before attempting a
checkpoint repair or report unavailable. Quality-first exploration,
not automatically more transitions or deleting all expressive effects.

## 7. Genuine release acceptance

Tests verify bounded implementation and objective defect controls.
The next essential creative gate is genuinely independent, sealed,
matched human evaluation: use same authorized source/brief, requested
duration/aspect/audio constraints; randomize blinded A/B order and
separate hidden held-out sources/near-duplicate editions from development
and calibration. Include unfamiliar genres (rap/performance, cars,
sports, gym, fashion, cinematic, documentary/emotional, minimalist and
experimental), actual human expert comparators, actual viewers/listeners,
full playback not isolated stills, no simulated or model votes counted as
humans. Use `evaluation/matched.py` immutable source/output essence
and roster separation. Before scores, predeclare primary overall
preference, ties/abstentions, story and temporal craft rubric, genre
coverage, independent judges and uncertainty; retain losing original
masters and negative results. Resolve preserved hard gates separately.
No success from virality alone (distribution confound) or self-consistent
model scoring. Rights and user privacy remain required.

Report real-source pilot and native inference criticism/failures separately
from authored synthetic controls; actual output/preferences are the
measure. This ledger proposes no runtime patch or release promotion.
