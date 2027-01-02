# MSX (MSX)

**Verified — analysis only**: upstream reference and static birdOS configuration. No actual firmware, games, device, or production build run. Upstream documented values are not measurements of this pinned birdOS binary.

- **Display/timing/audio:** fMSX documents nominal 60 fps and 48 kHz audio; MSX1/2/2+ and NTSC/PAL are configurable, not a single native pixel size or aspect.
- **Input:** Keyboard and joystick.
- **Persistence and size:** Serialized states are documented; generic save-RAM is not listed as supported. Writable media behavior and lengths require a model-specific check.
- **Firmware or content:** fMSX documents model-dependent MSX firmware, extended ROMs and optional disk/sound firmware.

Primary: [provider documentation](https://docs.libretro.com/library/fmsx/); [supplementary upstream reference](https://docs.libretro.com/library/bluemsx/); [source pinned in birdOS](https://github.com/libretro/fmsx-libretro/tree/fbe4dfc4c3e3f7eb27089def3d663a905b181845).

## birdOS comparison

The [catalog](../../../generate-launcher-catalog.py) recognizes `MSX` with `.zip`, `.rom`, `.dsk`, `.cas`. The [canonical route](../../../kernel/rocknix/stock-root/run-content.sh) selects `msx / retroarch / fmsx`. The historical catalog string names blueMSX, whereas the canonical runtime selects fMSX, and no MSX alternate is offered by the reviewed route list. These cores have distinct firmware arrangements and outputs; the shell path prepares the fMSX firmware names using existing user-supplied shared ROMs when required. Do not infer blueMSX compatibility from the catalog string. The [native session](../../../tools/system/bird-session.h) defaults an unset aspect to the core, and uses 48 kHz PipeWire output unless the null driver was explicitly selected. This is the frontend output sink, not the emulated audio rate. The exact mode/default and save lengths in the built birdOS core remain unverified. [Locked core sources](../../../tools/system/cores.lock) identify the intended build. No change proposed solely from these upstream reference values.
