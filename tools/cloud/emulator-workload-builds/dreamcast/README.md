# Dreamcast: KallistiOS plasma (analysis, held)

The original, silent [plasma example by Megan Potter](https://github.com/KallistiOS/KallistiOS/blob/b125c930da1a7969c5b9760da98254c666b3eeba/examples/dreamcast/pvr/plasma/plasma.c) is a promising source candidate, not a built or qualified workload.
The exact source is KallistiOS v2.2.1, commit
`b125c930da1a7969c5b9760da98254c666b3eeba`. Its
[licensing document](https://github.com/KallistiOS/KallistiOS/blob/b125c930da1a7969c5b9760da98254c666b3eeba/doc/LICENSE.md)
states that the author's own KallistiOS code uses the new BSD terms.
The [KOS license](https://github.com/KallistiOS/KallistiOS/blob/b125c930da1a7969c5b9760da98254c666b3eeba/doc/license/LICENSE.KOS)
permits source and binary redistribution, including modification,
with notices, disclaimers, and non-endorsement conditions retained.

The example fills a 64x64 procedural RGB565 twiddled texture every
frame, uploads it, uses a double-buffered PVR bilinear full-screen
quad, and advances the phase and color. The initial angles,
amplitudes, texture index, and hue are fixed. Start exits but
controller input does not advance the scene. No music, image
asset, proprietary BIOS, or additional author example is used by
this example's code. Phase recurrence in the actual rendered
picture has not been observed.

These are the exact four source and license files read, independently
checked against their Git blob SHA and SHA-256. The lock is an
analysis input record, not a complete toolchain or runnable build.

| File | Git blob SHA |
| --- | --- |
| examples/dreamcast/pvr/plasma/plasma.c | 958c8f10fd89c673d954344215f41e1fd092a0b1 |
| examples/dreamcast/pvr/plasma/Makefile | 4705589ce748950339c4075dba945efebe2b19cc |
| doc/LICENSE.md | 924e8c55de4ad448213ee9ef077afc4876c744a8 |
| doc/license/LICENSE.KOS | 31af804748c65674f2dda256ff4ac166bb7f52b3 |

## Construction blocker

The unchanged [author Makefile](https://github.com/KallistiOS/KallistiOS/blob/b125c930da1a7969c5b9760da98254c666b3eeba/examples/dreamcast/pvr/plasma/Makefile)
requires KOS_BASE and kos-cc. The official
[toolchain documentation](https://github.com/KallistiOS/KallistiOS/blob/master/utils/kos-chain/README.md)
describes a bare-metal sh-elf GCC, binutils, and Newlib toolchain.
A standard toolchain and linked KOS SDK were not established in
this cloud. The actual host had nine cores, 9 GiB RAM, 16 GiB
free, no root, no Docker daemon, and no sh-elf-gcc, sh4-elf-gcc
or kos-cc on PATH. The ordinary local package probe revealed no
available SH cross tools from the current package cache. The
cloud reset during the subsequent signed-index probe, so no
comprehensive signed-index absence is claimed.

The [third-party GCC 15.1.0/KOS 2.2.1 release](https://github.com/drpaneas/dreamcast-toolchain-builds/releases/tag/gcc15.1.0-kos2.2.1)
offers a prebuilt Linux x86-64 archive, with a published SHA-256
`5aedadcd82decfd5decccd46a91ecc4e08622921e2a59dbed66d77a2a7ef92bf`
(451 MB as listed by the release):
[asset listing](https://github.com/drpaneas/dreamcast-toolchain-builds/releases/expanded_assets/gcc15.1.0-kos2.2.1).
The release description explicitly includes built KOS examples and
kos-ports. Their asset rights and contents have not been cleared,
so the mixed archive was not downloaded, and its checksum is
reported as published, not independently measured. A clean
independent source build of the full standard SDK may be possible,
but was not performed. After the cloud reset, the one recovery
was used for recording evidence, not repeatedly building a large
SDK.

| Field | Result |
| --- | --- |
| Source | Exact original KOS example identified; rights and selected source checked. |
| Rootless toolchain and SDK | Not established. |
| Output bytes, two independent builds | Not measured. |
| Emulator/version actually checked | None; no executable produced. |
| 60-second workload interval | Not measured. |
| No-input cold-start match | Not established. |
| Scene repeat | Unmeasured. |

No ROM, game, firmware, music, binary, or SDK payload was retrieved
or committed. This source candidate is not a qualified workload
and does not alter the existing catalog or the birdOS core. A
future attempt needs a separately verified standard sh-elf toolchain
and KOS library, two independent builds, then ordinary native
emulator load and repeatable no-input picture traces.
