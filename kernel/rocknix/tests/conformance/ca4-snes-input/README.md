# CA4c — original SNES standard joypad witness

The original Mode 3 LoROM draws twelve full-height 16-pixel bars in BG1.
Once per VBlank, it strobes standard port 1 at $4016, reads twelve serial
bits B, Y, Select, Start, Up, Down, Left, Right, A, X, L, R and sets the
matching CGRAM entries black when held, white otherwise. A fixed black
reference bar and white background stay constant. The independent oracle
maps requested button names to screen coordinates, not decoded instructions.

Public hardware references: [Nintendo SNES Development Manual index](https://snes.nesdev.org/wiki/SNES_Development_Manual),
[standard controller](https://snes.nesdev.org/wiki/Standard_controller),
[controller reading](https://snes.nesdev.org/wiki/Controller_reading),
[PPU registers](https://snes.nesdev.org/wiki/PPU_registers),
[CGRAM](https://snes.nesdev.org/wiki/Palettes).
No commercial software, music, firmware, save data or copyrighted assets.

Run from the root:
```sh
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-input.py --fixture-only
```

The fixture gate generates two identical 32 KiB ROMs, validates header
checksum and derives all twenty picture states independently. SHA-256:
`920aa18a9108e3b9a6bdb8eabee0d766edf2e86ab5a0059c2ba2e301ea07934a`.

Optional actual native replay (without a pinned core, exit 77). Use the
same exact SHA-pinned Debian bsnes-mercury-balanced package recorded in
[CA4a](../ca4-snes-video/README.md), unpack in disposable scratch:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-input.py --core /path/to/bsnes_mercury_balanced_libretro.so --core-sha256 746e8a6c223161cef5b060d3a173094144a20032fe4048e6b92085718d9c2b05
```

Jan 2, 2027, native x86-64 Debian bsnes stand-in: **2,293,760 exact
RGB pixel positions** across 40 held/changed/released observations, two
independent game initialization cycles, 20 scheduled states each (every
single button, diagonals plus action and shoulder buttons, multiple face
buttons, repeated neutral returns). Both black and white reference pixels
must match their endpoint RGB values; the comparison neither fits offsets
nor relaxes color precision. Fixed settling intervals (30 startup frames,
12 frames per state) are for deterministic ordinary state observations,
not input latency. No hardware timing, debounce, multitap, second-port or
automatic joypad-read claim and no birdOS-pinned emulator claim.

Initial native attempt revealed an adapter omission rather than a joypad
mismatch: the original CA4a test host did not query AV info after loading.
The standard `retro_get_system_av_info` API is where the bsnes mercury
[upstream implementation](https://github.com/libretro/bsnes-mercury/blob/master/target-libretro/libretro.cpp)
negotiates pixel format. Before the query, raw 256×224 frames with pitch
1024 had 4-byte pixel values, but the adapter was using the 16-bit default.
The existing shared adapter now makes the standard frontend query and
supports scheduled input and checkpoints only when explicitly requested.
CA4a's unchanged original Mode 0 replay then passed 229,376 exact RGB
positions over four stable frames. No ROM, oracle or emulator alteration
was made to pass CA4a.
