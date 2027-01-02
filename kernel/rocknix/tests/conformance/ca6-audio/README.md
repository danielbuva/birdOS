# CA6b — SMS/Game Gear programmable sound generator witness

**Host and native independent stand-in only, not a birdOS emulator build or
handheld.** Twenty-four original diagnostic 32 KiB cartridges (10 SMS,
14 Game Gear) emit steady isolated synthesized tones or noise from the
console PSG, not music. No external ROM, BIOS, assembler or other copyrighted
content included. The Python standard library generates the machine code
and computes independent sample period and routing expectations. The test
reconstructs the final tone, attenuation, noise and routing registers from
emitted instructions and verifies header/checksum and exact independent
folder builds.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca6-audio.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca6-audio.py --fixture-only --out /tmp/ca6-audio-original
```

Default without a supplied executable performs fixture checks then exits 77
(no native replay). Output directory is optional and must be new; do not
store generated cartridges or captures in Git. Each cartridge mutes all
channels, initializes three tone dividers, sets the noise control, configures
GG stereo when applicable, unmutes only one attenuator and idles. The
silence case keeps every attenuator muted. No memory write/restore or other
stateful operations beyond ordinary CPU initialization and PSG writes.

## Independent expectation

For nominal NTSC PSG clock 3,579,545 Hz and divider `n`, a square wave
period is `32*n/clock`. Four periodic-noise settings shift a 16-bit Sega
LFSR at `clock/512`, `clock/1024`, `clock/2048`, or tone generator 3
frequency (`clock/(32*n)`). The waveform repeats after 16 shifts. The
white-noise cases exercise two shift rates and discriminate them from the
short-period noise waveform, rather than claiming exact white-noise bits.
Game Gear headphones route bits 4–7 left and bits 0–3 right, independently.
SMS is mono (duplicated in a stereo monitor). GG cases cover every channel
left-only and right-only, plus tone2 and noise both-sided. Mono SMS and GG
all-muted controls are silent.

With stereo signed 16-bit PCM at 48 kHz, use the final half-second, remove
DC, check active-channel RMS >50 and inactive RMS ≤5, and check dual-routed
PCM equality. For periodic waveforms, round to nearby sample lags, then
require the measured maximum correlation ≥0.90 and within one sample of
nominal period. For white noise require absolute correlation <0.45 at the
corresponding short periodic noise lag. This is a periodicity and routing
check, not an assertion of exact pitch or analog amplitude, duty-cycle at
physical output, exact white-noise LFSR state, or full mixer equivalence.

### Public primary specifications

- [Sega Mk3 Hardware Reference Manual Rev. 1](https://www.shadow-eclipse.net/tipus_manuals/consoles/sega/Sega%20Master%20System%203%20Manual.pdf),
  PSG pp. 27–29 (tone/noise controls and port $7F); mirrored original manual.
- [Sega Game Gear official development manual](https://www.smspower.org/Development/GGOfficialDocs),
  PSG Manual and sound distribution register (headphones, port $06).
- [Sega Master System Service Manual](https://markfixesstuff.com/wp-content/uploads/2026/11/Sega-Master-System-Service-Manual.pdf#page=4),
  nominal 3.579545 MHz clock, tolerance ±30 Hz in service check.
- [Texas Instruments SN76489(A) data manual](https://ftp.whtech.com/datasheets%20and%20manuals/Datasheets%20-%20TI/SN76489.pdf),
  divider and selectable noise shift rate; Sega's integrated variant uses 16
  stages as corroborated by hardware observations in
  [SMS Power SN76489 notes](https://www.smspower.org/Development/SN76489).
- [Zilog Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf),
  original Z80 instruction encodings and I/O writes.

## Verified independent native replay, 2027-01-02

Debian Mednafen 1.32.1+dfsg-2+b1 (not birdOS-pinned), from the signed Debian
package index. Its public command-line `-soundrecord` writes MS WAV; see
[Mednafen CLI documentation](https://mednafen.github.io/documentation/mednafen.html#Section_command_line).
The adapter runs a fresh process for every cartridge in a disposable HOME,
SDL dummy video/audio, softfb renderer and SDL output at 48 kHz, stopping
orderly after sufficient recorded audio. No physical output, real saves,
BIOS, or game data. Rootless extracted runtime dependencies were needed;
all packages downloaded at fixed SHA-256 and kept outside Git. Reproduce
from a temporary directory (adjust repository path):

```sh
set -eu
repo=/path/to/birdOS
scratch=$(mktemp -d)
cd "$scratch"
while read -r hash path; do
  curl --fail --location --output package.deb "https://deb.debian.org/debian/$path"
  printf '%s  package.deb\n' "$hash" | sha256sum -c
  dpkg-deb -x package.deb pkg
done <<'PINS'
39f95eb98913262b64a2ddc7d1659f8ecfbcf16ad3f18dc856e4bb2a3903a090 pool/main/m/mednafen/mednafen_1.32.1+dfsg-2+b1_amd64.deb
87848153b51aaacb91003a05abca6f999dac3ce88d158fe072dcc2d00d47857b pool/main/libt/libtrio/libtrio2_1.16+dfsg1-5+b2_amd64.deb
462ebce2c12438ebd8c76788223137596438d48266b93f5fb908849ac8d40ad8 pool/main/libv/libvorbisidec/libvorbisidec1_1.2.1+git20180316-8+b1_amd64.deb
f3032201fe2928a87e13f05ce256ff3ac2a7860c7e594dc51ae6d7348a4466ce pool/main/l/lzo2/liblzo2-2_2.10-3+b1_amd64.deb
PINS
LD_LIBRARY_PATH="$scratch/pkg/usr/lib/x86_64-linux-gnu" python3 -B "$repo/kernel/rocknix/tests/test-conformance-ca6-audio.py" --mednafen "$scratch/pkg/usr/games/mednafen" --exe-sha256 f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814
```

All 24 captures passed. In this run the total recorded sample frame count
was 1,415,415 (not a performance metric; recording length varies). Each
case checks exactly 24,000 steady samples per side, 576,000 stereo frames
or 1,152,000 scalar observations across the set. Observed silence and
inactive GG channels were exactly zero; both-routed channels matched.
Period observations (48 kHz samples, both systems and all routing variants):

| Scene | Independent lag | Observed lag | Smallest correlation (rounded) |
|---|---:|---:|---:|
| tone0 | 85.392 | 85 | .99682 |
| tone1 | 148.899 | 149 | .99988 |
| tone2 | 41.623 | 42 | .99370 |
| periodic0 | 109.851 | 110 | .99843 |
| periodic1 | 219.702 | 220 | .99706 |
| periodic2 | 439.403 | 439 | .99741 |
| periodic-follow | 363.881 | 364 | .99972 |

White-noise absolute correlation at the short periodic lag ranged from
.00016 to .00681 (SMS/GG, fixed rates 0 and 2). No runtime failure.

Not covered: exact noise bit sequences, white noise rates 1/3, all volume
steps and transients, mixing several active channels, optional SMS FM,
PAL frequency, emulator/device latency, analog output or birdOS's actual
matched emulator build. These require separate tests; this is not a claim
of complete CA6 audio coverage.
