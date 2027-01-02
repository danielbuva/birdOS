# Nintendo Game Boy (GB)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Original: 160×144 four-shade LCD (10:9 sample matrix), D-pad, A/B, Start/Select; four sound channels and stereo headphones. Nintendo's overview does not establish exact panel cadence or PCM output rate.

## Emulator output and persistence

Gambatte documents 59.7275005696 fps; geometry and sample-rate fields are unspecified. Optional gb_bios.bin boot ROM. Battery .srm size depends on cartridge/mapper; states are separate.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | GB under /storage/roms |
| Catalog suffixes | .zip, .gb |
| Launch owner | Gambatte; alternate mGBA |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Nintendo hardware overview](https://www.nintendo.com/en-gb/Hardware/Nintendo-History/Game-Boy/Game-Boy-627031.html); [Gambatte](https://docs.libretro.com/library/gambatte/)
