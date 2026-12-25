# Actual multi-video stream-selection baseline (inert review)

**Not a corrective patch, release, installer or claim of improved quality.** The accompanying exact preregistration, script and numeric receipt are from one actual short local video-only baseline on commit `e90f87a4cb1cf602af41906c316dc474f07965e6`, tree `fa551075b97c0a249f7e3d960b4c75a0cb359406`, FFmpeg/ffprobe 7.1.6. Source matches exact release; no runtime modifications. Script exit 0. No user media, audio/music, downloads, model or final edit render. The procedural sources were ephemeral; per-source and decoded frame hashes are in receipt.json.

| Fixture | Metadata-selected real stream | Actual ffmpeg_frames | Actual ShotReader first frame | Actual exact story JPEG and factual raw decoder | Factual raw picture equals reader |
| --- | --- | --- | --- | --- | --- |
| Single | index 0 / 96×160 / 24fps | red index 0 | red index 0 | red index 0 | yes |
| Dual-video | index 0 / 96×160 / 24fps, nondefault | **blue index 1 / 320×180 / 30fps** | **blue index 1**, scaled into 96×160 on logical 24fps | red index 0 (16 native frames) | **no** |
| Real + attached artwork | index 0 / 96×160 / 24fps | red index 0 | red index 0 | red index 0 | yes |

Actual independently mapped first BGR hashes in the dual-video fixture: index0 `265592526cd24cd3c0d9dddf704f6f4472ce7f8a471a0c817c392a98351987e8`; index1 `73c79755ea2473db603e48e88200d1e571cdd90e4d1e0149483399aa8392d245`. Both actual default frame decoder and ShotReader return the exact second hash. Independent factual raw reader target returns first hash; story JPEG visibly red. Both logical reader sample0 and native first PTS are zero, so clock agreement cannot prove picture/stream agreement. Metadata dimensions/rate belong to the first non-attached stream, but actual decoded picture is the larger/default alternate. Neither stream is proven to be the user's intended track; this is a consistency defect, and an ambiguous source should not silently mix streams. The existing actual factual-picture equality gate correctly detects that mismatch (false). Ordinary creative source reading can nevertheless frame the alternate using the primary geometry and clock. No claim about final rendered pixels until separately tested.

In attached artwork fixture, MP4 mux reordered the real temporal stream to index0 and art to index1 despite map order. Actual explicit artwork decode is yellow. All existing production paths chose real red stream, so this is a *safe observed control*. A preceding-art failure remains structural/unobserved, not asserted as reproduced. Preserve safe controls and exact single-video selection; the next proposed work is an explicit canonical source-stream contract or fail-closed ambiguity before real decoded evidence, not a local frame-only patch masking the mismatch.

Hashes of original exact preregistration, baseline script and receipt respectively:
- `602bbe702e766708f432a54d3b8189bf610c86271ae9e10eb7b83d4b351bc648`
- `cbc551c272c02a13a54321fd367a03f328f44248f9e145b7b246b82a2e5430ec`
- `8ef6454af6b8a2c64a220c851495e2df68034a52add9433f21da84828ce6f0e1`

Run only in separately approved resource slot, exact checkout; set a fresh isolated EDITOR_DATA, EDITOR_AI=off, EDITOR_RIFE=off, PYTHONPATH to verified checkout. Invoke baseline.py with isolated receipt JSON pathname. The script constructs tiny video-only controls in a temporary directory, validates actual hashes, removes temporary sources on completion. No owner PC or runtime fallback involved.
