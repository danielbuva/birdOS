# GBA video witness (CA3a initial coverage)

Original source, generated data only. The same witness selects six stable
scenes at build time. There are no third-party game or firmware bytes, no BIOS,
and no proprietary boot logo; the ROMs are intended for an emulator with a
built-in direct cartridge entry. A real GBA boot-ROM acceptance test is not
covered. All builds use ARMv4T ARM-state ARM7TDMI code, initialized stack,
forced-blank setup, halfword video writes and no interrupts. No state or save
operations. Do not commit the generated ROMs or screenshots.

## Independent expected image

- Mode 0: four 256×256 regular tile layers with transparent and opaque 4bpp
  tiles, distinct priorities and two nonzero scroll offsets. The visible
  geometry is three partly overlapping foreground rectangles with a blue floor;
  the front red rectangle has alternate four-pixel transparent strips.
- Mode 1: two regular layers and a quarter-turn 128×128 wrapped affine
  background. The latter has a green rectangular region on a blue floor.
- Mode 2: two affine backgrounds, one quarter-turned and transparent outside
  its green rectangle, the other an identity blue floor.
- Mode 3: direct BGR555 pixels, red top/left border, yellow/green checkerboard
  and blue lower-right rectangle.
- Mode 4: indexed palette and displayed page 1. Page 0 is intentionally a
  different valid cyan picture. Mode 4's correct picture equals mode 3's.
- Mode 5: 160×128 direct color page 1 inside a 240×160 view, gray backdrop
  outside the transformed bitmap; page 0 is cyan.
- Every scene includes a horizontally flipped 4bpp 8×8 regular object with
  transparent half and a separate solid 8bpp 8×8 object. Their independently
  predicted positions and priority are part of the expected picture.

`oracle.py` expresses the expected picture directly as position/color
geometry, independently of the C program and of the captured video memory.
Its separate host-side decoder consumes the captured ordinary register, palette,
VRAM and OAM bytes. This is deliberately a small stand-in for the specified
features, not a GBA emulator. An optional ARM32 Linux-user run of the same C
write witness compares all captured bytes with the native result. It does not
execute the cartridge's actual boot path or model GBA video hardware.

References (public hardware-programming documentation; consulted
2027-01-02):

- Tonc [video introduction](https://gbadev.net/tonc/video.html): panel dimensions,
  DISPCNT, mode and page selectors.
- Tonc [bitmap modes](https://gbadev.net/tonc/bitmaps.html): bitmap dimensions,
  BGR555, page spacing, palette and halfword access.
- Tonc [regular backgrounds](https://gbadev.net/tonc/regbg.html): modes,
  screen/character blocks, tile palette and offsets.
- Tonc [affine backgrounds](https://gbadev.net/tonc/affbg.html): affine
  register layout, fixed-point matrix, wrapped 128×128 map.
- Tonc [regular objects](https://gbadev.net/tonc/regobj.html) and
  [graphics overview](https://gbadev.net/tonc/objbg.html): object tile addressing,
  4/8bpp, flip and transparency.
- GBAdev [I/O register summary](https://gbadev.net/gbadoc/registers.html):
  background layering order and display parameters.

## Run

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gba-video.py
```

Use LLVM 19.1.7 (`clang-19`, `ld.lld-19`) and native `cc`; an absent or wrong
LLVM version gives an explicit facility skip (77). The freely licensed compiler
is pinned to its [19.1.7 source release](https://github.com/llvm/llvm-project/releases/tag/llvmorg-19.1.7).
Set `BIRD_GBA_CLANG` and `BIRD_GBA_LLD` to the pinned executables if not in PATH
(or pass `--clang`/`--lld`). Tested with Debian clang/LLD 19.1.7 (3+b1), native
GCC 14.2.0-19, both tool binaries from the existing signed-package environment.
Linker/assembler inputs contain no external dependency or copyrighted ROM data.
The test builds in two distinct temporary directories, checks the complete
ROM bytes and cartridge header complement checksum, compares every pixel from
fresh native write captures, and automatically removes its temporary output.

Optional ARM Linux-user witness (not a GBA guest):

```sh
python3 -B kernel/rocknix/tests/test-conformance-gba-video.py --qemu-arm qemu-arm
```

QEMU 10.0.13 is required when the optional facility is requested (77 otherwise);
source: [QEMU 10.0.13](https://gitlab.com/qemu-project/qemu/-/tree/v10.0.13).
Tested with Debian 1:10.0.13+ds-0+deb13u1. The ARMv4T code runs as an ARM Linux
user-mode program on QEMU arm926, emits the full 100,608-byte memory capture,
and is compared byte-for-byte against the native witness for every scene.

To feed a separately approved pinned actual GBA emulator, use a temporary
output directory that does not exist initially:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gba-video.py --output /tmp/gba-video-scenes
```

Run each `modeN.gba` with built-in no-BIOS direct entry, default 240×160
unscaled native output, no filtering or color themes. Wait for a stable image
after initialization. For exact P6 PPM comparison use full-range expansion of
5-bit channels (`(v<<3)|(v>>2)`, no rounding/color treatment) and header
`P6\n240 160\n255\n`; compare six `modeN.ppm` captures in a separate directory:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gba-video.py --observed /tmp/gba-video-observed
```

The PPMs in the `--output` directory are gold pictures, never observed frames.
That option must not be pointed back to itself as evidence. Independently record
core/source revision, core digest and frontend pixel-format conversion. An input
picture comparison alone does not establish capture provenance.

## Evidence and limits

Host/guest (Linux-user) check: 230,400 exact pixel comparisons from six native
write captures, six independent two-folder ROM builds (12 total builds) all
identical per scene, six ARM32 write captures exactly identical to native. ROM
images are 65,536 bytes each. Mode 3 and 4 gold PPMs have identical hashes.

| Mode | ROM SHA-256 | Gold PPM SHA-256 |
| --- | --- | --- |
| 0 | `694b1bc03570ea408ce3e8ed00ecdb687237f6703ab8083dff66dbc30db298fb` | `f06c36deb6597815e2d6a91e7d2a5f7c2b5a2e36cfc9921e1522b2db30a9e6bf` |
| 1 | `1d3328fb19bb856ebcfd273925ea35c28d5f4537a38fedbe96d85753bae45d6b` | `ad6fcb44e76ca1c986a4589bddfe59334b75827ecc36026fbc10771227369a37` |
| 2 | `7739a6775681f7c0088d1847c8c0e6a8481c3560fd92fdd0836bb25bb463b369` | `490ed08cf37f207f383b9deed2df385b9f3e726c00b02b28f48491834eaca881` |
| 3 | `297bd1fc49cf164cad1be557c496edaff64e42c71e3168a4f097f14b751e7bce` | `1ad96f782c8401b7bd3dd21be5fa2b379ad9250e8bfdef4ce30373d1d4060f55` |
| 4 | `2d5c0a1afcab1e769f5daba993a24f86bb6898aaadb79ad2309f5dcd35d9dac3` | `1ad96f782c8401b7bd3dd21be5fa2b379ad9250e8bfdef4ce30373d1d4060f55` |
| 5 | `507160372e3380966206769b7c443ddc9f9b8b8d4d75bd368e30588cc2361bd0` | `025d3b6d2f2f8943aa37b53d89b47569e789acf7b5a479be5ad2754605f39ab7` |

Actual pinned GBA emulator replay is not established; no matched core binary
was available. Actual hardware video, affine objects, object windows, alpha
semitransparency, dynamic raster changes, hardware timing, additional tile and
object shape combinations, sound, control and persistence remain distinct
coverage gaps. No handheld timing or compatibility claim follows.

## Native host replay, 2027-01-02

Official Debian [libretro-mgba 0.10.5+dfsg-1](https://packages.debian.org/trixie/amd64/libretro-mgba/download)
was acquired from the verified Debian package index (stand-in, not birdOS's
pinned emulator). SHA-256 of the package:
`1d9453b2ca123f1ff56ab5a5ab0c3b41a402df83f37578c90843fe40042e720c`.
The core file SHA is `1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f`.

```sh
curl --fail --location --output mgba.deb 'https://deb.debian.org/debian/pool/main/m/mgba/libretro-mgba_0.10.5+dfsg-1_amd64.deb'
echo '1d9453b2ca123f1ff56ab5a5ab0c3b41a402df83f37578c90843fe40042e720c  mgba.deb' | sha256sum -c
dpkg-deb -x mgba.deb mgba
python3 -B kernel/rocknix/tests/test-conformance-gba-video.py --core mgba/usr/lib/x86_64-linux-gnu/libretro/mgba_libretro.so --core-sha256 1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f
```

Supply the documented LLVM tools if they are not on PATH. The core is run
with BIOS use off, BIOS skip on, in each independent temporary ROM build
folder; no BIOS or game assets. All six scenes passed eight late frames per
initialization, two independent ROM builds/initializations per mode. A
bijective map within each mode across both initializations confirms all
3,686,400 native pixel positions retain their expected digital color classes.
Exact RGB comparisons also counted but **not** claimed passed: 1,783,616 of
3,686,400 match exactly; real packed color conversion differs. The original
independent host raster/externally supplied exact PPM checks are unchanged.
This separate palette-class gate does not replace them, and cannot verify
absolute DAC color or performance. No emulator implementation, recipe or
real hardware changed.
