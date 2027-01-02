# ZX SPECTRUM (ZXS)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Spectrum hardware and clones have model-dependent geometry and timing; provider docs report 44.1 kHz audio but numeric frame dimensions, aspect and refresh are not reliably specified.
- **Input:** Keyboard, mapped joystick.
- **Persistence and size:** Tape/disk media and snapshots; exact sizes follow format/model.
- **Firmware or content:** Model-specific firmware, including listed clone ROMs; pin-specific obligations unverified.

Primary: [provider documentation](https://docs.libretro.com/library/fuse/); [source pinned in birdOS](https://github.com/libretro/fuse-libretro/tree/cad85b7b1b864c65734f71aa4a510b6f6536881c).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `ZXS` with `.tzx`, `.z80`, `.zip`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `zxspectrum / retroarch / fuse`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
