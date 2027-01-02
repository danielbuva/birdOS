# BF1 — extended ordinary memory witness

**Host / optional explicitly configured guest runner.** This original,
self-checking program keeps two independent arrays allocated for a
complete run, updating a retained source array in rotating block order,
copying each block and checking every 32-bit source and destination word
in each iteration. The default reserves 16 MiB per array (32 MiB total).
The maximum two-array allocation is 64 MiB; no pressure, intentional
fault, device access or real data is involved.

At each fully checked position it prints an ordered decimal step, word
count and checksum and creates a new 42 × 15 grayscale PGM progress
picture in the supplied disposable directory. The lighter top row
shows the eight-digit hexadecimal step; the lower row shows the
eight-digit hexadecimal checksum. Each picture is written completely
before the corresponding flushed terminal line. The pictures are
literal original hexadecimal glyphs, not a claim about physical
display timing or GPU rendering.

For word index i, the expected value after step s is

    (0x31415926 + i * 0x9e3779b1 + s * 0x85ebca77) modulo 2^32.

The independent driver uses the arithmetic-series formula for the sum
of n words modulo 2^32, rather than replaying the memory algorithm.
It checks every step's exact textual fields, expected whole-raster
bytes and frame inventory. The C witness checks the actual words
individually; the checksum alone would not prove all bytes are correct.

The public interfaces and wrapping unsigned arithmetic are described by
[C11 committee draft N1570, sections 6.2.5, 7.22.3, 7.24.2.1](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf)
and [Linux nanosleep(2)](https://man7.org/linux/man-pages/man2/nanosleep.2.html).
The fixture data, frame font and oracles are newly authored.

From repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-long-memory.py
python3 -B kernel/rocknix/tests/test-conformance-long-memory.py --mib 32 --steps 64 --delay-ms 20
```

For an explicitly longer test, choose up to 512 steps and up to 200 ms
of pause per step (cumulative intentional pause at most 102.4 seconds).
The wrapper runs in a temporary directory with a bounded timeout and
requires only the normal compiler. To inspect the live textual output
and images separately, use a new private temporary directory:

```sh
work=$(mktemp -d)
mkdir "$work/frames"
cc -std=c11 -O2 -Wall -Wextra -Werror kernel/rocknix/tests/conformance/long-memory/probe.c -o "$work/probe"
"$work/probe" 16 512 200 "$work/frames"
```

The direct invocation leaves only its own small progress frames and
binary in that temporary directory for inspection; remove those when done.
There is no implicit download or actual shared-card write. For a matched
QEMU user toolchain set `BIRD_LONG_MEMORY_CC` (compiler command) and
`BIRD_LONG_MEMORY_RUNNER` (explicit runner command) to the reviewed
cross-compiler/runner installed by the owner. Missing executable
facilities return 77. Native host code does not establish actual
handheld performance, memory controller behavior, power use,
hardware coherence, physical display results, or persistence after
interruption.
