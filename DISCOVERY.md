# Find popular edits without downloading videos

The standalone discovery command finds **links to consider**, not videos to
play or reuse. A result matched by an automotive search may actually be
gameplay, or a repost. A view count says nothing about narrative coherence,
musical timing, rights, or what caused a video to succeed.

## Search one genre (optional, online)

Use the editor's Python environment, enable **YouTube Data API v3** in your
own Google project and supply an appropriately restricted API key via the
process environment variable `EDITOR_YOUTUBE_DISCOVERY_KEY`. Never place the
key in this repository, Telegram, a command-line argument, or a shared log.
Without a key the online command exits; it does not scrape or fall back to
other providers. The editor itself does not require this integration.

    python -m studio.discovery youtube --genre cars --public-subject "BMW M4" --cohort month --limit 12
    python -m studio.discovery youtube --genre rap --public-subject "Tupac" --cohort all --limit 12

These commands send the explicitly supplied **public subject** and a generic
genre phrase to Google's API, not an editing brief, footage, or private job
data. Don't put confidential material into this field. `--genre` choices:
rap, cars, football, basketball, sports, gym, anime, cinema, fashion, travel,
story, gaming, dance, vfx, documentary, other. A cohort of week, month or
year narrows the upload date; all has no date limit.

The client requests at most one official `search.list` page ordered by
`viewCount`, then one `videos.list` batch, both at most 50 results. It
keeps returned order, excludes missing/nonpublic/long videos, and displays
YouTube attribution through the source and canonical link. YouTube's
`videoDuration=short` means under four minutes, **not** verified Shorts.
Raw view and like counts are reported independently when present; missing
is null, not zero. No derived ratios, cross-creator aggregate performance
metrics, downloaded media, music, images, comments, channel analytics,
or retained API metric histories. API results exist only in this process;
avoid redirecting them to durable files. Network, access, and quota failures
are reported, not silently replaced by fabricated examples.

## Keep a bounded, independently permissioned catalog (offline)

For creator-supplied or otherwise licensed **non-API metadata**, import
UTF-8 newline-delimited JSON. Only use information you have permission to
retain from that source. This is not a tool for importing scraped pages or
relabeling API output. A provenance URL records your assertion, it does not
verify the license or activate rights to the underlying video or soundtrack.
The first implementation supports canonical YouTube video identifiers only.

    python -m studio.discovery import --data-dir ./local-discovery --file ./permissioned.jsonl
    python -m studio.discovery list --data-dir ./local-discovery --genre cars --public-subject "BMW M4"

Each object has these fields (no extra fields):

- `kind`: `creator_supplied` or `licensed_catalog`. `provenance` is a
  public HTTPS metadata permission/source URL without credentials, query
  parameters or fragments. The importer never opens it.
- `id`, canonical `url` (`https://www.youtube.com/watch?v=<id>`), `title`,
  public `channel_id` and `creator`.
- `observed_at`: time of the **original observation**, with time zone in ISO
  format. `views` and `likes` are optional exact raw nonnegative integers
  (or null); do not enter estimates such as "2M". Newer observations replace
  old ones; importing an old file cannot refresh its date.
- `genre`, optional `subject`, optional `cohort` (`all` by default).
  These describe the source query or curatorial grouping, **not** verified
  visual content. Only use a dated cohort when the source supports it.

An import accepts at most 5,000 rows per transaction. Invalid rows are counted
and skipped rather than retained. A catalog lists exact subject matches
first, then clearly labeled same-bucket alternatives, with at most two per
creator. Records deduplicate by canonical video ID across buckets. There's
no derived popularity ranking, no inference about the original creator,
and no cross-platform repost matching.

The small SQLite file lives under the specified data directory, separately
from the actual measured-reference database. Up to 50,000 works / 100,000
bucket memberships; oldest observations are evicted first. Every open,
import, or report purges expired offline catalog observations (30 days).
When idle the file is not accessed, so deleting the directory is the way
to immediately remove all local metadata. No job/Telegram settings or
credentials are stored. No API statistics are saved to this cache.
Keep the data directory and input files private; do not commit them.

## From a lead to evidence

The human-readable handoff is a canonical link and attribution, not an
asset or an automatic download request. If you separately have an
authorized local audiovisual copy of that exact work, place it in
`EDITOR_REFERENCE_LIBRARY` for the established editor research path.
For an independently reviewed, explicitly silent edition, the existing
`evaluation/curated_corpus.py` importer accepts a rights-checked manifest
(see README). FFmpeg/OpenCV measurements and optional local Qwen/Ollama
descriptions belong to that **separate** path. A similar title, repost or
engagement result is not proof of an edition match or permission.

## What this does not establish

Neither mode is connected to automatic editing decisions. Candidate rows do
not increase the measured-reference count, alter pacing/music/style priors,
enter director prompts, or grant permission to download anything. Authorized
visual analysis and local authorized audio still use their separate paths.
A broader list is not a larger measured library, and neither is evidence of
superior edits. Comparing blind viewer preferences on matched footage is
a separate test. No live-key test or live Telegram discovery is claimed.

Provider references: [YouTube search](https://developers.google.com/youtube/v3/docs/search/list),
[video details](https://developers.google.com/youtube/v3/docs/videos/list),
and [YouTube API Developer Policies](https://developers.google.com/youtube/terms/developer-policies).
No TikTok-wide discovery is attempted.
