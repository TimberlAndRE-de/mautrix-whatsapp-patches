# Operator guide for a single existing bridge

Production promotion requires separate owner approval of the exact digest,
tested backup, rollback decision and live test plan. These instructions do
not install anything. Never run two instances with the same database or
login. Do not change homeserver settings, other bridges or shared services.

## Inform participants before activation or live testing

Tell everyone affected on **both** networks, including linked-device users,
group members and new participants. Explain who can read the archive, access
controls, retention period, backup handling and how to request removal. Give
the exact version-matched anonymous source URL and checksum from [BUILD.md](BUILD.md).
Read the org.opencontainers.image.documentation label of the approved
image by digest. Match candidate.json against the manifest config digest,
revision and version. Docker may show the manifest digest as its local ID. Share the permanent release page, direct source.tar.gz URL and
SHA256SUMS including runtime sources. Verify downloads without signing in.
Keep the offer prominent for new users and switch it with the running digest
on upgrade or rollback. A missing or mismatched release blocks deployment. Record that notice was delivered
without collecting message contents. Use only consenting test participants
and synthetic fixtures. If notice or consent for testing is missing, stop.
The setting affects the whole bridge. Use a dedicated test login and rooms.

> This Matrix bridge keeps copies of messages and uploaded attachments.
> Deletion on WhatsApp and disappearing timers do not erase them here.
> WhatsApp view-once uploads can be opened again in Matrix after viewing.
> Matrix room access, manual deletion and server retention still apply.
> Contact [operator] about removal. Free source for this build: [URL and SHA-256].

Check the existing setting before activation. Its default is false, so an
unchanged configuration can include these uploads. Set it to true when
view-once uploads are excluded. With disable_view_once true the bridge posts a notice instead of uploading
new view-once media. Keep that explicit choice unless a change is authorized.
Matrix-native limited views keep their normal controls. Direct media is a
remote reference and may stop working. Switching modes does not import old
bytes. Never promise recovery of missing, expired, unreceived or already
redacted content. Retention also depends on media storage and available keys.

## Inventory and freeze

Examples use Bash, Docker Compose v2 and yq v4. Run privately from the
existing Compose project, using scripts from a verified checkout in TOOL.
Set SVC to the exact service name, DATA to its existing data directory,
B to a new protected backup directory outside it, and BRIDGE_ID to the
verified bridge_id (often empty). Use a storage snapshot or a read-only
helper for named volumes. Do not create a replacement empty volume.
Keep all secrets, IDs, logs and backups out of this project and CI.

```bash
set -euo pipefail
umask 077
: "${SVC:?}" "${DATA:?}" "${B:?}" "${TOOL:?}" "${BRIDGE_ID?}"
mkdir -m 700 "$B"
cid=$(docker compose ps -q "$SVC")
test -n "$cid"
old_id=$(docker inspect -f '{{.Image}}' "$cid")
docker image inspect -f '{{json .RepoDigests}}' "$old_id" > "$B/old-digests"
docker exec "$cid" /usr/bin/mautrix-whatsapp --version
docker inspect -f '{{range .Mounts}}{{println .Type .Destination}}{{end}}' "$cid"
yq '[.database.type,.direct_media.enabled,.encryption.allow,.network.preserve_messages,.network.disable_view_once]' "$DATA/config.yaml"
test -s "$DATA/registration.yaml"
```

Record the old immutable image digest and config format. Retain the old image
offline if necessary. Check the private DB URI, exact schema, permissions,
media store and crypto paths locally. Do not print the full config or use
unfiltered inspect. Disable automatic restarts by external orchestrators,
watchers and failover. Stop only the bridge and verify there is no other
writer, task replica or active login on another host.

```bash
docker compose stop "$SVC"
test "$(docker inspect -f '{{.State.Running}}' "$cid")" = false
tar --acls --xattrs --numeric-owner -cpf "$B/data.tar" -C "$DATA" .
mkdir "$B/probe"
tar --acls --xattrs -xpf "$B/data.tar" -C "$B/probe"
cmp "$DATA/config.yaml" "$B/probe/config.yaml"
cmp "$DATA/registration.yaml" "$B/probe/registration.yaml"
```

Also snapshot the Compose definition, private environment, encryption/session
stores, external media, signing/registration keys and any separate databases
at this same point. Use encrypted, access-controlled storage. Verify ownership,
ACLs and restoration of every component. Never start the restored login for a
test. Do not copy a running SQLite file or overwrite a shared media store.

## Verify the backend backup offline

Choose **one** branch. Require matching schema versions and row counts. Use
read-only inspection before migration. Check the version tables actually
present, including version, whatsapp_version and whatsmeow_version where
applicable. If the schema predates disappearing_message or is unsupported,
rehearse a supported upgrade on a separate offline copy first.

SQLite: set DB to the confirmed database file. Account for WAL and SHM files
in the stopped snapshot. These commands create an independent, consistent
database backup. Use simple backup paths without shell or SQL metacharacters.

```bash
backup="$B/bridge.db"
sqlite3 -readonly "$DB" ".backup '$backup'"
test "$(sqlite3 -readonly "$backup" 'PRAGMA integrity_check')" = ok
test -z "$(sqlite3 -readonly "$backup" 'PRAGMA foreign_key_check')"
sqlite3 -readonly "$backup" 'SELECT * FROM version; SELECT count(*) FROM message;'
sqlite3 -readonly "$DB" 'SELECT * FROM version; SELECT count(*) FROM message;'
backend=(--sqlite "$DB")
```

PostgreSQL: configure private libpq service profiles for the exact dedicated
DB and an empty disposable restore DB. Set PGSERVICE to the former and
PROBE_SERVICE to the latter. Verify hosts and search_path privately. Use
matching client tools and psycopg 3. Never restore over the active DB.

```bash
test "$PGSERVICE" != "$PROBE_SERVICE"
backup="$B/bridge.dump"
pg_dump -Fc -f "$backup"
PGSERVICE="$PROBE_SERVICE" pg_restore --exit-on-error --no-owner --no-acl -d "service=$PROBE_SERVICE" "$backup"
sql='SELECT * FROM version; SELECT count(*) FROM message;'
psql -XAt -v ON_ERROR_STOP=1 -c "$sql" > "$B/before"
PGSERVICE="$PROBE_SERVICE" psql -XAt -v ON_ERROR_STOP=1 -c "$sql" > "$B/probe-counts"
cmp "$B/before" "$B/probe-counts"
backend=(--postgres)
```

Preserve roles, ownership and ACLs for real restoration. Verify other schema
tables, media/crypto availability and counts separately. Record backup hashes
and test them from protected storage.

```bash
sha256sum "$B/data.tar" "$backup" > "$B/SHA256SUMS"
sha256sum -c "$B/SHA256SUMS"
queue() { python3 "$TOOL/pending.py" "${backend[@]}" --bridge "$BRIDGE_ID" "$@"; }
queue
```

## Switch only after explicit approval

The enabled candidate protects old jobs without deleting them. Use the
[offline migration](ARCHIVE.md) only after verifying ownership of every
affected class and approving the printed digest. Unknown scope means stop.
If retiring jobs is explicitly approved run the following while stopped.

```bash
queue --approve "$DIGEST" --verified-backup "$backup"
queue --require-clear
```

Pin the tested candidate by **repository@sha256** in CANDIDATE. Verify
the digest, source offer and revision against the approved record. Use the
same Compose files, service, network, mounts, UID/GID and registration.
The override below assumes an existing Compose file in BASE and no other
overrides. Adapt the file list to retain all existing overrides and project
identity. Do not run registration generation. Ensure the override remains
part of every subsequent manual invocation.

```bash
[[ "$CANDIDATE" =~ @sha256:[0-9a-f]{64}$ ]]
docker pull --platform linux/amd64 "$CANDIDATE"
docker image inspect -f '{{json .Config.Labels}}' "$CANDIDATE"
docker run --rm --network none --entrypoint /usr/bin/mautrix-whatsapp "$CANDIDATE" --version
printf 'services:\n  %s:\n    image: "%s"\n' "$SVC" "$CANDIDATE" > "$B/pin.yaml"
dc() { docker compose -f "$BASE" -f "$B/pin.yaml" "$@"; }
yq -i '.network.preserve_messages = true' "$DATA/config.yaml"
# Opt in to view-once uploads separately by setting INCLUDE_VIEW_ONCE=yes
if [[ ${INCLUDE_VIEW_ONCE:-no} == yes ]]; then
    yq -i '.network.disable_view_once = false' "$DATA/config.yaml"
fi
cmp "$DATA/registration.yaml" "$B/probe/registration.yaml"
dc up -d --no-deps --no-build --pull never "$SVC"
test "$(docker inspect -f '{{.Image}}' "$(dc ps -q "$SVC")")" = "$(docker image inspect -f '{{.Id}}' "$CANDIDATE")"
dc logs --tail 100 "$SVC"
```

Review logs privately for archive notice, schema errors, connector state,
existing login and queue warnings. Stop on unintended registration, extra
workers, permission failures or unexpected redactions. Recheck settings after
configuration upgrades. Do not post raw logs.

## Live acceptance checklist (manual, not performed)

Follow [the detailed test matrix](ARCHIVE.md) with informed participants.
In both directions and DM/group, verify messages, image/video/audio/document,
linked-device duplicates, edits, reactions, receipt sync, explicit deletes
for me/everyone/admin, chat deletion and later replies. Confirm an uploaded
WhatsApp view-once fixture stays readable after viewing, revoke and applicable
expiry. Check disabled bridging separately. Verify Matrix-native limited
views expire. Wait through actual 24-hour, 7-day and 90-day timers, changes,
reconnect, restart and backfill. Verify deliberate Matrix removal and bans,
leave and membership changes. Record only aggregate results. Treat failures
as a stop condition and request a separate promotion decision.

## Rollback decision

Stop the candidate with `dc stop "$SVC"`, disable fallback and snapshot the
current state separately. Inspect schema and config compatibility, changed
logins, messages, crypto state and jobs since cutover. A binary rollback is
safe only with verified backward compatibility and no unresolved migration.
Retain new writes. If uncertain, keep stopped or return to the verified
protected build. An older or unpatched binary ignores the marker.

If incompatible, get explicit approval for any loss or reconciliation of
post-backup state. Restore into **new empty** locations with all writers
stopped. Recheck hashes first. For example, extract data.tar into NEW_DATA
using the probe command above. For SQLite use
`sqlite3 "$NEW_DB" ".restore '$backup'"` into a fresh path with no stale WAL.
For PostgreSQL provision an empty database with matching roles and use
`pg_restore --exit-on-error -d "service=$RESTORE_SERVICE" "$backup"`.
Verify counts, ownership and keys before carefully switching only the
bridge's data mount and connection. Preserve the same registration.
Never restore shared homeserver data or start both copies. Old backups may
reintroduce expired jobs. Rebind backend, DATA and BRIDGE_ID to the actual
target and make a fresh verified pre-cleanup backup before any retirement.

For **every** disable, downgrade or restore, privately check the prior
configuration, apply the reviewed digest override for OLD_IMAGE, and block
startup on any nonzero preflight. Do not use an older config if it loses
new state. Repeat post-start verification and keep original snapshots.

```bash
[[ "$OLD_IMAGE" =~ @sha256:[0-9a-f]{64}$ ]]
docker pull --platform linux/amd64 "$OLD_IMAGE"
printf 'services:\n  %s:\n    image: "%s"\n' "$SVC" "$OLD_IMAGE" > "$B/pin.yaml"
queue --require-clear && dc up -d --no-deps --no-build --pull never "$SVC"
```

## Isolated evidence

`python3 rehearse.py` uses only fresh network-disabled containers and synthetic
SQLite state. It generates an isolated registration, boots to the Matrix
connector boundary, seeds an overdue row, restores a stopped snapshot,
checks blocked deactivation, retires only that fixture row and starts with
archive off. The registration and portal survive. Both modes use the same
candidate binary. This does not prove a schema downgrade to a different
binary. CI also runs PostgreSQL retirement and a disposable pg_dump/pg_restore
round trip. No real login, homeserver, production migration or live timer
has been exercised.
