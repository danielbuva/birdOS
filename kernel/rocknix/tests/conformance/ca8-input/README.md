# CA8c — Neo Geo Pocket / Color original controller witness

**Host artifact and independent native software evidence only.** Two original
512 KiB diagnostic cartridges, one monochrome and one color, reuse CA8a's
limited source-local TLCS-900/H instruction encoder. No cartridge dump,
commercial software, firmware image, music, third-party asset, or save is
included. The historical SNK header identifier is just the documented file
format, not a claim of endorsement. Sources are CC0-1.0.

Both programs initialize the two scroll planes with solid/transparent tile
patterns and zero scroll, then read the seven ordinary buttons from the
documented active-high joypad byte at 0x6F82 on VBlank. Each selected bit
turns on one 8x8 tile. Another permanently selected tile and the empty
screen field are independent logical color-class anchors; no assumption
is made about LCD polarity, tint, or absolute 8-bit RGB transfer. No
opposite-direction pairs, Power requests, optional external controller
bit 7, serial link, exact transition frame, or button bounce are tested.
The watchdog is normally serviced; the program does not disable it or
replace BIOS interrupt vectors. No flash, SRAM, BIOS image, external
user data, or save-state operations are undertaken.

The state schedule covers each button independently, neutral returns,
opposing **successive** rather than simultaneous directions, simultaneous
A/B, nonopposing diagonals with an action, Option alone, and Option
with A/B. The independent expected image uses only named held inputs
and coordinates. A separate fixture decoder verifies actual masked
read/conditional branch bytes, both possible tile stores, and the
backward loop target; it does not execute a CPU.

## Reproduce

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca8-input.py --fixture-only
```

This builds each original ROM twice and compares bytes, validates the
decoded ordinary input loop and expected states. Native defaults to
facility skip 77 unless an explicitly SHA-pinned core is provided.

A readily reproducible independent host stand-in is the official
openSUSE Leap 15.2 Beetle NGP binary RPM. The [official mirrorlist](https://download.opensuse.org/download/distribution/leap/15.2/repo/oss/x86_64/libretro-beetle-ngp-0~git20190911-lp152.1.3.x86_64.rpm.mirrorlist)
published SHA-256 `1495fa7bec92b8431733549eb953e2cc7a2aeafbcdd615c4e182eda9d77d84d5`.
The extracted core reports Beetle NeoPop v0.9.36.1; [upstream licensing
and controls](https://docs.libretro.com/library/beetle_neopop/) identify
it as GPLv2. All payloads are downloaded/extracted temporarily, not
installed or redistributed. For example, in an empty disposable
directory with `rpm2cpio` and `cpio`:

```sh
curl --fail --location --output ngp.rpm 'https://download.opensuse.org/distribution/leap/15.2/repo/oss/x86_64/libretro-beetle-ngp-0~git20190911-lp152.1.3.x86_64.rpm'
echo '1495fa7bec92b8431733549eb953e2cc7a2aeafbcdd615c4e182eda9d77d84d5  ngp.rpm' | sha256sum -c
rpm2cpio ngp.rpm | cpio -id ./usr/lib64/libretro/mednafen_ngp_libretro.so
echo '7ed9000d2240da73510a6921a39ddd69ad0376f7db902cde0a43a1e086947745  usr/lib64/libretro/mednafen_ngp_libretro.so' | sha256sum -c
```

Use that extracted core from repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca8-input.py --core /path/to/disposable/usr/lib64/libretro/mednafen_ngp_libretro.so --core-sha256 7ed9000d2240da73510a6921a39ddd69ad0376f7db902cde0a43a1e086947745
```

The public libretro ABI reuses the existing GB video adapter with opt-in
empty System/Assets/Save directories isolated per cartridge. The old core
declares it wants the ordinary in-memory ROM buffer, not a path-only
contract. The first load needed the directory callbacks (the
buffer-only attempt without those callbacks failed). A/B are mapped to
RetroPad B/A respectively as specified by upstream, with Option mapped
to Start. Capture is 160x152, with 150 settling frames, twelve ordinary
frame calls per scheduled state, and comparison of the last frame of
each state; no coordinate corrections or geometric resampling.
The test supplies no external BIOS or system firmware.

## Observed January 2, 2027

- NGP ROM SHA-256 `dfe7a58bd863a852f3603c3685c642a436a8676c9295714f99aa7dcb5cdbf99b`
- NGPC ROM SHA-256 `f331f57e4738289cb19f80b9061c1607126a3c92875ed9ab2b754115cd222462`
- Two initializations per model, eighteen independently expected states
  per initialization: **72 held/changed/released observations** and
  **1,751,040 exact logical pixel placements**. This is an independent
  native software stand-in, not birdOS's pinned emulator or a handheld.
  There is no claim about real BIOS behavior, hardware timing or display
  color. No emulator source or production code is changed.

## Public references

- [NgpCraft author hardware documentation §§3.3–3.4, 5, 8, 9](https://tixul.github.io/NgpCraft_dev_ref/01_Hardware/Hardware-Registers/):
  joypad byte/bit order, ordinary VBlank status, indexed geometry and
  palette/VRAM layout.
- [Toshiba TLCS-related CPU instruction appendix](https://toshiba.semicon-storage.com/info/TMP91CY22FG_catalog_en_20010831_ALT00146.pdf?did=7768&prodName=TMP91CY22FG#page=169)
  and [TLCS-900/H opcode maps](https://fileformats.org/code/program/tlcs900/opcode-map/):
  direct memory loads/stores, immediate masks, ordinary JR/JRL.
- [Libretro Beetle NeoPop documentation](https://docs.libretro.com/library/beetle_neopop/),
  [upstream public ABI controller descriptors](https://github.com/libretro/beetle-ngp-libretro/blob/master/libretro.c)
  for A/B mapping and dimensions.
