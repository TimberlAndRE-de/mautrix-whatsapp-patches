# mautrix-whatsapp-patches

A small, independent patch set for [mautrix-whatsapp](https://github.com/mautrix/whatsapp), designed to retain ordinary bridged messages and media in Matrix when deletions or expiry originate on WhatsApp.

**Status: development and synthetic verification.** No patched image is available yet. Do not deploy this repository to production.

See the [build, test and offline migration guide](ARCHIVE.md) before enabling or disabling retention. Inform all users before enabling it. An old binary or disabled mode can immediately redact overdue messages.

## Scope

- Opt-in archive mode (`network.preserve_messages: true`; off by default).
- Preserve ordinary messages when WhatsApp removes them for everyone or for the linked user.
- Preserve permitted local history when WhatsApp deletes a chat, without bypassing membership/access controls.
- Preserve ordinary messages with 24-hour, 7-day or 90-day expiry, including pending expiry jobs after a safe migration.
- Keep normal messaging, edits, reactions, receipts and deliberate Matrix-side removal unchanged.

Image automation, releases and upstream tracking are deferred.

Messages must already have reached Matrix; unavailable media and previously redacted events cannot be restored by this feature. View-once and limited-view media are not part of the initial scope. Local homeserver retention, storage and manual administrative actions are separate. Users of the bridge should understand its different retention behavior.

## Baseline

The initial development target is [mautrix-whatsapp a9431b77](https://github.com/mautrix/whatsapp/commit/a9431b77bcd0c920e078443065581a9c0191d645), using mautrix/go v0.34.0. Proposed first image tag: `26.12-dev.a9431b77-p1`.

## Approach

Keep only reviewable patches, tests, build and release automation here. Fetch the exact upstream revisions, apply patches strictly, test, build and publish only verified candidates. Upstream updates must not overwrite our patches or trigger an unattended production deployment.

See [AGENTS.md](AGENTS.md), [upstream.lock.json](upstream.lock.json) and the [project issues](../../issues).

## Licensing

Upstream mautrix-whatsapp is AGPLv3; mautrix/go is MPL-2.0. Retain the respective notices and satisfy applicable source distribution requirements. Project licensing and release source packaging will be finalized before any binary distribution. This project is not affiliated with the upstream maintainers or WhatsApp.
