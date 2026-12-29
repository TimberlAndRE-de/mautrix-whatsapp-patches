# Development instructions

Read [PROJECT_HISTORY.md](PROJECT_HISTORY.md) before planning changes or reviewing an upstream update. Append a dated entry for significant decisions, releases, migrations or newly confirmed live results. Explain why, link the relevant issue or PR, distinguish automated checks from operator reports, and record unresolved limitations without private deployment details.

## Mission and baseline

Maintain a small independent patch set, not a long-lived fork. Preserve already-bridged messages and uploaded media, including legitimately delivered WhatsApp view-once uploads, in Matrix when WhatsApp requests deletion or expiry. Initial upstream commit: a9431b77bcd0c920e078443065581a9c0191d645 (v26.12+dev.a9431b77); mautrix/go v0.34.0. See upstream.lock.json. Use strict ordered unified patches and pin exact source/dependencies. If framework changes are necessary, patch the exact dependency in a reproducible temporary build tree, not the global Go module cache.

## Functional requirements

- Opt-in YAML key: `network.preserve_messages: true`, default false. Verify config decoding, generation, upgrades and disabled behavior; protection must be active before event processing.
- Handle incoming REVOKE, DeleteForMe, and applicable explicit chat deletion successfully without redacting Matrix messages or removing their mappings. Preserve permitted local history when groups end without bypassing membership/access controls.
- Preserve normal incoming/outgoing messaging, edits, reactions, receipt sync and deliberate Matrix-side removal.
- Audit timer scheduling, existing pending jobs, backfill, outgoing bridged messages, portal settings and final redaction paths. While enabled, prevent automatic expiry and new expiry jobs; protect already queued and overdue entries before startup processing. Do not silently discard DB records on startup. Design a documented, explicit, backed-up cleanup/migration for obsolete timer jobs; prevent accidental catch-up deletion if disabled or rolled back. Never delete message mappings or actual Matrix events as cleanup.
- Retain successfully uploaded WhatsApp view-once media in archive mode with network.disable_view_once: false. Honor true and leave unrelated Matrix-native limited-view processing intact. Notify participants before enabling. Never change WhatsApp access or decryption. Refuse ambiguous cleanup. Persist a scoped marker and block deactivation with pending protected jobs before starting connectors. Require offline preflight before running older binaries. No recovery of previously redacted, unreceived or unavailable content. Local retention, admin actions and storage policy remain outside bridge guarantees.
- Make the changed retention behavior clear to bridge users; never add covert retention, export or collection features.

## Engineering

- Inspect pinned source before implementing. Prefer narrow guards over broad filters of redactions; preserve successful acknowledgment and original error handling.
- Add meaningful regression tests for enabled/disabled mode, incoming/outgoing messages, texts/media, DMs/groups, timer changes, backfill, restarts, persisted jobs, duplicates and multi-part messages. Include negative tests for unrelated behavior and access changes. Use synthetic data.
- Run patch applicability checks, formatting, Go tests (both modules as applicable), compile and Docker smoke tests. Verify startup/config and actual binary version. Document limitations; never claim an unperformed test.
- CI: least permissions, pin trusted refs, no secrets exposed to untrusted PRs; fail closed on patch, dependency, license, test or build failures. Publish only tested immutable versioned candidates to GHCR, never auto-deploy. Upstream tracker must deduplicate issues and ignore older releases; update lock through reviewable PRs. Never publish unpatched images. Use linux/amd64 initially.
- Retain upstream notices and satisfy source availability. WhatsApp uses AGPLv3; mautrix/go uses MPL-2.0. Review exact terms, covered files and notices before distributing; do not assume project-specific upstream exceptions apply. Publish corresponding modified source/build recipe alongside binaries.
- Keep the public repo free of real hostnames, addresses, local volume paths, config secrets, tokens, database contents, private logs and production credentials; use generic examples.

## Workflow

1. Read issue and inspect pinned sources; state assumptions and blockers.
2. Work on focused branches/PRs. Do not touch production, merge or release without maintainer approval.
3. Review diffs, run tests, include commands/results and failure/rollback scenarios in PRs.
4. Link issue(s) and update docs. Do not close unfinished issues or mark tests green without evidence.
5. Reviewed protected main merges authorize automated versioned publication under #11. Installation requires verified backup and approved test plan. Never run two instances against the same active login/database.
