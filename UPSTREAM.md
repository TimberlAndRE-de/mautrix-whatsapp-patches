# Stable release review

The **Check stable WhatsApp releases** workflow runs Tuesdays at 06:17 UTC
and on manual dispatch from main. It has no publication, merge, tag creation
or deployment step. The reviewed merge to protected main authorizes the separate
[automatic release workflow](BUILD.md). Review licenses, source inventory and
the locked tag before merging. Tracking and PR builds cannot distribute images.

## Discovery

Run `python3 tracker.py` from the repository root for a read-only scan.
It pages through [official releases](https://github.com/mautrix/whatsapp/releases)
and selects the highest non-draft, non-prerelease v0.YYMM.N by numeric value.
No branch tips, dev builds, arbitrary tags or moving image aliases are used.
An equal commit is unchanged. Ancestors and lower calendar versions are ignored.
At the same calendar version, a stable release is eligible only when its
commit strictly descends from the locked `+dev.<short SHA>` build. For
example, v26.12+dev.aaaaaaaa can advance to v0.2612.0 under that condition.
A second stable commit for the same version cannot replace the first.
Divergent history and unknown metadata require review.
A failed request fails the scan. The tracker never falls back to another release.

The release tag is resolved to the peeled commit. Git merge-base verifies
the locked commit is its ancestor. The tracker reads the candidate go.mod
and version declaration as data, resolves the exact mautrix/go tag and builds
a proposed lock with both full IDs and patch revision 1. This revision is for
a new upstream version only. The checkout verifies both tags against their
expected IDs. A new toolchain, changed license, dependency drift, noncanonical
patch, unknown version scheme or failed smoke test needs manual investigation.
For the original development lock the exact commit remains the build input.

## Isolation and reporting

1. Discovery has read permission. Compatibility stages only a local lock
   commit in a fresh runner and invokes the same composite action as image
   verification. This includes fresh patch preparation, PostgreSQL, all
   Python and Go tests, Docker build, offline smoke, loopback registry pull
   and rollback rehearsal. Neither job has package or repository write access.
2. A separate main checkout handles reports with narrowly scoped repository
   writes. It never runs the downloaded candidate. It reconstructs the lock
   from discovery metadata and checks main has not advanced. Only a successful
   compatibility job can create a single-file draft PR. The branch is keyed
   by the full WhatsApp commit. A matching existing draft or closed proposal
   is left alone. A partial branch is reused only when its one change is the
   expected lock. A conflict requires human review.
3. Failures produce a bot issue with immutable IDs when available, dependency
   comparison, changed WhatsApp targets, patch paths, failing stage and run logs. Inspect the log for
   the particular hunk, test or network error. Open reports are updated by
   marker per candidate. Unresolved discovery failures share one marker.
   Closed reports are respected. Close a recovered issue manually. Runs are
   serialized. Check the Actions failure log directly when GitHub is down or
   token permissions prevent reporting.

The owner must permit Actions to create pull requests, enable issues and
allow this workflow to create automation branches. Protect main. Do not
supply a personal token. A PR created with GITHUB_TOKEN may require explicit
workflow approval. Inspect the originating run even when the draft has no
new checks. Review the permission model in [GitHub's trigger documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).

## Review and patch refresh

Inspect the release notes, commits since the baseline, go.mod/go.sum,
toolchain, image packages and notices. Re-audit deletion, group access,
history, ordinary timer scheduling, uploaded WhatsApp view-once media and
Matrix-native limited views. Review new migrations and rollback compatibility.
The bot does not change patches, checksums, license policy or existing tags.

For a conflict create a human feature branch from current main. In disposable
Git trees at the reported commits, port only the required changes and tests.
Use LF checkouts, stage added files and generate each patch with
`git diff --cached --full-index --no-ext-diff --no-color --default-prefix`
against the clean upstream commit. Review every hunk. Update the ordered
patch SHA-256 values and reviewed upstream pins in upstream.lock.json. For
a revision on an already published base increment pN and reserve a new tag.
Refresh notice hashes only after reviewing the actual terms. Run the full
[build checks](BUILD.md) and [rollback rehearsal](DEPLOY.md). Use a separate
reviewed PR. Never bypass a failed check, overwrite tags or promote automatically.
