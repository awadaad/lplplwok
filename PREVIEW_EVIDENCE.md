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
