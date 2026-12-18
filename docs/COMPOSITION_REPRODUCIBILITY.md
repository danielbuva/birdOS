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
