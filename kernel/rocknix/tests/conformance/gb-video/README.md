# CA2a — Game Boy and Color video witnesses

**Verified, host fixture only.** Four original monochrome/color cartridges and
independently calculated pictures. Not an emulator result or a handheld test.
No game, game asset, boot ROM, save, BIOS or third-party tool download is used.
The ROM header's published cartridge-identification constant is just the fixed
hardware header field, not a boot ROM. The source itself emits the small SM83
instruction subset and fixes the checksums; it needs only Python 3, so no
unavailable assembler or unreviewed tool participates in the build.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-gb-video.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-gb-video.py --fixture-only --output /tmp/bird-gb-video-a
python3 -B kernel/rocknix/tests/test-conformance-gb-video.py --fixture-only --output /tmp/bird-gb-video-b
diff -r /tmp/bird-gb-video-a /tmp/bird-gb-video-b
```

The output directory must be new. The eight generated files are not checked
in. All four headers and global checksums, 2,048 individual encoded tile
pixels, 92,160 independent expected raster pixels, and the format-adapter
samples pass. Two different output directories generated after a one-second
interval were byte-identical. The expected full RGB raster SHA-256 and ROM
SHA-256 for each cartridge are in the test, not learned from an emulator.

When an approved exact pinned GB/CGB libretro core is available:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gb-video.py --core /path/to/pinned/core.so --core-sha256 SHA256
```

Absent the explicitly supplied core and its SHA-256, default entrypoint
returns 77 after verifying fixtures. For CGB exact RGB comparisons use the
core's uncorrected palette setting (if needed, supply its documented
`--option KEY=VALUE`); do not fit the expected result to core output.
The DMG comparison checks the four distinct ordered shade indices, not an
individual LCD's spectral tint. It does not normalize CGB colors. The optional
adapter supports public libretro RGB565, 0RGB1555 and XRGB8888 video callbacks
and duplicated output frames. It runs a fresh process for each cartridge in
each of two trials, no input, isolated working directories, no BIOS requested,
and compares each pixel in the last eight frames after 120 frames' startup by
default. A difference reports the first mismatching coordinate and colors;
it does not patch a core. Native replay and real-device output are **not**
verified here: no independently prepared pinned core executable was present.
This is a test harness, not an emulator implementation.

## Scene contract

| Case | DMG/CGB | BG/window address mode | Sprite mode |
|---|---|---|---|
| dmg-u8 | DMG | $8000 unsigned | 8×8 |
| dmg-s16 | DMG | $9000 signed origin | 8×16 |
| cgb-u8 | CGB | $8000 unsigned | 8×8 |
| cgb-s16 | CGB | $9000 signed origin | 8×16 |

The four analytic backgrounds use asymmetric 2-bit shapes in 32×32 maps.
The viewport starts near the bottom-right of the 256×256 map, crosses both
edges, and a normal HBlank write after scanline 71 changes horizontal scroll
from 247 to 11 for line 72 onward. A VBlank write restores the upper scroll.
An independent window starts at screen (101,90), with its own map.
Five moving-object samples test transparent index zero, both DMG palettes,
four CGB palettes, bank 1, horizontal and vertical flips, clipping, overlapping
priority and BG/OBJ priority. In 8×16 mode an odd tile number tests selection
of the even/odd pair and object-wide vertical flip. CGB map attributes select
banks, palettes, both flips and priority. Bank 1 and signed-mode art differ
from the regular object tile data to expose accidental address reuse.

Only ordinary register accesses are used: DI at entry, display disabled
during VBlank before writing VRAM and OAM, palettes and register setup, then
ordinary HBlank and VBlank scroll writes. The oracle calculates a pixel's
scene coordinates, tile and attributes from equations independently of
the ROM bytes; palette values are exact endpoint RGB colors. In DMG the
oracle records relative shade indices as canonical gray.

This first video group is not exhaustive: LCD layer disable switches,
alternative BG/window map selection, the 10-objects-per-line selection and
priority limit, CGB LCDC.0 master priority off, edge-case window timing,
all other midline register transitions, frame-cycle accuracy and SGB border
output remain untested. Audio, controls, save memory and state roundtrip
are separate CA2 tasks. No H700 GPU/panel latency or emulator throughput claim.

## Public references consulted 2027-01-02

- [Cartridge header](https://github.com/gbdev/pandocs/blob/master/src/The_Cartridge_Header.md)
- [LCD control](https://github.com/gbdev/pandocs/blob/master/src/LCDC.md)
- [Tile storage](https://github.com/gbdev/pandocs/blob/master/src/Tile_Data.md)
- [Tile maps and CGB priority](https://github.com/gbdev/pandocs/blob/master/src/Tile_Maps.md)
- [OAM and object priority](https://github.com/gbdev/pandocs/blob/master/src/OAM.md)
- [Palettes](https://github.com/gbdev/pandocs/blob/master/src/Palettes.md)
- [Scrolling](https://github.com/gbdev/pandocs/blob/master/src/Scrolling.md)
- [Window](https://github.com/gbdev/pandocs/blob/master/src/Window.md)
- [Safe video-memory access](https://github.com/gbdev/pandocs/blob/master/src/Accessing_VRAM_and_OAM.md)
- [SM83 instruction reference](https://rgbds.gbdev.io/docs/gbz80.7)
- [Public libretro ABI](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h)

These specifications are citations only; no third-party program or asset is
copied into the project.

## Additional native host stand-in, 2027-01-02

Debian [Gambatte package](https://packages.debian.org/trixie/amd64/libretro-gambatte/download)
`0.5.0+git20160522+dfsg1-3` (GPL-2 main implementation, package copyright),
not the birdOS pinned build. The filename and SHA-256 came from the existing
verified Debian package index. Fetch/extract only in disposable scratch:

```sh
curl --fail --location --output gambatte.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-gambatte/libretro-gambatte_0.5.0+git20160522+dfsg1-3_amd64.deb'
echo 'a9985f705fdc1ad969559ec14c124a8741f43bda058b7ff7027c2affeee789a0  gambatte.deb' | sha256sum -c
dpkg-deb -x gambatte.deb gambatte
python3 -B kernel/rocknix/tests/test-conformance-gb-video.py --core gambatte/usr/lib/x86_64-linux-gnu/libretro/gambatte_libretro.so --core-sha256 8ac3c44125fc1fe44ec47a5521013af2a06532ae735bb57715981870102a6d26 --option gambatte_gb_colorization=disabled --option gambatte_gbc_color_correction=disabled --palette-classes
```

This separate class-placement gate passed 1,474,560 pixel comparisons over
four cartridges, two fresh processes per cartridge and eight stable frames
per process. DMG uses its original canonical shade check; CGB requires a
consistent one-to-one mapping of expected color classes to actual colors across
frames and both runs of each cartridge. The original default strict CGB RGB
check remains unchanged and **did not pass** on this stand-in: first CGB pixel
(1,0) was (255,251,255) rather than (255,255,255). This is not yet an established
core bug or hardware color measurement; packed output quantization and palette
conversion remain separate. No emulator implementation was modified.
