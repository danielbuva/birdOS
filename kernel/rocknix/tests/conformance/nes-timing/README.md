# CA1d — original NTSC NES NMI frame cadence

Original NROM cartridge shares CA1c's setup and tile emitter. Instead of
reading input, the normal VBlank NMI handler increments a 16-bit count and
renders its binary bits in the upper tile row with a fixed black reference
tile. The independent decoder verifies the entire logical frame and the
count advances exactly once per observed video frame. Public hardware
reference: [NESdev PPU frame timing](https://www.nesdev.org/wiki/PPU_frame_timing)
and [Clock rate](https://www.nesdev.org/wiki/Clock_rate). Independently derive
nominal NTSC rendered frame rate: (236.25 MHz/11/4) / (341×262−0.5) =
60.0988138974 Hz (average skipped odd-frame dot while rendering enabled).
The optional native libretro AV-info **reported** FPS is checked separately
against this rate to 0.001 fps (not measured host duration). No copyrighted
ROM, firmware, music, real save or peripheral content.

```
python3 -B kernel/rocknix/tests/test-conformance-nes-timing.py --fixture-only
```

Actual optional pinned native Debian Nestopia stand-in described in
[CA1a](../nes-video/README.md):

```
python3 -B kernel/rocknix/tests/test-conformance-nes-timing.py --core nestopia/usr/lib/x86_64-linux-gnu/libretro/nestopia_libretro.so --core-sha256 f9fd23f71c1955ebdd591d7b8f68abf8e26d8f48e9dc61b3dcd724da0de3f569
```

Jan2 cloud x86-64: original deterministic ROMs, two game initializations,
16 consecutive late frames each; **all 1,966,080 logical pixel positions
match** and NMI counters increase 37 through 52 in both trials. Separate
AV-info reported-rate criterion **fails**, exactly 60.0 versus 60.0988139
nominal, so native command returns 1. This is a metadata discrepancy on
this historical native stand-in, not proof of internal emulated CPU/PPU
cycle error, audio drift, a bug in birdOS's pinned core or handheld timing.
No comparison rule relaxed and no emulator change. Optional facility absent
returns 77; no generated artifacts retained.
