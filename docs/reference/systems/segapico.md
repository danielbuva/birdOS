# SEGA PICO — SEGAPICO

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/genesis_plus_gx/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | No exact pinned Pico geometry established. |
| Refresh | Region/mode dependent; unknown exact values. |
| Aspect | No verified fixed aspect. |
| Sound | 44.1 kHz documented Genesis Plus GX output, not a measurement of Pico hardware. |
| Controls | Pico-specific book/pen input and mapping need independent validation; standard gamepad equivalence not established. |
| Progress and sizes | Cartridge backup (.srm) when present, plus provider-specific snapshots (.state#); sizes depend on title/mapper. |
| Firmware | No explicit Pico firmware entry; exact per-title requirements not established. |

Pico hardware/input is not equivalent to the Mega Drive route despite sharing a core.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `SEGAPICO`, `.md`, `.bin`, `.zip`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `genesis_plus_gx` via RetroArch by default. Alternate providers: none in other_cores().
- [Core lock](../../../tools/system/cores.lock): [`libretro/Genesis-Plus-GX@5d0164bc3f67`](https://github.com/libretro/Genesis-Plus-GX/tree/5d0164bc3f6795c84bc1f0035554743d14604acc); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: untested.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
