"""Stage source from an exact image and validate the participant-facing copy."""
import hashlib
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from candidate import IMAGE, SHARE, TAG, check_source, output, require, run


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def extract(image_id, directory):
    cid = output("docker", "create", "--network=none", image_id)
    try:
        run("docker", "cp", cid + ":" + SHARE + "/source.tar.gz", directory)
    finally:
        run("docker", "rm", "-v", cid)
    path = directory / "source.tar.gz"
    check_source(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    archive = directory / f"{TAG}-{digest}.tar.gz"
    path.rename(archive)
    (directory / "SHA256SUMS").write_bytes(f"{digest}  {archive.name}\n".encode())
    return archive


def check_url(base, path):
    parts = urlsplit(base)
    require(parts.scheme == "https" and parts.hostname and not parts.username and
            not parts.password and not parts.query and not parts.fragment, "Public HTTPS source URL required")
    url = base.rstrip("/") + "/" + path.name
    with build_opener(NoRedirect).open(url, timeout=60) as response:
        require(response.status == 200 and
                response.read(path.stat().st_size + 1) == path.read_bytes(),
                "Participant source differs from tested image")
    print("Verified corresponding source", url)


def verify_offer(image_id, base):
    with tempfile.TemporaryDirectory() as tmp:
        check_url(base, extract(image_id, Path(tmp)))


if __name__ == "__main__":
    dest = Path("work/source")
    dest.mkdir(parents=True)
    print(extract(output("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"), dest))
