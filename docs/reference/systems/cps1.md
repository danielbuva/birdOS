# CAPCOM CPS I — CPS1

**Evidence: analysis / source reference, 2027-01-02.** No runtime, hardware, commercial content or firmware was used. Hardware board-model figures and upstream core output are different evidence; upstream documentation may describe a newer revision than the birdOS pin.

## Documented system and emulator facts

Primary provider reference: [upstream documentation](https://docs.libretro.com/library/fbneo/).

| Property | Documented reference / remaining limits |
|---|---|
| Video geometry | MAME CPS-1/2 board driver models 384×224 active pixels. |
| Refresh | Board timing 8 MHz/(512×262), about 59.64 Hz, from MAME model—not FBNeo measurement. |
| Aspect | CRT presentation not inferred from active-pixel ratio. |
| Sound | YM2151 and OKIM6295 in standard CPS-1 model; QSound variants exist. |
| Controls | Game-specific coin, start, stick/buttons and specialized controls; no universal mapping. |
| Progress and sizes | Per-game nonvolatile memory, high scores or memory-card files where supported; state snapshots are provider-specific, not a fixed size. |
| Firmware | Matching sets/dependencies needed; no system-wide firmware listed. |

Board model sources: [CPS header](https://github.com/mamedev/mame/blob/master/src/mame/capcom/cps1.h), [CPS-1 driver](https://github.com/mamedev/mame/blob/master/src/mame/capcom/cps1.cpp).

## birdOS source verification

- [Launcher catalog](../../../generate-launcher-catalog.py): `CPS1`, `.zip`. Catalog lists recognized extensions, not a guarantee that every file is compatible.
- [Runtime dispatch](../../../kernel/rocknix/stock-root/run-content.sh): `fbneo` via RetroArch by default. Alternate providers: mame2003_plus.
- [Core lock](../../../tools/system/cores.lock): [`libretro/FBNeo@09e450812535`](https://github.com/libretro/FBNeo/tree/09e45081253540b11199d44aa1f9b419e621c13c); [state format registry](../../../tools/system/state-formats.tsv) identifies epoch 1. Patched builds may differ from upstream documentation.
- [Configurator](../../../configurator/build-catalog.py) firmware list: none listed (not proof no firmware is required). Status: not in UNTESTED table (not independent conformance evidence).
- Historical catalog field `km_fbneo_xtreme_amped_libretro.so` differs from the default dispatch; prefer the generated provider mapping.

No per-system numeric output/panel override or runtime values were established in this audit. Display geometry, region rate, audio, controls, and provider-specific persistence need verification with original diagnostic content on the pinned builds. Retain opaque saves and states with their owner; see [game progress](../card-game-progress.md) and [save carry policy](../../SAVE_CARRY.md). Do not infer cross-provider compatibility from matching extensions.
