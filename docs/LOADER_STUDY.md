# The loader, rearranged

A study of 2026-12-23, asked for by dani: with [every call mapped](LOADER_WEB.md), what can be
reordered, overlapped, merged or questioned, beyond removing things. **Nothing here is built.** The
[boot roadmap](BOOT_STAGES.md#next-boot-work) stays the plan and its thread owns the loader.

## In short

1. **The loader waits for the card, not for the processor.** Once `bird-boot` is in, about 290 of the 365 ms before Linux
   are the card sending bytes at its top speed. The other three cores have almost nothing to do there.
2. **The card then stands still while Linux starts**, about 125 ms, room for 2.9 MB. The best new idea is to let it run on
   across the jump: about **35 ms** to the menu for one change, and a place for files that a game waits for.
3. **Only a fifth of the kernel's code runs before the menu.** What isn't needed yet should come after the jump. This is the largest
   gain left, up to about 120 ms (80 on top of the two size cuts already written), and it is work on Linux, not on the loader.
4. **The usable menu could come at about 0.42 s, and 0.36 s if the kernel gets much smaller.** Today A is at about 0.63 s.
5. **For "a game can start" the time after the jump matters more**: about 740 of 1110 ms, 585 of them after the menu.

## The timeline

A, restart, ms. **M** measured, **S** a sum or difference of measured values, **E** estimate.

| Stage | On A today, Loader 2 and build 15 | With what is already written | What the time is |
| --- | ---: | ---: | --- |
| Boot ROM, reads the 40 KB first stage | 27.8 M | 27.8 | Card and ROM. Fixed, but see idea 7 |
| Clocks and power chip | 7.8 M (Loader 1) | 5.8 E | Waits: settling and a slow bus |
| RAM set-up and training | 22.4 M (Loader 1) | 22.4 | Waits and training. 11,000 instructions |
| Card set-up | 11 S | 11 | About 5.6 is 14 commands at 400 kHz, the rest the card's own answer |
| Reads BL31 and the second stage | 21 M | 6.5 E | Card bytes: 431 KB, then about 125 |
| Jump, BL31 | 8.3 M | 3 E | Work, mostly searches of a tree that `bird-boot` doesn't have |
| Second stage: selector, tree, set-up | 363 M in all | 4 E | Card and work |
| Second stage: **kernel** | in the row above | **250 S** | Card bytes. Unpacking runs beside it |
| Second stage: **early archive** | in the row above | **35 M** | Card bytes |
| **Jump to Linux** | **461 S** | **365 E** | |
| Linux before its clock starts | 27 M (C) | 27 | Work |
| Linux to the **usable menu** | 140 M | 129 M | Work and driver order |
| **Usable menu** | **628 S** | **521 E** | |
| Storage | 430 after Linux's clock, M | 428 M | |
| **A game can start** | 790 after Linux's clock, M | 715 M: **1107 E** in all | |

"Already written" is `bird-boot`, the 5 µs bus wait, the tree edited during the read, and the kernel and start-up on main for the next builds.
Not in it: a kernel file about 40 ms smaller ([names](KERNEL_SPECIALIZATION.md#names-and-unused-exports) and
[branch.py](../kernel/bird-boot/README.md#a-smaller-kernel-file), both off). Loader 1's split is used where Loader 2's marks
were not kept. A switch-on takes 18 ms more.

## What really depends on what

```text
ROM -> rails -> RAM -> second stage in RAM -> BL31 -> kernel in RAM -> Linux -> archive unpacked -> menu
                 card set-up (needs no RAM in principle)
                                              archive in RAM: needed 60 ms after Linux's clock starts, not before the jump
                                              panel awake: needed at the first picture
                                              device tree: needed at the jump, known 280 ms earlier
BIRD's files, first files of SYSTEM: needed 150 ms and more after Linux's clock starts
```

- **The critical path is the card**, three times: the ROM's read, the card's set-up, and 5.9 + 0.8 MB.
- **Unpacking is already hidden** behind the read (`unpack_behind`), and so are the panel and, since `5939d035`, the tree.
- **The archive is on the critical path only by order.** Linux first touches it at 60 ms and sets the card controller up at about 97 (C, build 13).

## Ideas, by gain

Gains are to the usable menu unless they say otherwise. Bytes are taken at 23.8 MB/s, the card's measured speed. **None has run on a unit.**

| # | Idea | Gain | Risk | What proves it | New? |
| ---: | --- | ---: | --- | --- | --- |
| 1 | **Jump while the archive is still being copied** ([below](#1-the-card-runs-on-across-the-jump)) | **about 35 ms** | Medium | Emulated: a late, a failed and a missing piece. Then A from memory, 20 starts | **Yes** |
| 2 | **A start kernel, the rest as modules in the same stream** ([below](#2-a-kernel-in-two-parts)) | 28 for the first set, **up to about 120** | Medium. Every module must be there before its first user | Guest with all device numbers, then A from memory | The first set is Dot's. The scale and the stream are new |
| 3 | **Files for storage and applications in the same stream**: BIRD's 70 as one pack, PID 1, `bird-ready` | 0 to the menu, **50 to 90 to a game** | Medium. The release check must cover the pack before anything in it is used | Guest, then A | The one pack is the boot thread's idea (about 50). Reading it across the jump is new |
| 4 | **Train the RAM once with the known size**, then check it. Now four times | 16 | High. It is still live training at every start, but it touches the RAM code | Register trace, then many starts and a copy test | [Written, in no loader](LPDDR3.md#trained-once). A trial needs dani's OK |
| 5 | **Card set-up beside RAM training** | about 7 after idea 6, 11 without | High. Needs a card routine in on-chip memory and register writes during training, which [today's rule excludes](FIRST_STAGE_RESULTS.md#overlap-with-live-ram-setup) | As 4 | Rejected before for that rule. **dani decides** |
| 6 | **Leave 400 kHz as soon as the card has its address.** 1,614 of 2,230 clocks come after that point, and the card rules allow up to 25 MHz there | **about 4** | Low to medium. Old cards. The existing second attempt can keep the slow clock | Linked replay, then A with several cards | **Written, in no loader** ([`spl:card-25mhz`](../kernel/uboot-fast/README.md#build)) |
| 7 | **A smaller first stage**, so the ROM reads less. A stage written for this board needs no general image format or tree library | unknown, perhaps 5 to 10 | High, it is a rewrite | First a test: does the ROM's time follow the length in the file's header? [One file answers it](../kernel/uboot-fast/README.md#does-the-roms-time-follow-the-first-stages-length) | **Yes** |
| 8 | **A boot record with the sectors of the files**, instead of selector and directories | 2 to 3 | Medium. The updater must keep it right | Host and emulated | [Known](BOOT_STAGES.md#to-the-menu), worth less since `bird-boot` |
| 9 | **Start the kernel's read before BL31 runs** | 2 to 3, needs 8 | Medium | Emulated, then A | Yes. Not worth it now |

### 1. The card runs on across the jump

The controller needs no processor once it has its list of pieces: one command and one list already cover a whole file. `bird-boot` would start the
archive's read as today, not wait for it, and jump. 35 ms later, about 8 ms after Linux's clock starts, the
archive is in RAM. Linux looks at it 50 ms after that.

What it needs:

- `bird-boot`: the list of pieces outside memory that Linux reuses, and the archive's checks moved to Linux.
- Linux, one small patch in front of `unpack_to_rootfs()`: wait for the last piece, look at the controller's errors and
  the mark in each piece's last word, **drop stale cache lines**, then unpack. The card driver's probe waits for the same point, because it resets the controller.
- Clocks: nothing may switch off the card's clock before that. Linux does it for unused clocks only near the end of its driver starts. Check on the emulated board.
- **Failure:** the way back to U-Boot is no longer direct. A failed read must restart the unit with the unfinished count set, and U-Boot starts next.
  So `bird.unfinished=1` has to be in use first. gzip's checksum still covers the archive.

**Someone ships something close.** Rockchip's vendor kernel has a
[`rockchip_thunderboot_mmc.c`](https://cgit.radix-linux.su/orangepi/linux-orangepi-5.10.y.git/trunk/drivers/soc/rockchip/rockchip_thunderboot_mmc.c):
it waits until the card controller and its copying are idle, checks for errors, and then unpacks from reserved memory. That a loader
started the copy is my reading of its name and design, the file doesn't say so. It goes on after a timeout, which ours must not.

**What it changes in the plan:** the archive's size then stops costing time to the menu, up to about 2 MB. Making it smaller (roadmap step 7) keeps its
value for the native `/init` and memory, not for the read.

### 2. A kernel in two parts

Counted from the [audit's trace](BOOT_AUDIT.md) of build 15: functions that run before the usable menu hold **2.1 of
10.6 MB** of the kernel's code. Packed alone they are 1.0 MB instead of 4.7. During the whole start up to applications and after it 3.2 MB run.
This is a lower bound and not a target: error paths and rare hardware never ran in the emulator, and tables come on top.

A start kernel of about 3 MB packed is a guess at what is practical. It would take 126 ms to read instead of 250, or 209 with the
two size cuts that are already written. **Now counted function by function: 2.1 MB, 88 ms, without moving any part out** ([KERNEL_SPLIT](KERNEL_SPLIT.md#the-finer-split)). What moves out (sound, GPU, USB, network, media, HID) can follow in the stream of idea 1 and
be in RAM before Linux has found the card, so a game need not wait longer. Fixed device numbers need a rule of their own then.

### The stage split itself

| Question | Answer |
| --- | --- |
| First stage | Must exist: the ROM loads a small file, before there is RAM. Ours is 40 KB, [128 are possible](BASEOS_BOOT.md#for-the-loader) |
| BL31 | Must run before Linux: it starts the other cores, restarts and switches off. With the small tree about 1.5 ms, so merging it gains nothing |
| U-Boot | Not on a normal start. Already replaced in source |
| `bird-boot` inside the first stage | No. It needs caches and room, and only the reading of 80 KB would go, 3 ms |

### The other three cores

They could run the card's set-up beside RAM training (idea 5). Otherwise the loader has no work to share: unpacking is done before the card is.

**A harder packed kernel** would need them. The same Image is 5.94 MB in zstd, 5.57 with branch.py, 4.79 in xz with its ARM64
filter and 5.03 in four parts for four cores. That is 22 ms of card time at best against branch.py. But xz took ten times the processor time of zstd here
(host, 334 against 35 ms), over a second on one A53 by estimate, so even four cores would finish after the card. **No.**

## Questioned and left

- **A faster card mode:** needs 1.8 V signalling, which this board can't switch ([SD_CARD](SD_CARD.md#the-bus-is-at-its-limit)). Clocks beyond the card's rating would risk saves.
- **Going on with the ROM's card session:** no longer left. [Written and replayed](BOOT_ROM.md#written-splcard-session),
  in no loader: about 10 ms (estimate). It takes the place of idea 6 and the reason for idea 5.
- **Loading a saved picture of a started system** instead of starting: more bytes than kernel and archive together (estimate), and bytes are what costs.
- **1512 instead of 1008 MHz in the first stage,** as [BaseOS](https://github.com/pvaibhav/BaseOS/blob/main/docs/12-kernel-gzip.md) does: under 0.1 ms (estimate,
  2026-12-24). Our whole first stage runs [110,845 instructions](loader-web/3b970cbb/SUMMARY.md), about 0.2 ms at two cycles each, so a third off is
  0.07. With the data cache off the other accesses wait for RAM, on-chip memory and registers, not for the processor. The CPU's rail is
  at 0.90 V on entry, which carries 1008 MHz ([contract](BOOT_CONTRACT.md)), and 1416 needs 1.10. Asking the power chip for it and
  waiting costs more than it gives. BaseOS checks and unpacks whole images in its first stage. We unpack in `bird-boot`, at 1416 MHz, beside the card.
- **BaseOS's other cuts:** all judged in [BASEOS_BOOT](BASEOS_BOOT.md). Nothing new for our speed, two facts about the ROM.
- **Jumping before the kernel is complete:** any function could be called before it has arrived. Modules do the same safely.

## How low it can go

| Usable menu, restart, A | ms |
| --- | ---: |
| With Loader 2, 2026-12-23 | 628 S |
| **Measured on A, 2026-12-24**, build 18 with [bird-boot](../kernel/bird-boot/README.md#on-a) | 499 S |
| With what was written on 2026-12-23 | 521 E |
| and the two size cuts of the kernel | 481 E |
| and ideas 1 and 6 | 442 E |
| and the first set of modules (about 28) | **about 415 E** |
| and a start kernel of 3 MB instead | **about 360 E** |
| and ideas 4 and 5, if dani allows them | about 335 E |

These add estimates from different runs, so they show a direction. ROM, RAM training and the power chip alone are about 55 ms. PaperPlane's first frame
is at 1366 ms and its full menu near 1460 (measured on B).

## Where effort pays most

| Goal | Best next work | Worth |
| --- | --- | ---: |
| Usable menu | The kernel's bytes, then idea 1 | 28 to 120, and 35 |
| **A game can start** | The 585 ms between menu and applications, all after the jump | [Several steps](BOOT_STAGES.md#from-the-menu-to-storage-and-applications) are written, none timed on a unit |
| Everything else in the loader | Ideas 6 to 9 | 4 to 20 together |

**A call map of all of Linux is not needed for this.** The marks already say where the 585 ms go. What is missing is who waits for whom between
the menu and applications, one page made from A's own marks. Which modules the start kernel needs is a second, short list.

Order proposed: `bird-boot` on A first, since ideas 1 and 3 build on it. Then idea 1 with a guest, idea 6 in the same loader file, and the
module list beside it.
