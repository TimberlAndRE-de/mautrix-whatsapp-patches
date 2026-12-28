# Building candidate 26.12-dev.a9431b77-p1

Issue [#5](../../issues/5) prepares one linux/amd64 image. Under [#11](../../issues/11)
a reviewed merge to protected main authorizes publication of a new locked
version. PRs, upstream discovery and Git tag pushes cannot publish.

## Reproduce from a clean checkout

Use Python 3.11+, recent Git and Docker with BuildKit on an amd64 Linux engine.
Allow access to GitHub, the Go module proxy/checksum database, Docker Hub and
the Alpine repositories. Start with an unused work/candidate directory name.

```sh
python3 check_checkout.py work/fresh
python3 candidate.py build
python3 candidate.py smoke
python3 check_registry.py
python3 rehearse.py
python3 source_offer.py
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

For local review, source_offer.py extracts the archive and SHA256SUMS into a
new work/source directory. Keep a digest-to-source-URL record for each
published image. Retain all historical URLs and the license texts even after
rollback. See [LICENSE.md](LICENSE.md) before distribution. The initial binary reports
v26.12+dev.a9431b77. Stable candidates use the checked tag and version from
their lock. Patch revisions belong to the image tag.

## One-time setup before merging

* Require reviewed PRs and successful verification on main. Block direct and
  force pushes, deletion and bypass. Review workflow changes as trusted code.
  Protect version tags against modification and deletion. Allow release tag
  creation by this workflow. Enable [release immutability](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/establish-provenance-and-integrity/prevent-release-changes)
  before the first publication. Keep the repository public.
* Keep the ghcr environment restricted to the main **branch** only. Remove
  required reviewers, wait timers, prior approval rules and obsolete variables
  DISTRIBUTION_SHA and SOURCE_BASE_URL. No PAT, Pages, per-version edits or
  dispatch. Allow the built-in Actions token contents and packages write
  only in the publisher. Grant this repository Actions write access to its
  linked GHCR package. Restrict package writers and release/tag creators to
  the trusted workflow. Audit inherited rights, other workflows and tokens.
  Confirm package visibility separately. New packages may start private.
* A registry existence check and push are separate operations. Exclusive
  writers are essential even with serialized jobs. Never enable other
  publication paths. Verify source, notices and dependency rights under
  [LICENSE.md](LICENSE.md) in review. Deployment is always separate.

## Publication and recovery

All PRs run verification plus a disposable source rehearsal. Main builds run
the same patch, database, test, build, smoke, local registry and rollback
gates. The protected job receives the exact same-run artifact by ID and
checks the tar SHA-256, image ID, labels, config and embedded source.
It checks current main before writes. An already authorized remote operation
can finish after main advances. Only the publisher is serialized. Re-run
the current main checks if a pending job was superseded.

The publisher creates a draft targeted at the exact commit. It adds missing
assets without replacement, verifies GitHub asset digests, publishes without
marking latest and verifies the immutable release and tag. It compares all
public downloads byte for byte without credentials before the final GHCR
absence check and single-platform push. Pull-back verifies the config ID and
smoke tests. No latest image, automatic upgrade or production access.

Use the OCI documentation label or the version-specific page, for example
[26.12-dev.a9431b77-p1](https://github.com/TimberlAndRE-de/mautrix-whatsapp-patches/releases/tag/26.12-dev.a9431b77-p1)
once released. Download every asset and run `sha256sum -c SHA256SUMS`.
Match candidate.json to the registry config digest and revision. Share the direct
source link there and the release page with participants. GitHub's automatic
repository zip omits the prepared trees. Preserve the release and assets.

The source rehearsal needs additional disk space and HTTPS access to
raw.githubusercontent.com, distfiles.alpinelinux.org, static.crates.io and
proxy.golang.org. runtime.tsv maps
installed packages to Alpine origins, licenses and aports commits. The
collector reads recipes as data, checks SHA-512 entries and locks the ordered
file inventory including recipes, hooks, Rust crates and Go modules in runtime-source.sha256. Review
changes to the APKBUILD format, sources, auxiliary files and license terms
before updating this fingerprint. A mismatch reports the computed hash.

* On interruption, rerun failed jobs while the original artifact is available
  (two days). Matching draft uploads resume. A published source-only release
  can proceed only with identical assets, commit and tested image. A missing
  public asset or checksum error always blocks a push. Inspect release
  immutability and public visibility if verification fails.
* An existing image with matching release metadata is skipped without writes,
  even on later main commits. If the push result was uncertain, independently
  pull by digest and run the smoke test at the released revision before use.
  Treat any conflict, orphan tag, incomplete upload or unverifiable state as
  blocked. Preserve evidence and historical assets. Never retag or replace.
* For changed binaries or an unrecoverable version, review a PR increasing
  patch_revision and the matching proposed_image_tag suffix in upstream.lock.json
  (for example p1 to p2). Leave released versions intact. See [DEPLOY.md](DEPLOY.md)
  for independent promotion, participant notice and rollback.
