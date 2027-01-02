# 3DO (3DO)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Core nominal 60 fps, 44.1 kHz and 4:3. Normal output 320×240, 640×480 high-resolution option; neither setting guarantees one native game raster or target handheld throughput.
- **Input, persistence and firmware:** Digital directional and action controls. A compatible BIOS is required; birdOS lists panafz10.bin. NVRAM persistence and save states differ; exact cross-version compatibility unverified.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/opera/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `3DO`, `.iso`, `.chd`, `.cue`, BIOS: `panafz10.bin`, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `opera`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
