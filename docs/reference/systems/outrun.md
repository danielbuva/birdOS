# OUT RUN (OUTRUN)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core base 320×224; default 4:3 display, with documented 30/60/120 fps modes. Audio is normally 44.1 kHz; documentation lists 44.04 kHz for 120 fps mode.
- **Input:** Mapped joystick/analog steering and buttons.
- **Persistence and size:** Game scores/settings, exact save format and length unverified.
- **Firmware or content:** Requires matching game ROM data; this is game content, not separate console firmware.

Primary: [provider documentation](https://docs.libretro.com/library/cannonball/); [source pinned in birdOS](https://github.com/libretro/cannonball/tree/2e3aa8b7cc447e803be93b2222eacdfacd4e5ddc).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `OUTRUN` with `.game`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `outrun / retroarch / cannonball`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
