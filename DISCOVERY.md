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

## Future-review multi-platform route (opt-in)

The installed yt-dlp 2026.12.12 can recognize known TikTok and Instagram
post/reel URLs, and tag URLs, but does not implement unrestricted textual
`tiktoksearch:` or `instagramsearch:` aliases. Extractor support is not
permission to access, analyze, or reuse content. The existing YouTube
discovery path and existing explicitly supplied links/local files are unchanged.

Official TikTok [Research Tools FAQ](https://developers.tiktok.com/docs/en/research-api-faq/)
excludes commercial users; the [Display API](https://developers.tiktok.com/docs/en/display-api-overview)
serves opted-in users' posts for display, not a general editing-source search.
Instagram [platform overview](https://developers.facebook.com/documentation/instagram-platform/overview)
and [Hashtag Search](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/hashtag-search)
require eligible professional account, suitable Unified/Facebook Login app,
App Review and approved purpose/permissions. Hashtag access is limited to
30 unique terms per account per rolling seven days and the documented
uses concern campaigns, audience management and similar brand cases. It is
not general access for this editor. Instagram's [media reference](https://developers.facebook.com/documentation/instagram-platform/reference/instagram-media)
also explicitly withholds media URLs for copyrighted/licensed audio or owner
download restrictions. Neither is bypassed. Research-only tools and the
existing legacy yt-dlp path are not repurposed as this provider.

### Independent creator catalog (works without an API account)

An owner may maintain the private, independently supplied UTF-8 JSONL
file `.editor_cache/library/_social_catalog/catalog.jsonl` in the existing
EditorAI data directory (under its configured cache). This file is not an
API response or scraped export. It contains at most 5,000 current compact
permissioned source declarations, read-only on each query; no raw posts
are downloaded or saved by it. Each row:

- `kind`: `creator_supplied` or `licensed_catalog`.
- `url`: canonical public YouTube, individual TikTok video, or Instagram post,
  Reel, or legacy TV URL. Short/redirect/login and arbitrary URLs are not
  resolved. Provider-qualified IDs deduplicate post aliases, not cross-platform
  repost identity or independent authorship.
- `title`, `creator`, `genre` (see list above), `subject` (the curator's exact
  subject label), `provenance` (plain public HTTPS metadata permission URL),
  `observed_at` (actual original timezone-aware observation time, within 30d).
- Optional `visual_grant` object: `filename` (portable basename inside the
  sibling `assets` directory), lower-case SHA-256 `sha256`, exact
  `duration` seconds, `scope` (`visual-edit` or `visual-analysis`),
  `rights_provenance` (separate plain HTTPS rights evidence URL),
  `reviewed_at`, `expires_at`, `video_only: true`, `reviewed_by_owner: true`.
  Only declare this when the owner has independently reviewed a grant that
  covers the specific source edition and intended uses, including any
  attribution and restrictions. It is a declaration, not independently
  authenticated license/ownership. Do not put credentials, private URLs,
  mixed audio/video editions, or music in this catalog. Unknown or invalid
  grants remain leads. Never claim a source is authorized just because it is
  public, has a permissive-looking label, or has a matching title.

For each subject job, exact subject/bucket matches from this catalog can
supply existing local picture candidates automatically when a current
`visual-edit` declaration, exact file digest, and independent video-only
stream/readability probe pass. The original source is left in place, not
duplicated into the person library. Later render and /again paths revalidate
the current declaration and same bytes, and reject sources containing audio.
Metadata-only, title-only, cross-genre, analysis-only, expired, missing,
conflicting, or changed files cannot enter this footage route. The existing
actual source-local identity/relevance/quality review remains mandatory for
verified coverage; even an admitted exact local picture is not identity or
scene proof. No source count is invented from the catalog. Remaining YouTube
queries continue as before; an unavailable YouTube route does not erase the
eligible local candidates. This does not auto-add references to the 68 measured
works, and the 30-day observation/grant-review requirement is not a license
expiration guarantee. The separately authorized analysis importer is unchanged.

### Optional public web-index metadata search

[Tavily's current permitted uses](https://help.tavily.com/articles/5880393096-permitted-use-customer-applications)
cover commercial products and personal projects, including its Researcher
plan, subject to applicable account terms and limits. [Third-party rights](https://help.tavily.com/articles/4716869118-attribution-third-party-content-rights)
remain with publishers; [non-generative Search requests](https://help.tavily.com/articles/5154685404-restricted-uses-ai-functionality)
are distinct from generated answers. The [Search API](https://docs.tavily.com/documentation/api-reference/endpoint/search)
supports a restricted domain filter. No account or spending is set up by
EditorAI; free-plan availability is not guaranteed. Standard Brave Search
terms [restrict AI improvement and storage](https://api-dashboard.search.brave.com/documentation/resources/terms-of-service);
it is not used for this purpose.

To enable only if the owner has approved the applicable provider use, account,
query subjects and any API spending:
- local environment `EDITOR_SOCIAL_WEB_ENABLE=1`,
  `EDITOR_SOCIAL_WEB_KEY` (never in chat, repository, command, or logs);
- `EDITOR_SOCIAL_PUBLIC_SUBJECTS` JSON list of explicitly approved **public**
  labels, e.g. `["Central Cee","BMW M4"]`. An exact label match is required.
  Never list private or sensitive subjects. Raw job brief, local footage,
  personal files and credentials other than the provider's own auth header
  are not sent.

At most one bounded basic search page per subject request uses fixed TLS
endpoint and explicit restricted `tiktok.com`+`instagram.com` domains, no
answer, raw content, images, favicon or auto-parameters. Only recognized
post identities and titles remain as transient leads, with metadata-only
status. No provider/page URLs are visited/downloaded, no scraping fallback,
no provider score, snippets, raw/hidden counts, or API response is persisted,
and no API lead flows into existing remote downloader or the creative model.
The underlying platforms may restrict index coverage; no live account,
API call or platform-wide discovery has been verified here.

Inspect locally without creating a job:
    python -m studio.discovery social --data-dir "<catalog directory>" --genre rap --public-subject "Central Cee" --purpose reference

### Same-song leads, not measured song usage

An optional `song` object on an independently supplied creator row has
exact descriptive `label`, `artist`, `title`, `version` fields (empty artist
or version when unknown). The separately opted-in public-web route uses
`EDITOR_SOCIAL_PUBLIC_SONGS` JSON list of the same four-field objects. Exact
label authorization is required and only those explicitly approved fields
plus generic genre terms are sent. Cross-genre matches remain labeled
same-song-metadata-only: title/artist/version labels are not exact recording,
source/excerpt timing, beat, effect or style evidence.

    python -m studio.discovery social-song --data-dir "<catalog directory>" --genre rap --public-track-label "Artist - Song"

The conservative future association comparison accepts no inferred song
offsets. An optional independently reviewed publisher timing declaration
(`song_association`) must bind the exact picture grant SHA-256, exact
recording-file and decoded-excerpt SHA-256, 48kHz start sample and sample
count, exact corresponding visual start/end milliseconds, separately reviewed
publisher timing-record SHA-256 and provenance and current review/expiry.
It must be the `publisher_exact_edit_timing_record` kind; no tempo/warped
mapping is inferred. Before comparing, callers still need the authorized
local `score.excerpt` recording/excerpt receipt and independently verified
visual-only exact source clock/timing-record receipt with matching digests
and interval. The contract-only test uses fictitious inert digests; no real
association has been supplied or verified, no protected recording was
retrieved, no source metadata becomes an automatic style or offset prior.

The reported Central Cee job had 127 metadata records but zero watched
references and no verified visual/identity match. A regression reproduces
that count shape with fictitious metadata, no picture assets, and asserts
zero analyzed pictures, zero new measured references and no automatic
footage/readable-media probe. There are still no verified rapper-vocalist
performance references in the existing measured library. Popularity and
metadata counts cannot repair the missing actual licensed, sampled, correctly
identified visual references. These changes are partial source/provider
architecture, not verified viral-quality edits or platform-wide live access.

Targeted local tests include existing YouTube discovery, measured68/style
invariance, existing adaptive acquisition, new provider options and access
fail-closed behavior, canonical aliases/scope/dedup, assumed local grants with
exact inert byte binding + mocked video-only probe and YouTube-unavailable
routing, changed-source refusal before render metadata, Central Cee failure
shape and exact supplied same-song receipt contract. No live media or API
calls, audio generation, full test, native Windows or release promotion.
