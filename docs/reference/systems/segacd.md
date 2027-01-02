# SEGA CD — SEGACD

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/genesis_plus_gx/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Disc software and video mode determine geometry. |
| Refresh | Region and mode dependent. |
| Aspect | Presentation aspect configurable. |
| Sound | 44.1 kHz documented Genesis Plus GX output. |
| Controls | Mega Drive controllers, including three/six-button variants. |
| Progress and sizes | Internal backup RAM (scd_U.brm, scd_E.brm, scd_J.brm), per-game .brm or cartridge backup cart.brm per upstream configuration; PicoDrive has separate save behavior. No universal state size. |
| Firmware | Region-specific bios_CD_U.bin, bios_CD_E.bin, bios_CD_J.bin are documented. |

[PicoDrive](https://docs.libretro.com/library/picodrive/) is alternate; cross-provider backup is addressed separately by birdOS carry policy.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `SEGACD`, `.chd`, `.cue`, `.m3u`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `genesis_plus_gx` via RetroArch by default. Alternate providers: picodrive.
- [Core lock](../../../tools/system/cores.lock): [`libretro/Genesis-Plus-GX@5d0164bc3f67`](https://github.com/libretro/Genesis-Plus-GX/tree/5d0164bc3f6795c84bc1f0035554743d14604acc); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: `bios_CD_U.bin`. Status: untested.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
