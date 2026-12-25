# Short-duration AdaptiveDetector enable: negative transfer, review only

The prior fixed audit found native-PTS AdaptiveDetector complemented dense
cuts on several short clips; it was deliberately left disabled below the
existing 20s threshold until an independent control gate. This is that
separate actual gate on exact 1b900db06160a3ec504c355873aaccddd76da611
(native clock/cache corrected runtime). **Do not enable short Adaptive
globally on this evidence.** No production thresholds, cache rules,
selection, or duration gate are changed in this review branch.

## Fresh predeclared controls

Six newly authored silent landscape/portrait/VFR controls, 22 actual hard
cut frame indices; distinct layouts/chroma transitions, native short
foreign inserts, deliberate returning flashes, continuous camera motion,
same-source graphic/color-grade effects and dissolves. Independent
actual decoded frame PTS establishes the hard-cut ground truth. These
are different source pictures and authored scenarios from the initial
five-file audit. Fixture manifest predeclared before actual detection:
SHA-256 d6401eb023d972ec6c0de267a306b9d8c3a4c281a4854f26f4ccff2479c8201b,
Git blob b4bf42244db55d48d04701ec58fdee21e469769c. No threshold, duration/
scene length, detector ranking or expectation was retuned after replay.

Baseline: actual current short-duration gate and dense detector, native
clock/cache correction intact. Candidate comparison: exact same pinned
AdaptiveDetector0.6.7.1 + verified native decoded clock/cache used for
long sources, but run on these short sources in review only. The same
0.06s production candidate union/merge and actual shot_is_clean
window logic apply. Grid window probes use 0.4/0.8s windows at 0.25s
centers, actual known hard cut vs intentionally continuous visual effects;
these are hard-boundary safety controls, not subjective shot quality.
Real encoder choices, real source semantics, creative effects and user
PC performance are not established by this synthetic test.

| Independent short holdout | Current dense | Optional native Adaptive union |
|---|---:|---:|
| Hard cuts matched (of 22) | 16 | 18 |
| Native exact timestamp matches | 13 | 16 |
| Unmatched event candidates | 9 | 12 |
| Unsafe window admits | 20 | 12 |
| Safe-window exclusions | 30 | 42 |

Added cold native Adaptive work on these small local authored fixtures
0.17–0.28s, warm exact cache0.004–0.011s. The predeclared local overhead
ceilings pass, but **quality safety fails**: lost a previously matched
native return cut in the 60fps one-frame foreign insert (adjacent
0.033s dense return and 0.0s-offset Native Adaptive event merge within
0.06s; aggregate hard-hit count alone hides this lost specific edge).
Unmatched event candidates rose by3 and valid safe-window exclusions by12.

All 12 additional safe-window exclusions arose from the uninterrupted
same-source graphic/color-grade wipe control. Adaptive returned three
additional non-hard boundaries during deliberate grade/overlay changes.
Such effects cannot be assumed source replacements. Continuous whip-pan
with intentional flashes was not improved; hard cuts in landscape and
portrait chroma/layout scenarios improved, but that benefit does not
override the false exclusions of valid footage.

Thus the frozen gate passed meaningful added true hits, no increase in
total unsafe window admits and local cold/warm overhead, but failed no
lost previously matched boundary, no additional safe-window exclusions,
and no additional unmatched events. Keep the existing >=20s production
gate. Do not tune the thresholds or relabel deliberate effects on these
locked controls. A future alternative could explicitly distinguish
clock-bound observed hard source replacement from returning brightness/
same-scene effects using separately validated temporal/appearance
evidence and distinguish true separate short events from disagreeing
detector clocks, but such a classifier is not proven here.

## Reproduce

With locally installed exact pinned scenedetect==0.6.7.1:

    python -m evaluation.scenedetect_short_gate
    python -m unittest discover -s tests -p test_scenedetect_short_gate.py

Actual provider/media/network/model calls were not made, all temporary
silent source material deleted. Archived evidence contains actual source
SHA, native decoded cut PTS, event lists, grid scope outcomes and measured
local added timing. The optional pinned test repeats the actual
short-gate controls; a lightweight archive test confirms the rejection
is retained even if the package is unavailable. No claim of human
preference, perfect hard-cut classification or deployment hardware speed.
