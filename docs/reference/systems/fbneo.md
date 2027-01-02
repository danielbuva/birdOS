# FINALBURN NEO — FBNEO

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/fbneo/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Game, board and mode dependent; no single verified value. |
| Refresh | Game, board and mode dependent; no single verified value. |
| Aspect | Game, board and mode dependent; no single verified value. |
| Sound | Game, board and mode dependent; no single verified value. |
| Controls | Game-specific coin, start, stick/buttons and specialized controls; no universal mapping. |
| Progress and sizes | Per-game nonvolatile memory, high scores or memory-card files where supported; state snapshots are provider-specific, not a fixed size. |
| Firmware | ROMset and BIOS archive dependencies are driver-specific. |

This is a multi-board emulator category, not one physical system.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `FBNEO`, `.zip`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `fbneo` via RetroArch by default. Alternate providers: mame2003_plus.
- [Core lock](../../../tools/system/cores.lock): [`libretro/FBNeo@09e450812535`](https://github.com/libretro/FBNeo/tree/09e45081253540b11199d44aa1f9b419e621c13c); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: not in UNTESTED table (not independent conformance evidence).
- Historical catalog field `km_fbneo_xtreme_amped_libretro.so` differs from the default dispatch; prefer the generated provider mapping.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
