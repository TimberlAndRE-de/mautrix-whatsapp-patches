"""Build from locked patches or smoke-test the exact candidate by image ID."""
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
LOCK = json.loads((ROOT / "upstream.lock.json").read_text())
REPO = "TimberlAndRE-de/mautrix-whatsapp-patches"
PACKAGE = REPO.lower()
TAG = LOCK["proposed_image_tag"]
IMAGE = f"ghcr.io/{PACKAGE}:{TAG}"
BIN = "/usr/bin/mautrix-whatsapp"
SHARE = "/usr/share/mautrix-whatsapp"
RECIPE = ("runtime_source.py", "runtime-source.sha256", "test_release.py",
          "LICENSE", "source_offer.py", "UPSTREAM.md", "DEPLOY.md", "tracker.py", "report_upstream.py",
          "test_tracker.py", "rehearse.py", ".github/actions/verify/action.yml",
          ".github/workflows/upstream.yml", "Dockerfile", "builder.lock", "runtime.lock", "notices.sha256", "NOTICES.md",
          "LICENSE.md", "prepare.py", "verify.sh", "upstream.lock.json", "candidate.py",
          "patches/mx.patch", "patches/wa.patch", "ARCHIVE.md", "BUILD.md",
          "pending.py", "test_pending.py", "check_postgres.py", "check_checkout.py",
          "publish.py", "check_registry.py", "test_candidate.py", ".github/workflows/image.yml", ".gitattributes")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def output(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def labels():
    wa = LOCK["whatsapp"]
    rev = LOCK["patch_revision"]
    require(type(rev) is int and rev > 0 and re.fullmatch(r"[0-9][A-Za-z0-9_.-]{0,127}", TAG) and
            LOCK["platforms"] == ["linux/amd64"] and
            TAG == wa["version"].removeprefix("v").replace("+", "-") + f"-p{rev}" and
            (wa["version"].endswith(wa["commit"][:8]) or wa.get("release_tag")), "Inconsistent lock")
    return {
        "org.opencontainers.image.source": f"https://github.com/{REPO}",
        "org.opencontainers.image.documentation": f"https://github.com/{REPO}/releases/tag/{TAG}",
        "org.opencontainers.image.revision": output("git", "rev-parse", "HEAD"),
        "org.opencontainers.image.version": TAG,
        "org.opencontainers.image.licenses": "AGPL-3.0-or-later AND MPL-2.0",
        "org.mautrix.whatsapp.commit": wa["commit"],
        "org.mautrix.whatsapp.version": wa["version"],
        "org.mautrix.go.commit": LOCK["mautrix_go"]["commit"],
        "org.mautrix.go.version": LOCK["mautrix_go"]["version"],
        "org.mautrix.patch.revision": str(rev),
    }


def build(dest):
    metadata = labels()
    require(not output("git", "status", "--porcelain", "--untracked-files=no"),
            "Build requires a clean revision")
    run(sys.executable, "-m", "unittest", "-v")
    run(sys.executable, "prepare.py", dest)
    for name in RECIPE:
        target = dest / "recipe" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        require(data.strip(), f"Missing recipe content: {name}")
        target.write_bytes(data)
    (dest / ".dockerignore").write_bytes(b"**/.git\n")
    args = ["docker", "build", "--platform=linux/amd64", "--provenance=false",
            "--build-arg", "SOURCE_DATE_EPOCH=" + output("git", "show", "-s", "--format=%ct"),
            "--file", dest / "recipe/Dockerfile", "--tag", IMAGE]
    for key, value in metadata.items():
        args.extend(["--label", f"{key}={value}"])
    run(*args, dest)
    smoke(IMAGE)


def check_source(path):
    with tarfile.open(path) as src:
        def read(name):
            item = src.getmember(name)
            require(item.isfile() and item.size, f"Missing source: {name}")
            return src.extractfile(item).read()

        for name in RECIPE:
            require(read("recipe/" + name) == (ROOT / name).read_bytes().replace(b"\r\n", b"\n"),
                    f"Recipe mismatch: {name}")
        require(read("recipe/LICENSE") == read("wa/LICENSE"), "Project license mismatch")
        require(json.loads(read("upstream.lock.json")) == LOCK, "Archive lock mismatch")
        notices = (ROOT / "notices.sha256").read_text().splitlines()
        require({line.split()[1] for line in notices} ==
                {"wa/LICENSE", "wa/LICENSE.exceptions", "mx/LICENSE"}, "Incomplete notice inventory")
        for line in notices:
            digest, name = line.split()
            require(hashlib.sha256(read(name)).hexdigest() == digest, "License mismatch")
        require(b"replace maunium.net/go/mautrix => ../mx" in read("wa/go.mod"), "Wrong dependency")
        require(b"PreserveMessages" in read("wa/pkg/connector/config.go") and
                b"checkArchiveTransition" in read("mx/bridgev2/bridge.go"), "Missing archive code")
        read("wa/vendor/modules.txt")
        read("wa/docker-run.sh")
        read("go/LICENSE")
        read("go/src/runtime/proc.go")


def config_digest(saved):
    # Classic Docker reports the config as Id, containerd can report a manifest.
    with tarfile.open(saved) as archive:
        entry, = json.load(archive.extractfile("manifest.json"))
        require(IMAGE in entry["RepoTags"], "Unexpected saved image")
        config = archive.extractfile(entry["Config"]).read()
        require(labels().items() <= json.loads(config)["config"]["Labels"].items(),
                "Saved image provenance mismatch")
        return "sha256:" + hashlib.sha256(config).hexdigest()


def smoke(image):
    info = json.loads(output("docker", "image", "inspect", image))[0]
    cfg = info["Config"]
    require((info["Os"], info["Architecture"]) == ("linux", "amd64") and
            cfg["Cmd"] == ["/docker-run.sh"] and not cfg.get("Entrypoint"), "Unexpected runtime")
    require(labels().items() <= cfg["Labels"].items(), "Provenance mismatch")
    image = info["Id"]
    command = ["docker", "run", "--rm", "--network=none", "--entrypoint"]
    version = output(*command, BIN, image, "--version")
    require(version.startswith("mautrix-whatsapp " + LOCK["whatsapp"]["version"] + " "), version)
    print(version)
    container = output("docker", "create", "--network=none", image)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            run("docker", "start", "-a", container)
            require(output("docker", "wait", container) == "0", "Entrypoint failed")
            run("docker", "cp", container + ":/data/config.yaml", tmp)
            config = (Path(tmp) / "config.yaml").read_text(encoding="utf8")
            for key in ("preserve_messages", "disable_view_once"):
                require(f"    {key}: false" in config.splitlines(), "Wrong feature default")
            run("docker", "cp", container + ":" + SHARE + "/source.tar.gz", tmp)
            check_source(Path(tmp) / "source.tar.gz")
    finally:
        run("docker", "rm", "-v", container)
    run(*command, "/bin/sh", image, "-ec", """
        /usr/bin/mautrix-whatsapp -e -c /tmp/sample.yaml
        sed -i 's/preserve_messages: false/preserve_messages: true/' /tmp/sample.yaml
        if /usr/bin/mautrix-whatsapp -c /tmp/sample.yaml >/tmp/log 2>&1; then exit 1; fi
        grep -q 'homeserver.address not configured' /tmp/log
        grep -qx '    preserve_messages: true' /tmp/sample.yaml
    """)
    print("Verified", image)
    return image


if __name__ == "__main__":
    if sys.argv[1:] == ["smoke"]:
        smoke(IMAGE)
    elif sys.argv[1:] == ["build"]:
        build(ROOT / "work" / "candidate")
    else:
        sys.exit("Usage: python candidate.py build|smoke")
