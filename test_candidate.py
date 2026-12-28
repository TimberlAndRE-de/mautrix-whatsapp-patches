import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import candidate
import publish


class BuildTests(unittest.TestCase):
    def test_bad_patch_before_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "patches").mkdir()
            for item in ("prepare.py", "upstream.lock.json", "patches/wa.patch", "patches/mx.patch"):
                (root / item).write_bytes((candidate.ROOT / item).read_bytes())
            with (root / "patches/wa.patch").open("ab") as f:
                f.write(b"drift")
            result = subprocess.run([sys.executable, root / "prepare.py", root / "work/run"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Patch checksum mismatch", result.stderr)
            self.assertFalse((root / "work/run/mx").exists())

    def test_missing_source_and_licenses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.tar.gz"
            with tarfile.open(path, "w:gz"):
                pass
            with self.assertRaises(KeyError):
                candidate.check_source(path)
            with tarfile.open(path, "w:gz") as src:
                for name in candidate.RECIPE:
                    data = (candidate.ROOT / name).read_bytes().replace(b"\r\n", b"\n")
                    item = tarfile.TarInfo("recipe/" + name)
                    item.size = len(data)
                    src.addfile(item, io.BytesIO(data))
            with self.assertRaisesRegex(KeyError, "wa/LICENSE"):
                candidate.check_source(path)

    @patch("candidate.output", return_value="")
    @patch("candidate.run", side_effect=subprocess.CalledProcessError(1, "unittest"))
    def test_failed_tests_stop_build(self, execute, _):
        with self.assertRaises(subprocess.CalledProcessError):
            candidate.build(Path("unused"))
        execute.assert_called_once_with(sys.executable, "-m", "unittest", "-v")


class PublicationTests(unittest.TestCase):
    env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main",
               GITHUB_REPOSITORY=candidate.REPO, GITHUB_RUN_ATTEMPT="1",
               GITHUB_RUN_ID="1", GITHUB_ACTOR="requester", RELEASE_TAG=candidate.TAG,
               DISTRIBUTION_SHA="commit", GITHUB_SHA="commit", TESTED_ID="tested")

    def test_manual_gate(self):
        for key, value in (("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_RUN_ATTEMPT", "2"),
                           ("GITHUB_REF", "refs/heads/topic"), ("GITHUB_REPOSITORY", "fork"),
                           ("DISTRIBUTION_SHA", ""), ("RELEASE_TAG", "latest")):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                publish.authorize(dict(self.env, **{key: value}))

    @patch("publish.output", return_value="commit")
    def test_review(self, _):
        for actor, role in (("requester", "admin"), ("reviewer", "write"), ("reviewer", "maintain")):
            reviews = [{"state": "approved", "user": {"login": actor},
                        "environments": [{"name": "ghcr"}]}]
            with patch("publish.api", side_effect=[{"sha": "commit"}, reviews, {"role_name": role}]):
                if role == "maintain":
                    publish.authorize(self.env)
                else:
                    with self.assertRaises(RuntimeError):
                        publish.authorize(self.env)
        for responses in ([{"sha": "old"}], [{"sha": "commit"}, []]):
            with patch("publish.api", side_effect=responses), self.assertRaises(RuntimeError):
                publish.authorize(self.env)

    @patch("publish.authorize")
    @patch("publish.run")
    def test_failed_smoke_or_changed_artifact(self, run, _):
        for result in (RuntimeError("smoke failed"), "different"):
            with patch("publish.smoke", side_effect=[result]), self.assertRaises(RuntimeError):
                publish.publish(self.env)
        self.assertTrue(all(call.args[:2] == ("docker", "load") for call in run.call_args_list))

    def test_registry_gate(self):
        def error(status, code):
            data = json.dumps({"errors": [{"code": code}]}).encode()
            return HTTPError("registry", status, "", {}, io.BytesIO(data))

        for response in (io.BytesIO(), error(403, "DENIED"), error(404, "UNKNOWN"), error(500, "ERROR")):
            with patch("publish.urlopen", side_effect=[io.BytesIO(b'{"token":"test"}'), response]):
                with self.assertRaises((HTTPError, RuntimeError)):
                    publish.check_unused("fixture", "fixture")
        with patch("publish.urlopen", side_effect=[
                io.BytesIO(b'{"token":"test"}'), error(404, "MANIFEST_UNKNOWN")]):
            publish.check_unused("fixture", "fixture")
