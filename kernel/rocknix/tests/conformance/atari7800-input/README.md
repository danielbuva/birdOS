# CA10f — Atari 7800 passive normal controller fields

**Host fixture and independent CPU stand-in only.** Two original 48 KiB
linear cartridge programs with ordinary A78 v3 headers read already-configured
controller inputs and construct two positive logical masks, one per connector.
The original byte encoder, fixture cartridge, and analytical oracle are CC0.
No commercial ROM, BIOS, signature, save/state file or external payload.
The direct CPU replay starts at the reset vector without booting a console.

The original program reads the RIOT SWCHA direction byte (active low,
player 0 in high nibble and player 1 in low nibble) and separately reads
the TIA button inputs. For the single-button fixture it reads INPT4/5
(active low); for the ProLine fixture it uses INPT0..3 (active high).
The stand-in supplies preconfigured matching input port levels; **neither
program writes any I/O register** or enables a controller mode. Only RAM
2200h..2201h is written. Atari's own manual cautions that two-button mode
must not be enabled when a single-button controller is attached; these
diagnostics deliberately avoid changing port configuration and are not
intended to be flashed or run on actual hardware.

Expected masks are explicit: Up=01, Down=02, Left=04, Right=08, right/legacy
button=10, left button=20. The independent connector model builds active-low
direction wire levels and corresponding button levels; it does not derive them
from the expected masks. Normal cases include neutral, four cardinal
directions, four diagonals, individual supported buttons, both ProLine
buttons, and ordinary direction/button combinations. There are 11 single-mode
states and 15 ProLine states. All ordered pairs of those states are tested
(121 and 225). The CPU's exact register read sequence and both final RAM
masks are compared. Opposed directions, mode detection/switching, console
switches, other peripherals, runtime emulation and electrical/timing
behavior are not covered.

## Reproduce

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari7800-input.py --fixture-only
```

No assembler needed for this small original opcode encoder. An optional
CPU stand-in is py65 1.2.0 (BSD), the same pinned wheel as CA10b.
[Official PyPI release metadata](https://pypi.org/pypi/py65/1.2.0/json)
and [upstream source](https://github.com/mnaberez/py65).
Download only in disposable scratch:

```sh
curl --fail --location --output py65-1.2.0-py2.py3-none-any.whl 'https://files.pythonhosted.org/packages/f6/3d/7171f8401bb3cf058d233af314d3e314a348488bd22b2143b3591566a172/py65-1.2.0-py2.py3-none-any.whl'
printf '%s  %s\n' 8e51f149647f2c2b44e5eb54350057771ccaef97f5f3d593fa3737e44c1ce4b7 py65-1.2.0-py2.py3-none-any.whl | sha256sum -c
```

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-atari7800-input.py --py65-wheel /path/to/py65-1.2.0-py2.py3-none-any.whl
```

The test independently verifies the wheel digest before import; no install
is needed. Optional `--out DIR` writes both original A78 images and the
expected CSV to a new directory. Default without CPU witness returns 77.

January 2, 2027: two independent processes each executed 346 original
cartridge starts. The single-button cases matched 484 register reads,
286 RAM writes observed and 242 final masks; ProLine cases matched 1,350
register reads, 690 RAM writes observed and 450 final masks. Across both
modes per process there were 1,834 exact read selections and 692 exact masks.
All four generated A78/CSV files were byte-identical between process runs.
Explicit fixture-only passed; default returned 77. Image SHA256:

- single: `3906ffd6c30d23d06a9aeb68c88f2dd7c3f972ceea1b974ef335bfa2aae05e6c`
- ProLine: `bd734272e967dc8b659cdb64cd0da04276a64f76d514c0adc52b9f3c51ff3fb7`

No actual TIA/RIOT controller hardware, physical console, exact birdOS
core, full emulator/BIOS or hardware timing was tested.

## Technical references

- Atari's [7800 Software Guide, section 5.1.2.3 (Joystick Controllers)](https://7800.8bitdev.org/index.php/7800_Software_Guide):
  SWCHA direction layout, INPT4/5 legacy polarity and INPT0..3 ProLine polarity;
  original manual explicitly cautions against incompatible electrical mode.
- [A78 header specification](https://7800.8bitdev.org/index.php/A78_Header_Specification):
  ordinary 48 KiB image, v3 metadata.
