# BF1: long-running 32-bit arithmetic witness

**Guest/host-observable, original diagnostic; no handheld.** This program
requires a 32-bit pointer, long, and unsigned int at compile time. It uses an
ordinary unsigned recurrence

`x[n+1] = (1664525*x[n] + 1013904223) mod 2^32`, with `x[0] = 0x12345678`.

It performs every update of the slow loop and checks each checkpoint against
an independently calculated affine-map jump in the program. The external
Python reader uses the geometric sum (integer modular exponentiation) for
its own expected value. It checks every text record and pixel separately.
The two implementations do not share the arithmetic algorithm or render code.

At each checkpoint the executable prints position and checksum in hexadecimal
to stderr. It draws the same values as two rows of eight hexadecimal glyphs
and a moving progress pixel in a 32x14 grayscale PGM image on stdout. The
whole concatenated PGM sequence can be independently read. It does not
require a display, save directory, audio device, game asset, firmware, network
or C library. The two small platform write/exit implementations use ordinary
Linux userspace calls and do not access devices.

## Reproduce

From the repository root, with clang, ld.lld and qemu-arm installed:

```sh
python3 -B kernel/rocknix/tests/test-conformance-long-32bit.py --target arm32
python3 -B kernel/rocknix/tests/test-conformance-long-32bit.py --target arm32 --steps 2048 --updates 262144
```

The default is 32 checkpoints of 65,536 updates; the larger option performs
536,870,912 updates. Work is finite and bounded, including the timeout. The
program is compiled into a temporary directory and removed afterwards. For
alternate reviewed installations set `BIRD_LONG32_CLANG`,
`BIRD_LONG32_LLD`, `BIRD_LONG32_QEMU` to the appropriate executable paths.
The default auto route prefers ARM32 QEMU if available; otherwise the
`--target i386` fallback uses gcc -m32 on an x86 Linux host, optionally
`BIRD_LONG32_GCC` and `BIRD_LONG32_QEMU_I386`. Unavailable execution catches
an explicit facility skip (77); compile, run, result or timeout failure is
not a successful test. No extra inputs are fetched.

For a standalone run, from any disposable workspace with the same reviewed
compiler and QEMU, pass the original `test.c` path to:

```sh
clang --target=armv7-linux-gnueabi -march=armv7-a -marm -mfloat-abi=soft \
  -fuse-ld=lld -std=gnu11 -O2 -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-pie -nostdlib -static -Wl,-e,_start \
  -DCHECKPOINTS=2048 -DUPDATES=262144 /path/to/test.c -o long32
qemu-arm ./long32 > frames.pgm
```

This prints real-time progress while writing only the newly generated frame
stream. The external conformance entrypoint additionally verifies that stream.

## Observed evidence

- Actual ARM32 Linux userspace under QEMU 10.0.13 with clang/LLD 19.1.7:
  32 checkpoints, 2,097,152 arithmetic updates, 14,336 pixels, final
  checksum `a2d45678`. Stream SHA256
  `fdf0f90912a2fa98d18a15a4ba7715db071f1820f2da00e5f205eca5c522b9f5`.
- Longer ARM32 execution: 2,048 checkpoints, 536,870,912 arithmetic
  updates, 917,504 pixels, final checksum `b2345678`. Stream SHA256
  `250721d2cd9b48415486fde20b1c7939d74d747d893bca4646ce686d81486e96`.
- An actual i386 binary under qemu-i386 independently reproduced the default
  ARM32 results byte for byte. Native i386 execution was unavailable on this
  host; without its runner the fallback returned 77.

This verifies a finite 32-bit arithmetic and output path, not ARM32 game
compatibility, instruction or CPU timing, correctness of a particular
handheld kernel/loader, hardware display output or storage durability.
Hardware presentation, sustained device behavior, and application integration
require separate real-device trials.

Public interface references: [Arm AAPCS32](https://github.com/ARM-software/abi-aa/blob/main/aapcs32/aapcs32.rst),
[Linux system-call ABI](https://man7.org/linux/man-pages/man2/syscall.2.html),
[ARM Linux call table](https://github.com/torvalds/linux/blob/master/arch/arm/tools/syscall.tbl),
[i386 Linux call table](https://github.com/torvalds/linux/blob/master/arch/x86/entry/syscalls/syscall_32.tbl),
[QEMU Linux userspace](https://www.qemu.org/docs/master/user/main.html),
[Netpbm PGM format](https://netpbm.sourceforge.net/doc/pgm.html).
