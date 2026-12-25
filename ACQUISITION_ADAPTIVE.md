# Adaptive footage acquisition and independently grounded identity

Exact baseline: cd06ee32422fda02d55094d8d9e66896a474918e, tree
415f11353f609e900faa8b0b4b861680fa99d132. The acquisition, candidate
ranking, prescreen, locale, and downloader function ASTs were identical
to published0041a113 and review a554dc5; the original identity-gallery
implementation differed only across those earlier reviewed versions.

## Verified baseline defects and changes

- The old search attempted guessed @handles, called their entries
  official, and gave them the highest discovery rank. Channel name
  substrings and Topic also acted as ownership proof and could seed a
  circular identity gallery. They are now uncertain metadata hints only.
- Only a deliberately separate trusted internal caller may provide exact
  subject/pixel-bound reference-thumbnail packets. Even three independent
  agreeing thumbnails establish an advisory visual cluster, not a person's
  name. Normal acquisition uses no such thumbnail bindings. A named owner
  reference or standard resolved Wikipedia entity with same-QID P18 imagery
  (one clear face) provides the named reference; disambiguation, a free-text
  first entity hit, a conflicting resolved entity, or multiple visible faces
  cannot establish it. Legacy guessed ownership flags are cleared without
  deleting verified library sources or actual identity evidence.
- Search requested subject identity and actual use-case lanes (performance,
  studio, portrait, context, archive, practice, action, reaction, or detail)
  rather than exhaust the generic most-popular results. The acquisition-only
  public summary retains full occupation description instead of the short
  title-card WORK label. A resolved alias/native Wikidata name is a search
  label only. Unknown subjects use neutral contexts; soundtrack requests
  do not invent a visual scene. The metadata prescreen scores each title/tag
  field at most once against source-resolved aliases with token boundaries.
- The old seen set marked short results before eligibility, preventing later
  short-allowed queries from seeing an otherwise suitable result. Canonical
  eligible IDs are kept in a persistent pool; short candidates remain in a
  separate deferred reserve until allowed, and untouched text-rejected
  candidates are not silently dropped when the first preview batch is done.
- Preview review rotates actual query-purpose and channel lanes, reserving
  one lower-ranked/text-rejected candidate when possible. This is discovery
  diversity, not independently verified scene diversity. The existing
  download candidate ranking/uncertain preference remains intact. No
  thumbnail similarity/dedup algorithm or downloader format/transport path
  is changed here; those are separately reviewed by the other branches.
- Old stopping checked raw 12 clips and 70 seconds, before the final
  identity/quality screen. New acquisition alternates bounded smaller
  batches with actual source-window review. It preserves all acquired
  candidates for the later planner; a lack of early proof never deletes them.

## Actual verified-window coverage, not raw downloads

The acquisition receipt helper must establish exact actual source-local
identity (where required), quality, and relevance. The caller validates
transport-bound SHA-256, unchanged path/stat and SHA before/after actual
analysis, actual local duration, and the trusted named reference. Legacy
authorized library files may be freshly bound; new remote sources without
a transport-bound hash abstain. No audio-bearing remote video is decoded
in this acquisition review. The requested section time is not a verified
actual original-source start clock. Until that separate proof exists,
source-local packets are unclocked and one best packet per provider video
ID contributes; do not sum overlapping/uncertain source spans. Exact
duplicate bytes count at most once. Verified clock intervals, when
explicitly established in a future source verifier, may union overlaps.

The actual receipt helper from the separate window-evidence branch is
required for live verified stopping. If missing, or identity/quality/
relevance proof is unavailable, the coverage is unknown/zero, not
fabricated from metadata. In a name-only brief, exact independently
confirmed identity windows can establish person relevance. Explicit scenes
and nonhuman subjects need independent positive semantic scene-window
evidence; no automatic semantic verifier exists in this patch, so those
remain honestly unverified. No user footage is discarded on that basis.

Initial planning headroom is **2× requested duration of verified usable
non-overlapping source time**, with 2–6 distinct provider source IDs from
requested length/pace, and a per-source cap. It is an editorial search
budget, not a guarantee of elite editing quality or independent creator
diversity. Work estimates expand from observed **new** verified seconds
per attempted source, not existing-library seconds or raw downloaded
duration. When enough verified options exist we can stop, otherwise
widen source-label/locale/short/reserve lanes. Safety ceilings: 32 query
calls (includes guessed handle metadata probes), 40 candidate previews
(includes a format-recovery retry), 24 source attempts, 8 review rounds,
small batches up to four sources, 900s soft no-new-work deadline. The
native transport's own in-flight bounds apply separately. No source count
or time cap is asserted to be a quality success; the progress report states
partial/unavailable coverage, restriction, exhausted promising candidates,
no improving verified results or a safety ceiling. All potentially useful
acquired clips remain available for independent final assessment.

Job-local AnalysisMemo uses the exact original raw analysis configuration
and file fingerprint to reuse compatible successful raw observations.
Identity/eligibility are recalculated on a fresh copy, not stored as raw
facts. Changed source/config invalidates reuse. The memo is never persisted
and is cleared on cancellation/failure or after competition.

## Offline controls and limits

A real gather call with mocked provider metadata, prescreen, transport and
hypothetical verified receipts reproduced the old premature-stop condition:
initial four sources produce 12 raw clips/96s, zero verified coverage.
New logic widens locale and deferred short lanes, reviews eight later
verified hypothetical source IDs, reaches 64s vs60s planned headroom, and
stops on evidence. All 36 acquired candidates were retained; no duplicate
attempted IDs; the previously short-rejected video was later prescreened
and used. This is **orchestration evidence, not actual external media
recognition**, artist identity or edit-quality proof.

Additional controls validate exact digest mismatch and mutation fail-closed,
raw memo reuse without identity-state leakage, owner-bound versus
thumbnail-only galleries, standard same-QID public reference versus
disambiguation, source-label metadata hint boundaries, candidate lane
reserve, exact duplicate/overlap accounting, source-block stop, and
unchanged soundtrack-specific semantics. All provider/media calls are
mocked for these orchestration controls; no real media/audio or model
downloads. Actual generated-silent local window evidence is validated by
the separate window-receipt branch and requires integration with actual
transport receipts before claiming verified end-to-end stopping.


## Direct visual reupload coverage

Exact file hashes and canonical video IDs do not identify a re-encoded
or cropped copy of the same action. Within one acquisition, the optional
bounded local observer reviews **only already qualified immutable silent
returned files**. It compares exact matching local receipt windows on a
complete fixed-30fps sampled playback clock, and discounts a duplicate
window only with dense matching appearance plus independently substantial
matching spatial/directed temporal motion. A fixed horizontal crop needs
unique registration throughout the local interval and no significant
independent movement outside the crop. Stills, conflicting/unknown or
higher declared nominal frame rates, partial decode, short intervals,
unsupported crops, ambiguous time offsets, different action and uncertain
evidence abstain. This is measured sampled visual overlap, not exact native-frame
identity, semantic relevance, verified remote PTS or artistic quality.

The proof is a direct SHA-bound window edge, not a guessed whole-source
group. Count only direct matches to a retained observed anchor; never
collapse a transitive chain, infer duplicate status from provider metadata
or reject a candidate outright. Fully matched windows need no additional
cached pixels, preventing duplicate reuploads from evicting their own
actual anchor. All candidates remain for later editor selection, including
alternative crops; only the acquisition stop/headroom accounting changes.
The ephemeral cache is bounded (8 retained packets, 48 MiB retained
pixel data, 256 direct edges/reviewed packets, at most 12 s per packet),
with no persistent pictures, thumbnails or media. If it cannot establish
a direct edge, normal conservative coverage accounting applies.

Actual independent silent local controls verify an initial re-encoded
duplicate batch cannot satisfy diverse coverage by itself; gather acquires
a genuine distinct action next while retaining every candidate. A single
changed frame and extra motion outside an otherwise matching crop remain
independent. Provider discovery/transport and literal fixture relevance
are controlled; no claim of external real-world semantic recognition or
human preference.


A narrow extension handles a new, **entire** shorter same-aspect qualified
window when it is directly contained inside one existing longer qualified
anchor window. Both actual local playback bounds must lie on the fixed
30fps sample lattice. Five actual endpoint/interior samples reject
impossible integer offsets with the same strict appearance gates; at most
eight preliminary candidates receive the full dense comparison. Exactly
one may pass; multiple possible offsets, partial overlap, missing bounds,
different action, occlusion, unsupported geometry or unknown clock
abstains. The edge binds the exact observed subinterval/offset and both
file digests, not original remote timeline coordinates. It suppresses
only the fully proven shorter window for coverage; the entire longer
anchor and all candidate clips remain. No indirect chain can remove
a window without its own direct retained anchor.

### Future review: incomplete requested-window portfolios

A pure exact-source audit of e90f87a4 found that a single engagement peak or
storyboard hint ended the interval plan prematurely. For a 120-second source
and three requested eight-second sections, one heatmap peak at 45 or preview
at 90 produced only one section; an interview's existing extra two requested
slots were also left empty. Nearby popularity could displace an approximate
visually matched storyboard position. These were requested-time scheduling
failures, not measured visual-quality failures.

Nine controls were preregistered (test blob cd18e74a17c90ce3982866e8fdb68d52ab94363a);
baseline 1 passed / 8 failed; corrected exact-source and actual imported tests
9 passed, network disabled. A further fixed-seed 2,500 numerical cases checked
nonoverlap, exact capacity, one-decimal source bounds, requested length and
repeatability. The corrected planner prioritizes approximate storyboard
positions, then distinct engagement hints, and fills remaining feasible slots
from dispersed source regions. It preserves the legacy no-hint positions
where possible (60 seconds: 5–13, 26–34, 47–55), never requests overlapping
sections, and preserves full requested length where feasible. On tight sources,
adjusts approximate hint placement minimally to retain full-window capacity;
a genuinely shorter source yields at most its feasible single window. Invalid
or out-of-source metadata is ignored. Extra interview/official limits remain
the existing bounded request budget, not evidence that the extra clips are
useful. Explicit source downloads are separate and unchanged. Actual remote
time mapping, visual usefulness, independence, identity, relevance, rights,
and successful decoding still need their existing verification gates; title,
engagement and preview remain advisory. No footage or audio was obtained,
decoded or generated; no full/render/Windows test or release claim.
