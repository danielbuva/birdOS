# MAME — MAME

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/mame2003_plus/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Game, board and mode dependent; no single verified value. |
| Refresh | Game, board and mode dependent; no single verified value. |
| Aspect | Game, board and mode dependent; no single verified value. |
| Sound | MAME 2003-Plus documents configurable sample rate with 48 kHz default; not a universal hardware rate. |
| Controls | Game-specific coin, start, stick/buttons and specialized controls; no universal mapping. |
| Progress and sizes | Per-game nonvolatile memory, high scores or memory-card files where supported; state snapshots are provider-specific, not a fixed size. |
| Firmware | ROMset, BIOS and device dependencies vary by driver. |

Multi-board category; alternate FBNeo accepts a different set of drivers/versions.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `MAME`, `.zip`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `mame2003_plus` via RetroArch by default. Alternate providers: fbneo.
- [Core lock](../../../tools/system/cores.lock): [`libretro/mame2003-plus-libretro@5373e38e1091`](https://github.com/libretro/mame2003-plus-libretro/tree/5373e38e1091eb28f075513ecdc2575bafc8a5e3); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: not in UNTESTED table (not independent conformance evidence).
- Historical catalog field `km_fbneo_xtreme_amped_libretro.so` differs from the default dispatch; prefer the generated provider mapping.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
