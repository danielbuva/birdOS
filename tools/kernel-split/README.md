# Query the [kernel split study](../../docs/KERNEL_SPLIT.md)

Python 3, no dependencies for queries. The full text tables are local analysis
results in the main checkout's ignored `kernel/work/kernel-split/`. Use `-d`
from another worktree. To regenerate, see below.

```sh
report=$HOME/birdOS/kernel/work/kernel-split
q=tools/kernel-split/query.py
python3 "$q" -d "$report" hit                    # every observed interval
python3 "$q" -d "$report" list 'panic|wdt|__SCK__'
python3 "$q" -d "$report" list @382968          # Image offset
python3 "$q" -d "$report" init                  # ordered slots and targets
python3 "$q" -d "$report" in '^gamepad_probe$' -e '^T'
python3 "$q" -d "$report" out '^ext4_init_fs$' -e '^P[.]BL'
python3 "$q" -d "$report" cross 'ext4|overlay|squash' -e '^P[.]alt'
python3 "$q" -d "$report" why '^ext4_fill_super$'
python3 -B tools/kernel-split/test_study.py
```

`inventory.tsv` covers every interval [start,end) at hex offsets from
`_text`. Columns after the offsets give the region, observed instruction
(I), read (R) or write (W), a root or first predecessor, the cost experiment
mask and all aliases. An offset is unique even if the name is repeated.
`edges.tsv` gives source interval, destination, evidence, site and target.
`P` is a proven encoding, `T` a trace witness, `A` an assumption.
`X` is a nonsequential PC transition, including returns and exceptions.
`dispatch` is the subset leaving a recognized BR or BLR site.
`cross` selects incoming edges from outside the chosen masks. `why`
returns one path, possibly through a table or a conservative root.
`*` expands to the remaining intervals. A wildcard is an absence of
proof. Never turn this inventory into a linker script.

`ran.txt` lists the names of the functions that ran in whole starts, `before-mount.txt` those before the first mount.
They are the lists for the split by function, where a miss waits instead of crashing.
`order.py` links a real kernel with the never-run functions last and weighs what stays in front.

## A failed read in a saved crash record

With `BIRD_LATE_WHY` or `BIRD_LATE_RECORD`, Linux records the card controller's
status when a read of late code fails. On a computer, use the saved dmesg
record, optionally with a copy of the crash memory from the same start.

```sh
python3 -B tools/kernel-split/read-trail.py dmesg-ramoops-0 --memory ram.raw
```

The sector and status belong to the failed transfer. A core can also read
ahead, so its last request only tells you which function it needed most
recently. Another core can ask for a different block before the failure is
recorded. The clock's last address then belongs to that other request.

The crash collector removes the first line of the record. The reader
accounts for that when it compares the two copies. A cleared memory header
can leave old text behind. Use that text only to check a filed record.

## Build version A

An experiment, in no build ([what it does](../../docs/KERNEL_SPLIT.md#version-a-as-built)). LINUX is a tree made by `kernel.sh` with `late_archive` and `kernel_split` on, with or without `nameless`, and
compiled with `KCFLAGS=-ffunction-sections`. Needs pyelftools, zstd and the compiler's binutils.

```sh
S=tools/kernel-split
python3 -B $S/order.py LINUX LINKED none timed         # links, and weighs both
python3 -B $S/audit-settled.py LINKED/timed/vmlinux    # check the patch sites and the code that brings in a block
python3 -B $S/split.py LINKED/timed ARCHIVE OUT        # Image, KERNEL and the archive with the late code behind it
python3 -B $S/split.py --join OTHER_ARCHIVE OUT/late-code FILE    # the same late code behind another archive
python3 -B $S/split.py --second BASE LINKED/timed FIRST OUT      # BASE among the late code (docs/KERNEL_SPLIT.md#the-archive-in-two)
python3 -B $S/second.py FIRST BASE                     # may BASE be laid over FIRST?
```

The selector needs `bird.unfinished=1 bird.archive=late` like any late archive. The kernel's log says how many blocks came, who had to wait and for which address.

**Instructions that Linux changes.** In `timed`, a function with a static key, an alternative or a runtime constant can arrive late.
Linux keeps a change to a missing word until it puts that block in place. A change after that uses the normal text patcher.
The [audit](audit-settled.py) checks the linked calls from the writers and from `bring()`, the supported alternatives, and room
for every late word to change at once. It still rejects any change in `bird_fixed`, the dictionary in front.
The test kernel switches a key three times before its block can arrive, runs the changed function, switches it back and runs it again.

**Tables behind writable pointers.** A named writable object stays in front. Its read-only tables can arrive with the first
function that names the object, including the one that registers a driver. Any reader in front keeps them in front too.
The audit follows the linked references back through these objects and checks the early parameter pointers.
It checks tables and cold code on both sides of `bird_middle_end`. Neither part is safe for a reader in front.
Keep `vmlinux.map` beside `vmlinux` for the audit. The map and the retained relocations stay on the build host.

**One file at a time.** Keep Linux's `vmlinux.a` and the objects it names in LINUX. For its own link, `order.py`
runs GNU ld with `-r --unique=.rodata --unique=.rodata.str1.*` in that archive's order. It checks the sections against
the file list in the link map. A late section gets a unique place even if another file has a section of the same name.
A string used in several files may now have more than one copy.

**Cold code.** A section named `.text.unlikely.NAME` can hold a whole function. Move it only when a late caller
can reach it and all references come from other late sections. Keep the card, decompression, error reporting,
crash log and arm64 entry paths in front. The audit checks the linked references to each moved cold section.
The shared assembly section `.text` stays intact.

**A start that ends itself.** `BIRD_LATE_WHY` keeps Linux's reason in the clock's words, but moves the functions. `exchanged.S` does it in a
finished kernel with 34 instructions put in place of others, for a fault that may hang on where things lie.

**The middle part.** With `--middle`, `order.py` leaves out what a start runs between Linux's own maps and its other cores too, and `split.py` writes it to `middle`
for the front of the archive's file ([docs/KERNEL_SPLIT.md](../../docs/KERNEL_SPLIT.md#while-linux-starts)). `middle.py FILE` says what such a file holds.

Three experiments are off in the kernel recipe.

- `onward_order` passes `--onward` to `order.py` for the native
  [continuation](../system/early-onward.c). Include the calls that put
  the readers in one process group and those that wait for the menu
  click program to start. Put them with the code for the first mount
  unless used earlier. Check starts with clicks both on and off.
  When off, the native program skips the second group of calls.
- `middle_tables` passes `--middle-tables` to the linker tool. It can move a
  read-only table with its first reader after the first 64 KiB of middle
  code. Every other reader must already be in the middle or later. Early,
  writable and unaccounted references keep the table in front. Run
  `audit-settled.py` on the resulting link before using it.
- `first_blocks_ready` gives each of the first two independently packed
  blocks a completion. The worker can wait for it only if the block is in
  the prefix checked before the driver starts. A core that faults on the
  block can still unpack it immediately. See the [ordering check](model/README.md#waking-the-first-two-workers).

**The list of a new kernel.** Start it once in the emulator with a whole card and the plugin, and add what is printed until nothing is:

```sh
gcc -O2 -shared -fPIC -I"$Q/include/qemu" $(pkg-config --cflags glib-2.0) $S/first.c -o "$D/first.so"
qemu-system-aarch64 ... -plugin "$D/first.so,out=$D/first"
python3 -B $S/needed.py LINKED/timed/vmlinux "$D/first" >> $S/before-mount.txt
```

With `--all` it prints the functions in front too. That is how a list for a new kernel begins.

Keep `vmlinux.files` from that link beside `vmlinux`. The partial link keeps each file's function sections separate.
This table gives their final address ranges and object paths. Both `needed.py` and `used.py --names` can then tell
`access_ok@fs/exec.o` from `access_ok@fs/namespace.o`. Without the table they print bare names.
A bare name covers every copy **at that point in the list**. Seeing a name later in a start does not put all its
copies in front. The table stays on the build host.

`before-mount.txt` stands in the order of first use, so a new name belongs where its turn is and not at the end. The line `# From here on the late code is there in time.` divides it: what is above stays in front.
Between it and the next line, `# From here on handheld-ran.txt has the order.`, stands what every start runs first of the late code, in this order.
A file's start code (`__init`) isn't named anywhere: `order.py` puts it in front of what runs next.
An entry after the second line that has no match in the handheld list takes the turn of the next known
calls in that list. This also covers a driver that releases resources to retry its probe later.

The first part of `verbose-ran.txt` keeps the console and fault paths in front. Its last part records a whole start
up to the first mount. A name there stays in front unless the ordered list puts it later. The code that serves
a miss always stays in front. An instruction that Linux patches in a later function is no evidence that the
function calls anything early. Keep following time-sensitive calls from early functions and callbacks.

A handheld says where the line belongs. A kernel compiled with `-DBIRD_LATE_RECORD` (`bird-late.o`, `sunxi-mmc.o` and `entry-common.o`) logs when each block was there and when each late function was used first,
and `used.py LINKED/timed LOG` puts names to it. The scheduler, timers and what else depends on the
moment need no names, `order.py` finds them (`MOMENT`).

`handheld-ran.txt` lists every late function that a handheld used in its first ten seconds, in the order of first use, from the same
records. It decides which late code comes first. Two lines divide it: what is above the first was used before the card was, and
what is above the second before the applications were ready. The card's driver begins when that much is there, and Linux reads the rest itself.
A new list from the logs of clean starts, with both moments in ms of Linux's clock. The first has to be behind the moment when the small `/init` reads the second archive.
What the older list has sooner stays that soon:

```sh
python3 -B $S/used.py --names=95,300 --and=$S/handheld-ran.txt LINKED/timed LOG...
```

The header is written by hand. A function that a handheld needs before the first mount belongs into `before-mount.txt` too, beside the ones it ran with.

`handheld-cases.txt` adds what no recording shows, because it is a start from memory: the power chip rings after the Power button, clocks and supplies stand elsewhere after a restart.
Each group stands behind the function in its `after` line. After the first starts of an installed build, one from switched off and one after a restart, read its `bird-late: missed` lines
and put what is missing there, with what it calls. A function that Linux only reaches through a table or an interrupt shows in no recording until it happens.

**Its tests** need the same tree compiled with `-DBIRD_LATE_TEST` too: `SPLIT=LINKED/timed python3 -B tools/cloud/check-bird-boot.py ...`.
With `IN_TWO=1` as well the early archive is in two.
`test_split.py`, `test_audit_settled.py` and `test_waits.py` check the tools.

## Who waits for whom

`look.patch` goes on top of the tree that [kernel.sh](../system/kernel.sh) makes with the split. A trial kernel with it keeps, from the first switch on, each switch and each wake on all four cores, the
initcalls, the interrupts, what the card and the loop devices were asked for, and when each block arrived and was put
in place. Both the first reads and Linux's remaining reads report arrival after checking the block.
Each core stops at 10,240 events of 32 bytes. Read `/proc/bird-look` as root on the trial kernel.
The buffer and probes change the cost of a start. Use them to explain a wait and repeat the comparison without
them for elapsed times. Ordinary builds include neither.

```sh
python3 -B $S/waits.py LINKED/timed/vmlinux LOOK              # backward from the menu's first turn: who held it up, who held that up
python3 -B $S/waits.py LINKED/timed/vmlinux LOOK --ready=1    # everybody who could have run and got no core for over 1 ms, and who had it
python3 -B $S/waits.py LINKED/timed/vmlinux LOOK --disk=90,140   # each request of a disk between these two ms, how long it took and who had asked for it
```

## Repeat on the host

Use the exact inputs in the study. They are build 16's, whose signed
folder is no longer kept on the Mac: to repeat the study, build `d003cf2e` again
with [release.sh](../system/README.md) and point `B` and `7zz` at the result. For a
newer build, use its own files and expect new digests. The trace plugin has fixed addresses
including the launcher marker. Check both digests before using it. Use
the H700 patch from `185ce57` on QEMU 8.2.2 as in
[boot order](../cloud/README.md#boot-order-guest), with `--enable-plugins`.
Here Q is its source directory, D a new temporary directory, and the
following commands run at the repository root on macOS. The plugin assumes
single-threaded TCG and four virtual CPUs. It stops the emulator at the
success path after the marker close. A different launcher may never stop.

```sh
W=$HOME/birdOS/kernel/work/release-main
K=$W/kernel-rng/kernel
B=BUILD16/boot      # its signed folder
S=tools/kernel-split
clang -O2 -fvisibility=hidden -dynamiclib -undefined dynamic_lookup \
  -I"$Q/include/qemu" "$S/trace.c" -o "$D/trace.dylib"
mkfile -n 256m "$D/card"
for i in 1 5 40; do
  for panel in '' -v2-panel; do
    H700_SLOW=$i H700_PANEL="$D/$i$panel.panel" \
      "$Q/build/qemu-system-aarch64" -M h700 -m 2G -display none -monitor none \
      -serial "file:$D/$i$panel.log" -accel tcg,thread=single -icount shift=0 \
      -kernel "$K/Image" -initrd "$B/bird-initramfs.cpio.gz" \
      -dtb "$K/sun50i-h700-anbernic-rg34xx-sp$panel.dtb" \
      -append "$(sed -n 's/^  APPEND //p' "$B/extlinux/extlinux.conf")" \
      -drive "if=sd,index=0,format=raw,file=$D/card" -plugin "$D/trace.dylib" \
      > "$D/guest$i$panel.trace"
  done
done
python3 -B "$S/study.py" "$K" "$D/report" "$D"/guest*.trace
# For pack.py only, use pyelftools, 7-Zip and zstd 1.5.7.
7zz e -tsquashfs BUILD16/runtime/ROCKNIX-SYSTEM '-ir!*.ko' -o"$D/mod"
python3 -B "$S/pack.py" "$K" "$D/mod" "$D/report"
```

The plugin records unique instruction offsets, memory access endpoints
(including physical aliases), and nonsequential transitions per CPU into
a shared set. The reports merge runs and keep a witness per interval pair
and kind, retaining each relative table record and every recognized
indirect site. No ordering across CPUs or count of executions is implied.
The packer works on temporary byte arrays and emits counts only.
