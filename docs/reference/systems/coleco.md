# ColecoVision (COLECO)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Core rate approximately 59.92 Hz NTSC or 50.16 Hz PAL, output audio 44.1 kHz. Overscan and enhanced F18A modes change output geometry; documented maximum 512×288. Original video mode geometry and physical TV aspect must not be inferred from that maximum.
- **Input, persistence and firmware:** Joystick, fire buttons and numeric keypad; the core requires Coleco BIOS (catalog name colecovision.rom). Verify game-specific keypad accessibility. Core save states are not a portable cartridge save format.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/gearcoleco/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `COLECO`, `.zip`, `.col`, BIOS: `colecovision.rom`, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `gearcoleco`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
