# QUAKE (QUAKE)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core docs report 60 fps, 44.1 kHz audio and 4:3 aspect with selectable resolution. Other source revisions offer selectable audio rates; pin not measured.
- **Input:** Gamepad and mouse controls.
- **Persistence and size:** Engine save slots and settings, variable length.
- **Firmware or content:** Compatible game PAK resources; not a hardware firmware image.

Primary: [provider documentation](https://docs.libretro.com/library/tyrquake/); [source pinned in birdOS](https://github.com/libretro/tyrquake/tree/67db338ff4d27fdbcead61d4e54938d758ae62cb).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `QUAKE` with `.pak`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `quake / retroarch / tyrquake`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
