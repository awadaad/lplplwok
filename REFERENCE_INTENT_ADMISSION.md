# Review-only experiment: conservative measured-style intent admission

Status: **mixed, not a general retrieval-quality win; do not promote as such.**

The original frozen 40-brief evaluation is unchanged on its dedicated review
branch. This is a new, source-informed, hand-authored benchmark, restricted
to the exact 49-work visual seed. It separates a calibrated reference admission
rule from human edit quality: neither title relevance nor perfect metadata
precision establishes creative merit or proves a person's identity.

## Protocol

- Freeze 16 calibration cases (10 present / 6 absent), separately from 32 new
  challenger cases (20 present / 12 absent), before computing the new guard.
- Label against reviewed source tags and measured sampled descriptions. Names
  in the negative set aren't visual identity verification. No source was
  downloaded or played. Branch preregistration is an immutable parent commit;
  the manifest is pinned by `evaluation/intent_admission.py`.
- Compare raw lexical `Index.retrieve` (production's broad expanded lookup) to
  guarded `Index.retrieve_style`, both on the same frozen measured seed. Use
  full topic + brief lookup for the primary stress test; repeat with a narrower
  topic-only lexical query as a sensitivity check. No tuning on challenger.
- On calibration only, the initial conservative gate missed penguin/pastry
  because raw search missed inflected/synonymous terms. Bounded subject-only
  query expansion recovered these. Coverage thresholds 1.0, .75, .5 all tie
  at 10/10 first and 0/6 negative admissions; choose the strictest (1.0).
- Numeric priors require measured profiles with every meaningful topic anchor
  corroborated by operator-reviewed curated tags or actual sampled visual
  description. Provider metadata, creator/title/soundtrack names and
  popularity alone do not admit an example. In the automatic edit path,
  unadmitted references do not contribute to pooled pace, color, or analogous
  statistics. General measured technique examples stay visibly cross-style
  advisory. Direct explicit reference inspection remains lexical; its evidence
  is not proof of content or identity. No model or media retrieval is added.

## Frozen results

| Condition | Present first | Present top3 | Present abstain | Absent false admit | Relevant / all returned slots |
|---|---:|---:|---:|---:|---:|
| Calibration full lexical | 5/10 | 7/10 | 0/10 | 5/6 | 17/50 |
| Calibration strict | 10/10 | 10/10 | 0/10 | 0/6 | 17/18 |
| Challenger full lexical | 16/20 | 20/20 | 0/20 | 12/12 | 24/93 |
| Challenger strict | 10/20 | 10/20 | 10/20 | 0/12 | 12/12 |
| Challenger topic-only lexical | 16/20 | 17/20 | 2/20 | 0/12 | 19/32 |
| Challenger strict (same result) | 10/20 | 10/20 | 10/20 | 0/12 | 12/12 |

The strict gate avoids the extremely common expanded-query false admission,
but denies ten relevant challenger topics (including semantic paraphrases and
missing explicit specific descriptors). Narrow topic-only lexical search
retains much more recall in this challenger with no observed negative accepts.
This does **not** show that topic-only search is safe in general. It needs a
separate newly frozen independent test before default adoption. Do not repair
strict challenger misses by retrospectively tuning anchors or synonyms on
these labels. The precise gate is a conservative safety experiment, not an
unqualified creative performance improvement.

Reproduce without a network or model:

```sh
python evaluation/intent_admission.py --section calibration
python evaluation/intent_admission.py --section challenger
python evaluation/intent_admission.py --section challenger --lookup topic
```

This corpus is small and labels come from a single source-aware reviewer, not
independent viewers. Sample descriptions and tags can be incomplete or wrong;
all anchor terms are a necessary heuristic, not sufficient semantic or identity
proof. Broad, explicit technique-only requests can still retrieve measured
techniques. Unknown subject/genre requests abstain rather than silently using
unrelated metrics. Future improvements should compare compact embedding or
vision-assisted semantic corroboration against independently annotated new
briefs; only after both recall and admission precision improve should automatic
style defaults change. Actual finished-edit preference remains a separate
blind evaluation against expert human work.
