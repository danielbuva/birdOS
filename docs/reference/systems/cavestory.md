# CAVE STORY (CAVESTORY)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core docs specify 60 fps and 4:3, and list 22.05 kHz under a mislabeled FPS field; actual audio rate and pixel geometry at pin unverified.
- **Input:** Mapped RetroPad.
- **Persistence and size:** Profile save files (profile#.dat); whole-machine states not supported according to the docs. Exact lengths unverified.
- **Firmware or content:** Compatible Cave Story data resources, not a hardware BIOS.

Primary: [provider documentation](https://docs.libretro.com/library/nxengine/); [source pinned in birdOS](https://github.com/libretro/nxengine-libretro/tree/fd1c0686f8b4c0aea9b5addbc077e3ad7da23bb7).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `CAVESTORY` with `.exe`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `cavestory / retroarch / nxengine`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
