# Explicit literal story sample admission: independently verified source-relative clock

## Actual failed held-out case (preserved, not a model-quality conclusion)

Review-only hosted family run 51764988657, job 160028718915, exact source 53ba722b417e6d000e826195c169f1f613ac5132/tree10f6771e01d5466d118a1d6f31552a038acc051b, exact pinned Instruct manifest70e58e37... and isolated Ollama0.40.17. Both exact full hosted suites passed 847 discovered/840 eligible, 2 optional skips, seven previously excluded generated-audio fixtures. Family source raw and all three derived silent hashes verified. The actual model completed 11 ordinary local requests; **neither candidate dispatched any new factual request**, because both explicitly abstained `exact_sample_provenance_unavailable`. Both candidates had clean 360-frame silent exports; selected sequence `[1,0,1,0,2]`, no retained anchors, no newborn conclusion, chronology/receipt gates failed. The actual model was reverified (reported size 7,056,811,621 bytes, size_vram 0, context8192); host peak 10,846 MiB, production wall 912.318s. No factual semantics or high-quality editing claim can be made from that result.

## Isolated reproduction

The exact previously rights-reviewed CC BY3 silent source [Daniel Murillo pregnancy timelapse](https://commons.wikimedia.org/wiki/File:Time_Lapse_Pregnancy_-_6800_pictures_in_37_seconds.webm) raw SHA256 `5d4e385fb1f64c3d095cfb29b275b6ae9fd2bdc27b6e7777a3d935b34ebc4384` was verified before decode, with no audio stream. Derived same slices and settings under local FFmpeg7.1.6; these encoding bytes differ from hosted FFmpeg6.1.1 and **are not claimed byte-identical**. Local derived hashes a `89b613890309beab4f6a964ceae1db65796396c2ef35cb3b3492b020b65a0ecd`, b `57201887ebe5d75f600f1a49eb6e22605f722df0200e47ee53d412949cc3776b`, c `bbcf0e95a56b3447d4bdc246a15f76e48380606fd9b97f03ea432296b90ae380`.

Old `_story_frame_index` rejected the late/newborn source A before any samples because its actual `start_pts=507`, `time_base=1/15360`, format start_time `0.033008`, first frame PTS507, 353 strictly increasing frames. Other two zero-origin sources passed. This reproduces the failure mode on the exact raw source with corresponding local derive. The exact hosted derived clocks still require the decoder-only independent probe before new inference.

## Narrow correction, no inferred FPS or fabricated origin

Admit a nonnegative source clock only if video stream start ticks agree exactly with first decoded presentation tick, decoded ticks strictly increase, time base and relative duration are bounded, and the container start agrees with the stream epoch within half a microsecond (FFprobe's decimal representation). Negative/unknown/conflicting origins remain unsupported. For a positive origin, the exact indexed frame decoded with `-copyts select(n)` is independently compared with a real FFmpeg ordinary input-relative seek fraction ending one microsecond before the target (`-ss`, `-copyts`). Both outputs must show the exact same absolute PTS, filter time base **and identical JPEG bytes**. If the seek proof or any evidence fails, abstain; never extrapolate from nominal FPS. The exact source-relative sample time is `(absolute_pts - verified_origin_pts) * time_base`, rounded to integer microseconds for the existing Sample. Keep actual raw PTS, origin ticks/time, rational time base, exact image SHA and source digest in selected anchors and `story.factual_audit.source_clocks`. Explicit decoder failure reason/source/card is recorded, not private file names or image data. Zero-origin route remains indexed and exact. No model, source selection, story feasibility, identity policy or render timing is changed.

Local real-source positive-origin samples independently reproduced exact absolute PTS and JPEG from both methods:

| Requested | Decoded ordinal | Absolute PTS | Origin | Source-relative seconds | JPEG SHA256 |
|---:|---:|---:|---:|---:|---|
| .625 | 19 | 10235 | 507 | .633333 | a37964c639274e0b77eb66141cc3ae8be3c3c5ea9389d0d607964c64a9b0d4cd |
| .875 | 26 | 13819 | 507 | .866667 | 48d5f3b43551fb2b4b245f2d87a1abe6b918d536bf09cb57a4dd28b282426863 |
| 3.875 | 116 | 59899 | 507 | 3.866667 | eda5094b0ae1bfbd869d51e161ffbf05d565a67a484259562bec916b1320d805 |
| 8.625 | 259 | 133115 | 507 | 8.633333 | 9079fb2c7c6b0857d5e03c2d844a5e1e7551fcc603adfd8cfe471aa34f9c8b12 |

All eight source-card controls across A/B/C now pass exact decoded admission, including all four positive-origin proofs. Two additional authored silent CFR/VFR offset tests verify actual renderer-relative frame pixel match and wrong-epoch seek rejection; actual two-video container with earlier second-stream origin fails closed. Final adapter 10/10 tests pass (18 original standalone solver unaffected). No model inference, user footage, audio or permanent media artifact was used or committed. This is decoded admission evidence only; it does not establish semantic story quality, and no new actual assembly inference is authorized without exact hosted decoder proof and full independent suite.
