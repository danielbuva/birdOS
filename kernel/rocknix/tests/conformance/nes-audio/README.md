# CA1b: original NES APU steady-signal witness (host)

Six original NROM cartridges: a disabled-channel reference, one constant
50%-duty pulse per pulse channel, triangle, short-mode noise, and looping DMC.
The DMC data is 17 repetitions of byte 0x0f generated here, not a captured
sample, game or music. The generator emits documented 6502 immediate-load
and register-store instructions, no external assembler or binary required.

Expected NTSC periods in CPU cycles are independently calculated from
[APU pulse](https://www.nesdev.org/wiki/APU_Pulse),
[triangle](https://www.nesdev.org/wiki/APU_Triangle),
[noise](https://www.nesdev.org/wiki/APU_Noise) and
[DMC](https://www.nesdev.org/wiki/APU_DMC). The CPU clock is 1,789,773 Hz.
The pulse sequence repeats every 16*(timer+1) CPU cycles; triangle repeats
every 32*(timer+1). Short noise's 202-cycle timer has possible 31- or 93-step
periods, depending on the LFSR starting state. The DMC rate index zero is
428 cycles per bit and its generated 0x0f sequence repeats every eight bits.

## Commands

```sh
python3 -B kernel/rocknix/tests/test-conformance-nes-audio.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-nes-audio.py --core /path/to/nestopia_libretro.so
```

Absent an explicit core, the default performs deterministic fixture checks,
then reports skip 77. The second command takes a local native libretro core
and only executes these six original content images. The adapter uses isolated
temporary system/assets/save folders and records the actual audio callbacks.
It discards 24 frame calls for warm-up, captures 120 frame calls and scores
the last half-second. The early disabled-channel signal was not zero because
of the static DMC DAC bias and host filter settling; that is why the independent
oracle focuses on steady AC. It checks the declared rate/number of stereo PCM
frames, equality of left/right for the mono default, low AC on the disabled
reference and significant AC at the registered channel's expected period,
using autocorrelation at the nearest sampled lag (within two samples).
The half-period must not also match for the pulse/triangle/DMC witnesses.

## Observed external host result, Jan 2 2027

The same independently downloaded, SHA-pinned Debian x86_64 Nestopia package
as the original NES video diagnostic (1.53.0+20250119.git5b56b6b-1,
SHA256 ce1c9c85bc3c46c8547ece3bb988c53059e72ab3458bbecfaa87474070987fd4)
ran all six original diagnostic cartridges. Its URL and extraction command
are in [CA1a's README](../nes-video/README.md). No birdOS pinned core or
handheld was used. Every case presented 96,000 stereo PCM frames at declared
48 kHz and 60 frame calls per second, with exact duplicate left/right; total
576,000 frames captured. Last 24,000 mono observations per case formed the
steady AC window; the first 18,000 of that centered window are used for
correlation.

| Case | Expected lag (samples) | Observed integer lag | Correlation | Measured AC RMS (PCM units) |
|---|---:|---:|---:|---:|
| Silent | none | none | none | 1.05 |
| Pulse 1 | 108.993 | 109 | 1.0000 | 3634.82 |
| Pulse 2 | 72.948 | 73 | 0.9998 | 3623.63 |
| Triangle | 217.985 | 218 | 1.0000 | 2497.36 |
| Noise | 503.823 (93-step candidate) | 504 | 0.9928 | 2052.37 |
| DMC | 91.828 | 92 | 0.9924 | 494.97 |

Measured amplitude is recorded, not asserted as a hardware DAC result.
This is a sampled periodicity and channel-presence witness, not bit-exact
waveform, hardware clock calibration, or absolute pitch/amplitude validation.
APU envelope/sweep/length dynamics, noise long mode, interaction/mixing,
DMC IRQ, audio frame cadence independent of core-reported timing, analog
filter behavior, PAL, actual birdOS core build and hardware remain open.

ROM SHA-256 values are printed by the fixture command; the generator asserts
deterministic bytes and its original DMC sample contents.
