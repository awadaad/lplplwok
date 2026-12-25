# Review-only native PTS visual scene evidence packet

Semantic scene relevance still lacks an independently validated actual
nonhuman/action model supplier. The existing acquisition receipt correctly
abstains from such scenes unless actual source-local positive evidence is
provided. Neither a source title, generic category/subject tag, hype
score, face similarity, replay heatmap, nor sparse AI label can establish
an interval of specific action. A scene label for a static object cannot
prove movement direction, drifting, a goal, or an artist performance.

## Native frame timestamp finding

The existing AI tile path decodes FFmpeg resampled images and associates
each with a nominal output-grid center, not the native source frame PTS.
The predeclared locally authored silent VFR fixture used six distinct
marker levels and one repeated terminal picture. Actual native local PTS
were 0, 0.8, 1, 2.12, 2.32, 3.2 and 3.72 seconds.

| Legacy grid label | Matching actual decoded source frame PTS |
|---|---:|
| 0.75 s | 0.00 s |
| 2.25 s | 2.12 s |
| 3.75 s | 3.20 or 3.72 s (terminal marker repeated) |

The first two labels materially depart from the actual source frame time
(0.75s and 0.13s). This fixture did **not** show a different visible marker
at the nominal presentation time, so it does not demonstrate a cross-shot
label leak. It does establish why the nominal grid is insufficient as a
native source/image/PTS receipt for strict acquisition coverage.

## Exact review-only packet

The candidate extractor requires a bounded local silent video edition
(one video stream, zero audio, exact SHA, <=30s/64MiB/2400 decoded frames;
2–12 distinct requested samples). It probes the native best-effort
timestamp and exact stream time base; selects the actual decoder frame
index; rechecks FFmpeg showinfo source PTS under copyts and passthrough
rather than inventing sample times; binds the actual source bytes,
local and native rational PTS, raw decoded pixel SHA, image shape/dtype,
lossless model PNG payload SHA and exact visual target to the packet.
Source stat/digest is checked before/after decode. Validation against
the source independently re-decodes claimed frame indexes and verifies
native timestamps and raw pixels; an internally consistent recomputed
packet JSON hash is not source proof. Original remote section clock
remains unverified, distinct from actual local file PTS.

A bounded structured response must echo exactly the received packet ID,
return each actual frame ID once, and label literal visible yes/no/unclear
evidence. It cannot supply timestamps or invent extra frames. A changed
payload/model/source, incomplete/malformed/contradictory response or
unknown observation abstains. Consecutive affirmative static-visible
observations only yield **advisory** same-shot spans between actual
observation timestamps with gap <=0.75s, never across known cuts or
unknown/absent frames. Dynamic action scope yields no automatic
intervals. Candidate intervals always carry verified=false.

The optional model review function uses only the existing locally
verified model/digest and existing exact-body evidence API, with one
bounded optional request and before/after source/model/body bindings.
It does not initialize, provision or download a new model. A structurally
valid model response is not proof of semantic correctness. The cloud has
FFmpeg/FFprobe but no available verified Ollama model service; no actual
model inference ran. The probe explicitly leaves AI unavailable rather
than starting a model. Mock model responses exercise request integrity
only and never count as positive semantic evidence.

## Actual local silent controls

The fixed controls were declared before decoding:
evaluation/semantic_pts_holdout.json exact SHA-256
6cd77df8d36bc27ac7c81b600131d8e5e33f4fa49186406ad66ea6d286eadb25,
Git blob a00d5fae996f0939280eb515a99ff9cf8e44b90a. Fixture video files
were authored locally (abstract red target shape, textured background,
occlusion, blue distractor, target motion and static return; native CFR
and VFR marker controls), with no external media/audio/model requests.
Source/video/image hashes are recorded per actual run. All raw temporary
pictures were removed.

Actual eight CFR frame requests resolved native local PTS:
4/15, 11/15, 19/15, 26/15, 34/15, 41/15, 49/15, 56/15 seconds.
Independent authored red-pixel fixture truth was yes/yes/no/yes/yes/no/
yes/yes, as predeclared. Three same-shot advisory spans are bounded
between the actual observed affirmative PTS, with no interpolation
across occlusion. Unknown response or an added known cut removes the
affected span. A requested temporal movement action abstains entirely,
even with affirmative static marker observations.

The actual creative acquisition receipt returns **zero** windows when
given these advisory intervals. When the fixture's independent authored
marker annotations are explicitly marked verified for this local
controlled test only, actual decoded quality/cut logic counts one clean
local interval 1.75–2.25s (0.50s). This demonstrates how a genuinely
independently established visual interval can supply the existing
receipt without broad raw-duration or metadata assertions. It does
not validate any real AI semantic interpretation of a car, sports
action, costume, object brand or artist.

Four targeted tests passed. They independently verify a malicious
recomputed packet digest with adjacent valid timestamp but wrong decoded
pixels is rejected against actual source; swapped/altered image bytes,
changed source, incomplete/duplicate/wrong packet response, uncertain/
contradictory static evidence, crossing cuts, temporal action abstention,
optional model exact-body/digest consistency and unavailable model.
The actual fixed CFR/VFR probe replayed successfully; the archived
results record source-local packets and the actual creative receipt.

## Adoption gate

This branch is **review-only**, no production selector or acquisition
receipt supplier imports it. Do not mark model observations independently
verified on the strength of the packet or the controlled abstract marker
tests. The next actual semantic quality gate requires source-authorized
silent local nonhuman clips with distinct real object/scene/action
contexts, independent source-bound positive/absent/ambiguous interval
labels and actual current verified local model answers, title-blind on
exact decoded packets. Test wrong near-neighbor object, occlusion,
on-screen text, hard cuts, brand/name claims, motion/action-only ambiguity
and source-time binding separately. Achieve meaningful static-scene
precision with honest abstention and actual positive recall before
routing any production verified relevance; temporal action additionally
needs validated temporal evidence beyond a static still. Use an already
verified model only. No actual model semantic accuracy or artistic
performance claim is made here.

Reproduce actual silent controls:
    python -m evaluation.semantic_pts_probe
    python -m unittest discover -s tests -p test_semantic_packet_review.py
