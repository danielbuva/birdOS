# DOOM (DOOM)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Provider docs report 60 fps, 44.1 kHz audio and 4:3 aspect with configurable resolution. This is core rendering, not fixed console timing.
- **Input:** Gamepad, keyboard and mouse as configured.
- **Persistence and size:** Doom native save and configuration files; game/version dependent length.
- **Firmware or content:** Compatible game WAD and engine support data, not a hardware BIOS.

Primary: [provider documentation](https://docs.libretro.com/library/prboom/); [source pinned in birdOS](https://github.com/libretro/libretro-prboom/tree/4849268e7342494193f2bbf2d0128a751cf58da7).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `DOOM` with `.wad`, `.iwad`, `.pwad`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `doom / retroarch / prboom`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
