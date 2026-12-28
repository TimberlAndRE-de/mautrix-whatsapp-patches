"""Offline ordinary timer retirement. Never invoked by the bridge."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3

ORDINARY = ("after_send", "after_read", "after_read_by_recipient")


def retire(db, bridge, approval=None, postgres=False, *, require_clear=False):
    marker = "%s" if postgres else "?"
    try:
        if postgres:
            db.execute("LOCK TABLE portal, disappearing_message IN EXCLUSIVE MODE")
        else:
            db.execute("BEGIN IMMEDIATE")
        scope = "bridge_id = " + marker
        portals = db.execute("SELECT COUNT(*) FROM portal WHERE " + scope, (bridge,)).fetchone()[0]
        if not portals:
            raise ValueError("No matching portals")
        rows = db.execute(
            "SELECT d.mxid,d.type,d.mx_room,d.timestamp,d.timer,d.disappear_at,p.id "
            "FROM disappearing_message d LEFT JOIN portal p "
            "ON p.bridge_id=d.bridge_id AND p.mxid=d.mx_room "
            "WHERE d.bridge_id=" + marker + " ORDER BY d.mxid", (bridge,)
        ).fetchall()
        if any(r[-1] is None or r[1] not in (*ORDINARY, "view_limited") for r in rows):
            raise ValueError("Unassociated room or unknown timer class")
        jobs = [r for r in rows if r[1] in ORDINARY]
        digest = hashlib.sha256(json.dumps([bridge, portals, jobs]).encode()).hexdigest()
        print(f"Portals {portals}, ordinary {len(jobs)}, unstarted "
              f"{sum(r[5] is None for r in jobs)}, limited {len(rows)-len(jobs)}")
        if require_clear:
            if jobs:
                raise ValueError("Rollback refused: protected jobs remain")
            return
        if approval is None:
            print("Dry run. Approval digest", digest)
            return digest
        if approval != digest:
            raise ValueError("Scope changed or approval mismatch")
        deleted = db.execute(
            "DELETE FROM disappearing_message WHERE " + scope +
            " AND type IN ('after_send','after_read','after_read_by_recipient')", (bridge,)
        ).rowcount
        if deleted != len(jobs):
            raise ValueError("Unexpected affected row count")
        db.commit()
        print("Committed", deleted)
    finally:
        db.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sqlite", type=Path)
    source.add_argument("--postgres", action="store_true", help="Use libpq environment")
    parser.add_argument("--bridge", required=True, help="Explicit bridge_id, usually empty")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--approve")
    action.add_argument("--require-clear", action="store_true",
                        help="Return failure if any protected job remains")
    parser.add_argument("--verified-backup", type=Path)
    args = parser.parse_args()
    if args.approve is not None:
        backup = args.verified_backup
        if not backup or not backup.is_file() or not backup.stat().st_size or (
            args.sqlite and backup.samefile(args.sqlite)
        ):
            parser.error("Provide a separate, restore-tested backup")
    if args.postgres:
        import psycopg
        conn = psycopg.connect()
    else:
        conn = sqlite3.connect(args.sqlite.resolve(strict=True).as_uri() + "?mode=rw", uri=True)
    try:
        retire(conn, args.bridge, args.approve, args.postgres, require_clear=args.require_clear)
    finally:
        conn.close()
