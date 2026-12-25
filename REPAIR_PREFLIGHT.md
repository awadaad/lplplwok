# Separate repair eligibility checks from actual rendered trials

Previously the per-candidate shot-repair loop allowed four iterations in total. A missing eligible replacement, unsupported source-audio remix, or narrative preflight rejection consumed the same budget as a complete candidate rerender. Four ineligible early defects could leave a later genuinely repairable shot untested, even though no rerender occurred.

The correction retains the existing maximum of **four actual render calls** per candidate (a failed actual call still counts), with a separate maximum of **twelve proposals/eligibility iterations**. Per-shot rejected-window limits, identity and source-window checks, source-audio attestation/remix policy, narrative anchors, chronological progression, full decoded picture/audio acceptance, and rollback remain unchanged. Actual render progress is reported only at the render-call admission boundary. Each shot-repair record explicitly carries `render_attempted` so eligibility abstentions are not mislabeled as full renders. Candidate count and winner-transition-repair limit are unchanged.

## Measured actual silent controls

Authored 128×72/30fps video-only fixtures, five visibly distinct genuinely static source images and one moving test pattern. The plan uses zero camera zoom for the static defect control; only source eligibility availability is controlled (first four source windows unavailable, fifth can use the moving source), using the actual replacement-search function. Real renderer, decoder, QC, story reader, audio checks and repair acceptance were not mocked. No source audio, external media, music or model.

| Same later-eligible fixture | Before | After |
|---|---:|---:|
| Independently observed frozen shot indices before repair | 0,1,2,3,4 | 0,1,2,3,4 |
| No-eligible-window checks before later shot | 4 | 4 |
| Actual repair renders | 0 | 1 |
| Final frozen shot indices | 0,1,2,3,4 | 0,1,2,3 |
| Measured total frozen duration | 7.0s | 6.0s |
| Actual decoded frame count of full edit | 270 | 270 |

The moving replacement actually selected source5 at .95s, span1.5s, before its existing second use at3.2s. No overlap, no new black/flashcut/repeat/soft faults, actual accepted repair, exact unchanged decoded silent audio hash. Both existing displayed source-time anchors retain identical source samples and output frames13/244 before/after. The residual four unavailable defects remain reported; this is a measured one-shot improvement, not a clean-edit or aesthetic claim. The first existing frozen span grew from1.0 to1.5s under the unchanged QC, while total measured frozen duration fell by1.0s, satisfying the existing independent repair criteria.

Two additional actual production controls:
- Four real rejected static-window rerenders: five render calls including initial master, exactly four `render_attempted=True` rejects, unchanged 270-frame decoded silent audio and exact original best-master SHA after rollback. No fifth rendered repair.
- Fifteen actual frozen shots with no eligible replacement: exactly twelve eligibility proposals and one initial master only, no rerender, exact original master SHA. Remaining defects are not hidden.

All three tests in `tests/test_repair_preflight_budget.py` passed. Actual progress counts match render-call counts, no extra arbitrarily generated creative variants or expanded maximum expensive render trials. No human-preference, GPU performance, or general completion claim.
