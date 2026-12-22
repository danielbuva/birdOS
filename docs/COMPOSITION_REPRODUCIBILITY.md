# Composition reproducibility

## Verified — cloud host, fd03a065

Two clean source extractions and builds in different directories on one Linux
x86-64 cloud worker produced identical Gambatte outputs. Neither build reused
objects. The Gambatte archive was pinned by `tools/system/cores.lock` to
`6924c76ba03dadddc6e97fa3660f3d3bc08faa94`; upstream patch and core-info
archives matched `tools/system/sources`. No installed SYSTEM or provider
binary was an input. Each build ran the repository's Gambatte option
generator and table checker plus the Gambatte state-refusal patch. This
**host-only** variant used GCC/G++ 14.2.0-19, GNU binutils 2.44,
`-march=x86-64 -O2`, `SOURCE_DATE_EPOCH=1794939800`, `LC_ALL=C`,
`TZ=UTC` and the locked short revision as `GIT_VERSION`.

| Output | Bytes | SHA-256 |
| --- | ---: | --- |
| Generated `bird-options.h` | 1116433 | `4480ac83f38cb687ff16c507428840d2fc2e3e07436bc13d06bada6029563439` |
| Unstripped Gambatte ELF | 922480 | `b173b7d5563251010a3ef567d822dca7f7266732ab91ff7cc32d8d2e05305455` |
| Stripped Gambatte ELF | 793296 | `bc438b95e81f5f3f525e9455e988fe112f724f970a373cf985915f46636c9074` |
| Gambatte metadata | 1322 | `084975942c06a658972890c12a8251fe8d0f6c7ffd2b268850458628bbbe68f4` |

Both independently built host libraries were then passed through the actual
catalog-driven CLI, with `--only core-gambatte` and
`--release v6.23-repro-host`. SquashFS Tools 4.6.1
(`d8cb82d9840330f9344ec37b992595b5d7b44184`) was built with LZ4 1.10.0
(`ebb370ca83af193212df4dcbadcc5d87bc0de2f0`); a tool without LZ4 rejected
the operation before producing a pack. Different working directories,
umasks (022 and 077), Python hash seeds and ambient build epochs did not
change the bytes. Both readbacks matched the corresponding ELF and metadata. The [pack release
gate](PACK_RELEASE_HANDOFF.md) checked both sets in dry-run mode; neither
host pack was uploaded.

| Host-only output | Bytes | SHA-256 |
| --- | ---: | --- |
| `core-gambatte.birdpack` | 327680 | `aaa94ccce43ab03167520d3117f9b56f832e9dc247aa07521e75470b564ce78e` |
| `packs-manifest.json` | 242 | `080136c54235ddda4e0aafaa7c1a77389519565a7dfd38a0174fc016497cb69f` |

The official source-only seed check also reconstructed **two fresh 256 MiB
STORAGE seeds** from hash-locked `patches.tgz`, `hotkey.tgz` and
`hiscore.dat` using e2fsprogs 1.47.4
(`7ee1d505ef3b37831215f490411f346fe57e9053`):

```sh
# Use an empty BIRD_SOURCE_DIR and the pinned ext4 toolchain in PATH.
# MKE2FS_CONFIG must select a known mkfs configuration.
tools/system/build.sh fetch-seed
tools/system/build.sh check-seed
```

The checks varied ambient build epoch and mkfs configuration. Both seeds
matched the existing lock
`6d3953bc2eecb859a550129cd797e7b8ba9144f949375742631ffe8d1a093d6e`
(22,003,712 bytes used), and default readback plus real block and inode
exhaustion checks passed. No device or physical SD behavior was tested.

## Proposed — independent full target replay

Use the [clean source sequence](SOURCE_SYSTEM_HANDOFF.md#reuse-before-rebuilding)
on two isolated ARM64 cloud builders with distinct empty volume pairs and the
same immutable cache inputs; do not reuse prior build trees. Compare archive
and host inventories first, then individual provider ELFs and metadata,
unpacked SYSTEM inventory, compressed SYSTEM, fresh STORAGE, packs,
manifest, and exact unsigned update payload. Record the first differing byte
and the corresponding manifest entry rather than comparing only sizes.
A prior clean build versus an earlier candidate is not a two-build byte check:
the earlier comparison changed inputs and recipes.

| Drift source | Control and comparison |
| --- | --- |
| Source revisions, archive bytes, submodule contents and BirdOS patches | Pin birdOS main SHA, all applicable source lock lists and Buildroot's sorted selected-download digest. Reject mismatches before compilation. |
| Builder image, host packages, compiler, linker, libc and strip | Match the OCI base digest, Debian/Ubuntu snapshot and `host-packages` inventory; record tools and ABI. Compare unstripped and stripped target ELFs separately. The host Gambatte comparison did not vary any of these. |
| Checkout path, environment, time and build cache | Use separate roots and fresh volumes, turn off network outside fetch, pin locale, timezone and recipe epoch, record tool flags and module ABI. Check absolute debug paths, compiler build metadata and cache reuse first when ELFs differ. |
| Profile, provider membership, ABI, language/default inputs | Compare the resolved selection, expected route table and output inventory before comparing an archive. Changing these is a different build, not nondeterminism. |
| Filesystem layout and compression | Record file order, permissions, ownership, links, xattrs, times, compressor version/options and explicit filesystem parameters. STORAGE also pins ext4 UUID/hash seed, allocator options and signed directory hash; fail closed if mkfs config still produces different bytes. |
| Publication and signing metadata | Compare unsigned payload bytes separately from signed manifests, expiry/version or release-service metadata; a signature is not a substitute for the byte comparison. |

## Needs-owner-review

Neither complete ARM64 SYSTEM replay, cross-worker toolchain drift, full
release pack-set reproduction, production signing, nor installed H700
acceptance was verified here. Do not promote host outputs. The device follow-up
is separate: compare matched launch and input latency first, then memory and
battery, and confirm card update/recovery and saved data on the supported
layout before accepting a candidate.

## Verified — ARM64 component, cloud host and virtual, db378562

Two fresh Gambatte source extractions used the same archive locks
and source patches above, but cross-compiled for Cortex-A53 with Debian
snapshot `20261215T000000Z`, GCC/G++ 14.2.0-19cross1, binutils 2.44,
and glibc 2.41-11cross1. Paths, make parallelism (3 vs 2), umask
(022 vs 077) and Python hash seed differed. This is not the canonical
Buildroot SDK and no target filesystem was reused.

In each fresh root, verify Gambatte and core-info archives, run
`tools/system/core-options.sh gambatte`, apply
`tools/system/gambatte-refuse.patch`, and use
`make -f Makefile.libretro platform=unix` with the Debian AArch64
cross compiler and explicit sysroot, `-mcpu=cortex-a53 -O2`,
`SOURCE_DATE_EPOCH=1794939800 LC_ALL=C TZ=UTC`, and the locked
`GIT_VERSION` short revision. Strip and stage the ELF and locked
`.info` under `usr/lib/libretro`. Build with
`configurator/build-packs.py --only core-gambatte --release v6.23-repro-arm64`
using Debian SquashFS Tools 4.6.1 (LZ4). Read the actual packs back
with `unsquashfs` and compare the core and metadata to their inputs.
Both verified with the release gate in dry-run; nothing was uploaded.

| Compared output | Bytes | SHA-256 |
| --- | ---: | --- |
| Unstripped ARM64 ELF | 928544 | `0e831eec8e8f6f876a3507d760c4dd710b6fea618e1f3f8b1256e95e1b3c7757` |
| Stripped ARM64 ELF | 793264 | `2b0b651e93214a5a1157804ed0bb43238e00e267b43502e6f7135d3380b3d257` |
| `core-gambatte.birdpack` | 323584 | `486f05704c72bdc03ef9ea66179b62f48c088333a63beca14342230ccac3055b` |
| `packs-manifest.json` | 243 | `95aefdd0f5d782becf00a0f02c3b5d86b6072f7f3bf113dc8360b1b4660effc1` |

The generated options and metadata also matched the earlier host-only
digests. Both packed cores ran the repository's `core-probe.c`
with QEMU user mode (`-cpu cortex-a53`), the locked RetroArch header,
the Debian ARM64 loader, and the generated `check-saves.py` cartridge.
Both produced the same 240-frame video/audio fingerprints
(`83ea65d52aec819d`, `07853865c9072255`). This is isolated virtual
core execution, not installed birdOS, performance or device acceptance.

## Verified — opt-in selected core construction, cloud only

Use a valid split plan (`profile: "packs"`) and the existing prepared SDK:

```sh
tools/system/build.sh fetch-selected-cores bird-selection.json
tools/system/build.sh selected-cores bird-selection.json
tools/system/build.sh stage-selected-cores bird-selection.json EXPORTED_CORES NEW_STAGE v6.23-source
tools/system/build.sh release-inputs bird-selection.json --stage NEW_STAGE --release v6.23-source
```

Export the existing core output root without modifying its contents. The
selected-core pass uses four outer source locks (Buildroot, patch set,
frontend source header and core metadata), plus the selected core archives.
The prepared Buildroot cache is checked separately. GB and GBC share one
Gambatte build and pack; an empty selection never invokes build-all. The
core-only staging command rejects media instead of dropping it silently.

In a two-core cloud x86 comparison, omitting PCE avoided 1,167,927
acquisition bytes, 95 objects and 22.26 s of option generation and
compilation. The independently composed ARM64 pack stages removed 602,112
pack bytes with Gambatte unchanged. Two clean Debian-cross Gambatte roots
produced identical selected leaves, packs and tables. This is not full
SYSTEM reproducibility, device performance or an installed library count.

**Proposed:** consume selected outputs in SYSTEM composition without a
per-boot scan. Preserve the existing fixed profiles and save identities.
MPV and KOReader currently use distinct LuaJIT inputs; do not deduplicate
them by project name. Keep library edges required by other consumers and
preserve existing language preferences and fallbacks. The signed native
cold launch still needs a prepared source guest.

## Verified — current input boundaries, cloud host source inspection

At `db378562` the declared **native** recipe does not reference a private Git
repository, an installed card, Mac-only tools or a ROCKNIX SYSTEM/SDK.
Its inputs are the tracked birdOS source, digest-pinned Ubuntu ARM64
builder and dated apt snapshot, public locks in `tools/system`, and
Buildroot's selected download inventory. The Debian package inventory
hashes in `compose.sh` are checked separately for the base and boot
builders. ROCKNIX's locked distribution archive provides source patches,
board scripts, configuration and data, not a prebuilt OS. The native
profile substitutes a source-built KOReader and uses source-built
PPSSPP, OpenBOR, MPV and Libretro. It intentionally omits closed DraStic,
managed ports and the x86 compatibility environment; that is not a
behavior-identical replacement for the installed profile.

Pinned public bytes are not the same as source-built outputs:

| Boundary | Bytes still taken as given |
| --- | --- |
| All source profiles | Realtek Bluetooth/Wi-Fi firmware and configuration; upstream signed wireless-regdb payload and detached signature. Keep the vendor rights and signed regulatory data explicit. |
| Full and multilib compatibility | ROCKNIX's `drastic.tar.gz` and `compat.tar.gz`; PortMaster release payload and old KOReader import. The native profile does not consume these. |
| Guest compatibility | Box64 is built from source but imports a guest Bash and libraries from that archive. Multilib also builds Box86 but copies its i386 Bash and guest libraries. A Box86 archive present in the full lock is not proof that the full image installs it. |
| Production, separately | The installed stock-derived image and its extracted compatibility inputs are control/deployment artifacts, not inputs to native SYSTEM. Production signing keys, per-card loader backups and lab identities are private and excluded from clean builders. ROMs, BIOS files, saves and owner settings are not build inputs. |

The read-only `build.sh release-inputs PLAN` inventory distinguishes
signed regulatory data, firmware, and mixed archives. Keep present but
unused archive locks distinct from bytes that actually ship. The native
image is the smallest existing profile that tests source-build closure
without those compatibility imports; keep full and multilib as separate
replays, not silent replacements.

## Needs-owner-review — current replay gate

The December 16 report covers one clean build compared with different
earlier inputs. Main now includes newer service, audio and readiness
changes. This audit did not rebuild either current SYSTEM image: the
available Linux VM has an x86-64 userspace and no Docker or native ARM64 runner.
Use two clean native ARM64 builders with sufficient scratch space and
the same checked-out commit. Do not substitute an earlier mounted volume
or call two repacks of one root separate source builds. Compare the
following as separate outputs: Buildroot `archives.sha256` and host
package IDs; native and optional guest payloads; unpacked SYSTEM files,
links, modes and metadata; SYSTEM and STORAGE bytes; exact unsigned
kernel/update payloads. A different host kernel, CPU/parallelism, input
order, filesystem time or compression version can invalidate naive
comparison; use the first differing artifact to localize drift. Keep
production signatures, card prefixes and real-device results outside
this host reproducibility claim.

## Experimental — independent native ARM64 CI

The [native replay workflow](../.github/workflows/native-replay.yml) runs
the existing native profile recipe on two fresh GitHub ARM64 VMs and
compares the build/input hashes and exact kernel, SYSTEM and STORAGE
hashes. Both must also pass the source-system and virtual boot checks.
A dependency, disk or timeout failure is a failed replay, not an equality
result. The run publishes only checksums and the source commit as CI
evidence. It never publishes a release, OS image, signing key or card
artifact. The compatibility profiles and B's current experimental loader
are deliberately outside this comparison.

## Experimental — failure-localized native replay

The [first two-run replay](https://github.com/danielbuva/birdOS/actions/runs/50381578850)
failed in the combined build/guest step after creating both clean ARM64
builders. Neither run reached checksum export; this is not a byte mismatch.
The detailed runner logs could not be retrieved for this handoff.

The workflow is now manual-only. Start with **diagnostic** (one fresh ARM64
runner). Each stage, including the two virtual checks, records its exit status,
wall time and runner/Docker free space in the job summary before stopping.
Only **compare** starts two independent builders and compares their outputs at
the same revision. Neither mode uploads images or publishes a release.
A diagnostic pass is not reproducibility evidence.


## Verified — PCE Fast component and seed on a Linux cloud worker

Two empty Beetle PCE Fast build directories on the same x86-64 cloud VM
cross-built the locked source as ARM64, ran the generated BirdOS option
table, and packed v20 and v22 through the catalog writer. With the same
Debian GCC 14.2.0-19cross1, binutils 2.44 and locked metadata, `cmp` matched
six files: stripped ELF, .info, both packs and their manifests. Both ARM
ELFs loaded in Cortex-A53 QEMU user mode. No game or complete OS was started.
See the [component experiment](DISTRIBUTION_READINESS.md#verified--current-component-and-selection-evidence).

One practical drift input: the upstream Makefile can inherit the Git
revision of an enclosing checkout when source was extracted from an archive
with no .git. This lab matched that observed `da32cd5` version string
explicitly on replay. Do not change the canonical recipe or publish
different bytes under the same pack identity on the strength of this test.

The current public-input STORAGE recipe also produced the locked 256 MiB
seed twice with Debian e2fsprogs 1.47.2 under the explicit mkfs configuration:
`6d3953bc2eecb859a550129cd797e7b8ba9144f949375742631ffe8d1a093d6e`.
Readback and block/inode exhaustion passed. This confirms the earlier
1.47.4 result for these inputs, not interchangeability of arbitrary ext4
toolchains or a reason to replace existing STORAGE.

## Verified — standalone early archive, cloud host at d528e1d

Two clean early build directories on the same x86-64 VM produced identical
`base.cpio.gz` files: **371,283 bytes** compressed, 803,840 bytes before gzip,
SHA-256 `9a5c5013180d049fec551f72021ecf35246c994bf8c7ca8b90527d49e0e564e5`.
Byte comparison found no differing byte. These builds shared no compiled
objects; they used the same hash-checked Buildroot, ROCKNIX patch, musl,
fortify-headers, BusyBox and dosfstools inputs.

This was a rootless fallback using Debian AArch64 GCC 14.2.0 and binutils
2.44, not the pinned Buildroot SDK. The fallback made stack protection,
RELRO and immediate binding explicit; the normal ELF checks stayed on.
Both runs passed those checks, QEMU-user loader readback and the pinned
BusyBox applet-list check. This does **not** establish that the canonical
archive matches these bytes, or that two complete SYSTEM builds agree.

## Verified — local ARM64 launcher and helpers, cloud host at 083523d

Board task 85, 2026-12-22. Two fresh tracked-source extractions in
different absolute directories on one x86-64 VM, with no shared objects,
ran the existing `kernel/rocknix/build-bird-local-binary.sh --build`
entry point. Debian Clang and LLD 19.1.7 (3+b1), GNU readelf 2.44,
default recipe selection (no custom theme, profile or boot-frame reuse),
`LC_ALL=C`, `TZ=UTC`, `SOURCE_DATE_EPOCH` from the source commit.
The rootless tool packages came from the signed Debian 2026-12-15
snapshot; this is not a canonical Buildroot SDK claim.

| Output | Bytes | SHA-256 (both builds) |
| --- | ---: | --- |
| `final-launcher` | 600568 | `1d83c894220b951e0c57831cd52b80f00b179ed1ad40f8aceb7f1304f06079ed` |
| `early-launcher` | 596960 | `b16c090bfcc37c653e4d23bb206230440c90386433a25ca73576509d4937717c` |
| `bird-pidwait` | 2520 | `3ba8dd973d7d72dd89b67fe98d7c909543a659048abce83092d53e45ccf695a9` |
| `bird-powerstate` | 12840 | `faa878d0c84d49a3bcbf8920932e5ead751d15e28a75bed2cb39f455a7a9214e` |
| `bird-fixed-controls` | 15016 | `d9c4affd262fae5942d6036c474d4ea2115c2f35c23faf43f5c531ea02f3c0d2` |
| `bird-mpv-controls` | 5472 | `c44d76a29c2ae72cdaa2becd46bd6f3c66dba26bcb0e3373eceabbb8740dcad4` |
| `bird-input-tester` | 30056 | `f181ec1f984a05baef15fe34a80aa4c5339a911b876a8e5c6f0d4439e876d3c5` |
| `bird-policy-check` | 984 | `4c92f7df9ed75fadc5405ff531f9bcd81291b45ab314519eed1dbc5d98fd9e30` |
| `mpv-position` | 11456 | `c398928593ba1f4c9b76950144f94e4b060d192cca9c11e5902869617da2a922` |

All nine byte comparisons matched; there is no first differing byte.
The recipe's ELF validation ran on both sets. To repeat in a clean host
checkout at the recorded commit, select absolute `CLANG`, `LLD` and
`READELF` paths and use one clean scratch directory for this loop:

```sh
set -eu
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=$(git show -s --format=%ct HEAD)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
parts='final-launcher early-launcher bird-pidwait bird-powerstate bird-fixed-controls bird-mpv-controls bird-input-tester bird-policy-check mpv-position'
for run in one two; do
    mkdir -p "$tmp/$run/src" "$tmp/$run/out"
    git archive HEAD launcher kernel/rocknix/build-bird-local-binary.sh \
        kernel/rocknix/stock-root | tar -x -C "$tmp/$run/src"
    (cd "$tmp/$run/src"
     unset BIRD_LOCAL_LAUNCHER_DIR BIRD_LAUNCHER_PROFILE BIRD_CART_THEME BIRD_BACKGROUND_COLOR BIRD_REUSE_UBOOT_FRAME
     for part in $parts; do
         sh kernel/rocknix/build-bird-local-binary.sh --build "$part" \
             --object "$tmp/$run/out/$part.o" --output "$tmp/$run/out/$part"
     done)
done
for part in $parts; do
    cmp "$tmp/one/out/$part" "$tmp/two/out/$part"
    wc -c < "$tmp/one/out/$part"
    sha256sum "$tmp/one/out/$part"
done
```

No guest execution, device, release, installed-state or full SYSTEM
comparison is inferred. Both scratch trees were deleted after comparison.

## Verified — standalone loader, cloud host at 13d4d6f

Cloud board tasks 5 and 6 (loader portion). Two clean source extractions
with no shared objects rebuilt TF-A v2.12.0 and U-Boot v2026.01 from the
SHA-256 locks in `tools/system/boot.sources`. The ROCKNIX archive matched
`tools/system/sources`; its TF-A assembly patch matched the specific digest
in `tools/system/firmware.sh`. The build used that recipe, substituting
only private scratch paths and the rootless toolchain for container paths
and the Buildroot SDK. It applied the H700, quiet SPL and inline decoder
patches selected by the recipe, with no local change to live DRAM detection.
Host and AArch64 GCC were Debian 14.2.0-19, binutils 2.44, SWIG 4.3.0.
Both runs pinned the recipe epochs and normalized the FIT root timestamp.
The separate diagnostic stub was linked using the same `test-direct.sh`
with isolated scratch paths. It was not executed as a guest.

| Output | Bytes | SHA-256 (both builds) |
| --- | ---: | --- |
| `bl31.bin` | 41065 | `e13bb5833c34ed212923ac6804b2d2b4b9f7ba52992b53824c13fa208401a846` |
| `sunxi-spl.bin` | 40960 | `523de187cb8bcf3411ace6a64c17b60393f87c16a00d713f9516aa4c0e36dd93` |
| `u-boot.itb` | 371017 | `80195f5a9309afeec18b6581d02bb48c637e8551618713c6960504bca466cea9` |
| `u-boot.bin` (FIT readback) | 292168 | `cc89eb6bdce924f73fc2ab6c18d37dc84b5efeb9669e7c3979090814b335afde` |
| `u-boot.dtb` | 35784 | `ba3a4f905c893dcc19bd8020990c485576f8911cef97555f04843e3423d4c589` |
| `config` | 46821 | `11c2b176b5f25ffa521ef99acaadfef533d9e74bcff54e1695e90ea6a1b55dd3` |
| `test-inline.bin` (diagnostic) | 5076 | `0c23232d4139bc647c703d049e2f7de1e6d1f98e7306ea8c1472c063f549cbf6` |

`cmp` found no differing byte in the seven outputs. The FIT validator
checked the exact U-Boot proper, BL31 and DTB payloads. The environment
retained high staging at `0x44000000`, low direct decode at `0x40200000`
and the `0x3e00000` bound; the SPL header length and checksum passed.
The hashes and checks describe files only.

**Analysis — reference comparison.** The board DTB matches
`BASE_DTB_SHA256` in the retained-stage verifier of that time.
BL31 has the same 41,065-byte size as that verifier's retained stage but
does not match its `43100931…` digest. The rebuilt SPL also does not match
the verifier's retained SPL. The proper differs from `INLINE_SHA` in
the screened direct build.
The streamed SPL plus FIT digest, `46ac628e4e8ad47f7f724224d95832ac02c2abb46e44ca21f8f20a859bf09774`,
is not the `250f2996…` inline trial digest. These references preserve
older screened bytes, whereas the independent recipe rebuilds quiet SPL
and BL31 with `BUILD_STRING=birdos LOG_LEVEL=20`. The compiler also differs
from the pinned SDK. Reference digests alone cannot locate the first
difference or attribute it to any one input. Do not modify the expected
hashes or use these as installation authority.

**Needs-owner-review.** Compare the same independent recipe using the pinned
SDK and its per-file artifacts before attributing binary drift. No card or
raw prefix was written, nothing was installed, and no H700 boot or timing
was checked. The [earlier rootless kernel controls](KERNEL_SPECIALIZATION.md)
and early archive above are separate evidence, not a fresh paired kernel or
full SYSTEM replay with these loader builds.

## Verified — two clean H700 kernel builds, cloud host at 13d4d6f

Cloud board task 6. Two clean source roots with no shared objects replayed
[the H700 kernel recipe](../tools/system/kernel.sh) from hash-verified Linux
7.0.11 and the locked ROCKNIX source archive. The recipe verified the
post-vendor driver inputs and both DTB hashes. Both executions ran the
resource-path checks for the USB PHY and codec and the linked clock
notifier-order check. The rootless adaptation uses Debian AArch64 GCC
14.2.0-19, binutils 2.44, LZ4 1.10.0, scratch paths instead of container
mounts, and the recipe's user, host, version and build timestamp. This
comparison builds Image, not the standalone module tree or full SYSTEM.

| Output | Bytes | SHA-256 (both builds) |
| --- | ---: | --- |
| `Image` | 15927304 | `3c11d486f3470b17e7ea16104358c4e7f90ce526cc5cc0ce0a6bc02d60c5b116` |
| `Image.lz4` (`lz4 -9 -T1`) | 8450323 | `4f15ddcac96f887f83dadd0825ecc9094ea90bf6475c68f91c859de135f19163` |
| H700 DTB with crash-log overlay | 49180 | `e6708e52b7f352f5f8776d9027f2cd110c6476a1e9d65715cab366817746abf1` |
| `config` | 175502 | `f7b3b1d0662723893ef03642a31ce2f1811babc50e40b615168e551863f3d1e0` |
| `System.map` | 2956457 | `46fd0deea9c84aa5a5470f6c48f7b74d567c76ea1dce77468485e694826a6f63` |

All five passed `cmp`; there was no first differing byte. Together with
the separate loader pair and the prior early-archive pair above (its recipe
and archive locks are unchanged from `d528e1d` to `13d4d6f`), this covers
the rootless boot pieces. It does not establish reproducibility under the
pinned SDK or across workers, full guest boot, or installed behavior.

## Verified — two clean rootless Genesis Plus GX component builds (task 85/65)

Exact selected recipe/source preparation at `47e6b45` and `91dcfb6`;
relevant locks and preparation inputs unchanged. Independently extracted
verified core archive `183f55d4784b6f38a0021cb13e8373318923bfc2e8109e0437f70b14a18372fa`
(upstream `e48a37173350b5aec2a6431add7c1a625d1f28bf`) in two different
absolute roots, generated the same option header, and applied the same
13-file local continuity patch. No copied objects or binaries. Both
source manifests matched all 719 regular-file hashes, 811 paths and
modes; 40 timestamps differed without source-byte drift. Rootless
Debian AArch64 GCC 14.2.0, same merged target sysroot, `SOURCE_DATE_EPOCH=1794939800`,
`CFLAGS/CXXFLAGS=-mcpu=cortex-a53 -O2`, existing `Makefile.libretro`
options. Both roots are outside an enclosing Git checkout.

| Output | Bytes | SHA-256 (both builds) |
| --- | ---: | --- |
| `genesis_plus_gx_libretro.so` | 6755648 | `a687aba1f22e60830b951a4a2146bcf26e187fc888f0ccd71ed3702130d2126c` |

Direct `cmp` passed: there is no first differing byte. This is one
component, two clean private roots in the same cloud VM; no pinned SDK,
separate-VM, complete SYSTEM, release or physical device assertion.
Needs Mac: independently compose the named final integrated revision
with the pinned SDK and compare its official component/system outputs.
