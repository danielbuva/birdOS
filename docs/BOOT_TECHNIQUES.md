# Is every technique for a faster start used up?

Study, 2026-12-24, for the owner's question, and the trials that followed the same day. On paper, on a computer and in the emulator. **Nothing here ran on a handheld and
nothing here is installed.** **M** measured on A, **G** counted in the emulator or on a computer, **E** an estimate.

**No, not all.** Most of the large ones are found, and many of those are written but not switched on yet. Fourteen techniques had
never been judged here. The owner asked for all of them to be tried, and [the table below](#never-judged-before-today) says how far each one is. The four best: **a smaller kernel**
(32 ms, built), a tighter packing on two cores (19, or about 16 on the smaller kernel), the ROM's card session (10) and drivers side by side (7, measured).
They overlap with each other and with the kernel split. What is already written or planned and waiting is worth more: about 125 to 160 ms (E).

Left out because the owner said no: a faster card clock and deep sleep. RAM training stays live.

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
| 1 | **Build the rarely used parts of the kernel for size**, and leave out two unused system calls and code for newer processors | **32 ms**, everything (G) | **`small_parts` is on for the build after 20 (17 to 19 ms of it), the others for build 23.** `small_parts`, `unused_calls_off` and `only_a53` in kernel.sh | Low to medium: hot drivers must stay fast for games | G: 0.76 MB less, no more work at the start, a game's calls even or cheaper ([numbers](KERNEL_SPECIALIZATION.md#rarely-run-parts-for-size)). Owed: eight starts from memory on A, and frame times on C |
| 2 | **Keep the ROM's card session** | about 10 ms, everything | **Try**, with the next first stage | Medium: a loader file, the owner's typed words | Written and replayed in the emulator as [`spl:card-session`](BOOT_ROM.md#written-splcard-session), off, in no loader |
| 3 | **Start drivers side by side** (Android, i.MX: `driver_async_probe`) | 7 ms to the menu, 10 to applications (M) | **On for build 20.** `drivers_beside` in kernel.sh, no loader file | Low by what was tested | G: [below](#drivers-side-by-side). On A, build 19 from memory (n=8). Owed: sleep and wake |
| 4 | **Brotli instead of zstd** for the kernel, unpacked by two cores | about 16 ms (from A's numbers), 12 if Linux already starts before the archive is here | **Written, off**, works on the emulated board. Waits for a loader file | Medium: new code in the loader | [Below](#brotli), [the code](../kernel/bird-boot/README.md#two-halves-on-two-cores) |
| 5 | **Loader's idle cores do Linux's pure memory work** while the card reads (page records, clearing) | up to 10 ms | After the kernel split, not before | High: loader and kernel must agree on Linux's inner formats | Every record compared in the emulator, as for `page_records` |
| 6 | **The power chip's switch-on order.** The AXP717 has a "fast power on" order in registers `2B` to `2F` | unknown, a guess is 5 to 60 ms | **Measure only**, no write | High: a wrong order means no start until the battery is off | [What A's chip holds](#the-power-chip). A film from the press to the first light, minus the 128 ms and the counter. If the rest is small, this is closed |
| 7 | **A card that wakes faster** | 0 to 20 ms on A, perhaps 100 on another card | **Measure.** Costs nothing | None | A needs 18 to 22 ms more after a switch-on, B needed about 120 (M, older loader). The card is a guess for the reason. Same unit, two cards, the loader's own marks |
| 8 | **Enter Linux with the instruction cache on**. All caches on, as its EFI start does, would add little to it | 1.5 to 2 ms (E) | **Written**, in the next loader file `da698e313fec`, which is on no unit | Low | The first slice is 2.3 ms for 0.5 million instructions (M, G). [What runs without it](../kernel/bird-boot/README.md#the-instruction-cache-at-the-jump) |
| 9 | **Smaller bounce buffer** (`swiotlb=512`) | none | **Closed.** On A menu 99.5 and applications 420 ms, as without it (n=8). 1 MB more free memory | Low | G: starts with every device in place, and the boot core runs 37.1 instead of 37.8 million instructions |
| 10 | **Check files when they are used** (dm-verity, fs-verity) instead of before the mount | under 5 ms to applications once [the pack](BIRD_PACK.md) is on | **No** | A damaged release would show up in the middle of use | G: build 18's small files pack to 246 KB, 10 ms of card, and a start needs part of them anyway |
| 11 | **EROFS** instead of squashfs for SYSTEM | nothing that larger blocks in squashfs don't give too | **No** | Whole update chain | G: [below](#erofs) |
| 12 | **A player kept ready behind the menu** (Android's zygote, CRIU) | at most about 90 ms of a second game start, nothing for the first one, which waits for the same bytes | **Not by default.** One number is open: what it holds in memory at the menu | Two owners of the screen, and memory at all times | M: [the second start's parts](GAME_LAUNCH.md#the-second-start-about-185-ms-to-sound-and-242-to-picture-m): hand-over 11 ms, new process and settings 27, libraries 24, Mesa's search 30. A whole Game Boy game holds 43 MB. The [light player](PLAYING_GAMES.md) gives more for less |
| 13 | **Snapshot of a started system** (cameras, "snapshot boot") | 0 to 30 ms at best | **No.** [Counted now](#a-snapshot). Look again after the kernel split | High: made again for each card and build | - |
| 14 | **Link-time or profile-guided kernel** (LTO, AutoFDO) | not known | **Being tried on Dot's machine**, for games and for the start | Medium | Bytes, instructions before the menu and `play-calls.c`, against the same recipe |

Starting from other storage than the card is closed too: we know of no eMMC or flash chip on this board, and nothing reads one.

### Drivers side by side

**On for build 20, installed nowhere.** On A, build 19 from memory with the list on the kernel's line, medians (range) of 8: menu 92.5 ms (91 to 97) instead of 99.5 (97 to 104),
applications 410 (410 to 420) instead of 420 (410 to 450). Every device, number and kernel message as in the control. Owed: sleep and wake on a unit.

`drivers_beside=1` lets eleven drivers start on other cores: pins, DMA, card, thermal sensor, crypto, the power chip's ADC, the panel and the display's bus and clocks.
Buttons, sound, display, serial ports and USB keep their turn, because they hand out numbers that programs know. With all drivers (`=*`) USB came late and numbers moved.
`driver_async_probe=` on the kernel's line brings today's order back without a new build.

The boot core runs 5.2 of 37.9 million instructions less, so up to about 5 ms (E). The emulator can't show time. What was tested there on 2026-12-24 (G):

| Test | Result |
| --- | --- |
| 40 starts with real threads | Every device number as today. Only regulators change theirs, in both orders, and nothing uses them |
| [check-boot-order.py](../tools/cloud/check-boot-order.py) `--all-devices`, buses 1, 5 and 40 times slower | The 23 numbers we rely on and every other one match |
| 25 starts where each probe waits up to 5 ms at random and some drivers ask to come back later | The same devices as today's order with the same delays, 25 of 25 |
| Each listed driver made to fail for good | The same devices missing as today, 14 of 14 (two that Linux never starts side by side were still listed then) |
| Sleep and wake up to the devices' own calls | Every call answers 0. The order varies more than today, but among the 19 devices checked against pins, I2C, DMA, regulators, ADC and PWM none that sleeps before its supplier today slept after it. One exception with random delays: the GPU after the pins, which it doesn't use |

**The power chip's drivers write in an order that changes from start to start, and that is all right.** They wait for the same supplier, start beside each other since then and
share one bus. Six emulated starts of main's kernel on 2026-12-26 gave five orders for: the processor's voltage, the charge current and voltage, the temperature pin, the
detection of a charger and one supply's switch. A second reading found no case where the order matters: no driver switches charging on at the start, the charge settings are one
driver's and in one order, and registers that two drivers share end the same both ways. Every value was the same in every start. So nothing is put back in line.

**The display sometimes needs a second try, and always gets it.** In 2 of 71 starts on A with this list (0 of 480 without it) Linux wrote
"Couldn't bind all pipelines components" at 77 ms. The picture came at 88 and 93 ms instead of about 80, the menu at 98 and 102 instead of 92 (M). Read in the source of the kernel and its patches (nothing was tried):

- `sun50i-planes`, from ROCKNIX's display patch, needs the display's clock driver to have finished. That one now runs on another core, so planes can come too early and is put on Linux's list to try again.
  If the panel is ready before that second try, the mixers find no planes and the display goes on the same list. Of the errors a mixer can return, only this one fits: others that aren't "try again" print a line, and none did.
- Both answers are "try again" (`EPROBE_DEFER`), never a final error. Linux repeats the list after every driver that succeeds, notices one that succeeded in between, and empties it once more before `/init` starts.
  So the picture can come about 10 ms late, but this order can't make it stay away.
- The failed try leaves the mixer's two clocks counted once too often (the patch returns without giving them back). They then can't be switched off, which nothing on the handheld does today.
- **A second thing two cores can get wrong is fixed for the build after 20.** The pin driver counts the users of a pin bank's supply without a lock. One start in the emulator said
  "refcount_t: underflow" from `sunxi_pmx_free`, no start on A did. The supply was then taken twice and given back once, so it stays on, and build 20 doesn't need the fix.
  [sunxi-pin-supply.patch](../tools/system/sunxi-pin-supply.patch) adds the lock. Eight emulated starts with it came up as before. The fault could not be forced, so the proof is the code.
- To try next: `sun50i-de2-bus` and `sunxi-de2-clks` back in line, so planes always finds its clocks. It saves about 0.3 ms on average (2 in 71 times 10) and costs what these two probes take, not yet known. Only worth it if that is less.

### Brotli

Main's kernel, 15.1 MB unpacked, after [branch.py](../kernel/bird-boot/README.md#a-smaller-kernel-file) (G):

| | Bytes | Card time |
| --- | ---: | ---: |
| zstd 19, as planned | 5,564,316 | 234 ms |
| **Brotli 11, two pieces of equal packed size** | **5,121,995** | **215 ms** |

On build 18's kernel zstd 22 with a long window won 5 KB, and one Brotli piece 54 KB more than two. xz is smaller still, about 4.8 MB, but too slow to hide behind the read (E).
Unpacking takes 1.5 times zstd's instructions and six times its wrong branch guesses, so one core would finish after the read. Two cores, one piece each, start as soon as their piece arrives.
The pieces have to be equal **packed**, not unpacked: with uneven ones a PC waited 26 ms after the read, with equal ones 0.7. Brotli's built-in word list
(123 KB) isn't needed, so the loader stays small.

**On A (M),** a [first form of race.c](../tools/a53/unpack-race/race.c) with the bytes arriving at the card's speed, ms:

| | From the first byte to a whole kernel | of that after the last byte |
| --- | ---: | ---: |
| zstd, one core | 239.4 to 239.7 | 5.6 to 5.9 |
| **Brotli, two cores** | **227.6 to 227.9** | 12.4 to 12.7 |

That is 12 ms. In a real start the early archive is read after the kernel, about 35 ms, and the longer wait hides behind it. Then the whole 18.6 ms count,
less about 1.6 for a loader that is 37.5 KB larger (E). With [`late_archive`](LINUX_BEFORE_MENU.md) nothing hides it and 12 remain. A third core
has nothing to win while the archive hides the wait.

**Whole starts on A from memory (M, 2026-12-25),** today's smaller kernel in both forms, the same bird-boot, ten each in turn, all clean, ms:

| | zstd, 5,493,837 bytes | Two halves, 4,760,015 bytes |
| --- | ---: | ---: |
| Kernel read | 233.8 (233.4–233.9) | **204.1** (202.6–204.8) |
| Archive read | 35.3 | 35.5 |
| Unpacking still runs after that | 0 | 4.8 (4.7–5.8) |
| **bird-boot's first instruction to the menu** | 363.0 (361.0–366.0) | **338.5** (337.2–341.3) |
| Menu by Linux's clock | 92 | 92 |

The zstd kernel here had no [branch.py](../kernel/bird-boot/README.md#a-smaller-kernel-file); with it, 5.16 MB, the halves win about 11 ms (E). In these starts the decoder was the last to finish,
so `late_archive` would have won nothing on top. The optimizer's faster inner loop ends that: both halves at once take 152 ms on B instead of 237 (M).
Then `late_archive` gives the halves 33 ms (M, from memory), and its [card-cut trial](../kernel/bird-boot/README.md#a-card-that-was-still-sending) has passed. The kernel split needs it too: [all of them compared](KERNEL_SPLIT.md#against-the-two-half-kernel).

**The decoder alone on B (M, 2026-12-25),** bird-boot's own `halves.h` on today's smaller kernel already in memory, 1,416 MHz, medians of 24 in turn, always the same Image, ms:

| | First half | Second half |
| --- | ---: | ---: |
| As it was | 237.2 | 221.6 |
| Copies of 16 bytes as two instructions, as in zstd's files | 195.9 | 180.1 |
| And our own loop for usual commands | **151.6** | **135.3** |

bird-boot is built with `-fno-builtin`, so each `memcpy` of a fixed 16 bytes was a call. The setting is on for Brotli's files.
The loop ([brotli.patch](../kernel/bird-boot/README.md#brotlis-own-loop)) spends 202 million cycles on the first half, where the original spent 319. The file packed denser (below) takes the same 151.5 and 136.3.

**Whole starts on A with that decoder (M, 2026-12-25),** the same kernel in halves, eight each in turn: first instruction to the menu 339.4 to **332.1 ms**.
Nothing is left to wait for after the archive, so `late_archive`'s 35 ms count again. Against the zstd kernel that makes **about 31 ms** in all.
These sums, and the table above, leave out the 15 to 20 ms between the hand-over and the start of Linux's clock, the same for all.
200 rounds of the [stress run](../kernel/bird-boot/README.md): 0 wrong, the same sum as without the loop, the second half ready 8.2 to 8.5 ms after the last byte instead of 34 to 36.

**Denser, same decoder (cloud, 2026-12-25).** 40% of the packed file says how far back a copy starts, 15 bits each, and most copies are one instruction.
[pair.py](../kernel/bird-boot/pair.py) now tells Brotli that distances are multiples of four, gives it more rounds and a better context: 4,760,015 to 4,724,010 bytes,
**1.5 ms less reading** (E), the same Image and the same work for the decoder. That is about the end for this format: a second pass with the first one's
own code tables won another 0.3%, ten minutes of trying its other 14 settings 0.2%. Not taken either, all on one half of the code:
a list of common instructions with 16-bit numbers in their place (1.0% less, new loader code), call targets by number (0), the bytes or fields of an instruction
in seven other orders (all larger). LZMA would be 6% smaller, but has to decode bit by bit.

### More than two parts

2026-12-27. A card at 1.8 V would send 48 or 71 MB/s instead of 23.8, faster than two cores unpack Brotli. Do four parts on four cores pay for a new format?
Timed on B (M, build 24, 1,416 MHz, medians of 18, 204 of 204 rows the right Image) with [race.c](../tools/a53/unpack-race/race.c): the bytes arrive by the clock, no card, no loader.
From the first byte to the last word of the Image, ms. "Fast loops" are those of our Linux ([zstd-registers.patch](../tools/system/zstd-registers.patch)), which the loader's zstd doesn't have yet.

| Build 26's kernel, 10.6 MB | Bytes | 24 MB/s | 48 MB/s | 71 MB/s |
| --- | ---: | ---: | ---: | ---: |
| **Two Brotli halves, as today** | 3,443,077 | **147** | 107 | 107 |
| Four Brotli parts | 3,496,297 | 148 | 76 to 78 | 59 |
| Two zstd halves | 3,786,449 | 160 | 89 | 84 |
| Two zstd halves, fast loops | 3,786,449 | 159 | 83 | 72 |
| Four zstd parts, fast loops | 3,842,539 | 161 | 82 | 58 |

| The [split's](KERNEL_SPLIT.md) smaller front | Bytes | 24 MB/s | 48 MB/s | 71 MB/s |
| --- | ---: | ---: | ---: | ---: |
| Two Brotli halves | 1,494,147 | 69 | 58 | 58 |
| Four Brotli parts | 1,517,386 | 70 | 43 | 35 to 37 |
| One zstd piece, fast loops, one core | 1,611,208 | 72 | 53 | 52 |
| Two zstd halves | 1,631,640 | 70 | 44 | 41 |
| **Two zstd halves, fast loops** | 1,631,640 | **70** | **40** | **35** |
| Four zstd parts, fast loops | 1,653,464 | 69 | 38 | 30 |

- **No four-part format.** In front of the split two zstd halves do what four Brotli parts would, without a third and a fourth core to switch on, hand over and take back.
  Only for a whole kernel from a faster card would four parts win, 7 to 14 ms, and the split is the better way there.
- **For the split two zstd halves are the better file.** At today's speed they cost less than 1 ms, on a faster card they win 18 to 22. bird-boot's halves know only Brotli so far.
- **For today's whole kernel Brotli stays:** 12 ms sooner than zstd at 24 MB/s.
- **Four cores share the cache and the memory:** each needs 16% more cycles than alone, two need 8% more. A count of each part by itself misses that.
- The front's second Brotli half ends 7 ms after the last byte: its Image is four times as large as the first half's, most of it the zeros where the late code goes. The cut only looks at packed bytes.

Codex wrote a four-part program with its own format, tests and fuzzing. It works and stays on the branch `codex/four-part-unpack`.

### The power chip

Read on A under build 18, nothing written (M, [pmic-read.c](../tools/bench/pmic-read.c)): `20`=04 `21`=02 `22`=16 `24`=06 `25`=80 `26`=14 `27`=04, `2B` to `2F`=00.
Every rail stands in the first turn of the fast order, and that order is switched off.

**Register `24`, bit 2, is probably no 128 ms wait.** Its text reads "Check the PWROK Pin enable after all dcdc/ldo output valid 128ms", and it is on.
PWROK is the wire that holds the processor in reset. Paper alone can't prove it, but this speaks for a check that runs beside the start, not a delay in front of it:

- The sister chip [AXP2101](https://whycan.com/files/members/7106/AXP2101_Datasheet_V1.4.pdf) has the same bit in its register `25`, bit 4, and next to it a separate setting for the
  real delay from good rails to PWROK: 8, 16, 32 or 64 ms, preset at the factory. If the check held PWROK down for 128 ms, that setting would mean nothing.
- The [AXP717's sheet](https://server7.whycan.com/files/members/3946/AXP717_Datasheet_V1.2_en.pdf) says PWROK is let go once the rails have their voltage. It names no time and no register for a delay.
- So the likely meaning: up to 128 ms after the rails are good, the chip looks whether PWROK really went high, and so notices a board that is held in reset. Neither sheet says what it does then.

Switching the bit off would most likely gain nothing and lose a safety net. **Not proposed.** What remains possible is a release delay of 8 to 64 ms like the
sister chip's, which no documented AXP717 register changes. Linux uses register `24` only for the lowest system voltage and keeps the other bits
([driver](https://github.com/torvalds/linux/blob/master/drivers/power/supply/axp20x_battery.c)). What Anbernic's own loader does with it was not looked at.

The film from press to light settles it without a write: if clearly less than 128 ms lies between the end of the button hold and the counter's zero, the bit holds nothing up.

### EROFS

The 51 MB of files behind the first game, packed on a computer (G):

| | MB |
| --- | ---: |
| squashfs, 128 KB blocks, as now | 17.54 |
| squashfs, 512 KB blocks | 16.87 |
| EROFS, 64 KB | 17.49 |
| EROFS, 128 KB | 17.18, with sharing 17.01 |
| EROFS, 512 KB | 16.74 |

At the same block size it saves 2 to 3 percent, about 20 ms of card, and larger squashfs blocks save the same without a new format.
Larger blocks also read more for each small file, which is why SYSTEM has [128 KB](SD_CARD.md).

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
| Without code for newer processors (`only_a53`, [written before](CORTEX_A53.md#a-kernel-for-this-processor-only)) | 5,484,436 | 1.1 ms | 215 |
| **and drivers, sound, network, file systems with `-Os`** | **4,989,366** | **22 ms** | **220** |
| and everything with `-Os` | 4,627,298 | 37 ms | 254 |

Everything for size gives back about 10 of its 37 ms in slower code (E), and would slow every game a little. The mixed kernel keeps most of the gain and runs
only 2 percent more. Bootlin and Android both advise against `-Os` for a fast start, but
[their](https://bootlin.com/doc/training/boot-time/boot-time-slides.pdf) boards read fast and unpack slowly. Ours waits for the card.
This was the first test, and it exempted nothing. [The patch that came out of it](KERNEL_SPECIALIZATION.md#rarely-run-parts-for-size) keeps `-O2` for the kernel, memory, scheduler, card, graphics, sound's data path and buttons.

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
| Only the needed fifth of the kernel before the jump | Largest gain left. Works in the emulator, off | [KERNEL_SPLIT](KERNEL_SPLIT.md) |
| Archive arrives while Linux starts | Written, off | [LOADER_STUDY](LOADER_STUDY.md) |
| Drivers as modules | Paused, the split gives more | [BOOT_STAGES](BOOT_STAGES.md) |
| Read ahead what the last start read | Done | [SD_CARD](SD_CARD.md) |
| One packed file, two lines after the menu | Written, waits for A | [BIRD_PACK](BIRD_PACK.md), [APPS_READY_PATH](APPS_READY_PATH.md) |
| Menu or background before Linux | No | [MENU_BEFORE_LINUX](MENU_BEFORE_LINUX.md) |
| 1.8 V card modes | The chip could, but after a hang the boot ROM may not be able to read the card | [SD_CARD](SD_CARD.md#the-bus-is-at-its-limit) |
| No early archive | Loses the menu that works without a card | [BOOT_STAGES](BOOT_STAGES.md) |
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
