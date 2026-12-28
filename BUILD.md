# Building candidate 26.12-dev.a9431b77-p1

Issue [#5](../../issues/5) prepares one linux/amd64 image. No tag or release
is created on a PR, a merge, a Git tag or an ordinary workflow run.

## Reproduce from a clean checkout

Use Python 3.11+, recent Git and Docker with BuildKit on an amd64 Linux engine.
Allow access to GitHub, the Go module proxy/checksum database, Docker Hub and
the Alpine repositories. Start with an unused work/candidate directory name.

```sh
python3 check_checkout.py work/fresh
python3 candidate.py build
python3 candidate.py smoke
python3 check_registry.py
```

The registry test runs a pinned, disposable Distribution container with the
registry and debug endpoints bound to daemon loopback only. It pushes to
that private instance, removes the temporary tag, pulls again and checks
the image ID and all runtime smoke assertions. No GHCR login is needed.

The supported build entry point is candidate.py. It runs the Python suite,
uses prepare.py to verify refs, ordered patch checksums, exact index application
and local module replacement, then creates a dedicated context. The Dockerfile
expects that context. It has no branch that builds stock upstream.
A failed attempt leaves the work directory for inspection. Use a fresh clone
for another attempt. The local image name alone is never evidence of success.

The Alpine stages follow the upstream package list and docker-run.sh with
/data, UID and GID 1337. Bash, tar, sed and grep support verification. The
existing goolm test recipe builds the actual runtime binary with Go 1.27.5.
There is no second compilation after the tests. See [ARCHIVE.md](ARCHIVE.md)
for test scope, the upstream vet exception and the retention/rollback gates.
The script checks module metadata, embedded version, defaults, config upgrade
and the expected refusal to start with an unconfigured homeserver. The
entrypoint test uses an ephemeral data volume and no network.

Base manifests are digest-pinned. Full installed package inventories must match
builder.lock and runtime.lock. An Alpine repository update can therefore block
rebuilding until the old packages are available or a reviewed lock update is
made. Keep mirrors for long-term builds. Go dependencies use upstream sums.
The source tar uses sorted names, fixed ownership, timestamps and gzip headers.
The build sets SOURCE_DATE_EPOCH from Git and trims paths. These checks ensure
repeatable inputs and behavior. Identical registry manifest bytes across
different Docker/BuildKit versions have not been established.

## Obtain the matching source

Every candidate carries a self-contained source archive in the same image,
including both patched trees, vendored Go dependencies for the executable,
notices, lock files, patch series and build/test scripts. The recipe directory
is the patch project snapshot for the build. OCI labels identify the Git
revision, WhatsApp and framework commits, upstream versions and patch revision.
The label revision is the patch repository commit.
Use a verified digest to retrieve a published candidate.

```sh
image=ghcr.io/timberlandre-de/mautrix-whatsapp-patches:26.12-dev.a9431b77-p1
cid=$(docker create "$image")
docker cp "$cid:/usr/share/mautrix-whatsapp/source.tar.gz" ./source.tar.gz
docker rm -v "$cid"
tar -tzf source.tar.gz
```

See [LICENSE.md](LICENSE.md) before distribution. The program version remains
v26.12+dev.a9431b77. The patch revision p1 belongs to the image tag.

## Manual GHCR gate

1. Review the licenses, source availability, release commit, change notices,
   pinned dependencies and tests. Confirm the repository license choice and
   the plan for giving participants access to the matching archive. Do not
   authorize publication until these checks pass. Record approval by setting
   the protected ghcr environment variable DISTRIBUTION_SHA to the full
   reviewed main commit after confirming the license grants and exclusive
   write access. Without the matching value the script stops before login.
   No deployment is involved.
2. This personal repository uses single-owner approval. Protect main and
   restrict the [ghcr environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
   to main. Set the repository owner as its only required reviewer, leave
   **Prevent self-review** unchecked and disable administrator bypass. Keep
   DISTRIBUTION_SHA scoped to ghcr. Restrict package write access to this
   workflow and protect workflow edits. Keep package visibility consistent
   with source availability. If required reviewers are unavailable, stop.
3. The owner manually dispatches Patched bridge on main with the exact lock
   tag and publish enabled. After verification, inspect the run, commit and
   image ID, then separately approve the pending ghcr deployment. The same
   owner's login and numeric account ID must match the dispatch and approval.
   A collaborator cannot dispatch or approve, regardless of permission level.
   A bypass without a recorded approval, rejection, ambiguous review history,
   stale main or retry fails closed. For a new attempt review the exact SHA
   again and start a fresh run. Clear DISTRIBUTION_SHA after the decision.
4. Only the dependent publish job has package write permission. It downloads
   the same-run artifact, checks the tested image ID, repeats offline smoke
   and checks the authenticated registry. Only explicit missing-manifest or
   missing-repository responses allow the single versioned push. The job
   pulls that tag back, compares IDs and repeats smoke. Record the digest.
   No latest tag, automatic GitHub Release, merge or deployment is implemented.

The workflow serializes publishers. A registry lookup followed by a push is
not an atomic create-only operation. Require exclusive package writers or an
enforced registry immutability rule before approval. An external writer could
otherwise race the lookup. If the post-push check fails, stop distribution,
investigate the digest and use a new reviewed patch revision. Never replace
an existing tag. Earlier build, source, permission or smoke failures stop
before the push. A rollback must use a previously verified digest and pass
the offline gate in ARCHIVE.md.
