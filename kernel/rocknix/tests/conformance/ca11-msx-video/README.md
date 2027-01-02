# CA11b — MSX1 original static VDP witness

**Host fixture and independent CPU stand-in only.** Six original 16 KiB
linear MSX cartridges (page 1, $4000–$7fff) have the MSX mandatory `AB`
header, initialization address $4010, no BASIC statement/device/text entry
and zero reserved bytes. The source-local encoder produces original Z80
instructions. No BIOS, BASIC ROM, game, commercial data or save is included.

The cartridge takes over the screen at INIT, disables interrupts, reads the
two documented MAIN-ROM metadata addresses $0006 and $0007 to select the
read/write VDP ports and their corresponding command ports, blanks display,
writes tables, and enables the stable frame with interrupts still disabled.
The test stops at HALT; the cartridge deliberately remains on its scene.
The direct-entry CPU witness supplies **two synthetic port descriptor
bytes**, both $98, not any BIOS instruction or image. It verifies both
descriptors were read. No BIOS call or slot selection is executed.

The video logic reuses the existing [CA11a TMS9918A independent
coordinate oracle and table generator](../ca11-coleco-video/README.md);
only the cartridge-specific startup and port writes differ, which avoids
a second copy of the same chip's static raster rules. The existing CPU
adapter was generalized for MSX memory page, descriptor bytes and VDP
ports while preserving its default ColecoVision contract.

| Scene | Logical raster | Coverage |
|---|---|---|
| Graphics I (SCREEN 1 class) | 256×192 | Shared tile-group color, 8×8 sprites |
| Graphics I mag | 256×192 | 2× sprite magnification |
| Graphics II (SCREEN 2 class) | 256×192 | Three pattern/color bands, 16×16 sprites |
| Graphics II mag | 256×192 | 2× 16×16 sprites |
| Multicolor (SCREEN 3 class) | 256×192 | 4×4 color blocks, magnified sprites |
| Text (40-column SCREEN 0 class) | 240×192 | 6×8 cells, foreground/backdrop, no sprites; border excluded |

Transparent pixels and overlapping sprite priority, left clipping and
nonzero backdrop use the same independent analytic reference as CA11a.
No MSX2/VDP9938 or newer features, scroll, raster timing, status flags,
collision, input, audio, save memory, state round trip, or analog output
claim. The TMS9918A has no general hardware scroll registers; this is
static active-area video only.

## Reproduce

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-video.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-video.py --fixture-only --out /tmp/msx-original-scenes
```

Optional output directory must not exist; receives six .rom and six
binary `P5\nWIDTH HEIGHT\n15\n` palette-index PGMs. Optional
`--actual-dir DIR` compares externally supplied exact logical palette-index
PGMs by scene name, does not infer capture provenance. Without a chosen CPU/external
capture, the default returns 77 after fixture checks; explicit
`--fixture-only` returns 0.

Optional direct CPU witness uses the same exact freely licensed Debian
Z80Ex native stand-in (not an MSX emulator) as
[CA11a](../ca11-coleco-video/README.md), with identical package SHA-256 and
library SHA. Download and extract in disposable scratch only:

```sh
curl --fail --location --output z80ex.deb 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
echo 'fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829  z80ex.deb' | sha256sum -c
dpkg-deb -x z80ex.deb z80ex
```

From the repository root, set LIB to the extracted absolute
`usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21` path:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-video.py --z80ex "$LIB" --z80ex-sha256 788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4
```

## Evidence (Jan 2, 2027, cloud host only)

Two independent processes, separate generated output directories, all
12 ROM/reference output files byte-identical; six original cartridge
initializations per process, each executed by the exact SHA-pinned native
CPU to HALT with both descriptor reads. Each iteration matched all
eight final register bytes, all 16,384 final VRAM bytes per scene, and
48,512 VDP data writes across all six scenes; the independently derived
analytic raster matched 291,840 decoded palette-index pixels per process
(583,680 across two runs). The baseline ColecoVision test also passed all
six CPU witnesses (48,512 data writes, 291,840 pixels) after adapter
generalization. No full MSX core or freely legal matching BIOS executable
was acquired. No emulator/build/hardware timing claim.

## Primary public references

- [ASCII/MSX Technical Data Book](https://download.file-hunter.com/Manuals/msx_technical_data_book.pdf#page=165),
  MSX BASIC cartridge initialization header and page mapping (documentation only).
- [ASCII MSX2 Technical Handbook, chapter 5](https://konamiman.github.io/MSX2-Technical-Handbook/md/Chapter5b.html),
  cartridge header description; [chapter 4](https://konamiman.github.io/MSX2-Technical-Handbook/md/Chapter4a.html),
  MAIN-ROM $0006/$0007 VDP port descriptors; [appendix 6](https://konamiman.github.io/MSX2-Technical-Handbook/md/Appendix6.html),
  VDP I/O map.
- Texas Instruments [TMS9918A/9928A/9929A VDP data manual, Nov 1982](https://www.bitsavers.org/components/ti/TMS9900/TMS9918A_TMS9928A_TMS9929A_Video_Display_Processors_Data_Manual_Nov82.pdf),
  sections 2.2/2.4/3.3, common four static modes, sprite and color rules.
- Zilog [Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf), ordinary documented opcodes.
