import sqlite3
import unittest

from pending import retire


class Migration(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE portal(bridge_id, mxid, id);
            INSERT INTO portal VALUES ('','room',1),('other','room',2);
            CREATE TABLE message(mxid);
            INSERT INTO message VALUES ('sent'),('unread');
            CREATE TABLE disappearing_message(bridge_id, mxid, type, mx_room, timestamp, timer, disappear_at);
            INSERT INTO disappearing_message VALUES
                ('','sent','after_send','room',1,1,2),
                ('','unread','after_read','room',1,1,NULL),
                ('','recipient','after_read_by_recipient','room',1,1,NULL),
                ('','limited','view_limited','room',1,1,2),
                ('other','sent','after_send','room',1,1,2);
        """)

    def jobs(self):
        return list(self.db.execute("SELECT mxid FROM disappearing_message ORDER BY mxid"))

    def test_scoped_cleanup(self):
        token = retire(self.db, "")
        self.assertEqual(len(self.jobs()), 5)
        retire(self.db, "", token)
        self.assertEqual(self.jobs(), [("limited",), ("sent",)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM message").fetchone(), (2,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM portal").fetchone(), (2,))

    def test_preflight(self):
        with self.assertRaisesRegex(ValueError, "Rollback refused"):
            retire(self.db, "", require_clear=True)
        self.assertEqual(len(self.jobs()), 5)
        retire(self.db, "", retire(self.db, ""))
        retire(self.db, "", require_clear=True)
        with self.assertRaises(ValueError):
            retire(self.db, "other", require_clear=True)

    def test_ambiguous_jobs(self):
        for column, value in (("mx_room", "missing"), ("type", "unknown")):
            with self.subTest(column=column):
                self.db.execute(f"UPDATE disappearing_message SET {column}=? WHERE mxid='sent'", (value,))
                self.db.commit()
                with self.assertRaises(ValueError):
                    retire(self.db, "", require_clear=True)
                self.db.execute("UPDATE disappearing_message SET mx_room='room',type='after_send' WHERE mxid='sent'")
                self.db.commit()

    def test_refuse_drift(self):
        token = retire(self.db, "")
        with self.assertRaises(ValueError):
            retire(self.db, "missing")
        for value in ("after_read", "unknown"):
            self.db.execute("UPDATE disappearing_message SET type=? WHERE mxid='sent'", (value,))
            self.db.commit()
            with self.assertRaises(ValueError):
                retire(self.db, "", token)
            self.assertEqual(len(self.jobs()), 5)

    def test_rollback(self):
        token = retire(self.db, "")
        self.db.executescript("""
            CREATE TRIGGER abort_delete BEFORE DELETE ON disappearing_message
            WHEN OLD.mxid='recipient' BEGIN SELECT RAISE(FAIL,'fixture'); END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            retire(self.db, "", token)
        self.assertEqual(len(self.jobs()), 5)
