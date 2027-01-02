# SNK Neo Geo Pocket / Color (NGP)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Monochrome and color variants; directional stick, A/B, Option core mapping. Original physical matrix, refresh, native audio rate not independently verified.

## Emulator output and persistence

Core documents 60 fps, 44,100 Hz and 20:19 aspect. Core-owned cartridge .flash distinct from states, no universal capacity established. No external BIOS listed.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | NGP under /storage/roms |
| Catalog suffixes | .zip, .ngp, .ngc |
| Launch owner | Beetle NGP (Neopop) |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Beetle Neopop](https://docs.libretro.com/library/beetle_neopop/); [Mednafen NGP](https://mednafen.github.io/documentation/ngp.html)
