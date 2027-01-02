# CA11c — original ColecoVision SN76489 sound-only witnesses

Ten original 32 KiB linear cartridges contain only a small direct-entry Z80
program with ordinary output instructions: mute all channels, program tone and
noise registers while muted, enable one channel as required, and halt. Each
write is separated by eight NOPs (32 T-states plus other instruction cycles).
There is no game, BIOS, firmware, music, user data or save operation. Independent
register decoding checks the final three 10-bit tone dividers, the noise mode,
and all four attenuation codes; the expected state is not taken from executing
the emitter. The existing direct-start cartridge convention is documented in
[CA11a](../ca11-coleco-video/README.md).

## Reproduce

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-audio.py --fixture-only
```

The optional `--out` must name a nonexistent directory; it receives ten original
`.col` files. Default without the native facilities reports fixture checks then
exits 77. The native witness uses the exact SHA-pinned, independently built
Debian GPL Z80Ex CPU library (as in CA11a), and LGPL-2.1-or-later Game_Music_Emu
0.6.3 (GME), whose public C ABI renders a PSG trace. Package references and hashes
derive from the verified Debian package index and match the official packages:
[Z80Ex 1.1.21](https://packages.debian.org/trixie/libz80ex1),
[libgme0 0.6.3](https://packages.debian.org/trixie/libgme0); extracted package
copyright files confirm respective licenses. Download into disposable scratch
only; keep binaries and generated diagnostics out of Git.

```sh
curl --fail --location --output z80ex.deb 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
printf '%s  %s\n' fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829 z80ex.deb | sha256sum -c
dpkg-deb -x z80ex.deb libs
curl --fail --location --output gme.deb 'https://deb.debian.org/debian/pool/main/g/game-music-emu/libgme0_0.6.3-7+b2_amd64.deb'
printf '%s  %s\n' fbcef23f20099dd7b88a3d9edb79482359b2ab845632acb929313df7d2c5b6b7 gme.deb | sha256sum -c
dpkg-deb -x gme.deb libs
```

From the repository root, supply the absolute extraction path `LIBS`:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-audio.py --z80ex "$LIBS/usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21" --gme "$LIBS/usr/lib/x86_64-linux-gnu/libgme.so.0.6.3"
```

Libraries are checked against fixed SHA-256 values
`788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4` and
`b5d824b8774a8d934e796464ebd45f161f2d7c455ad16e25b0cacf84c638ae70` respectively.

## Evidence: host CPU and chip renderer, not full console

Jan 2 2027, two separate process invocations and separate output directories.
All ten output files and all logs, including PCM hashes, matched byte-for-byte.
Per process: 20 actual independent Z80 CPU initializations at the original
cartridge entry and 238 matching actual PSG port writes; 20 independently
initialized native GME chip-renderer runs, 960,000 stereo PCM frames.
Within each pair the actual CPU write trace and every PCM sample repeat exactly.
The trace records OUT instruction start T-states, not physical bus-edge timing;
VGM transport quantizes them to 44.1 kHz command intervals, then the native chip
renderer produces 48 kHz signed PCM. Both output lanes are exact duplicates,
as expected from mono output. Correlation measures the steady final half second
of each one-second PCM observation.

| Diagnostic | Independent expected lag (samples at 48 kHz) | Observed lag | Correlation |
|---|---:|---:|---:|
| Tone 0, divider 233 | 99.981422 | 100 | 0.999999 |
| Tone 1, divider 317 | 136.026227 | 136 | 0.999967 |
| Tone 2, divider 157 | 67.369456 | 67 | 0.996932 |
| Tone 0, attenuation code 3 | 99.981422 | 100 | 0.999999 |

Silence steady AC RMS was 0. The quiet/full tone RMS ratio observed was
0.484375 vs nominal 6 dB ratio 0.501187; the comparison is deliberately a
coarse 0.45–0.56 window, not absolute analog amplitude accuracy. For the VGM
chip model expressly declared with 17-stage shift-register width and `0x000c`
feedback, the four periodic-noise selectors repeat at expected integer lags
117, 233, 467, and 1145 (tone-2-linked), with correlations respectively
0.995922, 0.993373, 0.999986, and 0.998162. White-noise control absolute
correlation at each candidate width's periodic lag remains below 0.017.
The test also reports 15/16-stage candidate correlations, without
attributing the declared software model to the exact physical console
revision. No noise bit-sequence equivalence or hardware noise-width proof.

The CPU executes real original cartridge instructions without the commercial
startup BIOS; VGM is used only as a generic container for this newly generated
non-musical register trace. Neither library is birdOS's pinned console core.
This is **not** full console startup, full emulator sound, READY/WAIT bus
simulation, control input, mixed-channel or all attenuation-level accuracy,
physical analog output, or hardware timing. Full native ColecoVision core
execution remains held pending approved freely redistributable bootstrap
inputs, as in CA11a. No emulator code or build recipe changed.

## Primary references

- Texas Instruments, [SN76489 datasheet](https://ftp.whtech.com/datasheets%20and%20manuals/Datasheets%20-%20TI/SN76489.pdf), frequency synthesis, attenuation and noise-control tables. Under the nominal NTSC 3,579,545 Hz clock, the tone period is `32*N` clocks for the 10-bit divider N.
- Coleco, [ADAM Technical Reference Manual](https://www.colecovisionadam.com/Coleco/adam/Documents/Manual/Coleco_ADAM_Technical_Reference_Manual.pdf), section 2.2.5 (sound generator: write-only port FF, TI controller and wait request), clock and bus sections. These establish normal programming interface, not exact hardware-revision audio calibration.
- Zilog, [Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf), LD, OUT, NOP, DI and HALT.
- VGM format maintainers, [VGM Specification](https://vgmrips.theclassicgamer.net/VGM_Specification), SN76489 clock, feedback, shift width and flags, command and timed waits. The declared 17-stage variant is a software test input, not a physical observation.
- GME upstream, [public C interface](https://github.com/libgme/game-music-emu/blob/master/gme/gme.h), loading input bytes and sampling to PCM.
