# Frozen 49-work genre retrieval holdout

This independent, metadata-grounded holdout tests **whether production measured
reference retrieval actually finds relevant works or abstains**, not whether
an edit is excellent or a person has been identified. No model or media
acquisition, audio generation, provider request or owner library is involved.
The existing original-22 MiniLM frozen benchmark and its labels remain unchanged.

Exact 49-work corpus: Git commit `45240da7f719d30c4726469ca63933bebcede598`. <!-- pragma: allowlist secret -->
Frozen seed file SHA256: `7d218a6ba75bfc31df14d17a9684b3c5d73fd7df658a081ab1922716542063e6`. <!-- pragma: allowlist secret -->
Frozen case manifest SHA256: `22d30b61b9c99a28c7a3dc5b7deff4b8a821fd1c424b0d7d33934db7cabfba65`. <!-- pragma: allowlist secret -->

`evaluation/genre_retrieval_holdout.json` contains 40 natural paraphrased briefs
with manually annotated acceptable exact measured work titles and content hashes,
written against the actual 49-source metadata **before any lookup**. 28 cases
have positive evidence; 12 explicitly have no matching evidence. Positive
style and scene scopes are separate. Negative absent-genre, identity-required,
and specific-scene/borderline scopes require the requested evidence rather than
crediting any vaguely similar genre. An identity-specific false admission here
means only that the reference is inappropriate for that stated target; the
production reference index is not itself a person-identification subsystem.
The negative rap, basketball, car, gaming and gym labels concern only this
frozen corpus, not newer measured or discovery candidates. Generic fallback
inspiration is not counted as measured relevance. Source descriptions are
available metadata/model observations, not verified ratings or complete video
inspection, and labels are a single annotator's conservative rubric.

The evaluator creates a fresh temporary index using exact `Index.bootstrap_seed`
and calls the unmodified normal production `Index.retrieve(brief, limit=3,
measured=True)` for every case. It does not choose thresholds or train anything.
It checks the complete frozen case/corpus digests and fails if either changes.
Report first/top-three correct retrieval, wrong vs abstained positives, negative
false accepts/abstentions, precision among returned slots, per-genre and
per-scope metrics, and exact case rankings. Report strict work matches separately
from relaxed same-family matches. One Navy Warrior Games event is one group;
NASA Cosmic Cycles films share a series, and Colin Wierenga's two works share a
creator family. The latter two groupings are benchmark-only conservative
independence accounting, not an alteration to runtime cohort labels. All other
content hashes remain separate groups. A same-family scene mismatch is still a
strict failure. Macro-group coverage prevents repeated related works or queries
from being counted as independent success. This is not a statistical expert-human
panel, and no claim of genre model, identity verification or human superiority
follows from it.

Run from the repo root:

```text
python -m evaluation.genre_retrieval
python -m unittest discover -s tests -p test_genre_retrieval.py
```

The CLI blocks network and subprocess calls. It reports per-case rankings and
aggregate results without touching an owner DB. No model assets or media are
required. Do not tune on these case results: use a distinct calibration corpus
and freeze a new, independently labelled holdout for any retrieval challenger.

## Observed baseline (recorded after preregistration)

Preregistered review commit: `b1331dd35aa4c4f535773e56cbabd306e9a12dd5`. <!-- pragma: allowlist secret -->
The identical frozen manifest and exact original 49-source seed were used; no
labels or cutoffs were changed. All three new deterministic metric/ranking tests
passed. Canonical per-case ranking JSON SHA256 (excluding timing):
`8496f5c803727d80a7e8291521886eb765101afc3fb2207a91ccd70221c15b95`. <!-- pragma: allowlist secret -->

| Score | Measured result |
|---|---:|
| Strict positive first / top 3 | 16/28 (57.1%) / 19/28 (67.9%) |
| Positive incorrect-first / abstention | 10/28 / 2/28 |
| Negative false accept / correct abstention | 10/12 (83.3%) / 2/12 |
| Admitted first precision | 16/36 (44.4%) |
| Relevant returned slots | 21/76 (27.6%) |
| Style-positive first / top 3 | 7/8 / 8/8 |
| Precise-scene positive first / top 3 | 9/20 / 11/20 |
| Absent-genre / requested identity / narrow absent-scene false admits | 4/5 / 3/4 / 3/3 |
| Strict retrieved independent target groups | 19/30 |
| Macro expected-group recall | 0.617 |

49 measured works comprise 43 conservative independent groups. One returned
slot repeated a family; relaxed same-family results did not improve first or
hit-three recall in this sample. The median query was ~0.095 ms and largest
~2.19 ms in this local small SQLite benchmark: retrieval correctness, not
speed, is the main issue here.

Examples: the explicit Tupac request retrieved unrelated sign-language and
animation/product works; street basketball retrieved a Bangkok food montage;
the new-family story retrieved a living-robots documentary and urban aerial
references; all three narrow absent-scene negatives admitted unrelated works.
Broad style requests generally found relevant work, but precise scene requests
and genuinely missing genres/identities frequently did not. This makes silent
admission into the editor's *subject-specific* measured style prior unsafe.

**Next independent gate (not tuned on this holdout):** separate creative style,
requested genre and specific scene/identity evidence before retrieval admission.
Use content-bearing tags/observations and a calibrated relevance gate, not
shared generic craft words or title shortcuts. When precise scene/genre evidence
is missing, abstain from a measured subject-style prior; allow explicitly
labelled generic creative inspiration rather than pretending it is relevant.
For explicit identities distinguish reference genre/style evidence from actual
identity verification. Compare any challenger on a distinct preregistered
calibration set and independent newly frozen cases. Aim to reduce absent-genre
false accepts substantially (e.g. ≤10% across sufficiently many negative cases)
while retaining positive and broad-style top-three recall, reporting abstentions
and per-genre/source-family results. These are engineering goals, not achieved
results. Retain the original 40 cases unchanged for regression evidence.
