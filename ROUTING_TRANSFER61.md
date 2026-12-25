# Review-only frozen 61-work transfer of evidence routing

**Conclusion: substantial positive recall and direct-slot precision regression;
not evidence for adopting the frozen policy as a creative-quality default.**

A previous 49-work experiment found that conservative subject/scene evidence
routing withheld all absent/unverified numeric votes on its challenger while
retaining useful advisory suggestions. This transfer test uses the exact
61-work candidate `a2670f1` (including 12 newly measured visual-only works) and
28 entirely new source-ID-bound user-like briefs. Labels were committed before
ranking; neither the policy nor thresholds were changed. The 12 new works
include the newly admitted lowrider, strength-equipment, traditional athletic,
street-fashion, luxury-craft, skateboarding, surf, regional moodfilm, food,
animated music-video and indie gameplay sources. All 12 have only bounded
numeric visual observations and reviewed source metadata. None contains a model
visual-content description. They do not prove rap identity, soundtrack timing,
virality or expert creative quality.

## Reproduction protocol

- Exact 61 seed, frozen manifest (16 expected eligible / 12 unverified or
  absent requests), and the previous exact frozen admission module and
  retrieval methods are SHA-256 pinned. `evaluation/frozen_reference_admission_49.py`
  is an unchanged copy of the review policy at `ba9db825`; the review-only
  adapter copies its three ranking methods verbatim, inheriting the candidate
  61-work index/provenance/cohort behavior. Neither file changes production
  import paths or runtime defaults.
- Use actual candidate lexical retrieval with topic + full brief (expanded
  stress condition), and narrower topic-only lexical retrieval. Compare to the
  earlier strict topic policy and final conservative routing. Full-brief stress
  is not a claim that the real parser always passes the full user brief to
  lexical search. Direct labels concern acceptable measured source IDs;
  advisory labels are separate useful genre/technique suggestions, never
  same-subject or scene proof. No source was downloaded, played or remeasured.
- Score first/top3, abstention, absent false admission, all returned direct
  slots, and separate advisory coverage. Labels are source-informed single
  reviewer annotations, not human consensus or verified identity, and may be
  incomplete. No tuning on this set or any earlier frozen benchmark.

## Results

| Condition | Present first / top3 (of 16) | Present abstain | Absent false admits (of 12) | Relevant / returned direct slots |
|---|---:|---:|---:|---:|
| Expanded lexical stress | 14 / 15 | 0 | 11 | 17 / 70 |
| Topic-only lexical | 13 / 13 | 0 | 5 | 16 / 38 |
| Prior strict topic anchor gate | 6 / 6 | 9 | 0 | 6 / 10 |
| Frozen classified routing | 2 / 2 | 13 | 0 | 2 / 6 |

While the frozen route again admits no outright absent/unverified brief, it
retains only two eligible direct first/top-three matches (the lowrider and gym
technique-only requests). It also admits four unrelated generic animation
profiles for a present animated artist music-video request: the broad term
`animation` does not establish music-video technique. Thus 0/12 absent false
admissions is **not** zero false direct slots. This is less useful quantitative
reference recall than the previous 49-work challenger. There is no basis to
claim this policy transfers as an overall quality improvement.

Of 25 no-direct cases with a labeled useful topical advisor, 15 recover a
labeled topic-only advisory; 17/27 such slots have a useful advisory label.
Only 6/27 topical advisory slots contain a text observation, and none of the
12 new work profiles does. The numeric-only advisors can honestly expose
reviewed tags and provenance, but not a fabricated rich description of their
editing decisions. A label for a style-adjacent reference is not a finding of
actual artist identity, required scene, or cinematic merit.

Observed failure types include partial synonyms in narrow topics, requiring
full scene wording that numeric-only metadata cannot corroborate, explicit
style wording such as no specified model or sport treated as uncertainty, and
missing composition of the artist-video technique domain. These are findings,
not thresholds or keyword patches to this holdout. The practical next step is
reviewed sampled visual semantic observations for already-authorized works,
separating observed versus metadata techniques and using semantically
composed genre/scene admission. Revalidate on a newly preregistered independent
set before adoption. Keep unverified names and specific scene limitations
advisory. Actual finished-edit performance still requires blind evaluation
against strong human edits; a higher test count is not that evidence.

```sh
python evaluation/routing_transfer61.py
python -m unittest discover -s tests -p test_routing_transfer61.py
```
