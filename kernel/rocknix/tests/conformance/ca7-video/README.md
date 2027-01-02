# CA7a — original PC Engine active-picture witnesses

**Initial host / fixture evidence.** The fixture-only gate uses no emulator, physical console, birdOS image,
CD system card, commercial game or firmware was used. The source-local Python
emitter is CC0; every ROM byte and pixel is generated. The 32 KiB HuCards are
headerless, start in bank zero, use MPR0 for I/O and MPR1 for work RAM, set up
VCE colors and VDC tables with ordinary completed TIA transfers, and then
remain in an idle loop. No external assembler or downloaded binary is needed.

## Contract

Both scenes have a nominal 256×224 active area (the VDC width/height registers
are set to 32 tiles / 224 lines). They vary the tile palette, exercise all
four bit planes, use the ordinary color-zero background rule, and layer two
separated 16×16 sprites: a foreground sprite and a background-priority sprite
flipped in both axes. The latter is visible where the background has color
zero. Zero-colored sprite pixels are transparent. The 32×32 scene uses zero
scroll; the 64×32 scene uses (499,243), crossing both virtual screen edges.

- `build.py` emits CPU setup, VDC/VCE data blocks, and original HuCards.
- `oracle.py` computes the picture directly from screen coordinates and
  mathematical color rules; it neither loads the ROM nor imports the emitter.
- `check.py` independently inspects the actual instruction stream and transfer
  payloads, decodes their table words, and checks the resulting static scene
  against that direct picture. This checks the ROM artifact, not a CPU or VDC
  implementation. In particular it is **not** a cycle-accurate simulation.
- The PGM image is the exact packed native nine-bit GRB **color value** at each
  active pixel, not the palette address. It is P5, 256×224, maxval 511, each
  sample a two-byte big-endian integer. The PPM companion is only a visualization
  using rounded linear expansion of the three 3-bit channels.

Run:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca7-video.py --build-only
```

This independently generates each scene twice in separate processes and
directories, compares all six files byte for byte, and checks 114,688 active
pixel color values against the geometry oracle. For integration, provide a
new output directory with `--out /tmp/pce-original`. To compare actual frames,
capture the settled active area after at least two vertical blanks with an
approved pinned emulator/physical test facility and convert its **native**
color codes (not filtered display RGB) to the PGM representation described
above. Save the two named files `map32.pgm` and `map64-scroll.pgm` in the
capture directory, then use `--captures DIR`. The comparison does not
rescale, autocrop, match tolerances or claim analog RGB equivalence. The
caller must record the approved capture tool, game-core version/hash, and
how the active region was obtained. No such approved native-code capture
facility was present in the initial run; default returns explicit skip 77 after
the host checks. The [separate native host replay](native-mednafen.md)
now verifies the original scenes through a source-derived active window and
strict digital-color classes on an exact Debian stand-in (not a native-color
PGM capture or birdOS-matched build).

## Observed 2027-01-02 cloud host

Python 3.12.16, two deterministic 32,768-byte ROMs and equal oracle/decoded
payload pictures:

| scene | ROM SHA-256 | native-color PGM SHA-256 |
|---|---|---|
| map32 | 8aa51e39617c3eb77c566af26ce00fea8f9097af49c9d912802ff96e12d271be | 65d0e7e5bd2dd857471d6bc58e1c3b4d02a752823aacbe0304109ca7a3471b8d |
| map64-scroll | bdeb82ea61d2c7db9b44e0ebd105988ad1d6b51dc04b6939badea12631dcd2a2 | 458c916d1ca836b4da964045b6635b9de7861131ea65d43f12ead9e7794a35ee |

Still open: actual reset and runtime behavior, real display positioning and
raster changes, other display widths/clock ratios, 32-height/64-height BAT,
other sprite sizes, overlap/overflow, SATB timing, every PSG channel, controls,
save memory and state roundtrip. SuperGrafx dual VDC, CD expansion and analog
color are not represented. These are two initial video cases, not completion
of CA7.

## Sources

Register and memory formats derive from Hudson's HuC6280 Hardware/Software,
HuC6270 CMOS Video Display Controller, and HuC6260 CMOS Video Color Encoder
manuals, listed in the [public manufacturer-document mirror](https://github.com/langel/pce-dev-kit/tree/main/documents/official).
The [HuC6260 manual transcript](https://www.scribd.com/document/942023441/HuC6260-CMOS-Video-Color-Encoder-Manual)
sections 2.1 and 2.2 specify the GRB bits, 512 entries and address increment
after the high byte. The [CPU hardware manual mirror](https://github.com/MiSTer-devel/TurboGrafx16_MiSTer/blob/master/docs/HuC6280%20-%20CMOS%208-bit%20Microprocessor%20Hardware%20Manual.pdf)
covers the MPR layout. [HuDK developer VDC documentation](https://blockos.github.io/HuDK/doc/files/docs/vdc-txt.html)
and public [VDC register reference](https://github.com/drhelius/Geargrafx/blob/main/skills/geargrafx-debugging/references/huc6270_vdc.md)
sections 11–14 cross-check BAT, CG and SATB assignment and the VDC programming
sequence. [PC Engine CPU hardware developer reference](https://www.magicengine.com/mkit/doc_hard_cpu.html)
cross-checks ordinary mapping and I/O. No third-party files are included.
