# SEGA SATURN — SATURN

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/yabasanshiro/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Game, board and mode dependent; no single verified value. |
| Refresh | Game, board and mode dependent; no single verified value. |
| Aspect | Game, board and mode dependent; no single verified value. |
| Sound | Game/mode-dependent; exact pinned audio output not verified. |
| Controls | Saturn pad variants and analog peripherals; exact pin mapping unverified. |
| Progress and sizes | Backup RAM and save states; compatible persistent format, size and slots unverified. |
| Firmware | YabaSanshiro documents BIOS handling; birdOS does not enumerate Saturn BIOS in its configurator table. Exact requirements at pin remain to verify. |

YabaSanshiro upstream graphics API requirements are not proof of actual handheld compatibility or performance.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `SATURN`, `.chd`, `.cue`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `yabasanshiro` via RetroArch by default. Alternate providers: none in other_cores().
- [Core lock](../../../tools/system/cores.lock): [`libretro/yabause@39535a6abcad`](https://github.com/libretro/yabause/tree/39535a6abcad5abf9f71c8b2a7975f005ee12ed6); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: untested.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
