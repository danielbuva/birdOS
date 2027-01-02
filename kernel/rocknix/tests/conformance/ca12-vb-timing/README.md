# CA12g — original Virtual Boy timer/display cadence witness

**Host, January 2 2027; partial match and a detected cadence discrepancy.**
The CA12a original stereo background and CA12e opt-in frame schedule are
reused without changing their implementation. The diagnostic uses three
normal timer modes: disabled, nominal 100 µs intervals, and nominal 20 µs
intervals. A cartridge program loads a 16-bit countdown of 65535 and polls
the VIP ordinary FRAMESTART status flag with interrupts disabled. At
each event, it samples the hardware timer high-low-high (retries if the
high byte changes), acknowledges the frame flag, increments a separate
frame counter, and draws the sampled timer and counter as 16 and 8
binary cells respectively on both pages of both eyes. No game asset,
firmware, save, device or core-internal memory is involved.

The independent numeric oracle uses the documented 50.27 Hz Beetle VB
frame rate (rounded to two decimals, so bounds use 50.265–50.275 Hz),
ordinary timer tick intervals from hardware documentation and a one-tick
allowance at each interval endpoint for discrete sampling/polling phase.
It compares consecutive frame samples and cumulative samples from the
first observation; no tolerance was tuned from the core output. The
disabled timer must retain exactly 65535. The independent frame-event
counter must advance by one each native frame. A second independent
geometry oracle checks every logical pixel and both eyes must decode
the same counter pair. The original background provides fixed shade
anchors, so only the marker state comes from observed frame bytes.

## Run

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-timing.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-timing.py --core /path/to/mednafen_vb_libretro.so --core-sha256 7d2ef63880fafad975be29dc06253e7cce30490ffa125160af19a69318c39d41
```

Use the exact optional package procedure from [CA12a](../ca12-vb-video/README.md).
Native failure is retained and exits 1 after reporting all timer modes;
without a supplied core, the completed fixture-only gate exits 77 unless
explicitly requested with `--fixture-only`, which exits 0.

## Reproducible host observations

The three separate 131072-byte ROM builds each matched a second build
in an independent directory. ROM SHA256:
- Disabled: `2af694292c565a2914e99e038142a216128c995d8f26fc16e1941607b011dc84`
- 100 µs: `a4b61b683e00d01aaae3353f5a707d55ebf881fe6fc7b4f82ad9fe89bf68d4dd`
- 20 µs: `c386a8cdb1b41926bd71e60386eba00bdd3e6aeff0059ec0a6e1d2985789cfb0`

The actual native Debian Beetle VB stand-in produced 16 frames per
mode after 24 warmup calls, repeated in a second initialization. All 96
stereo checkpoint images decoded intact (16,515,072 shade placements);
both eye counters agreed, and the event counter advanced by precisely
one each frame in both runs. That raster integrity is not a passing
timer-rate check.

| Mode | Observed consecutive timer decrease | Documented bound | Observed over 15 frames | Documented bound | Gate |
|---|---:|---:|---:|---:|---|
| Disabled | 0 | 0 | 0 | 0 | Pass |
| 100 µs | 198–199 | 197–200 | 2984 | 2982–2986 | Pass |
| 20 µs | 795–796 | 993–996 | 11935 | 14916–14922 | **Fail** |

The 20 µs result is consistent with approximately 25 µs per count
assuming the documented frame cadence, rather than 20 µs. All 58
unique within-run expected interval comparisons in this mode fail
across two initializations. This is a discrepancy of the tested legacy
stand-in, **not** evidence of a failure in the current birdOS build.
The fast timer was reported inaccurate in older Mednafen by a hardware
experiment author in 2021; the Debian stand-in is based on 2016 source.
The original independent 20 µs oracle remains unchanged.

The concatenated native image bytes matched between both independent
initialization cycles (sequence SHA256):
- Disabled: `9b225915913bb2544f35118ffe597586b30027c8d39afb6f04eb872e7e59917c`
- 100 µs: `fd610de3f146cea979d37497c27dabf94a6cb87fd0cf7039263a81f3fb373799`
- 20 µs: `5f86037907556fcdea767b43a9b8a2bed5a436b162eed8bb5a1f4e4450ea92c3`

## Public references and limitations

- [Hardware timer developer reference](https://github.com/tompko/virtualboy/wiki/hardware_timer):
  control, high/low reads, 100/20 µs timer modes.
- [VIP timing experiment](https://skyfloogle.github.io/vip-timing/):
  independent hardware author measures 20 µs intervals at 20 MHz.
- [Shrooms VB FRAMESTART implementation](https://git.virtual-boy.com/PVB/shrooms-vb-core/commit/155a3aa678ee0c65ed8703bccc48d36f81da1db5):
  ordinary VIP pending flag value, independently of the tested stand-in.
- [Libretro Beetle VB public timing](https://docs.libretro.com/library/beetle_vb/#geometry-and-timing):
  documented 50.27 Hz frame rate.
- [September 28 2021 Virtual Boy load/store hardware experiment](https://www.virtual-boy.com/forums/t/virtual-boy-load-store-timings/):
  original author notes earlier Mednafen fast timer inaccuracy. This is
  supporting context, not a verified exact fix commit.
- [CA12a](../ca12-vb-video/README.md) documents the V810 instruction
  encoding, stereo geometry and graphics setup.

This witness does not yet test timer rollover/reload, interrupt service
latency, CPU cycle accuracy, dynamic VIP rendering, actual handheld
delivery, or timing on the birdOS-selected core. It observes emulated
frame/timer relationships, not physical wall-clock latency.
