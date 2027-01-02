# MASTER SYSTEM — MS

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/gearsystem/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | 256×192 or 224 depending on mode. |
| Refresh | 59.92 Hz NTSC or 49.70 Hz PAL documented core output. |
| Aspect | 4:3 square-pixel 256×192 arithmetic; active height/overscan changes geometry. |
| Sound | 44.1 kHz documented core output. |
| Controls | D-pad, two action buttons, console pause; paddle/light gun variants. |
| Progress and sizes | Cartridge battery RAM or EEPROM where present (.srm), opaque core snapshots (.state#); size depends on cartridge. birdOS carry policy documents accepted 8/16/32 KiB MS/GG RAM sizes. |
| Firmware | Optional boot ROM support depends on core version; no entry in birdOS. |

[Genesis Plus GX](https://docs.libretro.com/library/genesis_plus_gx/) and [PicoDrive](https://docs.libretro.com/library/picodrive/) are alternate providers; their output and snapshots are distinct.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `MS`, `.zip`, `.sms`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `gearsystem` via RetroArch by default. Alternate providers: genesis_plus_gx, picodrive.
- [Core lock](../../../tools/system/cores.lock): [`drhelius/Gearsystem@4819f8a7f2d3`](https://github.com/drhelius/Gearsystem/tree/4819f8a7f2d3ba5c6d4562055bc5de0cdc612cbd); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: untested.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
