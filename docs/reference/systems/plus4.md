# PLUS 4 (PLUS4)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Uses the TED machine family, not C64 video geometry. VICE reports approximate 50 Hz PAL or 59.94 Hz NTSC with auto aspect; 22.05/44.1/48/96 kHz audio. Exact Plus/4 modes unverified.
- **Input:** Keyboard and joystick.
- **Persistence and size:** Disk/tape/work files and snapshots; variable size.
- **Firmware or content:** VICE documents internal firmware and optional replacements.

Primary: [provider documentation](https://docs.libretro.com/library/vice/); [source pinned in birdOS](https://github.com/libretro/vice-libretro/tree/91d0d4d884acd44b5240dfcdbd8bdc2f0f757dfd).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `PLUS4` with `.d64`, `.t64`, `.tap`, `.prg`, `.crt`, `.bin`, `.zip`, `.m3u`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `plus4 / retroarch / vice_xplus4`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
