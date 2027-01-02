# CA11e — MSX ordinary joystick input

**Host fixture and native CPU stand-in only.** An original 16 KiB MSX
cartridge with a conventional AB header and entry at 4040h performs normal
PSG joystick reads of both connectors, including repeated reads and changes
of selection. The diagnostic disables interrupts, configures PSG port A as
input and B as output, releases the trigger output lines, then selects and
reads R14 via A0h/A1h/A2h. It inverts and masks the six active-low input bits
and writes the six logical masks to disposable RAM at C100h..C105h before
HALT. The source uses no BIOS bytes, commercial assets, save files or
system-specific boot code. The cartridge and analytical masks are original,
CC0.

Four directions, four diagonals, both trigger buttons independently and
together, mixed direction/trigger and neutral are the 14 ordinary states.
All ordered pairs of the two controllers are tested (196 pairs). The oracle
specifies explicit positive logical masks; expected values are not obtained
from the opcode emitter or synthetic connector-line receiver. Opposing
directions, keyboard, other controller types, electrical and elapsed-time
behavior are outside this fixture.

## Reproduce

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-input.py --fixture-only
```

The optional native Z80Ex CPU processes the actual original ROM bytes
via read/write callbacks. The limited adapter supplies synthetic connector
line levels in response to the PSG selection/data ports; it does not run
an MSX machine or a real PSG. Both the observed connector selection sequence
and the actual CPU-written RAM addresses/bytes must match the oracle.
The default without an execution witness returns 77. An optional new
`--out DIR` writes the ROM and the CSV of explicit expected RAM masks
for a future independently captured full-core comparison. No BIOS is provided.

The same verified GPL-2.0-or-later Debian Z80Ex 1.1.21-2+b2 package used by
the CA11 video witness is available from
[Debian's source and license links](https://packages.debian.org/trixie/libz80ex1)
and [official checksum listing](https://packages.debian.org/trixie/amd64/libz80ex1/download).
Download and verify in disposable scratch, not the repository:

```sh
curl --fail --location --output z80ex.deb 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
printf '%s  %s\n' fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829 z80ex.deb | sha256sum -c
dpkg-deb -x z80ex.deb z80ex
```

From the repository root, use the absolute LIB path to the extracted
`usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21`:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-msx-input.py --z80ex "$LIB" --z80ex-sha256 788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4
```

January 2, 2027: two separate process runs each completed 196 actual Z80
initializations, 1,176 input port selections and 1,176 RAM-byte comparisons.
Both generated ROM/CSV files were byte-identical between runs; the ROM hash
was `73950f114943434dc4c3631599a18d0686823481e4092a03b573d5fdcf3eb2f7`.
Explicit fixture-only passed; no-witness returned 77. No pinned birdOS MSX
core or BIOS replay, full controller routing or physical-device claim.

## Public technical references

- [MSX Technical Data Book, chapter 1.7.12 PSG bit assignments](https://hansotten.file-hunter.com/uploads/files/msxtech.pdf#page=47):
  port A selection, connector pin assignments.
- [Spectravideo SVI-728 MSX Service and Technical Manual, vol. 1, section 3.4](https://markfixesstuff.com/wp-content/uploads/2026/11/Spectravideo-SVI-728-MSX-Service-and-Technical-Manual-Vol-1.pdf#page=62):
  independent controller connector and PSG assignments.
- [Zilog Z80 CPU user manual UM0080](https://www.zilog.com/docs/z80/um0080.pdf):
  CPU instruction and port I/O semantics.
