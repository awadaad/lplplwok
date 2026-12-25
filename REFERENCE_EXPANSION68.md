# Review-only 68-work visual-reference candidate

The exact 64-record predecessor is retained byte-for-byte, with four additional
reviewed and actually measured visual-only references. Total 68 works, 58 model
observations, 64 explicit-cohort vote units. Existing 10 bounded-shot estimates
remain unchanged. All new four works abstain from a median shot-length prior.
The candidate contains no protected music or retained raw media, no popularity
claims, and does not establish human preference or identity.

## Exact hosted visual evidence

All accepted jobs completed success, cleanup success, artifacts empty. Each
verified original publisher SHA1 and exact byte length, actual SHA256 and
ffprobe one video stream/no audio **before** frame decode. Production title-blind
Qwen3-VL:4b-instruct pin verified; nine actual source sample times/property only.

| Work | Actual observed histogram cuts | Reliable bounded shots / coverage | Actual still observation |
|---|---:|---:|---|
| Dark Souls III studio official launch trailer (silent) | 2 | 0 / 0% | Blood Violence, Embrace the Darkness |
| Rock My BFDI original creator's released animated music-video visuals (silent) | 5 | 2 / 3.06% | Cartoon characters in various scenes and settings |
| Atlanta Falcons Calvin Ridley official minicamp practice highlight | 3 | 0 / 0% | Football players practicing at mini camp |
| NYC Mayor's Office Let's Go Knicks fan/city hype promotional edit (silent) | 29 | 7 / 30.30% | New York Knicks, street signs, city scenes |

Dark Souls/BFDI from run 51741953585 job159954683382; Falcons from run51743018451
job159958148670; Knicks from run51743298052 job159959044131. The sports B job
159958148341 was still at installation, so absolutely no source observation or
admission from its two planned works is claimed. A later exact evidence review
must independently check its result. Knicks exact newer silent edition is explicitly
recognized in [Commons video copyright guidance](https://commons.wikimedia.org/wiki/Commons:Video#Videos_and_copyright)
as acceptable, with incidental third-party logos/photo de minimis. All model
analysis used full scaled frames without cropping any incidental components, no
redistribution, no original audio. This is a fan promo, not gameplay footage.

Bandito, Vegas Reel and KGC training abstained due to no observed cut in the
sampled windows. This means insufficient measured multi-shot evidence, not proof
that the works have no edits. Kartsport's VRT-permissioned raw grid footage yielded
three detector events all at the end, but a 17.2-second uninterrupted hold of
19.3 seconds and zero bounded shots, and no independent editing credit. Preserve
its actual log and raw visual lead separately; do **not** count it as a measured
edit. The prior Sol Levante partial visual experiment stays outside the seed.
Frozen actual compact logs and offline append validation are in
`evaluation/reference_expansion_sports_evidence.json` and corresponding Python module.

## Independent scene admission experiment, not yet enabled

Real sport references create a new risk: a gridiron practice highlight can be
retrieved for a soccer penalty request merely because the word football matches.
This was a genuine limitation of the unchanged production lexical selector.
An 8-case calibration set and independent 26-case challenger were preregistered
before reading sports A results or executing retrieval, in review branch
`review/v10-sports-scene-holdout-preregister`. Labels were based on explicit rights-
reviewed source descriptions; a rejected candidate remains absent. No adjustment
of the locked prior genre or semantic22 benchmarks. A separate review-only evaluator (not included as production code here)
compares explicitly requested sport scenes with title/tag and actual sampled-still
evidence; withheld related candidate advice is clearly not a direct style vote.

| On exact 68 corpus | Lexical | Explicit scene gate review |
|---|---:|---:|
| Calibration first / top3 (3 positive) | 3 / 3 | 3 / 3 |
| Calibration false admissions (5 absent) | 5 | 2 |
| Challenger first / top3 (7 positive) | 6 / 6 | 6 / 6 |
| Challenger positive abstention | 0 | 0 |
| Challenger false admissions (19 absent) | 19 | 5 |
| Correct direct slots / returned slots | 8 / 70 | 8 / 30 |

Five independently labeled useful advisory cases were withheld from direct
style. The remaining five false admissions matter; generic sports phrasing and
scope detection still fail in some absent-scene requests, and this result does
not show transfer to all genres. Existing production behavior is unchanged.
The historical unrelated `football penalty` regression assertion must not be
silently removed or weakened; this review candidate is not a tested production
promotion until direct scene admission is corrected and validated independently.

The full offline regression suite with the original seven audio fixtures excluded
and original negative assertions retained ran 495 tests (2 skips), with exactly six
failures exposing the same unrelated `football penalty` lexical match. These
are an explicit production blocker, not silenced or converted to expected failures.
