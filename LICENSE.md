# Licensing and distribution review

Copyright (C) 2026 mautrix-whatsapp-patches contributors.

The original work in this repository is free software. You may redistribute
and/or modify it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the License,
or (at your option) any later version (SPDX AGPL-3.0-or-later). It is provided
without any warranty, including implied warranties of merchantability or
fitness for a particular purpose. See [LICENSE](LICENSE) for the full text.

Upstream files, modifications to MPL-covered files and third-party material
retain their respective terms. The grant above does not relicense them.

| Covered material | Terms and source |
| --- | --- |
| WhatsApp patch, tests and modified WhatsApp files | AGPL-3.0-or-later per the source headers. Keep the [exact AGPLv3 text](https://github.com/mautrix/whatsapp/blob/a9431b77bcd0c920e078443065581a9c0191d645/LICENSE) and notices. |
| Framework patch, tests and modified mautrix/go files | MPL-2.0 at file level. Keep the [exact MPL text](https://github.com/mautrix/go/blob/20ca3e3364a18c58b6d333e7f19c024f856c6641/LICENSE) and notices. |
| Independent original packaging and documentation | AGPL-3.0-or-later under the grant above. |
| Go dependencies and Alpine packages | Their own licenses and notices apply. The image label describes the patched programs only. |

The upstream [exceptions](https://github.com/mautrix/whatsapp/blob/a9431b77bcd0c920e078443065581a9c0191d645/LICENSE.exceptions)
name Beeper and Element for specific embedding and bundling uses, conditioned
on public availability of modifications under AGPLv3 or later. This project
does not rely on either exception.

Before authorizing publication follow [BUILD.md](BUILD.md) and these checks.

1. Review the modified files, dates, licenses and notices with the rights
   holders. Retain all original copyright and license statements. Confirm
   separate obligations for bundled dependencies, codecs and runtime packages,
   including corresponding Alpine package sources where required.
2. Keep the exact modified source and build scripts available with every copy.
   The image contains the archive and notice files described in BUILD.md.
   Preserve access at no extra charge. Provide recipients with clear directions
   to the source for that digest, including the MPL files and their terms.
3. For network operation, prominently offer all interacting users the matching
   Corresponding Source over a standard network method, free of charge.
   Use the public version-specific release link and display the
   offer in the user-facing service. Preserve a matching mirror if hosting changes. An internal artifact link alone is
   insufficient. Keep the source available for all relevant distribution
   periods. See AGPLv3 sections 5, 6 and 13 and MPL 2.0 sections 3.1-3.4.

Complete this review before merging to main. Under [#11](../../issues/11)
that merge authorizes automatic publication. Keep the public GitHub Release
and all assets accessible without credentials for every distributed version,
including superseded versions. Preserve independent backups for continuity.
The embedded archive includes vendored application code and Go runtime source.
Download runtime.tsv and extract **all** runtime-*.tar parts together for the
Alpine build inputs. Look up each package by origin and aports commit, then
use its APKBUILD, local patches and checksum-verified distfiles with Alpine
abuild. The dependencies directory includes the Cargo.lock crates for
rav1e and libdovi and go.sum module archives for yq-go. Review additional inputs fetched by build scripts and licensing of
new dependencies before accepting changes. Stop if anything is missing.
Automation checks inventory and delivery. Legal and participant review remain
the responsibility of the distributor and operator.
