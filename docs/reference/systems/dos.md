# DOS (DOS)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core base mode 320×200, but title and timing options determine output dimensions, presentation aspect, frame and sample rates.
- **Input:** Keyboard, mouse and mapped gamepad.
- **Persistence and size:** Writable disk overlay files, ordinary game data and optional snapshots; variable sizes.
- **Firmware or content:** DOS/PC environment uses game and sometimes bootable OS media, not a universal handheld BIOS requirement.

Primary: [provider documentation](https://docs.libretro.com/library/dosbox_pure/); [source pinned in birdOS](https://github.com/schellingb/dosbox-pure/tree/b9f8bc681c55301b7430070b1c2057b3744ad480).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `DOS` with `.zip`, `.dosz`, `.cue`, `.iso`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `pc / retroarch / dosbox_pure`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
