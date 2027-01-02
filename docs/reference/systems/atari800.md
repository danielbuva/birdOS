# ATARI 800 (ATARI800)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** Core docs list several modes including 336×240, 320×240 and 384×288; aspect varies with model/crop. PAL and NTSC machine settings exist. Precise selected core refresh unverified; provider source reports 44.1 kHz.
- **Input:** Keyboard, joystick and console keys.
- **Persistence and size:** Writable disk images and machine snapshots; exact persistence interface and byte lengths unverified.
- **Firmware or content:** Provider documents an Altirra replacement OS/BASIC and optional original machine ROMs; pinned behavior untested.

Primary: [provider documentation](https://docs.libretro.com/library/atari800/); [supplementary upstream reference](https://github.com/libretro/libretro-atari800/blob/master/libretro/core-mapper.c); [source pinned in birdOS](https://github.com/libretro/libretro-atari800/tree/4e7fbc73765c1a9670c7506616046ad1d4ccda51).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `ATARI800` with `.atr`, `.xex`, `.xfd`, `.dcm`, `.atx`, `.car`, `.rom`, `.com`, `.bin`, `.m3u`, `.zip`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `atari800 / retroarch / atari800`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
