# Mega Duck / Cougar Boy (MEGADUCK)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

No original primary manual verified; do not transfer GB hardware characteristics from shared SameBoy code. Native physical matrix, refresh, audio rate and backup capacities unverified. Core controller table is the input reference.

## Emulator output and persistence

Core docs list 59.7275 fps, 384,000 Hz and 10:9 aspect. This unusually high audio figure needs confirmation from pinned output, not hardware rate. No required BIOS listed; save RAM/clock applicability and sizes unverified.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | MEGADUCK under /storage/roms |
| Catalog suffixes | .bin, .zip |
| Launch owner | SameDuck |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[SameDuck](https://docs.libretro.com/library/sameduck/)
