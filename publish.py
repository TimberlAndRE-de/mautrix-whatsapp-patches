"""Manual GHCR publication from the protected job. No build or tag fallback."""
import base64
import json
import os
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from source_offer import verify_offer
from candidate import IMAGE, PACKAGE, REPO, TAG, output, require, run, smoke


def api(path):
    return json.loads(output("gh", "api", f"repos/{REPO}/{path}"))


def authorize(env):
    owner = REPO.split("/", 1)[0].lower()
    require(env["GITHUB_ACTOR"].lower() == owner, "Only the repository owner may dispatch")
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and
            env["GITHUB_REF"] == "refs/heads/main" and
            env["GITHUB_REPOSITORY"].lower() == REPO.lower() and
            env["DISTRIBUTION_SHA"] == env["GITHUB_SHA"] and
            env["GITHUB_RUN_ATTEMPT"] == "1" and env["RELEASE_TAG"] == TAG,
            "Manual first attempt on main with the locked tag required")
    require(output("git", "rev-parse", "HEAD") == env["GITHUB_SHA"] ==
            api("commits/main")["sha"], "Stale or unexpected revision")
    reviews = api(f"actions/runs/{env['GITHUB_RUN_ID']}/approvals")
    approvals = [review for review in reviews
                 if any(e["name"] == "ghcr" for e in review["environments"])]
    require(len(approvals) == 1 and approvals[0]["state"] == "approved" and
            approvals[0]["user"]["login"].lower() == owner and
            str(approvals[0]["user"]["id"]) == env["GITHUB_ACTOR_ID"],
            "Explicit ghcr environment approval by the dispatching owner required")


def check_unused(actor, token):
    auth = base64.b64encode(f"{actor}:{token}".encode()).decode()
    request = Request(f"https://ghcr.io/token?service=ghcr.io&scope=repository:{PACKAGE}:pull,push",
                      headers={"Authorization": "Basic " + auth})
    with urlopen(request, timeout=30) as response:
        bearer = json.load(response)["token"]
    request = Request(f"https://ghcr.io/v2/{PACKAGE}/manifests/{TAG}", headers={
        "Authorization": "Bearer " + bearer,
        "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
                  "application/vnd.docker.distribution.manifest.v2+json, "
                  "application/vnd.docker.distribution.manifest.list.v2+json",
    })
    try:
        with urlopen(request, timeout=30):
            raise RuntimeError("Refusing to overwrite an existing GHCR tag")
    except HTTPError as exc:
        if exc.code != 404:
            raise
        errors = json.load(exc)["errors"]
        require(len(errors) == 1 and errors[0]["code"] in ("MANIFEST_UNKNOWN", "NAME_UNKNOWN"),
                "Ambiguous registry response")


def publish(env):
    authorize(env)
    run("docker", "load", "--input", "candidate.tar")
    require(smoke(IMAGE) == env["TESTED_ID"], "Different image from build job")
    verify_offer(env["TESTED_ID"], env["SOURCE_BASE_URL"])
    actor, token = env["GITHUB_ACTOR"], env["GH_TOKEN"]
    subprocess.run(["docker", "login", "ghcr.io", "-u", actor, "--password-stdin"],
                   input=token, text=True, check=True)
    try:
        check_unused(actor, token)
        run("docker", "push", IMAGE)
        run("docker", "pull", "--platform=linux/amd64", IMAGE)
        require(smoke(IMAGE) == env["TESTED_ID"], "Pulled image differs")
        print(output("docker", "image", "inspect", IMAGE, "--format", "{{json .RepoDigests}}"))
    finally:
        run("docker", "logout", "ghcr.io")


if __name__ == "__main__":
    publish(os.environ)
