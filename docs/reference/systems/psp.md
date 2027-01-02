# Sony PSP (PSP)

**Analysis — upstream documentation and birdOS catalog comparison; no device measurement.**

- **System output:** Native LCD/raster 480×272 (30:17, approximately 16:9); rendering scale and 30/60 fps game updates are distinct from LCD refresh. Exact core audio output and hardware refresh not established here.
- **Input, persistence and firmware:** D-pad, analog input and game buttons. Ordinary native PSP games use firmware emulation without a separately provided BIOS; PPSSPP 2.x also supports firmware installation for firmware-dependent features including PS1 EBOOTs (see FAQ). PSP savedata is separate from emulator snapshots; see [official storage documentation](https://www.ppsspp.org/docs/getting-started/introduction/) and [FAQ](https://www.ppsspp.org/docs/faq/).
- **Primary reference:** [provider/system documentation](https://www.ppsspp.org/docs/settings/graphics/).

## birdOS selection

The [generated catalog](../../../site/catalog.json) identifies folder `PSP`, `.cso`, `.iso`, `.pbp`, BIOS: none listed as required, and status `supported`. The [launch routing source](../../../kernel/rocknix/stock-root/run-content.sh) selects `ppsspp-sa`; [provider inputs](../../../tools/system/cores.lock) (libretro) and [standalone inputs](../../../tools/system/providers.sources) give the pinned source identity. Catalog status is a project label, not a fresh verification.

Preserve game-specific data and separate ordinary persistent data from core-specific snapshots: see [data ownership](../../DATA_V1.md). Actual output, controller mappings and save compatibility for the built birdOS version remain separate validation tasks. The source descriptions above do not establish panel timing, performance, or complete game support.
