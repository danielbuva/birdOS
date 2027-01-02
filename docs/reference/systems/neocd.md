# NEO GEO CD — NEOCD

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://github.com/libretro/neocd_libretro).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Game, board and mode dependent; no single verified value. |
| Refresh | Game, board and mode dependent; no single verified value. |
| Aspect | Game, board and mode dependent; no single verified value. |
| Sound | CD-audio tracks and synthesized audio; exact pinned frequency/routing unverified. |
| Controls | Directional input, four action buttons and Start; verify mapping in pinned core. |
| Progress and sizes | Memory card/backup and core-specific save states, sizes not established. |
| Firmware | Upstream NeoCD documentation describes region/model-dependent BIOS in system/neocd; check pinned behavior rather than assuming HLE. |

CD-specific format, not Neo Geo cartridge ROMset; current upstream advertises CUE and CHD.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `NEOCD`, `.chd`, `.cue`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `neocd` via RetroArch by default. Alternate providers: none in other_cores().
- [Core lock](../../../tools/system/cores.lock): [`libretro/neocd_libretro@5eca2c8fd567`](https://github.com/libretro/neocd_libretro/tree/5eca2c8fd567b5261251c65ecafa8cf5b179d1d2); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: `neocd/000-lo.lo`; `neocd/neocd_z.rom`. Status: untested.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
