# Nintendo Pokémon Mini (POKEMINI)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Emulator represents 96×64 matrix; original panel timing and sound clocks not independently verified. Game-specific buttons and sensor actions represented by core mappings.

## Emulator output and persistence

Core documents 96×64 base to 576×384, 3:2, 72 fps, 44,100 Hz output. EEPROM .eep distinct from states, exact capacity unverified. Optional bios.min.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | POKEMINI under /storage/roms |
| Catalog suffixes | .zip, .min |
| Launch owner | PokeMini |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[PokeMini](https://docs.libretro.com/library/pokemini/)
