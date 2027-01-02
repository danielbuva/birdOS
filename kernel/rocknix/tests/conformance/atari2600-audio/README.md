# CA10d — Atari 2600 original isolated TIA audio witness

Independent source/host evidence; no game, BIOS, music, or external assets.
Twenty-one original 4 KiB NTSC cartridges: silence and ten ordinary TIA
AUDC modes for each of the two independent audio generators. The ordinary
3+37+192+30 scanline WSYNC loop keeps the display blank while the selected
generator produces one constant diagnostic tone or periodic noise. The
other generator is muted. The small original CPU emitter is shared from
[CA10a](../atari2600-video/README.md); an independent straight-line setup
decoder verifies all six audio register values. Compare complete ROM bytes
between separate output directories, including vectors.

The independent oracle uses a nominal 315/88 MHz color oscillator and
two audio ticks per 228-clock scanline (31,399.5215 Hz). AUDF+1 divides
that rate; the mode-specific recurrence (2, 6, 31, 93 or maximal polynomial
periods 15, 31, 511) determines the expected recurrence in 48,000 Hz PCM.
This is a recurrence test, not waveform reconstruction or exact
analog amplitude. No project emulator/build is changed.

## Replay

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari2600-audio.py --fixture-only
```

Without an explicit native executable the fixture checks run and then exit
77 (skip), not a native success. Use an independently packaged Stella
7.0+dfsg-2 amd64 host stand-in, not the birdOS-pinned emulator. See the
[CA10a verified Debian package pin](../atari2600-video/README.md) for its
signed-index provenance. Reproduce the exact executable outside the tree:

```sh
curl --fail --location -o stella.deb 'https://deb.debian.org/debian/pool/main/s/stella/stella_7.0+dfsg-2_amd64.deb'
echo 'f5ced781bcd3ce0b5cd40a5808effe8c05cd05816b6d1ca64289d8685cfefac9  stella.deb' | sha256sum -c
dpkg-deb -x stella.deb stella
python3 -B kernel/rocknix/tests/test-conformance-atari2600-audio.py --stella "$PWD/stella/usr/bin/stella"
```

The adapter also checks the exact executable SHA256
`251afb191f453a1b4272a0c6d37c5ca74e0c28c11cb687e31c18a906032a4131`.
It uses standard SDL2 dummy video/disk audio backends in a fresh disposable
HOME per process. Stella logs confirm 48 kHz and two-channel duplicated
mono output; the disk file is decoded as little-endian float32 pairs;
all first 72,000 pairs must be finite, in range, and left/right equal.
The only scored windows are 24,000–47,999 and 48,000–71,999 after startup,
not dynamically searched. A non-silent window must have AC RMS > 0.01,
correlation >= 0.93 and measured near-expected recurrence within one sample
of the independently predicted nominal clock value. The silent control
must have zero AC. The near-expected search is bounded to rounding ±2
integer samples; this does not rule out every shorter recurrence or global
phase change. The test returns nonzero on any strict difference, after
printing all differences over the fixed windows.

## Observed 2027-01-02, cloud host only

42 fresh native processes produced 3,077,120 stereo frames (total recording
length is host scheduling dependent), 2,016,000 scored steady stereo
frames, 84 fixed observation windows. In addition to equal duplicate mono
output, the silent control and 72 active windows pass the strict rule.
Eight other windows fail the nominal one-sample gate (mode 8 on both
channels). The minimum observed correlation for active windows was
0.940462. Early exploratory capture with less buffering had audio underruns;
the final test explicitly uses fragment-size setting 1024, headroom setting 6
and buffer setting 12. Scheduling remains a host limitation.

| AUDC (hex) | AUDF | Expected nominal PCM lag | Observed both channels |
|---|---:|---:|---:|
| 1 (poly4) | 5 | 137.5817 | 137 |
| 4 (pure) | 19 | 61.1474 | 61 |
| 5 (pure) | 23 | 73.3769 | 73 |
| 6 (pure) | 4 | 236.9463 | 237 |
| 8 (poly9) | 0 | 781.1584 | **780, strict difference** |
| 9 (poly5) | 3 | 189.5570 | 189 |
| A (pure) | 6 | 331.7248 | 331 |
| C (pure) | 11 | 110.0654 | 110 |
| D (pure) | 13 | 128.4096 | 128 |
| E (pure) | 2 | 426.5033 | 426 |

For mode 8, measured 780 in all eight windows, correlations
0.985764–0.985785. The independently known nominal 60-frames/s convention
would imply 262×60×2 = 31,440 ticks/s and a PCM lag near 780.15 for a
511-step period. That numerical agreement suggests a potential difference
between host scheduling/resampling cadence and physical oscillator cadence;
it does **not** establish the cause or a Stella or birdOS defect. Do not
relax the physical-clock criterion or claim a pass. Further investigations
could use a direct hardware clock or unresampled native samples. Other
combined polynomial modes, simultaneous-channel analog mixing, exact LFSR
state, amplitude, PAL, matched birdOS core and hardware remain unverified.

## Sources

- [Stella Programmer's Guide (Atari, 1979)](https://atarihq.com/danb/files/stella.pdf),
  synchronization and TIA sound register descriptions.
- [Atari 7800 Software Guide, Atari TIA overview](https://7800.8bitdev.org/index.php/7800_Software_Guide),
  both channel register values and mode/divider table.
- [Martin Korth, Atari 2600 Specifications, audio](https://problemkaputt.de/2k6specs.htm),
  independent reverse-engineered audio clock and recurrence lengths.
- [Stella official documentation](https://stella-emu.github.io/docs/index.html)
  audio parameters; [SDL2 official FAQ](https://wiki.libsdl.org/SDL2/FAQUsingSDL)
  disk audio driver.
