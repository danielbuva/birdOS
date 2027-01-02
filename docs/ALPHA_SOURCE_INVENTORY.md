# Alpha source inventory

**History.** The current page is [ALPHA_SOURCE_OFFER](ALPHA_SOURCE_OFFER.md).

**Since December 24** the bundle command and the current gaps are in
[ALPHA_SOURCE_OFFER](ALPHA_SOURCE_OFFER.md). All explicit locks, now 173,
including `assets.tgz`, have a review record. The counts below are the history
of that review.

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

**DraStic is no longer a build input (2026-12-25):** no build carries it, and
what this page records about its archive is history.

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
the private note ALPHA-release.md for owner decisions.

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

Add `--review tools/system/frontend-source-review.json`. The original five archive
digests match the lock. The pinned RetroArch source accepted the exact
12 ROCKNIX patches (with the recipe's DRM substitution) and 12 birdOS
patches in order in a disposable source tree. Include the added and generated
headers and the recipe when offering corresponding source for the frontend,
media adapter and filters. This does not review all of the multi-purpose
ROCKNIX archive or the separately built cores. The MIT `.info` database's
license is not a license for the core binaries it describes.

The same review file records the additional libdeflate archive. The apps recipe builds the static
encoder and decoder and copies the MIT notice to `licenses/libdeflate`. Include the pinned source and its
notice with the materials for programs linked with it.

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

## Verified host: PSP source

Add `--review tools/system/psp-source-review.json`. PPSSPP's release
archive holds all its submodules, and SDL3 and SDL3_ttf are two archives of
their own. All three matched their digests, and birdOS's two PPSSPP patches
and the SDL3 patch applied to the exact upstream trees. Preserve
the local headers, path normalization, build settings and
complete source for the selected binary. The recipe uses system FFmpeg
and libpng; corresponding source for those libraries is a separate join.
The OpenXR SDK header input is not evidence of a shipped XR runtime.

The debugger archive contains a generated web asset and third-party
notice but not the verified corresponding debugger source. Match that
source and notice to the actual candidate assets before marking it
reviewed. The aemu_postoffice archive includes GPL-3.0 text; its client
is compiled directly into PPSSPP, so retain the exact code and confirm
license scope/combined-source terms. RapidJSON includes third-party
terms, including the JSON license for bin/jsonchecker; the PPSSPP
route's header use is not evidence that the tool ships. FreeType's
notice gives two license choices and file-specific exceptions; record
the actual choice. Keep the distinct bundled dependencies in libchdr,
rather than assuming they match the other locked zstd archive.

The separately copied cheat database, font files, ROCKNIX H700 asset
files and generated debugger source require their own exact candidate
inventory and terms. This is source preparation evidence only, not a
PPSSPP build, legal decision, or release.

## Verified host: additional base, port and reader source evidence

Add `--review tools/system/alpha-additional-source-review.json`. Five
base archives, four port archives, and 18 KOReader inputs matched
their exact locks. Buildroot, seven musl source patches, and the TF-A
H700 patch replayed at zero fuzz. The TF-A recipe is a standalone
experiment, not proof of the installed loader. Buildroot's actual
package and compiler legal-info remain separate.

The pinned PortMaster bootstrap was compared against the exact GUI
source: the selected scripts and Python modules matched after its
expected version/channel substitutions, as did all 26 included license
files. Box86 and Box64's source notices do not license the bundled x86
and x64 libraries or bash binaries; that exact source provenance and
the PortMaster native files remain unresolved.

The combined KOReader app/base patch applied at zero fuzz. Eleven
third-party patches applied using the upstream normal patch mode,
including libpng at fuzz 1. The Zstd patch is conditional and was not
applied. Preserve all original Lua files that are compiled to bytecode,
the source and installed notice correspondence, and the exact selected
build rules. CREngine's README specifies GPLv2 for its non-thirdparty
source; verify the combined terms with the AGPL reader rather than
assuming the frontend notice covers the engine. The reader's separately
staged fonts and prebuilt data require candidate-specific evidence.

These 27 records (and 18 PSP records) increase source evidence to 85
of 171 explicit lock entries. They do not certify release readiness,
identify the actual binary closure or authorize redistribution.

## The systems added one at a time (for the build after 22)

A card carries one only when its owner chose it, but a download that offers it distributes it. Terms as
recorded in [core-next-source-review.json](../tools/system/core-next-source-review.json):

| Core | System | Terms that need a decision |
| --- | --- | --- |
| `np2kai` | PC-98 | MIT, with fmgen and old MAME sound code under **non-commercial** terms. No NEC ROM |
| `opera` | 3DO | **Non-commercial** use only (FreeDO's modified LGPL). No 3DO BIOS |
| `vice_xvic`, `vice_xplus4`, `vice_x128`, `vice_xpet` | VIC-20, Plus/4, C128, PET | GPL-2.0, with **Commodore's ROMs built in**; no grant for them found. The same as the Commodore 64 core |
| `hypseushw` | Laserdisc | GPL-3.0, with SDL3, FreeType, FFmpeg (LGPL) and Vorbis inside. Built without the recorded arcade sounds, which the published source also drops; games\' files are the owner\'s |
| `applewin` | Apple II | GPL-2.0-or-later. Built without Apple's or any clone maker's firmware, which the published source also drops; the owner adds the ROM files to `bios/apple2` |
| `quasi88` | PC-88 | BSD-3-Clause, with a substitute ROM, no NEC ROM |
| `x1` | Sharp X1 | BSD-3-Clause, no Sharp ROM |
| `nano_j2me` | Java phone games | MIT, with MIT, Apache-2.0 and OFL 1.1 parts |
| `cannonball` | Out Run | **Non-commercial**, changed versions with full source. No Sega ROM |
| `ecwolf` | Wolfenstein 3D | GPL-2.0-or-later with BSD parts. No game data |
| `onscripter` | visual novels | GPL-2.0-or-later, its libraries from the port's own archive |

## Conditional source: deep sleep (owner decision pending)

**Host verified, analysis / needs-owner-review; not a selected release input.**
The optional SRAM suspend stub is [h700-suspend-stub](https://github.com/MagnominusGit/h700-suspend-stub)
commit `712653d11230b2450061ddb8e25f31e072da7a48`. On Linux, `git archive
--format=tar --prefix=h700-suspend-stub-$COMMIT/ $COMMIT | gzip -n` reproduced
`3698da9aad40c26c10f6aa31f8366158914e0a351d31f1084c6b8032147f4616`,
exactly the conditional recipe's SHA-256. Its README names kailashrs and
GPL-2.0-or-later; `COPYING` SHA-256 is
`8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643`.

Only if deep sleep ships, include the source archive, notice, the stub's own
`dram-resume.patch` applied to a copy of U-Boot's DRAM driver, the matching
U-Boot/TF-A source and local patch/config inputs from
`kernel/uboot-fast/sleep/build.sh` (including `stub-wake-tick.patch`,
`tfa-system-suspend.patch` and the pinned GCC assembly patch). Preserve the
separate TF-A patch notice and applicable kernel sleep patch/overlay source
if selected. This is not a decision to ship deep sleep, nor proof of the
compiled stub or device wake path. No boot code changed or built.

## Verified host: five more handheld and console cores

Add `--review tools/system/core-next-source-review.json`. All five locked
archives and the ROCKNIX patch archive matched their SHA-256 pins on Linux.
The exact mGBA local patches, Stella's ROCKNIX and local patches, Nestopia's
option generator (host GCC 14.2.0) and state patch, and both ABI-specific
PCSX-ReARMed patch/substitution paths succeeded against the pinned sources.
The Snes9x recipe has no common or ABI patches at this pin. The source
inventory must include notices and all recipe changes, not just upstream
archives. No target core was built or run in this review.

Snes9x's top-level terms are non-commercial and require copyright/notice
retention; its JMA exception and separately licensed NTSC/xBRZ filters must
also be reviewed before use in a distributed combination. mGBA uses MPL 2.0;
retain the covered source and file-level notices. PCSX-ReARMed bundles
libchdr, lightrec/lightning and compression implementations with separate
terms. Nestopia includes LGPL nes_ntsc. Stella separately includes a font
and library notices. Candidate-specific linked/staged component matching
still needs the exact build. This does not decide redistribution.

The mGBA pin changed in `6d24bc2` while the review ran. The current
`0756cfb071bf1031b60777cfa02efa360a015c32` archive separately matched
`c4364e8f998c265d6af75362185ffb55cd2903aa2b951d86e2bee8b0d21034f8`;
both current patches applied at zero fuzz. The row references the new CMake
recipe, not the superseded Makefile.libretro path.


## Verified host: PicoDrive, fMSX and three more small-system cores

The nine exact archives (PicoDrive and its four pinned submodules, fMSX,
FreeIntv, Gearcoleco and Gearsystem) and the pinned ROCKNIX patch archive
matched their digests. The package directories have no common or ABI patches
at these pins; the local recipe still supplies PicoDrive's build option and
fMSX's MSX adapter/Makefile. No target core was built or run in this review.
PicoDrive's notice forbids commercial redistribution and requires complete
source for modified redistributions, including used components, subject to
its stated system-component exception. Record its exact linked dependency
set and retain the emu2413, libchdr, dr_libs, libpicofe and compression notices.
The libpicofe license choice for the combined image is still unresolved.
fMSX's notice restricts commercial use, requires author credit and requests
contact before porting or modifying it; do not infer permission for the
birdOS adaptation. Record separate NukeYKT source terms and owner disposition.
FreeIntv is GPL-2.0-or-later and Gearcoleco/Gearsystem GPL-3.0-or-later; match
compiled/staged files before distributing. Include the nine rows in
`core-next-source-review.json`; 99/171 locked inputs have source evidence,
not release clearance.

## Verified host: TIC-80 and its thirteen locked vendor archives

All fourteen SHA-256 digests (8,805,758 source bytes in total; see
the per-lock inventory) and the ROCKNIX patch archive were
verified before inspecting the source files. The pinned `tic80-lr`
package directory contains its recipe only, with no common or ABI patch.
The CMake recipe statically assembles the core and enables Lua, Fennel,
Wren and zlib. The source graph distinguishes the core's statically
linked blip-buf, libpng, GIFLIB and language dependencies from
studio dependencies, Windows-only dlfcn and the unselected Moon/LPeg
path. Acquisition alone is not evidence that a library is shipped.

blip-buf is LGPL-2.1-or-later (the source header and full LGPL 2.1
notice agree); the static library and eventual combined core require
a corresponding-source and relinking review. Bundled Fennel has an MIT
SPDX notice in the generated Lua file, but the exact originating source
and complete notice still need matching. MoonScript's notice covers
five named MIT-family components separately. The lock rows retain
all these notices, even for dependencies apparently not selected in
the current build; verify the linked/staged scope on the canonical
multilib candidate before deciding the necessary distribution contents.
No target core was built or run. This adds fourteen records to
`core-next-source-review.json`, for 113 of 171 locked inputs with
recorded source evidence, not release clearance.

## Verified host: Linux and U-Boot source notices

Add `--review tools/system/kernel-source-review.json`. The exact Linux
7.0.11, U-Boot v2026.01 and ROCKNIX pinned archives matched their locked
SHA-256 values. Linux COPYING names GPL-2.0 with the syscall note; the
kernel's individual files and the firmware staged into it can have
additional notices. The ordered 23 selected vendor patch names and
their original-byte digests are recorded with the local patches,
transforms, both device trees, config generation and the conditional
panel-rate changes. The source evidence is not a complete compiled
kernel or a release artifact.

U-Boot COPYING names GPL version 2, with the applicable later-version
options and standalone jump-table exception described per file. The
offline recipe's selected local patches, layout and config transforms,
and generated FIT timestamp step are recorded. This does not identify
the loader installed on any unit, authorize its alteration, or grant
permission to ship the separately selected suspend stub. For both
sources, use the exact distributed candidate configuration, source and
per-file notices, with the applied changes in order, including the
firmware and generated output provenance. The review raises the coverage
count to 115/171 explicit locked inputs; the remaining entries and
candidate linkage are open.


## Verified host: additional thirteen reader libraries

Add `--review tools/system/reader-next-source-review.json`. All thirteen
locked archives, the exact KOReader base archive, and the nested Lua-Spore
source (inside the locked rock) matched their SHA-256 identities. Five build
overlays were copied and thirteen selected third-party patches replayed in
upstream normal patch mode; two patches had line offsets but none used
fuzz. The LuaJIT Android/Debug changes and the generated libk2pdfopt export
include were recorded, not replayed. No target code was built or run.

libk2pdfopt has AGPL-3.0-or-later source headers, but its top-level gpl.txt
is GPLv3 and modified Tesseract code includes Apache-2.0 terms. Identify
the exact combined source and complete notice correspondence before
distribution. lua-htmlparser's LGPL 3.0 exception is explicitly for iOS,
not Linux. The pinned Lua-RapidJSON source includes JSON-checker test data
with the good-not-evil restriction; distinguish the runtime from what is
offered in a complete source bundle. Minizip's KOReader overlay selects its
AES library and headers; retain the separate AES code notices. Preserve
the original Lua source, bytecode generation recipe, and the exact linked
closure (including the separately built TLS dependencies).

Source evidence now covers 128 of 171 explicit lock inputs as of this
review; the actual linked and staged reader candidate is still unverified.
This does not authorize redistribution or release.

## Verified host: six more small-system source archives

The locked A5200, Beetle VB, Beetle WonderSwan, Cap32, Fuse and GW
archives total 9,871,476 bytes; their digests, pinned ROCKNIX recipe
entries and the local Fuse state patch were checked. The six upstream
packages have no common/ABI patch files at this pin; the Fuse patch
dry-run succeeded with zero fuzz. This records source provenance,
not a core or device build.

Keep the embedded assets distinct from the source notices. A5200's
replacement ROM notice is permissive, but correspondence to the
specific Altirra assembly revision still needs confirmation. Beetle VB
contains SoftFloat Release 2b and LGPL Blip_Buffer, and WonderSwan
contains LGPL Blip and V30MZ attribution. Cap32 embeds CPC BASIC,
AMSDOS, CPC+ ROM and a CP/M snapshot; the program's GPL does not
establish asset rights. Fuse has multiple embedded ROMs/snapshots,
mixed GPL/Blip notices and limited Amstrad terms; GW includes separately
derived game wrappers and test media (source-offer scope open).
Retain the exact linked/staged inventory and the source/asset notices
when reviewing the corresponding package. Six records now raise
coverage to 134/171; no permission or release decision follows.


## Verified host: nine further reader dependencies

Add `--review tools/system/reader-system-source-review.json`. Nine exact
locked archives and KOReader base archive matched their SHA-256 identities.
Reader-source rehearsal copied three build overlays, replayed eight Linux
patches using the upstream normal patch mode, and replicated the selected
recipe's source-file actions (CZMQ platform header removal; Turbo CA data
removal and stripping its three Lua scripts' executable bits). LibreSSL
had a patch offset; GLib's first patch required fuzz 2 and fuzz 1 on two
hunks, with line offsets. Do not silently claim zero-fuzz reproduction.
Android/legacy-only changes were recorded, not applied. No target build
or installed candidate was exercised.

The LibreSSL notice includes original OpenSSL/SSLeay terms, including
acknowledgement/advertising and naming conditions; verify their exact
linked combination with the reader. KOReader's GLib recipe explicitly
builds a static library used by sdcv, requiring a candidate-specific
source/relink review. SQLite's exact amalgamation includes a copyright
disclaimer, not a use restriction. Libarchive summarizes several
per-file terms and a BLAKE2 license choice; keep the applicable notices.
Turbo includes MIT-licensed components under its Apache-2.0 root
notice. These are the locked sources, not verified shipped bytes.

Combined evidence covers 143 of 171 locked inputs as of this review.
This does not establish release readiness or permission for publication.

## Verified host: six additional console and fantasy-console archives

ProSystem, VecX, NeoCD, FAKE-08 and z8lua, and DOSBox Pure matched
their exact locked digests (9,183,749 bytes), as did the pinned
ROCKNIX patch archive and five package recipe digests. No common/ABI
or local source patch steps applied to these six at this pin.

NeoCD includes a noncommercial Z80 implementation, SoftFloat notice
and MAME-derived YM source whose grant scope needs matching. VecX's
default embedded BIOS header reproduces the system binary/ROM data;
rights are unconfirmed; the alternate fast/skip blobs do not all match.
FAKE-08 includes a CC BY-SA 3.0 drawing routine alongside MIT code,
with imported fonts, BIOS and game/test asset scope still open; its
z8lua source carries separate Lua/Eris and lpico8lib terms. DOSBox
Pure includes enabled LGPL audio libraries, separate permissive
sound/font decoder notices and externally supplied ROM/PCM/SF2 assets
whose rights are not established by the core license. ProSystem's
source notice and separate BupBoop terms are recorded; external
BIOS rights remain separate. Verify linked/staged scope and source
offer before distributing any candidate. These rows raise review
coverage to 149/171 locked inputs, not permission or release clearance.

## Verified host: additional provider and data sources

Add `--review tools/system/provider-next-source-review.json`. Six exact
locked inputs were reviewed: OpenBOR, OGA controls, the compatibility
binary archive, KOReader fonts, hiscore.dat and cheat.db. The shared
ROCKNIX archive also matched the lock. OpenBOR's vendor patch applied
using normal mode with fuzz 1 and the checked Makefile intermediate
and local patch passed; OGA's libevdev patch applied. No build was run.

OpenBOR engine notices are not blanket permission for the separate
PAK/tool assets. The compatibility archive is binary-only with no
notice; the recipe excludes two SDL2 files and retains 48 legacy files.
The 35 font files' embedded notices span Apache-2.0, GPL with font
exception, OFL, AGPL with font exception and additional glyph terms
whose source correspondence is still open. Keep font-level source
and notice evidence, not a blanket aggregate label. The hiscore
plugin's sibling notice does not establish the data file's terms,
and cheat.db credits third-party collections without a verified
redistribution grant. No candidate clearance follows. The assets
archive exceeded this audit's 35 MB download cap and remains open.
Coverage is 155 of 171 locked inputs.

## Verified host: six further complex-core archive reviews

The exact Flycast2021, Mupen64Plus-Next, PUAE2021, VICE x64, gpSP
and DeSmuME archives matched their locked SHA-256 digests. The pinned
ROCKNIX recipe/patch archive and local source-affecting references
are recorded; no target builds or optimization were performed. The
Yabasanshiro archive exceeded this review's initial 30 MiB cap.

VICE's encoded BASIC, KERNAL and CHARGEN arrays match the archive's
8192/8192/4096-byte Commodore ROM files; exact linked inclusion is
conditional and associated redistribution rights remain unresolved.
PUAE embeds an AROS ROM and WHDLoad helper binary archives; matching
source and permissions are needed. gpSP labels a bundled BIOS as an
open GPL replacement and includes source, but source-to-binary
correspondence is not established. Flycast's xBRZ GPL3/MAME exception
and Mupen's conditional paraLLEl/Lightning notices need matching to
the actual H700 build; both paths are disabled by default. DeSmuME's
archive includes Windows UnRAR restrictions without evidence they are
in the selected Linux build. Coverage now 161/171, not release
permission or a compiled-asset inventory.

The gpSP and DeSmuME archives are no longer build inputs (the 32-bit
emulators were removed), so their two records are gone and later totals
include two fewer inputs than these notes count.

## Verified host: three remaining reader source notices and DraStic

Add `--review tools/system/reader-final-source-review.json`: pinned
Leptonica, Tesseract, DjVuLibre and the DraStic binary archive matched
their exact locks. The reader source rows record exact selected and
conditional patch/recipe/notice hashes; no patch replay or build was
performed in this batch. Leptonica BSD-style and Tesseract Apache-2.0
notices are recorded; DjVuLibre's scoped patent grant and static
combination still need candidate-specific assessment.

DraStic's archived permission conversation was in the context of an
earlier Raspberry Pi/RetroPie distribution, not a verified grant for
birdOS or this exact AArch64 binary. Retain Exophase credit and
**redistribution-unconfirmed / needs-owner-review**. A separate
BSD-style BIOS replacement notice doesn't establish source
correspondence or rights for the emulator or database. MuPDF source
and KOReader's prebuilt archive exceeded this batch's initial 35 MB
cap; their evidence remains open. Coverage is now 165/171 exact lock
evidence records (including this explicitly unconfirmed binary).
No release authorization follows.

## Verified host: shared vendor source and final non-reader archives

The compatibility Box86 source lock is byte-identical to its separately
named provider lock (matching SHA-256 and origin); reuse the exact
source evidence rather than invent a second distinct archive. The
verified ROCKNIX archive has mixed terms (original code/scripts GPLv2,
artwork CC BY-NC-SA 4.0 and other bundled files under their respective
terms); identify the exact consumed members, not a blanket source offer
or artwork grant. Yabasanshiro's 53 MiB archive matched its pinned digest.
Its selected source notices include multiple GPL/permissive terms; the
archive also embeds an iOS GoogleMobileAds binary whose redistribution
and relationship to the selected Linux libretro build are unverified.
Do not infer publication permission from the source label. This adds
three records, for 168/171 exact lock evidence, not release clearance.

## Verified host: final two exact reader archive evidence rows

Add `--review tools/system/final-asset-source-review.json`. The pinned
MuPDF 41,120,423-byte source archive and legacy KOReader 43,795,686-byte
outer archive match their exact SHA-256 locks. MuPDF's AGPL-3-or-later
notice, third-party and font notices, and ten selected patch names and
hashes from the independently locked KOReader base were inspected.
The static recipe removes nine vendor trees and disables selected
features; match actual output rather than infer source or licensing
scope. No patch replay or target build ran in this batch.

The legacy KOReader outer/inner archives and modified launcher script
match the recorded recipe identities, but the prebuilt shared library
provenance and separate asset notices remain unresolved. Retain
unknown/held status, not a release permission. The pinned RetroArch
assets archive exceeded the 100 MiB audit download ceiling; its partial
download was removed without claiming a digest match. **170 of 171**
locks now have evidence records; assets.tgz remains unreviewed and
other explicit unknown/restricted rows remain held. No release
clearance, final bundle or publication follows.

## Analysis: remaining RetroArch assets lock

After removal of the two retired 32-bit emulator inputs, 168 of 169
current lock rows have exact archive evidence. The remaining
`assets.tgz` archive (locked SHA-256
`f32626950ebd6ab4e709431e8ed7e9124d8c46ddb034fba53b6f760e7f2ea5f6`)
remains held. No large archive was downloaded again.

Small upstream text was checked at the exact
[retroarch-assets commit 76cc6cf](https://github.com/libretro/retroarch-assets/tree/76cc6cf03507429c5a136cb50d83a14e05430fcd):
root COPYING (blob `e5198c2bba3e852a8c9d8a36a972c0684924cfeb`)
contains CC BY 4.0 terms. The fonts README
(`2252f3aad71943b1c8fb6b8186cc9591d03ccbcc`) describes mixed OFL,
M+, Apache-2.0 and DejaVu font notices. Ozone README
(`9469d733066ae7d087e44e5fc7d80f79754ebb4e`) describes merged font
provenance; GLUI README (`182e4f5e4e9f3288e17458d1678488b4b3aecc2a`)
credits M+; sounds README (`736246895a963979fd25ed01ac922670f0f2764a`)
describes compiled sounds, not a blanket redistribution grant.

These are source-text facts only, not a verified archive or a complete
license determination. Verify the locked archive in the approved
build environment; match the selected assets.list and the separate
RGUI extraction; identify actual per-file notices, derived source and
attribution obligations. Keep this row held pending owner review;
no change to the source-offer planner, archive count or release status.

## Host: current lock and conditional-source check (2026-12-22)

At `9292b2e`, all checked-in review files join to the current locked
coordinates and SHA-256 values: **168 of 169** have evidence records,
with only `assets.tgz` lacking its full archive review. The no-cache
[source-offer plan](ALPHA_SOURCE_OFFER.md) reports 111 candidate-source
rows, 58 held rows and one separate conditional input. No new archive
was acquired; cache byte totals and the final bundle size are unknown.
The result still has `can_publish=false`. The two host inventory and
source-offer tests passed. This is a metadata freshness check, not a
new verification of each archive or every applied patch.

The conditional stub archive is now tracked at
`kernel/uboot-fast/sleep/stub.tgz` (23db826, 19,182 bytes). Its SHA-256
and the internal COPYING SHA-256 match the conditional-source review
above. This removes a source-availability uncertainty but does not
add an ordinary lock, change the held disposition, or establish
redistribution approval for a selected candidate. As documented in
[DEEP_SLEEP.md](DEEP_SLEEP.md), no normal build uses deep sleep.
Before any selected release, still join the actual output's ordered
patches, notices, configuration, assets and Buildroot legal-info to
the exact candidate. No release or build followed from this check.
