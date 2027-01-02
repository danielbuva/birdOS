# SUPERGRAFX — SUPERGRAFX

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/beetle_sgx/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | Core docs describe scanline configuration and max 512×243. |
| Refresh | 59.82 fps documented core output. |
| Aspect | Core aspect is configurable; exact hardware presentation unverified. |
| Sound | 44.1 kHz documented core output. |
| Controls | PCE-style controls and supported controller variants. |
| Progress and sizes | Battery backup and core-specific snapshots; exact compatible save size unverified. |
| Firmware | No explicit firmware for cartridge route in birdOS; CD options in upstream are a separate case. |

SuperGrafx route uses a separate pinned core, not beetle_pce_fast.

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `SUPERGRAFX`, `.sgx`, `.pce`, `.zip`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `beetle_supergrafx` via RetroArch by default. Alternate providers: none in other_cores().
- [Core lock](../../../tools/system/cores.lock): [`libretro/beetle-supergrafx-libretro@9c11dcd213a7`](https://github.com/libretro/beetle-supergrafx-libretro/tree/9c11dcd213a79d57d2c86313971631af801f2cdc); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: untested.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
