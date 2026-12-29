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

By default the report shows four instruction forms in generated blocks.
These are immediate unconditional branches (B), tests of the sign bit of
the downcount (TBZ W25, #31), indirect branches (BR), and 32-bit register
moves (MOV W). These counts include every use of each form. They do not
identify a particular source line. The smoke test executes one of each
across a 64-byte boundary on every picture and once more outside each
window. It requires the exact counts, bytes and coverage in both periods.

### Fixed code and helpers

Add `--fixed` to the [footprint command](#method), using a fresh output
directory. The plugin then follows the fixed region before the first
translated block in each JIT. It includes the dispatcher, register and
math helpers. The reader compares the total with the sum of the
`fixed`, `dot` and `multi` parts of the separate instruction trace.
It rejects a block trace supplied as a fixed trace and vice versa.
Combine `--fixed` with `--arguments` to see the call counts.

Before this mode the footprint pass excluded all fixed code. The new
pass matched that independent sum in both intervals on each of the
ten `--pcm` controls and four call layouts. The smoke test visited
three two-instruction helpers and one adjacent two-instruction block
in each of two regions. It counted exactly the 12 helper instructions.
The default block pass still matched 241,574 and 3,638,748 instructions
on `wide`.

| Input | Pictures | Fixed without dot | Dot helpers | B | BR | BL or BLR | Fixed bytes touched |
|---|---|---:|---:|---:|---:|---:|---:|
| wide | 1 | 137,945 | 0 | 6,287 | 3,156 | 6,417 | 336 |
| wide | 2–16 | 1,106,809 | 0 | 31,364 | 31,360 | 1,864 | 352 |
| late | 1 | 200,386 | 0 | 10,382 | 4,180 | 12,558 | 352 |
| late | 2–16 | 1,481,879 | 0 | 55,958 | 37,516 | 38,746 | 352 |
| vector | 1 | 208,634 | 589,824 | 147 | 87 | 266 | 624 |
| vector | 2–16 | 3,289,881 | 9,437,184 | 671 | 667 | 1,719 | 624 |

The branch and byte columns cover the whole fixed region including
dot products. B counts unconditional direct branches, BR counts
indirect branches. Each instruction form can occur at multiple sites.

### Arguments at calls

Add `--arguments` to the same command with a fresh output directory.
It shows moves from X27, 64-bit MOVZ/MOVK/MOVN instructions, ADR/ADRP
and calls (BL/BLR). The first three groups count only writes to X0, X1
and X3, the argument slots that can receive a pointer to MIPSState in
the code under study. These slots have other uses too. BL/BLR includes
calls to fixed helpers. There is no attempt to guess a callee from an
address. The 40-byte smoke test exercises all eight groups. It expects
ten instructions per visit, including two wide moves and one each of
MOV from X27, ADR and BL. A second visit outside each picture adds zero.

Control on the software renderer, picture 1 / sum on 2–16. The 256
and 1,024 target programs make the same number of queries.

| Load | MOV from X27 | Wide | ADR/P | BL/BLR | Difference in total block instructions on repeat |
|---|---:|---:|---:|---:|---:|
| Calls | 0 / 0 | 3,574 / 53,610 | 5,608 / 84,098 | 10,551 / 158,232 | 0 / 0 |
| 1,024 targets | 0 / 0 | 3,574 / 53,610 | 5,608 / 84,098 | 10,551 / 158,232 | 0 / 0 |
| 1,024 with invalidation | 0 / 0 | 3,574 / 53,610 | 5,608 / 84,100 | 10,551 / 158,235 | +4,137 / +62,051 |
| Vector | 0 / 0 | 3,577 / 53,655 | 15,853 / 252,107 | 55,616 / 885,404 | 0 / 0 |

The invalidation repeat executed more instructions with the same binary.
Host address placement can affect how many instructions load a pointer.
Retain the repeat difference when evaluating a change.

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

### Wider run without invalidation

These two comparisons used the software renderer and `--work`.
**Compiler** and **generated** are separate emulation-thread instruction
totals. **Generated memory** counts memory instructions within the latter.
The last column is mean / slowest CPU ms on the emulation thread from
three separate host runs without counters. This timing includes other
work and can vary with the assignment of software rendering to threads.
The two independent counters agreed on all generated totals. Both changes
matched the control's captures on every swap of each load.

| Build | Pictures | Compiles | Compiler | Generated | Generated memory | Regions at 90% | Host CPU ms |
|---|---|---:|---:|---:|---:|---:|---:|
| off | 1 | 2,098 | 47,985,833 | 241,574 | 43,656 | 3,398 | 1671.08 / 1998.70 (#1) |
| off | 2–16 | 3 | 76,465 | 3,638,748 | 654,811 | 3,393 | 20.24 / 54.56 (#13) |
| link | 1 | 2,098 | 48,012,562 | 238,620 | 43,656 | 3,414 | 1333.35 / 1635.15 (#1) |
| link | 2–16 | 3 | 76,536 | 3,594,051 | 654,811 | 3,409 | 16.30 / 32.58 (#2) |
| indirect | 1 | 2,098 | 47,921,182 | 237,437 | 43,656 | 3,364 | 1505.36 / 1654.77 (#1) |
| indirect | 2–16 | 3 | 76,405 | 3,576,693 | 654,811 | 3,359 | 20.20 / 89.28 (#7) |
| all | 1 | 2,098 | 47,949,272 | 234,481 | 43,656 | 3,372 | 2019.88 / 2248.22 (#1) |
| all | 2–16 | 3 | 76,476 | 3,531,966 | 654,811 | 3,366 | 30.91 / 118.78 (#2) |

The nearby exit saved 44,697 generated instructions across the later
pictures. On picture 1 it saved 2,954 but spent 26,729 more compiling.
Despite executing fewer distinct code bytes, the later run touched
4,813 regions instead of 4,808. The indirect exit removed 62,055
register moves after startup and touched 4,742 regions.

### Wider run with invalidation

| Build | Pictures | Compiles | Compiler | Generated | Generated memory | Regions at 90% | Host CPU ms |
|---|---|---:|---:|---:|---:|---:|---:|
| off | 1 | 2,097 | 47,978,231 | 243,657 | 45,717 | 3,395 | 1534.86 / 1834.82 (#1) |
| off | 2–16 | 108 | 2,419,236 | 3,669,981 | 685,742 | 3,439 | 33.44 / 264.07 (#9) |
| link | 1 | 2,097 | 48,005,705 | 240,703 | 45,717 | 3,408 | 1511.86 / 2107.33 (#1) |
| link | 2–16 | 108 | 2,420,213 | 3,625,284 | 685,742 | 3,450 | 37.69 / 332.90 (#9) |
| indirect | 1 | 2,097 | 47,916,024 | 239,520 | 45,717 | 3,351 | 2065.14 / 2735.73 (#1) |
| indirect | 2–16 | 108 | 2,415,966 | 3,607,926 | 685,742 | 3,391 | 40.80 / 289.44 (#9) |
| all | 1 | 2,097 | 47,943,805 | 236,564 | 45,717 | 3,360 | 1741.51 / 1819.00 (#1) |
| all | 2–16 | 108 | 2,417,103 | 3,563,199 | 685,742 | 3,409 | 35.11 / 281.24 (#9) |

Of the 108 later compilations, three occurred on picture 2 and
**105 on picture 9**. Picture 9 was the slowest after startup in every
build. Both changes saved generated instructions there. Both also had
a worse maximum host sample. These runs establish the work at the
invalidation, with no reliable device timing inference.

| Picture 9 | Compiler | Generated | Host CPU ms mean / slowest |
|---|---:|---:|---:|
| off | 2,329,615 | 244,642 | 227.86 / 264.07 |
| link | 2,330,537 | 241,662 | 260.76 / 332.90 |
| indirect | 2,326,455 | 240,505 | 267.03 / 289.44 |
| all | 2,327,547 | 237,523 | 225.40 / 281.24 |

The **all** rows enable all twelve changes, including both exits.
Both variants saved 106,782 generated instructions after startup.
The isolated savings sum to 106,752. Changing block sizes can also
change which exits are in range. Both counters agreed to the last
instruction on each variant. Picture 9 with invalidation still had
a worse maximum CPU sample than the control, even though its mean
was slightly lower.

Run `report.py --digest --only calls` with the result folders before
the options. The four checked builds gave the same 16-picture digest
within each variant.

| Input | SHA-256 of captures and settings |
|---|---|
| `--wide` | `d85f7f902e6b8d4f2d456445f8d1b519ac8c7a7c1da2b3b6e2df941185e85a55` |
| `--recompile` | `e44acfcd24cfdd1e97016f2e9c2a7b960b8984fb89383b1ac4d42c4ed57f3498` |

## Calls from translated blocks into PPSSPP

These tests include **fixed code**. A BL may run a register save,
a reload or part of the dispatcher outside the generated block.
Add block and fixed instructions once, keep the compiler separate.
Other C++ work, including the actual system service, is outside that
sum. CPU times cover the entire emulation thread. Shared-host load
varies considerably. Use the instruction counts to check the changes
and measure speed on the handheld.

Build the control with `--probe --work --bytes --egl --layout --vertices`,
then a second copy adding only the named switch. Run `run.py` on the
software renderer with three timing passes, then `footprint.py
--arguments` on each binary. Only `calls` changes between the 256,
1,024 and recompile runs. Recompilation on picture 9 exercises stale
links. Counts on 2–16 are sums. Each comparison checks all ten
capture fields on every picture.

### Pass the existing context pointer

[`--context`](patches/context.patch) uses a register move to pass
`MIPSState *` to system services, replacements, interpreter fallbacks
and error helpers. The dispatcher already puts that instance's pointer
in X27 before entering translated code. X27 is reserved by the backend
and callee-saved under AAPCS64. The argument registers, dispatch
decisions and save/restore sequence stay the same. This is local to
the active CPU context, including a separate Media Engine dispatcher.

| Input and build | Pictures | Blocks | Fixed | Blocks + fixed | Their memory ops | Compiler | Host emu CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|
| 256 off | 1 | 238,708 | 91,097 | 329,805 | 88,275 | 12,405,625 | 189.08 / 197.17 (#1) |
| 256 off | 2–16 | 3,584,236 | 1,106,915 | 4,691,151 | 1,281,012 | 76,387 | 4.27 / 12.08 (#13) |
| 256 context | 1 | 235,191 | 91,097 | 326,288 | 88,275 | 12,404,518 | 120.40 / 169.70 (#1) |
| 256 context | 2–16 | 3,531,492 | 1,106,915 | 4,638,407 | 1,281,012 | 76,397 | 2.38 / 9.05 (#2) |
| 1,024 off | 1 | 241,574 | 137,945 | 379,519 | 95,967 | 47,983,782 | 630.72 / 731.37 (#1) |
| 1,024 off | 2–16 | 3,638,748 | 1,106,809 | 4,745,557 | 1,281,166 | 76,465 | 5.77 / 13.05 (#2) |
| 1,024 context | 1 | 238,057 | 137,945 | 376,002 | 95,967 | 47,983,885 | 392.92 / 561.39 (#1) |
| 1,024 context | 2–16 | 3,586,004 | 1,106,809 | 4,692,813 | 1,281,166 | 76,445 | 3.55 / 13.01 (#2) |
| recompile off | 1 | 243,657 | 137,909 | 381,566 | 98,021 | 47,979,714 | 676.25 / 719.70 (#1) |
| recompile off | 2–16 | 3,669,981 | 1,110,141 | 4,780,122 | 1,312,685 | 2,419,126 | 11.47 / 101.68 (#9) |
| recompile context | 1 | 240,140 | 137,909 | 378,049 | 98,021 | 47,977,587 | 554.50 / 576.07 (#1) |
| recompile context | 2–16 | 3,617,236 | 1,110,141 | 4,727,377 | 1,312,685 | 2,418,939 | 10.97 / 92.76 (#9) |
| vector off | 1 | 271,374 | 208,634 | 480,008 | 196,738 | 1,823,367 | 49.29 / 65.82 (#1) |
| vector off | 2–16 | 4,285,999 | 3,289,881 | 7,575,880 | 3,116,433 | 203,193 | 7.84 / 15.50 (#12) |
| vector context | 1 | 255,566 | 208,634 | 464,200 | 196,738 | 1,818,814 | 51.78 / 60.64 (#1) |
| vector context | 2–16 | 4,034,555 | 3,289,881 | 7,324,436 | 3,116,433 | 202,374 | 7.98 / 18.95 (#2) |

On both target counts, 3,517 / 52,744 argument moves from X27
replaced that many ADR/P instructions **and** their address arithmetic.
Calls stayed at 10,551 / 158,232. The wider run executed 84 fewer
distinct bytes on 2–16, yet the regions covering 90% grew from
3,399 to 3,411. Recompilation on picture 9 took 321,727 → 318,210
block plus fixed instructions. The second count of the 256, 1,024,
recompile and vector runs agreed exactly in each build.

The vector loop lost 251,444 instructions on 2–16 and its worst host
CPU sample **increased** from 15.50 to 18.95 ms. This loop visits
only 11 regions for 90% of its work. Extrapolating its reduction to
the handheld scenes would overstate the evidence.

### Keep syscall register transfers in the calling block

[`--sysregs`](patches/sysregs.patch) is independent of `--context`.
At an IR syscall, emit the same downcount and static register transfers
in the same order at the call site. The C++ service, arguments, register
flush, profiler markers and final core-state check are untouched.
Raise the size estimate for the longer block. The out-of-line helpers
are still used at other sites.

| Input and build | Pictures | Blocks | Fixed | Blocks + fixed | Their memory ops | Compiler | Host emu CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|
| 256 off | 1 | 238,708 | 91,097 | 329,805 | 88,275 | 12,405,625 | 189.08 / 197.17 (#1) |
| 256 off | 2–16 | 3,584,236 | 1,106,915 | 4,691,151 | 1,281,012 | 76,387 | 4.27 / 12.08 (#13) |
| 256 sysregs | 1 | 257,527 | 63,914 | 321,441 | 88,275 | 12,399,473 | 122.69 / 145.15 (#1) |
| 256 sysregs | 2–16 | 3,866,422 | 699,313 | 4,565,735 | 1,281,012 | 76,330 | 2.70 / 9.89 (#16) |
| 1,024 off | 1 | 241,574 | 137,945 | 379,519 | 95,967 | 47,983,782 | 630.72 / 731.37 (#1) |
| 1,024 off | 2–16 | 3,638,748 | 1,106,809 | 4,745,557 | 1,281,166 | 76,465 | 5.77 / 13.05 (#2) |
| 1,024 sysregs | 1 | 260,393 | 110,762 | 371,155 | 95,967 | 47,949,998 | 426.03 / 714.29 (#1) |
| 1,024 sysregs | 2–16 | 3,920,934 | 699,207 | 4,620,141 | 1,281,166 | 76,408 | 4.33 / 15.05 (#2) |
| recompile off | 1 | 243,657 | 137,909 | 381,566 | 98,021 | 47,979,714 | 676.25 / 719.70 (#1) |
| recompile off | 2–16 | 3,669,981 | 1,110,141 | 4,780,122 | 1,312,685 | 2,419,126 | 11.47 / 101.68 (#9) |
| recompile sysregs | 1 | 262,476 | 110,726 | 373,202 | 98,021 | 47,943,354 | 479.05 / 508.15 (#1) |
| recompile sysregs | 2–16 | 3,952,176 | 702,526 | 4,654,702 | 1,312,685 | 2,418,279 | 8.59 / 93.34 (#9) |
| vector off | 1 | 271,374 | 208,634 | 480,008 | 196,738 | 1,823,367 | 49.29 / 65.82 (#1) |
| vector off | 2–16 | 4,285,999 | 3,289,881 | 7,575,880 | 3,116,433 | 203,193 | 7.84 / 15.50 (#12) |
| vector sysregs | 1 | 271,779 | 208,049 | 479,828 | 196,738 | 1,824,699 | 52.58 / 67.48 (#1) |
| vector sysregs | 2–16 | 4,291,966 | 3,281,262 | 7,573,228 | 3,116,433 | 203,146 | 9.68 / 26.01 (#2) |

The 1,024-target load calls the two fixed helpers 4,182 / 62,708 fewer
times (all BL and BLR in blocks, 10,551 → 6,369 on picture 1 and
158,232 → 95,524 later). Removing each call and return saves
8,364 / 125,416 instructions. On 2–16, **282,186 more** instructions
execute in blocks and **407,602 fewer** in fixed code. Memory operations
are unchanged. The wider run visits 213,140 → 213,608 distinct bytes
after startup. The worst host CPU sample on 2–16 grew from 13.05 to
15.05 ms. Recompilation on picture 9 took 321,727 → 313,363 block
plus fixed instructions. Check instruction cache misses and the
distribution of syscall sites before accepting the size cost.

## Branch directions and register traffic

A branch count by itself cannot distinguish a jump from continuing
at the next instruction. [`flow.so`](profile/flow.c) compares the
observed successor to each target on the emulation thread. It counts
only translated blocks, using the fixed code region to recognize
edges leaving a block. A jump to the immediately following instruction
is ambiguous and gets neither outcome. Check the recorded outcome sums
against `t25` and `c16` in the CSV. The reported jumps are **taken
branches**, with no information on prediction or cycles.

`checked` counts an unconditional B followed at its target by a
downcount sign test. The plugin measures from that B to the normal
entry. `near` fits TBZ (−32,768 through +32,764 bytes), `middle` fits
B.cond but not TBZ (−1 MiB through +1 MiB minus 4), and `far`
covers the rest. The W25 column counts TBZ/TBNZ of bit 31,
including both entry checks and indirect exits. The W16 column counts
CBZ/CBNZ of the scratch register used in the shadow lookup. The same
encodings can serve other purposes. Check BR X16 separately.

Use the control files for that same binary and the same load folder.
The repeat difference compares the block count with the separate
`count.so` pass.

```sh
python3 -B "$lab/flow.py" --binary build/PPSSPPHeadless --plugin flow.so \
    --loads wide --control wide-reference --only calls --out wide-paths
```

| 1,024 targets | Pictures | Block instructions | B → checked by reach | W25 jump / next | W16 jump / next | BR X16 |
|---|---|---:|---:|---:|---:|---:|
| off | 1 | 241,574 | 2,954 / 1,956 / 0 | 9,047 / 0 | 3,098 / 1,039 | 3,098 |
| link | 1 | 238,620 | 0 / 1,956 / 0 | 9,047 / 0 | 3,098 / 1,039 | 3,098 |
| off | 2–16 | 3,638,748 | 44,699 / 29,355 / 0 | 136,105 / 4 | 62,051 / 1 | 62,051 |
| link | 2–16 | 3,594,051 | 1 / 29,355 / 0 | 136,105 / 5 | 62,051 / 1 | 62,051 |

After startup the near link removes 44,698 trips through the checked
entry. That still leaves **29,355 outside TBZ reach**. The W16 branch
went to its target on 62,051 of 62,052 tests.

The reader also reports the three busiest guest integer register
slots. It recognizes unsigned-offset W LDR/STR and signed-offset W
LDP/STP through X27 into the first 32 words of `MIPSState`. A pair
counts as two words here and one memory instruction in the normal
report. Call helpers in fixed code are excluded. The smoke test
takes both outcomes on every picture. The plugin recovered 32
checked entries and 128 register words and ignored the out-of-window
visits.

### Longer branch distances

Build `"$lab/loads/build.sh" spread --spread`. Use `--only calls
--loads spread` for the three passes above with separate result
directories. The only change to the guest is the set and order of
call targets. Each four-picture permutation visits 8,192 distinct
functions, 2,048 per picture. The builder checks that the linked
addresses are distinct. Each function still queries the kernel.

In the software control (`--egl --vertices --layout --probe --work
--bytes`), picture 1 touched 9,548 regions, 6,839 accounting for 90%
of the block instructions. Pictures 2–16 touched 37,622, with 26,148
covering 90%. Both independent passes reproduced the dynamic block
counts. 19,060 checked links after picture 1 could not reach their
normal entry with a single B.cond. These are dynamic executions, not
distinct sites. This input deliberately stresses code reach. The
handheld sample does not give a distribution of link distances.

| Pictures | Compilations | Translation instructions | Block instructions | Fixed instructions | Far links | Emulation thread ms mean / slowest |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 4,146 | 97,544,576 | 242,655 | 200,415 | 0 | 880.54 / 953.55 (#1) |
| 2–16 | 12,291 | 287,240,269 | 3,665,227 | 1,481,673 | 19,060 | 260.08 / 982.02 (#2) |
| 2–4 | 12,291 | 287,240,269 | 728,174 | 596,211 | 4,765 | 894.09 / 982.02 (#2) |
| 5–16 | 0 | 0 | 2,937,053 | 885,462 | 14,295 | 101.57 / 324.11 (#6) |

The last two rows split the second. Instruction counts are sums.
Times cover three host QEMU runs without counting. Translation
continues through picture 4, so use 5–16 for the warmed case.
The 160 captured buffers have combined report digest
`086c1b0595c1700e1ecab4ffa4fce1ec4de8509d1e22dc194f2397fc08fef993`.

## Fall through at a checked entry

[`--entry`](patches/entry.patch) places the timeout sequence immediately
before the checked entry. A linked block tests the sign bit of W25
and falls into the normal entry while time remains. On timeout it
branches back to the same PC setup and outer loop. The normal entry
and the total length stay put. Back-jump mode, debug PC recording
and profiling keep the original sequence. This switch stands alone.
With `--link` it only affects trips that still reach a checked entry.

These runs use the controls, flow counter and timings described above.
W25 and W16 count taken branches of the respective encodings. The
software runs matched all ten capture fields for every picture of
the ten inputs (plain samples for `sas`) and all three call variants.

| Targets and build | Pictures | Block instructions | With fixed code | Compiler | W25 taken | W16 taken | Host emu CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|
| 1,024 off | 1 | 241,574 | 379,519 | 47,983,782 | 9,047 | 3,098 | 630.72 / 731.37 (#1) |
| 1,024 off | 2–16 | 3,638,748 | 4,745,557 | 76,465 | 136,105 | 62,051 | 5.77 / 13.05 (#2) |
| 1,024 entry | 1 | 241,574 | 379,519 | 48,045,038 | 4,137 | 3,098 | 436.29 / 641.95 (#1) |
| 1,024 entry | 2–16 | 3,638,748 | 4,745,557 | 76,517 | 62,053 | 62,051 | 4.26 / 14.82 (#16) |
| Recompile off | 1 | 243,657 | 381,566 | 47,979,714 | 9,047 | 3,098 | 676.25 / 719.70 (#1) |
| Recompile off | 2–16 | 3,669,981 | 4,780,122 | 2,419,126 | 136,089 | 61,999 | 11.47 / 101.68 (#9) |
| Recompile entry | 1 | 243,657 | 381,566 | 47,964,982 | 4,137 | 3,098 | 513.79 / 624.43 (#1) |
| Recompile entry | 2–16 | 3,669,981 | 4,780,122 | 2,418,370 | 62,052 | 61,999 | 9.03 / 81.23 (#9) |
| 8,192 off | 1 | 242,655 | 443,070 | 97,544,576 | 9,046 | 2,074 | 880.54 / 953.55 (#1) |
| 8,192 off | 2–16 | 3,665,227 | 5,146,900 | 287,240,269 | 136,098 | 55,902 | 260.08 / 982.02 (#2) |
| 8,192 off | 2–4 | 728,174 | 1,324,385 | 287,240,269 | 27,220 | 6,266 | 894.09 / 982.02 (#2) |
| 8,192 off | 5–16 | 2,937,053 | 3,822,515 | 0 | 108,878 | 49,636 | 101.57 / 324.11 (#6) |
| 8,192 entry | 1 | 242,655 | 443,070 | 97,515,514 | 4,136 | 2,074 | 618.54 / 891.66 (#1) |
| 8,192 entry | 2–16 | 3,665,227 | 5,146,900 | 287,155,202 | 62,048 | 55,902 | 147.42 / 796.05 (#2) |
| 8,192 entry | 2–4 | 728,174 | 1,324,385 | 287,155,202 | 12,410 | 6,266 | 508.09 / 796.05 (#2) |
| 8,192 entry | 5–16 | 2,937,053 | 3,822,515 | 0 | 49,638 | 49,636 | 57.25 / 286.56 (#8) |

The change saved **no instructions** in the translated blocks or
fixed code here. With 1,024 targets it removed 74,052 taken branches
on pictures 2–16. With 8,192 targets it removed 59,240 in the fully
warmed interval alone. The time samples are variable, including a
worse maximum after startup for 1,024 targets. Measure branch misses,
cycles and instruction-cache refills on the A53 before drawing a
performance conclusion.

## Reach of the indirect lookup

A large code cache can put some block entries far away while a
single hot function pointer call stays near the dispatcher. To test
a late call site, build `"$lab/loads/build.sh" late --late`, run
`--loads late --only calls` on the software renderer and feed that
control to `flow.py`. Rebuild `flow.so` with `profile/build.sh`
for the extra columns. Both this and `--spread` visit the same
8,192 targets in the same order. Only the new variant first enters
a second, non-inlined call loop on picture 4, after 6,144 targets.

The counter follows the executed successor of CBZ W16. `c16_fixed`
counts a jump into the fixed-code interval. `c16_stub` counts a jump
12 bytes forward to one B whose destination is in that interval.
Both are subsets of W16 taken, which also includes CBNZ. The
control tests for a hit with CBNZ, so neither CBZ path is expected.
Replaying the blocks agreed with the independent instruction count
on each picture.

| Input | Pictures | Block instructions | With fixed code | Compiler | W16 taken | CBZ fixed | CBZ via B | Host emu CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 1 | 242,655 | 443,070 | 97,544,576 | 2,074 | 0 | 0 | 880.54 / 953.55 (#1) |
| Original | 2–16 | 3,665,227 | 5,146,900 | 287,240,269 | 55,902 | 0 | 0 | 260.08 / 982.02 (#2) |
| Original | 4 | 242,673 | 441,367 | 96,631,874 | 2,089 | 0 | 0 | 895.16 / 963.96 (#4) |
| Original | 5–16 | 2,937,053 | 3,822,515 | 0 | 49,636 | 0 | 0 | 101.57 / 324.11 (#6) |
| Late | 1 | 244,702 | 445,088 | 97,568,810 | 2,073 | 0 | 0 | 541.59 / 791.92 (#1) |
| Late | 2–16 | 3,663,078 | 5,144,957 | 287,359,592 | 55,904 | 0 | 0 | 128.55 / 708.36 (#2) |
| Late | 4 | 236,578 | 435,497 | 96,740,478 | 2,087 | 0 | 0 | 376.24 / 384.66 (#4) |
| Late | 5–16 | 2,936,961 | 3,822,397 | 0 | 49,641 | 0 | 0 | 50.82 / 162.72 (#8) |

The old control has one call site for this traversal. The new one
has two. Tests across the two inputs change the guest program. Only
compare emulator switches within one input. The late-call control
also passed all 160 checks with the external reader, which caught
ten individual faults.

## Fall through on a lookup hit

[`--miss`](patches/miss.patch) keeps the shadow-table load, cycle
check, target arithmetic and site-specific BR X16. Instead of taking
CBNZ around an unconditional B on each hit, it branches on zero.
For a dispatcher in CBZ range (−1 MiB through +1 MiB minus 4),
a miss goes there directly. Otherwise CBZ skips ADD and BR to a
local B to the same dispatcher. The hit path falls through in both
cases. This is independent of the checked entry and direct link
experiments. The switch defaults off.

| Targets and build | Pictures | Block instructions | With fixed code | Compiler | W25 taken | W16 taken | Host emu CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|
| 1,024 off | 1 | 241,574 | 379,519 | 47,983,782 | 9,047 | 3,098 | 630.72 / 731.37 (#1) |
| 1,024 off | 2–16 | 3,638,748 | 4,745,557 | 76,465 | 136,105 | 62,051 | 5.77 / 13.05 (#2) |
| 1,024 miss | 1 | 240,535 | 378,480 | 47,931,076 | 9,047 | 1,039 | 481.58 / 576.35 (#1) |
| 1,024 miss | 2–16 | 3,638,747 | 4,745,556 | 76,404 | 136,105 | 1 | 4.98 / 17.79 (#2) |
| Recompile off | 1 | 243,657 | 381,566 | 47,979,714 | 9,047 | 3,098 | 676.25 / 719.70 (#1) |
| Recompile off | 2–16 | 3,669,981 | 4,780,122 | 2,419,126 | 136,089 | 61,999 | 11.47 / 101.68 (#9) |
| Recompile miss | 1 | 242,618 | 380,527 | 47,925,524 | 9,047 | 1,039 | 545.02 / 724.83 (#1) |
| Recompile miss | 2–16 | 3,669,929 | 4,780,070 | 2,416,463 | 136,089 | 52 | 11.75 / 147.24 (#9) |
| 8,192 off | 1 | 242,655 | 443,070 | 97,544,576 | 9,046 | 2,074 | 880.54 / 953.55 (#1) |
| 8,192 off | 2–16 | 3,665,227 | 5,146,900 | 287,240,269 | 136,098 | 55,902 | 260.08 / 982.02 (#2) |
| 8,192 off | 2–4 | 728,174 | 1,324,385 | 287,240,269 | 27,220 | 6,266 | 894.09 / 982.02 (#2) |
| 8,192 off | 5–16 | 2,937,053 | 3,822,515 | 0 | 108,878 | 49,636 | 101.57 / 324.11 (#6) |
| 8,192 miss | 1 | 240,593 | 441,008 | 97,436,375 | 9,046 | 2,062 | 1085.98 / 1268.54 (#1) |
| 8,192 miss | 2–16 | 3,659,083 | 5,140,756 | 287,211,740 | 136,098 | 6,144 | 350.40 / 1472.23 (#2) |
| 8,192 miss | 2–4 | 722,030 | 1,318,241 | 287,211,740 | 27,220 | 6,144 | 1196.14 / 1472.23 (#2) |
| 8,192 miss | 5–16 | 2,937,053 | 3,822,515 | 0 | 108,878 | 0 | 138.97 / 652.54 (#5) |

For 1,024 functions, the 62,051 taken W16 branches after startup
fell to one. Only **one instruction** was removed in that interval.
The same lookup on the 8,192-function input removed 6,144
instructions on pictures 2–4, then none at all on 5–16. The exit
is still indirect. The profile does not give its hit rate. Slower
host maxima in several pairs and the lack of A53 cycle data make
this a branch experiment, with no timing win established.

| Input | Pictures | Block instructions | With fixed code | Compiler | W16 taken | CBZ fixed | CBZ via B | Host emu CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Late miss | 1 | 242,639 | 443,025 | 97,461,056 | 2,063 | 2,063 | 0 | 790.48 / 810.59 (#1) |
| Late miss | 2–16 | 3,658,981 | 5,140,860 | 287,336,141 | 6,147 | 4,097 | 2,050 | 210.67 / 793.08 (#3) |
| Late miss | 2–3 | 485,442 | 882,966 | 190,579,326 | 4,097 | 4,097 | 0 | 728.47 / 793.08 (#3) |
| Late miss | 4 | 236,578 | 435,497 | 96,756,815 | 2,050 | 0 | 2,050 | 664.85 / 753.40 (#4) |
| Late miss | 5–16 | 2,936,961 | 3,822,397 | 0 | 0 | 0 | 0 | 86.52 / 279.15 (#8) |

The late call on picture 4 exercised the otherwise uncovered path.
The first site took 4,097 direct CBZ misses over pictures 2–3. On
picture 4 all 2,050 misses went via the short stub, so the instruction
count was unchanged from the [late control](#reach-of-the-indirect-lookup).
The counts include the other translated code in each interval.
There were no such jumps after warmup. The earlier `--spread` run
used the direct route on every observed miss even on picture 4.

All ten software inputs (plain samples for `sas`), both 1,024-target
variants, `--spread` and `--late` matched their controls on every
picture. The new late test's digest was
`1084aabbf9b7d345d1282d08adf47eab9df0ddbcf7057a544ceb52e26cfb6f31`.
The external pass for each late-call executable also caught all ten
faults. Test the change with branch misses, cycles and instruction
cache refills on the handheld.

## Combined block and fixed-code counts

These are [all 22 switches](README.md#all-22-together) against off,
using the software renderer and `--probe --work --bytes --egl
--layout --vertices` in both builds. Run [flow.py](flow.py) again on
each checked build and input, using the `calls` ELF generated with
`--wide`, `--recompile`, `--spread` or `--late`. The independent flow
count agreed exactly with the block counter on every picture.

The syscall patch moves code out of shared helpers. Comparing blocks
alone makes that work look like an increase. Add block and fixed
instructions, keeping compilation separate. The peak column is the
maximum of that sum for a single picture. W25 and W16 are taken
bit-test and zero-test branches, respectively. Shortening a near
link replaces an unconditional B with a TBZ. This can increase the
number of taken W25 tests relative to `--entry` alone.

| Input and switches | Pictures | Blocks | Fixed | Sum | Peak sum | Compiler | W25 / W16 taken | Emulation CPU ms mean / slowest |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| wide off | 1 | 241,574 | 137,945 | 379,519 | 379,519 (#1) | 47,983,782 | 9,047 / 3,098 | 630.72 / 731.37 (#1) |
| wide off | 2–16 | 3,638,748 | 1,106,809 | 4,745,557 | 316,443 (#2) | 76,465 | 136,105 / 62,051 | 5.77 / 13.05 (#2) |
| wide 22 | 1 | 248,744 | 110,762 | 359,506 | 359,506 (#1) | 47,844,295 | 7,093 / 1,039 | 459.77 / 536.90 (#1) |
| wide 22 | 2–16 | 3,761,407 | 699,207 | 4,460,614 | 297,448 (#2) | 76,347 | 106,781 / 1 | 4.89 / 13.92 (#2) |
| recompile off | 1 | 243,657 | 137,909 | 381,566 | 381,566 (#1) | 47,979,714 | 9,047 / 3,098 | 676.25 / 719.70 (#1) |
| recompile off | 2–16 | 3,669,981 | 1,110,141 | 4,780,122 | 321,727 (#9) | 2,419,126 | 136,089 / 61,999 | 11.47 / 101.68 (#9) |
| recompile 22 | 1 | 250,827 | 110,726 | 361,553 | 361,553 (#1) | 47,838,378 | 7,093 / 1,039 | 472.97 / 621.28 (#1) |
| recompile 22 | 2–16 | 3,792,597 | 702,526 | 4,495,123 | 302,676 (#9) | 2,412,530 | 106,780 / 52 | 8.35 / 104.63 (#9) |
| spread off | 1 | 242,655 | 200,415 | 443,070 | 443,070 (#1) | 97,544,576 | 9,046 / 2,074 | 880.54 / 953.55 (#1) |
| spread off | 2–16 | 3,665,227 | 1,481,673 | 5,146,900 | 441,608 (#3) | 287,240,269 | 136,098 / 55,902 | 260.08 / 982.02 (#2) |
| spread 22 | 1 | 248,860 | 173,232 | 422,092 | 422,092 (#1) | 97,248,518 | 7,034 / 2,062 | 930.92 / 1009.97 (#1) |
| spread 22 | 2–16 | 3,783,309 | 1,074,071 | 4,857,380 | 420,676 (#3) | 286,616,312 | 105,210 / 6,144 | 276.34 / 1230.86 (#3) |
| late off | 1 | 244,702 | 200,386 | 445,088 | 445,088 (#1) | 97,568,810 | 9,046 / 2,073 | 541.59 / 791.92 (#1) |
| late off | 2–16 | 3,663,078 | 1,481,879 | 5,144,957 | 443,627 (#3) | 287,359,592 | 136,096 / 55,904 | 128.55 / 708.36 (#2) |
| late 22 | 1 | 250,906 | 173,203 | 424,109 | 424,109 (#1) | 97,272,597 | 7,034 / 2,063 | 997.39 / 1208.98 (#1) |
| late 22 | 2–16 | 3,783,202 | 1,074,277 | 4,857,479 | 422,695 (#3) | 286,736,875 | 105,216 / 6,147 | 294.43 / 1495.93 (#2) |

The block plus fixed total fell by 284,943 to 289,520 instructions
on pictures 2–16, depending on the test. **All four slowest later
host samples got worse** in these runs. Times cover the whole
emulation thread, including translation. They come from three runs
per binary on a shared host with other jobs active. There is no
timing claim for the board.

For each of the four inputs the unprobed control, `--entry` alone,
`--miss` alone and the combined executable also went through
[audit.py](audit.py). That is 2,560 matching buffers and 160
detected one-bit changes. Each input has its own control, including
memory on the picture where code is invalidated.

## Keeping another pair of arguments in registers

**Rejected.** The third and fourth integer arguments often move
between memory and registers. Keeping them live across blocks
displaces the two result registers. On the 1,024-target input this
removed 13,020 argument words on pictures 2–16 but added 272,400
result words. It cost 217,455 more block and fixed instructions,
including 217,320 more memory instructions in the blocks. Every
input cost more instructions on picture 1 and again on 2–16.
Translation also cost more in both intervals on every input.

To reproduce the trial in a disposable tree, change just the two
`GetStaticAllocations` rows in
`Core/MIPS/ARM64/Arm64IRRegCache.cpp`. Assign `MIPS_REG_A2` to W20
and `MIPS_REG_A3` to W21 in place of `MIPS_REG_V0` and `MIPS_REG_V1`.
Keep SP, A0, A1 and RA as they were. Both pairs are still eligible
for LDP and STP in the fixed helpers. There is no change to the
available switches.

Use the software renderer, the `--pcm` set and the four additional
call layouts. Use `--egl --vertices --layout --probe --work --bytes`
in both instrumented builds. The independent [flow pass](flow.py)
matched the block counts picture by picture. All ten captures matched
on 224 pictures. A second build of the trial without the probes also
matched all 2,240 buffers in [audit.py](audit.py), including the
invalidation tests, and rejected 140 one-bit changes.

<details>
<summary>Counts and slowest pictures for all 14 inputs</summary>

The two word columns count block loads and stores through X27.
The old pair is absent from those accesses before the change,
the new pair after it. Block plus fixed counts and compiler work
are disjoint. Times are whole emulation-thread CPU milliseconds
under QEMU, mean / slowest with the picture number, across three
runs per build on a shared host. Tile scheduling affects these
times.

| Input | Pictures | A2+A3 words off | V0+V1 words trial | Block + fixed off | Block + fixed trial | Difference | Block memory difference | Compiler difference | CPU off | CPU trial |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| integer | 1 | 35,044 | 67,947 | 1,169,263 | 1,169,358 | +95 | +86 | +25,769 | 44.20 / 71.27 (#1) | 50.78 / 58.37 (#1) |
| integer | 2–16 | 558,458 | 1,084,801 | 18,628,754 | 18,630,179 | +1,425 | +1,290 | +862 | 1.94 / 7.14 (#2) | 2.62 / 7.32 (#2) |
| vector | 1 | 3,554 | 13,217 | 480,008 | 487,550 | +7,542 | +7,534 | +34,471 | 49.29 / 65.82 (#1) | 67.59 / 91.67 (#1) |
| vector | 2–16 | 53,340 | 206,586 | 7,575,880 | 7,695,201 | +119,321 | +119,201 | +3,868 | 7.84 / 15.50 (#12) | 9.48 / 17.27 (#12) |
| skin | 1 | 10,900 | 19,951 | 255,225 | 261,083 | +5,858 | +5,844 | +46,925 | 250.97 / 388.64 (#1) | 240.92 / 267.21 (#1) |
| skin | 2–16 | 157,755 | 287,505 | 3,630,739 | 3,715,039 | +84,300 | +84,105 | +1,666 | 137.32 / 203.12 (#2) | 151.46 / 229.02 (#2) |
| draws | 1 | 10,340 | 16,017 | 414,719 | 419,042 | +4,323 | +3,810 | +24,592 | 44.99 / 56.60 (#1) | 38.62 / 46.85 (#1) |
| draws | 2–16 | 163,292 | 254,109 | 6,565,961 | 6,634,390 | +68,429 | +60,222 | +1,812 | 8.98 / 19.20 (#12) | 8.69 / 23.60 (#12) |
| textures | 1 | 5,739 | 8,103 | 251,854 | 254,134 | +2,280 | +2,021 | +31,089 | 77.05 / 89.08 (#1) | 86.57 / 103.75 (#1) |
| textures | 2–16 | 86,085 | 121,620 | 3,750,962 | 3,785,207 | +34,245 | +30,360 | +2,739 | 29.15 / 51.36 (#2) | 33.48 / 74.16 (#2) |
| sas | 1 | 165 | 306 | 10,227 | 10,327 | +100 | +91 | +26,307 | 36.23 / 56.92 (#1) | 51.65 / 82.47 (#1) |
| sas | 2–16 | 2,475 | 4,635 | 129,489 | 131,004 | +1,515 | +1,380 | +2,016 | 3.03 / 8.53 (#15) | 2.98 / 5.29 (#9) |
| calls | 1 | 868 | 18,156 | 329,805 | 344,299 | +14,494 | +14,485 | +356,237 | 189.08 / 197.17 (#1) | 188.19 / 207.23 (#1) |
| calls | 2–16 | 13,020 | 272,400 | 4,691,151 | 4,908,606 | +217,455 | +217,320 | +3,014 | 4.27 / 12.08 (#13) | 4.43 / 13.84 (#2) |
| geometry | 1 | 4,198 | 5,736 | 93,170 | 94,946 | +1,776 | +1,678 | +51,108 | 67.52 / 88.52 (#1) | 79.12 / 107.64 (#1) |
| geometry | 2–16 | 62,970 | 86,115 | 1,357,592 | 1,384,277 | +26,685 | +25,215 | +2,770 | 19.51 / 31.37 (#7) | 34.03 / 91.75 (#12) |
| vag | 1 | 165 | 306 | 10,264 | 10,364 | +100 | +91 | +26,375 | 45.13 / 58.06 (#1) | 47.95 / 69.89 (#1) |
| vag | 2–16 | 2,475 | 4,635 | 129,202 | 130,717 | +1,515 | +1,380 | +2,036 | 4.22 / 11.81 (#4) | 7.25 / 41.10 (#3) |
| atrac | 1 | 2,567 | 4,076 | 90,299 | 90,744 | +445 | +436 | +26,239 | 45.38 / 48.38 (#1) | 36.22 / 54.14 (#1) |
| atrac | 2–16 | 38,505 | 61,170 | 1,329,099 | 1,335,774 | +6,675 | +6,540 | +628 | 4.59 / 11.79 (#2) | 2.88 / 6.66 (#2) |
| wide | 1 | 868 | 18,156 | 379,519 | 394,013 | +14,494 | +14,485 | +1,407,953 | 630.72 / 731.37 (#1) | 495.26 / 627.83 (#1) |
| wide | 2–16 | 13,020 | 272,400 | 4,745,557 | 4,963,012 | +217,455 | +217,320 | +3,014 | 5.77 / 13.05 (#2) | 4.59 / 16.97 (#2) |
| recompile | 1 | 868 | 16,100 | 381,566 | 391,957 | +10,391 | +10,382 | +1,403,494 | 676.25 / 719.70 (#1) | 469.22 / 615.20 (#1) |
| recompile | 2–16 | 13,020 | 241,605 | 4,780,122 | 4,936,047 | +155,925 | +155,790 | +72,810 | 11.47 / 101.68 (#9) | 10.81 / 91.98 (#9) |
| spread | 1 | 869 | 18,157 | 443,070 | 457,564 | +14,494 | +14,485 | +3,245,370 | 880.54 / 953.55 (#1) | 919.26 / 967.82 (#1) |
| spread | 2–16 | 13,035 | 272,415 | 5,146,900 | 5,364,355 | +217,455 | +217,320 | +9,768,457 | 260.08 / 982.02 (#2) | 258.76 / 960.89 (#4) |
| late | 1 | 868 | 16,111 | 445,088 | 455,489 | +10,401 | +10,392 | +3,244,658 | 541.59 / 791.92 (#1) | 821.32 / 926.33 (#1) |
| late | 2–16 | 13,020 | 241,710 | 5,144,957 | 5,300,987 | +156,030 | +155,895 | +9,773,161 | 128.55 / 708.36 (#2) | 195.32 / 867.94 (#2) |

</details>

## Indirect exits with time left

See the [paired runs](PAIRED.md#translated-calls-and-exits)
for the larger call layouts without source probes, including
the same check for `--dispatch`.

[`--timeout`](patches/timeout.patch) lets the common case continue
to the shadow lookup. The old code stores the PC, tests bit 31 of
W25 and jumps past a branch to the dispatcher. The trial stores the
same PC and uses TBNZ to reach that branch only when the downcount
is negative. Its local target follows the terminal BR and any
`--miss` stub. Both the exit and the expired path keep the same
instruction count. The lookup still tests for a missing block.

On 1,024 targets, taken W25 branches fell by 62,049 on pictures
2–16, including three trips to the dispatcher for a negative
downcount. **Block and fixed work stayed flat.** The compiler did
11,407 more instructions on picture 1 and 11 more over the rest.
The slowest later host picture rose from 13.05 to 24.56 ms in
these traces. The branch count gives no evidence of fewer
mispredictions. Keep this experiment off until branch misses,
instruction cache misses and the slowest pictures can be measured.

### Checking the direction change

Use the same control as [the argument experiment](#keeping-another-pair-of-arguments-in-registers).
Compare `--timeout` alone to the unchanged emitter, with the same
load and settings. Run [flow.py](flow.py) with the control of each
respective binary. Add `--timeout-reference wide-paths` to the
candidate invocation to use the first invocation's trace directory.
The check is specific to this emitter layout.

On each picture, subtract the linked checks and W16 lookups from
all W25 tests. The remainder counts expired indirect exits if
the only sign tests are the two forms above. For every lookup the
taken count should drop by one. For every expired exit it should
rise by one. Require complete branch outcomes and identical counts
for every other column, including block instructions, register
traffic, branches through X16 and link reach. Across these 224 pictures
there were 390,795 lookups and 46 expirations. Changing one W25
outcome while preserving its total on each picture in turn was
detected in all 224 trials.

All ten fields matched on each picture in the normal comparison.
The four larger call layouts matched 4,464,104,960 captured bytes.
The build without probes also matched 640 buffers and detected 40
faults on those layouts. Reducing the context around
the `--indirect` hunk to compose these switches produced a byte-identical
source file when applying `--indirect` by itself.

<details>
<summary>Indirect timeout counts and host peaks for all 14 inputs</summary>

Instructions are sums across the interval, except for the maximum
on a single picture. The block plus fixed sum and its maximum are
the same before and after. The two right columns give mean / slowest
emulation CPU ms from three runs per build on a shared computer.

| Input | Pictures | W25 taken off → on | Lookups / expired exits | Block + fixed | Peak | Compiler off → on | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| integer | 1 | 33,620 → 33,579 | 41 / 0 | 1,169,263 | 1,169,263 (#1) | 1,360,096 → 1,360,217 | 44.20 / 71.27 (#1) | 38.27 / 63.90 (#1) |
| integer | 2–16 | 537,454 → 536,839 | 615 / 0 | 18,628,754 | 2,281,781 (#12) | 103,818 → 103,829 | 1.94 / 7.14 (#2) | 2.18 / 5.65 (#2) |
| vector | 1 | 3,924 → 3,883 | 41 / 0 | 480,008 | 480,008 (#1) | 1,823,367 → 1,823,488 | 49.29 / 65.82 (#1) | 56.34 / 65.74 (#1) |
| vector | 2–16 | 61,340 → 60,725 | 615 / 0 | 7,575,880 | 880,543 (#12) | 203,193 → 203,204 | 7.84 / 15.50 (#12) | 9.12 / 19.31 (#12) |
| skin | 1 | 6,738 → 6,332 | 406 / 0 | 255,225 | 255,225 (#1) | 3,500,352 → 3,500,759 | 250.97 / 388.64 (#1) | 254.49 / 300.89 (#1) |
| skin | 2–16 | 97,738 → 91,963 | 5,775 / 0 | 3,630,739 | 242,123 (#2) | 45,890 → 45,901 | 137.32 / 203.12 (#2) | 150.56 / 215.58 (#13) |
| draws | 1 | 8,920 → 6,863 | 2,057 / 0 | 414,719 | 414,719 (#1) | 1,229,683 → 1,229,804 | 44.99 / 56.60 (#1) | 59.30 / 60.41 (#1) |
| draws | 2–16 | 142,307 → 109,430 | 32,890 / 13 | 6,565,961 | 779,391 (#12) | 62,103 → 62,114 | 8.98 / 19.20 (#12) | 17.19 / 42.40 (#3) |
| textures | 1 | 4,578 → 3,794 | 784 / 0 | 251,854 | 251,854 (#1) | 1,619,105 → 1,619,281 | 77.05 / 89.08 (#1) | 101.75 / 142.87 (#1) |
| textures | 2–16 | 69,089 → 57,329 | 11,760 / 0 | 3,750,962 | 250,182 (#2) | 64,492 → 64,503 | 29.15 / 51.36 (#2) | 34.30 / 123.08 (#13) |
| sas | 1 | 157 → 116 | 41 / 0 | 10,227 | 10,227 (#1) | 1,278,940 → 1,279,061 | 36.23 / 56.92 (#1) | 38.78 / 44.51 (#1) |
| sas | 2–16 | 2,714 → 2,099 | 615 / 0 | 129,489 | 8,704 (#2) | 66,066 → 66,077 | 3.03 / 8.53 (#15) | 4.12 / 15.91 (#5) |
| calls | 1 | 9,047 → 4,910 | 4,137 / 0 | 329,805 | 329,805 (#1) | 12,405,625 → 12,408,584 | 189.08 / 197.17 (#1) | 175.05 / 189.74 (#1) |
| calls | 2–16 | 136,095 → 74,054 | 62,048 / 7 | 4,691,151 | 312,809 (#2) | 76,387 → 76,398 | 4.27 / 12.08 (#13) | 4.32 / 11.66 (#2) |
| geometry | 1 | 2,215 → 2,033 | 182 / 0 | 93,170 | 93,170 (#1) | 2,442,258 → 2,442,500 | 67.52 / 88.52 (#1) | 120.74 / 143.46 (#1) |
| geometry | 2–16 | 33,974 → 31,244 | 2,730 / 0 | 1,357,592 | 90,583 (#2) | 66,264 → 66,275 | 19.51 / 31.37 (#7) | 44.98 / 79.70 (#4) |
| vag | 1 | 157 → 116 | 41 / 0 | 10,264 | 10,264 (#1) | 1,277,360 → 1,277,481 | 45.13 / 58.06 (#1) | 52.43 / 53.83 (#1) |
| vag | 2–16 | 2,714 → 2,099 | 615 / 0 | 129,202 | 8,704 (#2) | 66,484 → 66,495 | 4.22 / 11.81 (#4) | 5.72 / 14.09 (#7) |
| atrac | 1 | 1,353 → 1,312 | 41 / 0 | 90,299 | 90,299 (#1) | 1,505,045 → 1,505,166 | 45.38 / 48.38 (#1) | 65.21 / 116.91 (#1) |
| atrac | 2–16 | 20,699 → 20,084 | 615 / 0 | 1,329,099 | 88,678 (#2) | 54,002 → 54,013 | 4.59 / 11.79 (#2) | 4.93 / 17.21 (#2) |
| wide | 1 | 9,047 → 4,910 | 4,137 / 0 | 379,519 | 379,519 (#1) | 47,983,782 → 47,995,189 | 630.72 / 731.37 (#1) | 653.12 / 682.16 (#1) |
| wide | 2–16 | 136,105 → 74,056 | 62,052 / 3 | 4,745,557 | 316,443 (#2) | 76,465 → 76,476 | 5.77 / 13.05 (#2) | 6.30 / 24.56 (#3) |
| recompile | 1 | 9,047 → 4,910 | 4,137 / 0 | 381,566 | 381,566 (#1) | 47,979,714 → 47,991,068 | 676.25 / 719.70 (#1) | 498.64 / 616.84 (#1) |
| recompile | 2–16 | 136,089 → 74,042 | 62,051 / 4 | 4,780,122 | 321,727 (#9) | 2,419,126 → 2,419,709 | 11.47 / 101.68 (#9) | 11.34 / 78.11 (#9) |
| spread | 1 | 9,046 → 4,911 | 4,136 / 1 | 443,070 | 443,070 (#1) | 97,544,576 → 97,567,739 | 880.54 / 953.55 (#1) | 967.83 / 1035.99 (#1) |
| spread | 2–16 | 136,098 → 74,061 | 62,046 / 9 | 5,146,900 | 441,608 (#3) | 287,240,269 → 287,293,974 | 260.08 / 982.02 (#2) | 256.71 / 1030.01 (#2) |
| late | 1 | 9,046 → 4,911 | 4,136 / 1 | 445,088 | 445,088 (#1) | 97,568,810 → 97,591,481 | 541.59 / 791.92 (#1) | 669.03 / 900.45 (#1) |
| late | 2–16 | 136,096 → 74,053 | 62,051 / 8 | 5,144,957 | 443,627 (#3) | 287,359,592 → 287,427,231 | 128.55 / 708.36 (#2) | 146.22 / 576.57 (#4) |

</details>

## Fall through after a system call

[`--dispatch`](patches/dispatch.patch) changes the layout of the
fixed ARM64 dispatcher. A syscall returns through the core-state
and downcount checks. The compiler also returns there after
`JitAt`, which can stop the core. Previously those paths then
jumped over two alternate entry points that store a PC or check
the downcount again. Place the alternate entries after the
unconditional return from `JitAt`. A checked continuation now goes
straight to the shadow lookup.

The alternate entries still store the PC when required and test
bit 31 of W25. Time left takes TBZ back to the lookup. An expired
alternate exit falls through to the existing core-state check
before advancing time. The separate paths for a stopped core
and an expired Media Engine budget are unchanged. No change to
guest cycles, timer calls or the lookup itself is needed.

Braces around the budget conditional make the fall-through explicit
to GCC 14.2. The four `Arm64IRAsm.cpp` objects were byte-identical
before and after adding the braces, with misleading indentation
treated as an error on the second pass. This covers the switch alone
and all 24, each with and without the measurement probes.

### What changed

On `wide` the [fixed-code counter](#fixed-code-and-helpers)
recorded **31,364 → 3** unconditional branches on pictures 2–16.
It counted four TBZ instructions on the alternate path, up from
zero. TBZ counts include both directions. The removed branches
accounted for all 31,361 fewer fixed instructions. Fixed plus
block work fell from 4,745,557 to 4,714,196. With eight times the
targets and continuing translation on `spread` the change saved
43,656 fixed instructions and added 1,743 compiler instructions.

Compare `--dispatch` alone with off on the same 14 software inputs
as [the timeout experiment](#indirect-exits-with-time-left). For
each build use `footprint.py --fixed` and repeat with `--arguments`.
Run `flow.py` separately for the blocks. All 224 per-picture block
rows matched, including register traffic and branch outcomes.
The fixed region touched four fewer bytes in each interval.
BR and BL/BLR counts matched, as did memory instruction counts in
blocks and fixed code. Every picture ran fewer fixed instructions.
For every row the reduction equals the number of B instructions
removed. The independent dispatcher trace reproduced the sum of
fixed and dot work from the main counter.

The four larger call layouts matched all 4,464,104,960 bytes.
With no source probes the reader checked another 640 fields
across these layouts and detected all 40 single-bit changes.
The same executable matched the two default renderer digests,
the reference test transcripts and all 13 screenshots. The
[individual checks](README.md#each-switch-by-itself) include this
build. The unit suite reported zero mismatches in the IR and JIT
equivalence tests.

The slowest later sample on `wide` fell from 13.05 to 11.21 ms.
It rose on `calls`, `spread` and `late`. In particular, translation
still dominates the slowest `spread` picture. The shared host
times cannot tell us how much an A53 would save after a syscall.

<details>
<summary>Fixed-code counts and slowest pictures for all 14 inputs</summary>

Fixed counts exclude dot helpers, whose totals did not change.
The branch columns count the whole fixed region including dot
helpers. TBZ counts W25 bit 31 on the candidate. The peak is
the largest fixed count for one picture. CPU is mean / slowest
emulation-thread ms across three runs, with counting disabled.

| Input | Pictures | B off → on | TBZ on | Fixed off → on | Saved | Peak fixed off → on | Compiler change | CPU off | CPU on |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| integer | 1 | 139 → 47 | 24 | 22,194 → 22,102 | 92 | 22,194 (#1) → 22,102 (#1) | +0 | 44.20 / 71.27 (#1) | 35.82 / 43.73 (#1) |
| integer | 2–16 | 673 → 3 | 1 | 308,838 → 308,168 | 670 | 20,664 (#2) → 20,617 (#2) | +0 | 1.94 / 7.14 (#2) | 2.28 / 15.68 (#2) |
| vector | 1 | 147 → 51 | 28 | 208,634 → 208,538 | 96 | 208,634 (#1) → 208,538 (#1) | +0 | 49.29 / 65.82 (#1) | 88.24 / 148.81 (#1) |
| vector | 2–16 | 671 → 3 | 1 | 3,289,881 → 3,289,213 | 668 | 393,258 (#12) → 393,215 (#12) | +0 | 7.84 / 15.50 (#12) | 11.06 / 23.62 (#12) |
| skin | 1 | 287 → 127 | 60 | 46,813 → 46,653 | 160 | 46,813 (#1) → 46,653 (#1) | +0 | 250.97 / 388.64 (#1) | 222.21 / 290.49 (#1) |
| skin | 2–16 | 492 → 3 | 1 | 623,866 → 623,377 | 489 | 41,670 (#2) → 41,635 (#2) | +0 | 137.32 / 203.12 (#2) | 150.50 / 237.64 (#13) |
| draws | 1 | 1,133 → 40 | 20 | 96,498 → 95,405 | 1,093 | 96,498 (#1) → 95,405 (#1) | +0 | 44.99 / 56.60 (#1) | 44.61 / 63.59 (#1) |
| draws | 2–16 | 16,812 → 3 | 14 | 1,502,914 → 1,486,105 | 16,809 | 170,908 (#12) → 168,832 (#12) | +0 | 8.98 / 19.20 (#12) | 11.95 / 26.21 (#12) |
| textures | 1 | 644 → 53 | 27 | 85,611 → 85,020 | 591 | 85,611 (#1) → 85,020 (#1) | +0 | 77.05 / 89.08 (#1) | 87.71 / 116.11 (#1) |
| textures | 2–16 | 8,081 → 3 | 1 | 1,257,392 → 1,249,314 | 8,078 | 83,934 (#2) → 83,392 (#2) | +0 | 29.15 / 51.36 (#2) | 29.65 / 64.70 (#16) |
| sas | 1 | 143 → 48 | 23 | 3,901 → 3,806 | 95 | 3,901 (#1) → 3,806 (#1) | +0 | 36.23 / 56.92 (#1) | 52.93 / 73.93 (#1) |
| sas | 2–16 | 718 → 3 | 1 | 34,779 → 34,064 | 715 | 2,397 (#2) → 2,347 (#2) | +0 | 3.03 / 8.53 (#15) | 4.73 / 21.12 (#15) |
| calls | 1 | 3,215 → 562 | 26 | 91,097 → 88,444 | 2,653 | 91,097 (#1) → 88,444 (#1) | +0 | 189.08 / 197.17 (#1) | 187.86 / 199.31 (#1) |
| calls | 2–16 | 31,374 → 3 | 8 | 1,106,915 → 1,075,544 | 31,371 | 73,863 (#2) → 71,770 (#2) | +0 | 4.27 / 12.08 (#13) | 3.95 / 19.83 (#2) |
| geometry | 1 | 228 → 76 | 49 | 24,849 → 24,697 | 152 | 24,849 (#1) → 24,697 (#1) | +0 | 67.52 / 88.52 (#1) | 95.62 / 116.43 (#1) |
| geometry | 2–16 | 1,136 → 3 | 1 | 333,497 → 332,364 | 1,133 | 22,315 (#2) → 22,237 (#2) | +0 | 19.51 / 31.37 (#7) | 35.09 / 46.92 (#4) |
| vag | 1 | 144 → 48 | 23 | 3,927 → 3,831 | 96 | 3,927 (#1) → 3,831 (#1) | +0 | 45.13 / 58.06 (#1) | 41.36 / 46.15 (#1) |
| vag | 2–16 | 711 → 3 | 1 | 34,597 → 33,889 | 708 | 2,397 (#2) → 2,347 (#2) | +0 | 4.22 / 11.81 (#4) | 6.68 / 36.97 (#11) |
| atrac | 1 | 146 → 50 | 26 | 30,554 → 30,458 | 96 | 30,554 (#1) → 30,458 (#1) | +0 | 45.38 / 48.38 (#1) | 37.14 / 42.32 (#1) |
| atrac | 2–16 | 703 → 3 | 1 | 433,359 → 432,659 | 700 | 28,969 (#2) → 28,920 (#2) | +0 | 4.59 / 11.79 (#2) | 4.10 / 11.16 (#2) |
| wide | 1 | 6,287 → 2,098 | 26 | 137,945 → 133,756 | 4,189 | 137,945 (#1) → 133,756 (#1) | +0 | 630.72 / 731.37 (#1) | 405.47 / 564.72 (#1) |
| wide | 2–16 | 31,364 → 3 | 4 | 1,106,809 → 1,075,448 | 31,361 | 73,863 (#2) → 71,770 (#2) | +0 | 5.77 / 13.05 (#2) | 3.89 / 11.21 (#2) |
| recompile | 1 | 6,285 → 2,097 | 25 | 137,909 → 133,721 | 4,188 | 137,909 (#1) → 133,721 (#1) | -53 | 676.25 / 719.70 (#1) | 306.03 / 315.07 (#1) |
| recompile | 2–16 | 31,576 → 108 | 7 | 1,110,141 → 1,078,673 | 31,468 | 77,085 (#9) → 74,889 (#9) | +0 | 11.47 / 101.68 (#9) | 6.09 / 50.76 (#9) |
| spread | 1 | 10,384 → 4,146 | 27 | 200,415 → 194,177 | 6,238 | 200,415 (#1) → 194,177 (#1) | -119 | 880.54 / 953.55 (#1) | 902.49 / 1245.95 (#1) |
| spread | 2–16 | 55,947 → 12,291 | 10 | 1,481,673 → 1,438,017 | 43,656 | 198,797 (#2) → 192,607 (#2) | +1,743 | 260.08 / 982.02 (#2) | 236.08 / 1084.18 (#2) |
| late | 1 | 10,382 → 4,145 | 26 | 200,386 → 194,149 | 6,237 | 200,386 (#1) → 194,149 (#1) | +0 | 541.59 / 791.92 (#1) | 693.88 / 982.67 (#1) |
| late | 2–16 | 55,958 → 12,297 | 13 | 1,481,879 → 1,438,218 | 43,661 | 198,919 (#4) → 192,726 (#4) | +0 | 128.55 / 708.36 (#2) | 188.90 / 890.32 (#2) |

</details>

## When a different link changes translated calls

The [projection comparison](PROJECTION.md#an-unrelated-difference-in-generated-code)
showed 229,376 fewer translated instructions on the vector input
on pictures 2–16. The same difference appeared with the software
renderer, where GLES submission code never ran.

`CompIR_Interpret` in the pinned `Arm64IRJit.cpp` uses
`QuickCallFunction` for `MIPSInterpretTrampoline`. A direct call
within range can use `BL`. Further away, `MOVI2R` in
`Common/Arm64Emitter.cpp` can compute the destination with
`ADRP X17`, an optional `ADD X17, X17, #offset` and `BLR X17`.
An entry on a 4 KiB boundary needs no low bits added.

### What actually ran

The table shows the low 12 bits of that **one function's** offset
in each executable. The two right columns count executed calls per
build across 16 pictures of each of the ten default inputs on the
software renderer. The result repeated on the GLES subset of
vector, SDK skin and geometry. No direct or unclassified calls
to that function occurred in these tests.

| Build | Offset within 4 KiB | ADRP + BLR | ADRP + ADD + BLR |
|---|---:|---:|---:|
| Capture off | `0xe40` | 0 | 270,912 |
| Capture project | `0x000` | 270,912 | 0 |
| Capture 27 | `0x180` | 0 | 270,912 |
| Without probes, off | `0x510` | 0 | 270,912 |
| Without probes, project | `0x710` | 0 | 270,912 |
| Without probes, 27 | `0x810` | 0 | 270,912 |

* The vector loop's four loads and three stores give 14,336
  calls on picture 1, 28,672 on picture 12 and 14,336 on each
  other picture. SDK skin made 1,760 calls on picture 1 and
  1,696 per picture thereafter. See also the [interpreter
  scopes](COUNTS.md#separating-interpreter-calls).
* The other eight default inputs made zero calls. The same
  marker-free control and 27-switch builds made zero on the six
  extra drawing and transfer inputs and all four larger call
  layouts on the software renderer. This is one fallback entry.
  Syscalls and replacements have separate paths.
* On every checked capture picture, subtracting the missing
  address additions accounted for the entire translated-block
  difference between project and off. Fixed-code counts were
  unchanged. The marker-free comparison has no such saving.

This is a control for a link effect. Nothing forces a new
alignment in the emulator. The handheld samples cannot tell us
how many calls reach this particular helper, whether the JIT
can use `BL` there or how padding would affect neighboring code.
Collect those counts before assigning value to this change in
code placement.

### Repeat the check

Build [the plugins](README.md#measurement) and run
[interpret.py](interpret.py) with a control directory for each
binary. For example, use the same inputs and build options as the
[whole-picture check](WINDOWS.md#checking-the-timing-builds).

```sh
python3 -B "$lab/interpret.py" --loads mixed --only vector skin geometry \
    --plugin "$PWD/interpret.so" --binary "$capture/PPSSPPHeadless" \
    --control "$checked" --out calls-capture
python3 -B "$lab/interpret.py" --loads mixed --only vector skin geometry \
    --plugin "$PWD/interpret.so" --binary "$plain/PPSSPPHeadless" \
    --control "$checked" --audit "$audited" --out calls-plain
```

The diagnostic variant of [window.c](profile/window.c) uses the
same swap boundaries and thread check. At each interpreter entry
it reads the link register and inspects up to three instructions
ending at the call. [The classifier](profile/interpret.h) checks
the computed destination. It leaves other forms unclassified.
It records totals without addresses, instruction bytes or register
values. Keep this plugin out of all timing passes.

The [smoke test](profile/smoke.cpp) calls two adjacent targets by
four routes on every picture. It checks that the extra `ADR`
route is counted as other. The reader rejects missing, duplicated
or impossible counts, a page-only call to an unaligned entry and
a one-call error in the vector workload. In a separate check of
the three capture executables, decoding the ends of translated
blocks and matching them to the next interpreter entry gave the
same four counts on every picture in the table.
