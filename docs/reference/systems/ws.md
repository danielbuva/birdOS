# Bandai WonderSwan / Color (WS)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Landscape/portrait play; two direction-button banks and A/B/Start. Primary physical matrix and native display and sound clocks not independently verified.

## Emulator output and persistence

Core documents 75.47 fps and 44,100 Hz, 14:9 landscape aspect with portrait variants. Cart .srm distinct from states, exact backup size title-dependent. No external BIOS listed.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | WS under /storage/roms |
| Catalog suffixes | .zip, .ws, .wsc |
| Launch owner | Beetle WonderSwan (Cygne) |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Beetle Cygne](https://docs.libretro.com/library/beetle_cygne/); [Mednafen WonderSwan](https://mednafen.github.io/documentation/wswan.html)
