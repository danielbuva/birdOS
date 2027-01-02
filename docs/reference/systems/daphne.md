# LASERDISC (DAPHNE)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core docs specify 59.94 fps and 44.1 kHz, with 4:3 or 16:9 presentation; video size depends on media (e.g. 640×480).
- **Input:** Laserdisc game controls, title-specific mapping.
- **Persistence and size:** Game NVRAM/settings and Singe data when supported; lengths title-specific.
- **Firmware or content:** Matching game data and video assets, not a separate generic system BIOS.

Primary: [provider documentation](https://docs.libretro.com/library/hypseushw/); [source pinned in birdOS](https://github.com/Reznnate/hypseushw/tree/d5e6de6dad8b1fc9c5a11171b7f43b163812db9b).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `DAPHNE` with `.zip`, `.bat`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `daphne / retroarch / hypseushw`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
