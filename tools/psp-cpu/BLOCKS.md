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

## Branch changes across the ten loads

These are signed differences from the table above. [`--link`](patches/link.patch)
and [`--indirect`](patches/indirect.patch) ran separately. Each pair is
**picture 1 / pictures 2–16**. B and TBZ changes are for `--link`.
For `--indirect`, the change in block instructions exactly equaled
the change in MOV W in every row. There was no change in the number
of indirect BR instructions. Both runs reproduced their own `count.so`
block totals in all ten cases.

| Load | Link instructions | Link bytes | B | TBZ | Indirect instructions | Indirect bytes |
|---|---:|---:|---:|---:|---:|---:|
| integer | -33,575 / -536,791 | -116 / -164 | -33,579 / -536,839 | +4 / +48 | -41 / -615 | -40 / -40 |
| vector | -3,883 / -60,723 | -136 / -180 | -3,883 / -60,725 | +0 / +2 | -41 / -615 | -40 / -40 |
| skin | -6,077 / -88,287 | -316 / -352 | -6,077 / -88,288 | 0 / +1 | -406 / -5,775 | -156 / -136 |
| draws | -6,861 / -109,401 | -108 / -140 | -6,863 / -109,417 | +2 / +16 | -2,057 / -32,903 | -40 / -40 |
| textures | -3,794 / -57,329 | -124 / -192 | -3,794 / -57,329 | 0 / 0 | -784 / -11,760 | -68 / -68 |
| sas | -116 / -2,099 | -120 / -172 | -116 / -2,099 | 0 / 0 | -41 / -615 | -40 / -40 |
| calls | -3,304 / -49,935 | -104 / -140 | -3,304 / -49,942 | 0 / +7 | -4,137 / -62,055 | -1,072 / -1,072 |
| geometry | -2,033 / -31,244 | -216 / -284 | -2,033 / -31,244 | 0 / 0 | -182 / -2,730 | -80 / -80 |
| vag | -116 / -2,099 | -120 / -172 | -116 / -2,099 | 0 / 0 | -41 / -615 | -40 / -40 |
| atrac | -1,312 / -20,084 | -128 / -184 | -1,312 / -20,084 | 0 / 0 | -41 / -615 | -40 / -40 |

In `--link` the extra downcount tests are the cost of taking the slow
path. The reductions in unconditional branches dominate here. None of
these columns counts the work of the compiler or of the fixed dispatcher.
See [the paired comparisons](EXPERIMENTS.md#arm64-branches) for compiler
cost, memory instructions and the larger number of code regions touched
on calls. Measure both prediction and instruction-cache behavior on the
device.

## More call targets

Keep the main ten inputs unchanged. Two alternate builds of `calls.elf`
retain the 2,048 thread queries per picture but visit 1,024 different
targets twice each. The build checks the function count with `psp-nm`.
`--recompile` also calls `sceKernelIcacheInvalidateRange` on 4 KiB of
guest code starting at target 511 before the calls on picture 9.
No guest instructions are rewritten. Compare each variant to **its own**
control. The runner checks the ELF digest.

Use a fresh output directory for each variant. In this example `off-build`
and `link-build` are the corresponding `--probe --egl --work` builds.
Repeat with `--indirect` in a separate build and fresh output directories.

```bash
for variant in wide recompile; do
    "$lab/loads/build.sh" "$variant" "--$variant"
    for name in off link; do
        binary="$name-build/PPSSPPHeadless"
        out="$variant-$name"
        options=()
        if [[ $name != off ]]; then options=(--control "$variant-off"); fi
        python3 -B "$lab/run.py" --graphics software --binary "$binary" --plugin count.so \
            --loads "$variant" --only calls --out "$out" "${options[@]}"
        python3 -B "$lab/footprint.py" --binary "$binary" --plugin footprint.so \
            --loads "$variant" --only calls --control "$out" --out "$out-regions"
    done
    python3 -B "$lab/report.py" "$variant-off" "$variant-link" --only calls --threads
    if [[ $variant == recompile ]]; then
        for result in "$variant-off" "$variant-link"; do
            awk -F, '$1 == 9 && $4 == 1 && $5 == "compile" { n += $9 }
                     END { print n, "compiles on picture 9"; exit (n < 32) }' "$result/calls.csv"
        done
    fi
done
```

Both variants and all ten original ELFs rebuilt byte for byte with the
pinned toolchain. In the wider run without invalidation, the control
made 2,098 compiler calls on picture 1, three on picture 2 and none
afterwards. The 90% region counts were 3,398 and 3,393 respectively
for picture 1 and pictures 2–16. Those are counts of regions covering
executed instructions. The handheld profile samples time. Similar
region counts cannot establish similar cache behavior or timing.

An initial invalidation starting at target zero missed most of the
table. The compiler put that function last in memory. The 4 KiB
range covered one entry and caused just five compiler calls. Starting
at target 511 covered 51 entries and caused 105 compiler calls on
picture 9 in the control. The linked-layout check now rejects the
original case. The commands above check for recompilation as well.
