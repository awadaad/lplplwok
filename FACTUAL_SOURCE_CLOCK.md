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

## Actual cross-version decoder-only result and exact single-output proof

First hosted decoder-only run 51769067225/job160041822803 on exact2637de9... passed setup/runtime6.1.1 and ran the full 849-discovered/842-eligible tests, but failed the new authored offset CFR/VFR test (`relative_seek_pts_mismatch`, 839 pass +2 optional skips +1 fail). The exact public source acquisition was skipped; no model. Do not treat the initial local positive-offset proof as cross-version validated.

The tiny authored-only diagnostic first stopped at missing FFmpeg (51770241270/job160045608372; no media or decode). One setup-only official package retry 51770400510/job160046141044 reproduced the exact authored CFR/VFR clock on Ubuntu FFmpeg6.1.1-3ubuntu5: source origin4096 ticks at1/10240, first positive 0.4s, adjacent frame JPEGs distinct. All six ordinary `-ss` + `-copyts` samples were byte-identical to their indexed JPEGs and their **first** actual showinfo PTS was the exact indexed absolute tick (5120,9216,11264 in each CFR/VFR control), but FFmpeg6.1 also logged decoder lookahead frames downstream even when `-frames:v 1` limited actual output. Local FFmpeg7.1.6 logged a single frame on the same commands. For example, 6.1 CFR relative .099999s reports showinfo PTS5120,6144,7168,8192,9216,10240,12288, while the actual only output JPEG exactly matches indexed PTS5120; relative sample .699999s yields 11264,12288,13312 and the first JPEG exactly matches11264. All six ordinary no-copyts/start_at_zero modes also had identical single image outputs; incorrect absolute-seek approach matched zero.

The child correction uses explicit `trim=end_frame=1` in the independent relative-seek filter graph **before showinfo**, so its verification is scoped to the one emitted output picture, not downstream encoder lookahead. No multi-PTS receipt is accepted: the original exact single absolute PTS/time base and JPEG equality requirements remain. The independent hosted decoder probe uses the same explicit filter output cap before its own showinfo evidence. No inference or human quality claim; the corrected exact full+silent source proof remains required.

## Exact hosted independent decoder-only success

Run 51770957934 / job 160047946759 on exact corrected source `6848416c90b8bf6a9dfc2b414104deee76381365` / tree `b57673096ca824d42f5e02b5a822109c0fa8a20e` succeeded on the original hosted FFmpeg/FFprobe6.1.1-3ubuntu5. Full independent eligible suite 849 discovered, 842 run, 840 pass and two optional skips (309.506 s; exact seven prior exclusions) passed **before** any source acquisition. Raw SHA and all three previous hosted-derived SHAs matched exactly. The old zero-origin rejection is conclusively reproduced on the byte-identical late/newborn source A: actual format start0.033008s, origin507 / time base1/15360, first PTS507, 353 decoded frames. Source B/C zero origins360/390 actual frames. All eight fixed actual source-card samples passed; four positive-origin samples independently matched the indexed absolute PTS and exact JPEG through the explicitly one-picture relative seek. Wrong-origin verification rejected. Actual A ordinal259, absolute133115, relative8.633333s, exact hosted JPEG456cf3cf056a2ad0e8ea644a0896db4455bf51c686622bb1b9989904d86db053. This is the exact decoder-only fix, **zero model calls**, no source/media artifacts, not proof of model semantic understanding, full actual narrative, or human preference. Complete numeric actual receipts in `evaluation/factual_source_clock_actual.json`.

## Future review only: canonical global video stream binding (pure controls)

**Not an actual corrected-picture result or release.** Parent exact
`e90f87a4cb1cf602af41906c316dc474f07965e6` / tree
`fa551075b97c0a249f7e3d960b4c75a0cb359406`. Previously measured silent
baseline, frozen script and numeric receipt:
[review 7dc385c1383b688b8d8f5c5edfcd70ad4b88cfdf](https://github.com/awadaad/lplplwok/commit/7dc385c1383b688b8d8f5c5edfcd70ad4b88cfdf).
The first non-attached primary (red global stream 0, 96×160,24fps) supplied
metadata and story PTS/JPEG; FFmpeg auto selection and actual ShotReader
instead decoded blue stream 1 (320×180,30fps), with exact independent
hashes. Native single-track and real+attached-art (mux reordered artwork
last) controls were safe. Factual picture matching correctly refused the
wrong raster; logical zero PTS alone did not establish stream identity.

This isolated proposed runtime binds the established first non-attached
policy to a validated global stream index, never default/high-resolution
alternate. Explicit FFmpeg maps cover source frames, ShotReader, dense
cuts, direct grabs, repair thumbnails, local section cutting, and visual
reference/template analysis. The multi-video selected duration/origin
must be explicit and compatible with the file-local clock; unknown or
invalid selected geometry/rate/index refuses admission rather than
silently stretching a longer alternate. Existing single-temporal-track
clock, SAR/rotation and raster logic remains the intended unchanged
control. OpenCV source samples remain unchanged for unambiguous single
video; multiple-video native samples explicitly map through FFmpeg and
optional native PySceneDetect abstains where its stream is unbound (the
mapped dense cut evidence remains available). No audio stream selection
or master QC changes. Existing source-byte and tool identities continue
to apply, with stream-aware analysis/cut cache schemas and source-review
indices. Factual Sample, exact card clock receipt and actual picture
comparison carry the global index; mixed indices for the same source
hash reject, and a legacy receipt lacking stream index is interpretable
only for an unambiguous single-video file. New visual reference profiles
retain the verified input-byte hash, selected index/count/policy solely
as audit provenance, not technique scoring. Older observations remain
historical/unbound; no retroactively reassigned track or reference count.
Explicit local RefDB rebuild reuses only the bound content+stream, without
losing historical evidence when an attempted refresh fails. Separate
genre/window aggregation provenance changes remain an independent lane.

**Executed now:** six tests in
`test_cut_evidence.SourceStreamBindingPureControls`, all passed (0.604s on the final stable-local-key guard). Mock FFprobe/FFmpeg transports only, no subprocess, encoded
media, owner PC, model, music, or network. Checks include primary global
index5 with earlier attached artwork/audio and larger default index9,
selected 2s versus container5s, actual metadata rotation/SAR calculation,
key change and ambiguity refusal, map/ShotReader command equality,
exact receipt index/PTS/JPEG + legacy multitrack rejection, native detector
abstention, stream-aware factual/cache and visual reference hashes,
immutable receipt re-registration and legacy profile behavior. Pure
assertions prove command/provenance wiring, not real codec pixels.

**Required next acceptance, not yet run:** recreate the exact previous
silent fixture and compare against independent explicit native stream
reads and existing baseline hashes. For dual track, both actual raw
stream and actual ShotReader must now equal prior primary red index0
(BGR hash `265592526cd24cd3c0d9dddf704f6f4472ce7f8a471a0c817c392a98351987e8`),
never alternate blue index1. Exact indexed JPEG and factual reader pixel
must match the same selected source/clock with explicit index; legacy
multi/contradictory index must abstain. Verify actual primary16 native
frames and later source clock 2/24, unchanged single+cover picture and
clock, meaningful directed grabs, reference frames and repaired source
windows. Reproduce actual global nonzero primary if a container can keep
attached art before it; earlier controls did not establish such a case.
Validate unequal durations and ambiguous starts separately. Run existing
eligible complete local suite, native Windows software checks, and actual
Telegram end-to-end gates before integrating or advancing main. No new
human-preference or creative-quality claim.
