# Nintendo Virtual Boy (VB)

**Analysis — checked 2027-01-02 UTC.** Source review only: no device, playable content or runtime AV measurement. Unknown fields are not defaults.

## Original hardware

Stereo scanned display; dual D-pads, A/B, L/R, Start/Select represented in core mapping. Exact original matrix, timing and native audio rate not independently verified; combined stereo image differs from per-eye view.

## Emulator output and persistence

Core documents 50.27 fps, 44,100 Hz, 12:7 aspect, stereo mode-dependent composition. Cart .srm size title-dependent, states separate; no external BIOS listed.

## birdOS integration

| Field | Source-observed configuration |
| --- | --- |
| Catalog system | VB under /storage/roms |
| Catalog suffixes | .zip, .vb |
| Launch owner | Beetle VB |

See [catalog](../../../generate-launcher-catalog.py), [dispatcher](../../../kernel/rocknix/stock-root/run-content.sh), [provider pins](../../../tools/system/cores.lock), [build recipe](../../../tools/system/cores.sh), and [generated emulator choices](../../../generate-launcher-emulators.py). [Card data contract](../../DATA_V1.md) distinguishes provider-owned data from states. File recognition does not establish execution or compatibility.

## Sources

[Beetle VB](https://docs.libretro.com/library/beetle_vb/); [Mednafen VB](https://mednafen.github.io/documentation/vb.html)
