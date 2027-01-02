# CA9b — WonderSwan and WonderSwan Color PSG diagnostics

**Host artifact and independent native stand-in only, January 2, 2027.**
Thirty-eight original 128 KiB cartridge images alternate between synthesized
steady isolated square waves or LFSR noise and silent controls; no music,
licensed game content, BIOS, saves, or protected project implementation is
used. Each fixture is assembled independently in two folders, checked for
header, checksum, waveform data and ordinary final PSG writes, then compared
byte-for-byte. The original assembly is CC0-1.0.

From the repository:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca9-audio.py --fixture-only
```

Requires GNU assembler and objcopy 2.44 (already available in the cloud;
[upstream release](https://ftp.gnu.org/gnu/binutils/binutils-2.44.tar.xz)).
The host tool SHA values are recorded in [CA9a](../ca9-wonderswan-video/README.md).
Without native stand-in, default runs the fixture gate and returns 77.
Optional `--out NEW_DIR` emits original cartridge files to a fresh directory
only; do not retain cartridge outputs in Git.

## Independently predicted periods

The 3,072,000 Hz CPU/sound clock divided by `2048 - frequency register`
sets the sample counter advance. Four 32-position isolated waveforms at
128, 192, 256 and 320 clocks per position thus repeat every 4,096, 6,144,
8,192 and 10,240 clocks. Volume register high/low nibbles independently
select left/right amplitude; each isolated channel is tested left, right
and both. The channel 4 LFSR is tested with all six short modes (2 through 7)
at 128 clocks per advance; sequence lengths 254, 217, 73, 63, 42 and 28
are documented. Both sides are enabled in these cases. The two additional
all-disabled controls cover silence on both header/model choices.

At 48 kHz, predicted lags are:

| Case | Expected PCM samples | Native observed |
|---|---:|---:|
| Wave 1 | 64 | 64 |
| Wave 2 | 96 | 96 |
| Wave 3 | 128 | 128 |
| Wave 4 | 160 | 160 |
| Noise tap 2 | 508 | 508 |
| Noise tap 3 | 434 | 434 |
| Noise tap 4 | 146 | 146 |
| Noise tap 5 | 126 | 126 |
| Noise tap 6 | 84 | 84 |
| Noise tap 7 | 56 | 56 |

The reference derives these from independently encoded physical periods,
not emulator output. The check uses the final 24,000 samples per side
after startup, subtracts DC, requires active-channel RMS >50, inactive
RMS <=5, correlation >=.95 at the nearest period (within one sample),
and exact PCM equality for both-routed lanes. It does not compare
amplitude to the physical DAC, claim an exact phase/noise bit sequence,
or normalize away stereo channel placement. For every active lane in
this replay, correlation was 1.0 and all period predictions matched exactly.

## Native stand-in replay

Debian Mednafen 1.32.1+dfsg-2+b1 is not birdOS's pinned core. It is the
same SHA-verified, freely licensed distribution package and dependencies
as documented by [CA6b](../ca6-audio/README.md). Follow the exact
download/checksum/extraction commands in that reference, then run:

```sh
LD_LIBRARY_PATH="$scratch/pkg/usr/lib/x86_64-linux-gnu" python3 -B "$repo/kernel/rocknix/tests/test-conformance-ca9-audio.py" --mednafen "$scratch/pkg/usr/games/mednafen" --exe-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814 --jobs 4
```

The test reuses CA6b's public CLI WAV adapter (fresh process/HOME per ROM,
headless SDL software video/audio, signed 16-bit stereo 48 kHz). In the
observed run all 38 native processes passed, recording 2,243,588 stereo
frames across variable duration captures. Exactly 912,000 steady stereo
frames (1,824,000 scalar samples) were checked. All retained active signals,
inactive lanes and exact both-route checks passed. The host pass is not
the physical console, actual birdOS core, or a latency/performance result.

Remaining CA9 audio work: long-tap LFSR modes 0/1 and phase/bit-exact noise;
channel 2 voice PCM, channel 3 sweep, Color-only Hyper Voice, mixing multiple
channels, transitions, every volume step, and physical speaker/headphone
routing. The current corpus covers all four shared wavetable channels and
six noise modes, not all audio extensions or exact analog behavior.

## Public hardware specification sources

- [WSdev Sound](https://ws.nesdev.org/wiki/Sound), wavetable RAM, frequency,
  volume, channel control, headphone output and LFSR mode lengths.
- [Wonderful libws port definitions](https://wonderful.asie.pl/doc/libws-v2-indev/ports_8h_source.html),
  corroborating noise control, mode bits and output register.
- [WSdev Timing](https://ws.nesdev.org/wiki/Timing), master and sound clocks.
- [WSdev Memory map](https://ws.nesdev.org/wiki/Memory_map), internal sound
  wave area and restrictions.
- [WSdev ROM header](https://ws.nesdev.org/wiki/ROM_header), compatible
  128 KiB footer, reset entry, color flag and checksum.
- [Wonderful platform overview](https://wonderful.asie.pl/wiki/doku.php?id=wswan%3Aplatform_overview),
  shared audio modes and Color-only Hyper Voice.
- [Mednafen command-line documentation](https://mednafen.github.io/documentation/mednafen.html#Section_command_line),
  WAV capture boundary.
