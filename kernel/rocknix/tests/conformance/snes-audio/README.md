# CA4b — SNES isolated S-DSP voices

**Host fixture and native stand-in evidence, January 2 2027.** Original 32 KiB
LoROM cartridges generated from small, directly emitted 65C816 and SPC700
instruction sequences. No copyrighted game, music, sample, BIOS or IPL ROM bytes
are supplied. Startup uses the standard documented hardware four-port upload
protocol; the core supplies its own normal boot implementation. The sample is
one original, low-amplitude 16-sample periodic test waveform, not a melody.

Seventeen cases: silence, and each of eight DSP voices routed independently to
left then right. The cartridge uploads the program and a filter-0 looped BRR
block with end and loop flags; direct GAIN, source directory and pitch programmed
explicitly. Echo writes, echo mixing, noise and pitch modulation disabled.
One voice is keyed on, all other voice volumes are zero. The program idles
normally thereafter; no state, saves, faults or physical devices involved.

Run from repo root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-snes-audio.py --fixture-only
```

This emits and compares all 17 pairs of independently generated cartridges in
separate temporary directories, checks LoROM vectors/checksums, independently
checks BRR bytes and decodes the emitted DSP register writes against the
contract. Generated ROMs and audio are not stored. No external assembler is
needed; generator uses Python's standard library. For an approved native
stand-in, use the existing audio callback adapter with its optional `.sfc`
extension and 60 warm-up frames (original NES defaults unchanged).

## Independent audio requirement

S-DSP pitch is 2.12 fixed-point: playback consumes `pitch/4096` sample positions
per output sample, so the 16-sample loop has period `65536/pitch` output samples.
This defines expected **sample-domain** periodicity apart from the nominal
32 kHz hardware clock. The test measures positive DC-centered zero crossings
in the last half-second, checks average interval within one sample and
correlation >0.99 at the numerator of the reduced rational period. It requires
nonzero unclipped active-channel signal, exact zero on inactive channel, and
exact silence for the control. It does not assume a specific Gaussian
interpolation output or absolute amplitude.

| Voice | Pitch | Expected samples | Observed samples (both routes) |
|---|---:|---:|---:|
| 0 | 0x200 | 128.000000 | 128.000000 |
| 1 | 0x280 | 102.400000 | 102.400000 |
| 2 | 0x300 | 85.333333 | 85.336898 |
| 3 | 0x380 | 73.142857 | 73.142202 |
| 4 | 0x400 | 64.000000 | 64.000000 |
| 5 | 0x480 | 56.888889 | 56.889680 |
| 6 | 0x500 | 51.200000 | 51.201923 |
| 7 | 0x600 | 42.666667 | 42.666667 |

Independent period and routing comparisons passed using the same exact Debian
`libretro-bsnes-mercury-balanced` stand-in as CA4a, **not birdOS's pinned core**.
Each ordinary game initialization furnished 63,984 stereo frames after warmup,
1,087,728 total across 17 cases. Core reported 32,040.5 Hz and 60.09881186 FPS;
all rational-period correlations rounded to 1.000000, maximum average period
error 0.003565 samples, opposite channels and silence control exactly zero.
Core-reported clock is not a hardware measurement. Prior NES fixture and
SHA-verified Debian Nestopia native replay also passed after the optional
adapter extension; the original NES default call signature behavior is retained.

Use a disposable directory for the exact official Debian package:

```sh
curl --fail --location --output bsnes.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-bsnes-mercury/libretro-bsnes-mercury-balanced_094+git20220807-8+b2_amd64.deb'
echo 'f991340b56eec4568f3328064a3bf5590e2d6c4969a1d123ac2b01640165013b  bsnes.deb' | sha256sum -c
dpkg-deb -x bsnes.deb bsnes
```

Point the repo-root command at its extracted core (absolute path if elsewhere):

```sh
python3 -B kernel/rocknix/tests/test-conformance-snes-audio.py --core /path/to/bsnes/usr/lib/x86_64-linux-gnu/libretro/bsnes_mercury_balanced_libretro.so --core-sha256 746e8a6c223161cef5b060d3a173094144a20032fe4048e6b92085718d9c2b05
```

Default without a supplied core and SHA runs fixture checks then skips with 77.
Package version and SHA also documented in `../ca4-snes-video/README.md`.
No production implementation or emulator build changed. Exact interpolation,
absolute DAC amplitude, envelope transitions, noise generator, BRR predictive
filters, echo, multi-voice mixing, pitch modulation, APU cycle timing and
actual birdOS/pinned-core/hardware remain separate checks.

## Public references

- [S-DSP registers](https://snes.nesdev.org/wiki/S-DSP_registers) — pitch, stereo
  volume, direct GAIN, source directory, flags and key-on.
- [BRR sample format](https://snes.nesdev.org/wiki/BRR_samples) — block layout,
  sample order and loop/end flags.
- [Booting the SPC700](https://snes.nesdev.org/wiki/Booting_the_SPC700) — documented
  peer-to-peer transfer/acknowledgement; no boot code embedded or transcribed.
- [SPC700 instruction table](https://snes.nesdev.org/wiki/SPC-700_instruction_set)
  — direct-page immediate writes and branches; original emitted program.
- [APU and CPU register table](https://snes.nesdev.org/wiki/APU_register_table),
  [ROM header](https://snes.nesdev.org/wiki/ROM_header), and public
  [libretro ABI](https://github.com/libretro/libretro-common/blob/master/include/libretro.h).
- [Official Debian package](https://packages.debian.org/trixie/amd64/libretro-bsnes-mercury-balanced/download).
