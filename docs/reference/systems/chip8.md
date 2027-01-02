# CHIP-8 family (CHIP8)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Interpreter family, not one physical console. JAXE reports 2:1 presentation. Original and extended display modes differ; actual interpreter instructions per frame are profile-dependent. Exact core timing/audio rate not verified.
- **Input, persistence and firmware:** Hex keypad is part of the virtual machine input; mapping depends on program. No external BIOS. Core documentation lists saves and snapshots; compatibility between interpreter variants is not guaranteed.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/jaxe/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `CHIP8`, `.ch8`, `.sc8`, `.xo8`, `.hc8`, `.zip`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `jaxe`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
