# Review experiment: how reliable are measured shot-boundary events?

**Research only.** This is an exact single-agent review experiment on the unchanged 68-work source tree, not a change to the editor, reference admission, pace priors, frozen sports-scene gate, or measured counts. A histogram discontinuity is an observed image event, not an independently verified edit boundary. The 68-source evidence still has only the documented scope and its previously sufficient/insufficient pace confidence. The actual owner objective remains jaw-dropping autonomous edits preferred in matched blind comparisons against skilled human edits, not a detector score.

## Locked design and run

- Source review commit `1a5e260eaf7f36b1091d25d46c3a424415dba762`, tree `d2a43ffd2f85ccee9105416a1d45ef468db0b64f`. <!-- pragma: allowlist secret -->
- Labels and parameters were frozen before evaluation in review commit `4b416e580417c332309e208d2e5e584a2ea34a79`. <!-- pragma: allowlist secret -->
- `evaluation/cut_boundary_controls_preregister.json` fixes 8 calibration and 14 independent held-out visual controls: exact authored hard boundaries; marked gradual dissolves; camera pans, zoom, whip, occlusion, grades, flashes and overlay changes without source cuts; rapid authored alternate shots; identical color histograms but different spatial compositions; and long sparse-window coverage. These are procedurally constructed, encoded 160x90, 30 fps silent controls, not licensed real works or human edits. All 22 actual FFprobe checks establish one video stream, exact frame count and 30/1 fps before analysis. No external media or audio, model downloads, owner files, API requests, or user-PC use. Temporary fixtures and editor data were deleted.
- `evaluation/cut_boundary_controls.py` measures the real `measure_clip(..., visual_only=True)` 10 fps **BGR** histogram `_cuts` (the locked manifest's description loosely calls it HSV/BGR; actual BGR comparison threshold is 0.5). The same method runs full length and in actual `studio.curated_references.windows` sampling. It compares real `_dense_cuts` 30 fps; fixed official PySceneDetect Adaptive and Content presets (minimum 15 or 3 frames); and fixed FFmpeg `scdet=t=10`. PySceneDetect 0.6.7.1 is already an exact Windows requirement. Its verified official PyPI wheel and transitive software digests are recorded in `evaluation/cut_boundary_software.json`; wheels were isolated, not bundled, and no new dependency is required by production. Official documentation: https://www.scenedetect.com/docs/0.6.7/cli/config_file.html .
- The eight methods use the frozen one-to-one hard boundary tolerance of ±3 frames and separately report ±1 frame hits. Transition interval detections are separate, and the sparse result explicitly distinguishes unsampled cuts from eligible missed cuts. The simple presence/absence work-level event metric here is **a deliberately weak admission surrogate, not production admission**: actual curated pace evidence additionally bounds inter-event spans and coverage, and human/creator provenance remains necessary. The false-raw category means a continuous source shot even if it contains a grade, flash, or overlay effect. Such effects can be deliberate and artistically useful but are not source shot changes.
- Actual execution on cloud CPU with Python 3.12, FFmpeg 7.1.6, OpenCV 4.12.0, NumPy 2.2.6, PySceneDetect 0.6.7.1, network-denying Python audit hook, thread limits, and editor AI/scenes off (explicit standalone detector was imported separately). All 176 detector/case runs available. 15.700 seconds end-to-end including encoding, verification, detectors, cleanup; process max RSS 322044 KiB; child max RSS 322044 KiB (OS max-child measure, not simultaneous aggregate). These tiny controls are **not** an estimate of 4K/GPU performance. The compact actual results JSON includes every predicted frame, authored truth and timing, false events, scope and encoded fixture digest; byte-level checksum reproducibility can vary with FFmpeg version.

## Held-out evidence (14 controls)

There are 29 authored hard boundaries, 2 gradual transitions, 8 edited works and 6 continuous works. All true hits also met ±1 frame tolerance in this set. Every method detected **0/2** gradual transitions. No method is selected as a production winner by this experiment.

| Method | Hard hits / 29 full-work truth | False hard events | Precision | Recall on sampled eligible truth | Continuous falsely event-positive / 6 | Edited event-negative / 8 | Median timing error ms | Sum detector seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Actual histogram 10 fps, full | 22 | 13 | .629 | .759 | 3 | 3 | 33.33 | 1.968 |
| Actual histogram 10 fps, sparse | 18 | 13 | .581 | .720 (18/25) | 3 | 4 | 33.33 | 2.029 |
| Actual dense 30 fps | 20 | 14 | .588 | .690 | 3 | 3 | 0 | 1.730 |
| Adaptive min15 | 23 | 9 | .719 | .793 | 3 | 1 | 0 | .551 |
| Adaptive min3 | 27 | 14 | .659 | .931 | 3 | 1 | 0 | .539 |
| Content min15 | 20 | 10 | .667 | .690 | 3 | 2 | 0 | .537 |
| Content min3 | 26 | 14 | .650 | .897 | 3 | 2 | 0 | .527 |
| FFmpeg scdet | 10 | 12 | .455 | .345 | 3 | 3 | 0 | .895 |

Calibration (14 hard boundaries, 1 dissolve, 5 edited/3 continuous) hard hits and false hard events, in the same order: 10/3, 10/3, 11/4, 12/3, 14/5, 9/3, 12/4, 7/4. All calibration methods falsely marked two of three continuous controls and missed the dissolve. Full evidence is `evaluation/cut_boundary_controls_results.json`.

Specific mechanisms, not just averages:

1. Identical histogram, genuinely different spatial composition: held-out h02, actual histogram and dense both 0/4, both PySceneDetect families 4/4. Underexposed similar-color scene changes h03: actual histogram and dense 0/3, Adaptive 2/3 (Content 0/3).
2. Very short legitimate shots h07 (167–300 ms): actual histogram 8/8, dense 7/8, Adaptive min15 4/8 and Content min15 3/8; lower minimum 3 kept all 8 in both. Minimum length alone is not a robust flash rejection and could erase intentional fast editing.
3. All methods falsely identify two-, four-, or eight-frame strobes h06; histogram 6, dense 6, Adaptive min15 3, min3 6 false events. All are also susceptible to large graphic overlay h09 and persistent photometric effect h13. All abstain on continuous motion h04, h05 and h14. Therefore event presence alone must not certify a montage; event absence can't prove a work unedited.
4. In 75s h12, actual sparse 3x12s windows miss all four genuinely authored cuts precisely because they fall outside scope. Full histogram and both PySceneDetect families find all 4; dense and FFmpeg 3. Preserve sparse scope and censored holds, and never describe full-work pace from these unobserved gaps.
5. Every method misses gradual dissolves h10. A genuinely edited piece with effective subtle transitions can be numerically event-negative. Existing seed observations do not become proof of scene boundaries or quality just because a detector has another score.

## What the evidence supports

Research a separate full-coverage candidate union with independent persistence/appearance/return checks, rollback to explicit unknown on unresolvable frames and missing sources, preserving short legitimate cuts. Evaluate new preregistered calibration and holdout controls (including genuine rapid A–B–A edits as an ambiguity trap) before proposing a default. Then seek independently labeled real shot boundaries on exact authorized video-only sources before any claims about real-world precision. Neither simple majority of detectors nor minimum event count is enough to infer verified montage authorship. None of the 68 reference profiles, counts, source-digest provenance, discovery-only metadata, or frozen routing results is rewritten here. No new reference work is added. No evidence of viral quality or human preference.

## Reproduction

Use the existing editor Python runtime with FFmpeg/FFprobe and OpenCV, plus the exact verified software wheels recorded here, in an isolated `PYTHONPATH`. No automatic pip/model downloads inside the evaluator. Set `EDITOR_DATA` to a new temporary directory (not the owner library), `EDITOR_AI=off`, `EDITOR_SCENES=off`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `OMP_NUM_THREADS=2`, `OPENBLAS_NUM_THREADS=2`, `PYTHONDONTWRITEBYTECODE=1`. For the recorded run, a Python audit hook rejected socket connects and DNS calls. Run `python -m evaluation.cut_boundary_controls --output /new/local/synthetic-results.json`. This evaluator targets Linux (resource RSS reporting). Never pass real videos, wipe existing results, change labels, or tune reviewed thresholds on this held-out result.
