# WASM-4 (WASM4)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Virtual display 160×160, four colors, 60 Hz; aspect 1:1. [Libretro provider](https://docs.libretro.com/library/wasm-4/) confirms square presentation; exact host sample rate not verified.
- **Input, persistence and firmware:** Virtual gamepad has four directions and two action buttons; [documented storage API](https://wasm4.org/docs/guides/saving-data/) permits up to 1024 bytes persistent data. Libretro lists saves and no BIOS; snapshot compatibility unverified.
- **Primary reference:** [provider/system documentation](https://wasm4.org/docs/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `WASM4`, `.wasm`, `.zip`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `wasm4`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
