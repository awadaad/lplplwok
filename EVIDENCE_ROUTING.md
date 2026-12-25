# Conservative evidence routing: quantitative style versus advisory inspiration

This correction prevents uncertain subject, identity, scene, or exclusion
matches from becoming pooled numeric style defaults. It preserves topical
lexical suggestions as explicitly unverified **advisory** technique examples.
It is not a claim of elite-human editing performance or better finished edits.

## Production behavior

- Automatic render research passes the explicit topic, original user brief,
  and any requested named/focused entity to the measured reference route.
  Soundtrack names, popularity, creator/title matches, and expanded style
  query terms are not quantitative subject admission evidence.
- Named/focused entities generally require identity evidence the index cannot
  establish. An explicit generic genre may be treated as a genre, not as a
  person's identity. Identity-focused and unverified content-restriction
  requests abstain from subject-specific numeric reference priors. Ordinary
  edit-control restrictions such as no captions/flash are not scene proof.
- For a subject/scene, meaningful topic terms and additional scene wording
  must be corroborated by **actual sampled content descriptions or reviewed
  curated source tags**. The rule is deliberately conservative; absent
  descriptions or synonyms can cause abstention. Explicit general
  technique-only requests retain appropriately matched measured priors.
- Useful rejected topic-only lexical candidates remain visible as advisory,
  never as a verified subject, scene, or identity match. Other generic
  measured examples are explicitly cross-style advisory. Both carry textual
  observed technique/content descriptions, not numeric pace, color or effect
  weights in the director context. Their actual measured profile and source
  scope remain separate audit facts (`reference_advisory_audit`) inaccessible
  to the numeric aggregation and planner reference profiles. Direct
  reference inspection retains its explicit lexical lookup semantics.
- Numeric style blend and preset weights only use an admitted, `learned`
  style. A truthy advisory-only result must not alter a user's prior: the
  previous fallback could clamp pace even when no relevant prior existed.
- Existing source provenance, cohort balancing, and measured-profile counts
  are retained. The change does not add a network/media/model fetch or a new
  user prompt; it does not change authorized soundtrack selection.

## Fresh locked 30-case test

Preregistered on the exact 49-work visual seed. 16 expected-direct-positive
requests (including four style-only) and 14 expected-absent/unverified
identity, exclusion, or scene/genre cases. These are separate hand-authored
labels from the three earlier frozen sets. The manifest is hash pinned and
was committed before implementing or evaluating this route. No tuning on this
challenger or either prior holdout. The strict comparison is the original
preregistered strict topic-anchor rule. Expanded lexical stress uses topic +
full brief (the actual production lookup can be shorter); topic-only uses the
same topic. Results are source-informed single-reviewer labels, not human
consensus or proof of the people in the reference.

| Condition | Direct first/top3 (of 16) | Direct positive abstain | Unverified false numeric admits (of 14) | Relevant / total numeric slots |
|---|---:|---:|---:|---:|
| Expanded lexical stress | 16 / 16 | 0 | 14 | 29/73 |
| Topic-only lexical | 14 / 16 | 0 | 10 | 21/43 |
| Earlier strict topic anchor gate | 14 / 14 | 2 | 9 | 22/36 |
| Classified evidence routing | 11 / 11 | 5 | 0 | 19/19 |

All four explicit style-only requests retain a direct technique match. Among
16 no-direct cases with a labeled useful topic advisory candidate, 15 recover
a labeled candidate as separate topic-only advisory; 18/24 returned topical
advisory slots are useful according to the preassigned advisory labels. This
is not direct recall, identity verification, or evidence that these other
scenes fit the requested topic. The five positive direct abstentions are real
costs; one lacked a labeled useful advisory under the fixed cap. The exact
prior frozen results remain unchanged on their review branches.

No lexical or hand-coded route can establish exact identity or cover every
unobserved scene/exclusion. This is a conservative safety correction with a
measurable precision/coverage tradeoff and useful advice retention, not a
claim of perfect retrieval. A future semantic content gate should improve
positive recall on new independently labeled briefs without reintroducing
false subject-specific priors. Blind creative comparisons on actual rendered
edits remain the final quality bar.

Reproduce offline:

```sh
python evaluation/evidence_routing.py
python -m unittest discover -s tests -p test_evidence_routing.py
```
