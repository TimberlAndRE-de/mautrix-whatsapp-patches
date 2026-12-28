"""Offline start/backup/rollback exercise. No external data or network access."""
from contextlib import closing, contextmanager
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time

from candidate import IMAGE, output, require, run
from pending import retire


@contextmanager
def disposable(image):
    cid = output("docker", "create", "--network=none", image)
    try:
        yield cid
    finally:
        run("docker", "rm", "-fv", cid)


def fixture(image, path):
    with disposable(image) as cid:
        run("docker", "start", "-a", cid)
        path.mkdir()
        config = path / "config.yaml"
        run("docker", "cp", cid + ":/data/config.yaml", config)
        text = config.read_text(encoding="utf8")
        text = text.replace("example.com", "fixture.invalid").replace(
            "http://example.localhost:8008", "http://127.0.0.1:1")
        text = text.replace("type: postgres", "type: sqlite3-fk-wal").replace(
            "uri: postgres://user:password@host/database?sslmode=disable",
            "uri: file:/data/fixture.db?_txlock=immediate")
        config.write_bytes(text.encode())
        run("docker", "cp", config, cid + ":/data/config.yaml")
        run("docker", "start", "-a", cid)
        require(output("docker", "wait", cid) == "0", "Fixture registration failed")
        for name in ("config.yaml", "registration.yaml"):
            run("docker", "cp", cid + ":/data/" + name, path / name)


def boot(image, data, result, enabled, blocked=False):
    with disposable(image) as cid:
        config = data / "config.yaml"
        settings = config.read_text(encoding="utf8").replace(
            "preserve_messages: false", f"preserve_messages: {str(enabled).lower()}")
        config.write_bytes(settings.encode())
        run("docker", "cp", str(data) + "/.", cid + ":/data")
        run("docker", "start", cid)
        target = "protected jobs pending" if blocked else "Starting Matrix connector"
        for _ in range(60):
            logs = subprocess.check_output(["docker", "logs", cid], stderr=subprocess.STDOUT)
            if target.encode() in logs:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Did not reach expected startup checkpoint: " + target)
        if blocked:
            require(b"Starting Matrix connector" not in logs, "Late refusal")
            require(subprocess.check_output(["docker", "wait", cid], timeout=15).strip() != b"0",
                    "Expected nonzero startup status")
        else:
            run("docker", "stop", "-t", "3", cid)
        result.mkdir()
        run("docker", "cp", cid + ":/data/.", result)
        require((data / "registration.yaml").read_bytes() == (result / "registration.yaml").read_bytes(),
                "Registration changed")


@contextmanager
def database(path):
    with closing(sqlite3.connect((path / "fixture.db").resolve(strict=True).as_uri() +
                                 "?mode=rw", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "Corrupt backup")
        yield db


def exercise(root):
    image = output("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}")
    initial, old, backup, archive, refused, restored, final = [
        root / name for name in ("initial", "old", "backup", "archive", "refused", "restore", "final")]
    fixture(image, initial)
    boot(image, initial, old, False)
    with database(old) as db:
        db.execute("""INSERT INTO portal
            (bridge_id,id,receiver,mxid,name,topic,avatar_id,avatar_hash,avatar_mxc,
             name_set,avatar_set,topic_set,in_space,room_type,metadata)
            VALUES ('','chat','','room','','','','','',0,0,0,0,'','{}')""")
        db.execute("""INSERT INTO disappearing_message
            (bridge_id,mx_room,mxid,type,timer,disappear_at)
            VALUES ('','room','event','after_send',1,1)""")
        db.commit()
    shutil.copytree(old, backup)
    with database(backup) as db:
        require(db.execute("SELECT count(*) FROM disappearing_message").fetchone() == (1,),
                "Incomplete backup")
    boot(image, old, archive, True)
    with database(archive) as db:
        require(db.execute("SELECT value FROM kv_store WHERE key='whatsapp_archive_active'").fetchone()
                == ("1",), "Missing marker")
    # Attempt to disable against a copy with the protected job still present.
    cfg = archive / "config.yaml"
    cfg.write_bytes(cfg.read_bytes().replace(b"preserve_messages: true", b"preserve_messages: false"))
    boot(image, archive, refused, False, blocked=True)
    with database(refused) as db:
        require(db.execute("SELECT mxid FROM disappearing_message").fetchone() == ("event",),
                "Refusal changed the queue")
    shutil.copytree(backup, restored)
    with database(restored) as db:
        try:
            retire(db, "", require_clear=True)
        except ValueError as exc:
            require("Rollback refused" in str(exc), "Unexpected preflight failure")
        else:
            raise RuntimeError("Preflight missed protected row")
        # Only the disposable fixture is approved for retirement here.
        retire(db, "", retire(db, ""))
        retire(db, "", require_clear=True)
    boot(image, restored, final, False)
    with database(final) as db:
        require(db.execute("SELECT id FROM portal").fetchone() == ("chat",), "Portal lost")
        retire(db, "", require_clear=True)
    print("Offline rollback rehearsal passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
