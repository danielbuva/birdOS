# CA12c — Original Virtual Boy VSU audio witnesses

Original source-local V810 emitter produces 28 deterministic 128 KiB
cartridges: silence, each of five wavetable channels at its own fixed
divider in left/right/both routes, and channel 6 at four short-cycle
noise tap selections in left/right/both routes. Wave memory contains a
newly generated two-level square diagnostic (32 six-bit samples, first
16 high and last 16 low), not music, a recorded sound, BIOS, or a game
asset. Sound is stopped before writes, no sweep/modulation or automatic
interval is enabled, and only the selected channel starts. The original
CA12a V810 emitter is reused; no emulator implementation or build change.
The bytecode artifact oracle decodes the resulting MOVHI, ORI and ST.B
instruction stream and checks its complete VSU register/wave initialization
against the case contract. No protected input or generated files retained.

## Independent expectation

At 20 MHz CPU clock, one wave sample advances after 4 × (2048 − frequency)
clocks; a complete 32-sample square therefore repeats after 128 × divider.
Noise advances one shift step every 40 × divider clocks. A separate
15-bit register recurrence from the published hardware investigation
computes the period by detecting the first repeated state, allowing the
short-mode initial transient. The independently calculated eight tap cycle
lengths are 32767, 1953, 254, 217, 73, 63, 42 and 28 bits in tap order.
The four short cycles are practical to measure repeatedly inside a short
PCM capture. Predictions are calculated by multiplying these periods by
core-reported output sample rate and dividing by the public 20 MHz clock.

The native gate scores the final half-second after 24 warm-up and 120
captured display frames. It checks active-lane recurrence within one PCM
sample, correlation greater than 0.94, and the opposite-sign square
half-period correlation below −0.94. Muted lanes and the silence case must
have exactly zero AC RMS; centered stereo lanes must be identical. Fresh
process repetitions compare full captured PCM SHA-256, not just metrics;
active PCM hashes also have to agree across all left/right/both variants of
a voice/tap. The steady recurrence does not claim exact analog amplitude,
phase, sample-rate converter transfer curve, bit-for-bit noise sequence, or
mixed-channel output. No hardware time or performance measurement.

## Reproduction

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-audio.py --fixture-only
```

Without `--fixture-only`, missing native core returns explicit skip 77.
Supply a SHA-pinned already authorized local core. The exact official
Debian GPL-2-or-later Beetle/Mednafen VB package, URL and SHA are already
recorded in [CA12a video](../ca12-vb-video/README.md). It is **not** the
birdOS-pinned emulator. Download only to disposable scratch and verify its
SHA before extraction per that README. Then:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-vb-audio.py --core beetle/usr/lib/x86_64-linux-gnu/libretro/mednafen_vb_libretro.so --core-sha256 7d2ef63880fafad975be29dc06253e7cce30490ffa125160af19a69318c39d41
```

`--case NAME` limits either gate to one of the printed named cartridges.
The existing CA12a adapter has opt-in audio capture; its default video path
remains unchanged. The legacy logger handling is the same x86_64 libretro
contract from CA12a.

## Cloud host observations 2027-01-02

All 28 original deterministic pairs and 4,856 decoded register writes
passed the source-artifact gate. All 56 independent native host processes
(two per case) produced 105,265 captured stereo frames apiece, for
**5,894,840 stereo PCM frames** in total. Core output was reported as 44,100
Hz / 50.27 display frames/s. Predictions and observed nearest recurrence:

| Isolated channel/mode | Predicted samples | Observed samples |
| --- | ---: | ---: |
| Voice 1 | 112.896 | 113 |
| Voice 2 | 141.120 | 141 |
| Voice 3 | 169.344 | 169 |
| Voice 4 | 197.568 | 198 |
| Voice 5 | 225.792 | 226 |
| Noise tap 4 | 3219.3 | 3219 |
| Noise tap 5 | 2778.3 | 2778 |
| Noise tap 6 | 1852.2 | 1852 |
| Noise tap 7 | 1234.8 | 1235 |

All inactive steady lanes and silent control have zero AC; both-side
waves are identical. Minimum recurrence correlation was 0.994616. All
active single-lane PCM hashes also matched across left/right/both routes.
Full fresh-process repeat PCM matched exactly in every case. A first experiment used multiple game loads in one process: after
silence, an active test returned 105,264 instead of 105,265 captured frames,
consistent with un-reset fractional output phase (cause not established).
Therefore this gate uses a fresh host process for each run to keep the
independent initialization contract exact. It does not claim that repeated
in-process reloads are sample-identical. The existing CA12a stereo picture
test also still passes 344,064 exact digital shade placements with the same
native stand-in and opt-in adapter extension.

Not verified: matched birdOS core or handheld, noise long modes and exact
bit sequence, envelope, interval, sweep/modulation, waveform bank changes,
multiple voices mixed, actual analog output or controller/save/timing cases.

## Public references

- Nintendo's [Virtual Boy Development Manual, revision C](https://www.virtual-boy.com/documents/virtual-boy-development-manual/)
  is the official public manual reference for VSU organization and register
  addresses.
- Guy Perfect's [Mastering the VSU](https://www.virtual-boy.com/forums/t/mastering-the-vsu/)
  hardware investigation: PCM setup, stereo routing, frequency/envelope and
  reset behavior; [The Secrets of the Noise Generator](https://www.virtual-boy.com/forums/t/the-secrets-of-the-noise-generator/)
  reports measured short/long cycle lengths and the shift-register taps.
- Guy Perfect's [documented VSU clock model](https://git.virtual-boy.com/PVB/shrooms-vb-core/commit/c06da323218071719c1500379e84008c369169d7?files=core)
  gives the clock divider factors (4 wave, 40 noise); only the public numeric
  protocol facts are used, no code is copied or linked.
- NEC [V810 Family Architecture User's Manual](https://files.virtual-boy.com/download/978644/u10082ej1v0um00.pdf)
  (chapter 5 / appendix B) for byte-store and immediate instruction encoding.
- [Libretro API](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h)
  for finite PCM callbacks and reported timing; zero controller input.
