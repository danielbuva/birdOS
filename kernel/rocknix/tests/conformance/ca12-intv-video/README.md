# CA12b — original Intellivision static STIC witnesses

Four original CP1610 16-bit cartridges use 4,096 words of ROM mapped at
`$5000-$5FFF`, no expansion hardware, no game SRAM, no commercial ROM,
EXEC, GROM or BIOS bytes. Public cartridge header/interrupt ABI only:
the main code writes the 240 BACKTAB words, then a short initial VBlank
handler programs display mode, colors, object registers and all 32 GRAM
rows, changes the handler pointer, and subsequent interrupts only strobe
the active display. The original source-local word emitter is auditable
from the CP1610 opcode documentation; no installed external CP1610
assembler was available. The reference decoder checks the emitted
header, straight-line setup store sequence and ISR ordering rather than
pretending to execute a full CPU, BIOS or cycle-accurate STIC.

| Cartridge | Independent expected scene |
|---|---|
| fgbg | Four asymmetric original GRAM patterns; all eight foreground and sixteen background color indices |
| colorstack | Four patterns, all sixteen foreground indices, cyclic four-entry stack advanced before cards at columns 0/5/10/15 |
| squares | Intermix normal GRAM cards and four-quadrant colored squares, exercising color 7 as current stack background, including the split high bit of bottom-right quadrant; squares do not advance stack |
| mob | FGBG background; front 2x-width/horizontally flipped GRAM MOB and separate vertically flipped behind-background MOB, both at one logical pixel per vertical row |

The independent analytic raster is 159x96 logical color indices; it
calculates each coordinate directly from the scene geometry, not from
the emitter or any core. The separate structural decoder reads the
generated cartridge's writes and applies the documented field layouts
to reconstruct the 159x96 picture. The final column of the 160-cell-wide
logical grid is excluded according to the AY-3-8900-1's 159 visible
pixels. Neither source decoder nor native palette-class comparison
asserts an analog color transfer curve, exact RGB values or timing.

## Public source facts

- [General Instrument 1980 microelectronics catalog, AY-3-8900/8900-1, p. 5-10](https://www.bitsavers.org/components/gi/_dataBooks/1980_GI_Microelectronics_Data_Catalog.pdf#page=191)
  describes the 12x20 matrix and 7-pixel last column.
- [Intellivision Wiki STIC](https://wiki.intellivision.us/index.php/STIC),
  [the explicit FGBG word diagram](https://wiki.intellivision.us/images/4/46/Stic_fgbg_word.png),
  [color stack GRAM word](https://wiki.intellivision.us/images/e/e8/Stic_color_stack_gram.png),
  [colored squares word](https://wiki.intellivision.us/images/a/a3/Stic_colored_squares.png),
  [BACKTAB](https://wiki.intellivision.us/index.php/BACKTAB),
  [GRAM](https://wiki.intellivision.us/index.php/GRAM) document the
  register modes, addresses, field mapping and tile/square behavior.
- [CP1610](https://wiki.intellivision.us/index.php/CP1610), with its
  link to the GI instruction set reference; explicit
  [MVII](https://wiki.intellivision.us/index.php/MVII),
  [MVO](https://wiki.intellivision.us/index.php/MVO),
  [MOVR](https://wiki.intellivision.us/index.php/MOVR),
  [Branch](https://wiki.intellivision.us/index.php/Branch)
  opcode fields and [Introducing Interrupts](https://wiki.intellivision.us/index.php/Introducing_Interrupts)
  for public cartridge header/handler ABI and display strobe.
- [IntyBASIC author's manual](https://raw.githubusercontent.com/nanochess/IntyBASIC/master/manual.txt)
  documents MOB attribute and scale encodings. Its FGBG background
  high-bit ordering is inconsistent with the STIC diagram (the latter
  connects BACKTAB bit 13 to background bit 2, bit 12 to background bit
  3). The initial fixture followed the manual, so native color classes
  conflicted in FGBG and MOB scenes. We independently inspected the
  explicit hardware-bit diagram and corrected the fixture encoder and
  reference field decoder; the analytic picture oracle was unchanged.
  This is a documentation discrepancy, not evidence of an emulator bug.
- [Intellicart manual, mapping example](https://pub.intvprime.com/ba4ef/ie/Hardware-Components/Intellicart/Intellicart-Manual.pdf#page=12)
  defines the corresponding BIN+CFG map. No firmware image was obtained.

## Host artifact gate

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-intv-video.py --fixture-only
```

Jan 2 2027: four separate cartridge pairs and companion mapping/PGM
files produced by two fresh Python invocations in independent folders
were byte-identical (12 file pairs). **61,056 decoded exact logical
pixels from 1,184 setup stores**. Source only is retained; generated
artifacts are removed. Optionally use `--output` to a new empty path;
`--observed` compares explicitly supplied 159x96 logical-index PGM
captures, provenance to be recorded separately.

## Actual freely licensed host stand-in

[ivemu 0.1.2 upstream release, fb9c08d](https://github.com/emuforge/ivemu/releases/tag/0.1.2)
is MPL-2.0 with its own [original EXEC/GROM replacement](https://emuforge.org/emulators/ivemu/docs/how-it-was-made/).
The project's published builds exclude developer-only original firmware
support; no EXEC/GROM download or commercial IPL is required. Native
release asset and extracted core SHA-256 pinned here, not birdOS's
emulator pin. This is independent host evidence, **not** a birdOS-core
or handheld hardware claim. Only download to disposable scratch;
extract only the core, not the installation script.

```sh
# Run in a new temporary directory.
curl --fail --location --output ivemu.zip 'https://github.com/emuforge/ivemu/releases/download/0.1.2/ivemu-x86_64-linux-libretro.zip'
echo '8beb6e41b999b879dd7a81bc85ebf9d41adf6c9e45712bbcde92b0e9c87e960e  ivemu.zip' | sha256sum -c
unzip -j ivemu.zip ivemu_libretro.so
# Run from the birdOS working tree, adjusting the core path to its extracted location.
python3 -B kernel/rocknix/tests/test-conformance-ca12-intv-video.py --core /path/to/ivemu_libretro.so --core-sha256 af2a2c8396986e0d0acf8ec2bb377d08587d486daaab6a87802226f49bdf926e
```

The exact public frame geometry is documented at
[ivemu STIC](https://emuforge.org/emulators/ivemu/docs/hw/stic/):
352x224, 16-pixel border, 320x192 active. The adapter checks XRGB8888
geometry and all four doubled samples for each of the independently
expected 159x96 logical points, using a *single* bijection between
the 16 expected hardware color indices and actual native RGB values,
shared across all scenes, frames and both initialization cycles.
Last four frames of 240 runs per initialization were byte-identical.
Jan 2 2027 actual native stand-in: **488,448 logical placements and
1,953,792 doubled physical pixel samples** match (4 scenes × 2
initializations × 4 late frames); all 16 color classes distinct.
No downloaded core or generated image remains in Git.

Default without explicit core or observed independent captures exits
77 after the successful host-artifact gate; `--fixture-only` exits 0.
Native full scope still limited: no smooth scroll, border extension,
MOB 16-row/other vertical scaling, overlap/interaction, NTSC/PAL
timing, controller, audio or save state claim. Commercial original
firmware and matched birdOS core/device validation remain outside this
test.
