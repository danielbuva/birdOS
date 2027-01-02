# PORTS (Ports)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Native or compatibility runtime varies by port. Resolution, aspect, frame and audio rates depend on the selected title; no common virtual hardware.
- **Input:** Per-port input mapping.
- **Persistence and size:** Native game saves/settings under port-specific paths and formats; variable sizes.
- **Firmware or content:** Ports can require external game data and runtime libraries; no common hardware BIOS.

Primary: [provider documentation](https://portmastergames.com/packaging); [supplementary upstream reference](https://portmastergames.com/faq).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `Ports` with `.sh`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `ports / portmaster / portmaster`. The catalog identifies this as `external`, not a RetroArch core. The standalone runtime is not covered by the RetroArch audio or aspect settings. No change proposed solely from these upstream reference values.
