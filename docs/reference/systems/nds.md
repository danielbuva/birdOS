# Nintendo DS (NDS)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Two 256×192 displays (4:3 each), bottom touch, D-pad, A/B/X/Y, L/R, Start/Select, mic. Combined aspect depends on arrangement/spacing. Native sound generators not fixed PCM rate.

## Emulator output and persistence

Pinned standalone AV dimensions, frame rate, audio rate and firmware requirements not verified. .dsv wrapper and numbered states distinguished by local data contract. Cartridge backup size/type title-dependent; no assumed cross-provider compatibility.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | NDS under /storage/roms |
| Catalog suffixes | .nds, .zip |
| Launch owner | DraStic standalone; alternate DSperate |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[GBATEK emulator author's DS hardware reference](https://problemkaputt.de/gbatek.htm); [local emulator documentation](../../EMULATORS.md)
