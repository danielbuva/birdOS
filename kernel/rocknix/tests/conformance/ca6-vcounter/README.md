# CA6d — SMS/Game Gear native vertical-counter sequence

**Host actual independent full emulator execution, no BIOS or device.**
Two original 32 KiB zero-filled linear cartridges with standard Sega
headers configure a blank NTSC 192-line Mode 4 display. They read the
ordinary vertical-counter I/O port 7Eh until line zero appears, then
record that value and every successive changed value into original
disposable work RAM: two complete 262-line sequences and the next
line-zero marker, 525 values in total. No audio, game, proprietary
ROM/BIOS, saved data, state operation or real device. The emitter uses
the same ordinary VDP setup/write structure as CA6c.

The CPU only samples a changing counter and does not compare against
an expected sequence itself. After recording, it converts every
captured byte into one 8-pixel row in a new Mode 4 tile (bit 7 at left,
plane 0 only, other color planes zero), arranged into five columns
in the Game Gear-visible center. It also draws a fixed white reference
tile and enables the display only after copying the complete trace.
The program then loops without modifying the picture. Native capture
therefore recovers the actual CPU-observed register sequence directly
from the final framebuffer, without emulator internals or save states.

The independent oracle specifies NTSC 192-line VDP progression:
00h..DAh inclusive (219 values), then D5h..FFh inclusive (43 values),
total 262. The expected trace is exactly that sequence twice and
00h. The six overlapping values D5h..DAh and both backward jumps
must be present, not inferred by counting frames or by reading
frontend-reported nominal refresh metadata. Exact original logical
picture geometry is 256x192 for SMS and a fixed centered 160x144 for
GG, with no fitted coordinate transform, rescaling or timing tolerance.
The black/white output classes are decoded into the entire sequence
and every expected raster pixel is also checked. This tests a
meaningful actual native VDP counter behavior; it does not establish
physical scanline duration, CPU clock cycles, HCounter latch phase,
real LCD timing, PAL modes, or exact vertical-blank interrupt timing.
Three later identical captures per initial execution verify picture
stability only, not three additional independent counter recordings.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca6-vcounter.py --fixture-only
```

The native replay reuses the already tested public libretro ABI adapter
in `conformance/gb-video/adapter.py` and the same pinned independent
GPL Gearsystem 3.9.28 Linux x86_64 stand-in as CA6c. No BIOS is supplied
or searched outside isolated temporary working directories; the core
reports BIOS disabled and both generated cartridge headers as ordinary
NTSC, battery-less images. The prior [official release asset](https://github.com/drhelius/Gearsystem/releases/tag/3.9.28)
and [release-published checksums](https://api.github.com/repos/drhelius/Gearsystem/releases/tags/3.9.28)
provide the exact package identity. Download to disposable scratch:

```sh
curl --fail --location --output gearsystem.zip 'https://github.com/drhelius/Gearsystem/releases/download/3.9.28/Gearsystem-3.9.28-libretro-linux-x64.zip'
printf '%s  %s\n' 79bbecbcd86b0d14404dc1297367fc45124610a48476440513ccacb6c1b02b2a gearsystem.zip | sha256sum -c
unzip -q gearsystem.zip gearsystem_libretro.so
```

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca6-vcounter.py --core /path/to/gearsystem_libretro.so --core-sha256 6299061c3a9ea088966d604d595c2e3a72d907a1ab339cb92fdd4ddb57bcdf4b
```

Optional `--out DIR` writes generated ROMs and the native observed trace
bytes to a new directory. The default without a selected core returns
77 after checking the fixture, not a native pass. No core, archive, or
generated ROM is stored in Git.

Jan 2, 2027, host: two separate processes each cold-started SMS and
GG in separate temporary directories. Four initializations recorded
eight full scanline-counter sequences with 2,100 actual recorded byte
comparisons (525 per initialization). The three frozen captures per
initialization gave 12 exact raster comparisons and 433,152 logical
pixel checks across both processes. All four generated ROM/trace
files matched byte-for-byte across the two runs. No file other than
the original ROM appeared in either isolated native work directory.
Explicit fixture-only passed, default returned 77.

- SMS ROM SHA256: `7761ded71a32e23183113a3c4bebe0efeff762950eeee905bb4b623b4b2ce224`
- GG ROM SHA256: `3160a311302e05da0454766f973c1d65da6f2bf97af8c36e2ccfd1400694f250`
- Both native trace SHA256: `92bc198030a47a53666db8d5f6265b37fb9469535a0d7db64589f74dec5b5317`

Actual matched birdOS emulator and device validation remain separate.

## Public technical references

- Sega's [Game Gear official hardware documentation, H/V counters](https://www.smspower.org/Development/GGOfficialDocs%26num%3D9)
  specifies 262 scanlines per frame and the vertical counter timing.
- [SMS Power V counter hardware measurements/table](https://www.smspower.org/Development/ScanlineCounter)
  gives the NTSC 256x192 sequence 00h..DAh then D5h..FFh.
- [Zilog Z80 CPU user manual UM0080](https://www.zilog.com/docs/z80/um0080.pdf)
  ordinary read, compare, branches and data-transfer instruction behavior.
- [Gearsystem source and license](https://github.com/drhelius/Gearsystem)
  independent host emulator, not the project's exact pinned release.
