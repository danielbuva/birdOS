# CA6a — SMS and Game Gear Mode 4 picture witness

**Host / analysis, not a handheld or emulator run.** This is an original
diagnostic cartridge generator, not a game or a copy of another ROM. No Sega
BIOS, commercial game, emulator sources, external assembler, or other
third-party file is used. Python's standard library emits the small Z80
program from explicitly listed opcodes and constructs the expected RGB24
picture separately, so the build recipe is pinned with the test source.
There are four 32 KiB cartridges: SMS and GG, with 8×8 and 8×16 sprites.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca6-video.py
python3 -B kernel/rocknix/tests/test-conformance-ca6-video.py --out /tmp/ca6-video
```

The result is four cartridges and four PPM reference images. Don't commit
generated files. The test independently decodes the fixture's tile words,
planar tile bytes, sprite and color entries, checks the official header and
checksum, and compares deterministic SHA-256s of each cartridge and RGB
reference. Across the four scenes, 144,384 expected pixels and 4,096 tile
pixels, 3,584 name table words, 128 palette entries, and the six sprites per
scene are checked. Those are host calculations rather than rendered frames.

## Scene and expected result

The program initializes the VDP with the display off, from a cartridge
reset vector, and uses Mode 4's 192-line arrangement. Eleven register
values and explicit VRAM / CRAM uploads establish 16 original patterns,
the full 32×28 background plane, 2 color banks, and 6 sprites. The
background scrolls right by 13 and up by 11 pixels. The leftmost 8 SMS
pixels are intentionally masked to avoid the hardware fine-scroll edge.
The Game Gear shows the central 160×144 rectangle at (48,24), not a
rescaled SMS frame.

Both name-table flip bits vary; palette and foreground-priority bits vary
independently. Two sprites overlap in the interior; other sprites exercise
background priority, transparent index 0, and the GG crop. For 8×16,
even-numbered tile IDs supply two vertically adjacent tiles. The RGB oracle
is a separate function in screen coordinates, without reading the generated
Z80 or VRAM table bytes. It inverts the two scroll displacements, identifies
the background color and priority, overlays the first nontransparent sprite
sample only where permitted, and evaluates one of 8 RGB cube vertices
(using minimum/maximum DAC values, avoiding intermediate conversion
rounding). The generated PPM files provide plain displayable expected
images.

## Primary hardware sources and ambiguity

- [Sega Mk3 Hardware Reference Manual Rev 1](https://www.shadow-eclipse.net/tipus_manuals/consoles/sega/Sega%20Master%20System%203%20Manual.pdf)
  pp. 5–18 for the Mode 4 name table, SAT, color RAM, VDP access and timing,
  and register layout; memory/ROM format later in the same manual. This is
  an archival mirror of the manufacturer document.
- [Sega Game Gear official development manual](https://www.smspower.org/Development/GGOfficialDocs)
  for the 160×144 visible region, 12-bit palette and scroll registers.
- [Zilog Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf)
  for the machine code and transfer-loop instruction encoding.
- The Mk3 manual describes horizontal scroll direction and overlapping
  sprite ordering differently to later hardware documentation. The oracle
  chooses rightward displacement per the GG official manual and lower SAT
  entry priority per the hardware-tested
  [sprite documentation](https://www.smspower.org/Development/Sprites).
  These two behaviors should be confirmed on matched hardware if a
  provider's result differs; the difference is not automatically a bug.

## External replay

No permitted installed pinned SMS/GG emulator executable was available
for this cloud run. To check a provider without depending on its private
implementation, boot each generated cartridge, let its static picture
settle, capture the unscaled native active image as tightly packed RGB24
(row-major top-to-bottom), and name the files
`mode4-8-sms.rgb`, `mode4-16-sms.rgb`, `mode4-8-gg.rgb`, and
`mode4-16-gg.rgb`. Disable borders, shaders, filters and scaling.
Run the same test with `--actual-dir DIRECTORY`. It compares every
pixel and reports any disagreement. The test does not itself launch
a core or establish the provenance of imported captures.
Use both cold starts, and record the actual provider pin, video geometry,
and whether a complete native active image was available.

This covers static Mode 4 192-line video only. Still open: mode 0–3
legacy VDP modes, 224/240-line SMS modes (where supported), sprite zoom,
line-limit/overflow timing, raster changes, every sound channel, controls,
battery-backed memory, state round-trip and timing tests. Actual core
execution, overlay/scale behavior and device display timing remain
unverified.
