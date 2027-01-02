# CA12f — original Intellivision controller witness

**Host, January 2 2027.** Reuses the CA12b source-local CP1610 word emitter
and public Libretro video adapter, with an opt-in ordinary two-player
input schedule. The original cartridge includes no commercial content,
firmware, games, saved progress or assets. The pin is the same freely
licensed native ivemu 0.1.2 with its own generated EXEC/GROM replacement
as CA12b (not the birdOS core).

The program configures both AY-3-8914 ports as inputs and reads each in
a recurring VBlank routine. Each active-low bit controls a solid GRAM
marker on a dedicated row for its controller; a separate immutable row
establishes all eight color classes. The oracle computes expected port
bytes from documented/pinned controller encodings, then constructs the
logical raster independently of the emitted instructions. The comparison
covers both active and inactive cells and every unchanged background
pixel, using one bijection of color indices to RGB for all frames.

Fifteen checkpoints: initial neutral, P1 top action pressed and held,
P1 left action with P2 right action, P1 release while P2 holds, release,
paired keypad keys, Clear/Enter, cardinal disc changes, P1 east with top
action and with action released, then neutral. Checkpoints occur after
eight ordinary frame calls, not a measurement of instant input response.
Both controller ports are selected explicitly through the public Libretro
API; this is needed for ivemu's second port to be polled.

## Reference and reproducibility

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca12-intv-input.py --fixture-only
python3 -B kernel/rocknix/tests/test-conformance-ca12-intv-input.py --core /path/to/ivemu_libretro.so --core-sha256 af2a2c8396986e0d0acf8ec2bb377d08587d486daaab6a87802226f49bdf926e
```

Follow the exact archive pin and extraction instructions in
[CA12b](../ca12-intv-video/README.md). Without an explicit authorized core,
the fixture checks complete and native replay exits 77. No generated
cartridge, downloaded emulator or firmware is retained.

Source references:

- [Public hardware controller port map](https://wiki.intellivision.us/index.php/Hand_Controller)
  for separate active-low 8-bit parallel inputs.
- [ivemu 0.1.2 input definitions](https://github.com/emuforge/ivemu/blob/0.1.2/crates/ivemu-core/src/input.rs)
  and [0.1.2 front-end mapping](https://github.com/emuforge/ivemu/blob/0.1.2/apps/ivemu/src/lib.rs).
  The initial oracle used the maker's [controller prose table](https://emuforge.org/emulators/ivemu/docs/hw/input/)
  for exact bytes. It failed a normal action-button comparison. Inspection
  of the pinned 0.1.2 source independently confirmed the prose table's
  bottom-left/right actions and several keypad row/column masks differ
  from that release. The expected bytes now follow the pinned interface,
  not the replay observations. This validates the particular software
  interface, not the physical controller switch matrix where documentation
  conflicts.
- [CA12b](../ca12-intv-video/README.md) lists the CP1610 and STIC primary
  documentation. The new ROM is original source-local machine code only.

## Actual matched native host evidence

- Two separate 8192-byte constructions and mapping files matched exactly.
  ROM SHA256 `88e3500917323b3c004f7b817e0bf69f89c8ae03a75ccf0ccf04917f87f1fcd1`.
- All **457,920 logical placements and 1,831,680 doubled pixel samples**
  matched across both initializations (15 checkpoints × 2 × 159 × 96).
  A single eight-entry palette bijection was preserved throughout.
  Same-state repeated held and released frames were byte-identical.
- Both complete native frame sequences matched. Concatenated frame SHA256
  `99874af1e1298bd759cbb7ede469e0effa2904c69b3c54d97d5d40445836e2e7`.
- The original CA12b static video test passed all 488,448 logical
  placements and 1,953,792 doubled samples again.

Not proof of electrical timing, analog disc sectors, the on-screen keypad
overlay, all twelve keypad keys, physical controller accuracy, birdOS
provider compatibility, or device latency. No saves or actual device used.
