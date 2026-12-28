"""Assemble corresponding sources and compare anonymous GitHub downloads."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from candidate import IMAGE, REPO, SHARE, TAG, check_source, config_digest, output, require, run
import runtime_source

RELEASE = f"https://github.com/{REPO}/releases"
BASE = f"{RELEASE}/download/{TAG}"


class AssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        require(req.full_url.startswith(BASE + "/") and parts.scheme == "https" and
                parts.netloc in ("release-assets.githubusercontent.com", "objects.githubusercontent.com"),
                "Unexpected release asset redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage(image_id, directory, config):
    cid = output("docker", "create", "--network=none", image_id)
    archive = directory / "source.tar.gz"
    try:
        run("docker", "cp", cid + ":" + SHARE + "/source.tar.gz", directory)
    finally:
        run("docker", "rm", "-v", cid)
    check_source(archive)
    with tarfile.open(archive) as src:
        for name in ("recipe/NOTICES.md", "recipe/LICENSE.md", "wa/LICENSE",
                     "wa/LICENSE.exceptions", "mx/LICENSE"):
            filename = "MPL-2.0" if name == "mx/LICENSE" else Path(name).name
            (directory / filename).write_bytes(src.extractfile(name).read())
    runtime_source.bundle(image_id, directory)
    metadata = dict(image=IMAGE, image_id=image_id, config=config, revision=output("git", "rev-parse", "HEAD"),
                    source=BASE + "/source.tar.gz", sha256=digest(archive))
    (directory / "candidate.json").write_bytes((json.dumps(metadata, sort_keys=True) + "\n").encode())
    sums = "".join(f"{digest(path)}  {path.name}\n" for path in sorted(directory.iterdir()))
    (directory / "SHA256SUMS").write_bytes(sums.encode())


def verify_asset(path):
    # No gh, cookies, token, or credentials on the initial request or redirect.
    with build_opener(AssetRedirect).open(BASE + "/" + path.name, timeout=120) as response:
        require(response.status == 200, f"Unavailable asset {path.name}")
        with path.open("rb") as stream:
            while True:
                block = stream.read(1024 * 1024)
                require(response.read(len(block) or 1) == block, f"Wrong public bytes for {path.name}")
                if not block:
                    break


if __name__ == "__main__":
    dest = Path("work/source")
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        saved = Path(tmp) / "image.tar"
        run("docker", "save", "-o", saved, IMAGE)
        stage(output("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"), dest, config_digest(saved))
