# Project history and decisions

Start here before the next upstream update. The [lock file](upstream.lock.json) identifies the current build inputs. This history explains why the project exists and what has actually been verified.

## Why keep a separate Matrix copy?

The original bridge mirrored WhatsApp deletions into Matrix. The operator wanted a message that had already arrived in Matrix to remain readable there when the sender later deleted it in WhatsApp. The scope grew to include linked-device deletion, chat removal, disappearing messages and successfully uploaded WhatsApp view-once media.

The bridge is a compiled Go program. Mounting edited Go files over a running container would leave the executable unchanged. To avoid maintaining a full fork, the build fetches pinned upstream sources and applies two small patches. The WhatsApp connector handles remote events. The shared mautrix/go framework also handles expiry, including work queued before a restart. Changing only the connector would leave that path active.

## Decisions and first release · 2026-12-28

| Work | Decision and reason |
| --- | --- |
| [#1](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/1), [#2](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/2), [#3](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/3), [#4](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/4) → [PR #8](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/pull/8) | Make retention opt-in. Handle WhatsApp revocations, DeleteForMe, applicable chat deletions and ordinary timers separately so that deliberate Matrix removals and membership restrictions still work. Protect existing timer jobs without silently deleting database records. |
| [#5](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/5) → [PR #9](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/pull/9) | Build and test a versioned linux/amd64 image from fixed inputs. The first design required a manually approved commit and environment review before publishing. |
| [#6](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/6), [#7](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/7) → [PR #10](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/pull/10) | Separate stable release discovery from deployment. An older stable release was nine commits behind the initial development build. Check ancestry to avoid downgrades. A same-calendar stable release may replace a matching dev build only if it is a strict descendant. Document backup, rollback and source delivery. |
| [#11](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/issues/11) → [PR #12](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/pull/12) | Repeated SHA edits, source uploads and GitHub approvals made routine updates cumbersome. A reviewed merge to protected main now triggers verification and automatic publication for a new version. Publish matching sources as immutable release assets and verify anonymous downloads before pushing the tested image to GHCR. Deployment remains a separate operator decision so a release cannot interrupt an active login or migrate a live database. |

The [first release](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/releases/tag/26.12-dev.a9431b77-p1) used WhatsApp `a9431b77` and mautrix/go `v0.34.0`. The [publication run](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/actions/runs/52367908049) verified the image after pulling it back from GHCR. The binary reports the upstream version. Use the image digest to distinguish the patched build.

```text
ghcr.io/timberlandre-de/mautrix-whatsapp-patches:26.12-dev.a9431b77-p1@sha256:385bccf45daef107a28e94776c44315fc18941f4f423af7a29848d65143d0401
```

## First deployment and evidence · 2026-12-29

The operator verified a stopped SQLite backup, checked database integrity and foreign keys, and found no pending expiry jobs. The backup tool lacked POSIX ACL support. Check permissions separately during a restore. The existing data and registration were retained when replacing only the bridge service.

The first deployment used these settings:

```yaml
network:
    preserve_messages: true
    disable_view_once: false
direct_media:
    enabled: false
```

The operator chose to include view-once media so successfully uploaded attachments follow the same retention policy as text. Direct media was disabled to avoid relying on remote references. Inform affected participants and provide the matching source link before activation. Matrix-native limited views are unchanged. Missing media, prior redactions and homeserver retention remain outside the bridge's control.

**Operator-confirmed live result:** the bridge logged archive mode at startup. An incoming text message remained visible in Matrix after deletion on WhatsApp.

**Still unconfirmed in live use at that point:** ordinary photos, view-once uploads, actual 24-hour, 7-day and 90-day expiry, and the remaining [acceptance checks](DEPLOY.md). Automated tests and isolated rehearsals are separate evidence.

## At the next update

1. Read [UPSTREAM.md](UPSTREAM.md) and inspect the discovery run, draft PR or failure issue. Check the upstream changes and both patch targets. A clean patch application alone cannot establish that all deletion paths are still covered.
2. Follow [ARCHIVE.md](ARCHIVE.md) for regression checks and [BUILD.md](BUILD.md) for publication. Review license and dependency changes. Preserve existing tags and use a new patch revision for a changed build on the same base.
3. Verify the release, source links and pulled digest. Follow [DEPLOY.md](DEPLOY.md) before changing the deployed image. Repeat the live checks with informed participants. **Before disabling retention or downgrading, run the offline queue preflight again.** Older binaries ignore the startup guard and can process overdue deletions immediately.
4. Append dated decisions and observed results here. Keep private operational details out of the public record.
