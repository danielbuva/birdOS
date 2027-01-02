# CA9a: WonderSwan and WonderSwan Color digital video scene

**Verified host artifact only — January 2, 2027.** Original CC0-1.0 assembly,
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
