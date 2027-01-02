# Magnavox Odyssey² (ODYSSEY2)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Documented core output 340×250, 4:3, nominal 60/50 fps NTSC/PAL, 44.1 kHz. Do not treat this as the native video chip drawing grid.
- **Input, persistence and firmware:** Joystick/fire and keyboard for games that require it. The catalog selects o2rom.bin; alternate machine firmware is not implied by this selection. Core documentation indicates snapshots, not ordinary saves.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/o2em/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `ODYSSEY2`, `.bin`, `.zip`, BIOS: `o2rom.bin`, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `o2em`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
