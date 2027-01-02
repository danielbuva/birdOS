# CA11f — ColecoVision ordinary controller input

**Host fixture and native CPU stand-in only.** Original 32 KiB linear
cartridge with a direct-entry 55h/AAh header, entry 8040h, and conventional
RAM pointers. It selects the joystick/Fire half with C0h and keypad/Arm
half with 80h writes, then reads FC/FF for the two controller connectors.
The original Z80 code complements and masks the useful active-low lines
(D0–D3,D6) and records eight byte results at 7200h..7207h in disposable RAM.
It switches each half twice, reverses read order to detect routing mistakes,
and halts. The results distinguish the raw keypad line code rather than
assuming a keypad key is an independent bit. Original encoder and oracle
are CC0; no commercial cartridge, BIOS, save or state file was used.

26 normal states cover neutral, all eight joystick directions, each fire
button and both together, all twelve keypad keys individually, and mixed
ordinary cases. All ordered two-controller pairs are exercised (676),
without pressing multiple keypad keys, opposing directions or special
peripheral buttons. The actual CPU output is compared to explicit expected
logical masks independently of the synthetic input wiring model. The
original fixture does not claim spinner, analog, keyboard, electrical,
timing or interrupt behavior. It exercises the connector contract, not a
particular emulator frontend's policy for mapping player 2's keypad.

The public Coleco ADAM technical manual's hardware figure and MAME's
independently implemented Coleco driver agree that Up/Right/Down/Left
correspond to D0/D1/D2/D3. The coding-guide redraw and an informal cartridge
info document reverse those four labels; the fixture follows the original
manufacturer figure and matching maintained emulator implementation.
Keypad line codes in the manufacturer's figure match the maintained
driver's single-key active-low codes.

## Reproduce

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-input.py --fixture-only
```

The optional native Z80Ex CPU executes the generated ROM bytes via the
public C API; the minimal stand-in supplies synthetic controller line
levels based on the observed selection and input ports. It does not
emulate a complete console. The fixture checks observed mode writes,
connector reads and exact CPU-written RAM addresses and data. Without a
selected CPU witness the default returns 77. Optional `--out DIR` writes
the original ROM and expected CSV for a future independently captured
full-core comparison (DIR must not exist).

The GPL-2.0-or-later Z80Ex Debian package is the same pinned input as the
CA11 video and MSX input witnesses:
[Debian's source and license links](https://packages.debian.org/trixie/libz80ex1)
and [official checksum listing](https://packages.debian.org/trixie/amd64/libz80ex1/download).
In disposable scratch:

```sh
curl --fail --location --output z80ex.deb 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
printf '%s  %s\n' fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829 z80ex.deb | sha256sum -c
dpkg-deb -x z80ex.deb z80ex
```

From the repository root, LIB is the absolute extracted
`usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21` path:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-coleco-input.py --z80ex "$LIB" --z80ex-sha256 788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4
```

January 2, 2027: two independent process runs each completed 676 original
CPU executions, 2,704 mode changes, 5,408 port selections and 5,408 actual
RAM bytes compared. Both generated ROM/CSV files matched byte-for-byte.
ROM SHA256: `c35db4b5d61039d6f27c250f9aec9d641a4a6252c52e56f5824b609d36b122c0`.
Fixture-only passed and default returned 77. Actual birdOS emulator/BIOS
startup and full controller routing are not verified; no hardware claims.

## Technical references

- [Coleco ADAM Technical Reference Manual, chapter 2, figure 2-5, PDF p.47](https://www.colecovisionadam.com/Coleco/adam/Documents/Manual/Coleco_ADAM_Technical_Reference_Manual.pdf#page=47):
  manufacturer's controller line matrix.
- [MAME Coleco implementation](https://github.com/mamedev/mame/blob/master/src/mame/coleco/coleco.cpp):
  controller mode I/O ranges, player port selection, D0–D3 direction and
  single-key code corroboration. Reference only; no MAME implementation
  or BIOS listing incorporated.
- [Zilog Z80 CPU user manual UM0080](https://www.zilog.com/docs/z80/um0080.pdf):
  instruction and port I/O semantics.
