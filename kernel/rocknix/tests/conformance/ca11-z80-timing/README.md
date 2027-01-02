# CA11 — ColecoVision and MSX Z80 cycle accounting

**Host native CPU timing witness, not full console timing.** Two independently
generated original cartridges (32 KiB ColecoVision and 16 KiB MSX) emit a
sequence of ordinary PSG volume commands separated by Z80 DJNZ delay loops.
The native CPU executes real instructions; each step's reported elapsed
T-states accumulates into the instruction-start timestamp at every port-write
callback. No sound-chip output, bus strobe phase or wall-clock performance
is measured. There is no commercial ROM, BIOS, save/state file or hardware.
The fixture, original payload bytes and known-answer tables are CC0.

The eight loop counts are 1, 2, 17, 64, 128, 255, 17 and 1. Zilog's instruction
tables give OUT (n),A as 11T; LD B,n and LD A,n each as 7T; DJNZ as 13T
when taken and 8T when not taken. The independent expected interval from
one OUT instruction's start to the next is therefore
11 + 7 + (N-1)*13 + 8 + 7 = 20 + 13*N. The oracle records the literal
intervals 33, 46, 241, 852, 1684, 3335, 241, 33, and exact total cycles through
HALT; it neither imports the ROM generator nor implements a CPU emulator.
Every observed timestamp, destination port and value must match.

These are zero-WAIT Z80 counts. At a nominal 3.579545 MHz clock, 33 and
3,335 T-states correspond arithmetically to roughly 9.2 and 931.7 us.
This is not a measurement of either console. The MSX documentation
specifies an additional M1 wait state, and no system-specific wait states,
interrupts, DMA, clock tolerances or other contention are introduced in
the CPU stand-in. The exact real-console timing remains unverified.
No hardware clock rate is inferred from cloud elapsed time.

## Reproduce

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-z80-timing.py --fixture-only
```

Default execution without a selected CPU witness returns 77. Optional
`--out DIR` produces both ROMs and independent expected cycle CSVs in a
new directory for later matched full-core tracing.

Download the same GPL-2.0-or-later Debian Z80Ex library used by the video
and controller witnesses in disposable scratch; source and license
[Debian package links](https://packages.debian.org/trixie/libz80ex1) and
[official checksum listing](https://packages.debian.org/trixie/amd64/libz80ex1/download):

```sh
curl --fail --location --output z80ex.deb 'https://deb.debian.org/debian/pool/main/z/z80ex/libz80ex1_1.1.21-2+b2_amd64.deb'
printf '%s  %s\n' fc702910ff1190419290416213164f8e8e9f2d68856e368aa93a72991ada4829 z80ex.deb | sha256sum -c
dpkg-deb -x z80ex.deb z80ex
```

Set LIB to the absolute extracted
`usr/lib/x86_64-linux-gnu/libz80ex.so.1.1.21` path. From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca11-z80-timing.py --z80ex "$LIB" --z80ex-sha256 788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4
```

January 2, 2027: two independent processes each ran MSX (515 instructions,
6,509 T-states, 10 timed port writes) and ColecoVision (513 instructions,
6,491 T-states, nine timed port writes). All 16 write intervals per run
matched, all four output files matched across both runs, fixture-only
passed, no-CPU run correctly returned 77. Original ROM hashes:

- MSX: `86ae1ca7beba06d216e39eb0afc474c026135c88b423b3d2881e225a593117a4`
- ColecoVision: `c7e8c4a3fd8abe0f8b3100d73e4f882657c4cd80d211be0f14c83b3c321e61a4`

## Technical references

- [Zilog Z80 CPU User Manual UM0080](https://www.zilog.com/docs/z80/um0080.pdf),
  instruction timing tables including DJNZ, and basic CPU timing.
- [MSX Red Book, CPU timing section](https://download.file-hunter.com/Books/EN/The%20MSX%20Red%20Book/The%20MSX%20Red%20Book%20-%20Converted%20from%20TEXT.pdf#page=93),
  nominal MSX clock and M1 wait-state caveat.
- [Coleco ADAM Technical Reference Manual, clock generation](https://www.colecovisionadam.com/Coleco/adam/Documents/Manual/Coleco_ADAM_Technical_Reference_Manual.pdf#page=35),
  nominal 3.58 MHz system clock family.
