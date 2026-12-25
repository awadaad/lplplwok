# Optional Telegram reference evidence

A normal single brief still starts an edit without a survey or extra approval.
`/library` and `/review` are optional, owner-only diagnostics, not more job steps.
The ordinary Telegram dispatcher already restricts editing to private permitted
senders. These two commands additionally require the paired owner or a sole
explicit authorized ID; a shared editing allowlist is not owner authorization.

`/library` reports **unique measured identities**, legacy editor metadata-only
leads and fresh permissioned catalog leads separately. The underlying inventories
are not additive: a public provider ID can also be present in measured evidence.
The measured inventory validates recorded provenance and profile shape, deduplicates
local and curated content hashes, and uses the actual editor lexical retrieval
(max 12 results, including the production relevance and per-creator cap). Genre
queries overlap. They are advisory query matches, not verified content categories,
identity, quality or popularity. Pace and visual-description counts reflect
stored available information, not a model's actual judgment of the current edit.
`/library rap Tupac` separately reports the rap genre query, brief query matches
and exact subject-bucket membership in the permissioned metadata catalog. Other
buckets are cars, football, basketball, sports, gym, anime, cinema, fashion,
travel, story, gaming, dance, vfx, documentary and other. A missing database is
not an observed zero, malformed/unavailable data are reported as such, and an
expired catalog hit does not count. Counts are bounded and no titles, paths,
creator identifiers, URLs, engagement values, model text or private briefs
are echoed. The read-only DB connection never initializes an index, prunes it,
scans media, fetches metadata, starts a model or updates the reference/style prior.

The optional coverage diagnostic uses only validated, deduplicated recorded
scope fields and explicit reviewed cohort identifiers. On the exact 68-source
seed this reports 11 full declared visual durations sampled, 57 partial-window
profiles, and 6 supported bounded-cadence profiles. The 64 policy vote units
(6 works in 2 cohorts, 62 ungrouped) do **not** establish independent creators.
A local or older profile without recorded source-coordinate windows is unknown
scope; conflicting same-content scope/cohort records abstain instead of
inventing full coverage or treating ambiguous records as independent votes.
For an explicit brief, the same actual user visual-domain/scene eligibility
route is previewed from its supplied visual topic text only, not the broad
genre bucket or speculative music/discovery terms. It reports direct measured
context, withheld content-only candidates, and generic cross-style advisory
counts separately, alongside the unchanged lexical and discovery advisory
counts. Generic ideas do not become direct style/pace votes. “Car night” can
have a broad automotive example without nighttime proof; “car drifting” or
unverified rap-artist scenes can correctly have no eligible direct evidence.
Use an explicit subject/scene in the brief, rather than assuming genre query
membership is verified coverage. This is a read-only approximation of actual
eligibility, not a fully analyzed job, identity, precise action or quality claim.
No title, prompt, source path or creator identifier is echoed. The two frozen
24-case reference/subject evaluations independently check this report against
the actual production route; no retrieval or style algorithm is changed.

`/review` is the latest **locally recorded Telegram-acknowledged preview**
for the verified owner and current bot. The selected render's durable job ID,
trial ID, HQ master and upload-preview SHA-256 fingerprints and compact measured
candidate/QC/reference summary are bound at finalization. Only a successful
`sendVideo` result with a positive message ID, timestamp, video and the identical
private chat can create a receipt. The submitted preview bytes are checked before
and after upload. Hashes describe the local source files, not any Telegram
transcoding or playback. The command displays the recorded evidence without
private titles, paths, prompts, URLs, credentials or media. Unavailable
measurements remain unavailable; counts are not subjective quality votes.

If the first upload fails or its acknowledgement cannot be verified, the exact
preview copy and its bound review evidence remain pending. A verified retry
commits the receipt and deletes the pending database row in one SQLite
transaction. The new side tables leave the original outbox schema usable by
pinned older engines, whose untracked sends cannot create these receipts.
The newest locally recorded Telegram message ID determines the report even
when an older render is retried later. At most 200 receipts per bot/private
chat are retained. The existing `delivered` checkpoint remains a local
handoff/deduplication marker; it can also mean queued for retry, and is never
review evidence. The editor can recognize a persisted receipt on restart before
that marker was written, so it avoids an unnecessary repeated upload.

Old `last`/`outputs` entries, feedback, untracked previews and pending uploads
cannot establish delivery. If no verified receipt exists, `/review` explicitly
says so. A crash or loss of local persistence after Telegram accepts the send
but before the receipt commits leaves a narrow ambiguity: an outbox retry may
send another copy, and a successful initial send may have no saved review. It is
not possible to guarantee exactly-once remote delivery across that boundary.
The report is acknowledgement, not evidence that the owner watched the video,
that the chosen soundtrack fit, or that a human panel would prefer the edit.

The permissioned catalog and editor's measured reference index are still separate.
No external API or media operation is authorized by these commands; the discovery
catalog's 30-day freshness cap remains enforced without altering stored state.
The user’s actual goal, autonomous jaw-dropping edits preferred in blind tests over
expert human editing, still requires independent real-world validation.
