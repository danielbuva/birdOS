# VIC-20 (VIC20)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** VICE provides 448×284 PAL or 400×234 NTSC core frames; approximately 50/59.94 Hz, auto aspect, configurable 22.05/44.1/48/96 kHz audio.
- **Input:** Keyboard and joystick.
- **Persistence and size:** Disk/tape, state and Mega-Cart battery-file data; variable length.
- **Firmware or content:** VICE provides internal ROMs and documents optional replacement files.

Primary: [provider documentation](https://docs.libretro.com/library/vice/); [source pinned in birdOS](https://github.com/libretro/vice-libretro/tree/91d0d4d884acd44b5240dfcdbd8bdc2f0f757dfd).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `VIC20` with `.d64`, `.t64`, `.tap`, `.prg`, `.crt`, `.20`, `.40`, `.60`, `.a0`, `.b0`, `.zip`, `.m3u`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `vic20 / retroarch / vice_xvic`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
