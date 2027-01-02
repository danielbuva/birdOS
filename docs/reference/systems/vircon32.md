# Vircon32 (VIRCON32)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Virtual system; core reports 640×360, 16:9, 60 fps, 44100 Hz audio. Graphics requirements are core-specific; no claim of measured handheld performance.
- **Input, persistence and firmware:** Gamepad controls. Optional replacement BIOS documented; catalog requires none. Docs list state support, not ordinary frontend saves; exact card/persistence behavior unverified.
- **Primary reference:** [provider/system documentation](https://docs.libretro.com/library/vircon32/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `VIRCON32`, `.v32`, BIOS: none listed as required, and status `untested`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `vircon32`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
