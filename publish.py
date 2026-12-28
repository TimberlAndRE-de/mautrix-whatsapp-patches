"""Serialized, source-first publication of one protected main build."""
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from candidate import IMAGE, PACKAGE, REPO, TAG, config_digest, labels, output, require, run, smoke
from source_offer import BASE, digest, stage, verify_asset


def api(path, *args):
    return json.loads(output("gh", "api", f"repos/{REPO}/{path}", *args))


def authorize(env):
    require(env["GITHUB_EVENT_NAME"] == "push" and env["GITHUB_REF"] == "refs/heads/main" and
            env["GITHUB_REF_PROTECTED"] == "true" and env["GITHUB_REPOSITORY"] == REPO,
            "Only protected main pushes can publish")
    require(labels()["org.opencontainers.image.revision"] == env["GITHUB_SHA"] ==
            api("commits/main")["sha"], "Stale build or different checkout")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def registry(env):
    auth = base64.b64encode(f"{env['GITHUB_ACTOR']}:{env['GH_TOKEN']}".encode()).decode()
    request = Request(f"https://ghcr.io/token?service=ghcr.io&scope=repository:{PACKAGE}:pull,push",
                      headers={"Authorization": "Basic " + auth})
    opener = build_opener(NoRedirect)
    with opener.open(request, timeout=30) as response:
        bearer = json.load(response)["token"]
    request = Request(f"https://ghcr.io/v2/{PACKAGE}/manifests/{TAG}", headers={
        "Authorization": "Bearer " + bearer,
        "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
                  "application/vnd.docker.distribution.manifest.v2+json, "
                  "application/vnd.docker.distribution.manifest.list.v2+json",
    })
    try:
        with opener.open(request, timeout=30) as response:
            config = json.load(response)["config"]["digest"]
            require(re.fullmatch("sha256:[0-9a-f]{64}", config), "Unknown image format")
            return config
    except HTTPError as exc:
        if exc.code != 404:
            raise
        errors = json.load(exc)["errors"]
        require(len(errors) == 1 and errors[0]["code"] in ("MANIFEST_UNKNOWN", "NAME_UNKNOWN"),
                "Ambiguous registry response")
        return None


def state():
    pages = api("releases?per_page=100", "--paginate", "--slurp")
    matches = [r for page in pages for r in page if r["tag_name"] == TAG]
    require(len(matches) <= 1, "Conflicting releases. Review and reserve a new patch revision.")
    release = matches[0] if matches else None
    refs = [r["object"] for r in api("git/matching-refs/tags/" + TAG) if r["ref"] == "refs/tags/" + TAG]
    require(len(refs) <= 1 and all(r["type"] == "commit" for r in refs), "Unexpected Git tag")
    revision = refs[0]["sha"] if refs else None
    if release and not release["draft"]:
        require(revision and release["immutable"], "Require immutable release and matching Git tag")
    else:
        require(not revision, "Existing Git tag without published sources. Reserve a new revision.")
    return release, revision


def notes(revision, image_id):
    return (f"Tested {IMAGE} at {revision} (linux/amd64), image config {image_id}.\n\n"
            f"[Corresponding source]({BASE}/source.tar.gz) and [checksums]({BASE}/SHA256SUMS). "
            "Download all runtime tar files and runtime.tsv alongside the archive. "
            "See LICENSE.md and NOTICES.md. Inform participants and share this link before activation.")


def assets(release):
    files = release["assets"]
    hashes = {a["name"]: a["digest"] for a in files if a["state"] == "uploaded" and a["size"] > 0}
    require(len(hashes) == len(files) and all(hashes.values()), "Incomplete upload. Inspect draft assets.")
    return hashes


def sources(env, directory, release, config):
    revision = env["GITHUB_SHA"]
    body = notes(revision, config)
    expected = {p.name: "sha256:" + digest(p) for p in directory.iterdir()}
    authorize(env)
    if release is None:
        release = api("releases", "-X", "POST", "-f", "tag_name=" + TAG, "-f", "name=" + TAG,
                      "-f", "target_commitish=" + revision, "-f", "body=" + body, "-F", "draft=true")
    path = f"releases/{release['id']}"
    require(release["body"] == body and release["target_commitish"] == revision and
            assets(release).items() <= expected.items(),
            "Conflicting source or build. Retry the original artifact or review a new patch revision.")
    if release["draft"]:
        for name in sorted(expected.keys() - assets(release).keys()):
            authorize(env)
            run("gh", "release", "upload", TAG, directory / name, "--repo", REPO)
        require(assets(api(path)) == expected and state()[0]["id"] == release["id"], "Draft changed")
        authorize(env)
        api(path, "-X", "PATCH", "-F", "draft=false", "-f", "make_latest=false")
    published, tag = state()
    require(tag == revision and published["id"] == release["id"] and published["body"] == body and
            assets(published) == expected, "Published release differs. Stop and investigate.")
    for asset in sorted(directory.iterdir()):
        verify_asset(asset)


def push(env, config):
    subprocess.run(["docker", "login", "ghcr.io", "-u", env["GITHUB_ACTOR"], "--password-stdin"],
                   input=env["GH_TOKEN"], text=True, check=True)
    try:
        require(output("docker", "image", "inspect", IMAGE, "--format", "{{.Id}}") == env["TESTED_ID"],
                "Local image changed")
        require(registry(env) is None, "Refusing to overwrite an existing GHCR tag")
        authorize(env)
        run("docker", "push", "--platform=linux/amd64", IMAGE)
        require(registry(env) == config, "Unexpected registry config")
        run("docker", "pull", "--platform=linux/amd64", IMAGE)
        require(smoke(IMAGE) == env["TESTED_ID"], "Pulled image differs")
        print(output("docker", "image", "inspect", IMAGE, "--format", "{{json .RepoDigests}}"))
    finally:
        run("docker", "logout", "ghcr.io")


def publish(env):
    authorize(env)
    release, revision = state()
    existing = registry(env)
    if existing:
        require(revision and release["body"] == notes(revision, existing) and
                {"source.tar.gz", "runtime-001.tar", "runtime.tsv", "candidate.json", "SHA256SUMS",
                 "LICENSE", "LICENSE.md", "MPL-2.0", "NOTICES.md", "LICENSE.exceptions"} <= assets(release).keys(),
                "Unrecognized existing image. Inspect release and use a new patch revision.")
        print("Already released", TAG, revision, existing)
        return
    require(not revision or revision == env["GITHUB_SHA"], "Source already bound to another revision")
    require(digest(Path("candidate.tar")) == env["TESTED_SHA256"], "Artifact checksum mismatch")
    run("docker", "load", "--input", "candidate.tar")
    require(smoke(IMAGE) == env["TESTED_ID"], "Different image from build job")
    config = config_digest(Path("candidate.tar"))
    with tempfile.TemporaryDirectory() as tmp:
        stage(env["TESTED_ID"], Path(tmp), config)
        sources(env, Path(tmp), release, config)
    push(env, config)


if __name__ == "__main__":
    publish(os.environ)
