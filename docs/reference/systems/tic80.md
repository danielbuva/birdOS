# TIC-80 (TIC80)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Fantasy display 240×136 (30:17), 60 fps, four audio channels. [Libretro provider](https://docs.libretro.com/library/tic80/) documents the same base dimensions; exact output sample rate not established.
- **Input, persistence and firmware:** Gamepad, keyboard/mouse as program needs. Persistent memory API has 256 × 32-bit slots. Provider documents saves and no BIOS; state portability remains unverified.
- **Primary reference:** [provider/system documentation](https://tic80.com/learn).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `TIC80`, `.tic`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `tic80`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
