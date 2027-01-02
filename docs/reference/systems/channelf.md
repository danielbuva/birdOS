# Fairchild Channel F (CHANNELF)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Exact native and emulator geometry, aspect, refresh and audio rate not established.
- **Input, persistence and firmware:** Hand controller supports movement and axial controls; FreeChaF offers dual-analog controls and controller swapping. Catalog’s sl31253.bin and sl31254.bin match required BIOS; upstream allows sl90025 as alternative. Exact save/state support not verified.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/freechaf/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `CHANNELF`, `.bin`, `.rom`, `.chf`, `.zip`, BIOS: `sl31253.bin`, `sl31254.bin`, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `freechaf`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
