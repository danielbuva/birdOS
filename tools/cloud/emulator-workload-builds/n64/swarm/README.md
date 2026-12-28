# MM N64 Swarm: original 3D workload (host artifact verified; replay held)

**Two independent standard N64 cartridge builds are byte-identical.
The actual pinned software emulator refused the cartridge before
any frame. This is not a qualified runtime workload.** Owner
[MM continuation](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8119886986).
Measured birdOS main was `90b1624c7e7a29fb3cf36b0a8d27523984b8c4ed`;
current review parent `faf4b3172d6caf6587b825aa6f96ddf5e55fd805`
has no changed workload sources or core lock in this comparison.

This is an original GPL-2.0-or-later scene, source only. It is
distinct from the earlier [single-square CPU/VI test](../README.md).
It uses no external geometry, textures, sprites, fonts,
prerecorded audio, music, BIOS, file input or controller input.
No game ROM or build binary is stored in the repository.

## Scene and game logic

The source implements 96 independently moving agents, 16
waypoint gates, and an 8-by-8 tiled floor. The fixed seed
xorshift state initializes different positions, speeds and
goals; each tick updates waypoint selection, velocity,
4,560 bounded pairwise collision checks, boundary response,
and score counters. Gates move on a deterministic schedule.
The simulation uses bounded integer arithmetic and a frame
counter, not wall time, input or a fixed recorded animation.

The standard libdragon renderer computes perspective
coordinates from a moving camera and each object's distinct
rotation. Each agent and gate is a genuine 3D box of 12
shaded triangles. Together with the floor that is 1,472
triangle submissions per rendered step, with actual RDPQ
depth compare/update and per-vertex depth and color. No
sprites or pre-rendered film. The nominal target is 60
simulation steps per second, sustained indefinitely, paced
by display buffers. This is source evidence only: visible
object counts, actual rendered cadence and 60-second busy
coverage have **not** been established by replay.

The same integer simulation was executed independently
twice with native gcc in host-test mode. Both 4,200-step
runs returned:

```text
ticks=4200 agents=96 gates=16 goals=4084 collisions=40661 hash=c38b382559626f46
```

The test checks position/velocity/target bounds, and actual
nonzero collision/goal counters. It is a deterministic
simulation check, not N64 CPU/GPU performance or video evidence.

## Rootless standard N64 toolchain

The [official GCC toolchain release](https://github.com/DragonMinded/libdragon/releases/tag/toolchain-continuous-prerelease)
V16.2.0-34909605681 is generated from libdragon and
identifies GPLv3 GCC 16.2.0, newlib 4.4.0, BinUtils 2.45
and GDB 16.2. Its
[asset listing](https://github.com/DragonMinded/libdragon/releases/expanded_assets/toolchain-continuous-prerelease)
published the checksum for the separate amd64 Debian
compiler package. Actual package bytes, 105,106,762 bytes,
matched SHA-256
`fac8e6572493a66468b7d45df41b042f90b1a630ec96aa218bd5fb1f320a0a4d`.
Package control identified gcc-toolchain-mips64 version
16.2.0.34909605681 (amd64, GPL, maintainer N64 Brew Community).
All 2,386 archive listing rows were inspected for firmware,
game and media paths before extraction; none matched.
Listing SHA-256 in the observed environment
`9d71160b84176782ae5ac429ecf88bc9b633d8aa5111ec651cd7b89ffb1ba053`.
Rootless dpkg-deb extraction did not run package install
scripts or modify the system. The actual extracted cross
compiler reported GCC 16.2.0.

The SDK is exact
[libdragon e356bf3](https://github.com/DragonMinded/libdragon/tree/e356bf3f56f7afbf7e5246329562f145965cfdfc),
tree `0e4c1bee6abcdce466ff3f206cb062e4ab0f43ee`, Unlicense
[primary license](https://github.com/DragonMinded/libdragon/blob/e356bf3f56f7afbf7e5246329562f145965cfdfc/LICENSE.md)
SHA-256 `88d9b4eb60579c191ec391ca04c16130572d7eedc4a86daa58bf28c6e14c9bcd`.
Metadata-only fetch first acquired one commit, 87 trees and
zero blobs. The exact [SDK source lock](sdk-objects.tsv)
contains 342 selected path/blob identities, including Git's
automatically retrieved .gitattributes. Actual blob set
equaled the lock and every selected file's Git SHA-1 was
verified. Lock SHA-256
`cf5f28d0dd690fbafd5be46bdb0295591e23f3ca2beb1b2ac3336670fcc2e462`.
Excluded all SDK example/test payloads, platform media, and
unneeded asset/audio host tools. The two exception paths
beneath examples contain **only** font license text:
[GrafxKid at01 CC0](https://github.com/DragonMinded/libdragon/blob/e356bf3f56f7afbf7e5246329562f145965cfdfc/examples/fontgallery/assets/at01.txt)
and [datagoblin monogram CC0](https://github.com/DragonMinded/libdragon/blob/e356bf3f56f7afbf7e5246329562f145965cfdfc/examples/fontgallery/assets/monogram.txt).
Those notices establish the provenance of SDK's generated
built-in font code; no font binary was acquired or used by
the scene. No SDK examples were built.

The exact [libdragon IPL3 README](https://github.com/DragonMinded/libdragon/blob/e356bf3f56f7afbf7e5246329562f145965cfdfc/boot/README.md)
identifies its own open boot implementation and standard
r8 production build, MD5
`419c213307cdb855934852c67759102b`. Actual 6,344-byte
open production binary MD5 matched that, SHA-256
`7e4a1506edc288823d3cdbf5850a12e3a952b1d8ce0708cdda32e5a53c898c07`.
The standard n64tool compiled-in byte array in tools/ipl3.h
was decoded and verified byte-identical to that exact
independently licensed binary. Each scene ROM's bytes
64 through 6,343 (6,280 bytes) match that open boot
payload exactly, SHA-256
`4bb3b85be13e4856a26e7c4d6106dc526191b3563922c83346fa8b6821b91a11`.
Only the ordinary generated cartridge header varies from
the open boot source. Nothing from Nintendo's boot ROM
or an external proprietary BIOS was used.

The standard SDK Makefile installed libdragon and
libdragonsys to the private prefix. Only the four ordinary
packaging host tools were built: n64tool, n64sym,
n64elfcompress, ed64romconfig. The exact artifact checksums
are [sdk-installed.sha256](sdk-installed.sha256).

## Reproduction proof

Run the source-only entry point with a fresh output outside
the repository:

```sh
bash tools/cloud/emulator-workload-builds/n64/swarm/build.sh /tmp/swarm-build
```

It checks the compiler package and path inventory before
extraction, fetches only the selected immutable SDK source
tree, verifies its complete selected blob set and open
IPL3, builds the standard SDK and packaging tools, verifies
their identities, runs the two native integer simulations
and builds the scene twice in clean directories. The
optional second argument is the exact already verified
SDK prefix. The full reconstruction stages were performed
in the same private workspace; the combined script's
verified-prefix mode was then exercised independently and
recreated both original scene builds. The combined fresh
SDK installation entry point was not separately repeated
from zero; SDK libraries were shared across the independent
scene builds. Do not claim two independent entire SDK builds.

| Artifact | Both independent scene builds, exact |
| --- | --- |
| swarm.elf | 757,068 bytes, SHA-256 66f0648471b384040f441fd5ece7d0d8542ddb72504d3261e56ffa8d49f947d2 |
| swarm.z64 | 163,840 bytes, SHA-256 06e5625dd43b5522b0ca1656790ae9aaed17d43df3e0c739801e53691b27689a |
| Original scene.c | SHA-256 60ff3b6b1ebf8c2a00393df15e413dd97dd40a2336799ce598b9199c62e6bc5d |

A second execution of the source script with the already
verified SDK prefix confirmed both exact ELF and ROM hashes
again, both host logic outputs and the open IPL3 payload.
No ROM binary is included.

## Actual runner result (held)

Current birdOS locked [Parallel-N64](https://github.com/libretro/parallel-n64/tree/7c5fcd0b31529e6ff987d90507d22cfc4d400d8d)
revision `7c5fcd0b31529e6ff987d90507d22cfc4d400d8d`,
tree `8ccb1a1913c798e5104d8b2cf3c7eff7085144fb`.
Metadata-only fetch gave one commit/171 trees/zero blobs.
Native software-renderer source selection excluded emulator
tests and unrelated graphics implementation directories,
no protected firmware or media. The HLE PIF implementation
is GPL source. The actual
[64DD generated font source generator](https://github.com/libretro/parallel-n64/blob/7c5fcd0b31529e6ff987d90507d22cfc4d400d8d/tools/gen_dd_ipl_hle_font.py)
identifies independently public-domain Shinonome glyphs,
not a proprietary disk IPL ROM font. Its SHA-256 is
`cfbbebc8cc956db40288ffe1d27161af52d869dc645c984792a4e3c3169f4d84`.
Core [license](https://github.com/libretro/parallel-n64/blob/7c5fcd0b31529e6ff987d90507d22cfc4d400d8d/mupen64plus-core/LICENSES)
SHA-256 `0a64350252a0b3e844449a8b9347707976add51726fa951b6035b1bf3f8c45a6`.
Selected 542 paths, verified exact Git identities and 539
unique content blobs including automatically acquired
.gitattributes. Source manifest SHA-256
`f86b0866068b4727f403b64901c08ed69160905f8298832267a6d045122920ad`.
No emulator test payload was retrieved.

The exact previously signature-verified native prerequisites
libgl-dev and NASM were fetched by their recorded checksums,
rootlessly extracted, and the **same unmodified** core built
with `make -j6 platform=unix HAVE_OPENGL=0 HAVE_PARALLEL=0 HAVE_PARALLEL_RSP=0 HAVE_THR_AL=1 WITH_DYNAREC=x86_64 GIT_VERSION=7c5fcd0b31`.
Native library is 3,703,624 bytes, SHA-256
`73e126d115abe5656b66f21eaa51266a28a9b6ea36bd8074e5bc3ea33d61c208`,
byte-identical to the previous verified build.

The actual ordinary existing observer was invoked as:

```sh
python3 -B tools/cloud/emulator-workloads/replay.py CORE.so swarm.z64 \
    --frames 4200 --video-only /tmp/swarm-replay-1.json
```

It returned exit 1, exact error:
`{'status': 'BLOCKED', 'detail': 'core refused test ROM'}`.
No video or PCM frame was observed and no trace was
created. The second cold start was not attempted after this
normal loader refusal. No special ROM marker, emulator
option, core change, proprietary BIOS or alternative
loading mechanism was attempted. Cause not established.

| Runtime criterion | Result |
| --- | --- |
| Standard executable generation, two clean builds | Verified |
| Fixed-step host logic | Verified |
| Actual rendered 3D objects on the native core | Unmeasured, load refused |
| 60-second autonomous busy interval | Unmeasured |
| Two cold-start frame/PCM matches, recurrence | Not established |
| Qualified workload catalog | No change |

Keep the actual source-built artifact distinct from a
qualified workload. A real compatible standard N64 runtime
remains required for the scene's 60-second proof. No
handheld timing, production integration or release claim.
