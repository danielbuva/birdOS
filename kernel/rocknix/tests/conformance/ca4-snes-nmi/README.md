# CA4d — native SNES VBlank/NMI count and raster timing

**Host actual independent full emulator execution, not device timing.**
The original 32 KiB LoROM initializes a 224-line progressive Mode 3
display with nineteen binary bars. It initializes an 8-bit counter
to F0h, waits outside VBlank, clears the prior flag and enables ordinary
VBlank NMI (4200h); native vector FFEA points to its original handler.
On entry, the handler latches H/V (2137h), reads the 9-bit vertical
count (213Dh), reads VBlank status (4212h) and acknowledges the NMI
flag (4210h). It increments the WRAM counter and encodes the observed
bits into CGRAM colors. The program does not compare them to an expected
sequence or output a predetermined success flag. No commercial
ROM, BIOS, music, assets, save/state operations or hardware.

The display records eight NMI count bits, nine observed vertical
raster bits, HVBJOY bit 7 and RDNMI bit 7; reference colors are fixed.
The independent oracle requires VBlank to begin at line 225 (normal
224-line mode), both status bits set, and the NMI count to increment
once per consecutive native output frame, including 255→0 wrap.
It does not use frontend-reported refresh metadata. The first
observation anchors only a relative count: startup duration and absolute
initialization-frame count are unspecified. After eight startup calls,
32 consecutive frame outputs must match all decoded fields and every
256×224 RGB pixel, with no phase search, offset fitting or color
tolerance. No horizontal-dot or edge-to-handler latency claim.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-nmi.py --fixture-only
```

The actual native replay reuses the public libretro adapter and AV
negotiation in `conformance/ca4-snes-video/adapter.py` and same
pinned Debian bsnes-mercury-balanced package as CA4a/c.
[Official package listing/checksum](https://packages.debian.org/trixie/amd64/libretro-bsnes-mercury-balanced/download).
In disposable scratch, not Git:

```sh
curl --fail --location --output bsnes.deb 'https://deb.debian.org/debian/pool/main/libr/libretro-bsnes-mercury/libretro-bsnes-mercury-balanced_094+git20220807-8+b2_amd64.deb'
printf '%s  %s\n' f991340b56eec4568f3328064a3bf5590e2d6c4969a1d123ac2b01640165013b bsnes.deb | sha256sum -c
dpkg-deb -x bsnes.deb bsnes
```

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca4-snes-nmi.py --core /path/to/bsnes_mercury_balanced_libretro.so --core-sha256 746e8a6c223161cef5b060d3a173094144a20032fe4048e6b92085718d9c2b05
```

Optional `--out DIR` writes original ROM and observed native CSV in
a new directory. Default without the native witness returns 77.
Each cold start uses an isolated temporary directory containing
only the original battery-less cartridge.

Jan 2, 2027 host: two separate process runs each captured 32 consecutive
frames. Both observed NMI count 247 through 255 then 0 through 22
(31 exact increments each); all 64 sampled frames recorded raster
line 225 and both flags set. Across runs 3,670,016 digital RGB
positions matched exactly. Generated ROM/trace files were byte-identical;
fixture-only passed and default returned 77. No other file appeared
in the isolated run directories.

ROM SHA256 `a17fe72fa0b7d3867ef80747ca9879a0f3b86483a64ae0c358b49f7db3fd98f6`;
native CSV SHA256 `07e92a83d894a9543b0d1afc6861ff390e1f944a89ef37d44917e13522bea7cd`.

This verifies observed NMI/vertical position behavior in the independent
native emulator, not birdOS's pinned core, physical SNES or H700 timing,
overscan/PAL or all NMI/IRQ interactions.

## Technical references

- [Nintendo SNES Development Manual index](https://snes.nesdev.org/wiki/SNES_Development_Manual)
- [SNES timing reference](https://snes.nesdev.org/wiki/Timing):
  VBlank begins on line 225 in 224-line mode.
- [CPU vectors](https://snes.nesdev.org/wiki/CPU_vectors):
  native NMI FFEA.
- [MMIO registers](https://snes.nesdev.org/wiki/MMIO_registers) and
  [PPU registers](https://snes.nesdev.org/wiki/PPU_registers):
  ordinary NMI, latch, vertical-counter read, status and acknowledgment.
- [bsnes-mercury upstream](https://github.com/libretro/bsnes-mercury):
  independent emulator source, not the project-pinned build.
