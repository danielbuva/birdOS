# Nintendo Super Game Boy (SGB)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

GB game matrix 160×144 (10:9); accessory presents it on a television with borders/palettes, not a new LCD. Standard GB controls mapped to console pad. No new universal save size, native PCM rate or frame cadence established.

## Emulator output and persistence

mGBA generic docs list optional sgb_bios.bin and 32,768 Hz audio; exact SGB output not verified. Cartridge battery memory title-specific, distinct from state. Session source explicitly sets Super Game Boy model and borders ON. Catalog accepts .sgb, absent from cited upstream extension list; actual extension execution not established.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | SGB under /storage/roms |
| Catalog suffixes | .zip, .gb, .gbc, .sgb |
| Launch owner | mGBA |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Nintendo GB overview](https://www.nintendo.com/en-gb/Hardware/Nintendo-History/Game-Boy/Game-Boy-627031.html); [mGBA](https://docs.libretro.com/library/mgba/); [local session source](../../../tools/system/bird-session.h)
