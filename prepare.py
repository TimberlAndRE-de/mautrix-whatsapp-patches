"""Fetch clean sources into a new disposable directory and check both patches."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
lock = json.loads((ROOT / "upstream.lock.json").read_text())
dest = Path(sys.argv[1]).resolve()
dest.mkdir(parents=True)
patches = ROOT / "patches"
if sorted(p.name for p in patches.iterdir()) != ["mx.patch", "wa.patch"]:
    sys.exit("Unexpected or missing patch")


if [p["file"] for p in lock["patches"]] != ["patches/mx.patch", "patches/wa.patch"]:
    sys.exit("Unexpected patch order")
for patch in lock["patches"]:
    if hashlib.sha256((ROOT / patch["file"]).read_bytes()).hexdigest() != patch["sha256"]:
        sys.exit("Patch checksum mismatch")


def prepare(name, source):
    tree = dest / name
    tree.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "core.autocrlf=false", *args], cwd=tree
        )

    sha = source["commit"]
    git("init", "-q", "--object-format=sha1")
    git("fetch", "--depth=1", "--no-tags", source["repository"],
        "refs/tags/" + source["version"] if name == "mx" else
        "refs/tags/" + source["release_tag"] if "release_tag" in source else sha)
    git("checkout", "-q", "--detach", "FETCH_HEAD")
    if git("rev-parse", "HEAD").decode().strip() != sha:
        sys.exit("Unexpected commit")
    if not (tree / "LICENSE").stat().st_size:
        sys.exit("Missing license")
    patch = patches / (name + ".patch")
    git("apply", "--check", "--index", "--whitespace=error-all", str(patch))
    git("apply", "--index", "--whitespace=error-all", str(patch))
    actual = git("diff", "--cached", "--full-index", "--no-ext-diff", "--no-color", "--default-prefix")
    expected = patch.read_bytes()
    if actual != expected:
        for section in expected.split(b"diff --git ")[1:]:
            if section not in actual:
                print(name, "patch drift:", section.splitlines()[0].decode(), file=sys.stderr)
        sys.exit("Noncanonical or shifted patch")
    print(name, sha)


mx = lock["mautrix_go"]
if "release_tag" in lock["whatsapp"]:
    from tracker import proposal
    wa = lock["whatsapp"]
    if proposal(dict(tag=wa["release_tag"], commit=wa["commit"], version=wa["version"],
                     go_commit=mx["commit"], go_version=mx["version"]))["whatsapp"] != wa:
        sys.exit("Inconsistent stable pin")
prepare("mx", mx)
prepare("wa", lock["whatsapp"])
mod = dest / "wa/go.mod"
data = mod.read_text()
if "\t" + mx["module"] + " " + mx["version"] + "\n" not in data or "replace " in data:
    sys.exit("Unexpected module selection")
mod.write_bytes((data + "\nreplace " + mx["module"] + " => ../mx\n").encode())
for name in ["verify.sh", "upstream.lock.json"]:
    (dest / name).write_bytes((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
