import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

import publish as p
import runtime_source as runtime
import source_offer as offer


ENV = dict(GITHUB_REPOSITORY=p.REPO, GITHUB_REF="refs/heads/main", GITHUB_REF_PROTECTED="true",
           GITHUB_EVENT_NAME="push", GITHUB_SHA="commit", GITHUB_ACTOR="fixture", GH_TOKEN="test",
           TESTED_ID="sha256:" + "a"*64, TESTED_SHA256="checksum", GITHUB_RUN_ATTEMPT="2")


class Publication(unittest.TestCase):
    def setUp(self):
        # No shell, authenticated network access or real registry writes.
        for name in ("run", "output", "stage", "digest", "registry", "api", "verify_asset", "smoke", "labels"):
            setattr(self, name, self.enterContext(patch.object(p, name)))
        self.login = self.enterContext(patch("publish.subprocess.run"))
        self.config = "sha256:" + "b"*64
        self.enterContext(patch("publish.config_digest", return_value=self.config))
        self.labels.return_value = {"org.opencontainers.image.revision": "commit"}
        self.api.side_effect = self.github
        self.release = None
        self.tag = None
        self.image = None
        self.uploaded = {}
        self.registry.side_effect = lambda _: self.image
        self.output.return_value = self.smoke.return_value = ENV["TESTED_ID"]
        self.digest.return_value = "checksum"
        self.run.side_effect = self.execute
        self.stage.side_effect = self.assemble
        self.names = {"source.tar.gz", "runtime-001.tar", "runtime.tsv", "candidate.json", "SHA256SUMS",
                      "LICENSE", "LICENSE.md", "MPL-2.0", "NOTICES.md", "LICENSE.exceptions"}

    def assemble(self, image_id, directory, config):
        for name in self.names:
            (directory / name).write_bytes(b"fixture")

    def github(self, path, *args):
        if path == "commits/main":
            return {"sha": "commit"}
        if path.startswith("git/matching-refs"):
            return [] if not self.tag else [dict(ref="refs/tags/" + p.TAG, object=dict(type="commit", sha=self.tag))]
        if path.startswith("releases?"):
            return [[self.release] if self.release else []]
        if path == "releases":
            self.assertIsNone(self.release)
            self.assertIn("draft=true", args)
            self.release = dict(tag_name=p.TAG, id=1, draft=True, target_commitish="commit",
                                body=p.notes("commit", self.config), assets=[])
        elif path == "releases/1":
            if args:
                self.assertIn("make_latest=false", args)
                self.assertEqual(self.names, self.uploaded.keys())
                self.release.update(draft=False, immutable=True)
                self.tag = "commit"
        else:
            self.fail(path)
        return self.release

    def execute(self, *args):
        if args[:3] == ("gh", "release", "upload"):
            name = args[4].name
            self.assertNotIn(name, self.uploaded)
            self.assertNotIn("--clobber", args)
            self.uploaded[name] = True
            self.release["assets"].append(dict(name=name, digest="sha256:checksum", state="uploaded", size=7))
        if args[:2] == ("docker", "push"):
            self.assertIsNone(self.image)
            self.assertEqual(self.verify_asset.call_count, len(self.names))
            self.image = self.config

    def test_release_then_skip_even_on_new_main_build(self):
        p.publish(ENV)
        self.assertEqual(self.image, self.config)
        self.run.reset_mock()
        p.publish(dict(ENV, TESTED_ID="different"))
        self.run.assert_not_called()
        self.login.assert_called_once()

    def test_unauthorized(self):
        for key, value in (("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_EVENT_NAME", "workflow_dispatch"),
                           ("GITHUB_REF", "refs/heads/topic"), ("GITHUB_REF_PROTECTED", "false"),
                           ("GITHUB_REPOSITORY", "fork"), ("GITHUB_SHA", "stale")):
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                p.publish(dict(ENV, **{key: value}))
        self.run.assert_not_called()

    def test_orphan_git_or_registry_tag(self):
        self.tag = "commit"
        with self.assertRaises(RuntimeError):
            p.publish(ENV)
        self.tag, self.image = None, "foreign"
        with self.assertRaises(RuntimeError):
            p.publish(ENV)
        self.run.assert_not_called()

    def test_artifact_and_smoke_gates(self):
        with self.assertRaises(RuntimeError):
            p.publish(dict(ENV, TESTED_SHA256="wrong"))
        self.run.assert_not_called()
        self.smoke.return_value = "different"
        with self.assertRaises(RuntimeError):
            p.publish(ENV)
        self.stage.assert_not_called()

    def test_resume_partial_draft(self):
        def interrupt(*args):
            if self.uploaded:
                raise RuntimeError("interrupted upload")
            self.execute(*args)
        self.run.side_effect = interrupt
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            p.publish(ENV)
        self.login.assert_not_called()
        self.run.side_effect = self.execute
        p.publish(ENV)
        self.assertEqual(self.image, self.config)

    def test_source_published_image_absent(self):
        error = HTTPError("asset", 404, "", {}, None)
        self.addCleanup(error.close)
        self.verify_asset.side_effect = error
        with self.assertRaises(HTTPError):
            p.publish(ENV)
        self.login.assert_not_called()
        self.release["assets"][0]["digest"] = "sha256:wrong"
        with self.assertRaisesRegex(RuntimeError, "Conflicting"):
            p.publish(ENV)
        self.release["assets"][0]["digest"] = "sha256:checksum"
        self.verify_asset.reset_mock(side_effect=True)
        p.publish(ENV)
        self.assertEqual(self.image, self.config)

    def test_racing_writer_and_new_main(self):
        self.registry.side_effect = [None, "occupied"]
        with self.assertRaisesRegex(RuntimeError, "overwrite"):
            p.publish(ENV)
        self.registry.side_effect = lambda _: None
        self.verify_asset.side_effect = lambda _: setattr(self.labels, "return_value",
                                                         {"org.opencontainers.image.revision": "old"})
        with self.assertRaisesRegex(RuntimeError, "Stale"):
            p.publish(ENV)
        self.assertIsNone(self.image)


class Transport(unittest.TestCase):
    def test_registry(self):
        for status, code in ((404, "MANIFEST_UNKNOWN"), (404, "UNKNOWN"), (403, "DENIED"), (500, "ERROR")):
            body = json.dumps({"errors": [{"code": code}]}).encode()
            with patch("publish.build_opener") as opener:
                error = HTTPError("ghcr", status, "", {}, io.BytesIO(body))
                self.addCleanup(error.close)
                opener.return_value.open.side_effect = [io.BytesIO(b'{"token":"test"}'), error]
                if code == "MANIFEST_UNKNOWN":
                    self.assertIsNone(p.registry(ENV))
                else:
                    with self.assertRaises((HTTPError, RuntimeError)):
                        p.registry(ENV)

    def test_redirect(self):
        req = Request(offer.BASE + "/source.tar.gz")
        redirect = offer.AssetRedirect().redirect_request
        host = "release-assets.githubusercontent.com"
        allowed = "https://" + host + "/asset?signature=fixture"
        target = redirect(req, None, 302, "", {}, allowed)
        self.assertFalse(target.has_header("Authorization"))
        for url in ("http://" + host, allowed.replace(host, host + ".invalid"),
                    "https://user@" + host, "https://example.invalid"):
            with self.assertRaises(RuntimeError):
                redirect(req, None, 302, "", {}, url)
        with self.assertRaises(RuntimeError):
            redirect(target, None, 302, "", {}, allowed)

    def test_exact_bytes(self):
        with tempfile.TemporaryDirectory() as tmp, patch("source_offer.build_opener") as opener:
            path = Path(tmp) / "fixture"
            path.write_bytes(b"fixture")
            for data in (b"fixture", b"fixture-extra", b"short", b"changed"):
                response = io.BytesIO(data)
                response.status = 200
                opener.return_value.open.return_value = response
                if data == b"fixture":
                    offer.verify_asset(path)
                else:
                    with self.assertRaises(RuntimeError):
                        offer.verify_asset(path)

    def test_runtime_source_integrity(self):
        with self.assertRaises(RuntimeError):
            runtime.inventory("")
        with tempfile.TemporaryDirectory() as tmp, patch.object(runtime, "download", side_effect=[
                b'sha512sums="bad  file.tar.gz"', b"changed"]):
            with self.assertRaisesRegex(RuntimeError, "Checksum"):
                runtime.collect(Path(tmp), "fixture", "a"*40)
