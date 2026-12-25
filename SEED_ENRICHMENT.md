# Existing bundled reference content enrichment

An ordinary managed upgrade must not leave the same already-installed measured
source stuck with its old numeric-only profile when a later reviewed seed adds
real visual content observations. Nor should a bundled update overwrite owner
records or count the same media hash again. The migration is deliberately
narrow and fail closed.

- A complete incoming seed is still checksum/schema/provenance validated before
  the atomic SQLite transaction; the previously installed seed marker must
  exist. A same-hash owner-local reference takes precedence over bundled
  curated records.
- The prior row must be the same `curated-visual-only` work with exactly the
  same original payload (source hash, URL, rights, attribution, tags, group,
  recorded sample windows), creator and numeric profile, prior bundled seed
  provenance matching the original measurement date/run/commit, no prior
  model or observation run/commit, explicit numeric-only measurement scope,
  and no existing `ai` profile, preference, or custom payload adjustment.
  If any comparison is uncertain, it remains untouched.
- The incoming observation must be **content only**, from the pinned verified
  local Qwen3-VL:4b-instruct model, with the actual `observation_run`,
  `observation_commit`, `observation_model_sha256`, and title-blind sampled-still
  scope. Its measured profile/base attribution must be identical to the old
  work. The nine source timestamps are validated as finite, ordered, captured
  quarter-second coordinates inside the original recorded windows, including
  three per each of three windows (or nine for a single short window). Sample
  times may not claim coverage of gaps. Legacy observations without this
  pinned provenance remain readable but cannot migrate prior records.
- The update fills only `ai.content` and `ai.sample_times`, plus the new
  observation provenance; the numeric measurements, original record creator,
  update ordering, identity, attribution and group remain unchanged. Indexed
  terms are updated atomically with the record and seed marker; a failed write
  rolls everything back. No downloads, model calls, raw media or audio occur.
- `bootstrap_seed()` continues returning newly inserted reference count only.
  `Index.seed_enriched` records the separately completed enrichment count for
  that invocation. Restart and reimport are idempotent and do not inflate the
  measured library or its style votes. Existing semantic descriptions,
  preferred, edited, and custom rows stay authoritative.

This mechanism does not certify identity, edited temporal techniques,
whole-work narrative, virality or creative quality. A new approved model pin
or observation schema would require its own reviewed migration. Tests use
synthetic metadata and temporary SQLite databases, no owner data or media.
