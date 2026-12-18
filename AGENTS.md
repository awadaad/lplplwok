# Development conventions

Read PROJECT_SPEC.md, IMPLEMENTATION_STATUS.md and KNOWN_ISSUES.md before changes. Keep the one-message Telegram workflow and local CLI on the same execution path. Preserve private backups outside the repository. Never log or distribute tokens, caches, personal footage, model weights or chat state. Keep model decisions validated and tool-scoped. Avoid installing code or enabling browser access through Telegram.

Run the unittest suite, reference benchmark and offline render from README.md after pipeline changes. Use separate temporary data directories and one worker per installation. Document hardware, data provenance, failures and limitations. Keep synthetic timing, semantic accuracy and human preference results separate. Update the status, roadmap, benchmarks, model registry and changelog as appropriate. Do not silently downgrade requested quality.

## Versioned review releases

After every successful new build in this project, automatically run the clean release gate and publish once with `python publish_review.py --publish` using the already authorized GitHub connection. Do not request routine approval for this exact scope. See RELEASE.md. Only a new builds/<version> branch in private awadaad/auto-ai-edit (ID 1500521373) is authorized. Never push to main, update or delete existing refs, force push, publish publicly, or send content to any other destination. Stop and report collisions, permission problems, failed tests, scanner findings or missing assets. Never add credentials. Update the explicit allowlist, dependency definitions, release notes and version for each new build. Review every intended source and generator for privacy, provenance and local imports. No original launcher, third-party reference data, weights, user content, archives or historical commits. Verify the remote SHA and tree before reporting success.

## 9.27 managed updates

Bump compatibility.json, README, RELEASE and engine versions together. Keep bootstrap protocol 1 compatible or document a fresh installation. Declare schema breaks before any data migration. Test the exported package with the launcher verifier.
