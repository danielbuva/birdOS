# CA4a — SNES Mode 0 original visual witness (host, replay pending)

## What the cartridge actually does

A standalone original 32 KiB NTSC LoROM, no BIOS or upstream ROM. Runs the
65816 in native mode and initializes VRAM, OAM and CGRAM while forced blank
is active. In Mode 0 all four 2bpp BG layers supply a separate 64-pixel band;
their maps use transparent blank entries, alternating horizontal and vertical
tile flips, and a common five-pixel left wrap. Vertical offset -1 compensates
the hidden first scanline. Two 8x8 4bpp OBJ patterns at different positions
use highest priority, transparency, distinct color pixels and horizontal
flip on the second object. It exposes a stable scene once blanking ends.

The expected 256x224 picture is constructed independently from screen
coordinates: four bands, reflected 8-pixel motifs, transparent backdrop,
and foreground X marks. No emulator output, ROM bytes or VRAM decoding is
an oracle input. Primary endpoint channel colors remove scaling ambiguity;
the optional adapter normalizes a core's RGB format to the original 5-bit
channel precision. Neither color math nor other modes, sprite sizes and
priority classes, raster effects, sound, controller timing or state/save
memory are claimed by this one area.

## Build and run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-video.py --build-only
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-video.py --output /tmp/new-ca4
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-video.py --core /path/to/approved-core.so --core-sha256 SHA256
```

The in-tree emitter uses only Python standard library, no external assembler,
SDK, package or downloadable binary. Verified under CPython **3.12.16**;
the byte SHA256 pins the recipe output. The interpreter's freely licensed
upstream source tag is [v3.12.16](https://github.com/python/cpython/tree/v3.12.16)
(not independently rebuilt here). `--output` requires a new directory and
emits only fictional content; omit it for no retained files. With no
explicit approved core and SHA256, the default command returns 77 after
the build checks. A supplied exact source-built native core is loaded via
libretro API version 1, with no network or input; compares all 57,344 pixels
of each of the last four frames after 120 runs. The host adapter is not a
physical SNES or timing measurement.

Verified host results:
- 32,768 bytes built twice deterministically; internal header complement,
  whole-ROM sum and reset vector independently checked.
- ROM SHA256 `4b884afe9ae4bc855c71dd372de8126b6ebf4cf3a6bfcdbf4e2a394154f13f60`.
- Expected P6 PPM SHA256 `ab58130f927f46153afcbea4f1aaede08a5fd79d83e04464f8ad5932de50607d`.
- No approved pinned native SNES core or physical device available here;
  **no actual console/core execution verified**. Replay is the next check,
  not a pass. A driver's output format, crop or emulator behavior may
  require a separate reviewed adapter or an investigated discrepancy.

## Public hardware references (consulted 2027-01-02)

- [WDC W65C816S datasheet, 2024-03-13](https://www.westerndesigncenter.com/wdc/documentation/w65c816s.pdf),
  instruction set/opcodes and mode/register widths.
- [SNESdev Init code](https://snes.nesdev.org/wiki/Init_code), reset state,
  force blank and hidden-first-line adjustment.
- [SNESdev ROM header](https://snes.nesdev.org/wiki/ROM_header) and
  [LoROM mapping](https://snes.nesdev.org/wiki/LoROM), headers, reset vector,
  checksum and ROM data addressing.
- [SNESdev PPU registers](https://snes.nesdev.org/wiki/PPU_registers),
  [backgrounds](https://snes.nesdev.org/wiki/Backgrounds),
  [palettes](https://snes.nesdev.org/wiki/Palettes),
  [OAM](https://snes.nesdev.org/wiki/OAM), and
  [PPU memory](https://snes.nesdev.org/wiki/Reading_and_writing_PPU_memory),
  tile/memory/register layout, color and sprite conventions.
- [Public libretro header](https://github.com/libretro/libretro-common/blob/master/include/libretro.h),
  callback ABI and pixel formats. No code extracted from an emulator.

## Native stand-in comparison, 2027-01-02

The official Debian [bsnes-mercury-balanced package](https://packages.debian.org/trixie/amd64/libretro-bsnes-mercury-balanced/download)
`094+git20220807-8+b2`, downloaded at the verified Debian package-index SHA-256
`f991340b56eec4568f3328064a3bf5590e2d6c4969a1d123ac2b01640165013b`, is a
native x86_64 stand-in, **not birdOS's pinned core**. Its extracted core SHA-256
is `746e8a6c223161cef5b060d3a173094144a20032fe4048e6b92085718d9c2b05`.
Running the optional `--core` and `--core-sha256` path loaded the original
cartridge and produced video, but failed the strict picture comparison at
frame 117 (50,517 pixels differed). The source-only artifact test still passes.
The cause is not resolved: check the test cartridge/PPU setup, palette and
capture contract independently before attributing the difference to an
emulator. No emulator build or implementation change; no hardware claim.

### Native comparison follow-up (2027-01-02)

The initial 50,517-pixel disagreement was resolved as a host adapter
omission. Raw frames were 256×224 with line pitch 1024 and 4-byte pixels,
but no pixel-format negotiation occurred because the frontend omitted
`retro_get_system_av_info` after loading. In the [upstream bsnes mercury
libretro implementation](https://github.com/libretro/bsnes-mercury/blob/master/target-libretro/libretro.cpp),
that standard API call negotiates XRGB8888 (or a supported fallback).
The adapter now performs it before running frames.

The exact original cartridge and strict expected image from above are
unchanged. Rerunning the same SHA-pinned Debian native stand-in passed
**229,376 exact RGB pixels over four stable 256×224 frames**.
This closes the reported adapter-related comparison difference; it does
not establish birdOS-pinned emulator or physical device correctness.
The new [CA4c input witness](../ca4-snes-input/README.md) uses the same
adapter and independently checks twelve standard controller buttons.
