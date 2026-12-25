# Kept code: the laboratory

**A stopped experiment (dani, 2026-12-25). In no build, installed on no unit; timed on handheld B with the test disc, and counted there in three games.** What it is for and what it found:
[docs/KEPT_CODE.md](../../../docs/KEPT_CODE.md). This page says how to run it again.

Flycast translates the Dreamcast's code quickly while the game runs. These tools translate the
hot paths of one recorded run again, slowly and across the borders between blocks, prove each
result equal to the quick translation, and write a file that the core loads at the next start.

| File | What it does |
| --- | --- |
| [flycast-kept.patch](../../system/flycast-kept.patch) | The lab core: records its blocks, loads kept code, counts. Not selected by any build |
| `a64.py`, `sym.py` | The A64 instructions the translator emits, as fields and as solver terms |
| `region.py` | Makes kept code from a recorded run |
| `prove.py` | Proves every piece equal to the quick translations it replaces |
| `table.py` | Cycles in translated code with and without kept code, from two runs under the cycle model |
| `mutate.py` | Damages proven pieces on purpose and asks the prover again |
| `check.py`, `host-load.c` | Random SH-4 programs: the core with kept code against the core without, also with a saved position loaded back in the middle |
| `selftest.py`, `selftest.c` | Does an instruction do on a processor what `a64.py` says? |
| `check_decode.py` | `a64.py` against Capstone: which registers an instruction reads and writes |
| `plugin/jumps.c` | QEMU plugin: which block followed which |

`python3 -B kernel/rocknix/tests/test-a53-kept.py` makes kept code from a recorded run in
`kernel/rocknix/tests/fixtures/kept`, proves it and checks that pieces made wrong on purpose are
refused. It needs only `pip install z3-solver`.

## What it needs

- An AArch64 cross compiler and QEMU 10 or later with plugins, as for
  [the cycle model](../README.md#where-a-program-would-lose-cycles).
- `pip install z3-solver`, and `capstone` for `check_decode.py` and `region.py --dump`.
- The pinned Flycast source with `flycast-lock`, `flycast-range`, `flycast-ahead`, then the
  optimizer's `flycast-short.patch` and `flycast-order.patch` (branch `dani/project-thread-5a16ke`,
  not older than a73eda7d), then `flycast-kept.patch`. Kept code is made from the shorter
  translation's blocks and its checks know that translation's one form of memory access.
- The translator check of the same branch, `tools/cloud/check-flycast-translator.py` with
  `flycast-translator-host.c`: it builds the test discs and the small program that loads a core.
  Its disc `birdtest.gdi` has eight kinds of work (`5 KIND` runs one for a fixed time).

Any build for ARM64 will do, because the test program answers OpenGL with zeros:

```sh
make -j4 CC=aarch64-linux-gnu-gcc CXX=aarch64-linux-gnu-g++ AR=aarch64-linux-gnu-ar \
    platform=arm64_cortex_a53_gles2 ARCH=aarch64 HAVE_OPENMP=0 HAVE_LTCG=0 FORCE_GLES=1 GIT_VERSION=lab
cc -shared -fPIC -O2 $(pkg-config --cflags glib-2.0) -I "$qemu/include/qemu" tools/a53/kept/plugin/jumps.c -o "$out/jumps.so"
```

After a change to `kept.h` alone, `touch core/rec-ARM64/rec_arm64.cpp` first: the makefile
does not know the header.

## The core's three switches

Each is an environment variable, or a `NAME=value` line in `/run/bird-lab/kept.env` where the
system starts the program that loads the core. Without any of them the core runs as it would
without the patch.

| Switch | What the core does |
| --- | --- |
| `BIRD_KEPT_RECORD=file` | Writes every translated block: console code, translation, how it ends. Also when a block goes, when an access is rewritten, when a piece goes in or out |
| `BIRD_KEPT_USE=file` | Loads kept code. Give the whole path |
| `BIRD_KEPT_COUNT=file` | Counts for a real game. The file holds numbers only: how much of the translated code's work is in blocks that kept code could replace, what is in the way for the rest, and how many blocks came back the same as in the session before. `file.keys` beside it holds one 64-bit sum per block and never leaves the handheld |

## One run, start to end

```sh
q="$qemu/build/qemu-aarch64"; run="lib/ld-linux-aarch64.so.1 --library-path lib ./host"
# 1. the first session: record the blocks, count cycles and jumps
BIRD_KEPT_RECORD=$out/one.rec $q -plugin $out/cycles.so,out=$out/one -plugin $out/jumps.so,out=$out/one.jumps \
    $run ./core.so disc/birdtest.gdi 5 1
# 2. make kept code and prove it
python3 -B tools/a53/kept/region.py $out/one.rec $out/one.lines $out/one.jumps $out/kind-1
python3 -B tools/a53/kept/prove.py $out/kind-1.kept $out/kind-1.json
# 3. the next session uses it; the last line must be the same as without
BIRD_KEPT_USE=$out/kind-1.kept BIRD_KEPT_RECORD=$out/two.rec $q -plugin $out/cycles.so,out=$out/two \
    $run ./core.so disc/birdtest.gdi 5 1
# 4. the page's table: cycles in the translator's code area, before and after
python3 -B tools/a53/kept/table.py $out/one $out/two
```

Keep what each run prints as `$out/one.txt` and `$out/two.txt`: `table.py` compares the last
lines.

Every run wants a folder of its own, because the test keeps its memory cards and a saved
position in `dc/` beside it. `region.py` leaves a group of blocks alone when its estimate sees
under 2% to win, and says why for every block it left out. `--all` makes pieces anyway, for
tests. `prove.py` prints what it refused. Use only what it proved.

The cycle model's `.lines` file can be replaced by `-`: a block then weighs how often it ran
times its length, for a profile made without the model.

## The checks

```sh
# random programs, kept code for every block, also where an access meets a hardware register,
# also with a saved position loaded back three times in the middle of every run
python3 -B tools/a53/kept/check.py core.so "$flycast" --translator-check tools/cloud/check-flycast-translator.py \
    --qemu "$q" --jumps $out/jumps.so --programs 24 --all [--forget-faults] [--loads 3] \
    [--runner "qemu-aarch64 -cpu cortex-a53 -L /usr/aarch64-linux-gnu"]
# the prover's own ground
python3 -B tools/a53/kept/selftest.py $out/one.rec $out/kind-1.kept
python3 -B tools/a53/kept/check_decode.py $out/one.rec
```

**Wrong on purpose.** `mutate.py OUT.kept OUT.json 300 --save DIR` changes proven pieces as a
faulty tool would and asks the prover again. Run every `accepted-N.kept` it saves in the core
with `BIRD_KEPT_USE` and compare the test's last line with a run without kept code: a change the
prover accepts must make no difference.

Two traps. QEMU's default processor has longer vector registers than the handheld's and brings
them back from a second record after a fault. The core writes both, and `-cpu cortex-a53` gives
the handheld's kind. The solver's Python library is not safe from several threads, so `check.py`
uses one process for each program.

## On a handheld

Two kits ran on B on 2026-12-25, through the thread that owns the unit: `a53kept` times the
eight kinds of test work with and without kept code and needs no game, and `keptcount`
counts in real games with `BIRD_KEPT_COUNT`. What they found is in
[the page](../../../docs/KEPT_CODE.md#on-handheld-b). The packed kits were removed when the
experiment stopped. Their guide and B's raw numbers are in the project's shared files under
`kept-code/`.

To make a kit again: its scripts are in [kit](kit), `run.sh` and `read.py` for the timing,
`count.sh` and `count2.py` for the counting. The rest is built files (the two cores, the
kept code of the eight kinds) and the optimizer's own: its test disc, host and libraries,
and its `starts.py`, `quiet.sh` and `shadow.sh` for B's lab folder, which `count.sh` is
written for.

`BIRD_KEPT_COUNT`'s file, line by line: time slices ended and sampled, blocks, translations,
blocks translated again with the same or another result, how often the code area was emptied;
the work in translated code (samples times a block's instructions for one of the console's
cycles) with the loads and stores of the console's registers and the accesses to the game's
memory in it; the same work by what keeps a block out of kept code (`why 0` is nothing);
how blocks end; how much of the session before came back the same; translations and resets
every 4,194,304 time slices, about nine seconds of the game; and how many blocks make up half,
80, 90, 95 and 99% of the work.
