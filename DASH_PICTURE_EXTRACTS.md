# Three authored visual-only cinema observations (scoped evidence)

The current review tree contains **68 whole-work-indexed measured references**.
This review adds **three separately measured scoped works**, not three full
source records, and leaves the existing 68 seed and retrieval behavior
unchanged. A 30-second extract from a long film is not the whole work.
There is no full-source digest, complete story/audio/rhythm/effect observation,
verified virality or expert-versus-AI preference evidence.

Official University of Klagenfurt ITEC [2014 MPEG-DASH Dataset](https://dash.itec.aau.at/dash-dataset/)
publishes these films as technical test assets. The three original productions
are separately attributed:

* [Big Buck Bunny](https://peach.blender.org/about/) (Peach project, director
  [Sacha Goedegebure](https://peach.blender.org/the-team/), CC BY 3.0).
* [Elephants Dream](https://orange.blender.org/press/) (Orange project, director
  [Bassam Kurdali, final edit](https://orange.blender.org/bassam-kurdali/), CC BY 2.5).
* [Tears of Steel](https://mango.blender.org/about/) (Mango project, director
  Ian Hubert / Blender Institute, CC BY 3.0).

These are distinct authored projects but from one related Blender production
ecosystem. Do not equate three independent style votes, and do not infer
modern fan edit, rapper, athlete or car expertise. Original project rights
cover the identified visual works, not other character or soundtrack rights.

## Exact limited measurement

In advance of media retrieval, the exact MPD SHA256, AVC-only representation
and fixed 10-second segments at approximately 20%, 50%, 80% of the ITEC
edition runtime were locked. The script verified the MPD static and clear,
then each separate video initializer's one `vide` handler and AVC sample
entry. HEAD pinned size and strong ETag. Every fragment top-level box header
and all non-`mdat` metadata were checked via exact HTTP 206 ranges; each
fragment contained one `moof` with that exact video track and 240 samples at
its expected source clock. No `mdat` content was requested until these checks
passed. Each later object transfer was bound by `If-Match` and byte count,
the retrieved metadata compared, and the isolated init+fragment verified again
by FFprobe as one H.264 video stream, **no audio**. No manifest was opened by a
player or FFmpeg; no audio representation, music, model, whole film or private
media was requested. The local sample was stream-copied to a zero-based clock,
measured with the existing production `measure_clip(visual_only=True)`, and
reviewed visually at explicit source-time stills. All media and review images
were deleted. Only metadata and numeric/descriptive evidence remain.

| Work | source duration | measured windows (seconds) | histogram changes | bounded spans / scope coverage | transport bytes including metadata |
|---|---:|---|---:|---:|---:|
| Big Buck Bunny | 596.46 | 110–120, 290–300, 470–480 | 5 | 2 / 23% | 1,891,392 |
| Elephants Dream | 653.79 | 130–140, 320–330, 520–530 | 2 | 0 / 0% | 2,070,929 |
| Tears of Steel | 734.17 | 140–150, 360–370, 580–590 | 4 | 2 / 15% | 2,675,017 |

All three have 30 seconds actually measured, 9 exact picture fragments,
6,637,338 network body bytes (including 63 metadata ranges and 3 MPDs and
initializers) in 21.834 seconds on the cloud PC. None covers the whole
film; none qualifies for a pace prior. No soundtrack was fetched.
The measurement algorithm's histogram changes are candidate visual events,
not a verified cut list. Manual observations identify clear changes of
composition/scene at sampled times; in Elephants Dream one histogram event
may be lighting rather than a cut. This is intentionally a scoped descriptive
resource, not a gold frame-boundary label or proof of quality.

The exact publisher URLs, ETags, lengths, SHA256 content digests for every
MPD, init and fragment, measured sample coordinates, FFprobe metadata and
manual visual observations are in
`evaluation/dash_picture_extract_evidence.json`. One SHA per source fragment
is not a whole-film SHA; the `full_source_sha256` field is explicitly null.
The exact script and actual source-tree digests are recorded. The bundled
reproducer adapts only invocation and output path to the checkout; it does not
run during ordinary tests or startup.

To reproduce only after independently reviewing source rights/availability
and explicit approval:

```
python evaluation/dash_picture_extract_probe.py --approved-picture-only-sampling --output-dir /disposable/empty/folder
```

This does not fetch models, write an index or change the 68 reference seed.
Optional `--keep-contact-sheets` allows manual visual review and requires
immediate deletion afterward. If any metadata, ETag, fragment track, timing or
size check fails, the source is excluded. No fallback to a multiplexed
edition. Network body caps: 24 MiB per source, 8 MiB per picture fragment.
Do not retry throttled publishers or modify the preregistered sources to
inflate coverage.

Other bounded discovery routes did not yield qualifying media: PeerTube
candidate expressly described as silent had audio in every downloadable
encoding; archive remix contest candidates' exact audio-free editions were
unverified; Library of Congress historical race film item catalogs resolved
but file-metadata access returned 403; Shaka/Sintel, Bitmovin/BBB and
DASH-IF/Elephants Dream metadata endpoints timed out directly. No media was
fetched from those routes.

## Separate advisory integration (review-only)

The optional scope-aware route is separate from the 68 source-bound profiles:
a checksum-pinned local reader validates coordinated observation and provenance
and deduplicates titles already in the bundled measured seed. These three
works share one conservative production cohort and cannot cast a measured
vote. `/library` reports a separate scoped-work count and an optional narrow
brief match. It does not initialize databases, search, download media or invoke
models.

The brief gate allows only an explicitly requested visual work or a specific
genre and actually observed scene/coverage match. Broad cinematic language,
unrelated genres, ambiguous matches and negative constraints abstain. A
matching brief alone does **not** enter planning: two compatible, literal
accepted visual observations on actual eligible source cards must already
exist. If absent or inconsistent, the original story prompt remains unchanged.
A positive match can supply at most one short observed composition relationship
to the existing story-treatment call, with explicit limitations. Source-time
coordinates are reserved for audit; no shot length, pace, numerical style,
effect, music, identity, quality, source footage or scene-order prior is passed.
The native source observer, title generation, soundtrack selector and effects
context are untouched; no extra inference or source-card exclusions.

The locked 30 behavioral fixtures in `evaluation/scoped_advice_cases.json`
were written before implementing the route. All 30 pass (14 narrow or explicit
visual references, 16 abstentions). These are intentionally narrow regression
fixtures, not a held-out empirical retrieval-quality claim. Actual planner
fixtures verify unchanged source observation context, eligible cards, numeric
assignment and strict story response validation with a fixed model response;
an unrelated source uses the exact original prompt. Missing media or unknown
visual observations abstain; the current native model may consequently not
use this advice in many ordinary edits.

**No measured creative utility claim.** Production promotion requires a
separate actual model/render gate to show grounded useful use without changing
unrelated output quality; do not count this as a human-preference win.
