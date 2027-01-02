# Nintendo Game & Watch (GW)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Original segment LCDs differ by unit (no universal hardware pixel matrix, refresh, aspect, PCM rate, controls or save size).

## Emulator output and persistence

Core uses game-specific converted simulation data, not a universal hardware ROM. 60 fps, 44,100 Hz output; geometry/aspect/controls game-specific. Core documents no save RAM or states, no common BIOS. Original device clock/high score not proof of simulator persistence.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | GW under /storage/roms |
| Catalog suffixes | .mgw |
| Launch owner | GW |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[GW documentation](https://docs.libretro.com/library/gw/)
