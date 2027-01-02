# Uzebox (UZEBOX)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Video kernels may use different drawing modes. Core advertises base 360×224, maximum 720×448, 59.94 fps, ratio 630:448 and 15734 Hz output. These are emulator output dimensions, not a sole native resolution.
- **Input, persistence and firmware:** Gamepad input; no catalog external BIOS. Provider docs list state support but not ordinary saves. Cartridge or EEPROM data support needs independent confirmation.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/uzem/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `UZEBOX`, `.uze`, `.zip`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `uzem`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
