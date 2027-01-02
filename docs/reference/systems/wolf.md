# WOLFENSTEIN 3D (WOLF)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** ECWolf engine; resolution, aspect and rendering/audio rate are implementation and option dependent; numeric pinned values not verified.
- **Input:** Mapped gamepad; exact keyboard/pointer mapping unverified.
- **Persistence and size:** Engine saves and configuration, variable size; no fixed hardware save-RAM.
- **Firmware or content:** Compatible game data required. No separate hardware boot ROM identified in this review.

Primary: [provider documentation](https://docs.libretro.com/library/ecwolf/); [supplementary upstream reference](https://github.com/libretro/ecwolf); [source pinned in birdOS](https://github.com/libretro/ecwolf/tree/0cccd9a85d7ffa33fb695691a8a5db246606518c).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `WOLF` with `.ecwolf`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `wolf / retroarch / ecwolf`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
