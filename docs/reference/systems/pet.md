# COMMODORE PET (PET)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** PET model-dependent text display geometry is not specified by the retrieved core documentation. VICE documents automatic aspect and general PAL/NTSC timing, selectable 22.05/44.1/48/96 kHz frontend output, not verified for every PET variant.
- **Input:** Keyboard; peripheral/input support varies by model.
- **Persistence and size:** Disk/tape and machine snapshots; variable size.
- **Firmware or content:** VICE documents internal firmware and optional replacements.

Primary: [provider documentation](https://docs.libretro.com/library/vice/); [source pinned in birdOS](https://github.com/libretro/vice-libretro/tree/91d0d4d884acd44b5240dfcdbd8bdc2f0f757dfd).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `PET` with `.d64`, `.d80`, `.d82`, `.t64`, `.tap`, `.prg`, `.zip`, `.m3u`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `pet / retroarch / vice_xpet`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
