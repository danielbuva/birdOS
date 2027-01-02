# PICO-8 (PICO)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Fantasy console 128×128 square display; cartridge updates may be 30 or 60 fps. [FAKE-08 libretro source](https://github.com/jtothebell/fake-08/blob/master/platform/libretro/libretro.cpp) reports 60 fps and 22050 Hz audio, with configurable scale/crop. These are virtual/runtime values.
- **Input, persistence and firmware:** Directional input and two action buttons; cartridge data API handles persistence distinct from snapshots. FAKE-08 reimplementation needs no external BIOS. Direct core extensions are p8/png; ZIP is a birdOS catalog entry, not proof core consumes ZIP directly.
- **Primary reference:** [provider/system documentation](https://www.lexaloffle.com/dl/docs/pico-8_manual.html).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `PICO`, `.zip`, `.p8`, `.png`, BIOS: none listed as required, and status `supported`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `fake08`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
