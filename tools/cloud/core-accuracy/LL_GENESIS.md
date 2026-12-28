# LL batch 5: Genesis Plus GX same-oracle comparison (host)

**Verified native host results; report only.** Owner [LL](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8118600472).
Measured birdOS main `c935b6b36bb622f6aa3865a3425a72f3c481c2da`.
Provider [libretro/Genesis-Plus-GX](https://github.com/libretro/Genesis-Plus-GX)
pin `e48a37173350b5aec2a6431add7c1a625d1f28bf`,
tree `41320a0f1a61bc353d2c030be5979a622939e757`, versus
actual [provider HEAD](https://github.com/libretro/Genesis-Plus-GX/commit/5d0164bc3f6795c84bc1f0035554743d14604acc)
`5d0164bc3f6795c84bc1f0035554743d14604acc`,
tree `a70b6e92bae429e475de0ecddc80b52040dec19b`.
No production pin, core or recipe change was made.

## Input preflight and exact native preparation

The initial shallow filtered fetch acquired only one commit
and 91 trees for each ref, zero blobs. Reviewed path metadata
before selecting source. All platform GUI assets, builds,
tests, uncertain data paths and unrelated source trees were
excluded. The exact [provider license](https://github.com/libretro/Genesis-Plus-GX/blob/5d0164bc3f6795c84bc1f0035554743d14604acc/LICENSE.txt)
permits use and distribution with conditions and prohibits
commercial use. This was a noncommercial private test, not
distribution permission for unrelated content. Nothing in
the report distributes a provider binary or source archive.

The selected native code includes actual file-loading
implementation. Both exact providers' libretro source
describes MS/GG BIOS as optional external files and CD BIOS
as required external files
([upstream loader](https://github.com/libretro/Genesis-Plus-GX/blob/5d0164bc3f6795c84bc1f0035554743d14604acc/libretro/libretro.c#L396-L405)).
The [MD path](https://github.com/libretro/Genesis-Plus-GX/blob/5d0164bc3f6795c84bc1f0035554743d14604acc/libretro/libretro.c#L3639)
loads an external MD_BIOS via load_archive. The actual tests
below supplied **no BIOS**, only original Mega Drive cartridge
diagnostics; no CD/MS/GG, retail ROM, music, image or mixed
platform archive was materialized for these tests.

Source-only initial selection: core/ and libretro/ source
extensions c, cpp, cc, h, hpp, inc, inl, s, S, asm, txt,
md, and named license/readme/Makefile.common/link.T files;
exclude the duplicate core/cd_hw/libchdr tree initially,
the MSVC, Debian, UWP and JNI libretro directories, and the
dependency TESTING.md. Add the root LICENSE.txt, README.md
and Makefile.libretro. The selected path check excluded
possible firmware, test/sample, asset and music names before
fetching. Exact initial blob sets: 341 pin and 343 upstream.

The first native compile encountered an omitted textual
header in core/cd_hw/libchdr/src. The six exact, audited
headers in that source directory were added from each
immutable tree; no data or media was added. The complete
selected identities are 347 pin paths/345 distinct blobs
and 349 upstream paths/347 distinct blobs, with exact
object-set equality and every source file verified against
its Git blob ID. No full repository archive was retrieved.

As for [Nestopia](LL_NESTOPIA.md) and [mGBA](LL_GBA_LATEST.md),
the existing recipe's acquisition loop was substituted only
in a scratch script because the exact selected Git tree was
already materialized. The ordinary vendor and option
preparation, normalization and five Genesis patches applied
with zero allowed fuzz. As in the existing host build.py,
the target-only disc-fast transform is omitted for the
cartridge-only native test; disc decoder comparisons are not
claimed. The upstream core was unmodified. Both used native
GCC/G++ 14.2.0, `make -j6 platform=unix GIT_VERSION=<first ten revision digits> -f Makefile.libretro`.
The linked outputs have the same two dynamic dependencies,
libm and libc. No target timing or storage claim.

| Identity | SHA-256 |
| --- | --- |
| Pin license | 0a2318b0d9f8ad4cb0c34f8072231417673bcc775746e660cd418b83a9d17600 |
| Upstream license | 642c163624269243d1f6b29d759d4e3a2d161bdc272c90d82ecbeec82ae26755 |
| Final pin selected manifest (sorted Git blob SHA-1, space, path, LF) | e4fd9ed12da93505b37898429a5a769a0586b782225861cfe8d58b5e6fdf7e49 |
| Final upstream selected manifest | 79a1473e1da688b33e698621c13da7123287594f39b0d5668a69406bd6a97b59 |
| Exact cores.sh | 5df6f89beef4986551bbf300393176489406b52f9897bbf7411ff1e772c61f08 |
| Exact cores.lock | 433a325f8a418cc263338bd0ba9a247363272d25c5ef10d2d076929a0332f70b |
| Verified vendor patch archive | 2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8 |
| Scratch acquisition and native disc-only adapter script | 4aef6456aa59bc8509f182a3991fe5e87121dcd0d0b045d97bdd666dca51a799 |
| Pin native library, 6,802,832 bytes | 0dc66ede538335e90c56d71e433a525478e832157ec18a5f830fc957cd5516ae |
| Upstream native library, 12,854,952 bytes | 4c893e3c7ae86afaa0f04919ad6c66dd1181dfae9bbcaaadf98410fbd394a49b |

## Actual licensed original diagnostic repeats

Use the two existing [locked authors and oracles](README.md):
realmonster/smd_emu_tests
([MIT pinned source](https://github.com/realmonster/smd_emu_tests/tree/d8af8194bfddb72a3d5d3ad4596399631148485c))
and the plumsg pad original diagnostic documented in
[WIDE.md](WIDE.md). Existing inputs.py built the opcode test
with exact locked Clownassembler and clowncommon inputs,
native CMake 3.31.6 from the earlier LL toolchain; independent
assemblies matched the expected ROM hash. Existing wide.py
generated both pad inputs independently, matching the
author-derived expected hash before running either core.
No core, observer or test-criterion changes.

| Author witness | Pin | Upstream |
| --- | --- | --- |
| 68k opcode sizes | PASS, opcode CRC 5c6da501, skip CRC 20ac2324, 700 frames | PASS, same CRCs and 700 frames |
| Plumsg pad | PASS, author TH high/low and backdrop truth table, 160 frames | PASS, same table and 160 frames |

Two independent repetitions, eight terminal observations,
all PASS. Both cores' default settings were unchanged.
Every one of the eight 320x224 PNGs matched its corresponding
cross-side and repeated picture byte-for-byte. Both repeated
full JSON and TSV files are identical. No matched setting
override was necessary. Existing compare.py returned exit 0.

```sh
python3 -B tools/cloud/core-accuracy/compare.py /tmp/ll-md \
    --cache /tmp/ll-inputs --before-dir /tmp/md-pin \
    --after-dir /tmp/md-upstream --jobs 6 \
    --case MD/68k-opcode-sizes --case MD/plumsg-pad
```

| Artifact | SHA-256 |
| --- | --- |
| Exact assembled opcode test | 3ddc62fbb8efba31fe5c38eef304d3d6f1715b55fb50db3085adc8f3141f59fe |
| Exact generated pad test | f5bf0132c01062d9f63f8e54e94380ffab19fbebee392cf6e94b7833c695c675 |
| Both full result JSON files | e4cf605d55e3c9b35d551db07f55f99ae82af247946f5c96e83d3eed0c3372a0 |
| Both result TSV files | 87168fdfad64df414ada8fbf23ec66daf0ade71f688bcfec3397543b5665ad3b |
| Build identity manifest | fc881ea9c99e57bbce402c73379867d7039f9f0cc2e614dbab2685b900747db6 |
| Original fixture manifest | 7719ab2b1ca1b7f7bba0de9d8765a67c39dbd8979d723f061d00b136ec78dae9 |
| Wide fixture manifest | f14e224d6007a23e44171dd3e169be133debb490e61da1842df24786b53a34b5 |
| Summary JSON | 26df04c02b61c244d319f55d944451742f879afcf2a60af4a2b6a8fab87f3c46 |

## Player-visible gaps and upstream evidence

Highest priority for additional diagnostic coverage is saves:
the actual [new SRAM handler](https://github.com/libretro/Genesis-Plus-GX/blob/5d0164bc3f6795c84bc1f0035554743d14604acc/core/cart_hw/sram.c#L138-L151)
adds generic SGDK flash-save recognition. An original test
cartridge with flash saves should verify persistence through
normal exit, reopen, reset and compatible state operations.
This comparison does not establish save-data loss on the
older pin or prove the new flash-save behavior.

Second, upstream adds a separate
[SMASH input device](https://github.com/libretro/Genesis-Plus-GX/blob/5d0164bc3f6795c84bc1f0035554743d14604acc/core/input_hw/input.c#L215-L220)
and implementation files. This is relevant to supported
peripherals but is distinct from the existing pad truth-table
test. Verify the actual new input route, date/time-independent
mapping and state reload using a purpose-built original test.

Third, upstream changes 68k cycle bookkeeping, cartridge
memory, sound and CD paths. The two specific cartridge tests
show no matched diagnostic difference, not that those
subsystems are unchanged or equally accurate. No audio
accuracy, general game compatibility, state migration,
handheld or speed result follows. Preserve the working pin:
there is no independently verified upstream correction to
a measured failure in these two rows, and no storage or
latency reason established to change it.
