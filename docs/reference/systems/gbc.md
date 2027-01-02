# Nintendo Game Boy Color (GBC)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

GB family 160×144 (10:9 sample matrix), D-pad, A/B, Start/Select. Color-specific panel timing and sound clocks not independently verified.

## Emulator output and persistence

Gambatte documents 59.7275005696 fps; geometry and sample-rate fields unspecified. Optional gbc_bios.bin. Battery or clock records depend on cartridge/mapper; .srm and states distinct, exact sizes unverified.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | GBC under /storage/roms |
| Catalog suffixes | .zip, .gbc |
| Launch owner | Gambatte; alternate mGBA |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Nintendo GB overview](https://www.nintendo.com/en-gb/Hardware/Nintendo-History/Game-Boy/Game-Boy-627031.html); [Gambatte](https://docs.libretro.com/library/gambatte/)
