# mautrix-whatsapp-patches

A small, independent patch set for [mautrix-whatsapp](https://github.com/mautrix/whatsapp), designed to retain bridged messages and media in Matrix when deletions or expiry originate on WhatsApp.

**Reviewed main merges can publish versioned images.** Find matching sources and checksums under [Releases](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/releases). Deployment requires separate approval.

See the [build, test and offline migration guide](ARCHIVE.md) before enabling or disabling retention. Inform all users before enabling it. The patched bridge refuses to disable archive mode while protected jobs remain. An older binary can immediately redact overdue messages. Require the offline preflight before rollback.

See [Project history and decisions](PROJECT_HISTORY.md) for the rationale, first live test and next-update checklist.

## Scope

- Opt-in archive mode (`network.preserve_messages: true`; off by default).
- Preserve ordinary messages when WhatsApp removes them for everyone or for the linked user.
- Preserve permitted local history when WhatsApp deletes a chat, without bypassing membership/access controls.
- Preserve ordinary messages with 24-hour, 7-day or 90-day expiry, including pending expiry jobs after a safe migration.
- Keep normal messaging, edits, reactions, receipts and deliberate Matrix-side removal unchanged.

See [candidate builds and release gates](BUILD.md). Review [stable upstream tracking](UPSTREAM.md) and the [deployment and rollback guide](DEPLOY.md). Never activate or live-test archive mode before informing affected participants and providing the matching source offer.

Messages must already have reached Matrix; unavailable media and previously redacted events cannot be restored by this feature. With `network.disable_view_once: false` (upstream default), **uploaded WhatsApp view-once media remain accessible in the Matrix archive after viewing, WhatsApp deletion or expiration**. Tell all affected participants before enabling this. Set `network.disable_view_once: true` to keep the upstream notice instead of bridging these uploads. Matrix-native limited views keep their normal restrictions. Direct-media references depend on external availability. Local homeserver retention, storage and manual administrative actions are separate. Users of the bridge should understand its different retention behavior.

## Baseline

The initial development target is [mautrix-whatsapp a9431b77](https://github.com/mautrix/whatsapp/commit/a9431b77bcd0c920e078443065581a9c0191d645), using mautrix/go v0.34.0. First published image: [26.12-dev.a9431b77-p1](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/releases/tag/26.12-dev.a9431b77-p1).

## Approach

Keep only reviewable patches, tests, build and release automation here. Fetch the exact upstream revisions, apply patches strictly, test, build and publish only verified candidates. Upstream updates must not overwrite our patches or trigger an unattended production deployment.

See [AGENTS.md](AGENTS.md), [upstream.lock.json](upstream.lock.json) and the [project issues](../../issues).

## Licensing

Original project contributions are [AGPL-3.0-or-later](LICENSE). Upstream mautrix-whatsapp is AGPLv3; mautrix/go is MPL-2.0. Retain the respective notices and satisfy applicable source distribution requirements. See [licensing and distribution](LICENSE.md) for the patch terms and corresponding source. This project is not affiliated with the upstream maintainers or WhatsApp.
