# Pre-download visual evidence: bounded, occupied and approximate

The user's footage search should not discard useful clips before actual inspection, and should not call a preview frame an exact verified source timestamp. The pre-download path now separates advisory provider stills from the actual downloaded-frame identity check; no download or post-download identity acceptance rule changed.

## Reproduced defects

The installed yt-dlp YouTube storyboard extractor (local version 2026.12.12) estimates storyboard FPS as total frame count divided by duration, full sprite duration as cell count divided by that FPS, and shortens the final fragment. The previous metadata cache discarded storyboard FPS. The previous preview path divided *every* fragment duration by full grid capacity, including the final padding cells, and its requested 24-tile limit still consumed every cell of at least two sprites. It also assigned provider numbered auto previews 25/50/75% timestamps without an actual source-time map, counted exact repeated pictures as separate match evidence, and penalized two sparse other-face observations by 0.50 relevance points.

Actual paired synthetic JPEG fixture: 125 valid 32×24 cells, two 10×10 sprites, one-second nominal spacing, final 25 occupied cells followed by 75 visibly populated misleading padding cells. Same synthetic source metadata and exact decoded tile pixels, no external retrieval.

| Measurement | Before | After |
|---|---:|---:|
| Preview rows with requested 24 | 203 | 22 (21 distinct occupied samples + one distinct untimed auto) |
| Padding rows admitted | 75 | 0 |
| Final occupied cell nominal center | 106.125 seconds, wrong | 124.5 seconds, estimate only |
| Numbered auto images with invented time | 3 | 0 |
| Identical auto image repeated 3 times | +0.45 relevance, 3 timed hints | one distinct untimed observation, at most +0.25, no timed hint |
| Exact auto matching custom hqdefault | Could imply source identity | No identity evidence |
| Subject title/tag score .45, other faces in 2 sparse samples | -.05, irrelevant | .45, probably relevant |
| Truly unrelated metadata, sparse other faces | irrelevant | 0, irrelevant |

The old final padding was interpreted as 106.375–124.875s. The corrected sample endpoints are .5 and124.5s; all 21 sampled tiles exactly match their expected decoded occupied pixels. A final physically truncated sprite may omit unused bottom rows without changing actual cell dimensions. Mixed invalid dimensions, another asset's metadata or sprite path, duplicate URL, missing/invalid spacing, and malformed duration do not invent timed evidence. A valid multi-fragment old cache can infer nominal spacing from the first full sprite; a lone old sprite without FPS cannot establish occupancy and falls back to untimed auto/metadata. Uniform saturated color padding is not spatial evidence.

## Meaning and limits

A hard total budget (default24, maximum64) covers sampled occupied storyboard cells and up to three numbered auto images. Exact decoded-pixel duplicates are removed only **within** a candidate and the valid storyboard observation takes precedence over an identical untimed image. The custom thumbnail is not passed to identity evaluation, and an exact-equal untimed preview is ignored. Distinct untimed images may contribute at most one advisory relevance increment. Other faces in sparse samples are logged as nonexhaustive, never a categorical negative veto. Multiple distinct verified-grid storyboard images may contribute the existing higher advisory relevance increment, not a proof of identity. Metadata score is rounded before applying the existing documented class thresholds.

The existing `preview_match_t` field is now only estimated centers of matched occupied storyboard samples, useful for approximate download hints. It contains no decoded source PTS. `preview_identity` carries counts and explicit timing limitation, not faces or private media. Actual asset identity and content still require downstream strict decoding and verification. The preview adapter checks exact expected candidate ID, provider sprite host/path, dimensions, and occupied cell count; unsupported metadata falls back rather than inventing time. It does not claim that provider pictures are genuine current footage, that nominal timing exactly matches decoded content, or that a face embedding proves the identity of a person. No video, audio, model or web request was made for these controls.

`tests/test_preview_evidence.py`: nine test methods covering the measured fixture, real decoded geometry, budget, last-cell occupancy, cache compatibility, candidate/URL/timing mismatch, exact duplicates and custom equal exclusion, advisory positive/negative controls and metadata FPS preservation. Mocked face vectors are authored oracle controls, not actual face recognition or viral edit quality.

## Exact c4 Telegram delivery geometry correction (pure controls; one shared actual gate pending)

Actual hermetic Telegram HTTP-edge run on
`c4ecaef49afe8f97091bf7f98eb08398a86f66be` / tree
`fcf8e99f681108772ad7be9e26bccad1e97a17f4`, receipt SHA-256
`7c40174d2267357f149ee87c25edbd96f42f7dfe5b356bdb3ff27f231c4a0b29`,
proved both generated selected HQ files independently probed at 1920×1080,
60fps, 360 frames and 6s. Both actually uploaded previews independently
probed at 1280×720, same 60fps/360f/6s and silence, but both multipart
metadata pairs were **1920×1080**. Each actual selected master had
359/359 different adjacent decoded gray frames, six dark frames, zero
selected black/frozen/flashcut/repeat/soft faults; exact preview/master
SHA binding and retry after one definitive simulated rejection succeeded.
The first natural request without an authorized soundtrack was explicitly
degraded; the second explicit original-source job was intentionally silent,
not degraded. This was not live Telegram transport or a Qwen/human quality
comparison. Actual preview content correspondence beyond audio/frame/clock
verification was not independently established. The official
[Telegram sendVideo contract](https://core.telegram.org/bots/api#sendvideo)
identifies width and height as optional parameters for the sent video;
[Video](https://core.telegram.org/bots/api#video) describes sender-defined
dimensions. No live mismatch-rejection behavior was observed or assumed.

This isolated correction preserves the existing preview encoder, HQ quality,
frame/audio verification and fallback. The already-verified preview receives
only a header-only actual single-video raster check (normal 2/3 raster or
unchanged HQ fallback), and exact SHA before/after verification. Its actual
encoded dimensions and SHA persist in the existing render checkpoint result.
A new optional review dimension pair binds the same exact preview bytes to
first-upload and queued/retry payloads. Wrong geometry, a replaced file, or
separately altered retry dimensions cannot be sent as that verified receipt.
Existing old reviews remain readable without newly invented dimension proof.
No extra native video decode or rerender is introduced, and no new visual
preference claim is made. HQ sendDocument integrity is a separate, coordinated
same-task correction.

Executed on exact isolated c4 child: 28 pure transport/metadata tests passed
(0.595s), including complete `test_outbox` plus the four explicitly mocked
`PreviewAudioBoundaryTests` controls for bad preview/HQ fallback,
verified preview, over-limit HQ preservation and geometry/file-race. New
adversarial controls exercise wrong 1920×1080 label, invalid/multiple/rotated
header, checksum and before/after file replacement, corrupted SQLite retry
dimensions, correct exact retry bytes, and real job-journal/checkpoint restart
with mocked render/HTTP boundaries. Prior actual silent preview test now also
asserts 64×42 encoded dimensions/hash, but is deliberately **not run** in
this pure slot. No actual decoder, model, protected media, owner PC or live
Telegram access in this correction. The next **single combined** hermetic
end-to-end run must independently verify actual 1280×720 metadata for both
natural-degraded and intentional-silence preview, exact HQ 1920×1080/60
artifact, same full frame/clock/QC checks and retry; actual HQ callback
proof and combined complete local/native gates precede release adoption.
