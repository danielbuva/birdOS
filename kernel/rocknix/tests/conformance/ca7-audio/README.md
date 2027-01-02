# CA7b — HuC6280 independent six-voice waveform witnesses

Each original headerless 32 KiB HuCard selects one of six PSG channels, writes
32 samples of a single periodic two-level diagnostic pulse to waveform RAM,
sets a **nonzero** frequency divider, and enables that voice with its own
left/right/both balance. The other channels are explicitly disabled. Noise on
channels 5/6 and LFO are disabled; a silent control is included. It uses no
existing ROM, game, BIOS, SDK, sound recording or copyrighted music. This is
not a melody and contains no tune, only isolated signal measurements.

The source uses the prior CA7a emitter to map the PSG registers and emit a
small setup program. A separate decoder reads the emitted commands, requires
the specified reset vectors, wave writes, one enabled voice and expected
frequency/volume settings. Two directories generate byte-identical ROMs. The
expected recurrence is derived independently of emulator code: Hudson PSG
manual §2.2.1 specifies CPU master / (2 × 32 × F), with the original NTSC master
21,477,272 Hz divided by 3 in high-speed mode. Thus at output rate 48 kHz the
expected full recurrence is `48000 * 64 * F / (21477272/3)` samples. The two
half-wave plateaux also predict opposite-sign correlation at half the period.

```
python3 -B kernel/rocknix/tests/test-conformance-ca7-audio.py --fixture-only
```

Without an explicitly supplied approved SHA-pinned emulator executable the
default performs source/fixture checks and exits 77; no runtime claim.

## Native host stand-in

Use the exact same Debian Mednafen `1.32.1+dfsg-2+b1` executable (GPL-2+),
package and dependency pins as the [CA5b host replay](../ca5-audio/README.md).
Its software implementation is **not** birdOS's pinned H700 core. Acquire and
extract the official SHA-verified Debian packages into disposable scratch only.
Reuse CA5b's external WAV capture adapter; no core source or internal state,
headless SDL dummy video/audio, software framebuffer, isolated HOME. Example
with the extracted paths from CA5b:

```
LD_LIBRARY_PATH="$PWD/md-host/mednafen/usr/lib/x86_64-linux-gnu" python3 -B kernel/rocknix/tests/test-conformance-ca7-audio.py --mednafen "$PWD/md-host/mednafen/usr/games/mednafen" --mednafen-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814 --workers 4
```

Two fresh processes per cartridge, each retaining a final half-second at
48 kHz signed stereo PCM after at least two seconds of actual PCM. The
analytic oracle requires active AC RMS >30, inactive lane AC RMS <4, maximum
normalized correlation >0.95 near the expected recurrence and within one PCM
sample, negative half-period correlation <−0.8, exact equality of L/R arrays
for centered voices. No fixed analog amplitude/phase or full DAC transfer
function is asserted. The test verifies periodicity/routing, not the precise
physical clock, full waveform address timing, every attenuator setting, LFO,
DDA transitions, noise sequence, inter-channel interference, envelope, PAL,
CD audio, or actual handheld electrical sound.

## Sources

* Hudson [HuC6280 CMOS Programmable Sound Generator Manual](https://github.com/langel/pce-dev-kit/tree/main/documents/official)
  (PSG specification mirrored in the official-document section), §§2.1.1–2.1.9,
  2.2.1 and 2.3: channel/frequency/wave/balance definitions and clock divider.
* The [HuC6280 hardware manual](https://www.scribd.com/document/813650886/HuC6280-CMOS-8-bit-Microprocessor-Hardware-Manual),
  §2.8–2.9: PSG logical mapping and CPU clock relationship.
* [MagicEngine PSG hardware documentation](https://magicengine.com/mkit/doc_hard_psg.html)
  register listing for the waveform index reset and channel control; corroborates
  the original Hudson manual.

### Observed 2027-01-02

All 19 generated ROM pairs matched byte-for-byte, and all 38 actual host
initializations passed, retaining 912,000 stereo PCM frames. The measured
nearest integer recurrence (all left/right/both routes and repeats):

| Voice | F | Independent period (samples) | Observed lag |
|---|---:|---:|---:|
| 1 | 257 | 110.279928 | 110 |
| 2 | 293 | 125.727699 | 126 |
| 3 | 331 | 142.033681 | 142 |
| 4 | 379 | 162.630710 | 163 |
| 5 | 419 | 179.794901 | 180 |
| 6 | 457 | 196.100883 | 196 |

Active full-period normalized correlation ranged from 0.997501 to 0.999976;
all half-period negative correlations met the gate. Every inactive lane and
the silence control had zero steady AC energy. Every centered case produced
exactly identical left/right arrays. Repeated captures are separately
validated against the oracle; exact PCM between runs is not required because
the output WAV stops at an observed byte threshold, not a fixed phase.
No emulator implementation or production build changes.
