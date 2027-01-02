# CA11d — original MSX1 AY-3-8910 register and tone witnesses

Eight original, deterministic 16 KiB AB-header MSX1 cartridges start at their
own INIT entry and use ordinary `OUT` to PSG register-select port A0 and data
port A1, then HALT. They cover isolated tones A/B/C, a lower fixed volume,
shared noise routed individually to A/B/C, and silence. Each port write has
eight NOPs for ordinary timing. Port A remains input and B output; the I/O
data registers are never written. No firmware, BIOS, game, melody, samples,
user data or saves. Independent static instruction decoding and expected
register values precede the optional native CPU and chip renderer checks.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-audio.py --fixture-only
```

Default without explicitly supplied pinned tools also runs the host fixture
checks then returns 77. `--out` names a nonexistent disposable directory for
the eight original ROMs, never retained in Git. The CPU witness is the same
verified freely licensed [Debian Z80Ex](https://packages.debian.org/trixie/libz80ex1)
1.1.21-2+b2 package as CA11a and CA11c (GPL). Its exact package and library
hashes and extraction command are in [CA11c](../ca11-coleco-audio/README.md).
The chip renderer is the independent MIT-licensed
[emu2149](https://github.com/digital-sound-antiques/emu2149/tree/441f3dc295a9b82db16921461f0678b483db8304),
commit `441f3dc295a9b82db16921461f0678b483db8304`. Its source is fetched and
verified separately; the test runs a fresh native library build in an owned
temporary directory without changing any emulator recipe or committing any
third-party code. Example scratch preparation:

```sh
D=$(mktemp -d)
mkdir "$D/emu2149"
for f in emu2149.c emu2149.h LICENSE; do
  curl --fail --location --output "$D/emu2149/$f" "https://raw.githubusercontent.com/digital-sound-antiques/emu2149/441f3dc295a9b82db16921461f0678b483db8304/$f"
done
(cd "$D/emu2149" && sha256sum -c <<'SUM'
07fc71c1c43d37f36bc24e0ecddd3db3e2d25c89b8383360fcffaa12b4e82a79  emu2149.c
58acf90feeb2ee07cb85af2b2df9e034cb45a385fffcd826410dd06577127044  emu2149.h
e0db14654c1f977ec384c3fad3baf6e1f4d21c8369946823bbb6d4e06ebc372b  LICENSE
SUM
)
curl --fail --location --output "$D/z80ex.deb" 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
printf '%s  %s\n' fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829 "$D/z80ex.deb" | sha256sum -c
dpkg-deb -x "$D/z80ex.deb" "$D/libs"
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-audio.py --z80ex "$D/libs/usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21" --emu2149-source "$D/emu2149"
```

## Primary hardware references

- [MSX Technical Data Book](https://map.grauw.nl/resources/system/msxtech.pdf), PSG and I/O.
- [MSX2 Technical Handbook, chapter 5](https://github.com/Konamiman/MSX2-Technical-Handbook/blob/master/md/Chapter5a.md), PSG register semantics and nominal clock 1,789,772.5 Hz (MSX CPU clock divided by two).
- [General Instrument AY-3-8910/8912/8913 datasheet](https://amigan.yatho.com/AY-3-8910.pdf), tone period 16×12-bit divisor in chip clocks; mixer and volume registers.
- [Zilog Z80 User Manual](https://www.zilog.com/docs/z80/um0080.pdf), LD, OUT, NOP, DI and HALT.

## Host evidence, 2027-01-02

Native Linux x86-64 GCC 14.2.0-19. Two separate invocations built the chip
renderer independently, generated all eight original cartridge files into
different directories, and produced byte-identical ROMs and logs. In each
invocation: 16 actual CPU initializations, 452 actual PSG port writes, every
trace equal to independent static decoding; 1,789,760 mono PCM samples across
16 separately initialized chip-renderer runs, every sample repeat-exact.
The OUT instruction-start times are quantized to nearest sample (not exact
bus edges); native renderer uses its own documented AY mode, no internal
clock divider, quality conversion off, integer nearest API clock 1,789,773
Hz and direct sample rate 223,721 Hz (approximately 1/8 master clock). Score
steady samples after a settling interval, nominal hardware independent
period formula `16×N×rate/1789772.5`.

| Tone | Divider | Predicted nearest lag (samples) | Correlation at lag |
|---|---:|---:|---:|
| A | 233 | 466 | 1.000000 |
| B | 317 | 634 | 1.000000 |
| C | 157 | 314 | 1.000000 |
| A, lower volume code 12 | 233 | 466 | 1.000000 |

All four square-wave half-period correlations are below -0.98, silence
exact zero, quiet/full AC RMS ratio 0.509804 (not an analog level test).
Noise-only on each of the three mixer channels gives identical PCM hashes,
nonconstant two-level output and peak absolute correlation 0.051443 at the
specified short candidate lags (2,4,8,16 times divider). This checks routing
and rejects an erroneous short periodic square wave; it does not presume an
undocumented exact noise bit-sequence or validate physical LFSR details.
The initially tried GME 0.6.3 VGM AY transport returned silence for a valid
AY trace, so the test explicitly uses emu2149 rather than claiming a GME
AY result. No envelope, mixed-channel/absolute analog level, other mixer
modes, full MSX VDP/BIOS/console execution, matched birdOS core, or hardware
claim. No production changes and no downloaded/generated assets retained.
