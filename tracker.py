"""Read-only, stable WhatsApp discovery. Only stage writes a disposable lock."""
import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from candidate import LOCK, ROOT, require

CAL = re.compile(r"v0\.(\d{2})(0[1-9]|1[0-2])\.(0|[1-9]\d*)")
SHA = re.compile("[0-9a-f]{40}")
MX = re.compile(r"v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?")
WA = "https://github.com/mautrix/whatsapp"
GO = "https://github.com/mautrix/go"


def releases():
    for page in range(1, 101):
        url = f"https://api.github.com/repos/mautrix/whatsapp/releases?per_page=100&page={page}"
        with urlopen(url, timeout=30) as response:
            rows = json.load(response)
        require(isinstance(rows, list), "Invalid release response")
        yield from rows
        if len(rows) < 100:
            return
    raise RuntimeError("Incomplete release listing")


def newest(rows):
    tags = (r["tag_name"] for r in rows if not r["draft"] and not r["prerelease"])
    return max((tag for tag in tags if CAL.fullmatch(tag)),
               key=lambda tag: tuple(map(int, CAL.fullmatch(tag).groups())), default=None)


def git(*args, cwd=None):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True, timeout=180).strip()


def resolve(repo, tag):
    ref = "refs/tags/" + tag
    refs = {name: sha for sha, name in (line.split() for line in
            git("ls-remote", "--tags", repo, ref, ref + "^{}").splitlines())}
    sha = refs.get(ref + "^{}", refs.get(ref, ""))
    require(SHA.fullmatch(sha), f"Missing immutable identity for {tag}")
    return sha


def relation(tree, base, head):
    if base == head:
        return "unchanged"
    try:
        common = git("merge-base", base, head, cwd=tree)
    except subprocess.CalledProcessError as err:
        if err.returncode == 1:
            raise RuntimeError("No common upstream history") from err
        raise
    if common == head:
        return "older"
    require(common == base, "Divergent release ancestry")
    return "new"


def proposal(info):
    lock = copy.deepcopy(LOCK)
    wa, mx = lock["whatsapp"], lock["mautrix_go"]
    tag, sha = info["tag"], info["commit"]
    match = CAL.fullmatch(tag)
    require(match and SHA.fullmatch(sha) and SHA.fullmatch(info["go_commit"])
            and MX.fullmatch(info["go_version"]), "Invalid candidate metadata")
    year, month, patch = match.groups()
    version = f"v{year}.{month}" + (f".{patch}" if patch != "0" else "")
    require(info["version"] in (version, version + ".0" if patch == "0" else version),
            "Release version mismatch")
    wa.update(commit=sha, version=info["version"], release_tag=tag)
    mx.update(version=info["go_version"], commit=info["go_commit"])
    lock.update(patch_revision=1, proposed_image_tag=info["version"][1:] + "-p1")
    return lock


def discover(info):
    require(LOCK["whatsapp"]["repository"] == WA and LOCK["mautrix_go"]["repository"] == GO,
            "Unexpected upstream")
    tag = newest(releases())
    if not tag:
        return "no-stable-release"
    info["tag"] = tag
    base = LOCK["whatsapp"]["commit"]
    head = info["commit"] = resolve(WA, tag)
    if head == base:
        return "unchanged"
    with tempfile.TemporaryDirectory() as tree:
        git("init", "-q", cwd=tree)
        git("fetch", "--quiet", "--no-tags", WA, base, head, cwd=tree)
        status = relation(tree, base, head)
        if status != "new":
            return status
        new = tuple(map(int, CAL.fullmatch(tag).groups()))
        version, _, metadata = LOCK["whatsapp"]["version"].partition("+")
        old = tuple(map(int, version[1:].split(".")))
        old = (old + (0,))[:3]
        # Strict descent was verified above. Only a pinned dev build can
        # advance to its stable release without increasing the calendar tuple.
        is_dev = metadata == f"dev.{base[:8]}"
        if new < old or (new == old and not is_dev):
            return "older"
        targets = {line[6:] for line in (ROOT / "patches/wa.patch").read_text().splitlines()
                   if line.startswith("+++ b/")}
        changed = git("diff", "--name-only", base, head, "--", *sorted(targets), cwd=tree)
        info["changed"] = sorted(targets.intersection(changed.splitlines()))
        mod = git("show", head + ":go.mod", cwd=tree)
        source = git("show", head + ":cmd/mautrix-whatsapp/main.go", cwd=tree)
    dep = re.findall(r"(?m)^\s*maunium\.net/go/mautrix\s+(\S+)", mod)
    require(len(dep) == 1 and MX.fullmatch(dep[0]), "Unsupported mautrix/go requirement")
    info["go_version"] = dep[0]
    info["go_commit"] = resolve(GO, dep[0])
    versions = re.findall(r'(?m)^\s*Version:\s*"([0-9.]+)"', source)
    require(len(versions) == 1, "Unknown WhatsApp version format")
    info["version"] = "v" + versions[0]
    proposal(info)
    return "new"


def scan():
    info = {}
    try:
        status = discover(info)
    except (OSError, subprocess.SubprocessError) as err:
        print("Discovery unavailable:", type(err).__name__, file=sys.stderr)
        status = "discovery-error"
    except (ValueError, KeyError, RuntimeError) as err:
        print("Unsupported metadata or ancestry:", err, file=sys.stderr)
        status = "metadata-error"
    result = json.dumps(info, separators=(",", ":"))
    print(status, result)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("status=" + status, "candidate=" + result, sep="\n", file=out)
    return status


if __name__ == "__main__":
    if sys.argv[1:] == ["stage"]:
        # Only used in a fresh read-only Actions workspace before compatibility checks.
        lock = proposal(json.loads(os.environ["CANDIDATE"]))
        (ROOT / "upstream.lock.json").write_bytes((json.dumps(lock, indent=2) + "\n").encode())
    elif len(sys.argv) == 1:
        sys.exit(int(scan().endswith("-error")))
    else:
        sys.exit("Usage: python tracker.py [stage]")
