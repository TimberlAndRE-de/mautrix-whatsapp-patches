"""Report only trusted discovery metadata and the isolated job's outcome."""
import base64
import json
import os
import re
import subprocess

from candidate import LOCK, REPO, ROOT, require
from tracker import proposal


def api(path, method="GET", **data):
    args = ["gh", "api", "repos/" + REPO + "/" + path]
    if method == "LIST":
        result = subprocess.check_output(args + ["--paginate", "--slurp"], text=True)
        return [row for page in json.loads(result) for row in page]
    if method != "GET":
        args += ["--method", method, "--input", "-"]
    return json.loads(subprocess.check_output(args, text=True,
                      input=json.dumps(data) if data else None))


def existing(items, marker):
    return next((item for item in items if item["user"]["login"] == "github-actions[bot]"
                 and (item["body"] or "").startswith(marker)), None)


def issue(key, title, details):
    marker = f"<!-- upstream:{key} -->"
    prior = existing(api("issues?state=all&per_page=100", "LIST"), marker)
    body = marker + "\n" + details
    if not prior:
        api("issues", "POST", title=title, body=body)
    elif prior["state"] == "open":
        api(f"issues/{prior['number']}", "PATCH", title=title, body=body)


def propose(info, main, details):
    lock = proposal(info)
    branch = "automation/upstream-" + info["commit"]
    marker = f"<!-- candidate:{info['commit']} -->"
    prior = existing(api("pulls?state=all&per_page=100", "LIST"), marker)
    if prior:
        print("Already proposed", prior["number"])
        return
    path = "upstream.lock.json"
    content = json.dumps(lock, indent=2) + "\n"
    refs = api("git/matching-refs/heads/" + branch)
    ref = "refs/heads/" + branch
    exact = next((row for row in refs if row["ref"] == ref), None)
    if exact:
        # Recover an interrupted PR creation without changing someone else's work.
        compare = api(f"compare/{main}...{branch}")
        require(compare["status"] == "ahead" and compare["ahead_by"] == 1 and
                [f["filename"] for f in compare["files"]] == [path], "Branch conflict")
        require(base64.b64decode(api(f"contents/{path}?ref={branch}")["content"])
                == content.encode(), "Unexpected existing lock")
    else:
        base_tree = api("git/commits/" + main)["tree"]["sha"]
        tree = api("git/trees", "POST", base_tree=base_tree,
                   tree=[dict(path=path, mode="100644", type="blob", content=content)])
        commit = api("git/commits", "POST", message="Review WhatsApp " + info["tag"],
                     tree=tree["sha"], parents=[main])
        api("git/refs", "POST", ref=ref, sha=commit["sha"])
    api("pulls", "POST", head=branch, base="main", draft=True,
        title="Review WhatsApp " + info["tag"], body=marker + "\n" + details +
        "\nCompatibility passed. Review lock, source, notices and behavior before merging. "
        "No publishing or deployment. See UPSTREAM.md.")


def report(env):
    require(env["GITHUB_EVENT_NAME"] in ("schedule", "workflow_dispatch") and
            env["GITHUB_REF"] == "refs/heads/main" and
            env["GITHUB_REPOSITORY"].lower() == REPO.lower(), "Untrusted event")
    main = env["GITHUB_SHA"]
    require(api("commits/main")["sha"] == main, "Main advanced. Start a fresh scan.")
    info = json.loads(env.get("CANDIDATE") or "{}")
    status = env["STATUS"] or "discovery-error"
    if status in ("older", "unchanged", "no-stable-release"):
        return
    paths = sorted({line[6:] for patch in (ROOT / "patches").glob("*.patch")
                    for line in patch.read_text().splitlines() if line.startswith("+++ b/")})
    run = f"https://github.com/{REPO}/actions/runs/{int(env['GITHUB_RUN_ID'])}"
    old = LOCK["mautrix_go"]
    details = (f"Baseline {LOCK['whatsapp']['commit']} on {main}\n\n"
               f"Candidate `{info.get('tag', 'unknown')}` {info.get('commit', 'unresolved')}\n\n"
               f"mautrix/go {old['version']} ({old['commit']}) to "
               f"{info.get('go_version', 'unknown')} ({info.get('go_commit', 'unresolved')})\n\n"
               "Patch targets under wa and mx (see logs for failing hunks):\n" +
               "\n".join("- `" + path + "`" for path in paths) + f"\n\n[Check logs]({run})")
    if "changed" in info:
        changed = sorted(set(paths).intersection(info["changed"]))
        details += ("\n\nChanged WhatsApp patch targets: " + (", ".join(changed) or "none") +
                    f"\n\n[Upstream changes including go.mod and go.sum](https://github.com/mautrix/whatsapp/compare/"
                    f"{LOCK['whatsapp']['commit']}...{info['commit']})")
    if status == "new" and env["RESULT"] == "success":
        return propose(info, main, details)
    category = status if status != "new" else env.get("STAGE", "")
    if category not in ("discovery-error", "metadata-error", "patch", "database",
                        "test-build-smoke", "registry", "rollback"):
        category = "infrastructure"
    key = info.get("commit", "discovery")
    require(re.fullmatch(r"[a-f0-9]{40}|discovery", key), "Unexpected candidate key")
    issue(key, f"Upstream {category}: " + info.get("tag", "release discovery"),
          f"Failure category: {category}. Investigate before retrying.\n\n" + details)


if __name__ == "__main__":
    report(os.environ)
