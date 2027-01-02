# Nintendo Famicom / NES (FC)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Hardware-test-derived PPU notes show 256×240 active raster samples, 16:15 matrix but not CRT picture aspect. NTSC/PAL timing and overscan differ. D-pad, A/B, Start/Select; native sound generators not fixed PCM stream.

## Emulator output and persistence

Nestopia reports NTSC 60.098814 fps and PAL 50.006979 fps, 48 kHz audio, configurable aspect/crop. Cartridge battery RAM size varies. FDS disk persistence is separate and requires disksys.rom upstream; no explicit corresponding dispatcher preflight. States separate from both.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | FC under /storage/roms |
| Catalog suffixes | .zip, .nes, .fds |
| Launch owner | Nestopia (legacy catalog label fceumm) |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[NESdev hardware-test raster](https://www.nesdev.org/wiki/PPU_rendering); [NESdev timing](https://www.nesdev.org/wiki/PPU_frame_timing); [Nestopia](https://docs.libretro.com/library/nestopia/)
