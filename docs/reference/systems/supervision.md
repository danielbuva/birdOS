# Watara Supervision (SUPERVISION)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Primary hardware manual not verified: LCD dimensions, native refresh, aspect, audio rate, controller layout and cart backup sizes remain unknown.

## Emulator output and persistence

Potator docs have no AV timing/geometry table. State support distinct from cartridge persistence; exact save size and external BIOS requirements not established. Measure pinned AV callbacks before setting defaults.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | SUPERVISION under /storage/roms |
| Catalog suffixes | .zip, .sv, .bin |
| Launch owner | Potator |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Potator](https://docs.libretro.com/library/potator/)
