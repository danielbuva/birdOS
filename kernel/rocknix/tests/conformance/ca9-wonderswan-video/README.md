# CA9a: WonderSwan and WonderSwan Color digital video scene

**Initial verified host artifact — January 2, 2027.**
The [native host follow-up](#follow-up-actual-native-video-replay-january-2-2027)
separately verifies the unchanged original scenes. Original CC0-1.0 assembly,
tile data generator and coordinate-based oracle. No commercial content, BIOS,
real saves, cartridge access or emulator build changes. The ROMs are generated
only in disposable folders or an explicitly new output directory.

Run from the repository:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca9-wonderswan-video.py --build-only
```

This requires the x86 GNU Binutils **2.44** assembler and objcopy (GPLv3+,
[upstream source release](https://ftp.gnu.org/gnu/binutils/binutils-2.44.tar.xz)).
The host's versioned tools were already available. The exact observed executable
SHA-256 values, not claims of independent source rebuilding, are:

- as: `07dd8551ea0aa065975e4dddb8e1bb7dc308d12d54eca22c3858db79467c7cb9`
- objcopy: `403f90bbd5d26c8ab9a2ad51f56255b812e8858a83aa8740ee71791071ddb580`

The assembler's 16-bit mode builds the source-only cartridge code. Two independent
build directories generate the same 128 KiB cartridge bytes with a reset entry
at the end, correct color flag, no save memory, and checksum. A sample object
had no relocations (readelf), and its instructions were decoded with objdump
in i8086 mode. These are host checks, not execution of the cartridge.

The four native 224 × 144 scenes exercise the four documented graphics
formats: mono planar 2bpp, Color planar 2bpp, Color planar 4bpp and Color
packed 4bpp. Both 4bpp modes intentionally have identical expected pictures.
The fixture draws two tile layers with nonzero x/y scroll of screen 1 crossing
both 256-pixel boundaries, horizontal/vertical flips, palette selection,
transparent foreground, screen-2 inclusive clipping window, and transparent
8×8 sprites ahead of and behind screen 2; one high-priority sprite is flipped
both ways. Every one of the 1,024 encoded tile pixels is decoded as a separate
host check. The independent, unpacked coordinate oracle computes 129,024 complete
digital pixels across the four scenes. It does not import the ROM generator,
read encoded tile bytes or use emulator output to determine its result.

Expected digital RGB maps each 4-bit channel to 8-bit by multiplication by
17, and mono shade 0 to white / 15 to black. This is a selected digital capture
convention, **not** an LCD gamma, colorization or physical color claim. The
physical panels differ; actual capture must turn off shader/color correction,
scaling and borders, and use native horizontal orientation. Capture after at
least several full frames to allow scene writes and sprite table transfer.
Optional `--out NEW_DIR` saves the ROMs and P6 PPM reference images; optional
`--actual-dir DIR` compares supplied external capture PPM files exactly
(including the conventional binary PPM header). No approved pinned emulator
executable was available; default invocation builds/verifies the artifact and
returns 77 unless such real captures were supplied. Build-only returns 0.
Neither the oracle nor the tile decoding is a substitute for emulator execution.
No analog/panel or H700 timing claim.

Remaining CA9 video work: alternate tile bank, raster changes during frames,
sprite windows, sprite overlap/scanline limit and other combinations; sound,
controls, save memory, state round trip and timing are different tasks. This
is a bounded first scene for each format, not a full-surface pass.

## Sources used for the hardware facts

- [WSdev display and compositing](https://ws.nesdev.org/wiki/Display)
- [WSdev display I/O ports, scroll, sprite/map base, palette and windows](https://ws.nesdev.org/wiki/Display/IO_Ports)
- [WSdev tile formats](https://ws.nesdev.org/wiki/Display/Tile_Data)
- [WSdev sprite attributes and table transfer](https://ws.nesdev.org/wiki/Display/Sprites)
- [WSdev palette conventions and LCD differences](https://ws.nesdev.org/wiki/Display/Palette)
- [WSdev internal RAM layout](https://ws.nesdev.org/wiki/Memory_map)
- [Wonderful libws hardware mode values](https://wonderful.asie.pl/doc/libws/group__system.html)
- [Wonderful toolchain platform overview](https://wonderful.asie.pl/wiki/doku.php?id=wswan%3Aplatform_overview)
- [WSdev ROM header](https://ws.nesdev.org/wiki/ROM_header), also referenced by
  [file(1)'s public WonderSwan format implementation](https://github.com/file/file/blob/master/magic/Magdir/console)
- [Wonderful toolchain ROM address conventions](https://wonderful.asie.pl/wiki/doku.php?id=wswan%3Aguide%3Aelf_quirks)

The code is original and contains no reuse of example programs or data.

## Follow-up: actual native video replay, January 2 2027

**Host, exact historical Beetle Cygne stand-in, not birdOS-selected
core or hardware.** All four original cartridges, their assembler
source, artifact decoder and independent analytic oracle are unchanged.
Use the exact freely licensed official openSUSE Leap 15.2 RPM and
core checksums in [CA9c](../ca9-input/README.md):

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca9-wonderswan-video-native.py --core /path/to/mednafen_wswan_libretro.so --core-sha256 b1f50c4e4f5dc68c95a1c6add268ab9877d195dc360dbafba246177d10b705af
```

The optional entrypoint verifies the supplied binary hash, GNU Binutils
2.44, 224×144 video geometry and the explicit negotiated RGB565
presentation format through the existing public Libretro adapter.
No core/tools are installed or built; the stand-in and original
generated cartridges remain disposable. Each cartridge is assembled
twice independently and executed with two isolated runtime directories
containing only its original generated image. The scored checkpoints
are frame calls 20, 26 and 32; all three settled images must match
across both initialization cycles. Missing native core or pinned
assembler facility exits 77 rather than claiming execution.

The analytic reference remains exact RGB444-expanded RGB888 (including
the four shades of the mono fixture). The independently specified,
fixed RGB565 presentation conversion discards the low bits of each
reference channel and round-expands the resulting 5, 6 and 5-bit
integers to RGB888, matching the callback adapter's public output
contract. For example, reference (85,170,204) becomes (82,170,206).
No arbitrary palette assignment, coordinate fitting, tolerance or
resampling is used. The
[Libretro packed pixel API](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h)
and [Beetle Cygne public pixel-format negotiation](https://github.com/libretro/beetle-wswan-libretro/blob/master/libretro.c)
provide the presentation cross-check; the historical binary directly
verifies it and no current upstream source build is claimed.

All **774,144 exact logical-color placements** match (24 complete
224×144 rendered frames, six per mode). In particular both original
4bpp planar and packed cartridges produce identical native images,
as independently specified by the oracle.

| Scene | Exact presentation pixels | Native RGB888 SHA-256 |
|---|---:|---|
| mono2 | 193,536 / 193,536 | e25a2b3052ec2c8cb0478751eb5d2c9aed308ad3c95f25bd52a44a82e9c765b5 |
| color2 | 193,536 / 193,536 | f6fd57a63ebc375d39870a40b0566db8f3e3d8182985370e4866b3ed2644cfb9 |
| color4-planar | 193,536 / 193,536 | cc870e75b2e5ab47b7cbf9e0d70f43b62aeb703e10d726229f53a28a0da2f586 |
| color4-packed | 193,536 / 193,536 | cc870e75b2e5ab47b7cbf9e0d70f43b62aeb703e10d726229f53a28a0da2f586 |

A separate unconverted RGB888 comparison matched 395,934 of the
774,144 original oracle pixels; the remaining differences are
exactly the fixed 5/6/5 channel quantization, not geometry or color
placement differences. This does not claim analog LCD color. The
original artifact-only gate still independently decoded all 1,024
tile pixels and checked the 129,024 oracle pixels, with original
ROM and reference hashes unchanged. The pinned native core, RPM
and generated builds were removed after verification.

The actual birdOS source-built core, display panel, device latency,
sprite overflow/ordering/windows and other untested combinations
remain separate. No BIOS, real data, save operations, actual device
or emulator source changes.
