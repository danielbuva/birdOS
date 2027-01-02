# PC ENGINE — PCE

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/beetle_pce_fast/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Core docs declare up to 512×243, with content/scanline options. |
| Refresh | 59.82 fps documented core output. |
| Aspect | 6:5 declared core aspect; not an assertion of CRT shape. |
| Sound | 44.1 kHz documented core output. |
| Controls | D-pad, I/II, Run/Select; six-button variants. |
| Progress and sizes | Battery backup (.srm) and opaque state snapshots (.state#); state size varies. The birdOS carry policy documents 2 KiB PCE backup RAM with HUBM marker, not a universal state format. |
| Firmware | CD system card firmware is not required for ordinary HuCard use in upstream docs. |

Do not equate declared maximum raster with every game’s active pixel dimensions.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `PCE`, `.zip`, `.pce`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `beetle_pce_fast` via RetroArch by default. Alternate providers: none in other_cores().
- [Core lock](../../../tools/system/cores.lock): [`libretro/beetle-pce-fast-libretro@7e9b257b8a59`](https://github.com/libretro/beetle-pce-fast-libretro/tree/7e9b257b8a591cb7e00f9e55371edba19db9799c); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: not in UNTESTED table (not independent conformance evidence).
- Historical catalog field `mednafen_pce_fast_libretro.so` differs from the default dispatch; prefer the generated provider mapping.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
