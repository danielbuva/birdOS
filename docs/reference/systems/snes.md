# Nintendo Super Famicom / SNES (SNES)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Nintendo specifies maximum 512×448 raster and eight sound channels; mode/region and CRT aspect vary. Standard D-pad, A/B/X/Y, L/R, Start/Select. No fixed native PCM rate inferred.

## Emulator output and persistence

Snes9x documents NTSC 60.0988118623 / PAL 50.0069789082 fps, 32,040 Hz output, base 256×224 crop or ×239 uncropped and up to 512×478. Aspect configurable. Cart .srm size title-dependent, states distinct; no common BIOS, particular addons use BS-X.bin or STBIOS.bin.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | SNES under /storage/roms |
| Catalog suffixes | .zip, .sfc, .smc, .fig, .bs |
| Launch owner | Snes9x |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Nintendo specifications](https://www.nintendo.com/en-gb/Hardware/Nintendo-History/Super-Nintendo/Technical-Details/Technical-Details-627042.html); [Snes9x](https://docs.libretro.com/library/snes9x/)
