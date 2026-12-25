# The rendered critic sees short writer shots in color when the compact budget permits

Previously the chronological grayscale sheet included a real frame from
every writer-allocated shot (when feasible), but the eight-frame color
subset was selected only by temporal spacing. On a short inserted shot it
could show **none of the actual colors**. The sampled color panels could therefore be identical despite an observable
chroma difference in the original encoded edit. A complete-material equality
claim also depends on the actual grayscale decoder.

Keep every original baseline color frame and every grayscale frame,
including actual first and last frames. Add up to four color representatives
only for writer shots absent from the baseline color sheet. Prioritize the
shortest omitted window and writer order; choose its existing actual
sequence sample nearest that window's midpoint, not a reconstruction or
seek approximation. Never shrink the native tile geometry, replace a
baseline frame or add another duplicate representative. Nine actual color
tiles use a compact chronological 3×3 grid rather than a 4×3 grid with three
blank cells. Eight or fewer retain the original layout. Color extraction is
still the same one exact frame-number-selecting decoder call; the prior last
frame is retained. The candidate pixel cap 850,000, pair cap 1,700,000 and
prompt byte cap are unchanged. Where the budget cannot cover every shot in
color, the critic sees the explicit grayscale-only shot IDs and must not
infer their color or colored details. Validation independently recomputes
the exact permitted frame plan, owners, times, dimensions and image-byte
hash. Neither missing color evidence nor a valid answer changes technical
rank or the swapped-vote requirement.

## Actual encoded paired visual control (original Linux FFmpeg 7.1.6 measurement)

Independently authored silent 320×180 H.264 at 30 fps, 8 seconds, writer
shot counts [35,15,50,80,60]. A foreground emblem in the half-second second
shot (frames 35–49) is neutral in A and colored in B. Input and output use
the same matrix metadata; on the original Linux run, decoded grayscale bytes
are **identical**, and actual QC flags are all empty. Both masters have exactly 240 frames and
identical decoded silent audio and technical rank; measured mean join cost
is .114 for both. The authored visual is a control for what is visible,
not a rating or proof that either color is the better creative choice.

* Old color frames: [0,31,58,90,122,151,182,239]; only 4/5 writer shots
  represented in color. The unchanged 33-frame grayscale sequence contains
  actual frame 42 but cannot reveal its hue. Actual independent color
  extraction at 42 shows 0 vs 486 red-emblem pixels using the same fixed
  channel-dominance predicate.
* Old grayscale and color panel bytes are equal between A/B, and their
  complete comparison materials are identical. The unmodified production
  reviewer abstained as indistinguishable, without requesting a model vote.
* New color indices: [0,31,42,58,90,122,151,182,239], now 5/5 actual color
  writer shots. All prior raw color samples are bit-exact and the grayscale
  JPEGs are byte-identical to the old sequence. The new actual JPEG tile
  shows 0 vs 501 red pixels; marker centroid matches source decode within
  1.5 pixels and thresholded area within 10%. Existing color tile resolution
  stays 192×108. New color panel 596×395 (old 793×265); actual complete pair
  pixel count 983,892→1,034,442 (+5.14%) within the original cap. The
  previously measured 9-second 5/3-shot pair already represents all color
  writer shots and retains exactly its old eight color samples.
* Complete material SHA-256 (concatenated exact color JPEG bytes, exact
  grayscale JPEG bytes, deterministic sorted compact JSON coverage).
  The previous material schema is reproduced from actual legacy pixels,
  not a fabricated answer:
  * Old A and B: `59b0c87c462d4707e80fe5b21ac0b72f6e862b7e3a58b73042808d83802d3bec` (pragma: allowlist secret)
  * New A: `28c13b18d2726c528daa9f72c4d20c4b5dfcf60cc970700f539e555ce30a29c7` (pragma: allowlist secret)
  * New B: `0616a2098f2c3fcd69b9158da3d27d87c153e2c930a77d402369966d767217f1` (pragma: allowlist secret)
* The existing independent comparison binding rejects valid-looking old
  missing-shot evidence under the new schedule. Both forward and swapped
  protocol-only mock requests receive all four exact actual image byte
  sequences and the corresponding immutable, ordered coverage. A null
  answer still abstains; the mock winner only checks the transport path.
  Dense portrait, square and landscape schedules retain every baseline
  sample, prioritize the shortest missing shot, add at most one view per
  previously omitted shot and remain under the fixed candidate budget.

The improvement supplies real visual evidence previously absent; it does
not infer unsampled within-shot motion/chroma, fine detail, subject identity,
music or taste. No model was downloaded or invoked. There is no native
model-context, human preference or superior creative-quality claim. Actual
blind same-input human comparison and a genuine local model inspection
remain necessary.

## Native Windows 9.1 diagnostic and exact cross-platform test contract

The unchanged authored source fixture was independently decoded on the
release's actual hosted Windows FFmpeg 9.1 (run 51782861093, job
160086113473, exact e90f87a4 source). Native Y planes were bit-identical
in the two actual H.264 masters; the U and V planes each had 4,755 actual
changed samples, exactly the intended −48/+67 changes within frames 35–49.
Unlike the earlier Linux result, production 96×54 gray decodes differed in
2,284 values (maximum absolute difference 15), all within those same fifteen
frames. Explicit BT.709/range flags reproduced the production conversion;
extracting Y directly changed the baseline gray raster and is not a runtime
fix. The original eight-sampled color JPEGs and comparison contexts were
still byte-identical; the actual gray JPEGs and **complete** old comparison
materials were not. We do not claim indistinguishable model inputs on this
Windows build. Actual technical ranks remained equal; join costs were
.1147 and .1155, both masters 240 frames, identical decoded digital silence,
and no technical faults.

The actual added frame42 had zero vs 472 red pixels independent of the
review sheet, and zero vs 500 in the actual JPEG tile (centroid error
.282 px). All old raw color views were retained, actual sample hashes
matched and five writer shots were represented in color. This establishes
the correct invariant: the old **color** evidence omitted the mark's hue;
the new color tile exposes it. It does not prove that the old grayscale
sheet conveyed no information about the object. The test now independently
checks exact decoded native Y and authored U/V masks, no gray differences
outside the intentionally modified shot, exact old raw color/JPEG equality,
unchanged per-candidate grayscale and prior color views, identical actual
contexts, budgets and prior technical/marker thresholds. Where the actual
whole old materials are equal it still requires the original no-model-call
abstention and exact equality. Where gray conversion supplies different
values it records that measured difference instead of claiming equality.
No color or grayscale decoding runtime, scoring, model protocol or artistic
quality threshold is changed; no new model or human preference claim.

The amended actual test and existing sampling-budget control passed locally
on Linux FFmpeg 7.1.6 (2 tests, 3.066s). The native Y hash and exact 4,755
U/V-mask changes per plane, zero scaled-gray differences, actual raw/JPEG
red counts 0/486 and 0/501, all historical hashes and budgets, and the
original no-model-call equality branch were retained. Native Windows
acceptance of the amended test remains pending; the prior targeted Windows
measurement was diagnostic evidence, not a passed amended test.
