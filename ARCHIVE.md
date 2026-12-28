# Archive mode for the locked bridge

Development package for [#1](../../issues/1), [#2](../../issues/2),
[#3](../../issues/3) and [#4](../../issues/4). No installation approval or image.

Before activation or any live test, follow the [participant and source notice procedure](DEPLOY.md). Suggested notice for all affected participants:

> Matrix keeps uploaded WhatsApp view-once photos and other bridged media
> accessible after viewing. WhatsApp deletion and disappearing timers do not
> erase the Matrix archive. Only send content here if you accept this retention.
> Download the exact modified source free of charge at [insert verified source URL].

Set this in the existing network section and restart after the offline checks below.

```yaml
network:
    preserve_messages: true
    disable_view_once: false
```

For preserve_messages, omitted or false selects upstream behavior subject to
the transition check below. With disable_view_once true the bridge posts the
upstream notice instead of uploading new view-once media in either mode.
This choice does not erase existing uploads. Disable direct media if the archive
needs independent Matrix uploads. The bridge cannot retain bytes it never receives. No hot switching. A startup warning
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

For an independent smoke test run `python3 check_checkout.py work/fresh`.
It clones committed HEAD, runs the documented preparation with no work/
parent and checks that reuse and a missing patch are rejected.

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
UserLogin.QueueRemoteEvent with a test-only Go overlay. It also supplies synthetic bytes in place of
the WhatsApp small-file download to exercise conversion and UploadMedia
without a real account. The ordinary build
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
  events.go and backfill.go pass WhatsApp view-once wrapper flags into
  msgconv/wa-media.go, which also checks the media flag. With bridging allowed,
  the result is a normal attachment. msgconv/from-whatsapp.go maps a positive
  context expiration to after_send. REVOKE targets the message ID regardless
  of media type. The existing guards therefore cover these uploads unchanged.
  With archive off, delivery, revocation and expiry follow upstream.
  Only framework viewlimited.go creates view_limited timers in this pin.
  No new provenance tag, WhatsApp access, decryption or retrieval is needed.
  An ordinary row cannot distinguish a photo from text. Both are protected.
  Refuse cleanup on mixed or uncertain provenance. Unknown classes and
  unmatched rooms abort the migration.
  Standard uploads use UploadMedia or UploadMediaStream. Direct media uses
  GenerateContentURI and remote keys. Keeping a reference cannot guarantee that
  remote bytes, encryption keys or the homeserver copy stay available.
* Added archive_test.go in bridgev2, pkg/connector and pkg/msgconv. Preserve
  WhatsApp AGPLv3+ and framework MPL-2.0 notices. LICENSE.exceptions names
  specific third parties. No exception is assumed. Before any distribution,
  review obligations and provide the complete corresponding modified sources,
  licenses and reproducible build recipe alongside binaries.

## Offline migration and rollback

**Older binaries can immediately redact overdue events.** The patched
StartConnectors writes whatsapp_archive_active in kv_store for the current
bridge_id after schema initialization and before portal migration, connector
startup or workers. A disabled start with this marker checks every scheduler
row for the bridge inside a transaction. Any class except view_limited blocks
startup, including unstarted, future, overdue and unknown jobs. Storage errors
also stop startup. Only a clear queue allows removal of the marker. Without
a marker, default-off installations process timers normally.

For deployments previously using a build without this marker, first start
the new build with protection enabled or complete the offline gate first.
An older binary cannot enforce this marker. Require a successful
`pending.py --require-clear` as a blocking pre-start step for every downgrade,
restore or deactivation. Run against the same stopped database and bridge ID.
Keep automatic fallback disabled and prevent other writers between check and
start. On any nonzero exit do not launch the replacement. No automated
deployment is included.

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
python3 pending.py --sqlite bridge.db --bridge '' --require-clear
```

## Acceptance evidence and manual protocol

Synthetic Linux/amd64 Docker run passed on the locked sources. Clean checkout preparation succeeded. Destination reuse and missing mx.patch
were rejected. Both Go suites above, separate vet, formatting, compilation and
config smoke passed. Binary output was v26.12+dev.a9431b77 (go1.27.5).
Generated false was changed to true and survived startup through the expected
unconfigured homeserver refusal. No live login or functional server startup.

| Issue | Automated observation |
| --- | --- |
| #1 | Generated and upgraded YAML, missing/false/true, DM/group, incoming and own-device upserts for five message types, duplicate revoke and DeleteForMe queue counts, edits, reactions and read receipts. |
| #2 | Local chat and group delete dispatch, leave and combined access-change routing. Production guards return before portal lookup. |
| #3 | Actual connector init and running worker on SQLite, overdue and unread jobs, scoped restarts, blocked deactivation, failed and successful cleanup, storage errors, limited-only and never-enabled startup, 205 queued rows ahead of limited view, fake Matrix sender targets, outgoing and incoming scheduling for 1/7/90 days, two-part batch compilation and mappings. |
| #4 | Real framework multipart removal and mapping deletion as a control, all four archive/view-once choices with wrapper and media flags, synthetic upload bytes, Matrix URI and persisted mapping, revoke dispatch, actual expiry redaction targets and limited-view control, isolated SQLite rollback/drift and PostgreSQL 16 cleanup (python3 check_postgres.py with psycopg 3.3.11 in a disposable DB). |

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
   where available and simulate upstream loss. With participant consent,
   test all four flag combinations. Verify an uploaded view-once item remains
   accessible after viewing, revocation and expiry in archive mode. Expect
   a notice with disable_view_once true. Compare archive off against
   stock separately. Discard fixtures and keep only aggregate evidence.
