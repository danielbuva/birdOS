# ATARI ST (ATARIST)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Hatari manual describes multiple ST video modes, including 320×200 low resolution; color timing differs across TV standards, and monochrome modes differ again. Core geometry/rate/audio numeric fields are not reliably specified in the Libretro page.
- **Input:** Keyboard, mouse and joystick.
- **Persistence and size:** Disk images and machine state snapshots, variable lengths.
- **Firmware or content:** Libretro Hatari requires a TOS image. Standalone Hatari documents EmuTOS as an alternative; pinned support not replayed.

Primary: [provider documentation](https://docs.libretro.com/library/hatari/); [supplementary upstream reference](https://hatari-emu.org/doc/manual.html); [source pinned in birdOS](https://github.com/libretro/hatari/tree/24e7bd744f24f20b464385f365a3850c269bd140).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `ATARIST` with `.st`, `.msa`, `.stx`, `.dim`, `.ipf`, `.m3u`, `.zip`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `atarist / retroarch / hatari`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
