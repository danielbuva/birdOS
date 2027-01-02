# CA10i — Atari 7800 TIA sound, native generator-tick witness

**Host independent CPU and actual independent TIA generator implementation.**
31 original 48 KiB linear A78 payloads program ordinary TIA AUDC, AUDF and
AUDV registers for the two audio generators (15h..1Ah). No commercial ROM,
BIOS, music, external assets, saves or state files. The independent BSD
py65 CPU executes the emitted 6502 bytes and the bounded model records
register writes. The captured final register values, not a fixture's
anticipated values, are then passed to two **unmodified Stella 7.0
AudioChannel** instances compiled from pinned freely licensed source.
A small original GPL-2.0-or-later wrapper calls the two ordinary generator
phases once per logical tick and obtains each channel's actual volume
counter output. No save/load method is invoked. This is not a full Atari
7800 machine, external PCM audio, board timing or analog mixer.

The CPU setup first mutes both channels, sets each mode and divider, then
writes the requested steady volume. The original encoder and analytical
oracle are CC0. The 31 cases include silence, ten documented steady
tone/periodic-noise modes on each route alone, and ten simultaneous
pairings (five combinations and their swaps). The independent oracle
checks exact shortest positive recurrence on the final 2,048 native
ticks of each 4,096-tick channel trace, and exact zero/volume levels.
Simultaneous route outputs are compared byte-for-byte with their
corresponding isolated channel outputs, including startup.

| AUDC | AUDF | Expected native-tick recurrence |
|---|---:|---:|
| 1 | 2 | 45 |
| 4 | 5 | 12 |
| 5 | 7 | 16 |
| 6 | 3 | 124 |
| 8 | 0 | 511 |
| 9 | 2 | 93 |
| A | 4 | 155 |
| C | 3 | 24 |
| D | 5 | 36 |
| E | 1 | 186 |

The periods are from the public hardware recurrence/divider tables:
AUDC selects a counter/polynomial recurrence, AUDF+1 divides the
generator clock. The reference uses explicit literal expected periods;
it does not copy the native implementation's polynomial transitions.
The earlier CA10d 2600 SDL PCM observation showed a one-sample discrepancy
on mode 8; this direct, unresampled chip-tick experiment obtains the
expected 511 ticks in both routes. It does not establish the cause of
the earlier PCM discrepancy and does not change that test's criterion.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari7800-audio.py --fixture-only
```

The exact py65 1.2.0 BSD wheel is the same pin as CA10b/f/h,
[official PyPI metadata](https://pypi.org/pypi/py65/1.2.0/json).
The Stella 7.0+dfsg source is from the [official Debian package listing](https://packages.debian.org/source/trixie/stella).
The SHA256 of the upstream source archive appears in the Debian
[.dsc metadata](https://deb.debian.org/debian/pool/main/s/stella/stella_7.0+dfsg-2.dsc);
we matched that SHA256 from the official HTTPS metadata and pinned it.
This is not a claim that the maintainer signature was separately verified.
The upstream GPL license is present in the archive. Download in disposable
scratch only (no binaries/archives in Git):

```sh
curl --fail --location --output py65-1.2.0-py2.py3-none-any.whl 'https://files.pythonhosted.org/packages/f6/3d/7171f8401bb3cf058d233af314d3e314a348488bd22b2143b3591566a172/py65-1.2.0-py2.py3-none-any.whl'
printf '%s  %s\n' 8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7 py65-1.2.0-py2.py3-none-any.whl | sha256sum -c
curl --fail --location --output stella.tar.xz 'https://deb.debian.org/debian/pool/main/s/stella/stella_7.0+dfsg.orig.tar.xz'
printf '%s  %s\n' 69ac3220d37dbd6da3d2de9fffa5971bf93dd24b258613e3c4f86b4c2dd5bbe0 stella.tar.xz | sha256sum -c
```

From repository root (G++ 14.2 tested):

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari7800-audio.py --py65-wheel /path/to/py65-1.2.0-py2.py3-none-any.whl --stella-source /path/to/stella.tar.xz
```

Both digests are checked before use. The adapter extracts only the
required named source files, not any game or demo ROM, builds the
unaltered AudioChannel and links the original Serializer translation
unit for required virtual methods (never called), then deletes the
temporary build. No upstream source is modified or committed.
Optional `--out DIR` creates a new directory containing generated A78
payloads and actual native interleaved unsigned channel tick bytes.
Default without the CPU and chip witness returns 77.

January 2, 2027: two separate processes independently built the wrapper
and ran all 31 original CPU programs, 248 exact TIA register writes,
253,952 actual generated channel-tick samples per process, 81,920 exact
simultaneous-versus-isolated route comparisons. All shortest periods and
volume ranges matched. Each of the 62 native route traces and all 31
A78 payloads reproduced byte-for-byte across separate runs (62 files:
one A78 and one interleaved tick file per case). Explicit fixture-only
passed and default returned 77. This proves chip-generator recurrence and
route isolation in the stand-in, **not** analog mixing, audio buffering,
real interleaving with CPU execution, TIA bus clock, birdOS core or
device behavior. Actual 7800 full emulation remains held.

## Technical sources

- [Atari 7800 Software Guide, TIA audio register descriptions](https://7800.8bitdev.org/index.php/7800_Software_Guide)
  independent mode and frequency-divider tables.
- [Martin Korth, Atari 2600 specifications, TIA audio](https://problemkaputt.de/2k6specs.htm):
  independent documented recurrence and clock details; also referenced in CA10d.
- [Stella upstream source](https://github.com/stella-emu/stella)
  independent native AudioChannel implementation; direct generator ticks,
  not frame or PCM resampling.
