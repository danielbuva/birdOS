# Atari Lynx (LYNX)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Landscape/portrait orientation; directional pad, A/B, options and pause represented in core mapping. Primary original LCD dimensions and sound clocks not independently verified.

## Emulator output and persistence

Handy documents 75 fps output (game updates can vary), 22,050 Hz, 80:51 aspect or inverse. Own lynxboot.img explicitly checked by dispatcher. Cartridge-specific EEPROM capacity unverified, states distinct. Local battery patch means generic state docs alone don't establish current persistence.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | LYNX under /storage/roms |
| Catalog suffixes | .zip, .lnx |
| Launch owner | Handy |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Handy](https://docs.libretro.com/library/handy/)
