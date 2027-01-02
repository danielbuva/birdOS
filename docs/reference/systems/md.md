# MEGA DRIVE — MD

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/genesis_plus_gx/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Geometry depends on content/video mode. |
| Refresh | Region and mode vary; no exact pinned rate established. |
| Aspect | Core aspect selection is configurable; do not infer physical CRT aspect from pixel counts. |
| Sound | 44.1 kHz documented Genesis Plus GX output. |
| Controls | D-pad, three/six-button controller variants and Start. |
| Progress and sizes | Cartridge backup (.srm) when present, plus provider-specific snapshots (.state#); sizes depend on title/mapper. The carry policy permits certain cartridge RAM up to 64 KiB subject to its rules. |
| Firmware | No standalone firmware entry for MD. |

[PicoDrive alternate](https://docs.libretro.com/library/picodrive/) documents 320×224 base, up to 320×240, nominal 60/50 Hz and 44.1 kHz; not the default core.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `MD`, `.zip`, `.md`, `.bin`, `.gen`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `genesis_plus_gx` via RetroArch by default. Alternate providers: picodrive.
- [Core lock](../../../tools/system/cores.lock): [`libretro/Genesis-Plus-GX@5d0164bc3f67`](https://github.com/libretro/Genesis-Plus-GX/tree/5d0164bc3f6795c84bc1f0035554743d14604acc); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: not in UNTESTED table (not independent conformance evidence).

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
