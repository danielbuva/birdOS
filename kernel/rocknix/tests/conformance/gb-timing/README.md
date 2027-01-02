# CA2d — normal-speed DMG/CGB divider vs VBlank cadence

Original SM83 timing witness shares the CA2c ordinary input cartridge's
original tile/setup emitter. Every VBlank it reads free-running DIV ($FF04),
shows the unsigned 8-bit difference in row 0 and a sequential frame number
in row 2. Each row has an invariant black reference tile and a white
background. No DIV reset, speed switch, live RTC, cartridge save, or BIOS
content. Independent nominal arithmetic from [Pan Docs Rendering](https://gbdev.io/pandocs/Rendering.html)
and [Timer and Divider Registers](https://gbdev.io/pandocs/Timer_and_Divider_Registers.html):
154 × 456 = 70,224 dots/frame; DIV increments once per 256 normal-speed
clock ticks, so 274.3125 increments/frame. Its 8-bit modulo difference
is 18 or 19. Across 16 consecutive intervals, 70,224×16/256 minus 4096
= 293 modulo-adjusted ticks, within one endpoint tick of a polled sample.
No exact boundary phase or sub-DIV-tick claim.

```
python3 -B kernel/rocknix/tests/test-conformance-gb-timing.py --fixture-only
```

Optional SHA-pinned native stand-in as in [CA2a](../gb-video/README.md):

```
python3 -B kernel/rocknix/tests/test-conformance-gb-timing.py --core gambatte/usr/lib/x86_64-linux-gnu/libretro/gambatte_libretro.so --core-sha256 8ac3c44125fc1fe44ec47a5521013af2a06532ae735bb57715981870102a6d26
```

Jan 2 2027 cloud host: both original deterministic cartridge pairs pass.
Actual Debian Gambatte stand-in, two independent game initializations per
model, 16 consecutive late frames each: **64 interval readings and
1,474,560 digital pixel placements** all pass. Each interval is 18/19,
each 16-interval sum exactly 293. Counters advance exactly once per observed
frame; starting phase/counter differs between initializations, as allowed.
No actual birdOS core, hardware timing, interrupt accuracy, double-speed
or RTC claim. No generated binaries retained.
