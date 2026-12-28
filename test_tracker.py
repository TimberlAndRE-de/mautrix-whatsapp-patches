import copy
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import candidate
import publish
import report_upstream as reports
import source_offer
import tracker


def release(tag, draft=False, prerelease=False):
    return dict(tag_name=tag, draft=draft, prerelease=prerelease)


class Discovery(unittest.TestCase):
    def test_numeric_stable_only(self):
        rows = [release("v0.2712.0", draft=True), release("v0.2708.0", prerelease=True),
                release("main"), release("v0.2703.0-rc.1"), release("v0.2702.9"),
                release("v0.2702.10"), release("v0.2713.0")]
        self.assertEqual(tracker.newest(rows), "v0.2702.10")
        self.assertIsNone(tracker.newest(rows[:4]))

    def test_real_ancestry(self):
        with tempfile.TemporaryDirectory() as tree:
            def git(*args):
                return tracker.git(*args, cwd=tree)
            git("init", "-q")
            def commit():
                git("-c", "user.name=test", "-c", "user.email=test@example.invalid",
                    "commit", "--allow-empty", "-qm", "test")
                return git("rev-parse", "HEAD")
            old, new = commit(), commit()
            self.assertEqual(tracker.relation(tree, old, new), "new")
            self.assertEqual(tracker.relation(tree, new, old), "older")
            self.assertEqual(tracker.relation(tree, new, new), "unchanged")

    def test_new_stable_lock(self):
        original = copy.deepcopy(tracker.LOCK)
        info = {}
        with patch("tracker.releases", return_value=[release("v0.9912.0")]), patch(
                "tracker.resolve", side_effect=["a"*40, "b"*40]), patch(
                "tracker.git", side_effect=["", "", original["whatsapp"]["commit"],
                                            "pkg/connector/handlewhatsapp.go",
                                            "maunium.net/go/mautrix v0.35.0", 'Version: "99.12",']):
            self.assertEqual(tracker.discover(info), "new")
        self.assertEqual(info["changed"], ["pkg/connector/handlewhatsapp.go"])
        lock = tracker.proposal(info)
        self.assertEqual(lock["proposed_image_tag"], "99.12-p1")
        self.assertEqual(lock["mautrix_go"]["commit"], "b"*40)
        self.assertEqual(lock["whatsapp"]["release_tag"], "v0.9912.0")
        self.assertEqual(original, tracker.LOCK)
        with self.assertRaises(RuntimeError):
            tracker.proposal(dict(info, version="v99.11"))

    def test_same_calendar_promotion_requires_dev_and_strict_descent(self):
        base, head = "a" * 40, "b" * 40
        dev = "v26.12+dev.aaaaaaaa"
        cases = [
            (dev, base, "new"),
            (dev.replace(base[:8], head[:8]), base, "older"),
            (dev, head, "older"),
            (dev, "c" * 40, "divergent"),
            ("v26.12", base, "older"),
            ("v26.12.0", base, "older"),
            ("v26.12+other", base, "older"),
            ("v26.12.1+dev.aaaaaaaa", base, "older"),
        ]
        for version, merge_base, expected in cases:
            info = {}
            # Only a valid promotion may read the candidate's dependency and version.
            replies = ["", "", merge_base]
            if expected == "new":
                replies.extend(["", "maunium.net/go/mautrix v0.34.0", 'Version: "26.12",'])
            with self.subTest(version=version, merge_base=merge_base), patch.dict(
                    tracker.LOCK["whatsapp"], commit=base, version=version), patch(
                    "tracker.releases", return_value=[release("v0.2612.0")]), patch(
                    "tracker.resolve", side_effect=[head, "d" * 40]), patch(
                    "tracker.git", side_effect=replies):
                if expected == "divergent":
                    with self.assertRaisesRegex(RuntimeError, "Divergent"):
                        tracker.discover(info)
                else:
                    self.assertEqual(tracker.discover(info), expected)
                if expected == "new":
                    lock = tracker.proposal(info)
                    self.assertEqual(lock["whatsapp"]["commit"], head)
                    self.assertEqual(lock["whatsapp"]["release_tag"], "v0.2612.0")
                    self.assertEqual(lock["proposed_image_tag"], "26.12-p1")

    def test_unchanged_and_older(self):
        with patch("tracker.releases", return_value=[release("v0.2601.0")]), patch(
                "tracker.resolve", return_value=tracker.LOCK["whatsapp"]["commit"]):
            self.assertEqual(tracker.discover({}), "unchanged")
        with patch("tracker.releases", return_value=[release("v0.0101.0")]), patch(
                "tracker.resolve", return_value="a"*40), patch("tracker.git", return_value=""), patch(
                "tracker.relation", return_value="new"):
            self.assertEqual(tracker.discover({}), "older")

    def test_transient(self):
        with patch("tracker.releases", side_effect=TimeoutError), patch.dict(
                "os.environ", {"GITHUB_OUTPUT": ""}):
            self.assertEqual(tracker.scan(), "discovery-error")


class ReportTests(unittest.TestCase):
    env = dict(GITHUB_EVENT_NAME="schedule", GITHUB_REF="refs/heads/main",
               GITHUB_REPOSITORY=candidate.REPO, GITHUB_SHA="base", GITHUB_RUN_ID="1",
               CANDIDATE='{"tag":"v0.9912.0","commit":"' + "a"*40 +
                         '","go_version":"v0.35.0","go_commit":"' + "b"*40 +
                         '","version":"v99.12"}', STATUS="new", RESULT="success")

    def setUp(self):
        self.items = []
        self.calls = []

    def api(self, path, method="GET", **data):
        if method == "LIST":
            return self.items
        if method == "GET":
            if path == "commits/main":
                return {"sha": "base"}
            if path.startswith("git/matching-refs"):
                return []
            return {"tree": {"sha": "tree"}}
        self.calls.append((path, method, data))
        if path in ("issues", "pulls"):
            self.items.append(dict(number=1, state="open", body=data["body"],
                                   user={"login": "github-actions[bot]"}))
        return {"sha": "object"}

    def test_compatible_creates_one_draft(self):
        with patch("report_upstream.api", self.api):
            reports.report(self.env)
            reports.report(self.env)
        self.assertEqual([x[0] for x in self.calls], ["git/trees", "git/commits", "git/refs", "pulls"])
        self.assertTrue(self.calls[-1][2]["draft"])
        self.assertEqual([f["path"] for f in self.calls[0][2]["tree"]], ["upstream.lock.json"])

    def test_incompatible_updates_one_issue(self):
        with patch("report_upstream.api", self.api):
            for stage in ("patch", "test-build-smoke"):
                reports.report(dict(self.env, RESULT="failure", STAGE=stage))
        self.assertEqual([x[:2] for x in self.calls], [("issues", "POST"), ("issues/1", "PATCH")])
        for text in ("config.go", "v0.35.0", "a"*40, "actions/runs/1"):
            self.assertIn(text, self.calls[0][2]["body"])

    def test_transient_and_ignored(self):
        with patch("report_upstream.api", self.api):
            for status in ("older", "unchanged", "no-stable-release"):
                reports.report(dict(self.env, STATUS=status))
            self.assertEqual(self.calls, [])
            for _ in range(2):
                reports.report(dict(self.env, STATUS="discovery-error", CANDIDATE="{}"))
            self.assertEqual(len(self.items), 1)
            with self.assertRaises(RuntimeError):
                reports.report(dict(self.env, GITHUB_SHA="stale"))


class SourceOffer(unittest.TestCase):
    def test_exact_public_bytes(self):
        with tempfile.TemporaryDirectory() as tmp, patch("source_offer.build_opener") as opener:
            archive = Path(tmp) / "fixture.tar.gz"
            archive.write_bytes(b"fixture")
            for base in ("", "http://example.invalid", "https://example.invalid/?secret=x"):
                with self.assertRaises(RuntimeError):
                    source_offer.check_url(base, archive)
            for data in (b"fixture", b"fixture-extra", b"short"):
                response = io.BytesIO(data)
                response.status = 200
                opener.return_value.open.return_value = response
                if data == b"fixture":
                    source_offer.check_url("https://example.invalid", archive)
                else:
                    with self.assertRaises(RuntimeError):
                        source_offer.check_url("https://example.invalid", archive)

    def test_no_login_on_missing_offer(self):
        with patch("publish.authorize"), patch("publish.run"), patch(
                "publish.smoke", return_value="expected"), patch(
                "publish.verify_offer", side_effect=RuntimeError), patch("publish.subprocess.run") as login:
            with self.assertRaises(RuntimeError):
                publish.publish({"TESTED_ID": "expected", "SOURCE_BASE_URL": ""})
            login.assert_not_called()
