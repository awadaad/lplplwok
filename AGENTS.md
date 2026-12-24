# Development conventions

Read PROJECT_SPEC.md, IMPLEMENTATION_STATUS.md and KNOWN_ISSUES.md before changes. Keep the one-message Telegram workflow and local CLI on the same execution path. Preserve private backups outside the repository. Never log or distribute tokens, caches, personal footage, model weights or chat state. Keep model decisions validated and tool-scoped. Avoid installing code or enabling browser access through Telegram.

Run the unittest suite, reference benchmark and offline render from README.md after pipeline changes. Use separate temporary data directories and one worker per installation. Document hardware, data provenance, failures and limitations. Keep synthetic timing, semantic accuracy and human preference results separate. Update the status, roadmap, benchmarks, model registry and changelog as appropriate. Do not silently downgrade requested quality.

## Working on EditorAI 10 with other contributors

Start from the latest verified `v10-creative-engine` commit. The goal is one
Telegram request producing an original, coherent edit on a 3080 Ti with 16 GB
host memory and local inference. Evaluate the finished video. Keep the 9.40
installation usable. Development checkpoints are not complete builds. The owner requests every verified
checkpoint on main as well as its topic and shared development branches. Fast-forward
main and v10-creative-engine only after the exact checkpoint passes the required gates;
never publish development checkpoints under builds/*.

1. Read PROJECT_SPEC.md, ROADMAP.md, IMPLEMENTATION_STATUS.md, KNOWN_ISSUES.md
   and BENCHMARKS.md. Check recent commits and active work before choosing a task.
2. Use a separate worktree and a topic branch such as `v10/C1-camera-tracks`.
   Push the branch or record the task, branch, owner and base SHA on the shared
   board when authorized. Check other contributors' branches for overlap.
3. Keep each change focused. Prefer modules and dedicated tests. Coordinate
   edits to editor_ai.py by function. Avoid unrelated formatting changes.
   Never assume another session's local checkout reflects the current remote.
4. Use a separate temporary EDITOR_DATA per worker. Replay uses simulated
   transport. Do not run a second live bot or touch owner settings.
5. Include the problem, changed behavior, exact test commands, results, unresolved
   issues and next action in each handoff. Distinguish observed output from goals.
   Keep generated footage and local state out of Git.
6. Before integration, refresh the target branch, reconcile other commits and
   retest the combined code. Regenerate SHA256SUMS from the reviewed file list
   on integration, never by scanning the working directory. Coordinate new
   runtime files with the release allowlist. Use fast-forward updates only.
   Verify the remote commit and changed paths after pushing.

## Owner authorization

The owner explicitly authorized pushing project work to the public repository
awadaad/lplplwok, repository ID 1500521373. Keep development updates on the
shared v10-creative-engine branch and record test outcomes and limitations.

## Dual publication

For each complete new EditorAI build run `python publish_review.py --publish` automatically. The owner authorizes awadaad/lplplwok (ID 1500521373), including its public visibility. Publish the tested source snapshot to a new builds/<version> and promote that identical tree onto main with its history intact. Do not ask for routine approval within this scope. Follow RELEASE.md. Before release, record exact verified development ranges in the release publisher so unreviewed main history still fails closed. Never force, delete, rewrite an existing build, disable protections or send to any other destination. Stop and report unexpected refs, failed gates, scanner findings, permission problems or incomplete verification. Check both GitHub commits, their parents, shared tree and blobs before reporting success.

Review the explicit source allowlist, dependency definitions, generators, local imports and release notes. Exclude credentials, historical project copies, the original launcher, third-party reference data, weights, user content and archives. Keep updater discovery and rollback on builds/* only. The 9.27 snapshot and its exact main promotion predate this policy. Use the dual publisher in this workspace or the latest verified release from 9.28 onward.

## 9.27 managed updates

Bump compatibility.json, README, RELEASE and engine versions together. Keep bootstrap protocol 3 compatible or document a fresh installation. Declare schema breaks before any data migration. Test the exported package with the launcher verifier.

Keep installation recovery under launcher.lock. Protect every registered commit and user data. Test interrupted setup with disposable directories. Never log child output or credentials. Document when older extracted launchers must be replaced.

## 9.29 Telegram supervisor

Keep default launch noninteractive. No local version mutations or second bot poller. Preserve existing owner and pins. Test a real drain barrier, historical workers and replay rejection with disposable state and simulated Telegram only.

## 9.30 Windows installation and startup

Keep managed speech and editor wheels separate on Windows. Verify Windows CPython 3.12 x64 binary resolution and check both runtime environments. Test the launcher heartbeat with a silent child. Refuse unavailable historical dependencies without editing their manifests.
