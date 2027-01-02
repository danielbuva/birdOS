# AMSTRAD CPC (CPC)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core docs specify 50 fps, 44.1 kHz, 4:3 presentation, and resolution options 384×272 or 400×300.
- **Input:** Joystick and keyboard, including virtual keyboard.
- **Persistence and size:** Disk and snapshot data; size follows media and snapshot.
- **Firmware or content:** Separate firmware requirements for the pinned build not established.

Primary: [provider documentation](https://docs.libretro.com/library/caprice32/); [source pinned in birdOS](https://github.com/libretro/libretro-cap32/tree/a5d96c5ebbda3bc89a3bd1c1691a20f5eacc232d).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `CPC` with `.dsk`, `.cdt`, `.sna`, `.zip`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `amstradcpc / retroarch / cap32`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
