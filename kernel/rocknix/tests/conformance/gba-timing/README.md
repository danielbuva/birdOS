# CA3d — original GBA timer vs video cadence witness

Independent nominal hardware arithmetic: LCD 228 lines × 1232 CPU cycles
= 280,896 cycles/frame; Timer 0 divided by 64 = 4389 ticks/frame. See
[GBATEK LCD timings and timers](https://www.akkit.org/info/gbatek.htm) and
[Tonc LCD timing](https://gbadev.net/tonc/video.html). Original C program
polls VCOUNT crossing into VBlank, reads a free-running timer, and displays
two 16-bit binary rows (delta and sequential frame count), with known shade
anchors. Oracle decodes all picture positions and independently verifies
cadence. Polling is quantized; allow one timer tick at an interval endpoint,
and **one tick over the entire 16 consecutive interval sum** (errors must
telescope), not one error per frame accumulated. No claim of sub-tick
precision. No firmware/logo/game/save content. Shares the original GBA
input builder and previous header/linker source, not a new build framework.

```
python3 -B kernel/rocknix/tests/test-conformance-gba-timing.py --fixture-only
```

LLVM 19.1.7 clang/LLD pinned, two independent ROM directories byte-identical.
Optional actual native mGBA stand-in from [CA3a](../gba-video/README.md),
exact Debian package and core checksums in that document:

```
python3 -B kernel/rocknix/tests/test-conformance-gba-timing.py --core mgba/usr/lib/x86_64-linux-gnu/libretro/mgba_libretro.so --core-sha256 1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f
```

Jan 2 cloud host: two independent original cartridge initializations,
16 sequential late-frame reads per trial, 1,228,800 exact logical pixel
positions and sequential frame counters 33–48. Both interval sequences
were identical: 4389,4389,4389,4389,4388,4390,4389,4389,4389,4389,4388,4390,
4389,4389,4389,4389. Sum 70,224 ticks exactly on each trial. The observed
±1 endpoint variations are bounded by the documented polling analysis.
This is emulated timer/display cadence on a SHA-pinned native Debian mGBA
stand-in, not the birdOS-pinned emulator or physical-device host timing.
No BIOS or commercial content, no generated ROMs retained.
