# bird-boot

birdOS's own step between BL31 and Linux, for the RG34XX-SP only. It is
meant to take U-Boot proper's place at `0x4a000000`. U-Boot stays behind it
on the card and starts whenever bird-boot meets something it does not know.

**The next loader file is `da698e313fec`,** in two parts, on no unit ([its state](../../docs/LOADER_LOCK.md), [its paths](../../docs/LOADER_PATHS.md)). `43ded73e` ([below](#the-second-loader-file)) is dropped.
**State: on A for trial**, since 2026-12-24, in the loader file `1c9d2aa6` built from `5939d035` ([below](#on-a)).
B, C and new cards keep `fe50103b`. Every other card and every other file needs the owner's typed yes.
What came after `5939d035` has only run on the [emulated board](../../tools/cloud/README.md#boot-order-guest).

### On A

2026-12-24, build 18, written over USB and read back before and after the starts. No failed service, no crash
record, every shutdown finished cleanly, and the owner saw nothing new on the screen. Linux's start is on the loader's counter, the rest is kernel time.

| | Linux starts | Menu | Applications |
| --- | ---: | ---: | ---: |
| Restart with Loader 2 (n=10, build 15; 459.5 with build 18, n=1) | 461.5 ms (461.2 to 461.6) | | |
| Restart (n=8 after a dropped first) | 368.8 ms (368.8 to 368.9) | 130 (128 to 131) | 480 (470 to 480) |
| Switched on, Loader 2 (n=1, build 15) | 479.5 ms | | |
| Switched on after a real power-off (n=3) | 387.1 to 391.5 ms | 130 to 131 | 480 to 490 |

So Linux starts 91 to 93 ms sooner, and the menu is usable about 499 ms after the counter's start on a restart (a sum).
bird-boot started Linux every time. The first stage's shorter wait for the power chip (5 µs, not 2 ms) and its
check that a read reached RAM also ran on a unit for the first time. The way back is Loader 2: over USB while A
starts, otherwise with the card in a reader. **Open:** a fall back to U-Boot from the card.

## What it does

81 KiB, against 393 KiB for U-Boot proper with its tree.

1. Caches and MMU on, with a page table that is part of the image.
2. Power light, the count of unfinished starts and the 16 s watchdog. The CPU's
   voltage goes up while the card sends the device tree, the clock follows.
3. Files. The first stage has just read this program, so the card is
   selected, on four lines at 50 MHz. The first command is a read. There is no
   second identification.
4. `/extlinux/extlinux.conf`, the device tree, then the kernel and the early
   archive by DMA. The [panel](../uboot-fast/panel/README.md)'s wake begins with the device
   tree, or in a `START` that also knows zstd kernels once the kernel's read is running. During that read the tree gets the
   memory size, the arguments, the early archive's place, and room for the
   panel's mark and the timing reports `bird-bench.py` reads. Then the CPU
   unpacks the zstd kernel as it arrives.
5. The mark and the reports are filled in, in place. A panel that is not
   awake loses its mark, and Linux starts it as before.
6. A last look for a bus error, caches written back and off, then Linux at EL2.

## Leaving while the archive still arrives

**On for build 25 (`late_archive=1` and both words in [extlinux.conf](../rocknix/stock-root/extlinux.conf)). It needs the next loader file. A loader before it, like the
one on A built from `5939d035`, waits itself, and then everything is as before.** The card's
controller needs no processor once it has its list. So bird-boot can start the early archive's read, finish the kernel
beside it and jump. The archive's 35 ms then pass while Linux starts, which looks at it only 60 ms in. The idea
comes from the [loader study](../../docs/LOADER_STUDY.md#1-the-card-runs-on-across-the-jump).

- **It happens only if the selector says `bird.unfinished=1` and `bird.archive=late`**, and the archive is one piece on
  the card. Otherwise bird-boot waits as before. A build may say the second word only if its kernel has
  [`late-archive.patch`](../../tools/system/late-archive.patch) (`late_archive=1` in `kernel.sh`), because an older kernel
  would unpack what isn't there yet.
- **bird-boot** puts the controller's list behind the archive, in memory the tree reserves, and says in
  `bird,late-archive` how many bytes come. It waits until the card has accepted the command and looks for errors once more before the jump.
  A [split kernel](../../docs/KERNEL_SPLIT.md#the-cards-driver-before-the-last-byte) (in no build) can leave the archive file's end to Linux: the last eight bytes of KERNEL's header say how much, and
  bird-boot obeys only with the boot ROM's own card session.
- **Linux** waits before it unpacks, checks what bird-boot checks (controller, card, every piece's last word) and drops
  stale cache lines. The card's driver waits for the same point, because it resets the controller.
- **Nobody in Linux uses the card's clock yet**, and Linux switches unused clocks off late in its driver starts. One step before
  that waits for the archive too, so this doesn't depend on `boot-order.patch`.
- **A failed read** restarts the unit from Linux after 3 s in which nothing new arrived, with nothing mounted. Linux first tells the card to stop
  sending. The count is still there, so U-Boot starts next. The restart needs a BL31 with `restart-bl31`, as Loader 2 has it.
- **Emulated board, with all of build 19's kernel cuts on:** Linux waited and got a whole archive. An archive in pieces is not
  left behind. A lost archive, a card that stops after the jump, and a restart while the card still sends all lead to U-Boot.
  The real `/init`, menu and release check start this way too, with BIRD as folder and as pack, and with both lines
  ([check-two-lines.py](../../tools/cloud/check-two-lines.py) `--late`). Without the clock's step or without the stop the check fails.
- **With build 25's kernel and the loader file it waits for (2026-12-27):** all 97 kinds of emulated starts that apply to it end as they
  should ([check-bird-boot.py](../../tools/cloud/check-bird-boot.py), `TWO_PARTS=1`), those with a broken late read five times or more.
- **It can't show** what a real cache holds, how the boot ROM takes a card that is still sending, or whether Linux's clock
  driver disturbs a running read. By source that driver writes MMC0's PLL the values it already has.
- **On A from memory (M, 2026-12-25, 28 of 28 starts clean, medians in ms).** Linux found the archive complete each time and lost 0.1 ms on
  looking. Menu, storage and applications by Linux's own clock didn't change. No card error, every card check clean, three memory tests without an error:

| First instruction to the menu | bird-boot waits | Linux waits | Sooner |
| --- | ---: | ---: | ---: |
| Kernel in zstd (5 and 5) | 366.4 (365.1 to 370.2) | **337.7** (336.5 to 340.2) | 29 |
| Two halves (8 and 8) | 335.8 (332.9 to 343.9) | **302.9** (300.7 to 312.1) | 33 |

- **The count** is cleared by `bird-ready`, once applications are ready (again by `bird-crashlog`, some seconds later). `bird-init` clears it at every ordered stop. Whoever cuts the power before that gets one start through U-Boot, which clears it.

### A card that was still sending

**Passed on A, 2026-12-25, three of three:** back in its own build by itself after 23 s, first stage entered at 27.6 ms as after an ordinary
restart (27.8), card found as always, no card error, card checks clean. A restart normally takes half a second, and by then the card
has finished. Only a watchdog that ends a hanging start can cut a read in the middle, and then
the boot ROM has to read that card. [card-cut.c](check/card-cut.c) makes this happen: it is the whole early archive of one trial,
reads without a pause, writes nothing and mounts nothing.

```sh
trial.py BOOT PAYLOAD OUT --hang --initrd card-cut.cpio.gz --append "rdinit=/none panic=0"
```

**What it can't show:** the unit keeps nothing of the hung moment. That the card was sending at that instant rests on the emulator (4 of 4
restarts) and on how the program reads. One card was tried. If a boot ROM ever can't read such a card, the unit stays dark until the reset button is pressed.

### Before a loader file goes out with it

Its starts from the card on A. A build without the words, also after going back, starts as before.

## Differences from U-Boot at the jump

Found by [the map of both](../../docs/LOADER_WEB.md#bird-boot) and judged one by one.
None is a fault in what Linux gets. The kernel and its arguments are the same.

| Difference | Verdict |
|---|---|
| All interrupts masked (DAIF 0x3c0, U-Boot 0x2c0) | **Intended.** Linux's [boot rules](https://www.kernel.org/doc/html/latest/arch/arm64/booting.html) ask for all four, U-Boot leaves one open. But a bus error that is reported late then stays unseen until Linux dies of it, so bird-boot now looks for one first and restarts into U-Boot. **No test has caused such an error yet** |
| Processor controls for EL2 left as BL31 set them | Harmless. Linux writes them itself, and bird-boot uses no floating point |
| Early archive at 0x4f900000, not 0x4ff00000 | Intended. It ends below the device tree, inside the window Linux asks for |
| Card controller's control register 0, not 0x80000000 | Harmless. Linux resets the controller, and so does U-Boot when it takes over |
| Panel awake, with its pins, mark and supply set | Intended. An older kernel ignores the mark and starts the panel itself |
| No `u-boot,version`, some reports missing, tree packed | Harmless. `bird-bench.py` copes |
| BL31 gets a small tree without most devices | Intended, it still finds the power chip. **Turning off with it is untried on a handheld** and belongs in the first trial from the card |
| The memory size is tested at two addresses, not read | Intended. Anything but 2 GiB goes to U-Boot |

## A new build that hangs

**Written, in no loader file, and no build arms it.** It does nothing on a card until an updater writes the word.
The design around it, with the updater's and Linux's parts, is in [LOADER_SAFETY](../../docs/LOADER_SAFETY.md).

During an update `extlinux.conf` keeps naming the old build and `/extlinux/trial.conf` names the new one. One RTC word
(`0x0700011c`, which survives a restart) leads there once. `trial_step()` in [step.c](step.c) moves it on:

| The word at a start | This start | Kept for the next |
| --- | --- | --- |
| Armed (`BTR1`, written by the updater) | `trial.conf`, so the new build, whatever the count says. If its files are missing, damaged or unknown: a restart, never U-Boot | tried |
| Tried (`BTR2`): the start after the try | `extlinux.conf`, and a count the try left is not held against it | failed |
| Failed (`BTR0`) or anything else | as without a trial | unchanged |

A word that does not take the change is no trial. If the selector a start wants is gone, empty or speaks of no kernel at all, it takes the other one. In two parts, a `START` that is missing or damaged leads once to the build in `/extlinux/spare.conf`, before U-Boot ([rules](../../docs/LOADER_LOCK.md)). Nothing writes that file yet.
Nothing is written to the card. An ordinary start pays one register read.

Passed on the emulated board with build 19's kernel: a new build that starts, one that hangs, one whose kernel is damaged, a try
that did not end, with and without its count, both builds failing, no second selector and no first one. **Open:** on a unit.

## When U-Boot starts instead

| What bird-boot finds | What happens |
|---|---|
| A start before this one did not finish | U-Boot at once, which counts on and starts in its safe mode |
| An LZ4 kernel, a selector in another form, a card that is not our FAT32, a file in more than 64 pieces, not 2 GiB of RAM | U-Boot at once, as a first try |
| A kernel that fails its checksum, has none, or is not an Image we know | U-Boot at once, as a first try |
| A read error, an error the card reports, data that never reached RAM, or no data for 1.5 s | Restart by the watchdog, then U-Boot in its safe mode |
| An exception in bird-boot | The same |
| U-Boot's own copy damaged | Restart, at most twice, then the light blinks for a minute and the handheld switches off |
| Linux hangs before it says it runs | With `bird.unfinished=1` in the selector's arguments: restart by the watchdog, then U-Boot in its safe mode, which leaves the count too ([count](../uboot-fast/jump/patches/count.patch)). After three such starts the spare build, or U-Boot twice more, then the light. Without the word: bird-boot again |

The word `bird.unfinished=1` means: this build's Linux clears the count itself.
`bird-ready` does, once the applications are ready. Builds from 22 on have the word.
On A from memory (2026-12-25, one start each): a restart as soon as applications are ready leads to U-Boot with build 20's programs and to bird-boot with
the ones for build 22, a Linux that hangs before the mount leads to U-Boot after the watchdog, and the start after that comes from bird-boot again.
It has to come with the first loader that holds bird-boot. A build without it (15 and 16) works as before.
Until Linux's own driver takes the watchdog, a hang restarts. After that it doesn't, with either loader.

U-Boot is read the way the first stage reads, without DMA, and its CRC-32 is
compared first. SPL and BL31 run earlier and are not covered.

## Files

`start.S` the first and last instructions. `lock.c` counts, reads the selector and hands over, by the rules in `step.c`. `boot.c` the order of all the rest.
`go.c` the jump. `agreement.h` what the two know of each other.
`card.c` the controller. `files.c` FAT32, read only: the kernel and the archive lie behind each other on a card, also with both kernels (`laid()` in offline.py), so one command brings both of their chains. `choice.c` the selector.
`unpack.c` zstd during the read, and `branch.h` with `branch.py`
for the smaller kernel file. `cpu.c` 1416 MHz. `lib.c`, `compat.h` what
zstd, xxhash and libfdt need. Those three come from the pinned U-Boot
archive at build time and keep their licenses. The rest is ours.

## Build and test

```sh
kernel/bird-boot/build.sh UBOOT_TGZ UBOOT_BIN UBOOT_SECTOR DIRECTORY
./run-host-tests.sh bird-boot
tools/cloud/check-bird-boot.py QEMU UBOOT_DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_DTB
```

The host test reads real FAT32 cards, whole, scattered and with 4,000 random
damages. The emulated check has twenty-seven starts: ten that bird-boot
finishes, fourteen that U-Boot finishes and three where nothing can start.
`ONLY=REGEX` picks some of them. Emulated times say nothing about speed. Don't run more than three at once on four
CPUs: the emulated panel tells a command from a register by a pause of 3 ms, and a slow host makes it report a fault (seen once).

The workarounds for the Cortex-A53's errata 835769 and 843419 are on. [B's chip has both repaired](../../docs/CORTEX_A53.md#its-known-faults), so our units
should not need them. They stay because a loader has to be right on every batch and they cost 10 of 25,031 instructions and no byte.

## The instruction cache at the jump

BL31 enters with it off, and Linux used to be entered the same way. Now `start.S` switches it on after the first lines are written
back, `leave()` keeps it on while it cleans the data caches, then empties it and leaves it on for Linux. Linux's `booting.rst`
allows that as long as nothing old is in it. For U-Boot it goes off before the cleaning,
because U-Boot is moved over this program.
By count, about 120,000 instructions in `leave()` and Linux's first 29,600 no longer come from RAM one line at a time.
**Expected 1.5 to 2 ms, not measured.** The emulator has no caches. All its starts pass. In `da698e313fec`, on no unit.

## A smaller kernel file

`branch.py IMAGE OUT` rewrites calls (BL) and page addresses (ADRP) from distances to
places, so repeated calls to one function become repeated words. zstd's file of the
same Image falls from 5,929,573 to 5,567,245 bytes, about 15 ms less reading at 23.8 MB/s
(estimate). bird-boot undoes it block by block (`branch.h`) while it waits for the card.
xz has the same idea as its ARM64 filter. This code is our own.

Such a file starts with `MARK`, 16 bytes in front of the zstd frame. bird-boot reads it. **U-Boot refuses it**, also the one
behind bird-boot, unless that was built with [small-kernel](#u-boot-and-the-smaller-files). It starts Linux on the emulated board.
Its time on a unit is unknown.

## Two halves on two cores

`pair.py BROTLI_TGZ IMAGE OUT` packs a kernel as two Brotli pieces of about equal packed size. Main's kernel falls from
5,564,316 to about 5,122,000 bytes, today's smaller one from 5,493,837 to 4,724,010. Brotli needs 1.5 times zstd's instructions, more than one core can
hide behind the card, so core 1 takes the second half ([numbers from A](../../docs/BOOT_TECHNIQUES.md#brotli)). **The menu 25 ms sooner on A from memory
(2026-12-25). On for build 26,** whose kernel falls from 4,011,475 to 3,443,600 bytes: 24 ms less reading (estimate). [kernel.sh](../../tools/system/kernel.sh) (`held_core=1`)
packs it, unpacks it again and compares. The loaders before `87feeab5` can't start it, so offline.py names none of them in such a build.

- **In the file:** a 64-byte header, then turns of 64 KiB, first half, second half, so both cores work from the first bytes on.
  Each packed half has its own XXH64, which also covers the header's first 32 bytes.
- **Cut so that both cores finish together:** the second half's last turn is the last thing the card sends, so with equal halves core 1 finished about 4 ms
  after core 0. The first half was 48 KB larger then. **On A done 3.1 to 3.3 instead of 4.9 to 5.2 ms after the last byte** (M, 2026-12-25, five runs of 200 rounds each in turn, 0 wrong).
  The size of the cut comes from each 2 KB's decoding time on a computer, replayed at the card's speed. Turns of 16 KB would take less
  than 1 ms more, even with a cut of their own, and need another loader file. It counts only when Linux doesn't wait for the archive.
  A split kernel's first part is so small that the unpacking is the limit as often as the card. 48 KB left the second core 2.5 to 3 ms behind the first (E), so it is
  96 KB since 2026-12-28: both done 1.1 to 1.3 ms sooner (E, the decoder's work counted for the Cortex-A53).
- **Build:** `BROTLI_TGZ=ARCHIVE build.sh ...` adds `pair.c` and the decoder of Brotli 1.1.0 (MIT), pinned by its digest in `build.sh`, without its
  built-in word list. The program grows from 82,760 to 124,488 bytes. Without the variable nothing of it is built in. A kernel in
  zstd starts with the same loader. A build whose own kernel is two halves needs no zstd: `HALVES_ONLY=1` leaves it out of `START`, 70 instead of 117 KB
  ([start.sh](../../tools/system/start.sh), `halves=1`). card.py refuses a `START` and a `KERNEL` of different kinds.
- **A middle part** (`MIDDLE=1`, off): the second core goes on after its half with what Linux runs a few ms later, while the first one already starts Linux
  ([While Linux starts](../../docs/KERNEL_SPLIT.md#while-linux-starts)). 2.6 KB more in `START`. Without the option nothing of it is built in.
- **The second core** is switched on once, through BL31 (`CPU_ON`). It decodes, then waits with its caches and MMU off in a page of its own,
  `bird,held-core` in Linux's tree. Linux takes it from that page, with `held_core=1` in
  [kernel.sh](../../tools/system/kernel.sh). `pair.py` refuses a kernel without it.
- **If core 1 doesn't come,** core 0 does both halves, later but right. A core that comes even later finds its half taken
  and only waits ([below](#between-the-two-cores)).
- **A damaged half** restarts, as a damaged zstd kernel does, and like with that one nothing starts after the second restart.
- The emulated check tests it when `BROTLI_TGZ` is set: five good starts with all four cores in Linux, one of them after [many rounds](#many-rounds-before-a-loader-file), a
  core that never comes (Linux runs on three), one that comes too late (Linux gets all four) and four kinds of damage. The
  emulator has no caches, so the cache work between the cores is only reviewed.

### Brotli's own loop

[brotli.patch](brotli.patch) (MIT, like Brotli) gives the decoder one more loop for usual commands: insert some bytes, copy some from earlier.
The original keeps its place in memory, asks for input before every symbol and makes several calls for each command. The loop keeps all of it in registers and refills
once for many symbols. A copy waits until the next command's symbols are read, because its source is often still in memory. Everything rare, such as the end of a block, of the
window or of the input, goes back to the original code at the place where it stands. The output and every refusal stay the same.

`BROTLI_TGZ=ARCHIVE kernel/rocknix/tests/test-brotli-patch.py [ROUNDS [SEED]]` compares both decoders on whole and damaged files, with a guard
around every buffer. Five faults put in on purpose were all found within 61 files. [Times from B](../../docs/BOOT_TECHNIQUES.md#brotli).

### Halves that unpack sooner

Off (`zstd_halves` in [kernel.sh](../../tools/system/kernel.sh), and [start.sh](../../tools/system/start.sh) follows it) until build 38. With the card at 3.3 V the reading is the limit, so the smaller Brotli halves are right.
At 1.8 V the card is quicker than Brotli. `pair.py zstd IMAGE OUT` packs the same file with zstd halves, and
`HALVES_ONLY=1 ZSTD_HALVES=LINUX build.sh ...` builds the `START` that reads them, with the decoder of that Linux tree and its loops for this processor
([zstd-registers.patch](../../tools/system/zstd-registers.patch)).

| First part of the split kernel | Brotli | zstd |
| --- | ---: | ---: |
| `KERNEL`, bytes (M) | 694,350 | 755,921 |
| `START`, bytes (M) | 70,472 | 67,272 |
| Both halves done after the kernel's first byte, 43 KB a ms (E) | 25.5 | 19.2 |
| The same, 62 KB a ms (E) | 24.8 | 15.3 |

- The estimates count the decoder's instructions with our model of the Cortex-A53, times what it was off on a handheld, and replay them at the card's speed.
  Two cores and the card share the memory in a real start, so both columns may take longer there.
- zstd wants a whole block in one piece, so one that lies across two turns is copied together first. It looks back at what it wrote, and that is still the packed form of the calls,
  so each block goes to memory of its own and from there, still in the cache, to its place in the Image.
- Both cores should have the same work here, so the first half packs to 128 KB more than the second.
- The loop that [reads ahead](../../tools/system/zstd-ahead.patch) is left out: its blocks are packed against code far away, these mostly against their neighbors (7% more work, E).
- **What it takes away:** the U-Boot in the loader reads Brotli halves and can start such a build after a failed start, but not one with zstd halves.
  So `START` is marked as the only one that can (`START_ALONE`) and tries again itself. After three failed starts the loader takes the spare build. Without one it takes a computer.
- Neither kind of `START` starts the other kind of `KERNEL`, and card.py refuses to put them on one card.

### Many frames on four cores

Off (`FOUR_CORES=1`, with `ZSTD_HALVES` and `MIDDLE`), emulator only. With the card at 1.8 V the unpacking is the limit, and two cores of four stand by.
`pair.py frames IMAGE OUT` packs each 64 KiB of the Image as a zstd frame of its own, and `split.py --halves frames` does the same with the middle part.
[frames.c](frames.c) takes the place of `pair.c`.

- **No core has a share of its own.** Each takes the next frame whose bytes have come. A core that comes late or never costs only its help, and the first core can do it all.
- **Right into the Image:** a frame knows nothing outside its own 64 KiB, so its calls can be undone in place once it is whole. No copy is left.
- **What it costs:** the first part of the split kernel packs to 486,186 instead of 462,685 bytes, because each frame begins without a memory. `START` has 1.6 KB more.
- **What it brings:** the jump 5 ms sooner at 1.8 V (E, the decoder's work counted for the Cortex-A53 and replayed at the card's speed). Four cores share the memory with the card's controller, which the count doesn't know.
- **The sum** is of each frame's packed bytes, checked right before it is unpacked. One over the header and the list comes first.
- **Each helper has a page of its own,** `PEN` and the two behind it, and `bird,held-core` names each core with its page. Linux takes them from there one by one
  ([held-core.patch](../../tools/system/held-core.patch)). A kernel with that patch still starts with one helper.
- **After the kernel** the three helpers go on with the middle part's frames. Linux is told how much stands there without a gap in front.
- **Who waits for whom** is as [between two cores](#between-the-two-cores), once for each helper. A helper that came and doesn't end within 1 s restarts the handheld.
- **What it takes away** is what zstd halves take away. Neither `START` starts the other's `KERNEL`: the header's mark is `arm64-f` instead of `arm64-2`.
- Tested on the emulated board at both card speeds: good starts, every damaged part, and one, two or three helpers that never come.

### Both kernels in one build

On for build 38. `both_kernels` in [kernel.sh](../../tools/system/kernel.sh) makes them, and start.sh and card.py go by it (`BESIDE=1` for `START`). A handheld takes such an update from build 37 on: the updaters before it don't know `FAST` (offline.py). A `KERNEL` with zstd halves or in two parts is one that only `START` can start, so a card with nothing else on it has no other way after a failed start.
With `BESIDE=1` a build has two kernels of the same source, and one start archive for both:

| File | What it is | Who starts it |
| --- | --- | --- |
| `KERNEL`, named by the selector | the whole kernel, one zstd frame with a checksum, with the archive's second part inside | `START`, or U-Boot |
| `FAST`, beside it | the split kernel | `START` |

- **Any start that doesn't end leads to the whole kernel.** `START` isn't marked as the only one that can, so by the locked part's rules one unfinished start is enough, and U-Boot reads the card slowly at 3.3 V.
- **No `FAST`, or one that `START` can't read:** U-Boot takes over at once, without a restart, as long as the card was not yet asked for 1.8 V. After that it is a restart.
- **`START` starts the whole one itself, at 3.3 V,** when the word below says so. In a new build's one try, and for a spare build, it never leaves it to U-Boot, which reads only the first selector.
- **A spare build always starts its whole kernel.** It runs because the other build failed.
- **The archive's file is the split kernel's.** The whole one leaves out what only the other needs: the middle part in front and the late code at the end (`both-kernels.patch`). It has the second part of the
  archive inside, so late code that is damaged on the card can't stop it.
- **For the whole one `START` reads only the archive itself,** about 4 MB less than the file. `FAST`'s head says where the archive lies in it, and `START` compares that with the archive's own marks. If anything doesn't fit, or `FAST` is
  gone, it reads the whole file, as U-Boot always does.
- **Which one runs:** `/chosen/bird,boot-form` in Linux's device tree says `fast` or `whole`. U-Boot leaves it out. `bird,card-mhz` is there if the card went to 1.8 V.

#### The word

The clock chip's fourth word, `0x0700010c`, says which of the two `START` takes. It outlasts restarts and switching off. The three upper bytes are the name of the build that wrote it: FNV-1a (32 bits) of the
value of `bird_release=` in the selector, with its lowest byte cut off. The lowest byte is the state:

| State | Meaning | `START` takes | It ends well | It doesn't end | Another build begins at |
| --- | --- | --- | --- | --- | --- |
| `00` | nothing known | fast, 1.8 V if the selector asks | stays | `01` | `00` |
| `01` | the fast one failed last time | the same | `00` | `10` | `00` |
| `10` to `19` | so many good slow starts in a row | whole | one more | `1f` | `10` |
| `1a` | ten of them | writes `21`, then fast at 3.3 V: the one try | `30` | `20` | `10` |
| `1f` | the whole one failed last time | whole | `11` | `40` | `10` |
| `20` | the whole one for good | whole | stays | `2f` | `10` |
| `21` | the try is under way, or was cut off before it began | whole | `20` | `20` | `10` |
| `2f` | as `20`, and it failed last time | whole | `20` | `40` | `10` |
| `30` | the try went well | fast at 3.3 V | stays | `31` | `30` |
| `31` | as `30`, and it failed last time | the same | `30` | `20` | `30` |
| `40` | `START` can't start the whole one either | leaves it to U-Boot | stays | stays | `1f` |
| `50` | from the updater: a second try, now with the whole one | whole | `11` | `1f` | |
| `51` | the same, and the old build is at `30` | whole | `11` | `1f` | |

- **"Ends well" is applications ready.** `bird-ready` moves the word on then ([bird-unfinished.h](../../tools/system/bird-unfinished.h)). After a start that didn't end, the next one that does writes the column after it. A start
  that ends in order before applications are ready leaves its own result open. If `START` ran the fast kernel for this build's one try, an orderly stop puts `21` back to `1a` so the next start can try again.
- **Another build keeps the caution and counts anew.** What failed may lie in the handheld, so a build that finds another one's name begins at the last column's state, and `START` takes what stands there. After its first start that ends well
  or doesn't, the word has its own name. So a new build has its own ten slow starts and its own one try, and going back to an older build costs no failed start. A handheld that once needed the whole one isn't asked for 1.8 V again.
- **During a new build's try nobody writes the word.** The new one isn't selected yet, and if it fails or the power goes, the old one finds its word as it left it. In that try `START` starts the whole one also at `40`.
- **An update that is simply selected** needs nothing more, and today every update is: no build arms a try yet (`FALLBACK_LOADERS` in offline.py is empty), so nobody writes `50` and `51`.
- **The updater writes only for a second try,** when a handheld at `00`, `01`, `30` or `31` failed the first: `50` from the first two, `51` from the others, with the new build's name, before it arms the try. Where the word already says
  "whole", the new build follows it by itself. If the try ends well, the new build finds its own name there. If it failed or never began, the old build finds another's, starts whole once, and writes its own `00` or `30` when applications are ready.
- **A spare build** always starts whole and leaves the word alone.
- **The try waits for a battery of 20%** by the power chip's own count. Below that the start is a slow one and the try stays open. `21` is written and read back before it, so a try that nobody can report counts as failed.
- **A clock chip without power forgets the word,** as when the battery was empty for long. Then everything begins anew, and a handheld that can't take the fast one has two failed starts again.
- **A sudden loss of power in the middle of a start** counts as a failure, as for U-Boot's own count.
- **An older build** whose `START` doesn't know the word ignores it and leaves it as it is.

**The recipe** links the same objects a second time, with the second archive inside, right after the split kernel. The modules' symbol versions must come out the same, or the build stops, so one SYSTEM fits both. `CARD_FAST=0` in
[card.py](../../tools/system/card.py) leaves out the selector's word for 1.8 V: `START` and both kernels stay the same files and the card stays at 3.3 V.

### The kernel first

Off. With `bird.panel=original` or `=revised` in the selector a `START` for halves (`HALVES_ONLY=1`) can read the kernel
first. It needs the tree early only to identify the panel.

`KERNEL_FIRST=1` in [card.py](../../tools/system/card.py) adds the word for the original screen. It checks the final device tree
after the HDMI choice and requires a START that knows the word. Leave it off with two trees. Earlier updaters require the
arguments of the two selectors to be identical.

The build tools check the pair before signing and again when making the card. Before replacing a live, trial or spare selector,
the updater compares the staged word with the compatible list in the tree on the card. A change of theme uses the same check.
Recovery checks both files against their signed digests. No extra file is read on the way to the menu.

- **The order:** the panel's wake begins, the kernel is read, and while the cores still unpack it the card brings the archive's chain, the tree
  and then the archive. In the old order nobody had anything to do while the card sent the tree, 3.5 ms, and the archive's chain, 1 ms (measured on A).
- **What it brings:** the jump 4.5 to 7 ms sooner at 1.8 V, the panel awake 3 ms sooner (E).
- **After a start that didn't end, and without the word,** the tree comes first as before.
- **A word that doesn't fit the tree** ends the start once the tree is there, since the panel has got the other one's commands. The next start reads the tree first.
- **Where the files lie matters.** `START` reads no FAT for the kernel if the loader has: the kernel's chain then lies in the same 4 KB of it as `START`'s own. That is so when
  `START`, `KERNEL` and the trees lie in one row, 1 MB together, with the archive behind them. Anything else costs one read more.
- The word and its space add 20 bytes per selector. The tree reader runs only when preparing a card or changing a selector.

### Between the two cores

Only reviewed on paper, against Arm's ARMv8-A and Cortex-A53 manuals. Both cores map RAM write-back and inner shareable at the
same place, and BL31 sets `SMPEN` on each core before it hands it over, so with their caches on the hardware keeps them in step.
Only the moments with a cache off, and the card's controller, need care:

| Memory | Writes | Reads | What makes it safe |
| --- | --- | --- | --- |
| The program at `BASE`, its page table and its constants | the first stage, before this program | core 1, before its caches are on | Core 0 writes back and clears those lines at its start and never writes them after. Core 1 reads only instructions, constants and the table until its MMU is on |
| The page `PEN`, 4 KiB at `0x4bff1000` | core 0, once | core 1, uncached | `cache_write` to memory and `dsb sy` before `CPU_ON` |
| `half[]`, `head`, `source`, core 1's stack | core 0 before `CPU_ON`, then core 1 alone its own half | core 1, cached | Coherent, and `dsb sy` before the call |
| The packed kernel at `STAGED` | the card's controller | both, cached | `cache_drop` after the bytes came, before `arrived` says so (release and acquire). It reaches both cores: `dc ivac` on inner shareable memory is broadcast. Lines a core fetched too early go with it |
| Second half of the Image, `KERNEL + split` to its end, and the decoder's memory from `0x48000000` | core 1, cached | Linux on core 0, uncached at first | Core 1 cleans its own L1 and the shared L2 by set and way in `leave()`, then writes `PARKED`. Core 0 does the same with its L1 and the L2 before Linux, after it saw `PARKED` |
| `second_done` | core 1, cached, release | core 0, acquire | Read only after `PARKED`, so the half's own result comes with it |
| `PARKED` and `HERE`, one line | core 1, uncached | core 0 | Core 0 never writes the line after `CPU_ON` and drops it before every look |
| `TAKEN`, a line of its own | core 0, written back at once | core 1, uncached | `dsb sy` on both sides |

**Who does the second half.** Core 1 writes `HERE`, then reads `TAKEN`. Core 0, when its own half is finished and core 1 has not come,
writes `TAKEN`, then reads `HERE`. Each write is in memory before the read that follows, so at least one of them sees the other:

| Core 0 sees `HERE` | Core 1 sees `TAKEN` | Then |
| --- | --- | --- |
| no | yes, whenever it comes | Core 0 does both halves. Core 1 stays in `PEN`, which Linux keeps free, and Linux may still take it from there |
| yes | yes | Core 1 writes `PARKED` without `second_done`. Core 0 does both halves |
| yes | no | Core 1 does its half |

**A core that came and then hangs** may still write, and no core can switch off another. So after 1 s the watchdog restarts, which
resets both, and the count leads to U-Boot. It is never overtaken by core 0. In
[the model](../../tools/loader-model/cores.blood) that is `GivesUp`.

**Core 1 is never switched off,** because that is not proven on this chip (C's restart). It stays in a page that Linux
keeps free. U-Boot is only reached by a restart. The model has these rules since 97f43093 and finds no order that breaks them in 156 states.
It finds each rule that is left out, so keep the order of these reads and writes. It takes a write as visible to the read behind it: the table above is not in it.

### Many rounds, before a loader file

`STRESS=200 BROTLI_TGZ=ARCHIVE check/jump-payload.sh UBOOT_TGZ DIRECTORY UBOOT_BIN` makes a trial from memory that
unpacks the kernel 200 more times on both cores before Linux starts ([check/stress.h](check/stress.h)). `STRESS` is for this lab form only.
Every round overwrites the Image, reads the file from the card again and sends core 1 through its whole way: out of its page with
caches off, on, half the kernel, written back, parked. Core 0 then compares the checksum, in even rounds through its caches, in odd ones
from RAM, where a line that core 1 kept for itself would be missing. Linux finds the result in `/chosen/bird,two-cores`:

```sh
trial.py ... --kernel PAIR_KERNEL --check 'python3 -c "
import struct
r = struct.unpack(\">8Q\", open(\"/proc/device-tree/chosen/bird,two-cores\", \"rb\").read())
print(\"rounds %d, wrong in the caches %d, wrong in RAM %d, wait %d to %d ticks, core 0 alone %d\" % (r[0], r[1], r[2], r[4], r[5], r[6]))
raise SystemExit(r[:3] != (200, 0, 0) or r[6] != 0)"'
```

- `PAIR_KERNEL` is `pair.py`'s file of a kernel with `held_core=1`. The selector may not say `bird.archive=late`: the card would
  be sending the archive when a round asks it for the kernel, and the first round would end in a restart.
- 200 rounds take about a minute, most of it reading (estimate), with the screen dark. Linux then wakes the panel itself.
- **The card's own build comes back instead:** a round did not finish or refused its half's checksum, or the last Image was wrong. No count is left then.
- It says nothing about the hand-over at `CPU_ON`, which happens once a start. Only many starts test that.
- On the emulated board four rounds pass, and a byte changed on purpose in one round of each kind is counted.
- **On A, 2026-12-25: 200 rounds, 0 wrong in the caches, 0 wrong in RAM, core 0 never alone.** The second half was ready 33.7 to 36.3 ms after the last byte.

### U-Boot and the smaller files

The item `small-kernel` teaches the U-Boot behind bird-boot both formats ([uboot/](uboot), `BROTLI_TGZ` needed, the last item in
`uboot-fast/jump/build.sh` or `tools/cloud/build-proper.sh`). The same [halves.h](halves.h) decodes there, one half after the other on one core.
Every other kernel file takes the way it took. U-Boot grows by 37 KB, which a normal start never reads. Off. On the emulated board it starts
both formats after an unfinished start and refuses a damaged half. **A loader file whose bird-boot reads a small format needs this U-Boot too.**

## Into a loader file

```sh
package.py split loader.bin uboot.bin
build.sh UBOOT_TGZ uboot.bin 1024 DIRECTORY
package.py join loader.bin DIRECTORY new-loader.bin
```

`loader.bin` comes from `uboot-fast/jump/build.sh` with `fit-direct`. Its first
stage and BL31 stay as they are, to the byte. U-Boot moves to sector 1024 of the
card (384 in A's file `1c9d2aa6`). With the two cores' decoder the front ends at sector 417, so 384 is too near,
and 1024 also leaves sector 512 free for the [second copy](../../tools/loader-model/README.md#writing-a-loader-file). `package.py copy`, the last step
of a loader file, puts it there. [bird-uboot-flash.sh](../../firmware/bird-uboot-flash.sh) then writes in such an order that one of the two is whole at every moment, also
coming from 1c9d2aa6 and back to it. In no loader on a card, tested with a cut in each write on a file.
A normal start never reads U-Boot, so the place costs nothing. The file grows to about 945 KB, inside the writer's 1 MiB. Add `,bird-boot` to the `items` file next to the new loader, then run
`fel-image.py` and `spl-read.py --linked` on it as for every loader.

- **BL31's tree.** BL31 looks for the power chip in the tree behind this program and
  needs it to switch the device off. U-Boot's tree is 35 KB, ours (`tree.py`) 336
  bytes. It ends at the same register access with the same settings, after 48,000
  instructions instead of 4.26 million.
- **A failed read of the tree.** The first stage goes on after one. The tree is
  therefore read next to its place and moved there only when whole (`link.ld`).
  bird-boot looks for its first word and restarts into U-Boot if it is missing.
- **USB recovery (FEL)** keeps using a loader with U-Boot in first place. bird-boot
  expects the card the way the first stage leaves it.

### The second loader file

`43ded73e08f6886649e0d983d67115470909f9ed4c7f935b06f625486389a83b`, 943,616 bytes, **written nowhere and dropped** (2026-12-25), as `da698e313fec` has all of it. First stage, BL31 and U-Boot from `54a412806`,
the build on the Mac, bird-boot by GCC 13.3 from the commit that added this section. `items` as next-b, then `spl:card-session,small-kernel,bird-boot`. New in it:

- The first stage keeps the boot ROM's card session, about 10 ms (E), under the 16 s watchdog. A session that hangs is not tried again in the next start.
- Kernels from [pair.py](pair.py), with the [faster loop](#brotlis-own-loop), and a U-Boot that reads them too.
- The card's data comes in 16 KB pieces instead of 64, and one counts as soon as the mark in its last word is gone. Before, it counted once the next piece
  had closed, so the decoders heard of the last bytes 3 to 5 ms late (E).

Passed: 42 register replays, 126 card faults, 47 set-ups and 75 sessions of the linked first stage; complete emulated starts of build 18 and of a kernel in halves with
the whole file on the card; all 37 cases of [check-bird-boot.py](../../tools/cloud/check-bird-boot.py); a second reader's own 1,500 replayed reads. **The signed build 20**
with its real SYSTEM, through exactly this file and through `1c9d2aa6`: two complete emulated starts each, up to ready applications
([check](../../tools/cloud/README.md#a-build-through-one-loader-file)). The Mac built the file again to the same bytes. **On A from memory,**
exactly this bird-boot: ten clean starts of ten with build 18, menu 130, storage 356.5, applications 490 ms.
200 rounds of its stress form: 0 wrong in the caches, 0 wrong in RAM, the second half ready 4.9 to 5.2 ms after the last byte instead of 8.2 to 8.5. The menu stays the
same (347.7 against 348.0, eight each), because the archive read hides the wait; the 3 ms count only with `late_archive`. What is left is the second half's last turn, which the card sends last.
[pair.py](pair.py) therefore gave the first half 48 KB more (96 since the split kernel): 3.1 to 3.3 ms, five runs of 200 rounds in turn with the even cut (4.9 to 5.2), 2,000 rounds without an error.
One case (an archive in pieces) ended in U-Boot once on a computer that was compiling beside it, and passed 38 times since; the cause isn't proven.

**The first 20 starts after a write:** `rom-facts.py` after each. Outcome 7: the session was kept. 2 to 6: refused, old set-up. 1 with sound words after
a dark 16 s: it hung, so back to next-b at once. 1 with other words: the ROM's words don't survive, harmless.

## In two parts

`CARD18=1`, off and in no build, lets `START` take the card to 1.8 V before it reads the kernel ([CARD_1V8](../../docs/CARD_1V8.md#before-linux)).

`TWO_PARTS=1 build.sh ...`, in the loaders from `87feeab5` on. Builds since 22 bring a `START`. Why and what is agreed: [LOADER_LOCK](../../docs/LOADER_LOCK.md#bird-boot-in-two-parts).

- **`bird-boot.bin`, 20.7 KB,** is [lock.c](lock.c): it counts, reads the selector's `LINUX` line and `START` beside that kernel, checks it, and has U-Boot and the restart. [step.c](step.c) decides.
- **`START`, 70 KB with the unpacker for two halves alone,** is [boot.c](boot.c) with everything that knows a build. It belongs to a build like its kernel.
- **In one part it is the same source,** and `lock.c` calls `boot.c`. So today's starts and those with a file go the same way.
- `START_ALONE=1` marks a `START` whose kernel U-Boot can't start.

[check-bird-boot.py](../../tools/cloud/check-bird-boot.py) with `TWO_PARTS=1` runs every case above and 20 more: `START` missing, damaged in its head, middle and last byte, too short, too long, for a later
loader, in pieces, never arriving, hanging, and one that U-Boot can't replace, after one, two and three unfinished starts. With `HALVES=DIRECTORY` too, every
case has a kernel in two halves and a `START` that knows no other, as in a build since 26.

## Before a unit

- The first stage has to leave the card as Loader 1 and `fe50103b` do.
  Both were read, neither was run in front of this code. The linked first stage
  was replayed only up to BL31's first instruction.
- The caches. The emulator has none, so every cache operation is only
  reviewed. [birdjump](../uboot-fast/jump/README.md) starts it from RAM on A,
  which needs no loader write. Linux switches the card off before it, so the
  payload sets the card up first, as the first stage would. Two forms, both
  started by [trial.py](../uboot-fast/jump/trial.py), both [run on A](../../docs/BOOT_STAGES.md) without a fault on 2026-12-23:
  - **The exact one:** `check/jump-payload.sh - DIRECTORY` takes the bird-boot that
    was built for a loader file. `trial.py --installed --times 10` starts the
    card's own build with it. Sector 1024 holds no U-Boot there, so every stop
    ends in a watchdog restart into the card's own loader.
  - **The lab form:** `check/jump-payload.sh UBOOT_TGZ DIRECTORY UBOOT_BIN` reads its files
    and U-Boot from one file on the data partition ([lab.h](check/lab.h)), so a
    trial can bring its own kernel and BIRD stays as it is. `trial.py --way-back UBOOT_BIN`
    marks the last start as unfinished and expects U-Boot. Both ways pass on the emulated board.
