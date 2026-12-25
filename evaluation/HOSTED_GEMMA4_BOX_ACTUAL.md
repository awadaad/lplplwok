# Actual hosted Gemma 4 QAT box diagnostic — strict gate failed

Review-only, no production model change. [Actual completed GitHub Actions run 51759831429](https://github.com/awadaad/lplplwok/actions/runs/51759831429), job 160012190667; source commit `28e0c23db778ff9e6479002f6b4fae94fe4dbd8b`, tree `0dc06e7c635e92b0adbe8aef92f1be7b717f0a7a`, workflow `1d39886dd1bdcd3ac1554f00a514335d2630918f`. Earlier setup-only run 51759730885 stopped before any model download or inference due to missing FFmpeg; the setup correction did not change model, source, resource or semantic gates.

Exact frozen procedural fixture SHA-256 `2dddef13d816008e1b7f8a5692ea9eb1b91d3fd81aef08e543b6627170418c00` equals the prior native input bundle. Three independently decoded 1/4/7-second source frames (15/60/105 at 15 fps) and all four panel image digests match. No external media or audio acquired or generated. Verified official Ollama 0.40.17 Linux archive and exact `gemma4:12b-it-qat` manifest `38044be4f923e5a55264ed7df4eaac2676651a905f735197c504045140c02bd3` and all five blobs, total 7,151,003,754 bytes. Recorded actual backend version, model digest, 11.9B Q4_0 and 4096 context. All 11 offline guard tests passed before acquisition. Model and fixture lived only in the disposable hosted runner. See [numeric/structured actual receipt](hosted_gemma4_box_actual.json).

| Independent check | Actual |
|---|---|
| Strict complete final JSON | 10/10 |
| Typed factual states | 2/3: correctly closed/not-visible and open/yellow-star; actual open/empty interior incorrectly not-visible |
| Swapped positive panels | 2/2; row1 then row2, same correctly mapped source sequence [3,1,2], frames 15→60→105 |
| Missing phase | Correct abstention (row0) |
| Identical ordered alternatives | Incorrect preference (row1 instead of required row0) |
| Full strict 4K gate | FAIL |
| 8K representative capacity check | Not attempted: predeclared residency check failed closed |

The 4K actual ten calls took 175.082 s total, range 15.853–22.383 s, using seed 919, temperature 0, think=false, 192-token cap, 4 CPU threads and requested num_gpu=0. Prior native 8B test had different GPU hardware/context/token cap: do not compare latency. Available host preflight RAM 15,734,968,320 bytes and free disk 90,697,814,016 bytes, above unchanged thresholds; actual global host peak used 10,703 MiB of 15,982 MiB, baseline 1,081 MiB, 351 samples. No GPU sample was available. Ollama reported 8,491,106,302 resident bytes and nonzero size_vram 6,956,976,701 despite requested CPU-only execution, so the predeclared 4K CPU residency check failed closed; do not infer actual GPU residency or an 8K memory estimate from this contradictory telemetry. No second 8K attempt, no fallback model or retry.

**Interpretation:** correct relative ranking of the two present distinct orders alone does not establish factual state recognition or honest abstention. The explicit constraint solver must not infer the missing empty-interior fact, even though a joint visual choice happened to be correct. The native Instruct comparison had stronger typed fact coverage on this exact fixture but also failed its direct-row test. Neither is evidence of elite human creative performance. Do not select or adopt either model from this single synthetic test. Real rights-cleared silent family and visual production acceptance remain separate; no further alternative model acquisition authorized.
