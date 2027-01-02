# CA10j — Lynx ordinary Mikey square-wave generators and routing

**Host actual independent CPU and native sound chip implementation.**
Seventeen original Lynx 65C02 RAM-loaded BLL/BS93 objects program the
four Mikey audio register groups (FD20h..FD3Fh) and stereo-enable
register FD50h. No commercial ROM, BIOS, music, firmware, save/state file
or external audio is supplied. The original emitter and analytical
expectations are CC0. The test executes the actual original RAM object
in pinned BSD py65's 65C02 CPU, compares the complete observed register
write trace to the intended ordinary configuration, then sends **those
actual observed writes in order** to a freshly reset independent native
Mikey chip instance (laoo/Valley Bell libvgm, MIT implementation).
The thin original C wrapper calls only chip initialization, register
writes, native update and cleanup; no full console, save/load, audio
device, or wall-clock playback.

Each generator is configured while stopped, using feedback tap 0,
normal non-integrating output, and its own timer. The original Epyx
hardware documentation describes inverted XOR feedback and a reload
period of (backup+1) × prescaler. With only tap 0 selected the single
output bit toggles at every reload. The exact full period on the native
1 us (1 MHz) sample grid is therefore 2 × (backup+1) × prescaler.

| Channel | Volume | Backup | Prescaler (us) | Literal expected native sample period |
|---|---:|---:|---:|---:|
| 0 | 12 | 31 | 8 | 512 |
| 1 | 19 | 19 | 16 | 640 |
| 2 | 27 | 11 | 32 | 768 |
| 3 | 35 | 6 | 64 | 896 |

The independent oracle checks both opposite nonzero levels and the
exact shortest recurrence in a fixed 4,096-sample settled window
from each 8,192-sample native trace. Amplitude scaling isn't a hardware
claim. The four isolated output traces establish the reference
per-channel signal; then independent left/right routing sets specify
which isolated waveforms must appear. All mixed samples must equal
the exact integer sum of selected isolated contributions, with no
PCM resampling. Cases: silence, four solo channels in both ears,
each solo channel left only and right only (eight cases), all four
split between ears, swapped split, all four in both ears, and all
four muted. The physical original Lynx mono path and later stereo
implementation are distinct; this checks the chip's digital later
stereo route model, not an actual Lynx or its analog filter.

Only static register setup is modeled: CPU writes are applied in
their captured order at the sound model's initial logical instant,
not interleaved in real time with CPU, timer, DMA or device execution.
Integrate mode, longer polynomial sequences, dynamically linked
timers, attenuation, actual speaker response and hardware timing
are not covered.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari-lynx-audio.py --fixture-only
```

The CPU is the same BSD py65 1.2.0 pin used by CA10c/g/h:
[official PyPI release metadata](https://pypi.org/pypi/py65/1.2.0/json).
The Mikey stand-in is the exact
[libvgm upstream commit faa326b](https://github.com/ValleyBell/libvgm/commit/faa326bbf6818a435eddf328ca1f9e5cc34d1a42),
whose [Mikey source](https://github.com/ValleyBell/libvgm/blob/faa326bbf6818a435eddf328ca1f9e5cc34d1a42/emu/cores/mikey.c)
identifies the implementation as MIT and credits laoo and Valley Bell.
The exact archive was acquired from the official GitHub commit URL and
SHA256-pinned; the archive's mikey.c and mikey.h separately matched
the raw files at that same commit. This is an explicit source/byte pin,
not a claim of a signed commit verification.

In disposable scratch only:

```sh
curl --fail --location --output py65-1.2.0-py2.py3-none-any.whl 'https://files.pythonhosted.org/packages/f6/3d/7171f8401bb3cf058d233af314d3e314a348488bd22b2143b3591566a172/py65-1.2.0-py2.py3-none-any.whl'
printf '%s  %s\n' 8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7 py65-1.2.0-py2.py3-none-any.whl | sha256sum -c
curl --fail --location --output libvgm.tar.gz 'https://codeload.github.com/ValleyBell/libvgm/tar.gz/faa326bbf6818a435eddf328ca1f9e5cc34d1a42'
printf '%s  %s\n' 880680f8d505edf44d08320665fca8d8f8e6201ffd3044cf01bf483de716e804 libvgm.tar.gz | sha256sum -c
```

From repository root (GCC 14.2 tested):

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari-lynx-audio.py --py65-wheel /path/to/py65-1.2.0-py2.py3-none-any.whl --libvgm-source /path/to/libvgm.tar.gz
```

Both hashes checked before direct CPU import or extraction. Eleven exact
named headers and the unmodified Mikey implementation are selected from
the archive; no demo/music assets extracted. The wrapper invokes the
normal library interface and compiles in a temporary directory which is
deleted on completion. Optional `--out DIR` creates a new directory
with original BLL objects and signed little-endian 32-bit left/right
native sample values. No-witness default returns 77.

January 2, 2027: two separate processes each independently compiled
the native sound stand-in and executed 17 original CPU programs,
629 exact ordered register writes, 278,528 generated stereo sample
values, and 212,992 exact route/mixer comparisons. All four isolated
recurrence periods matched 512, 640, 768 and 896, respectively.
All 34 output files (17 original objects and 17 captures) matched
byte-for-byte across processes. Fixture-only passed and default
returned 77. Actual birdOS Lynx core/full BIOS boot remains held.
No physical device or actual audio hardware was tested.

## Technical sources

- [Original Handy audio specification, Epyx](https://www.monlynx.de/lynx/lynx7.html):
  prescaler, reload period, inverted XOR sequence, volume and stereo.
- [Original Handy hardware register appendix](https://www.monlynx.de/lynx/hardware.html):
  channel registers, feedback bit mapping and ordinary stereo mask.
- [cc65 Lynx BLL header source](https://github.com/cc65/cc65/blob/master/libsrc/lynx/bllhdr.s):
  conventional direct RAM payload header, not cartridge authentication.
