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

`/review` is deliberately fail-closed in this checkpoint. The current saved
`last`/`outputs` entries exist before Telegram delivery, and the `delivered`
checkpoint is also written when a retry payload has been queued. Neither proves
that Telegram accepted a preview, and a feedback record does not bind delivery
and the exact selected trial. A reliable delivery review needs a receipt written
only on successful initial or outbox send, with an immutable output/job/trial ID
binding the selected rendered master's digest to its comparison, QC, actual
reference summary and confirmed Telegram message receipt. Both delivery paths
must maintain that record atomically and survive retries/restarts; missing or
inconsistent evidence must remain unavailable. Until that is implemented, the
command says the latest delivered edit's actual review cannot be verified,
not that some saved edit was delivered. It does not expose private paths.

The permissioned catalog and editor's measured reference index are still separate.
No external API or media operation is authorized by these commands; the discovery
catalog's 30-day freshness cap remains enforced without altering stored state.
The user’s actual goal, autonomous jaw-dropping edits preferred in blind tests over
expert human editing, still requires independent real-world validation.
