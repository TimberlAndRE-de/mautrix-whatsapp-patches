# Archive mode for the locked bridge

Development package for [#1](../../issues/1), [#2](../../issues/2),
[#3](../../issues/3) and [#4](../../issues/4). No installation approval or image.

Before enabling, notify every bridge user and affected participant. Suggested notice:

> Matrix keeps ordinary messages and uploaded attachments even if someone deletes
> them on WhatsApp or a disappearing timer expires. The timer still applies on
> WhatsApp. Do not rely on WhatsApp deletion to erase the Matrix copy.

Set this in the existing network section and restart after the offline checks below.

```yaml
network:
    preserve_messages: true
```

Omitted or false selects upstream behavior. No hot switching. A startup warning
reminds operators. Timer notices and portal settings still describe WhatsApp.
Clients, homeserver retention, storage, permissions, administrator actions and
Matrix redactions remain independent. Missing, never received or redacted content
cannot be recovered. The patch adds no media download, export or collection.

## Reproduce

Use Python 3.11+, recent Git and Docker. Run in a clean checkout, with a new
destination each time. The test container needs module download access.

```sh
python3 -m unittest -v
python3 prepare.py work/run
docker run --rm --platform linux/amd64 -v "$PWD/work/run:/src" \
  golang:1.27.5@sha256:3e9fdd830830e9c6005d172aefd8a14aa1fd193c9975c6cb244b7810173f6d1a \
  bash /src/verify.sh
```

Preparation fetches the locked framework tag and WhatsApp commit, compares both
full SHAs, checks licenses and enforces mx.patch then wa.patch. Git index checks
and byte comparison against regenerated full-index diffs reject drift including
shifted hunks. Only the disposable wa/go.mod gains a relative replace. Keep both
trees together. No module cache edits. Review patches before running scripts.

Verification checks the Go version, platform, module sums and local replacement,
gofmt, framework bridgev2/... and connector ./... tests, vet and a goolm build.
Both modules declare Go 1.26 and pin toolchain 1.27.5. Default vet flags use of
Go 1.27 JSON APIs in untouched sources. Tests run with -vet=off and vet runs
separately with only stdversion disabled. The connector dispatch test observes
UserLogin.QueueRemoteEvent with a test-only Go overlay. The ordinary build
never uses the overlay. The binary reports the upstream version. Identify the
patch revision separately using this repository commit and lock.

## Decisions and changed files

* WhatsApp pkg/connector/config.go and example-config.yaml define and upgrade
  the default-off key. connector.go copies it during Network.Init, before
  NewBridge constructs DisappearLoop or starts network or expiry processing.
* pkg/connector/handlewhatsapp.go acknowledges decoded revoke before enqueue,
  including secret-message unwrap and placeholder resend. wamsgtype.go requires
  a protocol key. Admin and linked-device revokes use the same classification.
  events.go would dispatch MessageRemove, whose framework handler redacts all
  parts and deletes their mappings. DeleteForMe is stopped before that queue
  too. History conversion in backfill.go does not dispatch a removal. No generic
  Matrix redaction filter is installed. Manual removal, edits, reactions and
  receipts retain their original routes and error handling.
* The same file acknowledges account-local DeleteChat before child cleanup,
  preserving portal identity, user associations and subsequent routing.
  Pinned whatsmeow appstate.go emits ClearChat but this connector has no
  handler. A bare GroupInfo.Delete is ignored. A reason, leave or demotion
  accompanying deletion takes the upstream path conservatively and may remove
  history. Separate kicks, membership changes, newsletter leave, Meta AI cleanup,
  logout and portal replacement remain upstream. No remote chat is recreated.
* mautrix/go bridgev2/bridge.go stores the startup flag. bridgev2/disappear.go
  guards Add before Put, both receipt starts and the final sleep/redaction path.
  bridgev2/database/disappear.go filters before ORDER BY and LIMIT so 200 old
  jobs cannot starve limited views or spin the loop. bridgev2/portalbackfill.go
  excludes ordinary jobs before MassPut and direct scheduling. Incoming
  conversion (msgconv/from-whatsapp.go), outgoing context (from-matrix.go),
  pending sends, portal timer changes and message timer metadata remain intact.
  Both directions reach Add in portal.go. No schema change or startup purge.
* viewlimited.go keeps immediate redaction and timed view_limited processing.
  WhatsApp view-once conversion in wa-media.go still honors disable_view_once.
  This pin does not classify WhatsApp media as framework view_limited jobs.
  A legacy ordinary timer alone cannot identify original media. If that distinction
  matters, keep disable_view_once enabled and stop migration on ambiguous data.
  Standard uploads use UploadMedia or UploadMediaStream. Direct media uses
  GenerateContentURI and remote keys. Keeping a reference cannot guarantee that
  remote bytes, encryption keys or the homeserver copy stay available.
* Added archive_test.go in bridgev2, pkg/connector and pkg/msgconv. Preserve
  WhatsApp AGPLv3+ and framework MPL-2.0 notices. LICENSE.exceptions names
  specific third parties. No exception is assumed. Before any distribution,
  review obligations and provide the complete corresponding modified sources,
  licenses and reproducible build recipe alongside binaries.

## Offline migration and rollback

**An unpatched or disabled bridge can immediately redact overdue events.**
The protection is operational across rollback. Never start that binary on an
unreviewed queue. A zero ordinary count is the rollback gate.

1. Stop all instances and automatic restarts. Confirm the dedicated WhatsApp DB,
   schema, portal count and exact bridge_id (usually the empty string). Never
   point two bridges at one login or DB. Back up configuration, login state,
   database and required media securely. Use SQLite online backup or pg_dump
   in custom format. Restore and integrity-check the backup offline before
   proceeding. Keep backups private. Do not run these examples on production.
2. On the isolated copy, then on the intended stopped DB only after authorization,
   run the read-only report below. For PostgreSQL install psycopg 3 and use
   --postgres instead of --sqlite bridge.db with private libpq environment and
   the intended search path. Do not put credentials in the command.
3. Review totals and confirm all ordinary jobs in that scope should be retired.
   Empty scope, unmatched portals, unknown classes and changed approval digest
   abort. The backup argument checks a separate nonempty file. The operator
   verifies provenance and restorability. Never approve uncertain scope.
4. Only after explicit approval, repeat with the printed digest and verified
   backup. The transaction locks writers, rechecks scope and deletes only
   after_send, after_read and after_read_by_recipient scheduler rows for this
   bridge, including unstarted and overdue rows. It checks row count before
   commit. No message, portal, limited job or Matrix event is targeted.
5. Repeat the report. Require zero ordinary jobs before disabling, downgrading
   or starting an old binary. Verify limited and mapping counts against backup.
   If a check fails keep the bridge stopped or use the verified enabled build.
   An enabled bridge also protects pending jobs without cleanup. Retire them
   before any rollback. Newly sent messages after rollback follow normal expiry.
   Retired jobs are not reconstructed. To undo cleanup restore the backup offline
   before new writes and repeat the gate. Restoring stale data loses later writes
   and may reintroduce overdue jobs. Matrix redactions cannot be undone this way.

```sh
python3 pending.py --sqlite bridge.db --bridge ''
# Only after approval and a successful restore test
python3 pending.py --sqlite bridge.db --bridge '' --approve "$DIGEST" --verified-backup backup.db
python3 pending.py --sqlite bridge.db --bridge ''
```

## Acceptance evidence and manual protocol

Synthetic Linux/amd64 Docker run passed on the locked sources. Missing mx.patch
was rejected. Both Go suites above, separate vet, formatting, compilation and
config smoke passed. Binary output was v26.12+dev.a9431b77 (go1.27.5).
Generated false was changed to true and survived startup through the expected
unconfigured homeserver refusal. No live login or functional server startup.

| Issue | Automated observation |
| --- | --- |
| #1 | Generated and upgraded YAML, missing/false/true, DM/group, incoming and own-device upserts for five message types, duplicate revoke and DeleteForMe queue counts, edits, reactions and read receipts. |
| #2 | Local chat and group delete dispatch, leave and combined access-change routing. Production guards return before portal lookup. |
| #3 | Actual connector init and running worker on SQLite, overdue and unread jobs, restart with mode off, 205 queued rows ahead of limited view, fake Matrix sender targets, outgoing and incoming scheduling for 1/7/90 days, two-part batch compilation and mappings. |
| #4 | Real framework multipart removal and mapping deletion as a control, view-once notices, isolated SQLite rollback/drift and PostgreSQL 16 cleanup (python3 check_postgres.py with psycopg 3.3.11 in a disposable DB). |

Dispatch and framework effects are tested separately. The following end-to-end
checks remain **unperformed**. Use only disposable accounts, synthetic media,
a fresh DB and an approved test plan. Never commit identifiers or logs.

1. Run omitted, false and true separately. In a DM and a group send text, image,
   video, audio and document both ways, including a linked device. Record local
   counts of events, parts, mappings and jobs. Retry duplicates, reconnect,
   edit, react, remove reactions, sync receipts and verify replies.
2. Revoke for everyone, as group admin and for self. Repeat with delayed
   decryption, history and duplicate delivery. Enabled should retain every
   accessible part with zero removal calls. Compare disabled with stock.
   Redact from Matrix and verify the normal manual removal path.
3. Delete a chat, clear history, send a follow-up and verify the same permitted
   portal and old mappings. End a group, remove or ban a member, log out and
   replace a portal. Verify no renewed access or remote recreation.
4. Change 24h to 7d to 90d to off. Include pending sends, backfill, restart,
   future and overdue jobs. Verify ordinary jobs never appear while enabled,
   existing rows stay unchanged, limited views still expire and disabled mode
   matches upstream. Rehearse cleanup and rollback on a restored copy.
5. Repeat with reupload and direct media. Verify downloaded synthetic bytes
   where available and simulate upstream loss. Check view-once behavior against
   stock separately. Discard fixtures and keep only aggregate evidence.
