# Vectrex (VECTREX)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Vector CRT system has no fixed native pixel raster. Core base raster 869×1080, max 1648×2048, 59.72 fps and 44.1 kHz output. Preserve portrait presentation; do not interpret raster as native hardware resolution.
- **Input, persistence and firmware:** Analog joystick and action buttons, game-specific overlays. Core documents no external BIOS requirement. Snapshot portability is unverified.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/vecx/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `VECTREX`, `.zip`, `.vec`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `vecx`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
