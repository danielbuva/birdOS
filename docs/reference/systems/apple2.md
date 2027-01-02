# APPLE II (APPLE2)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Apple II configurations and display modes differ. No numeric libretro pixel geometry, aspect, video rate or audio rate verified.
- **Input:** Keyboard, joystick/paddle, mouse per model and option.
- **Persistence and size:** Disk-image progress and machine states; variable size.
- **Firmware or content:** Model-specific firmware present or required: exact external obligations for pin unverified.

Primary: [provider documentation](https://docs.libretro.com/library/applewin/); [supplementary upstream reference](https://github.com/audetto/AppleWin); [source pinned in birdOS](https://github.com/audetto/AppleWin/tree/21727fe017b629d21245af9ac150ab233c97b133).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `APPLE2` with `.do`, `.dsk`, `.po`, `.nib`, `.woz`, `.2mg`, `.hdv`, `.zip`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `apple2 / retroarch / applewin`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
