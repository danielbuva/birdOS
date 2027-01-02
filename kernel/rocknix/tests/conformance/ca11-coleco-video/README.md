# CA11a — ColecoVision static video witnesses

**Host fixture and independent CPU stand-in only.** Six original 32 KiB linear
cartridges exercise the TMS9918A without a commercial game, firmware or BIOS.
The source-local Python encoder emits only ordinary documented Z80 opcodes,
uses the direct-start cartridge header, blanks the display, initializes the
VDP control registers and tables, then enables the stable picture. It keeps
interrupts off and halts. All geometry and pattern data are original; the
cartridges and reference index images may be freely reused under CC0.
The expected image is derived by coordinates in `oracle.py`, independently
of the assembled bytes and of the VDP table decoder.

| Scene | Logical active raster | Coverage |
|---|---|---|
| Graphics I | 256×192 | 8×8 tiles, shared group colours, 8×8 sprites |
| Graphics I mag | 256×192 | same with 2× sprite magnification |
| Graphics II | 256×192 | separate pattern and per-row colour tables for all three 64-row bands, 16×16 sprites |
| Graphics II mag | 256×192 | same with 2× sprite magnification |
| Multicolor | 256×192 | 4×4 colour blocks, row-dependent pattern pair, magnified sprites |
| Text | 240×192 | 40×24 six-pixel columns, two colours, no sprites; excludes border |

Sprites in the non-text scenes include overlapping opaque/transparent bits,
priority by table ordering, early-clock left clipping, and transparent colour
zero. The background also includes colour zero and a nonzero backdrop. Scroll
and tile flipping are not native VDP registers here; no dynamic updates, fifth
sprite status, collision, raster interrupts, timing, external video or analog
colour curve are claimed. Text reference uses only the 240 active columns to
avoid imposing a border crop. PGM values are logical 0–15 palette indices,
not RGB or luminance measurements.

## Reproduce

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-video.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-video.py --fixture-only --out /tmp/coleco-original-scenes
```

Each invocation checks register and tile-table interpretation against the
analytical raster. The optional output directory must not exist; it receives
six `.col` cartridges and six `.pgm` references. Without a chosen witness the
default runs fixture checks and returns 77 to make missing actual execution
visible. A separate capture path can be checked with `--actual-dir DIR`: each
`<scene>.pgm` must contain the exact `P5\nWIDTH HEIGHT\n15\n` header followed
by one byte per logical colour index. Independent capture and colour mapping
are the caller's responsibility, and the command does not infer provenance.

### Actual CPU replay, no BIOS

The optional adapter invokes a native Z80Ex CPU through its public C API,
starting the processor at the entry from the original cartridge header. The
limited VDP write-port receiver only records the eight registers and 16 KiB
VRAM, then `decode` interprets the final table bytes. It is an ordinary positive
write witness, not an implementation of complete console hardware.

Exact freely licensed Debian x86_64 Z80Ex package **1.1.21-2+b2**, GPL-2.0-or-later
per its packaged copyright, source `z80ex_1.1.21-2`; the SHA-256 matches the
[official Debian download listing](https://packages.debian.org/trixie/amd64/libz80ex1/download).
See the [source and license links](https://packages.debian.org/trixie/libz80ex1).
Download only to disposable scratch; no binary belongs in Git:

```sh
curl --fail --location --output z80ex.deb 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
printf '%s  %s\n' fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829 z80ex.deb | sha256sum -c
dpkg-deb -x z80ex.deb z80ex
```

From the repository root (set `LIB` to the extracted absolute library path):

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-video.py --z80ex "$LIB" --z80ex-sha256 788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4
```

The exact tested library was `usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21`.
Two independent process runs with distinct generated output directories,
January 2, 2027: all twelve output files (six ROMs and six reference images)
matched byte-for-byte. Per run the six real CPU initializations executed the
original instructions, produced 48,512 VDP data writes and matched every
register and VRAM byte of the generated fixture. Decoded output matched all
291,840 logical pixels independently in each run (583,680 over both). The
fixture-only test passed; default no-CPU run correctly skipped (77).

This doesn't verify birdOS's pinned emulator, VDP behaviour or physical
ColecoVision startup. No approved full-core executable or freely legal
ColecoVision BIOS input was available. No full emulator, actual HDMI/display,
controller, PSG, save, state, or hardware timing claim. Dynamic rendering and
MSX-specific cartridges remain open. The original encoder and analytic oracle
can be reused against any future matched full-core execution.

## Public references

- Texas Instruments, [TMS9918A/9928A/9929A Video Display Processors Data Manual (November 1982)](https://www.bitsavers.org/components/ti/TMS9900/TMS9918A_TMS9928A_TMS9929A_Video_Display_Processors_Data_Manual_Nov82.pdf), sections 2.2, 2.4 and 3.3: register commands, table layout, graphics/text/multicolor patterns, sprites and color semantics.
- Coleco, [ADAM Technical Reference Manual](https://www.colecovisionadam.com/Coleco/adam/Documents/Manual/Coleco_ADAM_Technical_Reference_Manual.pdf), CPU board section 1.1 and VDP section 1.2 (PDF pp. 32–33): 16 KiB video memory and BE/BF port assignments.
- [ColecoVision Coding Guide, pages 182–186](https://cdn.hackaday.io/files/1959548383695936/COLECOVISION%20CODING%20GUIDE.pdf#page=193), technical-manual-derived cartridge address/header and I/O-map tables; no BIOS listing or code taken.
- Zilog, [Z80 CPU user manual UM0080](https://www.zilog.com/docs/z80/um0080.pdf), instruction and I/O reference.
