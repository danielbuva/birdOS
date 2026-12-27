# Nintendo DS: DSMA stress test (analysis, source build held)

This continues the original [DSMA stress test](https://github.com/AntonioND/dsma-library/blob/81c57a0afea1f532d66a839ac1cbf9ad4474d8a4/examples/stress_test/source/main.c)
candidate from [MM batch 3](../../emulator-workloads/BATCH3.md).
The exact author release v0.2.0 resolves to commit
`81c57a0afea1f532d66a839ac1cbf9ad4474d8a4`.
Antonio Niño Díaz's [readme](https://github.com/AntonioND/dsma-library/blob/81c57a0afea1f532d66a839ac1cbf9ad4474d8a4/readme.rst)
identifies the MIT library (permission to use and distribute
with notice) and CC0 examples; the example's C source explicitly
declares CC0-1.0. The source describes original models created
using Blender.

The program starts with fixed positions and animation phases,
updates 25 models (seven robots, five quads, thirteen wiggles),
four lights, texture, geometry FIFO, and a timing/polygon-count
display. It advances animation without input, though manual
camera adjustment and exit are supported. Its
[unchanged Makefile](https://github.com/AntonioND/dsma-library/blob/81c57a0afea1f532d66a839ac1cbf9ad4474d8a4/examples/stress_test/Makefile)
sets AUDIO empty, so no authored music or sampled audio path is
built. The selected source and build/license description in
[source.sha256](source.sha256) are independently verified
against both Git blob SHA and SHA-256. This is a partial analysis
lock, not the complete program/library/model build input graph.

| File | Git blob SHA |
| --- | --- |
| examples/stress_test/source/main.c | 8b8525dec94e1407b32da4bfdf34234284ccbc9b |
| examples/stress_test/Makefile | 98f62334605f3bf70e88504d54b59098024a9d9e |
| readme.rst | 06158a7717ad477435299b2ae3f312ca3be52b14 |

## Bounded source construction attempt

The author Makefile uses DEVKITARM/ds_rules, libnds9, ARMv5TE and
ARM946E-S, and ds_arm9.specs. The actual rootless host PATH had no
arm-none-eabi-gcc, ndstool, dkp-pacman, wf-pacman, melonDS,
DeSmuME, or Docker; DEVKITARM, DEVKITPRO, and BLOCKSDS were unset.
Neither devkitPro nor BlocksDS nor Wonderful was installed in
its usual /opt location.

A single ordinary metadata request to the public devkitPro package
host, `https://pkg.devkitpro.org/packages/`, timed out connecting
after 8.003 seconds (curl exit 28); no package or payload bytes
were received. No compiler/SDK identity was fetched or locked.

[BlocksDS official installation documentation](https://blocksds.skylyrac.net/docs/setup/linux/)
does separate the compiler/SDK package from documentation and
examples, and is a promising alternative for a future
standard-toolchain experiment. However, its supported host
[Wonderful installation instructions](https://wonderful.asie.pl/wiki/doku.php?id=getting_started:linux)
explicitly require /opt/wonderful, with root needed to create
that prefix, and state alternate install locations are unsupported.
This cloud has no root or Docker daemon. No unsupported
relocation or mixed SDK archive was attempted. The older authored
Makefile specifically expects devkitARM/libnds, so a different
toolchain would need a verified build compatibility decision.

No source build was produced in this step. No compiler package
version, build duration, binary checksum, or source-to-release
identity is claimed.

## Previous exact runtime evidence (not a new NN run)

The earlier MM checked the original author's six-example archive,
not a locally rebuilt program:

| Original input | Bytes | SHA-256 |
| --- | ---: | --- |
| [Author archive](https://github.com/AntonioND/dsma-library/releases/download/v0.2.0/dsma-examples-v0.2.0.zip) | 793,030 | 18bd4d3ce55b1e5a2bec8db0ae2d673cc36bb00f9f512b97dfbf59324fd86118 |
| Exact stress_test.nds | 278,016 | 354f6760663dd7e5cfd47ea22e5a9513e2db1178bbca1226831d74afad2937fb |

The [owner-approved optional video observer and runtime result](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8115236100)
(review commit 448a3b35f106296ddd1beb6abef9efe7742e4bea) ran the
original member in two actual independent 4,200-frame native
DeSmuME processes, no external BIOS. The signed Debian
libretro-desmume 0.9.11+git20160819+dfsg1-2+b2 core SHA-256
was `17f0de3f2e268d26534a2931058b986c875c40a19b49027edfc8d9a25e56c84b`.
The full trace SHA-256 matched
`f1e57b2d21f35878b53fbf9bf41a6f46c70cc62dd45138118f12069d7c55fdd3`,
but every actual combined 256x384 RGB565 picture was solid white
(SHA-256
`c1f7d702a80ae5e7dc52d62ef2577cbbb25c045d6dda3a49a872130518f48cc0`)
and silent. The separate original basic model 120-frame control
was also white and silent. The prior normal state observer
correctly refused the oversized state. Matching white pictures
are not a meaningful moving workload.

This NN step did not retrieve the archive again, since no new
source-built output exists to distinguish it from the exact
previous held input. The prior trace establishes no moving
scene, repeat period, or 60-second active interval. No new
runtime run, core optimization, external firmware, shared
observer change, or hardware claim was made. The candidate
remains out of the selectable manifest. A future attempt needs
the pinned clean standard SDK, two independent builds, and
meaningful native or actual product rendering.
