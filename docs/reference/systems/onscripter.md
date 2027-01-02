# ONSCRIPTER (ONSCRIPTER)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Visual novel script engine; screen dimensions, aspect, presentation timing and audio depend on script/resources. Exact pinned output geometry/rates unverified.
- **Input:** Script-driven selection/keyboard/pointer; pinned core mapping unverified.
- **Persistence and size:** Engine save and log files; variable lengths and versions.
- **Firmware or content:** Script and game resources, not a console firmware.

Primary: [provider documentation](https://ogapee.github.io/www/onscripter_en.html); [supplementary upstream reference](https://github.com/iyzsong/onscripter-libretro); [source pinned in birdOS](https://github.com/iyzsong/onscripter-libretro/tree/ec4ff1842d498faaa844d570becf561d088deea0).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `ONSCRIPTER` with `.ons`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `onscripter / retroarch / onscripter`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
