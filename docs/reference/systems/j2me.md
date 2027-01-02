# JAVA PHONE (J2ME)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Current docs report default canvas 240×320 (3:4), rotated 320×240 (4:3), 60 Hz frontend refresh, 44.1 kHz stereo. Alternate canvas sizes exist; MIDlet rate and frontend cap need not match.
- **Input:** Mapped mobile keypad/controller.
- **Persistence and size:** RecordStore and FileConnection files, variable sizes, separated from frontend snapshots; exact snapshot compatibility unverified.
- **Firmware or content:** Local MIDlet JAR with valid entry is content. Provider does not require a separate JVM or firmware image.

Primary: [provider documentation](https://docs.libretro.com/library/nano_j2me/); [source pinned in birdOS](https://github.com/lucinhu/nano_j2me/tree/da36de8175b6d7fad464f6e8c7b29f2d1fd728dd).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `J2ME` with `.jar`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `j2me / retroarch / nano_j2me`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
