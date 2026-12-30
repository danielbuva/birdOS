# K10 — Square 720×720 game-picture geometry

**Analysis / host arithmetic, 2026-12-30.** The RG CubeXX is specified by
[Anbernic](https://win.anbernic.com/product/486.html) as 720×720. This
is a reference for a future square layout, not a change to any provider
or other screen's defaults. Inventory is the 86 `SYSTEMS` rows of
`generate-launcher-catalog.py` on the review checkout. The historical
catalogue provider field is not authoritative for the actual launch;
`run-content.sh:rocknix_tuple` and the native launch route determine it.

For a square-pixel source grid W×H, the largest positive whole-number
scale that fits is min(720 // W, 720 // H). Center its W×scale by
H×scale output. Distinguish square-pixel integer scaling from display
aspect: standard-definition TV modes often have non-square display
pixels, and the **Original** setting should retain the core-provided
display aspect, even if that cannot coincide with equal integer scale
in both axes. No overscan/cropping/aspect override is implied. If a
mode exceeds the panel dimensions, there is no positive whole-number
fit; do not crop or claim an integer image. DS arrangements, internal
upscaling, variable-resolution and content-defined engines require the
actual output geometry rather than a guessed platform default.

The source evidence for numeric examples is:
- GB/GBC/GBA: [repository accuracy references](../tools/cloud/core-accuracy/README.md),
  [measured GBA workload](../tools/cloud/emulator-workloads/BATCH2.md)
  and [native-size examples](PLANE_DISPLAY.md).
- NGP: [locked Beetle source](https://github.com/libretro/beetle-ngp-libretro/blob/139fe34c8dfc5585d6ee1793a7902bca79d544de/libretro.c).
  WS: [locked Beetle source](https://github.com/libretro/beetle-wswan-libretro/blob/2aeb47d3a58bf0360c686f842d9bb5bd201306fe/libretro.c).
  Lynx: [locked Handy source](https://github.com/libretro/libretro-handy/blob/fca239207e9c111da3e85d2faf0b1b9d7524e498/libretro/libretro.cpp)
  and [authored diagnostic](../tools/a53/frame-roms/FrameLynx.c).
  Supervision: [repository callback check](../tools/system/check-potator.c).
- Native Arduboy: [maker's specifications](https://old.arduboy.com/index2.html);
  GG/MS/SG1000: [Gearsystem mode/geometry documentation](https://docs.libretro.com/library/gearsystem/);
  Pokémon Mini: [core documentation](https://docs.libretro.com/library/pokemini/).
- FC/SNES/MD: [source-review examples](PLANE_DISPLAY.md); MD256 from
  [host workload](../tools/cloud/emulator-workloads/BATCH2.md).
- PSP: [original workload SDK geometry](../tools/cloud/emulator-workload-builds/psp/README.md).
  DS: [original diagnostics](../tools/dsperate/programs/README.md).
- PICO-8: [creator's normal display specification](https://www.lexaloffle.com/pico-8.php);
  TIC-80: [creator documentation](https://tic80.com/learn);
  WASM-4: [creator specification](https://wasm4.org/docs/).

## Inventory and exact grid-fit examples

A dash explicitly means the dimensions/selected core mode were not
established in this review, not a missing feature or a forced 4:3
default. Those entries need provider-reported width, height and display
aspect at the actual ordinary content mode. The standalone routes are
included for completeness, but are not rows of the RetroArch Picture
app. No actual games, firmware or provider binaries were run.

| System | Mode | Source pixels | Whole scale | 720 square output | Shape / scope |
|---|---|---:|---:|---:|---|
| `A2600` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `A5200` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `A7800` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `AMIGA` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `ATOMISWAVE` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `C64` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `COLECO` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CPC` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `ARDUBOY` | hardware native | 128×64 | 5 | 640×320 | 2:1; manufacturer; provider output unverified |
| `ATARI800` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CPS1` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CPS2` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CPS3` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `DOS` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `DREAMCAST` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `FBNEO` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `FC` | NES reference mode | 256×240 | 2 | 512×480 | 16:15 pixel grid; retain core/TV display ratio |
| `GB` | native LCD | 160×144 | 4 | 640×576 | 10:9; repository DMG reference and PLANE_DISPLAY |
| `GBA` | native LCD | 240×160 | 3 | 720×480 | 3:2; repository mGBA workload |
| `GBC` | native LCD | 160×144 | 4 | 640×576 | 10:9; repository CGB reference |
| `GG` | native GG example | 160×144 | 4 | 640×576 | 10:9; Gearsystem docs; SMS/linked modes differ |
| `GW` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `HBMAME` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `INTV` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `LYNX` | landscape native | 160×102 | 4 | 640×408 | 80:51; Handy nominal |
| `LYNX` | portrait mode example | 102×160 | 4 | 408×640 | 51:80; Handy rotation |
| `ATARIST` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `EASYRPG` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SCUMMVM` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CAVESTORY` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CHANNELF` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PC88` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PC98` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `X1` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `VIC20` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PLUS4` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `C128` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PET` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `3DO` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `J2ME` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `WOLF` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `OUTRUN` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `ONSCRIPTER` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `APPLE2` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `DAPHNE` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `CHIP8` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `DOOM` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `MAME` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `MD` | 320-wide reference mode | 320×224 | 2 | 640×448 | 10:7 pixel grid; retain core/TV display ratio |
| `MD` | 256-wide workload example | 256×224 | 2 | 512×448 | 8:7 pixel grid; retain core/TV display ratio |
| `32X` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `MS` | Gearsystem ordinary mode | 256×192 | 2 | 512×384 | 4:3 in this mode; overscan/extended modes differ |
| `MS` | extended example | 256×224 | 2 | 512×448 | 8:7 pixel grid; respect core aspect |
| `MEGADUCK` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `MSX` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `N64` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `NAOMI` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `NDS` | one LCD reference | 256×192 | 2 | 512×384 | 4:3; standalone screen layout varies |
| `NDS` | stacked no-gap illustration | 256×384 | 1 | 256×384 | 2:3 composite grid; not a layout default |
| `NDS` | side by side no-gap illustration | 512×192 | 1 | 512×192 | 8:3 composite grid; not a layout default |
| `NEOCD` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `NEOGEO` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `NGP` | locked core native mode | 160×152 | 4 | 640×608 | 20:19; pinned Beetle NGP |
| `ODYSSEY2` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `OPENBOR` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PCE` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PCECD` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PICO` | nominal normal canvas | 128×128 | 5 | 640×640 | 1:1; original fantasy console; core/presentation may differ |
| `POKEMINI` | native 1x example | 96×64 | 7 | 672×448 | 3:2; provider internal scale can differ |
| `PS` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `PSP` | native screen reference | 480×272 | 1 | 480×272 | 30:17; standalone resolution and renderer vary |
| `Ports` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `QUAKE` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SATURN` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SEGACD` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SEGAPICO` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SG1000` | Gearsystem ordinary mode | 256×192 | 2 | 512×384 | 4:3 in this mode; overscan may differ |
| `X68000` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SGB` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SNES` | ordinary reference mode | 256×224 | 2 | 512×448 | 8:7 pixel grid; retain core/TV display ratio |
| `SUPERGRAFX` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `SUPERVISION` | native LCD callback | 160×160 | 4 | 640×640 | 1:1; repository Potator check |
| `TIC80` | nominal canvas | 240×136 | 3 | 720×408 | 30:17; original fantasy console |
| `UZEBOX` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `VB` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `VECTREX` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `VIRCON32` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `WASM4` | nominal canvas | 160×160 | 4 | 640×640 | 1:1; original fantasy console |
| `WS` | landscape native | 224×144 | 3 | 672×432 | 14:9; pinned Beetle WonderSwan |
| `WS` | portrait mode example | 144×224 | 3 | 432×672 | 9:14; preserve game orientation |
| `ZXS` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |
| `ZX81` | runtime / unverified | — | — | — | Use actual provider geometry and display aspect; no fixed source established |


The model test `python3 -B kernel/rocknix/tests/test-square-game-fit.py`
checks coverage of every current catalogue folder, exact largest fit
and centered margins for each numeric mode, and rotation symmetry in
the square. It is deliberately a geometry oracle, not a substitute for
running each core's actual rendering path, and leaves the existing
720×480 and 640×480 implementations unchanged.

**Needs owner review:** merge the canonical port geometry, validate
mode changes and aspect-respecting presentation with matched original
fixtures, test standalone screen layouts and actual panel latency.
Do not choose a universal aspect or integer mode for all systems.
