# CA2b — original DMG / CGB isolated APU signal conformance

Host-only witness, no copyrighted game, music, sample or BIOS. The program
emits ordinary SM83 loads and register stores directly (Python standard
library; no external assembler). The cartridge-identification constant is the
public header field also used by CA2a, not boot firmware. Two hardware mode
headers (DMG-only and CGB-only) each select 16 separate original cartridges:
one disabled-channel silence control; pulse 1, pulse 2, a generated 32-value
wave table, 7-bit noise and 15-bit noise, each independently hard-left,
hard-right and both. All 32 cartridges are deterministically generated,
32 KiB, with no RAM/saves. The wave table contains only an increasing and
decreasing ramp of 4-bit values. Noise uses the chip's own normal LFSR.
Each channel is triggered once and generation continues without music or
sequencing; sweep, length and envelope progression are disabled.

Public hardware behavior consulted Jan 2, 2027:
[Pan Docs audio registers](https://github.com/gbdev/pandocs/blob/master/src/Audio_Registers.md),
[APU details](https://github.com/gbdev/pandocs/blob/master/src/Audio_details.md),
[cartridge header](https://github.com/gbdev/pandocs/blob/master/src/The_Cartridge_Header.md)
and [SM83 instruction manual](https://rgbds.gbdev.io/docs/gbz80.7).
The [public libretro ABI](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h)
is the only emulator interface used.

## Independent expectations

The base LCD/APU dot clock is 4,194,304 Hz (normal speed). One frame is
154 × 456 dots. An 8-step pulse sequence with period register P repeats
every 4 × 8 × (2048 − P) dots; the 32-step wave repeats every
2 × 32 × (2048 − P) dots. Noise's selected divider and shift give 128 dots
per LFSR update in both fixtures (divider 2 with shift 2 or divider 4 with
shift 1). A maximal 7-bit or 15-bit sequence has 127 or 32,767 steps.

| Signal | Dot cycles per period | Expected sampled lag at 32,768 Hz |
| --- | ---: | ---: |
| Pulse 1, P=0x600, 50% duty | 16,384 | 128 |
| Pulse 2, P=0x640, 50% duty | 14,336 | 112 |
| Generated wave, P=0x700 | 16,384 | 128 |
| Short noise | 16,256 | 127 |
| Long noise | 4,194,176 | 32,767 |

NR51 panning chooses left and right independently; NR50 selects equal gains,
without external input. An enabled route must have significant steady AC,
the other lane negligible AC, and both selected lanes identical. The suite
also compares the same signal when routed separately to the PCM from that
same side in the both-routes case. This tests ordinary panning without
assuming absolute analog amplitude, a filter or an emulator's volume model.
The steady-signal PCM oracle correlates at an integer lag nearest the
independent expected period and rejects a half-period that also matches.

## Replay

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gb-audio.py --fixture-only
```

The default checks generated headers/checksums and deterministic bytes then
returns 77 if no core is given. For an optional native stand-in use an
explicit core file and its independently known SHA256:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gb-audio.py --core /path/to/gambatte_libretro.so --core-sha256 8ac3c44125fc1fe44ec47a5521013af2a06532ae735bb57715981870102a6d26
```

The exact Debian package used here is the SHA-pinned
[gambatte 0.5.0+git20160522+dfsg1-3 host stand-in](../gb-video/README.md);
that linked page documents the official URL, package hash and extraction.
It is GPL-2 for the main implementation and is **not** the birdOS pinned
emulator. No external binaries or generated artifacts enter Git.
The adapter initializes and unloads each original cartridge separately,
in disposable directories for original content, save/system/assets. It
warms for 24 frame calls, samples 180 calls, checks stereo frame count
against the independent LCD cadence and reported sample rate (within two
PCM frames), and scores the last 1.6 seconds. The supplied core may instead
report a different PCM rate; this test's lag oracle derives from that rate
and has limited tolerance for subsample timing.

## Observed native host results

All 32 distinct original cartridges passed. Every case produced 98,753
stereo frames, at 32,768 Hz and reported 59.727501 FPS. This is 3,160,096
stereo frames total. Both disabled references and every unselected channel
lane measured zero steady AC. All 30 tone/route/mode observations matched
the exact integer lag in the table, with measured normalized correlation
rounding to 1.00000. The both-routes lanes were identical; 1,048,580 scalar
steady-PCM comparisons against corresponding separately routed lanes
matched exactly.

| Signal | DMG active RMS (PCM units) | CGB active RMS (PCM units) |
| --- | ---: | ---: |
| Pulse 1 | 2869.75 | 2869.79 |
| Pulse 2 | 2868.59 | 2868.55 |
| Wave | 1769.31 | 1769.17 |
| Short noise | 2385.64 | 2385.46 |
| Long noise | 2389.26 | 2389.22 |

An initial long-noise fixture used 64 dots/update: the resulting 16,383.5
sample period produced a lower sampled correlation (0.75168 at integer lag
16,384). That fixture was replaced by a 128-dot period configuration to
avoid half-sample ambiguity without lowering the correlation threshold.
This is not proof of a core error. The final 128-dot witnesses distinguish
both LFSR widths at an exact integral lag; sub-sample/other noise clock
configurations remain open.

No claims of full DAC waveform, absolute analog volume, physical timing,
actual birdOS core, all pulse duties, sweep/envelope/length dynamics, mixed
channels, master gains, wave RAM writes during playback, rate changes,
double-speed behavior or every noise shift. Those are separate future
coverage areas.
