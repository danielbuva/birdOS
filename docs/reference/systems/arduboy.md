# Arduboy (ARDUBOY)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

FX-C maker specifies 128×64 one-bit OLED (2:1), 1 KiB EEPROM, 32 KiB flash, 2.5 KiB RAM, 16 MB external flash; earlier variants differ. Native sound software-generated; cadence, PCM rate and button mapping not verified here.

## Emulator output and persistence

Arduous docs have no geometry/timing table. EEPROM hardware capacity not proof of emulator save-container size; state/EEPROM need separate evidence. No common external BIOS listed. Catalog .hex recognition does not guarantee external-FX content works.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | ARDUBOY under /storage/roms |
| Catalog suffixes | .hex, .zip |
| Launch owner | Arduous |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Arduboy FX-C maker](https://www.arduboy.com/shop/p/arduboy-fx-c); [Arduous](https://docs.libretro.com/library/arduous/)
