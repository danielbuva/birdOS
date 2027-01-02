# Intellivision (INTV)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Core advertises 60 fps, 44.1 kHz sound and 11:7 aspect. Exact original drawing raster and hardware refresh not established here.
- **Input, persistence and firmware:** Directional disc, action buttons and numeric keypad; emulator offers keypad access and controller swapping. EXEC and GROM firmware are required. Snapshot compatibility across revisions is not established.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/freeintv/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `INTV`, `.zip`, `.int`, BIOS: `exec.bin`, `grom.bin`, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `freeintv`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
