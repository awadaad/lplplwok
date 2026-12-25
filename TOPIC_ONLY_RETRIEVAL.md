# Review-only topic-only measured reference evaluation

**Conclusion:** narrowing the lexical query is useful for exploration, but it
is not sufficient evidence for automatic subject-matched quantitative style
priors. No production retrieval or reference seed is changed in this branch.

This separate new 36-case challenger was frozen before evaluation against the
original exact 49-work visual seed. It follows the earlier mixed-result strict
admission experiment without changing or calibrating either earlier benchmark.
There are 22 expected-present and 14 expected-absent briefs, including distinct
named identities, ambiguous names, specific scene exclusions, missing genres,
and broad explicitly requested technique-only inspiration. Labels are
source-informed hand annotations, not independent human identity verification or
judgments of viral creative merit. The preregistered manifest and seed are hash
pinned by the evaluator. No media or model is fetched or used.

Three lexical lookup conditions, all using the same actual measured `Index`
ranking and up to 12 references per brief:

- **Expanded**: production-like topic + edit query + style expansion, with
  optional track metadata field (empty on this set).
- **Topic-only**: the same explicit topic with `edit`, no other style words.
- **Full brief**: topic plus complete user brief; sensitivity stress condition,
  not a claim that the production parser always passes full brief to search.

| Condition | Present first | Present top3 | Present abstain | Absent false admit | Relevant / returned slots |
|---|---:|---:|---:|---:|---:|
| Expanded | 20/22 | 20/22 | 0/22 | 14/14 | 26/103 |
| Topic-only | 17/22 | 19/22 | 3/22 | 8/14 | 20/40 |
| Full brief | 16/22 | 22/22 | 0/22 | 13/14 | 26/80 |

Narrowing the topic has higher returned-slot precision (50% vs 25.2%), with
less recall. It retains all four broad style-only first/top3 matches, yet
wrongly admits 3/5 absent identities, 1/4 absent genres and 4/5 absent specific
scenes. For example, superhero Storm matches a weather film, musician Indigo
matches an animated short, boxer Benjamin matches a cartoon dog, and an
underwater-only penguin request matches above-water wildlife. Raw matching
cannot resolve homonyms or reliably enforce negative/scene constraints.

This new test prevents treating the favorable 0/12 absent-admission result of
narrow search on a prior smaller challenger as general evidence. Both variants
remain useful discovery/advisory aids; neither establishes same-subject
measurement on its own. A successor should combine explicit intended
subject/identity/genre and scene/exclusion constraints with actual measured
content evidence, preserve useful advisory examples separately, and improve
positive recall against separately frozen new briefs. Such an experiment must
not tune thresholds to any of these locked sets. True creative success is
still measured on finished edits via blind viewer comparison, not this table.

Reproduce offline:

```sh
python evaluation/topic_only_retrieval.py
python -m unittest discover -s tests -p test_topic_only_retrieval.py
```
