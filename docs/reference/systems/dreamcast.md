# DREAMCAST — DREAMCAST

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/flycast/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Current Flycast documents selectable 640×480 and higher internal render sizes, not a universal physical display resolution. |
| Refresh | Region/video mode dependent; exact fork output unverified. |
| Aspect | 4:3 core presentation documented, subject to options and game. |
| Sound | Game, board and mode dependent; no single verified value. |
| Controls | D-pad, analog stick, triggers, four face buttons and Start; peripheral support depends on build. |
| Progress and sizes | VMU, nonvolatile system memory and provider-specific snapshots; sizes/slot mapping not established for the pinned build. |
| Firmware | Current upstream documents Dreamcast boot/flash firmware files; this is not a guarantee of the pinned fork’s HLE/BIOS behavior. |

Current upstream is not the pinned flycast2021 fork.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `DREAMCAST`, `.chd`, `.cdi`, `.gdi`, `.cue`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `flycast2021` via RetroArch by default. Alternate providers: none in other_cores().
- [Core lock](../../../tools/system/cores.lock): [`metallic77/flycast@603814c9f73b`](https://github.com/metallic77/flycast/tree/603814c9f73b773c455d9a497f389d2f93a257fd); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: `dc/dc_boot.bin`; `dc/dc_flash.bin`. Status: not in UNTESTED table (not independent conformance evidence).
- Historical catalog field `flycastvl_libretro.so` differs from the default dispatch; prefer the generated provider mapping.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
