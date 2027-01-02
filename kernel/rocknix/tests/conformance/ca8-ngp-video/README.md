# CA8a — Neo Geo Pocket (Color), two-plane video fixture

**Initial host artifact evidence, not emulator execution.**
The [native follow-up](#follow-up-native-video-replay-january-2-2027) below
separately verifies the unchanged cartridges on an exact host stand-in. Original source-local
TLCS-900/H direct-store encoder; no BIOS, cartridge dump, commercial game code,
third-party asset, save, proprietary compiler or generated ROM is kept in Git.
The documented 28-byte SNK-format magic is just a format identifier here, not a
claim of endorsement or licensing by SNK. All original source is CC0-1.0.

Reproduce from a checkout, using Python 3 (no extra dependencies):

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca8-ngp-video.py --build-only
```

Optional `--out EMPTY_DIR` emits the three 512 KiB cartridges and three known
pictures, generated in two separate temporary directories and compared byte for
byte. The default invocation instead returns facility skip 77 until permitted
native emulator captures exist. `--captures DIRECTORY` compares the three
matching `.ppm`/`.pgm` digital reference pictures exactly; the caller is
responsible for capture provenance, frame settling and mode. RGB444 color is
expanded with nibble × 17 into RGB888, not an LCD transfer function. The NGP
PGM uses maxval 7 and records **native shade numbers**, not an assumed tinted
or inverted RGB palette. Do not compare an LCD-filtered screenshot to this
logical image without a documented adapter.

## Designed coverage

* 160×152 visible pixels; both 32×32 8×8 tile planes, two different nonzero
  scroll offsets including wrap, both plane priority choices, tile reflection,
  transparent and opaque pixels, 9-bit tile index, three color entries, one
  monochrome palette and RGB444 palette 0 per plane.
* Sprite front/middle/behind positions, H/V flips, transparent pixels. The
  background deliberately hides the behind sprite and partly occludes the
  middle sprite when SCR2 is in front. No sprite chaining/overflow/overlap.
* Explicit documented VRAM and register stores, batched on VBlank status.
  Normal watchdog service (no disable), leave BIOS-owned interrupt setup and
  graphics mode alone. The NGP case does not touch color-only registers.
  Loading can take many frames; only a settled picture is specified.

`oracle.py` computes the picture from coordinates and logical palettes; it does
not import the ROM builder or read emitted registers. The host test additionally
checks the actual emitted machine-code store bytes (two direct LD forms plus the
priority/inversion bit operation), all 256 tile pixels, 2,048 map entries,
64 sprite entries/positions, geometry, cartridge header, mode and erased fill.
This audit does not execute the processor. It cannot establish whether the
BIOS enters the cartridge, the graphics writes are accepted at their intended
cycles or the K1GE/K2GE implementation computes the expected frame.

## Results, January 2 2027

3 independent cartridge pairs and 3 independent-reference image pairs matched
exactly in separate directories; 72,960 expected logical pixels. Build-only
passed. No installed approved pinned NGP core or free TLCS-900/H assembler was
available. An ordinary ASL assembly verification and emulator replay remain
necessary; the source-local emitter is intentionally limited and is not a real
assembler or a substitute for an emulator. No physical-device result. Remaining
coverage includes palette bank variety, sprite chaining and ordering, window
clipping, color/mono mode transitions, timed per-line changes, input, sound,
ordinary synthetic save-memory/state checks and hardware timing. No unsupported
save or flash operations attempted.

## Public technical references

- [NgpCraft author hardware register reference §§5–9](https://tixul.github.io/NgpCraft_dev_ref/01_Hardware/Hardware-Registers/): direct store addresses, 2bpp row order, scroll maps, sprite layout, palette format and VBlank; consulted 2027-01-02.
- [NgpCraft tilemap reference](https://tixul.github.io/NgpCraft_dev_ref/03_Graphics/Tilemaps-and-Scrolling/) and [palette reference](https://tixul.github.io/NgpCraft_dev_ref/03_Graphics/Colors-and-Palettes/): independent geometry, palette constraints and transparency.
- [Macroassembler AS release repository](https://github.com/Macroassembler-AS/asl-releases): freely licensed standalone assembler candidate, not installed or used for this host fixture.
- [Toshiba TLCS-900 CPU instruction-code appendix](https://toshiba.semicon-storage.com/info/TMP91CY22FG_catalog_en_20010831_ALT00146.pdf?did=7768&prodName=TMP91CY22FG#page=169) documents the instruction family; the actual H-specific encoding table was cross-checked against [TLCS-900/H opcode maps](https://fileformats.org/code/program/tlcs900/opcode-map/). The Toshiba link is to a related L1-family manual, not a complete H-specific proof.
- [NGP cartridge header description](https://fileformats.org/code/firmware/ngp/header/) documents the ordinary homebrew format and entry vector. Neither sample cartridge nor any BIOS is downloaded or copied.
- [MAME's public NGP driver](https://github.com/mamedev/mame/blob/master/src/mame/snk/ngp.cpp) describes the two hardware revisions and chip sizes (4 Mbit = 512 KiB).

No dependency or source of another emulator is included here. External runtime
replay must use the owner's approved, pinned core and record its hash.

## Follow-up: native video replay, January 2 2027

**Host, exact freely licensed stand-in, not the birdOS-selected core.**
The original cartridges, source-local emitter, artifact decoder and
analytic picture oracle above are unchanged. This follows the exact
official openSUSE Leap 15.2 RPM and extracted Beetle NeoPop v0.9.36.1
core pins detailed in [CA8c Native replay](../ca8-input/README.md).
No external BIOS, firmware image, saved progress, physical device or
commercial cartridge was provided. The core and generated cartridges
were kept transient.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca8-ngp-video-native.py --core /path/to/mednafen_ngp_libretro.so --core-sha256 7ed9000d2240da73510a6921a39ddd69ad0376f7db902cde0a43a1e086947745
```

Without a supplied core the optional native entrypoint exits 77; the
existing build-only test still validates the independent artifacts.
The public Libretro video adapter checks the exact 160×152 geometry,
isolated directory contract and explicit negotiated RGB565 format. The
first, second and third sample checkpoints are the completed frame
calls 150, 160 and 180. Each cartridge is initialized twice in separate
temporary directories, and all three settled images must match
byte-for-byte across both runs. Only the original cartridge was present
in each work directory at exit.

The analytic reference is not changed to fit an emulator. For its
color scenes, the fixed presentation conversion independently truncates
the original RGB444-expanded components to 5/6/5 bits and expands those
integer channels to the RGB888 representation returned by the adapter.
For the monochrome picture oracle's raw three-bit shades, the public
NeoPop non-inverted monochrome render path first defines RGB444 channel
intensity as 15−2×shade, then the same RGB565 conversion applies.
This formula follows the MonoPlot implementation in the
[upstream graphics source](https://github.com/libretro/beetle-ngp-libretro/blob/master/mednafen/ngp/gfx.c)
and the [Libretro packed pixel API](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h).
The public upstream source cross-check is not claimed to be the exact
2019 package source tree; the old binary's negotiated format and
entire output independently verify this fixed calculation. No arbitrary
palette mapping, coordinate fitting, nearest-neighbor resampling,
or tolerance is used. This is not calibrated analog display color.

| Scene | Exact presentation pixels (six frames) | Observed RGB888 image SHA-256 |
|---|---:|---|
| NGP, plane 2 front | 145,920 / 145,920 | 080b26072d95ae69d41f8cc092e90471cce2efa829a74749f2bc0610cc0d8454 |
| NGPC, plane 2 front | 145,920 / 145,920 | c2e5b890c71efbb9bc0eb72d58841d5bf3cd95ff9b293f307643bf7ec88dc7b8 |
| NGPC, plane 1 front | 145,920 / 145,920 | 07444f89b65082feb38d89d3e29c79dacfb85d77e5e4e217f8a8b2537ea4880c |

All **437,760 exact logical-color placements** matched the fixed
presentation conversion, including both plane priorities and the
monochrome case (six actually visible monochrome shade classes,
not all eight). All 18 actual rendered checkpoint images repeat.

For the two color cases only, a separate direct unconverted RGB444-to-
RGB888 comparison matched 291,336 out of 291,840 pixels. The other 504
have the expected intermediate blue component 136 in the analytic
picture and 140 in the RGB565-expanded presentation. The independently
specified quantization explains the discrepancy; an analog RGB or
8-bit-per-channel display equality is not claimed. The original
fixture-only test independently matched all 72,960 pixels again.

Remaining limits: no sprite chaining/overlap/overflow, scrolling or
mode timing, physical console LCD, exact device or birdOS-pinned
core measurements, or real BIOS validation. No core or production
implementation was changed.
