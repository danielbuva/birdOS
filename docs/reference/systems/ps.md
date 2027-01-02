# Sony PlayStation (PS)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Variable television raster and regional timing; the documented core offers a base 320×240, limits 1024×512, 4:3 presentation, nominal 60/50 fps (NTSC/PAL), 44.1 kHz output. These are core interface values, not fixed physical console modes.
- **Input, persistence and firmware:** Digital pad and analog controller modes; game-specific support. Memory cards and snapshots serve different purposes; snapshots are core-specific. Real BIOS is optional in the core (HLE fallback).
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/pcsx_rearmed/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `PS`, `.chd`, `.cue`, `.pbp`, `.m3u`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `pcsx_rearmed`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
