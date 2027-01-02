# SCUMMVM (SCUMMVM)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Multiple independently implemented game engines: native resolution, aspect, refresh and sample rate are game/engine-dependent. No universal fixed hardware value.
- **Input:** Pointing device, keyboard and mapped controller.
- **Persistence and size:** Engine-owned save files; formats and lengths vary by title/engine.
- **Firmware or content:** Game resources and engine support data where required; console BIOS not applicable to the generic engine route.

Primary: [provider documentation](https://docs.libretro.com/library/scummvm/); [source pinned in birdOS](https://github.com/libretro/scummvm/tree/e0ddc60bfabb1efdf1e135006c8914ca59d0596c).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `SCUMMVM` with `.scummvm`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `scummvm / retroarch / scummvm`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
