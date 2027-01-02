# CA8b — Neo Geo Pocket/Color programmable sound witness

**Host artifact and independent native stand-in; not birdOS's pinned emulator
or handheld.** Twenty-eight original 512 KiB cartridges, 14 for each machine.
Each program uploads original, small Z80 sound code into ordinary shared RAM,
enables the sound CPU and then services the watchdog normally. The Z80 writes
the documented T6W28 registers and idles. No original system firmware, music,
game or save is included. The cartridge header uses only the documented
historical format identifier, not a claim of endorsement.

The cases cover a fully silent control, all three isolated square-wave
voices and the periodic-noise voice routed left/right/both, plus white noise
routed both. They mute all other attenuators, set each tone divider, choose
fixed noise rate 0 and unmute only the chosen attenuator(s). On the TLCS-900/H
side the adjacent sound enable and Z80-run registers are written explicitly
as bytes for ordinary stop/copy/start, avoiding ambiguous word-sized notation.
On the Z80 side the two T6W28 ports carry different responsibilities;
tone periods only go to the left port, noise control to the right port,
and attenuation is independent. No SRAM or flash writes or other
stateful operations beyond this ordinary setup.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca8-audio.py --fixture-only
```

Every case builds twice in separate directories and is compared byte for
byte. A separate decoder checks actual emitted TLCS store bytes, upload
range/order and actual Z80 writes, registers, route, tone words and noise
mode. This fixture-only check does not execute either CPU. The simple
source-local direct-store encoder is derived from public opcode maps;
native replay below is separate execution evidence. No third-party
compiler/tool or generated ROM is committed. Default invocation exits
77 if the native facility is not supplied. Use `--case` to select a
single documented case.

## Independent steady PCM checks

At nominal chip clock 3,072,000 Hz the square-wave period for divider
`n` is `32*n / 3072000` seconds, giving 100, 153 and 207 samples
at 48 kHz for dividers 200, 306 and 414. These values were chosen to make
the nominal integer period observable without fractional-lag ambiguity.

Each native process records signed 16-bit stereo PCM at 48 kHz, then
scores the final 24,000 frames (half a second). Remove DC per side;
active-side AC RMS must exceed 50, inactive AC RMS at most 5, and
dual-routed raw PCM must match exactly. Around each known square-wave
lag, require maximum correlation at least 0.90 within one sample.

Noise is a separately routed voice. The fixed shift clock setting is
3,072,000/512 Hz, eight PCM samples per shift at 48 kHz. The publicly
documented hardware LFSR width is not settled; 15 and 16 stages imply
candidate short periodic recurrences at lags 120 and 128. Report both
correlations and require a periodic recurrence at one candidate. A
white-noise control must not correlate at either candidate. This is
not a hardware conclusion about the width, exact taps, analog output,
or exact white-noise bit sequences.

## Reproduce native stand-in

Official Debian Mednafen 1.32.1+dfsg-2+b1 and rootless runtime libraries
at the SHA-256 pins documented in [CA6b](../ca6-audio/README.md).
The same public CLI WAV capture adapter is reused unchanged, with an
isolated temporary HOME per generated cartridge and SDL dummy
video/audio. No downloaded files or generated outputs retained in Git.
The [Mednafen NGP module documentation](https://mednafen.github.io/documentation/ngp.html)
says this implementation uses HLE BIOS and warns that CPU instruction
timing is not accurate. No external BIOS image is needed, and no
timing conclusion is based on this emulator.

Use the extraction commands under CA6b (the executable SHA is
`f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814`),
then from an arbitrary working directory:

```sh
LD_LIBRARY_PATH="$scratch/pkg/usr/lib/x86_64-linux-gnu" python3 -B "$repo/kernel/rocknix/tests/test-conformance-ca8-audio.py" --mednafen "$scratch/pkg/usr/games/mednafen" --exe-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814
```

## Public technical references

- [NgpCraft author hardware documentation, audio §§1 and 10.2–10.3](https://tixul.github.io/NgpCraft_dev_ref/04_Audio/Audio/):
  clock, frequency law, Z80 register ports, right/left attenuation,
  separate noise period and noise type/control. Its word-size audio
  control register notation and individual-byte names are inconsistent;
  explicit byte assignments are corroborated by the public MAME map.
- [MAME NGP public hardware map](https://github.com/mamedev/mame/blob/master/src/mame/snk/ngp.cpp),
  sound enable and Z80 gate byte positions and values, shared RAM, clock.
  This is an external source implementation, not the tested stand-in.
- [Zilog original Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf):
  ordinary immediate loads, absolute stores, interrupt disable and jump.
- [Toshiba TLCS-900 related-family instruction appendix](https://toshiba.semicon-storage.com/info/TMP91CY22FG_catalog_en_20010831_ALT00146.pdf?did=7768&prodName=TMP91CY22FG#page=169)
  and [TLCS-900/H opcode maps](https://fileformats.org/code/program/tlcs900/opcode-map/):
  direct store encoding. See also [CA8a](../ca8-ngp-video/README.md).
- [NGP cartridge format](https://fileformats.org/code/firmware/ngp/header/):
  ordinary header/load/entry layout.
- [Native-player developer discussion](https://www.forum.flashmasta.com/showthread.php?tid=52):
  evidence that 15 vs 16 noise stages was an unresolved hardware
  question; a single native emulator cannot settle it.

## Observed 2027-01-02

All 28 original cartridge pairs passed independent fixture checks and
28 fresh native Mednafen processes passed. 1,667,269 stereo PCM frames were
recorded cumulatively; 672,000 steady stereo frames (1,344,000 scalar
observations) were scored. Both machines produced the nominal integer
tone lags exactly (100, 153, 207 samples), all active-side correlations
rounded to 1.000000. Silence and blocked sides were exactly zero in
steady AC, and every dual-routed PCM pair matched exactly. All periodic
noise cases correlated 1.000000 at lag 120 and approximately -0.0227
at lag 128; both white-noise controls had absolute correlations below
0.018 at both. That describes this stand-in's 120-sample behavior,
not an assertion of a physical T6W28 shift-register width.

Not covered: the other selectable noise rates, tuned independent noise
period interacting with active tone 2, arbitrary attenuator steps,
DACs, simultaneous mixed voices, analog amplitude, sound transients,
matched birdOS emulator or hardware behavior.
