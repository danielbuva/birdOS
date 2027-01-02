# CA6c — original SMS and Game Gear controller witness

**Original cartridge fixture + native host emulator stand-in.** The two
32 KiB Z80 homebrew cartridges contain no original game/BIOS/firmware bytes
or other people's assets. They configure a blank 192-line Mode 4 raster,
upload two solid tile patterns and a palette, and use the normal VDP status
flag to update the tile map during VBlank. For each update, the cartridge
reads the six active-low player-one bits at port DC; GG also reads Start
from port 00 bit 7. Each individually selected bit controls a white square.
The black background and a separate permanently white square provide two
visible reference colors. The expected picture is calculated by screen
coordinates and held button names independently of the cartridge's emitted
CPU instructions, tile data and emulator.

The first-player direction and action bits are checked independently,
with neutral returns, nonopposing diagonals, simultaneous action keys, and
GG Start held alone and with both action keys. SMS Pause is an NMI, not an
ordinary bit in port DC; this intentionally does not verify Pause/NMI,
second-player/extension/link inputs, simultaneous opposite directions,
switch bounce, exact input-to-display latency or hardware color transfer.

References:
- Sega, [Game Gear Hardware Reference Manual Rev. 1](https://manuals.plus/m/de6ad4ef2f625706764f4cb87455c2ab7a25ddaf1bcb68e7ae44a1a3ef626b60.pdf),
  pp. 4 and 7 (Start/joypad input), pp. 14–23 (VDP and active LCD region).
- [Zilog Z80 CPU User Manual](https://www.zilog.com/docs/z80/um0080.pdf),
  ordinary input/output, branch and logical instructions.
- [SMS Power Peripheral Ports](https://www.smspower.org/Development/PeripheralPorts)
  corroborates SMS port DC and input polarity; [Game Gear Start](https://www.smspower.org/Development/StartButton).
- [Gearsystem libretro input reference](https://docs.libretro.com/library/gearsystem/)
  for RetroPad mapping.

## Reproduce

From the repository root, Python fixture generation/checksum/oracle only:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca6-input.py --fixture-only
```

Without a provided exact core, the default native gate returns skip 77.
An independently distributed native x86_64 **Gearsystem 3.9.28** libretro
stand-in was obtained by the official [release asset](https://github.com/drhelius/Gearsystem/releases/tag/3.9.28)
with [GitHub release-published SHA-256 digest](https://api.github.com/repos/drhelius/Gearsystem/releases/tags/3.9.28).
Gearsystem's main code is [GPL-3.0-or-later](https://github.com/drhelius/Gearsystem#license);
its third-party notices apply, no core, binary, ROM, FM payload or data is
redistributed. The libretro core identifies itself as Gearsystem 3.9.28.
For a direct temporary download (do not put these files into Git):

```sh
curl --fail --location --output gearsystem.zip 'https://github.com/drhelius/Gearsystem/releases/download/3.9.28/Gearsystem-3.9.28-libretro-linux-x64.zip'
printf '%s  gearsystem.zip\n' 79bbecbcd86b0d14404dc1297367fc45124610a48476440513ccacb6c1b02b2a | sha256sum -c
unzip -q gearsystem.zip gearsystem_libretro.so
python3 -B kernel/rocknix/tests/test-conformance-ca6-input.py --core "$PWD/gearsystem_libretro.so" --core-sha256 6299061c3a9ea088966d604d595c2e3a72d907a1ab339cb92fdd4ddb57bcdf4b
```

The native replay reuses the existing `conformance/gb-video/adapter.py`
public libretro ABI capture, with requested native geometry SMS 256x192
and GG 160x144, no resampling or fitted coordinate transform. It presents
buttons through normal port-zero RetroPad input, 30 warmup calls and 12
frame calls per held state; captures the last frame of each state, and
compares all pixels to the independent black/white logical classes. Each
ROM is constructed and initialized twice in a separate disposable working
directory with nothing but the original battery-less cartridge. No
firmware is supplied and the stand-in reports its SMS/GG boot ROMs disabled.
No user data or file changes outside those directories are needed.

Jan 2 2027 host observation: both initializations of each model passed
**64 held/changed/released observations** (SMS 14 per initialization, GG
18 per initialization) and **2,205,696 exact logical pixel placements**
(1,376,256 SMS + 829,440 GG). No pixel-class ambiguity. ROM SHA-256:

- SMS: `fecf7768e880d61040adc2ba5e1a1c06974f70a6562bfee0949d548a3c215fa7`
- GG: `c8642965e0e844b35ec446aa9f6163ebbddcdb82abdd3d44ced9e71df114f78e`

This is actual software execution of the original controller reads and
display updates in a freely licensed *independent* host core, **not**
the birdOS pinned emulator, handheld input, real LCD or performance
measurement. There are no claims about the exact transition frame or
remaining controller/peripheral modes. No emulator modification or
generated ROM/image is retained.
