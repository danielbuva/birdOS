# Alpha source inventory

**Analysis / needs-owner-review.** This inventory does not grant release or
redistribution approval. It is the review input for cloud board task 42.

```sh
python3 -B tools/system/release-license-inventory.py > locked-source-review.json
python3 -B tools/system/release-license-inventory.py \
    --review reviewed-locks.json \
    --legal-info /path/to/exact-build/legal-info/manifest.csv \
    --legal-info /path/to/exact-build/extension-legal-info/manifest.csv \
    --check-reviewed > alpha-source-review.json
```

The command starts with the same lock reader as the configurator and adds the
explicit ports lock. Each reviewed record is keyed by the exact emitted file
ID and must supply `sha256`, `license`, `restriction`, `patches` (in applied
order; empty only if reviewed and none), and `evidence` (specific source
notice or recipe paths). Unknown and stale inputs cannot pass full review
coverage. Buildroot declarations stay separate from the exact locked
archives until matched; a package name or license label is not a provenance
join. Review the JSON before sharing it.

**Host, no compiler:** the coverage test matched **171 explicit locked
archives/inputs** (158 common, boot, provider, reader, ABI and core inputs
plus 13 port inputs), rejected unknown and stale review records and imported
a synthetic legal-info manifest without exposing its local source path.

**DraStic notice:** DraStic emulator by **Exophase**. Redistribution
permission is **unconfirmed**; credit is not permission. Keep this row
separate from source-built software and record the exact owner's
disposition against the candidate, as described in [ALPHA.md](ALPHA.md).

**Open:** tie the selected alpha artifacts to their resolved base,
compatibility and port legal-info and archive inventories, record the exact
ordered patch sets/recipe options, and review embedded prebuilt payloads,
non-commercial cores, firmware, fonts and data separately. Supply the
corresponding source, build scripts/configuration and notices required by
each reviewed component; a Buildroot source tree or a metadata-only list
does not cover separately staged files. See
[DISTRIBUTION_READINESS.md](DISTRIBUTION_READINESS.md) for owner decisions.

## Verified host: legacy port source archives

Include the checked-in recipe-level rows with
`--review tools/system/port-source-review.json`. All 13 archives retrieved
from the Buildroot mirror match `ports.sha256` and the Buildroot package hashes
from the locked Buildroot 2025.02.20 archive. All 17 named notice files in them
match Buildroot's notice hashes. The review lists the eight package patches
in the pinned Buildroot tree in apply order. birdOS does not add patches to
these 13 package directories or set a global patch directory in the base
recipe. This was source inspection (no compiler), not a build or a ruling on
what may be distributed. “None recorded” means no separate noncommercial or
redistribution exception was identified for these rows; still carry the
license terms and notices, including Theora's separate `LICENSE`.

For the actual candidate, match the rows to its port legal-info, exact
preparation and staging settings, and published files. Include the pinned
archives and notices, listed Buildroot patches, birdOS build scripts and
configuration. For `libgomp.so.1`, include the matching GCC sources, COPYING3
and COPYING.RUNTIME and the GCC/runtime build inputs; it is built separately
and isn't one of the 13 port locks. The alias libraries reused from the base
need their own base inventory and corresponding source. The remaining
source inputs and candidate-specific evidence are still open.

## Verified host: firmware and wireless regulations

Add `--review tools/system/firmware-source-review.json`; repeat `--review` for
disjoint sets. The three Realtek inputs, their notice, and the wireless-regdb
archive match `boot.sources`. Linux-firmware's pinned `WHENCE` lists
`rtl8821cs_config.bin` as a link to `rtl8761b_config.bin`; birdOS copies those
same bytes under the requested name, not a patched firmware binary. Preserve
the Realtek copyright and disclaimer in materials accompanying the download;
record the binary-only and unmodified-redistribution conditions. For
wireless-regdb retain the pinned source archive with `db.txt`, generation
scripts and ISC notice, alongside the shipped database and upstream
signature that the recipe copies. Do not regenerate that upstream signature.

These are source and recipe checks only. Verify candidate bytes and notices
under `usr/lib/kernel-overlays/base/lib/firmware/` and the external notice
materials before relying on the inventory.

## Verified host: media and Bluetooth audio

Add `--review tools/system/media-source-review.json`. The nine archive bytes
match `sources`. The records identify the exact accompanying notices and
trace the 64-bit recipe. MPV's pinned Meson option defaults to GPL-2.0-or-later
and birdOS does not turn it off; the local patch also applied with zero fuzz
in a dry run. Keep its full source, patch, copied adapter headers and Lua
include rewrite. Keep LuaJIT, libplacebo and the inputs to its generated
OpenGL loader; the same recipe unpacks Vulkan headers but disables Vulkan.
Do not infer that all archives in a source offer produce installed files.

For the Bluetooth plugins, preserve the PipeWire source and build settings
alongside these inputs. The aptX plugin directly compiles `freeaptx.c`, so
include that exact source as well as its notice. Preserve libldac's separate
product-certification `NOTICE` rather than treating its Apache-2.0 license
as a certification decision. The FDK AAC notice calls for the complete
license text with binaries and complete source plus any changes available to
recipients at no charge; it does not grant patent rights. Flag both for the
owner's specific decision against the candidate. A free OS is not itself
that decision.

The recipe copies notices to the builder's `licenses/` directory. Verify the
download's accompanying notice materials and the actual candidate outputs
before counting those files as distributed. No binary build, installation,
or permission determination was part of this review.

## Verified host: RetroArch frontend and selected asset inputs

Add `--review tools/system/frontend-source-review.json`. The five archive
digests match the lock. The pinned RetroArch source accepted the exact
12 ROCKNIX patches (with the recipe's DRM substitution) and 12 birdOS
patches in order in a disposable source tree. Include the added and generated
headers and the recipe when offering corresponding source for the frontend,
media adapter and filters. This does not review all of the multi-purpose
ROCKNIX archive or the separately built cores. The MIT `.info` database's
license is not a license for the core binaries it describes.

Keep the SDL mapping Zlib notice and upstream joypad MIT notice in the
release materials; the merged ROCKNIX mappings need separate provenance.
The selected overlay files come from a CC-BY-4.0 archive, but the staging
rule copies only `borders/` and `effects/`, not the top-level `COPYING`.
Capture the selected works' author credits and license in accompanying
materials, and keep the separate font/icon/sound assets open until identified.
Source and patch application passed; no target binary or candidate bundle was built.

## Verified host: six Libretro cores

Add `--review tools/system/core-source-review.json`. Six exact source digests
and the listed notices were checked. The corresponding AArch64 source edits
applied, and the Gambatte, PCE Fast and Genesis Plus GX option generators and
table checks ran with host G++. No target core was compiled or installed.
Keep the option generator, applied patches and build flags with these sources.
Include the file-specific dependency notices, not just the top-level license.

Genesis Plus GX's terms prohibit sale and commercial use and call for the
complete source used by modified binaries, subject to the notice's system
component exception. Record that separately from other Sega cores. Handy's
Wilkins engine has permissive terms; this review leaves the wrapper scope
open rather than assigning the engine notice to the entire binary. Do not
use the `.info` license field to close either review.

## Verified host: the two arcade pack cores

The same `--review tools/system/core-source-review.json` covers FBNeo and
MAME 2003-Plus. Both exact archives and the pinned ROCKNIX recipe archive
matched their locks. Neither ROCKNIX package directory supplies patches
for these cores. The local FBNeo recipe drops `-static-libstdc++`;
carry that source edit, the build flags and the full upstream notice
with its component terms. FBNeo's notice also bars donations to support
projects using the code and calls for making changes public. Review that
condition separately from the policy that birdOS is free and never sold.

MAME 2003-Plus declares the classic MAME 0.78 non-commercial terms, not
the license of current MAME. Preserve the exact notice and full derivative
source, including file-specific exceptions; check the selected defaults
and derivative-work terms before publication. No ROMs, target binaries,
or release were built or distributed in this source review.
