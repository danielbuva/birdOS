# OPENBOR (OPENBOR)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Standalone 2D engine. Modules and the engine display configuration determine dimensions, aspect, presentation rate and sound; no universal hardware modes.
- **Input:** Module-defined player bindings, keyboard/gamepad.
- **Persistence and size:** Engine and module save/settings data; variable sizes; no universal snapshot format.
- **Firmware or content:** Compatible module PAK content, not an emulated machine firmware.

Primary: [provider documentation](https://github.com/DCurrent/openbor).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `OPENBOR` with `.pak`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `openbor / OpenBOR / OpenBOR`. The catalog identifies this as `ext-openbor7530`, not a RetroArch core. The standalone runtime is not covered by the RetroArch audio or aspect settings. No change proposed solely from these upstream reference values.
