# Is every technique for a faster start used up?

Study, 2026-12-24, for dani's question. On paper, on a computer and in the emulator. **Nothing here ran on a handheld and
nothing here is installed.** **M** measured on A, **G** counted in the emulator or on a computer, **E** an estimate.

**No, not all.** Most of the large ones are found, and many of those are written but not switched on yet. Fourteen techniques had
never been judged here. Four are worth a try now: **a kernel whose rarely used parts are built for size** (about 20 ms), the ROM's
card session (10), drivers side by side (5 to 15) and a tighter packing (10 to 15). Together that is roughly 45 to 60 ms today, or 30 to 45
on top of the kernel split, because three of them touch the same work (E). What is already written or planned and waiting is worth more: about 125 to 160 ms (E).

Left out because dani said no: a faster card clock and deep sleep. RAM training stays live.

## Each stage and its floor

A, a restart, build 18 with `bird-boot`. "Written" is code on main that is off or unproven, or a planned split.

| Stage | Today, ms | With what is written, E | Floor, E | What sets the floor |
| --- | ---: | ---: | ---: | --- |
| Holding the power button | 128 | 128 | 128 | The power chip's shortest setting ([POWER_KEY](POWER_KEY.md)) |
| Power chip switches the rails on | **not known** | not known | not known | In none of our numbers, see 6 below |
| Boot ROM | 27.8 M | 27.8 | 11 to 25 | Its 12 MHz reads and the card's own answer ([BOOT_ROM](BOOT_ROM.md)) |
| Clocks and rails | 5.8 | 5.8 | 5 | Settling times |
| RAM training | 22.4 M | 22.4 | 22.4 | Stays by rule. Trained once would be about 6 |
| Card set-up | 11 | 7 | 1 | Nothing, if the ROM's session is kept |
| Reading the loader | 6.5 | 6.5 | 5 | 125 KB at 23.8 MB/s |
| BL31 and the jump | 3 | 3 | 1 | Work |
| **Kernel and early archive** | **292 M** | 155 to 185 | 125 | **Bytes.** The card sends 23.8 MB/s and its bus is at the limit |
| Linux before its clock | 18.2 M | 13 | 9 | Memory being written |
| Linux to the usable menu | 130 M, 110 with `start_code` (M) | 95 to 100 | 70 | Drivers, one after the other, and waits inside the power chip |
| **Usable menu, sum** | **about 517, 495 with build 19** | **335 to 370** | **250 to 265** | |
| First light on the panel | later than the menu | with it | 223 original, 274 revised | [The panel's own waits](MENU_BEFORE_LINUX.md) |
| Applications ready, after Linux's clock | 480 M | 290 to 310 | about 200 | Card reads one after the other |
| First Game Boy picture, pressed as the menu appears | about 1650 | 1200 to 1300 | about 800 | 10.6 MB of files, 0.45 s of card ([GAME_LAUNCH](GAME_LAUNCH.md#the-first-game-after-power-on)) |

- The sum counts the 18 ms before Linux's clock starts. The 499 ms in [bird-boot's results](../kernel/bird-boot/README.md#on-a) leaves them out.
- A switch-on takes 18 to 22 ms more than a restart on A (M).
- **Nothing is left** in the button hold, the clocks and rails, RAM training under today's rule, the card's bus speed, and the panel's waits.
- **Most is left** in the kernel's bytes, in what applications wait for, and in the first game's files. All three have a plan.

## Never judged before today

Ranked by what they could give for their risk.

| # | Technique | Gain, E | Verdict | Risk | What proves it |
| ---: | --- | ---: | --- | --- | --- |
| 1 | **Build the rarely used parts of the kernel for size** (`-Os` for drivers, sound, network and file systems) and leave out code for newer processors | about **20 ms**, everything. 10 to 15 after the kernel split | **Try first.** No loader file | Low to medium: hot drivers must stay fast for games | G: [below](#a-smaller-kernel-from-the-compiler). Then our own kernel recipe with it, eight starts from memory on A, and a game's frame times on C before and after |
| 2 | **Keep the ROM's card session** | about 10 ms, everything | **Try**, with the next first stage | Medium: a loader file, dani's typed words | Written and replayed in the emulator as [`spl:card-session`](BOOT_ROM.md#written-splcard-session), off, in no loader |
| 3 | **Start drivers side by side** (Android, i.MX: `driver_async_probe`) | 5 to 15 ms to the menu | **Try.** One word for the kernel, no loader file | Medium: device numbers and order | G: build 18 reaches its menu and applications with `=*`, and the boot core runs 46 instead of 62 million instructions. Then a list of the few long drivers only, a check that all device numbers stay, and eight starts from memory on A |
| 4 | **Brotli instead of zstd** for the kernel, unpacked by two cores | 10 to 15 ms now, 5 to 8 after the kernel split | **Try on paper further** | Medium: new code in the loader | G: [below](#brotli). Next: its speed on the emulated board and on A from memory |
| 5 | **Loader's idle cores do Linux's pure memory work** while the card reads (page records, clearing) | up to 10 ms | After the kernel split, not before | High: loader and kernel must agree on Linux's inner formats | Every record compared in the emulator, as for `page_records` |
| 6 | **The power chip's switch-on order.** The AXP717 has a "fast power on" order in registers `2B` to `2F` | unknown, a guess is 5 to 60 ms | **Measure first**, change nothing | High: a wrong order means no start until the battery is off | A film from the press to the first light, minus the 128 ms and the counter. If the rest is small, this is closed |
| 7 | **A card that wakes faster** | 0 to 20 ms on A, perhaps 100 on another card | **Measure.** Costs nothing | None | A needs 18 to 22 ms more after a switch-on, B needed about 120 (M, older loader). The card is a guess for the reason. Same unit, two cards, the loader's own marks |
| 8 | **Enter Linux with caches on**, as its EFI start does | 1 to 1.5 ms | Small, with another loader change | Medium | The first slice is 2.3 ms for 0.5 million instructions (M, G) |
| 9 | **Smaller bounce buffer** (`swiotlb=`) | 0.25 to 0.5 ms | Small, no build needed | Low | [BOOT_ROM](BOOT_ROM.md#early-linux) |
| 10 | **Check files when they are used** (dm-verity, fs-verity) instead of before the mount | under 10 ms to applications once [the pack](BIRD_PACK.md) is on | **No**, not now | A damaged release would show up in the middle of use | - |
| 11 | **EROFS** instead of squashfs for SYSTEM | under 5 ms to applications, more for games is possible | **Later**, for games only | Medium: whole update chain | The first game's file list read from both, on a computer and then on C |
| 12 | **A player kept ready behind the menu** (Android's zygote, CRIU) | up to about 0.1 s of a warm game start, nothing for the first one, which waits for the same bytes | **No.** Costs memory at all times. The [light player](PLAYING_GAMES.md) gives more | - | - |
| 13 | **Snapshot of a started system** (cameras, "snapshot boot") | 0 to 30 ms at best | **No.** [Counted now](#a-snapshot) | High: made again for each card and build | - |
| 14 | **Link-time or profile-guided kernel** (LTO, AutoFDO) | not known | **No**, not for the start: both make faster code, and usually a larger file. Bytes cost more here | Medium | Worth its own look for games |

Starting from other storage than the card is closed too: we know of no eMMC or flash chip on this board, and nothing reads one.

### Brotli

Build 18's kernel, 15.3 MB unpacked, after [branch.py](../kernel/bird-boot/README.md#a-smaller-kernel-file) (G):

| | Bytes | To unpack, all cores together |
| --- | ---: | --- |
| zstd 19, as planned | 5,571,377 | 249 million instructions, 0.7 million wrong branch guesses |
| zstd 22, long window | 5,566,737 | |
| Brotli 11, one piece | 5,073,174 | |
| **Brotli 11, two pieces** | **5,126,954** | 376 million, 4.4 million wrong guesses |
| xz 9 | about 4,800,000 | Too slow to hide behind the read (E) |

444 KB less is 18.7 ms of card time. The unpacker adds up to 160 KB to the loader, 123 KB of it a word list for web pages, so part of
that comes back off. One core would need about 250 ms (E), longer than the read of 215. Two cores, one piece each, fit if the
early archive is read last, so this and the [late archive](../kernel/bird-boot/README.md) share some of the same gain. Instructions were counted on a PC,
so only the ratio counts. Storing instructions in other orders (byte planes, halves, fields) gave nothing beyond `branch.py`.

### A snapshot

[LOADER_STUDY](LOADER_STUDY.md#questioned-and-left) had only an estimate. At the usable menu, 64 MB of build 18's memory is in use, without
the packed kernel's copy. It packs to **8.9 MB** with zstd 19, against 6.7 for kernel and archive (G). Leaving out the page records and
rebuilding them brings it to about 7.8. So a snapshot costs 45 to 90 ms more of the card to save up to 126 ms of Linux, and the display,
the power chip and the card must still be woken and checked. The kernel split wins more without storing the state of one certain start.

### A smaller kernel from the compiler

Linux 7.0.11 with build 18's exact settings, built here with Ubuntu's GCC 13.3 and **without our patches**, so read the differences, not the
totals. The mixed kernel adds one line, `subdir-ccflags-y += -Os`, to the Makefiles of `drivers`, `sound`, `net` and `fs`.
Packed with `branch.py` and zstd 19. Each started in the emulator up to the first program (G):

| Kernel | Packed bytes | Card time saved | Instructions from `start_kernel` to the first program, all cores |
| --- | ---: | ---: | ---: |
| As today | 5,511,735 | | 216 million |
| Without code for newer processors | 5,484,436 | 1.1 ms | 215 |
| **and drivers, sound, network, file systems with `-Os`** | **4,989,366** | **22 ms** | **220** |
| and everything with `-Os` | 4,627,298 | 37 ms | 254 |

Everything for size gives back about 10 of its 37 ms in slower code (E), and would slow every game a little. The mixed kernel keeps most of the gain and runs
only 2 percent more. Bootlin and Android both advise against `-Os` for a fast start, but
[their](https://bootlin.com/doc/training/boot-time/boot-time-slides.pdf) boards read fast and unpack slowly. Ours waits for the card.
Kernel, memory, scheduler, card, graphics, sound data path and buttons should keep `-O2`; the test above did not exempt the drivers among them.

The Cortex-A53 has none of what was left out: pointer signing, BTI, guarded stacks, permission overlays, activity counters, branch records,
range flushes, hardware access flags, SVE, SME, memory tags. Today every function carries instructions for it that do nothing.

## Judged before, not opened again

| Technique | Verdict | Where |
| --- | --- | --- |
| No U-Boot proper (Falcon mode) | Done, `bird-boot` | [README](../kernel/bird-boot/README.md) |
| Unpack while reading, card writes to RAM itself, caches on in the loader | Done | [BOOT_STAGES](BOOT_STAGES.md) |
| zstd against LZ4 and gzip | zstd: our card is the slow part, so LZ4 loses | [BOOT_STAGES](BOOT_STAGES.md) |
| Quiet console, no removable waits, no device links, RCU, page records late | Done or on for 19 | [LINUX_BEFORE_MENU](LINUX_BEFORE_MENU.md) |
| Code ordered by first use, in the kernel and in Mesa | On for 19 | [optimizer's tools](../tools/a53/README.md) |
| Only the needed fifth of the kernel before the jump | Largest gain left, being built | [KERNEL_SPLIT](KERNEL_SPLIT.md) |
| Archive arrives while Linux starts | Written, off | [LOADER_STUDY](LOADER_STUDY.md) |
| Drivers as modules | Paused, the split gives more | [BOOT_STAGES](BOOT_STAGES.md) |
| Read ahead what the last start read | Done | [SD_CARD](SD_CARD.md) |
| One packed file, two lines after the menu | Written, waits for A | [BIRD_PACK](BIRD_PACK.md), [APPS_READY_PATH](APPS_READY_PATH.md) |
| Menu or background before Linux | No | [MENU_BEFORE_LINUX](MENU_BEFORE_LINUX.md) |
| 1.8 V card modes | The board can't | [SD_CARD](SD_CARD.md#the-bus-is-at-its-limit) |
| No early archive | Loses the menu that works without a card | [BOOT_STAGES](BOOT_STAGES.md) |
| BaseOS and PaperPlane | Nothing of theirs is faster and missing here | [BASEOS_BOOT](BASEOS_BOOT.md), [PAPERPLANE_BOOT](PAPERPLANE_BOOT.md) |
| systemd, udev and SELinux tuning, service order | We have none of them on this path | [SUPERVISOR](SUPERVISOR.md) |

## Where the list comes from

- Tim Bird's state of boot time, [ELC 2026](https://hosted-files.sched.co/osselcna2026/e4/Boot-Time-Status-Bird-ELC-2026-v2.pdf)
  and [LPC 2024](https://lpc.events/event/18/contributions/1698/attachments/1650/3461/Boot-Time-Initiatives-Bird-LPC2024.pdf)
- [Boot time optimization for embedded devices, LPC 2025](https://lpc.events/event/19/contributions/2231/attachments/1731/3789/LPC%202025%20Boot%20time%20optimization%20for%20embedded%20devices.pdf):
  side-by-side probing took an Android phone's drivers from 900 to 450 ms. Ours take far less, so the gain is far smaller
- [Android's boot time page](https://source.android.com/docs/core/perf/boot-times)
- [AXP717 datasheet](https://server7.whycan.com/files/members/3946/AXP717_Datasheet_V1.2_en.pdf), registers `24` and `2B` to `2F`
- [Faster memory map on arm64](https://lkml.indiana.edu/2602.2/03592.html): in Linux since 6.10, so we have it

- [Bootlin's boot time course](https://bootlin.com/doc/training/boot-time/boot-time-slides.pdf) and a copy of
  [eLinux's boot time howto](https://zipper1957.gitbooks.io/elinux/content/en/dev_portals/Boot_Time/Boot-up_Time_Reduction_Howto/Boot-up_Time_Reduction_Howto.html).
  Their preset delay loop, disk, PCI and flash items don't exist on this chip

eLinux's own list of talks could not be read from here. A technique named only there may be missing.
