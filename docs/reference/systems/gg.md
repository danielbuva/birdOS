# GAME GEAR — GG

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/gearsystem/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | 160×144 documented normal core geometry; SMS compatibility mode differs. |
| Refresh | 59.92 Hz nominal NTSC core output. |
| Aspect | 10:9 square-pixel native geometry in normal GG mode; panel scaling is separate. |
| Sound | 44.1 kHz core output. |
| Controls | D-pad, two action buttons, Start. |
| Progress and sizes | Cartridge battery RAM or EEPROM where present (.srm), opaque core snapshots (.state#); size depends on cartridge. birdOS carry policy documents accepted 8/16/32 KiB MS/GG RAM sizes. |
| Firmware | Optional firmware features may differ by version. No explicit GG firmware entry in birdOS. |

The GG LCD visible geometry is also represented by the [MAME Sega driver](https://github.com/mamedev/mame/blob/master/src/mame/sega/sms.cpp).

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `GG`, `.zip`, `.gg`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `gearsystem` via RetroArch by default. Alternate providers: genesis_plus_gx.
- [Core lock](../../../tools/system/cores.lock): [`drhelius/Gearsystem@4819f8a7f2d3`](https://github.com/drhelius/Gearsystem/tree/4819f8a7f2d3ba5c6d4562055bc5de0cdc612cbd); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: not in UNTESTED table (not independent conformance evidence).
- Historical catalog field `picodrive_libretro.so` differs from the default dispatch; prefer the generated provider mapping.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
