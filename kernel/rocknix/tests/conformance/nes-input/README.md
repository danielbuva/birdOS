# CA1c — original NES controller serial input witness

An original mapper-0 NROM uses the standard controller strobe at `$4016`,
then eight reads of its low bit, in A, B, Select, Start, Up, Down, Left,
Right order. It writes eight corresponding tiles in the upper BG row during
VBlank. A ninth fixed black reference tile and a white background anchor
the digital two-color classification. The independent oracle maps the
requested physical buttons directly onto screen coordinates, not decoded
CPU instructions. No game assets, BIOS, music, SRAM or real saves. Hardware
references: [NESdev Standard Controller](https://www.nesdev.org/wiki/Standard_controller),
[PPU registers](https://www.nesdev.org/wiki/PPU_registers),
[PPU programmer reference](https://www.nesdev.org/wiki/PPU_programmer_reference).

```
python3 -B kernel/rocknix/tests/test-conformance-nes-input.py --fixture-only
```

The host verifies deterministic original ROM construction and sixteen
independent expected states. For actual external emulator replay supply
an approved SHA-pinned native core; otherwise the default exits 77. The
[CA1a video documentation](../nes-video/README.md) records the exact Debian
Nestopia package, URL and checksum. Extract it only to disposable scratch.

```
python3 -B kernel/rocknix/tests/test-conformance-nes-input.py --core nestopia/usr/lib/x86_64-linux-gnu/libretro/nestopia_libretro.so --core-sha256 f9fd23f71c1955ebdd591d7b8f68abf8e26d8f48e9dc61b3dcd724da0de3f569
```

Jan 2 2027 native host: 1,966,080 exact digital pixel positions across
32 held/changed/released state observations over two independent game
initializations, all single keys, ordinary diagonals with action keys,
all action keys and neutral returns. The common existing NES public ABI
adapter supports opt-in scheduled inputs and checkpoint observations;
other callers' default all-zero input and final single-frame behavior
remain unchanged. The initial common GB video adapter refused this
Nestopia load; the existing NES-specific loader resolved it, not an
emulator modification. This tests ordinary input state, not toggle latency,
controller ports beyond port 0, switch bounce or device measurement.
