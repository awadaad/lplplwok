# Telegram-to-finished-output acceptance: mandatory on every new release

**User requirement:** every upgrade must be tested from the actual Telegram
request intake through the finished edit and its verified delivery. Isolated
module tests, a CLI render, or a simulated model reply are not sufficient.
This review-only evidence is outside the release package and never activates
a workflow or publishes a build. Scope is the frozen 10.0-dev c4 checkpoint;
update the exact source pins and rerun the gates for any later source tree.
Do not count a degraded silent/unverified-identity deliverable as fulfilling
a request for a polished music-backed edit of a real person.

## Actual completed hermetic gate

Frozen source commit `c4ecaef49afe8f97091bf7f98eb08398a86f66be`, tree
`fcf8e99f681108772ad7be9e26bccad1e97a17f4`, manifest
`925e2575228f7b5d5e6520f7a7311374912c87a3c2fbe47e20b4f21f2a3a067d`,
256 files, 5,395,811 bytes. Exact reviewed harness `telegram_e2e.py` SHA-256
`270293b1bd0b1850d2cc01ed5ef161e2d9a846b1bb10f559bae878a97ff7197f`;
actual run exited 0, compact synthetic receipt `actual_c4_receipt.json`
SHA-256 `7c40174d2267357f149ee87c25edbd96f42f7dfe5b356bdb3ff27f231c4a0b29`.
No external network attempts, no live token, no actual Telegram connection,
no model or external media or music, no retained test videos. Only the
remote Telegram HTTP edge was simulated. The production supervisor dispatch,
Engine child private pipe, engine_bridge Managed Bot, real authorization,
SQLite journal, real source admission, candidate planning/rendering,
preview creation and verification, outbox, receipt and restart ran unchanged.
The authored 12s synthetic moving picture had no audio; exact upload source
bytes were retrieved once and preserved. Independent native decoded master
picture and both actual frame clocks were measured.

| Actual case | Result |
|---|---|
| Natural subject brief, no song specified, default automatic music enabled; empty authorized local library | Two actual candidates. 6.0s, 1920×1080 60fps / 360 frames; preview 1280×720 60fps / 360 frames. Actual digital silence, `soundtrack_required=true`, `degraded=true`, `intentional_silence=false`, visible degraded warning. This is a degraded visual draft, not a successful music-backed edit. |
| Explicit original/source-only uploaded video | Two actual candidates. Same 6.0s master and preview frame clocks, digital silence, `soundtrack_required=false`, `intentional_silence=true`, `degraded=false`. One definitive synthetic upload rejection persisted in the real outbox; actual managed child restart; exact same bytes, caption and markup retried and accepted by the synthetic edge. |
| Technical evidence | Production selected master black/frozen/flashcut/repeat/soft faults all zero in both cases; independent decoded master had 359/359 adjacent changing frames and 6 very dark frames in each, not a claim of zero dark frames. Selected timeline used the sole exact authorized source, every span in bounds, total 6s. Both master/preview hashes and simulated acknowledgement receipts matched. |
| Control and recovery evidence | Unauthorized upload rejected; exact private command menu registered on both starts; actual `/jobs`, `/status`, `/review` and owner receipt; a stale duplicate update replay did not enqueue, download or render twice; one actual getFile/download; three upload attempts, two simulated acceptances, final job queue and outbox empty. |

## Concrete gaps observed in that same run (not waived)

- Both actual preview API payloads declared the **HQ** dimensions 1920×1080
  although independent decoded preview dimensions were 1280×720. The aspect
  ratio was still landscape; this is incorrect transport metadata, not proof
  of failed delivery. Future fix must use the exact verified preview geometry
  and test both encoded preview and verified HQ fallback payloads.
- Natural request with no authorized soundtrack correctly labelled the output
  degraded and silent, but the **specific empty-catalog reason and recovery
  guidance were not visible** in actual simulated user-facing Telegram
  messages. Internal logs knew the cause. User-facing status should explicitly
  explain the unavailable authorized recording and request an authorized local
  upload/library selection, or deliberate source-only choice, rather than
  treating a silent music-required draft as a completed creative success.
- Exact source byte/selected timeline provenance here concerns one authored
  synthetic visual input. It does not prove a real requested person's identity,
  online source acquisition, source-reference semantic fit, or decoded preview
  picture correspondence to HQ; independent preview verification here covers
  actual bytes, native geometry, frame/audio clock and silence. HQ stays local:
  the private download server was disabled and no HQ link was tested.
- No real model, live Telegram, actual music-backed authorized audio, or blind
  human preference was exercised. A synthetic acknowledgement proves the
  runtime can bind its simulated receipt, not that Telegram accepted a real
  user's upload or that a real human watched the result.

## Required release acceptance, not optional future polish

1. Freeze exact source commit/tree, complete package manifest and version.
   Run the actual managed Telegram-path hermetic regression above against
   those exact bytes. Update source pins with deliberate review. Keep real
   native render, actual preview/receipt, authorization, duplicate prevention,
   restart/resume, failure disclosure and independent decoding assertions.
   Record any incorrect output geometry or user-visible recovery defect; do
   not hide it as a pass. Digital silence is legitimate only when requested
   or when the output is explicitly marked degraded, not a music success.
2. Separate actual pinned local model-through-Bot case on reviewed authorized
   local visual input, through the same command/queue/render/preview path.
   No fake model responses or shortened/changed brief masquerading as the
   user's request. Verify actual model identity/call/results, real source-
   time/identity evidence, creative decisions and independently decoded
   artifact. The current direct render model gate alone does not establish
   this route. No external protected music acquisition.
3. For a music-backed request, use only a user-provided or otherwise authorized
   local recording; verify actual selected recording/excerpt, audible master
   and preview and timing. Test absent/unavailable soundtrack explicitly;
   don't substitute invented music or claim intentless silence is success.
4. **Actual live Telegram pass is still required by the owner's request.**
   Use an explicitly authorized private test bot/session with an authorized
   local source and, when needed, authorized recording. Verify actual API
   delivery in the intended private chat and exact output/hash; no credential
   extraction or unapproved public media disclosure. This hermetic run cannot
   substitute for that live proof. If access or authorized source/audio is
   missing, record the blocker rather than claiming completion.
5. Exact eligible native Windows installation/health/full tests, exact Linux
   tests, exact scanner disposition and actual real model/source validation
   remain independent prerequisites. Quality claims require independent blind
   same-input comparisons with strong human edits across requested genres.
   Technical/operational success is not a viewer preference result.

Run the inert harness only against the exact frozen source and an empty
isolated data directory, with verified local Python/FFmpeg prerequisites:

```
python -I -B telegram_e2e.py --checkout <exact-frozen-source> --receipt <local-receipt.json>
```

This produces its own silent synthetic visual fixture and dummy owner/service
edge, and cleans temporary media. It never needs a real token. Do not copy
private runtime databases, the raw scanner findings, user footage, model
weights or credentials into a review or production branch. This is a test
harness and release-gate record, not a released editor component.
