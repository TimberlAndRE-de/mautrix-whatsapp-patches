"""Collect the exact Alpine recipes and verified inputs without running APKBUILD."""
from concurrent.futures import ThreadPoolExecutor
import base64
import hashlib
import io
import tomllib
import zipfile
from pathlib import Path
import re
import tarfile
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from candidate import ROOT, output, require


def inventory(database):
    packages = {}
    for block in database.strip().split("\n\n"):
        fields = dict(line.split(":", 1) for line in block.splitlines() if line[:2] in
                      ("P:", "V:", "o:", "c:", "L:"))
        require(len(fields) == 5, "Incomplete Alpine package metadata")
        name = fields["P"] + "-" + fields["V"]
        origin, commit = fields["o"], fields["c"]
        require(re.fullmatch(r"[a-z0-9][a-z0-9+_.-]*", origin) and
                re.fullmatch("[a-f0-9]{40}", commit) and fields["L"] and name not in packages,
                f"Invalid package metadata for {name}")
        packages[name] = (origin, commit, fields["L"])
    require(sorted(packages) == (ROOT / "runtime.lock").read_text().splitlines(),
            "Runtime source inventory differs from lock")
    return packages


def download(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=90) as response:
                require(response.status == 200 and response.url == url, f"Unexpected response for {url}")
                return response.read()
        except (URLError, TimeoutError) as err:
            if attempt == 2 or isinstance(err, HTTPError) and err.code == 404:
                raise
            time.sleep(2 ** attempt)


def collect(directory, origin, commit):
    root = f"https://raw.githubusercontent.com/alpinelinux/aports/{commit}"
    for repo in ("main", "community"):
        base = f"{root}/{repo}/{origin}/"
        try:
            recipe = download(base + "APKBUILD")
            break
        except HTTPError as err:
            if err.code != 404 or repo == "community":
                raise
    target = directory / origin / commit
    target.mkdir(parents=True)
    (target / "APKBUILD").write_bytes(recipe)
    text = recipe.decode()
    for items in re.findall(r'^(?:install|triggers)="([^"]+)"', text, re.M):
        for entry in items.replace("$pkgname", origin).split():
            filename = entry.split("=")[0]
            require(re.fullmatch(r"[\w+-][\w.+-]*", filename), f"Review hook {entry}")
            (target / filename).write_bytes(download(base + filename))
    if origin == "alpine-base" and not re.search("^source=", text, re.M):
        return
    sums = re.findall(r'^sha512sums="([^"]+)"', text, re.M)
    require(len(sums) == 1 and sums[0].strip(), f"Review sources for {origin}")
    for line in sums[0].strip().splitlines():
        digest, filename = line.split()
        require(re.fullmatch(r"[\w+-][\w.@+~-]*", filename), f"Review filename {filename}")
        try:
            data = download(base + filename)
        except HTTPError as err:
            if err.code != 404:
                raise
            data = download("https://distfiles.alpinelinux.org/distfiles/v3.25/" + filename)
        require(hashlib.sha512(data).hexdigest() == digest, f"Checksum mismatch for {origin}/{filename}")
        (target / filename).write_bytes(data)


def module_hash(data):
    # Go's h1 hashes the sorted list of file checksums and paths.
    index = hashlib.sha256()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in sorted(archive.namelist()):
            checksum = hashlib.sha256(archive.read(name)).hexdigest()
            index.update(f"{checksum}  {name}\n".encode())
    return "h1:" + base64.b64encode(index.digest()).decode()


def dependencies(directory):
    # The three locked Alpine builds with network-fetched runtime dependencies.
    inputs = {}
    for origin in ("rav1e", "libdovi", "yq-go"):
        source, = (directory / origin).glob("*/*.tar.gz")
        with tarfile.open(source) as archive:
            locks = [name for name in archive.getnames() if name.endswith(("/Cargo.lock", "/go.sum"))]
            require(locks, f"Missing dependency lock for {origin}")
            for name in locks:
                text = archive.extractfile(name).read().decode()
                if name.endswith("/Cargo.lock"):
                    for pkg in tomllib.loads(text)["package"]:
                        if "source" not in pkg:
                            continue
                        require(pkg["source"] == "registry+https://github.com/rust-lang/crates.io-index",
                                "Review non-registry dependency")
                        crate = pkg["name"]
                        filename = f"{crate}-{pkg['version']}.crate"
                        url = f"https://static.crates.io/crates/{crate}/{filename}"
                        inputs[url] = (filename, pkg["checksum"])
                else:
                    for line in text.splitlines():
                        module, version, checksum = line.split()
                        if version.endswith("/go.mod"):
                            continue
                        escaped = re.sub("[A-Z]", lambda m: "!" + m[0].lower(), module)
                        url = f"https://proxy.golang.org/{escaped}/@v/{version}.zip"
                        inputs[url] = (escaped.replace("/", "_") + "-" + version + ".zip", checksum)

    dest = directory / "dependencies"
    dest.mkdir()

    def fetch(url):
        filename, checksum = inputs[url]
        require(re.fullmatch(r"[\w!][\w.!+-]*", filename), f"Invalid dependency name {filename}")
        data = download(url)
        actual = module_hash(data) if filename.endswith(".zip") else hashlib.sha256(data).hexdigest()
        require(actual == checksum, f"Wrong dependency checksum for {filename}")
        with (dest / filename).open("xb") as stream:
            stream.write(data)

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(fetch, sorted(inputs)))


def inventory_hash(directory, files):
    index = hashlib.sha256()
    for path in files:
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        index.update(f"{checksum}  {path.relative_to(directory).as_posix()}\n".encode())
    return index.hexdigest()


def bundle(image_id, dest):
    packages = inventory(output("docker", "run", "--rm", "--network=none", "--entrypoint",
                                "cat", image_id, "/lib/apk/db/installed"))
    origins = sorted({value[:2] for value in packages.values()})
    lines = ["package\torigin\taports_commit\tlicense"]
    lines.extend("\t".join((name, *packages[name])) for name in sorted(packages))
    (dest / "runtime.tsv").write_bytes(("\n".join(lines) + "\n").encode())
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        with ThreadPoolExecutor(max_workers=5) as pool:
            jobs = [pool.submit(collect, directory, *pair) for pair in origins]
            for pair, job in zip(origins, jobs):
                try:
                    job.result()
                except Exception as err:
                    raise RuntimeError(f"Missing runtime source for {pair}") from err
        dependencies(directory)
        # Independently extractable archives below GitHub's per-asset limit.
        files = sorted((p for p in directory.rglob("*") if p.is_file()),
                       key=lambda p: p.relative_to(directory).as_posix())
        fingerprint = inventory_hash(directory, files)
        require(fingerprint == (ROOT / "runtime-source.sha256").read_text().strip(),
                f"Review runtime sources and scripts, inventory SHA-256 {fingerprint}")
        part = 0
        while files:
            part += 1
            with tarfile.open(dest / f"runtime-{part:03}.tar", "w") as archive:
                while files and archive.offset < 900_000_000:
                    path = files.pop(0)
                    item = tarfile.TarInfo(path.relative_to(directory).as_posix())
                    item.size = path.stat().st_size
                    require(0 < item.size < 1_000_000_000, f"Review runtime input {item.name}")
                    with path.open("rb") as stream:
                        archive.addfile(item, stream)
