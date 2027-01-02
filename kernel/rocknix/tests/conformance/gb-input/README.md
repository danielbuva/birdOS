# CA2c — DMG and CGB joypad matrix witness

Original 32 KiB cartridges use the P1/JOYP register's two active-low
matrix selections during VBlank and show each of the eight low bits as a
black or white tile in the first row. An independent invariant black tile
and the white background establish two observable digital shade classes;
the oracle derives each expected pixel directly from the requested buttons,
not from the ROM's instruction encoder or an emulator. No opposite-direction
combinations, user data, game saves, or BIOS included. The display starts
with known tiles and updates each frame. Public reference: [Pan Docs Joypad
Input](https://gbdev.io/pandocs/Joypad_Input.html), [LCD Control](https://gbdev.io/pandocs/LCDC.html),
[VRAM access](https://gbdev.io/pandocs/Accessing_VRAM_and_OAM.html), and
[libretro input IDs](https://docs.libretro.com/development/cores/input/joypad/).

```
python3 -B kernel/rocknix/tests/test-conformance-gb-input.py --fixture-only
```

The host-only fixture verifies two deterministic 32 KiB ROMs, cartridge
checksums and the analytic tile states. Without an explicitly SHA-pinned
core it does not claim runtime coverage and returns 77. For the optional
native run use the same verified Debian Gambatte package and core SHA as
[CA2a video](../gb-video/README.md), for example:

```
python3 -B kernel/rocknix/tests/test-conformance-gb-input.py --core gambatte/usr/lib/x86_64-linux-gnu/libretro/gambatte_libretro.so --core-sha256 8ac3c44125fc1fe44ec47a5521013af2a06532ae735bb57715981870102a6d26
```

Jan 2 2027 cloud host: 64 observed held/changed/released states across
both models and two initialization cycles per model, 16 scheduled states
per cycle including all single keys, diagonals with action buttons,
all four action keys and neutral returns. All **1,474,560 digital pixel
positions** match exactly. A 30-frame settling interval and 12 frames per
input state are intentional; this does not assert exact input-to-frame
latency or interrupt timings. Same native Debian Gambatte stand-in (not
the birdOS-pinned core); no physical switch debounce, analog LCD color or
handheld behavior claim. No production changes and no generated ROMs
retained. The existing libretro video adapter's input and checkpoint options
are opt-in; earlier callers retain the original all-zero inputs and last
8 frames.
