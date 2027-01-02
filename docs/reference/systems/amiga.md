# AMIGA (AMIGA)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** PUAE documentation describes PAL around 50 Hz or NTSC around 59.94 Hz, mode-dependent output: 360/720/1440 pixels across and 288/576 PAL or 240/480 NTSC; automatic aspect selection. Audio output is 44.1 kHz.
- **Input:** Keyboard, joystick and mouse.
- **Persistence and size:** Virtual disk/hardfile writes, WHDLoad save data and serialized states; sizes depend on media and title.
- **Firmware or content:** Kickstart depends on machine configuration. Current PUAE documents AROS as an alternative, but the pinned older PUAE2021 implementation has not been replayed.

Primary: [provider documentation](https://docs.libretro.com/library/puae/); [source pinned in birdOS](https://github.com/libretro/libretro-uae/tree/87cbcb27809c2800418bf81da21a766de28029a0).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `AMIGA` with `.adf`, `.lha`, `.hdf`, `.m3u`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `amiga / retroarch / puae2021`. Catalog provider and canonical route agree. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
