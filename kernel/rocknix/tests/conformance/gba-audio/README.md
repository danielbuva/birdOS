# CA3b — original GBA sound-channel witnesses

Original short nonmusical test signals only; no ROM data from games, proprietary
boot logo, BIOS, samples from recordings, or state/save operations. Eight
ordinary valid cartridges initialize the real MMIO sound channels with
one channel at a time (plus silence and a two-channel separation case).
The four digital FIFO bytes are `[-64,-64,+64,+64]`, placed in aligned EWRAM;
DMA uses a fixed source and ordinary FIFO request timing. No buffer walking or
DMA outside the single valid source word. Built-in cartridge entry, stack,
no interrupts, no user data.

## Independent expectation

From GBA PSG clock equations, `N` is the frequency field: pulses use
`131072/(2048-N)` Hz, 32-sample wave uses `65536/(2048-N)` Hz.
The short noise shift register repeats after 127 steps, each at
`524288/(ratio * 2^(shift+1))` Hz. For ratio 2 and shift 3 this is
16384 steps/s. Direct Sound timers overflow at `16777216/(65536-reload)`
Hz at prescaler 1. A four-sample repeated word therefore repeats at a quarter
of that rate. The output routes are independently specified in the test:

| Scene | Active route | Repetition at observed 32768 PCM frames/s |
| --- | --- | ---: |
| silent | neither | AC silent |
| pulse1 | left | 64 frames |
| pulse2 | right | 32 frames |
| wave | identical both | 64 frames |
| noise-short | left | 254 frames |
| FIFO A, timer 0 | left | 32 frames |
| FIFO B, timer 0 | right | 16 frames |
| FIFO A timer 0 and B timer 1 simultaneously | left and right respectively | 32 and 16 frames |

The libretro public audio callback provides interleaved PCM and declared
sample rate. After 24 startup frames, collect exactly 120 video-frame calls;
check PCM count against declared frame/sample rates, final 0.5 second AC RMS,
quiet opposite channel, duplicate stereo wave, expected autocorrelation near
the predicted sample lag and reject a matching half-period. Both independent
builds are separately initialized and their full collected PCM compared
byte-for-byte. This is period/routing and repeatability evidence, not a complete
independent amplitude, DAC filter, waveform phase/ordered-sample, envelope,
sweep, 15-bit noise, wave bank switching, direct sound underflow or hardware
frequency response oracle. No device or performance claim.

Primary public programming documentation, consulted 2027-01-02:
- [GBATEK GBA sound controller](https://problemkaputt.de/gbatek.htm#gbasoundcontroller), PSG and DMA Sound frequency/route, FIFO semantics and timer equations.
- [GBATEK GBA I/O reference (public Markdown rendering)](https://rust-console.github.io/gbatek-gbaonly/), sound register and DMA/timer register layouts.
- [GBAdev GBA audio introduction](https://gbadev.net/gbadoc/audio/introduction.html), sound register map.
- [Libretro frontend API](https://github.com/libretro/RetroArch/blob/master/libretro-common/include/libretro.h), external callbacks and reported AV timing.

## Reproduction

`python3 -B kernel/rocknix/tests/test-conformance-gba-audio.py --fixture-only`
requires Apache-2.0 with LLVM exceptions-licensed LLVM clang and LLD 19.1.7 ([source tag](https://github.com/llvm/llvm-project/releases/tag/llvmorg-19.1.7)); specify `--clang`/`--lld` if needed. Two distinct temporary directories per ROM, independent linker and checksum steps, complete 65536-byte ROM comparison. No generated binaries retained. Missing tools or optional native replay default give explicit skip (77).

The host stand-in is the official Debian `libretro-mgba` package, 0.10.5+dfsg-1,
from the verified Debian package index (not birdOS's pinned core). In disposable
scratch:

```sh
curl --fail --location --output mgba.deb 'https://deb.debian.org/debian/pool/main/m/mgba/libretro-mgba_0.10.5+dfsg-1_amd64.deb'
echo '1d9453b2ca123f1ff56ab5a5ab0c3b41a402df83f37578c90843fe40042e720c  mgba.deb' | sha256sum -c
dpkg-deb -x mgba.deb mgba
```

Use the extracted core path and hash:

```sh
python3 -B kernel/rocknix/tests/test-conformance-gba-audio.py --core /path/to/mgba/usr/lib/x86_64-linux-gnu/libretro/mgba_libretro.so --core-sha256 1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f
```

Host result, Debian LLVM 19.1.7: eight pairs of byte-identical cartridge
builds; 16 actual core game initializations, 65,880 stereo PCM frames each,
1,054,080 total retained frames. Each run has predicted sample lag exactly,
correlation 1.0000; isolated opposite channel AC RMS and both silence routes
0.00. Wave L/R exactly identical. A/B two-timer case both predicted lags
present separately. Each pair's full collected PCM exact across reinitialization.
Initial trial attempted DMA from cartridge ROM, which is outside the DMA1/2
source address range; corrected the fixture to an aligned fixed EWRAM word,
then all eight native cases passed. No emulator implementation changed.
