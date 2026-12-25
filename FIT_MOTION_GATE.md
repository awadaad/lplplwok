# Fit-motion replay: exact known interval, all measured holds must clear

The hosted actual silent visual gate (run 51764988657, visual job 160028719594, source 53ba722b417e6d000e826195c169f1f613ac5132) stopped before model inference at `evaluation/fit_motion_probe.py`: it expected the *total* shot-zero freeze duration to equal 1.3 seconds. Actual QC reported two static/near-static intervals, (1.0, 0.6) and (2.0, 1.3), total 1.9s. The known original interval was still present.

## Exact source and independent reproduction

Only the already reviewed official NASA Roman Integration silent visual source was retrieved, hash verified, and probed to contain just one VP8 video stream (4096×2160); no audio or model downloaded. Raw SHA-256 `abd7355ea1aa9ef271ba61f070811b278d39d662a9383d5a273ef88d0ee44f9b` matched the hosted run. Same two source windows, scale and frame-rate settings produced local 854×480, SAR4096:3843, 30fps video-only clips. Cloud FFmpeg7.1.6 vs hosted FFmpeg6.1.1 means the derived encoding bytes differ; this is a matched raw source/settings reproduction, not a byte-identical transcoder replay. Local SHA-256s: wide `a25a4f703287d7c1fe4507b51943a77fcb9ed0778cdbc9836a0e651baf8022a9`, lift `5c9c0b6bbd60b288e1392fef5835360daae2731896618dea7ebac49543522ea7`.

Unmodified exact source failed locally too: (1.1, 0.5) and (2.0, 1.3), total1.8s. Independent actual decoded central 2:1 fit-strip motion shows both were subtle moving pictures, not literal duplicated frames. The original QC deliberately detects prolonged *near-static* picture on its coarse 24×42 full portrait raster. The additional span is not removed or called acceptable; the same repair must clear both.

| Actual decoded output interval | Before QC median quarter-lag | After | Before active 96×48 mean-centered lag8 spatial median | After |
|---|---:|---:|---:|---:|
| 1.1–1.6s | .4549 | .5565 | 1.3552 | 1.7505 |
| 2.0–3.3s | .4137 | .5000 | 1.1667 | 1.5838 |

Before, the actual center-strip lag1 exact-equal frame-pair count was 0/14 and 0/38 respectively. Both intervals met the existing full-picture near-static criterion; after, no qualifying contiguous hold remained (some isolated weak-motion frames remain during the latter interval). No production detector thresholds or repair logic changed.

## Strengthened gate result

The test now requires the historically known shot-zero (2.0,1.3) static interval with the original duration tolerance and a timestamp tolerance, while preserving all extra discovered baseline defects. The after gate explicitly requires **no frozen/black/flashcut/repeat/soft faults, unchanged exact silent audio hash, exact expected 216 frames, and actual reader/displayed source-time anchor evidence before and after** in addition to the prior strict acceptance, anchor-output-clock, shot-duration and nonoverlap assertions.

Actual local strengthened gate passed: same source-only 1.5× retime of the wide opener (source3.6621167–8.5878833) and previously colliding unanchored shot relocated7.7→8.6378833 (same duration; no reused window). 216→216 decoded frames, no measured faults, unchanged exact silent audio, matched detail retained. Real displayed source-time anchors hook/payoff before source errors8.589/3.317ms, after29.550/3.317ms, both retained at frames49/122. All prior checks plus strengthened reader and complete-fault clearance passed.

This test-only revision needed a hosted silent rerun before full actual-model visual acceptance. The outcome is recorded below. This is a three-shot control, not a full six-shot render, general aesthetic quality ranking, or better-than-human editing proof. Raw/derived media and generated masters are not committed.

Hosted silent rerun 51766759808 / job 160034452834 on exact source 6f727267 passed. FFmpeg 6.1.1 and raw plus both derived source SHA matched the failed hosted run; both baseline spans remained, all postrepair holds and other faults cleared, 216/216 frames, exact silent audio hash, reader anchors 49/122 with source errors 29.550/3.317ms. No model or human preference inferred.
