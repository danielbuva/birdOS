# Nintendo Game Boy Advance (GBA)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

240×160 (3:2), Micro variant nominal 60 Hz. Four legacy audio channels plus two DMA channels; not a fixed PCM rate. D-pad, A/B, L/R, Start/Select. Cartridge backup: 512 B/8 KiB EEPROM, 32 KiB SRAM, 64/128 KiB Flash, title-dependent.

## Emulator output and persistence

Generic mGBA documentation advertises 32,768 Hz audio, optional gba_bios.bin, .srm and distinct state slots. Pinned AV output not measured. The birdOS menu's 65 kHz mGBA vs 32 kHz arq_GBA labels cannot be certified by generic docs.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | GBA under /storage/roms |
| Catalog suffixes | .zip, .gba |
| Launch owner | mGBA; alternate arq_GBA |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Nintendo GB Micro](https://www.nintendo.com/en-gb/Hardware/Nintendo-History/Game-Boy-Micro/Game-Boy-Micro-627145.html); [GBATEK emulator author's hardware reference](https://problemkaputt.de/gbatek.htm); [mGBA](https://docs.libretro.com/library/mgba/)
