# RPG MAKER (EASYRPG)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Engine rendering depends on RPG Maker game and engine mode; exact geometry/frame rate not established in core docs, which report 44.1 kHz audio.
- **Input:** Keyboard and RetroPad.
- **Persistence and size:** Engine save slots (LSD format); game-dependent size, no fixed hardware save-RAM.
- **Firmware or content:** Game data and applicable RPG Maker runtime resources, not a console firmware image.

Primary: [provider documentation](https://docs.libretro.com/library/easyrpg/); [source pinned in birdOS](https://github.com/EasyRPG/Player/tree/212f3466c9f276ff7cade5a5ead78d3a151343ac).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `EASYRPG` with `.zip`, `.easyrpg`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `easyrpg / retroarch / easyrpg`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
