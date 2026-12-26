# PC-88 and Sharp X1 original disk diagnostic candidates

**Verified host; no physical hardware.** Both pinned native libretro cores
loaded the original disks and passed controlled picture/audio/input tests.
The source contract and precise host results follow.

Run `python3 tools/cloud/core-tests/z80-disks.py OUTPUT_DIR`. The generator
emits two 348,848-byte read-only 2D D88 images (40 cylinders × 2 heads × 16
256-byte sectors), checks every track pointer, CHRN/count/status/size and
payload, and reports the hashes. Two independent emissions compared exactly.
No existing program, firmware, font, binary asset, disk template, external
assembler, or external BIOS is included in the output. All code is original.
The emulators supply their own fallback firmware, if run without BIOS files.

## PC-8801, QUASI88

Pinned source
[quasi88-libretro f1a4c794db12206c8b399e95b3a4285ca3a05443](https://github.com/libretro/quasi88-libretro/tree/f1a4c794db12206c8b399e95b3a4285ca3a05443).

- `src/LIBRETRO/libretro.c` loads built-in N88 and sub-CPU pseudo BIOS when
  external BIOS files do not exist; use an empty system directory and
  `q88_basic_mode=N88 V2`, not N-BASIC.
- `src/LIBRETRO/pseudo_bios.h`: the boot path at N88 address 0x009a
  configures disk PIO, then requests one 256-byte sector from track zero,
  sector one into C000. Its read subroutine at 0x369a increments HL while
  reading, then decrements H before return; the path performs an indirect
  jump to HL (C000). This is source-disassembly analysis of the existing
  emulator's built-in firmware, not a verified boot. Nothing from it is copied
  into these disks.
- Our first-sector payload relocates execution to 9000, keeps its stack below
  C000, then selects the three isolated graphics banks at ports 5C–5E. It
  establishes 200-line color graphics mode, palette and text overlay
  suppression (`src/pc88main.c`, `src/screen.h`). Byte pattern fills produce a
  four-color stripe mosaic independent of fonts. Port 40 bit 5 starts the
  standard machine beep (`src/snddrv/quasi88/beep.c`).
- Player 1 libretro A is X, keyboard scan port 5 bit 0 active-low
  (`src/LIBRETRO/libretro.c`, `src/keyboard.c`). First press changes three
  palette entries and stops the beep. The transition is latched.

## Sharp X1, X Millennium

Pinned source
[xmil-libretro b04001664e6f2620e04bc5408b3decda4a185f54](https://github.com/libretro/xmil-libretro/tree/b04001664e6f2620e04bc5408b3decda4a185f54).

- `io/memio.c` initializes memory from the 575-byte built-in IPL
  (`io/defipl.res`), replacing it only if an external IPL file is found.
  Use an empty system directory, `X1_ROMTYPE=X1`, `X1_BOOTMEDIA=2D`,
  `X1_BTN_MODE=OFF`, `X1_BTN_RAPID=OFF`.
- Built-in IPL source disassembly: first logical sector is read to FE00;
  header checker at 0x0192 tests type byte 1 and extension prefix Sys at
  0x0E. Bootstrap at 0x01ba reads size (0x12), load address (0x14),
  entry address (0x16) and starting logical sector (0x1E). It rounds length
  up to 256-byte sectors, reads that count to the load address, disables ROM
  mapping via port 1E00 and jumps to entry. The candidate places its original
  program at logical sector 1 (C0/H0/R2), length under 256 bytes,
  load and entry 8000. This is source-disassembly analysis, not a boot claim.
- The payload clears the IPL text and fills the original graphics planes
  at 4000–7FFF, 8000–BFFF, C000–FFFF I/O, as wired by
  `io/iocore.c` and `io/vramio.c`; no font required. It inherits the IPL
  display timing and reset palette. A PSG tone from channel A uses
  `io/sndboard.c` (register port 1Cxx, data port 1Bxx). With default
  unreversed nonrapid controls, PSG register 14 bit 6 active-low is joystick
  A, as wired in `libretro/joymng.c`. First press fills the green plane and
  changes the tone period, then latches.

## Verification criteria

A changing screen alone is not proof of our diagnostic executing: the IPL
itself draws text while booting. Capture a stable patterned frame after
loading, confirm nonzero diagnostic audio, inject A after the pattern and
tone are stable, verify the latched changed pattern plus audio difference.
The following host runs use each emulator with its fallback BIOS instead of
retrieving a commercial image, and meet these criteria. This candidate
does not measure CPU timing, audio pitch accuracy or hardware performance;
it has no save/write and cannot validate other games or FDC behavior.

## Verified host run: QUASI88 (GCC/G++ 14.2.0, x86-64)

Built exact pin with `make -j2 platform=unix CC=gcc CXX=g++`. Generated
`bird-pc88.d88` SHA256
`ac02ee607aea36120f795c841d9862592b0e1af7c1761cf3afe101d71761877b`.
Unconfigured `core-try.py` (900 frames, empty SYS) loaded and reported first
sound at frame 31 and 2 sampled colors at frame 880; its 4-pixel sampling
does not count all stripe colors and it mixes Start/A inputs.

The option-aware paired `probe.py` runs used 900 frames, A at frame 600 for
30 frames, no Start pulses. Options: `q88_basic_mode=N88 V2`,
`q88_cpu_clock=4`, `q88_sub_cpu_mode=0`, `q88_use_fdc_wait=enabled`,
`q88_sound_board=OPNA`. Fresh system/asset/current-working directories
contained no firmware (content directory contained only original D88s).
Both runs loaded and returned through teardown, 900 frames, no errors or
unmatched options, and identical pre-input picture traces. At frame 18 the
control reached the stable four-color diagnostic and held it: 640×400,
64,000 pixels each pure black, blue, red and magenta. A was read 30 times and
the first different image was frame 600; the pressed image held pure
black, green, yellow and white in the same equal counts until frame 899.
Control and pressed runs produced 476,804 pre-input stereo frames, 226,464
nonzero, peak 4,896; after A the control remained at 119,397 nonzero of
238,800 frames, while pressed output contained 43 nonzero frames (beep
silencing transition). No hardware or timing claim.

## Verified host run: Sharp X1 (GCC/G++ 14.2.0, x86-64)

Built exact pin from its libretro directory with
`make -j2 platform=unix CC=gcc CXX=g++`. Generated `bird-x1.d88` SHA256
`0b6c00868d2effa9452a2e91be0cc152e514189931e3e8098645033c228c548b`.
Unconfigured `core-try.py` (900 frames, empty SYS) loaded and reported first
sound at frame 63 and four sampled colors at frame 880. This result alone
does not establish input mapping or diagnostic audio.

Paired `probe.py` runs used 900 frames, A at frame 600 for 30 frames, no Start
pulses, options `X1_ROMTYPE=X1`, `X1_BOOTMEDIA=2D`, `X1_BTN_MODE=OFF`,
`X1_BTN_RAPID=OFF`, `X1_FPS=AUTO`, `X1_SEEKSND=OFF`. System and runtime
directories were empty of firmware; only original D88s were in the content
directory. Both runs loaded, returned through teardown, and reported no
errors or unmatched options. Pre-input picture traces were identical for
frames 0–599. Control held four pure RGB colors (black, blue, red, magenta;
64,000 pixels each, 640×400) starting frame 51. The pressed run registered
one A read before the diagnostic latched; it first differed at frame 600 and
from frame 610 held eight pure RGB colors (32,000 pixels each), including the
new green component. Both runs had 440,265 pre-input audio frames (393,428
nonzero), peak 264. In the post-input interval the control produced 219,888
nonzero frames and the pressed run 220,084, of 220,500 each.

A disposable extension of the probe captured left-channel PCM during two
50-frame steady-state windows, frames 500–549 and 800–849. Each held 36,750
samples; count adjacent transitions from at/below the midpoint of minimum and
maximum to above it. Control counted 407 and 407 upward crossings; pressed
counted 407 and 271. At the core's reported 44.1 kHz this corresponds to
488.4 → 325.2 Hz, the expected ratio for our PSG period 0x100 → 0x180.
Min/max remained −264/+264. The supplement reused the same core and diagnostic
source; no production harness changes were needed.

These are host-only component-functional checks, not gameplay coverage,
device/input-latency measurements or physical audio quality measurements.
