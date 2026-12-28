"""Run against a disposable PostgreSQL instance using libpq environment."""
import psycopg

from pending import retire


with psycopg.connect() as db:
    db.execute("""
        SET search_path = pg_temp;
        CREATE TEMP TABLE portal(bridge_id text, mxid text, id text);
        INSERT INTO portal VALUES ('','room','chat'),('other','room','chat');
        CREATE TEMP TABLE disappearing_message(
            bridge_id text, mxid text, type text, mx_room text,
            timestamp bigint, timer bigint, disappear_at bigint
        );
        INSERT INTO disappearing_message VALUES
            ('','sent','after_send','room',1,1,2),
            ('','unread','after_read','room',1,1,NULL),
            ('','limited','view_limited','room',1,1,2),
            ('other','sent','after_send','room',1,1,2);
    """)
    db.commit()
    approval = retire(db, "", postgres=True)
    retire(db, "", approval, postgres=True)
    retire(db, "", postgres=True, require_clear=True)
    rows = db.execute("SELECT bridge_id, type FROM disappearing_message ORDER BY bridge_id").fetchall()
    if rows != [("", "view_limited"), ("other", "after_send")]:
        raise RuntimeError("Timer scope mismatch")
    print("PostgreSQL cleanup passed")
