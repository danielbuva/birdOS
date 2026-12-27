# How much translated code the tests visit

The [handheld profile](PROFILE.md) found translated work spread over
thousands of 64-byte regions. A short loop can give a misleading
impression of the benefit of an optimization, particularly one that
increases code size. This test measures coverage and branch counts in
the homebrew, using the [QEMU plugin](profile/footprint.c).

## Method

Build the plugins and make a checked run as in the [README](README.md).
Run once for each binary. The result directory passed to `--control`
must belong to **that same binary**. The reader also checks the ELF,
settings, captures and timings. It reuses the render mode from that
run. This example uses the software renderer to exercise the CPU.

```sh
python3 -B "$lab/footprint.py" --loads loads --binary reference-build/PPSSPPHeadless \
    --plugin footprint.so --control reference-sw --out regions-off
```

Only code in the translated block ranges announced by `--probe` counts.
The fixed dispatcher, math helpers, PPSSPP C++ code, driver and other
threads are outside the ranges or excluded by thread ID. The plugin
counts executions of each straight-line QEMU block. It assumes each
reaches its end without a fault. The [reader](footprint.py) then
splits those hits across 64-byte regions at the actual alignment.
It counts unique instruction addresses once, even when translated
paths overlap. Reusing a code address after invalidation can hide a
change in its contents. Bytes touched exclude untaken paths and unused
space in the code cache.

The **90%** column is the smallest number of 64-byte regions accounting
for 90% of executed instructions in that part of the run. The handheld
uses samples of processor time. Its percentages cannot be computed from
these instruction counts. Neither metric measures instruction cache
misses. The last column gives the signed difference in block instructions
from a separate count of the same binary. In particular, the ARM64
emitter can produce different instruction sequences at different host
addresses.

The plugin also counts four forms of instruction in the generated blocks.
These are immediate unconditional branches (B), tests of the sign bit of
the downcount (TBZ W25, #31), indirect branches (BR), and 32-bit register
moves (MOV W). These counts include every use of each form. They do not
identify a particular source line. The smoke test executes one of each
across a 64-byte boundary on every picture and once more outside each
window. It requires the exact counts, bytes and coverage in both periods.

## Coverage of the software-rendered controls

Each pair gives **picture 1 / pictures 2–16 together**. Instructions
are sums. Bytes and regions are distinct over the whole indicated
period. The final pair compares this trace with the block totals from
`count.so`. This comparison excludes fixed helpers such as the shared
dot product routine.

| Load | Instructions | Bytes touched | Regions | Regions for 90% | Repeat difference |
|---|---:|---:|---:|---:|---:|
| integer | 1,147,069 / 18,319,916 | 8,164 / 8,004 | 193 / 193 | 3 / 3 | 0 / 0 |
| vector | 271,374 / 4,285,999 | 9,880 / 9,680 | 227 / 228 | 11 / 11 | 0 / 0 |
| skin | 208,412 / 3,006,873 | 20,996 / 17,904 | 489 / 435 | 74 / 70 | 0 / 0 |
| draws | 318,221 / 5,063,047 | 7,744 / 7,596 | 183 / 185 | 47 / 47 | 0 / 0 |
| textures | 166,243 / 2,493,570 | 9,580 / 9,476 | 223 / 224 | 42 / 42 | 0 / 0 |
| sas | 6,326 / 94,710 | 7,852 / 7,692 | 191 / 189 | 113 / 112 | 0 / 0 |
| calls | 238,708 / 3,584,236 | 57,728 / 57,664 | 1,321 / 1,322 | 871 / 871 | 0 / 0 |
| geometry | 68,321 / 1,024,095 | 12,780 / 12,484 | 300 / 300 | 67 / 67 | 0 / 0 |
| vag | 6,337 / 94,605 | 7,836 / 7,692 | 190 / 191 | 113 / 113 | 0 / 0 |
| atrac | 59,745 / 895,740 | 8,672 / 8,436 | 208 / 207 | 13 / 13 | 0 / 0 |

The integer and vector loops concentrate 90% of the executed block
instructions in three and eleven regions. The short-function load uses
871. This still gives very limited coverage of the behavior in the
handheld samples. The distribution of each test is a constraint on
interpretation. We do not weight the workloads by these counts.

The matched counts in this table need not repeat on every run. In a
separate run of the **same** skin executable, the two totals were
208,818 / 3,012,648 and the bytes touched were 21,152 / 18,040.
Differences of that scale require comparing individual instruction
forms, generated code size and repetitions before attributing them
to a change.
