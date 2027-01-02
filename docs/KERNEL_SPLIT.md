# How much Linux has to arrive before the menu?

The card holds two ways to start the same system. `FAST` enters
Linux with the code it needs first. A verified block at a time,
the rest arrives while Linux runs. `KERNEL` holds the whole kernel
for the [other way in](BOOT_CONTRACT.md). Builds 44 and 45 use
the split.

**If the card stops answering**, two faults can look alike. The
switch can report that the card is gone while the card still
works. A read can time out while the switch still sees the card.
The [recovery experiment](#the-boot-card-while-code-is-missing)
is off. It kept all 720 short fault cases in the same start on
the [emulated board](#a-false-sample-and-a-missing-reply).
At the limits, the test requires a working disk after the restart.
The [cost](#cost-on-a-start-without-a-fault) and
[handheld timings](#on-the-handheld) cover starts without faults.
[The application study](APPS_READY_PATH.md) follows the work
behind the menu.

The remaining sections trace the earlier designs, starting with
[version A](#version-a-as-built), [the smaller first part](#the-smaller-first-part)
and [the split archive](#the-archive-in-two). The
[study of moving entire filesystems](#codexs-study-whole-file-systems-as-modules)
came first.

## Version A as built

The current recipe builds both the split and whole kernels. The
[link and wakeup experiments](../tools/kernel-split/README.md) are off.
`middle_tables` moves read-only tables with the code that uses them.
`first_blocks_ready` lets a worker wake as soon as its independent
block passes verification. Both need a fresh kernel and matching
archives for a timing comparison.

**A whole start with build 18's system reaches menu and applications and never waits for late code.** 3.87 of 9.7 MB of code
arrive after the jump. The kernel read before it shrinks from 4.55 to 3.08 MB, **62 ms less** (E, at 23,800 bytes a millisecond, both files M).
Late code in blocks of its own packs worse, so both files together grow by 0.28 MB, 12 ms (E): storage gains about 50 ms, not 62, if it waits for the card at all.
It needs `bird-boot` in the loader and the [late archive](../tools/system/late-archive.patch), which A has run from memory only.

| Part | Where |
| --- | --- |
| Linux's side: the first map, the handler for missing code, the thread that brings it in | [kernel-split.patch](../tools/system/kernel-split.patch), `kernel_split` in [kernel.sh](../tools/system/kernel.sh) |
| Link the late functions together, cut them out, pack both halves | [order.py, split.py](../tools/kernel-split/README.md#build-version-a) |
| Which functions a start needs | `ran.txt`, `verbose-ran.txt`, made anew by `needed.py` |
| The tests | `SPLIT=` in [check-bird-boot.py](../tools/cloud/check-bird-boot.py) |

What differs from the design further down:

- **The late code rides at the end of the archive's file**, from a page's start on. So no loader changes and U-Boot starts the same two files. A table in the front has each block's place, size and sum.
- **Unused clocks go off last**, when every block is in place and no core needs the card for code any more.
- **Two drivers register only when all late code is there and checked**, but not yet unpacked: the card's and the watchdog's. So a restart for bad data can
  only come while nothing is mounted, the loader's watchdog still runs, and nobody takes the card from the loader's read. The sums are over the packed bytes. That they unpack to the
  right code is tested when split.py makes the files.
- **A piece counts when the controller has finished the one after it.** The last one counts when controller and card say so.
- **The thread unpacks and checks a block in memory of its own, with interrupts on.** Only the copy into place, the cache work and the page entries have them off, well under
  a millisecond (E). Since 2026-12-25 it runs only when a core has nothing else to do. It stays off core 0, where the devices' interrupts go. A core that runs into missing code still does the whole block itself. Until 2026-12-25 the thread
  had interrupts off for the whole block, and [A showed the price](#on-a).
- The restart stops the card, sets the watchdog to half a second and only then prints why. All of it goes around Linux's drivers.

**Tried in the emulator, four real threads, bird-boot and U-Boot:** late code 0 to 300 ms after everything else, met by a task, a read, an interrupt, under a lock and on four cores at once.
The card stops in the archive, in the late code or at its end, the code never comes, comes after four seconds, is damaged, cut off or left out, and code
that is needed to bring code in or to wait for it: each ends in a restart for the right reason, about 10 s in all with the slow emulated card.

**What the whole start taught:** the audit's list, with the additions of two earlier rounds, still lacked about 240 functions that build 18's start runs
before its first mount. Each costs one wait, so a list made by hand never ends. `needed.py` reads one recorded start and gives the whole list. It has to be run for every kernel that ships.

**The card's supply while its read goes on,** by reading and from C's kernel log: Linux moves a rail only when it is outside its limits, and says so. C's log has one such line, for the speaker
at 1.8 V. The card's rail, `cldo3`, stays at its 3.3 V. The power chip's driver sets no mode or frequency here, and only the card's own driver asks for its pins.

### On A

2026-12-24, from memory with build 18's card, so nothing installed. The [module test](../tools/kernel-split/publish/README.md) passed. Then five starts each of the first trial kernels, alternated, each clean
and with 0 misses. Linux's uptime in ms, medians (M):

| | Menu | Storage | Applications |
| --- | ---: | ---: | ---: |
| Control, in one piece | 92 | 305 | 410 |
| Split, interrupts off for a whole block | 113 | 327 | 430 |

**The 21 ms were ours.** 35 blocks took 60 ms of one core (M), about 1.7 ms each, nearly back to back. The start waits for an answer from every core about a dozen times in that stretch (static
keys, expedited RCU, `stop_machine`; G), and each answer had to wait for the end of a block. The kernel's log shows it: 15 of the 21 ms pass between 22 and 44 ms, where the control waits for nothing.
The same waits would come after a start through bird-boot, so the estimate above needs the new thread to hold.

**The card's driver** came 22 ms late there too, because it waits for all blocks. That part belongs to the start from memory: after a loader's read the last block arrives
about 119 ms after the jump (E, 2.83 MB behind it), a block needs less time to unpack than to arrive (1.7 against 2.4 ms), and in the control the card reads those 119 ms before the jump instead.

**Second trial, 2026-12-25 (M, medians of five each, all clean):** the thread unpacks with interrupts on. Menu 100 (98 to 110) against 91, storage 330 against 307, applications 430 against 410.
Two starts missed nothing, three missed one function, `uart_get_divisor`: the emulated serial port never calls it. It is in front now
([list](../tools/kernel-split/verbose-ran.txt)). 9 of the 21 ms are left.

**Rehearsal, 2026-12-25 (M, medians of five each, all clean):** built with `BIRD_LATE_REHEARSE`, the kernel finds everything in memory but counts it as arrived at the card's speed, so times and misses
are those of a real start. Menu 107 (104 to 113) against 92, storage 349 against 305, applications 460 against 410. Every start missed one function, `soc_attribute_mode`, and
waited 5.4 to 9.0 ms for it: the emulated board has no such device. It is in front now. Without that wait the menu would come at about 99 (E). Two of the five had the
display's known second try, more than usual.

**What A really runs, 2026-12-25 (M, three starts):** built with `BIRD_LATE_RECORD`, every page of late code stays closed until its first use, and the log lists them all with their times.
236 to 239 uses in an ordinary start, 311 with a game, the same ones every time. **Only six come before 120 ms, when the last block arrives:** the temperature sensor, the
threaded interrupt of the card's socket and its pin. They and what they call are in front now (12 functions, 1.5 KB). The next three come at 145 ms, all later ones after 210.
A page tells only its first function, so the rehearsal has to confirm it.

**The rehearsal with that list, 2026-12-25 (M, medians of five each):** menu 102 (99 to 105) against 92, storage 349 (345 to 353) against 307, applications 460 (450 to 460) against 410.
Three of the five missed one function each, `sun8i_irq_thread` twice and `of_reserved_mem_device_release` once, and waited 2.3 to 5.1 ms. The two clean starts were no faster,
so most of the 10 ms has another cause. **In two halves through bird-boot,** the first two starts: four cores, all 35 blocks, menu 97 and 100. So core 1 and
missing code get on together on real caches. Everything on the six early pages is in front now, not only the first function of each (18 KB, 0.3 ms).

**The rehearsal whose unpacking gives way, 2026-12-25 (M, medians of five each):** menu 90 (89 to 93) against 92 (91 to 101), so the split costs Linux nothing there any more. In the two
starts that found the card in time, storage came at 346 and 349 against 310 and applications at 450 and 460 against 420. In two halves through bird-boot, one start: 91, 345, 460. That is the
card's driver, which waits 40 ms for the last byte. Two starts missed `woken_wake_function` for 1.6 ms; it is in front now.

### The card came too late for the shell

In the other three of those five starts the shell had given up on the card. `bird-wait-tf1` in the early archive waited 50 ms for it, and here the shell comes sooner and the card 40 ms later.
`check_disks` then went on with `LABEL=BIRD`: a full check of BIRD, after half a second of sleep if the card still wasn't there. Storage came at 469, 972 and 976 ms. Nothing was read wrong,
and the seal of the quick check was never asked. The logs of A show it: these three lack "Checking disk(s): /dev/mmcblk0p1".

**It isn't the split's alone:** whatever brings Linux to the shell sooner, or the card later, runs into the same limit. So the helper waits up to 500 ms now, on main for the build after 20.
**On A, from memory, 2026-12-25 (M):** with it every start took the quick path, 15 of 15 with the split.
In the emulator, with the split kernel's card held back 0.9 s, the old helper takes the general path at both starts, the new one takes the quick path and skips the check at the second.

### Where the split stands

**It stops here, off, until the loader file it needs is on A. The late archive's card-cut trial has passed (2026-12-25). No more rehearsals on A before that file.** The last ones, from memory, by Linux's own clock (M, medians, ms):

| | Starts | Menu | Storage | Applications |
| --- | ---: | ---: | ---: | ---: |
| Ordinary kernel | 5 | 91 | 304 | 410 |
| Split, zstd | 10 | 90 | 346 | 460 |
| Split, two halves | 5 | 91 | 349 | 460 |
| Ordinary kernel with [`card_find`](BOOT_STAGES.md#linux-finds-the-card) | 3 | 93 | 293 | 400 |
| Split, zstd, with `card_find` | 5 | 91 | 317 | 420 |

- **Inside Linux it costs nothing at the menu, 24 ms at storage and 20 at applications.** The card's driver has to wait for the last byte, 105 ms after Linux begins instead of 64.
- What it gains comes before Linux, and only an estimate says how much: the jump 57 ms sooner than whole halves with the late archive, in the table below. Only a start whose late code really
  arrives after the jump can show it.
- No missing function in the 15 starts without `card_find`. With it one start missed `gpio_keys_gpio_isr`, a button's interrupt, in front since. The other miss was the trial's own recorder.

### The smaller first part

2026-12-27, emulator only. In front now stands what a start runs **before the first mount**, not everything that a whole start runs. Until the first mount
nothing depends on the card, and nothing is mounted before all late code is there. A function that is needed after that and is late costs nothing: it has arrived.

| Two halves, bytes (M) | Read before Linux | After the jump |
| --- | ---: | ---: |
| Build 26, in one piece | 3.44 MB | the archive |
| Split, what a whole start runs in front | 2.58 MB | 2.57 MB and the archive |
| Split, what runs before the first mount | 1,477,486 | 2,531,181 and the archive |
| **The same, late code packed against the front** | **1,481,542** | **2,264,570** and the archive |
| **With what C needed sooner** | **1,493,263** | **2,249,419** and the archive |

- **The front ends about 80 ms sooner** than build 26's kernel (E, at 23,800 bytes a millisecond). By Linux's clock the menu should come as before, as in the last trials.
- **Late code is packed against the 1.98 MB in front that Linux never patches** (`bird_fixed` to `bird_fixed_end`), so what both have in common isn't sent twice: 264 KB, 11 ms of reading (E). Linux makes the
  same bytes from its own code and checks their sum first. A front from another build is refused there. Each block still stands on its own.
- **A second thread puts blocks in place while the others are still arriving,** only when a core has nothing else to do. The first one checks the sums and lets the card's driver go, as before.
- **The lists:** `needed.py` had left out functions that the linker calls weak, and gave their page to the one before. And the start for the list has to use **the exact words of a card's selector**:
  with the emulator's usual `console=ttyS0` nobody saw that a card's start needs `vt_console_setup`. With the list as it is now four complete starts, two of them with a card's words, had no miss.
  Only a handheld shows what its own chips need sooner, so the first start there is one of the kernel that writes it down (`BIRD_LATE_RECORD`).
- **On C from memory, two starts of the recording kernel, 2026-12-27:** both clean, C went back to its installed build by itself. Six functions weren't in the list, the same six in both, and the longest wait was 36 ms: a clock's
  fractional rate, the chip's name, a pin's interrupt, and what udev needs so early. They and everything they and the other early ones call are in front now, 140 functions, 28 KB, 11.7 KB packed.
  The last late byte was there about 101 ms after Linux began, and all of it in place 56 ms later.
- **Then a rule instead of single functions.** Two more starts on C with that front were clean too, but one missed one function and the other two: a power domain's switch and the thread of an interrupt,
  up to 4 ms. Others may come up in any start, because Linux calls them only through a pointer. So the late code now begins with everything that the functions of an early start take the address of (interrupt
  handlers, timers, work, a driver's operations) and what those call: 1,545 functions, 309 KB, there about 5 ms after the first late byte (E). In front all this would cost every start about 4 ms (E), at the
  beginning of the late code it costs nothing. The second thread then has it in place long before C asked for the first of them, at 46 ms (E, not on C yet).
- All 20 emulated cases pass with it: late, missing, short and damaged code, through bird-boot and U-Boot. So does a complete start from memory as `trial.py --late` does it.
- What decides now is the last byte. Storage waits for it, about 125 ms after Linux begins (E).

### In the order of a start

2026-12-27, emulator only. **On C the third kernel ran as hoped:** two recording starts, both clean, the pointer functions in place long before their use. The record also gave each block's time: the first was there
19.7 ms after the late code's thread began, then one every 2.4 to 3.3 ms, and putting one in place took about 2.8 ms (M). So the late code is there far sooner than most of what stood in front was needed, and the front
can end where the late code begins to arrive, not at the first mount.

| Two halves, bytes (M) | Read before Linux | After the jump |
| --- | ---: | ---: |
| What runs before the first mount, as above | 1,493,350 | 2,254,663 and the archive |
| What runs before late code arrives | 1,005,211 | |
| **The same, and the late functions' texts and tables late too** | **891,111** | **2,998,920** and the archive |

- **About 25 ms less to read before Linux** (E). The last late byte comes about 6 ms later, because the blocks pack worse than the front does.
- **The late code comes in the order of a start.** [before-mount.txt](../tools/kernel-split/before-mount.txt) is sorted by first use, and one line in it says where the late code is there in time. A function that is only
  called through a pointer stands beside whoever takes its address. What a start needs before the first mount ends at `bird_soon_end`.
- **Texts and tables travel with their functions,** when no other code refers to them. GCC gives each function's texts a section of its own. The linker would merge equal texts and leave them anywhere, so in a copy of
  `vmlinux.o` they are marked as ordinary data. Linux asks in places whether an address is constant (`kfree_const`), so `is_kernel_rodata()` knows the late part too.
- **What depends on the moment stays in front.** Without that, eight emulated starts were complete, but in each one to seven functions waited for their block: a scheduler class, a sleeping thread's timer, a check in
  the kernel log. Those run sooner or later from one start to the next. So whatever the scheduler, timers, interrupts, RCU, locks, work queues and the log may call from the front, and any start has used, is in front:
  16 KB packed, 0.7 ms (E). A list of single functions would never have ended.
- **Blocks after `bird_soon_end` are packed against the soon code as well,** which Linux still has in memory then: about 4 ms less to read (E).
- **The two threads ran ahead of ordinary work until the soon blocks were in place.** On C the second one had waited 14 ms for its turn. That was wrong: [what C's records said](#what-cs-records-said).
- Whoever comes too early still waits for its block and goes on. The checks and the card's wait for the last sum are as before. Three complete emulated starts with the final files had no miss,
  and all 21 emulated cases with late, missing and damaged code pass.
- **The restart could be canceled.** It sets the watchdog to half a second. The other cores run on in that time, and Linux's own driver for the watchdog could begin just then and set 16 s: one of the emulated cases ended in
  a start with one core lost, and fed on. The core that gave up now looks every millisecond and sets the half second again, up to 100 times. The test kernel does what that driver does, so the case can't pass by luck.
- **`kept` ends with every reset of the card.** When all late code was there already and the controller had not rested yet, a card that Linux reset kept the loader's clock instead of beginning at 400 kHz.
- **The failed start could be forgotten.** In the same half second `/init` can tell the loader that applications are ready and so clear the count of unfinished starts. The next start was then `START` again and
  not U-Boot. The core that restarts now looks at the count every millisecond until the watchdog bites.

### No zeros in front

2026-12-27, emulator and a count only. The front still held zeros where the late code goes, 6.9 MB, and bird-boot's Brotli makes those byte by byte: 72 ms of one core (E). So that gain wasn't true yet.

- **The late part now lies behind all the rest,** after `.bss`, the first page tables and the early stack, just before `_end` (`.bird_late`). The Image ends before it, so nobody unpacks or clears anything there. Linux
  knows the size from its head as before, and keeps the place. The front is 3,700,744 bytes instead of about 10.7 MB unpacked, and 895,882 packed (M). Late code is 2,999,575.
- **By [cycle count](CORTEX_A53.md) the two halves need 20.3 and 22.1 ms,** and arrive in 37.6. Before, one of them needed 89.5. So both cores wait for the card, and are done about 1 ms after its last byte (E).
- What it needed in Linux: the first page tables map the image only up to there and leave the late part's entries empty. Linux's own tables map it in pages of 4 KB. What asks "is this Linux's code?" or "is this
  constant?" knows the place.
- [audit-settled.py](../tools/kernel-split/audit-settled.py) counts 0 places in the late part that Linux would patch before it's there.

### What C's records said

2026-12-27, two recording starts on C from memory, with the front from "In the order of a start". Both clean (M).

- **The thread that puts blocks in place held up the whole start for 26 ms.** It ran ahead of ordinary work until the soon blocks were in place, 47 ms, and the start's own thread stood still from 17 to 43 ms, in both
  records. The record before, where that thread gave way, has no such gap. Most likely Linux waited for one of its ordinary threads on that core. So that thread gives way to everything again, from its first
  block on. Only the short one, which checks sums as they arrive, runs ahead.
- **Linux went on with the card session of the loader** ([card-kept.patch](../tools/system/card-kept.patch)): 4 to 5 ms instead of 17 until TF1's card is there.
- The next two records had neither the gap nor the 46 to 48 ms that the zeros took (M).

### From the loader's first instruction

2026-12-27, C from memory. Linux's clock starts at the jump, so a jump that comes sooner makes every later time by it look longer. These times count from the loader's first instruction, ms (M). Two single starts of the
recording kernel each, build 26 is the median of ten.

| | Jump | Last late byte | Menu | Storage | Applications |
| --- | ---: | ---: | ---: | ---: | ---: |
| Build 26 | 158 | | 219 | 305 | 373 |
| Split, zeros in front | 94, 95 | | 193, 184 | 286 | 364, 354 |
| Split, no zeros in front | 49, 48 | 192, 192 | 125, 136 | 269, 271 | 329, 338 |

- **The menu came about 90 ms sooner, storage only 35.** The card's driver waited for the last late byte. 1.8 MB of the late code, 77 ms of reading, are functions that no recorded start ever ran.
- **By its own clock Linux needed 16 to 28 ms more to the menu.** In one start the sound's driver stood still for 10 ms: C ran `dapm_seq_run_coalesced`, no emulated start did, so it lay far behind, and what
  it was packed against had to be unpacked first. In both starts about five blocks were needed before their turn, up to 3.6 ms each.

### The card's driver before the last byte

2026-12-27. The late code now has three parts: up to `bird_soon_end` what C ran before its card was in use, up to `bird_driver_end` what it ran until its applications were ready, all of the card's driver and what a button's
event goes through, and then the rest. **START reads only the archive and the first two parts, 14 of 53 blocks. When they are there and right the card's driver begins,** and Linux reads the
rest itself. So no read is ever stopped.

- **KERNEL says how much START leaves,** in the last eight of its first 64 bytes. A START that doesn't know them reads everything, and then the driver waits for all of it as before. The new one does that too if the first stage didn't
  keep the boot ROM's session with the card, or if the card doesn't count in sectors: Linux couldn't read it either.
- **Between that read and the driver** Linux has the controller as START left it, set up for the card. A core that needs more reads it that way. While START's own read still runs, it waits.
- **A core can read what it needs at any moment,** whatever it holds or has interrupted. So the order of the late code decides how long somebody waits, not whether a start is right.
- **While the driver sets the card up it leaves the controller alone.** It would reset it and speak to the card for some 5 ms, and in that time nobody else could read. But the card is set up already, by START, at the speed and width that
  Linux would choose. So the driver takes its interrupt, clocks and pins, and asks the few things it has to know (is the card there, its number, its modes) through the code that also reads what is missing. The card tells its number only while
  it isn't selected, so that is one step with all interrupts off: let go, ask, select again. Then the driver takes the controller, with a few registers and no reset, and from then on a core reads in between its commands.
- **Between two halves of a command** a read would change its meaning: after CMD55 the card takes the next command for one of another kind. A core that reads just then sends a harmless command first, and CMD55 once more behind its read.
- **When nobody wants the card for 2 ms** the thread reads the next piece, 32 KB. If the card is never idle, it begins after 5 s.
- **A core that needs some of it sooner reads it itself,** in the exception, interrupts off: `bird_card_read()` in [kernel-split.patch](../tools/system/kernel-split.patch). It waits until the driver's own request
  is over, keeps the result for the driver, reads its block with a command and a list of its own, and leaves the controller as it was. The driver then finds its interrupt pending as if nothing had been in between.
- **A read that fails is repeated.** After more than five for the same core the start ends and U-Boot, which reads everything itself, is next, as with a damaged block before. Someone may have
  mounted storage by then, so for the card that is like a pulled battery. It takes a card that can't read the same place six times and a start that needs just that code.
  `/init` clears the loader's count of unfinished starts when applications are ready, and some code may still be on the card then. So the restart writes that count itself, or the same kernel would begin again and again.
- **Sleep, switching off and a card that Linux switches off or resets** first read all that is missing. If that takes more than 5 s, there is no sleep. Printing an error about the card may itself need missing code, so the driver's own messages come after its commands.
- **Whoever writes to the place of that code waits until it is read.** A new start archive takes the old one's name, and then its place on the card belongs to anyone. The driver looks at each write's address,
  and an erase waits before its first command, because the card forgets the area when something else comes in between.
- **After a read that failed** the driver's thread tells the card to stop, now with interrupts off, so nobody can find that half sent.
- **A slow card may take its time.** Whoever waits gives up when the card has sent nothing new for 3 s, not 3 s after the beginning. The loader's watchdog ends a start after 16 s in all.
- **If a sum is wrong,** all of the block is read again.
- **What C ran is in the lists.** [handheld-ran.txt](../tools/kernel-split/handheld-ran.txt) has the late functions that A and C used in ten seconds, 11,463 from ten starts, in the order of the last four. The first six starts had 9,009. Two starts differ in about eleven of them. The first 5,100 were used before
  the card was, and the next 1,500 before applications were ready. The kernel before this one had 2.3 MB of functions in front of the driver.
- **Two threads put blocks in place,** both only on cores with nothing else to do. One of them fell up to 26 ms behind the card.
- **zstd fetches ahead.** The blocks refer to up to 2.5 MB of other code, far more than the cache holds. Told to ask for each piece eight steps early, it needs 2.1 ms for a block of 128 KB instead of 2.7 (M, C at the menu,
  every block faster). SYSTEM's own blocks don't change, they refer to nothing outside themselves.
- **[audit-settled.py](../tools/kernel-split/audit-settled.py) follows every direct call** from where a core in missing code begins: 90 functions, all in front. One late function there would end every start that needs it.

The emulated cases: 25 as before, and 26 with code still on the card. Late code is needed from a task, an interrupt, with a lock held, on four cores at once, at the end of the driver's own request and seven
times at a moment of chance, while one program reads the card and another writes to it, and both compare. Then the same while a read of it arrives damaged, unanswered, cut off or 0.3 s late, four times each.
Then 300 more reads at any moment on any core, a card under another address, one that Linux resets in between, one that can't be read at all, a file written over the code, sleep and switching off.
And right before the driver begins: by three threads of which two must not sleep, the same with four damaged reads, by core 0 with its interrupts off and by the thread that begins the driver. At every step and every command with which the driver sets the card up, by the core that sends it or by the one that takes the card's interrupts. And at no
particular moment meanwhile, by timers on all four cores. The kernel before this one fails the last four.
The same three threads and core 0 while START's read still runs, and when it is over and the driver isn't due yet, also with damaged reads. And a start whose first stage had to set up the card itself.
And code that can't be read after `/init` has cleared the loader's count, and when Linux wants to sleep.

**The first start on C did not come up (M, 2026-12-27).** From memory, one start of a recording kernel that still stopped the loader's read in the middle. C restarted by itself into its installed build, with its card and its saves as before.

**The cause:** Linux's own reads also waited for a bit of the controller that says "a piece has been received". C's controller sets it only while its interrupt is asked for, and these reads don't ask. The next kernel, which wrote down
every step, shows the bit missing in all 28 of them (M). The emulated controller always set it. Since it does as C's does, the kernel that failed on C fails there too, "the card can't be read", and without that change it
starts. `bird_card_read()` no longer looks at that bit, and the loader never did.

**That next kernel came up on C (M, one start):** the card there at 76 ms and storage at 182 by Linux's own clock, 61 and 40 ms sooner than with the last byte first. Linux read the rest in 61 parts without an error, 13 of its 32 blocks for a core that waited.

So that the next failure tells where it ends, a recording kernel leaves its last words (`bird-late-trail.h`): each step, the card's commands, each core that needs missing code, and at the end what every task waits for. They go where Linux keeps
the words of a crash ([CRASH_LOG](CRASH_LOG.md)), so the next start files them on the card. Four words of the clock hold the last line, for a unit whose memory loses the rest. When all of the code came, the start
empties the crash record and has the same lines in its own log. The clock's words stay as they are. Tried in the emulator with a card that fails: once stuck, once restarting by itself. Every line came through, and the collector files it as a crash.
A kernel without the record can say it too: `-DBIRD_LATE_WHY` for `bird-late.o` alone keeps the reason of every restart that it makes itself or that `/init` asks for, a failed read, and the first two steps of `/init`,
and leaves the rest of the timing alone. START does the same with `WHY=1` ([build.sh](../kernel/bird-boot/build.sh)). Both are for trials. With the switch off START has the same bytes as without the change.

**The record is by function now.** Until then every page of late code stayed closed until its first use, and a page told only its first function. Now each late function begins with a breakpoint, and whoever comes first writes
down the time, the core and whether that was in an interrupt, and puts the function's own first instruction back. [used.py](../tools/kernel-split/used.py) puts names to it.

By the records storage, applications and a first game should come 45 to 54 ms sooner than with the last kernel (E).

### The boot card while code is missing

The build uses all three guard patches together. See [split-card-guard.patch](../tools/system/split-card-guard.patch)
and the requirements in [kernel.sh](../tools/system/kernel.sh). It needs the
kept card, the split kernel, the fast card support and a whole kernel in
the same build. There is no change to START, the card voltage or the files
that the updater accepts.

**Two different failures.** The boot slot has a switch on PF6. The first
scan in `mmc_rescan` can see “no card” once, turn off the controller and
end without finding the disk. The card can still answer every read. With
no further edge on the switch, the next scan need never come. This
happens before the retry in the code that attaches an SD card. An
unanswered read has a different end. One is retried. Six failed reads of
the same block by a waiting core bring the watchdog restart even with
the switch always right. Neither observation tells us which happened
first on a handheld.

**Who can still use the controller.** START has just read this card. Keep
its session until the driver takes over or Linux has all its code.
Waiting until all the code is there before starting the driver would
also avoid the overlap. It would put every last read in front of storage.

- On a negative sample on the boot slot with code still out, sample
  again after 1, 2 and 4 ms. The first positive answer continues the
  same scan. Four negatives ask for a restart. An empty second slot and
  removal after the handover still follow the ordinary driver.
- A core that needs a block now allows seven failed attempts. Between
  attempts it gives back the controller and waits 64, 128, 256, 512,
  1,024 and 2,048 µs at most, less if another core finishes the block.
  It may have interrupted the scheduler, so it cannot sleep. A timeout
  retries the missing piece. A wrong checksum needs the whole block again.
- To reset or turn off the controller the driver first gets what is
  missing. If that fails it calls for a restart. It refuses a write
  over those sectors or the start of an erase if it cannot read them.
  This path can sleep and has a two-second limit.
- The thread that brings the rest allows 16 failures on a block. It
  sleeps between them, up to 800 ms at a time. If it cannot get the
  controller at all, the existing three-second limit without progress
  applies after the first five seconds allowed for other work.

[The link check](../tools/kernel-split/audit-settled.py) also inspects
the recheck and the two functions that drain the card before a reset.
Their own instructions and direct branch targets must be available
by the time the driver starts. The check cannot follow an arbitrary
function pointer. The board test exercises the boot slot's actual
card-detect callback.

A restart records an unfinished start even if applications are already
ready. Checking the count every millisecond leaves a gap before the
watchdog fires. A concurrent clear through the RTC driver can still
arrive in that gap. [The same switch](../tools/system/split-card-count.patch)
makes that driver refuse the clear once a restart begins. An earlier
writer gets up to 1 ms to finish one store and readback with interrupts
off. The linked code check requires the writer to fit in the front
or in one of the 128 KiB blocks that came with the driver. The first
instruction can fault before the writer claims the word. Then the
whole block is executable. The writer calls no other code. This adds
no card read. It adds one RTC read after applications are ready.

U-Boot then loads the **whole** kernel. The card must be readable
again. No software can finish starting from a card that is gone for
good. A restart after mounting storage still carries the risk of an
abrupt power loss.

[The model](../tools/kernel-split/model/README.md) explores the order of
the samples, the reads, a reset and requests from the driver. It checks
that up to three negative answers and six missed reads can finish on the
first start. Its limits are counts. [The H700 test](../tools/cloud/README.md#the-boot-card-during-the-split-start)
checks actual commands against the block table of the test kernel. It
also follows the restart, including a failure after clearing the
unfinished count, and asks the next kernel to read a file on the disk.

#### A false sample and a missing reply

**Emulated on the H700.** The table gives the outcome of each
requested order at every late read of each test link. A block can
need several commands. Count each piece, including either
request for a shared sector. Identify it by sector and request
length. The original link has 79 pieces, the guarded link 80.
They include test code that can force the need for a block.
The normal links have 79 each.

The test starts before Linux. It observes the card switch, each
command and the controller's interrupt status. On success, require
all the late code, no attempt to turn the card off with code still
out, and a real read of the selector from disk. On restart require
the watchdog, the whole kernel and the disk. The protected runs
also have to match the requested injection count and order.
See [how to repeat the test](../tools/cloud/README.md#the-boot-card-during-the-split-start).

The switch sits before attachment, with the MMC host claimed.
A fault in another core can bring in a block at that point. It
cannot retire the guard. Only the background reader drops
`itself`, after accounting for the last block. That reader must
obtain the driver's card with `bird_card_begin`. On the first
scan the loader still owns the controller. On the normal path,
`sunxi_mmc_ask` transfers it after selecting the card in
`mmc_attach_sd_kept`. The scan that rejected the card never got
that far. Rechecking at attachment would be too late.

A recovered start here means that the same kernel read the selector.
A whole kernel in this table means that a new start read it.

| Requested order | Original, 79 cases per row | Guard, 80 cases per row |
| --- | --- | --- |
| A false reading alone | Lost the disk in all 79 | All 80 recovered |
| One timeout alone | All 79 recovered | All 80 recovered |
| Six timeouts alone | 79 used the whole kernel after one restart | All 80 recovered |
| One timeout before the false reading | Lost the disk in all 79 | All 80 recovered |
| One timeout between the false reading and recheck | Lost the disk in all 79, no second sample | All 80 recovered |
| One timeout after a second sample | Lost the disk in all 79, no second sample | All 80 recovered |
| Six timeouts before the false reading | 79 used the whole kernel after two restarts | All 80 recovered |
| Six timeouts between the false reading and recheck | 79 used the whole kernel after one restart | All 80 recovered |
| Six timeouts after a second sample | 54 used the whole kernel after one restart, 25 lost the disk | All 80 recovered |

Of 711 original cases, 79 finished in the same start, 291 needed
the whole kernel and 341 lost the disk. **A single false PF6 reading
can lose the disk on its own.** One unanswered read by itself recovered
at every position. Six unanswered reads can exhaust the old retries
even with the card detect pin steady. All 720 guarded cases finished
in the same start. These results identify two independent ways to fail.
They cannot identify what caused a particular physical card to stop
answering.

The original driver could not reach every requested order. In a
lost start it never sampled the switch again. In the last row
the old handover spent five attempts trying to read before a reset.
It could leave the disk off or strand a core that needed code.
In the second case a three-second wait without progress led to
the restart. No sixth missed reply was injected. A good sample
on a recovery start cannot complete the requested order. With six
timeouts requested before the first false reading the driver
restarted first. That reading then cost another restart.

The sweep stopped a lost start at the attempted power-off with
code outstanding and a failed check for the disk. Three separate
runs kept the full wait. The mount still had no device at 88.459 s
with only the false reading. With six misses requested after the
recheck at the first piece of blocks 48 and 60, the same result
came at 89.048 and 88.648 s on the guest clock. Those times
establish event order in emulation. They cannot predict a wait
on hardware.

**Ordinary links.** Remove the code that can force demand. Start
the original link once without an injection. Check the guarded
link once without an injection, then with one missing reply at
each of its 79 late reads. All 81 read the selector in the same
start. One, two and three consecutive false switch readings each
recovered in the same start. Four caused one restart, then a
successful read with the whole kernel.

**Limits with the test probes.** In 20 further guest cases with
the guard, 11 finished in the same start and nine read the
selector with the whole kernel. These include the edges of the
retry counts and the race with a clear of the unfinished count.
A reboot alone does not count as recovery.

#### Where a restart becomes useful

The small test ends with a real disk read. A second set of tests on
the emulated H700 carried on to the menu and the application file
using [the application test image](APPS_READY_PATH.md#counting-the-card-commands).
These tests use the ordinary driver, without the code that can make
a core demand a block at a chosen time.

- **Limits.** One or three false samples, or one false sample and
  six timeouts at the first late address, finished on the split path.
  Four false samples, or one false sample and 16 timeouts, restarted
  through U-Boot. Both reached the menu and applications with the
  whole kernel.
- **An ordinary request in progress.** Miss the answer to CMD18 at
  sector 0 during the partition scan, or at 32,768 for the boot
  volume. Repeat each with a false card reading. The partition scan
  stalled before the first of 79 late reads. For the boot volume,
  66 or 72 had already been issued. All four reached the menu and
  applications. Linux counted zero errors in the late reader. The
  error belonged to a different user of the same controller.
- **The images used for timing.** Use the guard alone, the
  earlier files and lookups, and the four native configurations
  [tested together or in pairs](APPS_READY_PATH.md#two-waits-in-the-native-continuation).
  Choose the first, 40th and last commands by address in the
  79 late reads. Require six missed replies at exactly that
  address and length. Use one false card reading at either end,
  three in the middle. In all 18 starts the missed replies came
  after the switch had read present again. The driver finished
  in the same start. All 18 reached the menu and applications.
  The trial volume took 96 reads in each case, the ordinary 90
  and the six retries. Its bytes matched the image used on the
  handheld. The observer was on a separate synthetic volume.

A disk that has gone away for good still cannot supply a second
kernel. A restart also cannot repair an interrupted write to another
file. The bound here is on the attempts to bring in Linux.
It assumes the card works again for the recovery start.
After an interruption the [checks on DATA](ONE_BUILD_UPDATE.md#checking-data-after-an-interrupted-write)
are a separate question. A successful read from the whole kernel
says nothing about ownership of the clusters on that volume.

#### Cost on a start without a fault

This is a count for one pair of Linux 7.0.11 links, GCC 14.4. Both
used the same layout and early files as build 44. Only the guard
changed. Neither had the switches for injecting faults. Regenerate
the counts when the compiler or the split changes.

| Payload, in sectors of 512 bytes | Ordinary | Guard |
| --- | ---: | ---: |
| Front file | 899 | 899 |
| Prefix of the archive, including the middle | 3,793 | 3,793 |
| Remaining reads by Linux | 4,333 | 4,332 |
| Total | 9,025 | 9,024 |

The front grew from 460,023 to 460,128 bytes. Both links leave
40 blocks for Linux in 79 reads. Rounding and shared sectors matter.
These are counts from the files. In a separate run on the emulated
H700 the archive also held the memory trial's watchdog script. Each
prefix grew by eight sectors. The trace gave 9,033 and 9,032
sectors for the same three rows. Counting all reads of the trial
volume, including the filesystem and selector, gave 90 commands and
9,351 and 9,350 sectors. That volume is distinct from the disk used
for the menu and applications.

The [instruction counter](../tools/cloud/README.md#the-boot-card-during-the-split-start)
ran on another pair of H700 starts with the same kernel code and
the disk test's own early archive. Count each A64 instruction reached
in the affected functions across all cores. Include the clear of the
unfinished count even though it can happen after the menu is usable.

| Executed in the guest | Ordinary | Guard |
| --- | ---: | ---: |
| `mmc_rescan`, three entries | 182 | 183 |
| `sunxi_mmc_request`, 36 entries | 5,412 | 5,412 |
| `sunxi_mmc_set_ios`, 14 entries | 455 | 455 |
| RTC write and count writer, one write | 21 | 60 |
| Negative samples, retries, resets and restarts | 0 | 0 |
| Subtotal outside the two readers below | 6,070 | 6,110 |
| `bird_late_background`, including quiet periods | 8,110 | 8,113 |
| `bird_late_serve`, including spins | 539,772 | 759,132 |

Those functions contain 2,074 and 2,262 instructions in the two
executables. On the successful path above the extra 40 instructions
outside the readers comprise one in the scan and 39 around the RTC
write. The two readers also change. The large difference in the
last row is sensitive to when the emulated card answers and the
other cores run. Even counting can change the number of spins. A
second pair of counts gave 40,215 and 50,958 executions in the same
functions **excluding** the RTC and restart code. An estimate using
the first of that pair's wait counts in both links gives 40,215 and
39,968. It assumes the same 40 completed blocks, seven busy attempts,
318 quiet polls and 517 and 518 trips through the two waiting loops.
The estimate and the raw counters cannot predict a time on a handheld.

#### On the handheld

**Measured**, 24 pairs on one RG34XX-SP at 150 MHz. Twelve pairs
compared just the two kernels in alternating order. Twelve more
came from the comparison of four configurations in
[the application study](APPS_READY_PATH.md#publication-and-taking-over-the-menu).
Both kernels use the usual startup programs. Each temporary start
uses build 44 from memory and the same return path. Time from
`uboot_init_f`, which the trial enters after the hardware is up.
The first two numbers on each row are medians in ms. The change
is the median of the 24 paired differences. The bounds use the
seventh and eighteenth differences in order. For independent
pairs with a common continuous median these give 97.73% coverage.
They describe one card under repeated trials.

| End point | Ordinary | Guard | Paired change in ms (bounds) |
| --- | ---: | ---: | ---: |
| Jump to Linux | 33.89 | 33.83 | −0.06 (−0.08 to −0.02) |
| Menu with input | 104.83 | 105.37 | +0.05 (−0.89 to +3.00) |
| Storage in menu | 175.76 | 176.37 | +0.51 (−1.35 to +3.49) |
| Application stamp | 216.30 | 213.60 | −0.38 (−4.84 to +4.80) |
| Last block | 928.90 | 963.14 | +30.34 (−38.81 to +53.01) |

The usable menu and application stamp each came earlier in 12 of
24 pairs. The longest wait by a core for late code changed by
0.00 ms in the median (−0.04 to +0.40). The guard introduced no
additional command or delay for a good card sample. These results
show no repeatable delay to input or publication. They cannot
establish identical times.

The last row includes periods when the background reader yields the
card to other work. The last block arrived after publication in all
48 starts. It arrived earlier with the guard in 9 of 24 pairs. The
change ranged from −104.46 to +168.61 ms. The second set of 12
alone gave −0.49 ms in the median. Keep this interval in any repeat
test, especially with a choice that needs late code immediately.

#### A restart with writable storage

**Revision to the experiment, still off.** A disk read on the second
start can succeed even if the restart lost data on the first. The
first guard above went straight to the watchdog after the sixteenth
background failure. With DATA in use this left a new exFAT warning
on the emulated H700. A separate [test with a deleted file](../tools/cloud/README.md#the-boot-card-during-the-split-start)
found the dirty mark and one unclaimed 128 KiB cluster after a
successful `syncfs`. Closing the last descriptor frees the space.

[The revised reader](../tools/system/split-card-close.patch)
has returned the controller by then. If PID 1 blocks SIGINT for
its signalfd, ask for the ordinary restart. PID 1 stops the writers
and puts writable storage away. The reboot notifier then starts
the watchdog with the count for the whole kernel, even if shutdown
has just cleared the count. A reboot already under way gives the
reader up to five seconds to finish. If code is still missing, the
notifier requires the whole kernel too.

Give a listener up to 180 seconds for the existing shutdown waits.
With no listener restart at once. A core in an exception still
needs its short independent way out. Flushing the filesystem there
could wait for the very code or lock that the core interrupted.
Neither the deadline nor a watchdog protects an interrupted write.
A stuck process, loss of power or an unreadable card can still leave
a volume needing offline attention. Making DATA wait for all the
background reads on every startup would delay ordinary use.

The link check covers the new request and the reboot notifier,
including the targets of direct branches. It rejected a version that
itself needed code left on the card. [The shutdown model](../tools/kernel-split/model/README.md#at-the-limit-after-the-card-is-mounted)
checks the order with a concurrent user restart, the final close, the
count and a stalled listener.

**Emulated.** On the revised ordinary link, withhold one reply
at each of the 79 pieces in separate boots. All 79 read the file
on the first start. Eight other checks gave five direct starts
and three whole-kernel recoveries. With the test probes the
21 boundary cases gave 11 direct starts and ten recoveries.
The 720 ordered trials above describe the first guard. The
revised link has separate evidence.

The deleted-file test now sees the close,
an ordinary unmount and a successful read by the whole kernel.
An independent offline allocation walk on the virtual card found
no dirty mark or unclaimed space. With the ordinary PID 1, the menu
and Input tester worked on both sides of two restarts. Each followed
16 missed replies at the last piece, even when 48 were armed.
Stopping a separate run at the first watchdog, before the next
mount, found both flags clear and all 22,920 clusters accounted for.

Two additional guest runs requested a user restart one and seven
seconds after opening the file. The first preempted the retries at
13 misses, the second overlapped the sixteenth. Both closed DATA,
reached the whole kernel and passed the offline walk. With a listener
deliberately stalled after taking SIGINT, the watchdog request came
180.279 seconds later by Linux's clock. The whole kernel ran but
the storage check correctly failed on the dirty mark and a lost
cluster. Compare intervals on [the same clock](EMULATED_CARD.md#the-clock-in-the-command-trace).

**Cost of the revision.** Repeat the counts with GCC 14.4 and the
same early programs. The ordinary front is 460,023 bytes. The revised
front is 460,248 bytes. Both need 899 sectors, a prefix of 3,793 and
4,333 in the same 79 late requests. Total 9,025 each. The two trial
volumes each added eight sectors to that prefix. The emulator saw
90 reads and 9,351 sectors from each, including the filesystem.

Include the notifier and request in the set of counted functions.
This gives 2,091 and 2,343 linked instructions. Neither function
ran in the fault-free count. The subtotal outside the readers was
again 6,070 and 6,110. The background thread accounted for 7,924
and 7,305, and `bird_late_serve` for 1,700 and 24,528 instructions
including spins. These last counts vary with scheduling.

**Measured on one handheld.** Twelve alternating pairs with
the ordinary early programs, same memory entry and clock as above.
The bounds are the third and tenth paired changes in order.
The two kernels differed only in the revised guard. The earlier
application experiments used the first guard.

| End point or interval in ms | Ordinary | Revised | Median paired change | Interval | Earlier | Range of changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Menu with input | 103.89 | 104.12 | +0.89 | -0.68 to +1.68 | 4/12 | -4.48 to +5.78 |
| Storage in menu | 176.48 | 174.24 | -2.00 | -3.75 to +0.68 | 9/12 | -8.48 to +2.74 |
| Application stamp | 215.04 | 212.16 | -1.37 | -7.82 to +1.75 | 8/12 | -13.96 to +11.90 |
| Adopts menu | 314.00 | 313.62 | -0.71 | -10.75 to +7.84 | 8/12 | -19.21 to +17.78 |
| Last block | 929.27 | 939.78 | +4.17 | -65.34 to +49.61 | 4/12 | -210.44 to +108.21 |
| Longest wait for code | 0.56 | 0.00 | 0.00 | -1.20 to +0.40 | 5/12 | -1.61 to +1.55 |

Each of the 24 starts read all 79 pieces without error.
Each interval of paired changes includes zero. These results
concern memory starts, with storage and the menu
available before the last block. They cannot establish an equal
time to a first launch that needs outstanding code.

### Against the two-half kernel

From bird-boot's first instruction, ms, for the build after 20: Linux's own start 13 ms shorter ([four cuts](LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a), M), three fewer card reads,
the faster decoder, and both cores done 2.5 ms after the last byte. File sizes are G (cloud, GCC 14.2), read at 23.45 MB/s. All times are E, built from A's: 332 from the first instruction
to the menu with today's halves (M), 81 from the jump to the menu, 208 from there to applications, and what the rehearsal lost by Linux's clock, nothing at the menu and 40 at applications. `card_find` isn't in it: it takes about 10 ms from every row's applications, and 30 from the split's.

| Kernel, always two halves | Read before Linux | Jump | **Menu** | Applications | Needs the card-cut trial |
| --- | ---: | ---: | ---: | ---: | --- |
| Main today | 4.72 MB and the archive | 240 | 319 | 527 | no |
| With `nameless`, `unused_calls_off`, `only_a53` | 3.90 MB and the archive | 205 | 284 | 492 | no |
| The same and the late archive | 3.90 MB | 171 | 252 | 460 | yes |
| **The same and the split** | 2.58 MB | 114 | **195** | 443 | yes |

- **The split still wins the menu, by about 57 ms. Applications come out level or a little sooner,** 17 ms by this sum. A shows their time in steps of 10.
- **The smaller kernel helps the split too.** Its front falls from 3.60 to 2.58 MB, because the names and what newer processors need lie mostly there. So it saves 57 ms of reading
  before the jump, where it saved 48. All that comes after the jump falls from 2.83 to 2.57 MB.
- **What applications pay:** the card's driver would begin about 86 ms after the jump, but the last byte comes at 110, and then the last blocks are unpacked and checked. Both files
  together are 0.40 MB larger than whole ones, 17 ms.
- Weakest numbers: the 0 and the 40, which rest on build 18's programs and an older kernel, and that nobody has read a card across the jump on a unit yet.

**What took the 10 at the menu away, 2026-12-25:** the thread that unpacks had the same priority as the start's own work, and the card's driver waited for code it doesn't need, only to be sure
that it is right. Now the thread gives way to everything, and the drivers wait for checked bytes. The price: code that is needed before its turn is unpacked by whoever needs it, about 2 ms
each time. All 18 emulated cases pass, and a complete start with nothing missed.

**Next:** a loader file on A. The late archive's card-cut trial has passed.

**The later cut of the halves on A (M, 2026-12-25):** both cores done 3.1 to 3.3 ms after the last byte instead of 4.9 to 5.2, five runs of 200 rounds each, 0 wrong. The table counts on 2.5.

**What it takes:** `held_core=1` beside `kernel_split=1`, and `split.py --halves`. Late blocks stay in zstd, which Linux unpacks itself. bird-boot is unchanged.
All 20 emulated cases pass in this form, with late, short and damaged late code, and so does a complete start with build 18's card.
In two of them the part that brings in code needs missing code itself, half a second after the card's driver came: both restart, and the next start is U-Boot's.
Other programs run on for the half second until the watchdog bites, so this is like a pulled battery for the card. Only the list of functions in front keeps it from happening.

**With the function names in**, as today's builds have them, 70 ms less are read before the jump (E, 5.61 to 3.95 MB). Without the names the driver files of an
older build are refused, so a trial on a unit with an older SYSTEM needs a kernel with names.

**Kernel and archive belong together now.** If the late code is missing, belongs to another kernel or is damaged on the card itself, U-Boot starts the same two
files and the unit restarts for ever (emulator: every 3 s). So 64 bytes in front of the late code name its KERNEL and hold its sum, and the updater looks at them before it accepts a build
(`apart()` in [offline.py](../kernel/rocknix/provision/offline.py)). A start archive that the handheld makes itself, for a theme, a picture or Home, gets the build's late code behind it again.

- **Builds up to 26 refuse an update with late code,** before anything is written: their check knows only gzip. So the first build with the split has to come from a computer, or after one that has this check.
- **The other way round too:** a KERNEL in two halves says in its 64 bytes how much late code it needs (`late` in [pair.h](../kernel/bird-boot/pair.h), 0 for a whole one). Without exactly that, `belong()` refuses the build as it's made and
  the updater refuses it before it writes, and `trial.py` starts nothing. A split kernel in one zstd piece can't say so. It's for tests only.

**Limits.** The emulator has no caches, so only a unit decides. Early messages with `earlycon` need late code before anything can bring it: such
a start hangs until the loader's watchdog ends it. Only GCC 14.2 has built it, not the recipe's compiler. No time here is a handheld's.

### The archive in two

2026-12-28, emulator only, `archive_in_two` in [kernel.sh](../tools/system/kernel.sh), off. The early archive lies in front of all late code, so the menu's own code waited until files had arrived that the menu doesn't use: BusyBox,
its C library and the card's repair program, 377 of 537 KB packed (M) or 16 ms of the card (E). The menu comes up to 10 ms sooner without them (E). No handheld has run it.

| Order on the card | What for |
| --- | --- |
| First archive | the small `/init`, the menu and its picture, the scripts |
| Late blocks up to the card's driver | what a start runs before the menu, the screen's start, the card's driver |
| **Second archive**, `base.cpio.gz` of [early.sh](../tools/system/early.sh) packed with zstd | the shell and what it runs |
| All other late blocks | the rest, which Linux reads itself |

- **The small `/init`** ([bird-early-init.c](../kernel/rocknix/stock-root/bird-early-init.c)) mounts, starts the menu, reads `/proc/bird-archive` and makes the files. Then it runs the ordinary `/init`, whose questions all come in the
  order they had: the menu, BIRD's check, card mode and L2 + R2, the release's check.
- **`/proc/bird-archive`** exists only with a second archive and can be read once. The read begins when all of it is there and its sum is right. The memory is given back after that. Linux's own unpacker isn't used
  a second time, so nothing of `init/` has to stay.
- **Whatever goes wrong ends in a restart,** because without the second part there is no shell and no repair program. It doesn't arrive or is damaged: Linux restarts after 3 s, as for all late code. The small `/init` finds a fault: it
  restarts at once. It hangs: a child of its own restarts after 10 s. Linux's driver stops the loader's watchdog as it begins, so nothing else would. That child ends when the shell's own deadline runs. The start is counted,
  so the next one is U-Boot's, and L2 + R2 leads to the older build as ever.
- **U-Boot starts the same two parts.** So a fault that is on the card itself comes back there.
- **What may be in the second part** ([second.py](../tools/kernel-split/second.py)): folders, plain files and links. No name that the first has, no folder with another mode, nothing below `/dev`, `/proc`, `/sys` and `/run`, where the small `/init`
  has mounted something by then. The build stops otherwise, and [updates.py](../tools/system/updates.py) looks again at each release's own first part.
- **What Linux needs to make those files stands before them on the card.** The first whole starts came up without it, but waited: `simple_read_from_buffer` and 40 others lay behind the card's driver. They are in
  [before-mount.txt](../tools/kernel-split/before-mount.txt) now, in their turn, and what checks the second part's sum is in front.
- **A release's files are the same three.** The updater, a theme's archive, START and the loader need nothing new. With a kernel in one piece, as the guests have it, both archives lie in one file and the small `/init` finds
  everything there.
- **Tests:** `IN_TWO=1` with `SPLIT=` in [check-bird-boot.py](../tools/cloud/check-bird-boot.py) has the real small `/init`: the second part late, never there and damaged, a reader that never comes back, a menu that can't start,
  a file that is there already, each from bird-boot and again from U-Boot behind it. All 33 cases with this kernel pass, and so do ten whole starts from memory, one from the card by bird-boot, one by U-Boot, and the first start of a new card.
  With a read that never ended, the handheld restarted, U-Boot started it, and L2 + R2 asked whether to go back to the build before.
- **A build's own checks with the switch on:** the starts of the early archive ([check-boot.py](../tools/system/check-boot.py), check-system.py) use the whole kernel and lay the base in front themselves, and card.py's archive is only the
  source test's. Two things had to change: a check's stand-in for the menu now waits for the start's deadline, which the small `/init` sets after the menu, and
  [check-first-press.py](../tools/cloud/check-first-press.py), which starts the signed build, no longer begins with a shell script. Tried in the emulator with one part and with two: a whole start up to SYSTEM, two games and back.
  With two parts also a start with a person's own Home and one with a theme (Dunnock). A whole release.sh with the switch on is owed.
- **Recovery across builds.** On the RG34XX-SP H700 guest, add
  `OLDER=/path/to/previous/boot` to the two-kernel check with `SPLIT`,
  `WHOLE`, `IN_TWO=1` and `CARD18=150`. Leave `SPLIT_CARD` and
  `KERNEL_FIRST` unset. Run the ordinary suite separately. Both builds
  must use the same hardware and loader contract. The seven cases boot
  each previous kernel as a control and check the previous build after
  damage to a trial, a hang, a failed second attempt, a bad START and
  failure of both current kernels. The fixture uses the previous tree,
  START, kernels, middle and late code and small `/init`. It substitutes
  observers in a disposable archive after checking that FAST belongs with
  its late part. This tests selection and arrival in userspace. The
  updater tests separately cover signature checks and interrupted writes.

### Start code late too

2026-12-28, emulator only. Until now everything stayed in front that runs before the late code's threads began, and all of the start code (`__init`), 223 KB, wherever its turn is. Neither has to.

| Two halves, bytes (M) | Read before Linux | Unpacked | Read before the card's driver begins, without the first archive |
| --- | ---: | ---: | ---: |
| As above | 901,936 | 3,700,744 | 2,102,937 |
| **With this** | **773,723** | **3,307,528** | 2,113,079 |

- **About 5.4 ms less to read before Linux, and 0.4 ms more before the card's driver begins** (E, at 23,800 bytes a millisecond).
- **The threads begin as soon as there is a second core,** right after `sched_init_smp()`, not with the first drivers. So what stands behind `futex_init` in
  [before-mount.txt](../tools/kernel-split/before-mount.txt) can be late. A second line in that list says from where on `handheld-ran.txt` has the order.
- **The first two blocks are packed against nothing.** What the others are packed against is Linux's own front, and to copy it out and check its sum took a thread on C about 7 ms (M) before it could put its first block in place.
  Now the first two are there before that, and whoever comes to the third does the copying.
- **A driver's start code comes in front of what the start runs next.** Every file's start code gets a section of its own (`BIRD_OWN` in `include/linux/init.h`, only for Linux itself, not for modules).
  [order.py](../tools/kernel-split/order.py) moves a file's when nobody in front names it and no start runs it before that line. The only lists that may name it are those of the start calls that
  run behind the threads' begin. Early parameters, the tables for interrupt chips and clocks and the console's list keep theirs in front. 64 KB of 761 files move.
- **What it costs:** Linux gives start code back when the start is over, but not these 64 KB, since they lie among code that stays.
- **The tables of the names that modules look up** (`__ksymtab` and four more, 24 KB packed) come right behind the card's driver. C loads its first module long after that.
- **A handheld waited for the card before the screen came on.** In four of five starts of C with the archive in two (M) a core stood still at `drm_panel_enable`, `drm_atomic_bridge_chain_enable` or, with interrupts off,
  `quiet_vmstat`. The longest wait of each start, at any function, was 6.0 to 9.4 ms. The second archive's 342 KB (14 ms) stood in front of the last seven blocks that the card's driver waits for, and the menu needs some of
  those too. It stands behind them now. Nobody asks for it before the menu has been started, 86 ms after Linux begins, and it is there after about 60 (E). The driver begins when it did.
- **The order comes from a start with the archive in two.** In each of the five starts the small `/init` also waited about 5 ms for `proc_reg_read` when it read the second archive, since
  [handheld-ran.txt](../tools/kernel-split/handheld-ran.txt) still had it where the shell's start had been. With the new list every function that this start used comes at least 18 ms before its turn (E).
- [audit-settled.py](../tools/kernel-split/audit-settled.py) looks at the finished kernel: nothing on the lists that run before the threads begin may be late.
- **An installed build starts otherwise than one from memory (M, handheld C, 2026-12-28).** The first installed build with the smaller front stood still for 36 ms after the Power button and for 13 to 16 ms after a restart.
  No trial and no recording had shown it, because a kernel from memory finds the power chip and the clocks as the running system left them. After the button the power chip has a message ready and rings as soon as Linux
  turns its interrupt on. `sunxi_sc_nmi_handle_irq` and `regmap_irq_thread` stood behind everything that the loader sends, so a core waited for all of it. After a restart the same went for
  `__clk_notify` and `ccu_nkmp_set_rate`, which set the graphics chip's clock.
  [handheld-cases.txt](../tools/kernel-split/handheld-cases.txt) now names what such starts need and where it belongs: interrupts of the power chip, its supplies, clocks, the alarm, held buttons. The emulated board
  rings too (`H700_PMIC_TELLS=49:0b`), and its clocks can stand elsewhere (`H700_LEFT=3001030=b8003601`). With the message the old order waits at the same two functions as C, and with the clock in the same block. The new one waits at none of them.
- **C has shown when it needs the start code (M, one recording start, 2026-12-28).** 1,358 functions were new in its list: start code, and code that Linux changes. Eight that C used in
  the first 95 ms were in neither list, so they stood at the end. One of them runs when a button is pressed. A core had to wait 15 times in that start, at most 9.9 ms. With the new list the 8 come in their turn.

### Instructions Linux changes before a block arrives

The timed split used to keep a whole function in front if Linux could change even one of its instructions.
Now only the code needed early stays there. A static key can change before the page tables are ready.
Waiting for the block would also stop a start that deliberately holds the blocks back until after the first changes.

- On arm64, `jump_label_init()` sorts the entries without rewriting the instructions. When a key changes, `bird_late_patch()`
  saves the new instruction if the block is missing. The last change to each word wins. After publication Linux uses its usual
  text patcher through the fixmap. The linear mapping has already become read-only.
- CPU alternatives keep their replacement instructions in front. Linux calculates a branch for the address where it will run.
  The runtime constants for file names and directories change only the immediate bits of an instruction. A pointer can span two blocks.
- The writer and the core putting the block in place use the same flag with interrupts off. The core applies the saved changes after
  keeping the original dictionary bytes and before recording first use, cleaning caches or making the block executable.
  Neither path needs a new card read to change an instruction.
- The table uses 12 KiB of zero-initialized memory. [The audit](../tools/kernel-split/audit-settled.py) checks the writers,
  the sources and destinations of alternatives, and space for every late word even if every key changes.
  It still rejects changes to the dictionary in front.
- **With both changes Linux's first part is 208 KB smaller than before them,** 694,839 bytes instead of 901,936 (M), 3,176,456 unpacked. That is about 8.7 ms less to read before Linux (E).
  Before the card's driver begins it is 2,037,874 instead of 2,102,937, 2.7 ms less (E). Emulator only.
- **What no list knows yet.** A function that stood in front because Linux patches it is in no recorded start of a handheld. If an emulated start ran it, it stands in front of what the handheld ran next.
  If none did, it comes with the rest at the end, and whoever needs it sooner waits for it. The recording start on C shows those too.

### Who reads a table first

A driver can be registered long before it is called. Linux can look at its match table as soon as the driver is on the list.
[order.py](../tools/kernel-split/order.py) follows pointers through named writable objects such as the driver structure.
The structure stays writable in front. Its read-only tables come with the earliest code that names it.
If a reader in front can reach a table, or a circle of pointers has no known reader, the table stays in front.

The [audit](../tools/kernel-split/audit-settled.py) checks the other direction after the link. Starting at the late tables,
it follows the references in the linked kernel back through writable objects. It also reads the actual pointers in the two
parameter tables that Linux uses early. The link map identifies the objects. Neither the map nor the relocation records
take up space on the card.

### Texts by file

Linux normally combines many files' read-only data before the split can see who reads it.
The split repeats the partial link with each file's strings and plain `.rodata` separate.
A file's strings can now follow its first reader, just like a table. The compiler still shares identical strings
within that file. The linker can still share them across files in front. A copy that arrives late stays
at its own address for the rest of the session, so even a name kept after registration remains valid.

The first block can hold as little as 64 KiB of late code and data. Inserting even a small string there can push part
of a function into the next block and make Linux wait for it. The split keeps the per-file sections used by the
first 64 KiB of late instructions in front and checks their pointers again.

The code that brings in a block, unpacks it or reports a failure needs its own data even when the card fails.
Its tables and messages stay in front, as do those of the panic and crash logging paths.

### While Linux starts

Off (`middle_part` in [kernel.sh](../tools/system/kernel.sh)), emulator only, with Brotli and with zstd halves. The numbers here are Brotli's. `START`'s second core has nothing to do from the moment both halves are unpacked until Linux
switches its other cores on, about 11 ms later on C. In that time it can unpack more, if Linux doesn't need it at once.

What a start runs between Linux's own page tables (`bird_late_setup()`) and `smp_init()` is 401 KB, start code for the most part. With the switch it leaves `KERNEL` too:

| | Without | With |
| --- | ---: | ---: |
| `KERNEL` | 595,304 | 419,147 |
| The middle part, packed as a third Brotli stream | | 189,146 |

So 176 KB less have to arrive before the jump, 7.4 ms (E). In a model with C's times Linux then waits up to 1.7 ms in all for a piece, so about 6 ms are left at the menu (E).

- **Where it lies.** In front of everything else in the archive's file, because it is needed first. [middle.py](../tools/kernel-split/middle.py) puts it into gzip files of 64 KiB
  that hold an empty archive each. The bytes are in a field of their heads that readers skip. A theme or a picture of one's own takes the archives apart and lays them behind each other again,
  and the middle part keeps its place without either of them knowing it. The head of `KERNEL` says how long it is.
- **START** marks the last word of each 4 KB before the card's read begins and so sees how far that is, more finely than the controller tells. Its second core unpacks right into the place in Linux,
  compares a sum for each 32 KB and writes down how many bytes are finished. Then it waits in its page as before. Linux keeps the decoder's memory free until its own start is over.
- **Linux** jumps into a missing piece as into a missing block. It checks what the second core has written down, applies the changes to instructions that were put off, and makes the piece executable.
  That takes one exception for each piece, 13 in a start. Interrupts are still off for most of it, and the one who waits holds up nothing else.
- **U-Boot** unpacks no middle part. For it the same bytes lie once more at the end of the file as one zstd frame. `START` leaves that on the card.
- **Not in it:** what brings the late code in, entry code, what `bird_late_setup()` itself calls, and anything a start uses before it. The order comes from `before-mount.txt`, from
  `# From here on Linux can wait for code.` to `smp_init`. A function that is missing sooner restarts the handheld without a word, like every other one that is needed before the maps.
- **More of it** (`middle_room=1000`, KB, off). That core has more time than those 401 KB take. With the switch [order.py](../tools/kernel-split/order.py) adds what a start uses next, up to 1,000 KB in all,
  tables and texts among it. Those bytes then lie in front of the archive, and the core that unpacks them has nothing else to do. Without it the four cores unpack them block by block while they start the drivers.
  4 to 7 ms at the menu (E). The log says how long before Linux took that core it was done (`the middle part: 1008 KB, there ... us before the other cores`). Below 0 it is too much.
- **What fails.** A damaged piece, or a head of another build, ends in a restart with `the middle part is damaged`, and U-Boot starts the same build. A second core that never comes
  leaves both the second half and the middle part to the first one: later, but right.

A list of functions can go wrong in one more way now: a smaller `KERNEL` lets Linux begin sooner, but the blocks behind the archive don't come sooner. The tightest one, the first, has about as much time left on C as this takes.
The record of a start with it shows whether the first block has to move in front of the archive.

### Both kernels in one build

Off, emulator only. Only `START` can start the split kernel, so a card that has nothing else has no way back after a start that failed. A build can therefore carry the same source twice:
whole as `KERNEL`, which the loader's U-Boot starts too, and split as `FAST` beside it. How `START` picks one, what it remembers of failed starts and when it tries the fast one again is in
[bird-boot](../kernel/bird-boot/README.md#both-kernels-in-one-build).

- **One start archive serves both.** Its file has the split kernel's two pieces around it. The whole kernel steps over the middle part in front and stops at the late code ([both-kernels.patch](../tools/system/both-kernels.patch)).
- **The whole one has the archive's second part inside,** linked in behind `usr/default_cpio_list`: a list of its own replaces Linux's, and without `/dev/console` no program gets a console.
- **One SYSTEM serves both.** Source and configuration are the same, so modules and their checksums are too. That is reasoned, not yet compared for a real build.
- **What it costs:** the whole kernel on the card, a little over 4 MB. A good start reads nothing of it.

## Verdict

| Split | Kernel read before Linux | Saves | Verdict |
| --- | ---: | ---: | --- |
| Today's kernel without names, with branch.py | 208 ms | | Written, off |
| Whole parts: [Dot's set](BOOT_STAGES.md#modules-in-the-smaller-kernel), then the file systems below | 188, then 177 to 179 | 21, then 10 | **Don't build the file systems.** The risk of late storage for 10 ms |
| **By function: what no start ever ran comes after the jump** | **88 ms** | **120** | **Worth a prototype in the emulator**, after `bird-boot` and the late archive have run on A |

All E, at 23.8 MB/s, from packed copies of one real kernel with ranges zeroed. The owner's question was right: only a fifth of the code runs before
the menu, but that fifth is spread over nearly every part, so moving whole parts misses most of it.

**Review of Codex's numbers.** Packing the same kernel again gave 5,581,185 and 5,340,434 bytes against its 5,578,457 and 5,337,925, so within 0.05% (M).
Its trace agrees with [our audit](BOOT_AUDIT.md): 2.4 of 11.0 MB of code before the menu against 2.1 of 10.6. The byte model errs low:
for Dot's set it gives 494 KB where a real build saved 666, so 10 ms may be 14. That changes no decision. A real build of the file-system split was started here
and stopped, because the finer split makes it pointless. Its proposal would not hold storage back if the modules load beside the wait for the card. Loaded one
after another on the way to storage, they would eat the 10 ms. Its rule to keep anything that might be reached is right for modules, where a miss is a crash.
It is not needed where a miss only waits.

## The finer split

| What comes after the jump | Before the jump | ms, E | After it | ms, E |
| --- | ---: | ---: | ---: | ---: |
| Nothing | 4.96 MB | 208 | | |
| **Code that ran in no part of a whole start**, up to applications and after | **2.10 MB** | **88** | 3.07 MB | 129 |
| The same, and Dot's set left out | 2.07 MB | 87 | 2.59 MB | 109 |
| All code that did not run before the menu | 1.62 MB | 68 | 3.51 MB | 147 |
| With names and crash details still in: never-run code and untouched constants | 2.33 MB | 98 | 3.48 MB | 146 |

- **It makes Dot's set worth 1 ms instead of 21**, and names 10 instead of 26. No feature has to go, and no fixed device number changes, because nothing becomes a module.
- The second row is the one to build. It costs 20 ms against the fourth and keeps everything a start is known to use, including the way to storage.
- "Ran" is from the emulator: Codex's six starts and the audit's one whole start. Real cards, RAM types and panels will use a few functions more. They then wait once,
  and the next build has them in front.

### How it would work

1. **One kernel, ordered.** The linker puts the late functions into a region of whole pages at the end of the code. The build then cuts the packed file there. The complete `KERNEL`
   stays on the card for U-Boot, so the way back needs nothing new.
2. **Archive and late code are one file in one read.** After the jump nobody can give the card a second command. The archive comes first, because Linux needs it at about 60.
3. **The late pages are marked as not there.** Code that runs into one lands in the kernel's fault handler, which waits until the pages have come and goes on. Nobody checks anything in normal running.
4. **A free core unpacks** the 7.4 MB into place while the bytes arrive, then switches the pages on. The unpacker, the fault handler, the interrupt and restart paths have to be in front,
   and the unpacker may take no lock and no memory. If no core gets to it, the one that waits does it.
5. **If the bytes don't come or are wrong,** the unit restarts and U-Boot starts the complete kernel, as already written for the [late archive](../tools/system/late-archive.patch).

### How much fits behind the jump

The archive is 0.83 MB, 35 ms. What limits the rest is not memory but who touches the card's controller first:

| Limit | At, A | Room for late code, no margin | Saves about |
| --- | ---: | ---: | ---: |
| The card driver resets the controller, nothing else changed | 97 | 1.48 MB, so 1.2 with a margin | 50 ms |
| The driver waits. Then the start stands still at its last step, because `boot-order.patch` waits for every driver there | about 128 | 2.2 MB | 90 ms |
| **That step no longer waits for the card, and the card's clock is held on purpose** | none before the menu | all 3.07 MB, there at about 164 | **120 ms** |

**So the ceiling of 1.2 MB or 50 ms is right as long as Linux stays as it is, and one more small patch removes it.** Letting the card driver wait costs storage
nothing on balance: it starts about 67 ms later after Linux begins, but Linux begins 120 ms sooner. So storage would still be ready about 50 ms sooner after switching on (E).

With [the other ideas](LOADER_STUDY.md#how-low-it-can-go) the usable menu would come at about 0.32 to 0.36 s after a restart instead of today's 0.63 on A (E). It replaces the row "a start kernel of 3 MB".

**`bird-boot`'s side, read by its owner:** nothing stops one read of 3.9 MB. It needs about 60 list entries, 5.9 MB already goes through one command on A,
and the archive's place allows 32 MB. What the prototype has to keep to:

- Archive and late code lie in one run of sectors. `bird-boot` waits for any other file as before, so the updater has to place this one in one piece too.
- Unpacking 7.4 MB takes about 73 ms on one core (E, at the optimizer's 102 MB/s). It fits beside the 129 ms of arrival only if it goes along piece by piece.
- The mark in each piece finds data that never came, not damaged data. The late code needs its own checksum, checked before its pages are switched on. One per piece lets early pieces be used early.
- A waiting fault uses the same limit as the archive, 3 s in which nothing new arrived, and ends in the same restart.
- Data and instruction caches are cleared for the late region before anything in it runs.

### Has anyone done it?

- **Fetching kernel code on demand: yes, as research.** [Cold code swapping](https://www.academia.edu/28754364/Linux_Kernel_Compaction_through_Cold_Code_Swapping)
  did it in Linux 2.4 on x86 with exactly this kind of page fault, to save memory. [Overlays](https://www2.cs.arizona.edu/~debray/Publications/overlays.html) did the same without page faults.
- **Ordering a kernel by a profile: yes, in products,** for speed in use, such as [Android's AutoFDO kernels](https://android-developers.googleblog.com/2026/03/BoostingAndroid%20PerformanceIntroducingAutoFDO.html).
- **Starting a Linux whose own code is still arriving from the card: we found nobody.** Rockchip lets only the archive arrive late. So nothing can be copied and the proof is ours.

### What could go wrong

- **Linux patches its own code early.** 8,346 of 12,423 processor-specific places and 493 of 966 switches lie in late functions (M). Writing there before the pages have come is lost or crashes.
  The first kind can be settled when we build, since we have one chip. The second needs a list that is applied on arrival. This is the hardest part.
- **A wait with interrupts off.** Up to about 0.15 s in the worst case, only during the start. Slow, not wrong, unless the code that ends the wait needs what the waiter holds. Hence the rules for the unpacker.
- **Write protection.** Linux seals its code early. The late region has to be sealed after it is filled, and never be writable and executable at once.
- **Everything after a jump into a half-loaded kernel is harder to look at.** A crash in the first 0.15 s may have no code to report itself.
- It rests on two things no handheld has run yet: `bird-boot` in the loader and the late archive.

### Steps, each able to stop it

1. Order a real kernel and measure its packed halves. Stop below 80 ms.
2. In the emulator deliver the late half after a set delay, from 0 to 300 ms. Count who waits and how long. The menu must not wait at 164.
3. Damaged, missing and stopped reads, both panels, L2+R2, a queued game, the way back to U-Boot.
4. A, from memory, after the late archive alone has passed there. Loader writes stay the owner's decision.

**State, 2026-12-24.** Step 1 done (74.6 ms). Step 2's [preflight](https://github.com/danielbuva/birdOS/blob/dot/kernel-split-delay-review/docs/KERNEL_SPLIT_DELAY_REVIEW.md) is reviewed and accepted, nothing runs with missing code yet.
It found 58 functions that our list missed, and that Linux writes to 4 late pages and reads one before `/init` although no late code runs. So the runtime part needed
a written contract. It is there, and the part that comes back from a late page is Dot's next work ([below](#after-codexs-contract-alive-with-one-change)). Decided for it before:

- **Pay for safety first.** Everything that entry, interrupt, panic, restart and unpacking could reach by any reference stays in front: 704,548 bytes of code, roughly
  10 ms of the 74.6 (estimate, not packed yet). It is cut down later by measuring, never by argument.
- **The waiter uses no kernel service:** no lock, no memory, no scheduler, no log. It looks at one flag until the time limit.
- **Whoever finishes the late code takes no lock that a waiter can hold.** A switch changed before the arrival is not written into late code. The arrival writes the
  state that holds then. A writer that waited for the arrival while holding the switch lock would stop both.
- **Late places have tables of their own** for processor choices and switches, made by the linker, as a module has them. Then the early passes never touch late pages.
- The list of used functions is made anew from the kernel that ships, because it goes out of date with every driver we change.

### Repeat the count

`python3 -B tools/kernel-split/fine.py KERNEL_FOLDER inventory.tsv linux-functions.csv`, with the kernel and report named below and the
[audit's](BOOT_AUDIT.md) function table. Its nameless model leaves out all export records, so it starts 52 KB below Codex's.

## After Codex's contract: alive, with one change

**Verdict, 2026-12-24.** [Codex's contract](https://github.com/danielbuva/birdOS/blob/codex/kernel-split-contract/docs/KERNEL_SPLIT_CONTRACT.md)
(`c7faadc`) says no-go. It is right about the design it was given. It does not stop the idea. **Whoever needs late code
does the work itself**, and nobody waits for another CPU. Then **70 ms** are left with the most careful list, and up to 97 or 107 later
(E from real links).

### Its three findings

| Finding | True? | Stops every split? | Because |
| --- | --- | --- | --- |
| A CPU that waits with interrupts off never answers the call that publishing needs | Yes, for `arch_jump_label_transform_apply` | **No** | Publishing needs no such call. Linux itself brings in program code this way: `sync_icache_aliases` in `arch/arm64/mm/flush.c` does cache work only and says "Don't issue kick_all_cpus_sync()" for programs. A program's thread on another core that never waited may then jump into the new page. See below |
| `filename_init` writes into a function that never runs | Yes | **No** | 13 functions hold such places, 20 in all. Only `dismiss_delayed_filename` never ran. Keeping it in front costs 136 bytes (M) |
| The loader's map of RAM allows writing and running at once | Yes, block flags `0x745` in `start.S` | **No** | It is so for the whole kernel today, and the loader switches its map off before Linux. The late part can get the no-execute bit there, one flag. Linux's own map never has both |

**And the 1.03 ms.** That list is not what a split needs. It keeps every function whose address appears anywhere outside a call, so every driver's
callback, because an unknown jump might reach it. 7,867 of its 8,657 front jumps have no known target (its count). But a jump into late code is
no danger if it only waits. The list has to hold what the *waiting* CPU runs, and that is small, written by us and calls nothing through a pointer.

### The changed design

1. **The late pages are absent from the first map on.** They were never there, so no CPU can hold an old translation or old instructions for these addresses.
2. **Work goes in short steps with interrupts off**: take one flag by trying, unpack one block of at most 128 KB (about 1.3 ms, E), give the flag back.
   A free CPU does the steps in the background. **A CPU that runs into a late page does them too**, from the exception itself, on a stack kept for it, before Linux's own fault code.
   If another CPU has the flag, that CPU has its interrupts off and is in a short step, so it always finishes. Nobody waits for a scheduler, an interrupt or a lock. Only the card is waited for, and it needs no CPU.
3. **Fill through the writable map**, which can't run code. Check the sum. Clean the data cache, `IC IALLUIS`, barrier. These reach all cores without a call.
4. **Take write permission away, clear that translation on all cores (`TLBI ...IS`), and only then enter the pages** as run-only, barrier, set "ready". A CPU
   that jumps in early gets a translation fault, sees "ready", and returns to the same instruction. The return synchronizes it.
5. **No arrival within 3 s, or a wrong sum:** restart by the watchdog registers directly, U-Boot takes the whole kernel. Linux must not take over or stop the loader's watchdog, and must not clear the count of unfinished starts, before "ready".

Linux's own steps that touch all code (`mark_linear_text_alias_ro`, `mark_rodata_ro`) leave the late range out. The clock, the pins and the card's controller stay as they
are until the last byte, as already decided.

### What is left to gain

Real links of Linux 7.0.11 with our patches, without names, every function in a section of its own, GCC 13 (M for bytes, E for ms). The first rule gives 74.2 ms here
and gave Dot 74.6. [order.py](../tools/kernel-split/order.py) makes them in half a minute.

| In front | Late code | Kernel read before the jump | Saves | Linux patches in late code |
| --- | ---: | ---: | ---: | --- |
| Everything | 0 | 209.6 ms | | |
| Dot's first rule, whole core folders | 4.44 MB | 135.5 | 74.2 | 4,524 processor choices, 150 switches |
| **A. What ran, all a waiting CPU could call, and every function Linux patches** | 4.27 MB | 139.4 | **70.2** | **None** |
| B. The same, but processor choices are made on arrival | 5.81 MB | 112.6 | **97.0** | 5,664 choices, no switch |
| C. As B, with only the unpacker and patcher themselves for the waiting CPU | 6.40 MB | 102.5 | **107.1** | 6,933 choices, no switch |

**Build A first.** It removes what this page called the hardest part: nothing is ever patched in late code. B then needs a list of its own for the late choices and
`__apply_alternatives` run over it before the pages are entered, as modules do. C needs proof that a step calls nothing else. Off the savings come
the late part's description and the new code, under 1 ms (E).

### What this check does not prove

- The list of what ran comes from the emulator. A real card, panel or RAM type may run a few functions more, and a start that waits loses what the split won, up to 0.1 s.
- The emulator has no caches. **Step 3 and 4 need a handheld**, and that can be asked without any split: a small module maps fresh code on one core without a call
  while another, with interrupts off, runs into it. Repeated a million times on A, from an ordinary running system. It needs no loader and no start.
- It stands on `bird-boot` in the loader and on the late archive. Neither is on a unit.

**The waiting rules, checked over every order of events** ([model](../tools/kernel-split/model/README.md), host): no lock-up with up to
4 CPUs, and Codex's case is found. Two failure rules are missing. A miss inside the unpacker waits for its own flag, past the 3 s limit, so
the handler restarts when the flag is its own and the wait for the flag has the limit too. A card that stops while nobody waits is noticed by
nobody, so the background steps check the time too.

### Order

1. **Done, 2026-12-24** ([as built](#version-a-as-built)). **Emulator:** A's link with the late pages absent, and the steps above. Pass: no late page touched before the menu, on both panels. Then arrivals from 0 to 300 ms with a miss forced
   from a task, an interrupt, with a lock held, on the CPU that is unpacking and on two CPUs at once. Then damaged, short and missing data into U-Boot.
2. **The module test on A.** Passed 2026-12-24, and again 2026-12-25 in a version that also [sees stray writes](../tools/kernel-split/publish/README.md).
3. **A, from memory**, after the late archive has passed there. Ten starts against ten.
4. B, if A holds.

**It stops for good** if the module test fails, if starts on A keep waiting for late code, or if A saves under 50 ms there. Then [Dot's modules](BOOT_STAGES.md#modules-in-the-smaller-kernel) (21 to 28 ms)
come back, with a kernel that has less in it.

## Codex's study: whole file systems as modules

**Recommend one experiment. Send ext4 with JBD2, SquashFS and overlayfs as
ordinary Linux modules in the read that continues after the jump.** Put them
after the early archive, independent of SYSTEM. Load them from verified RAM
alongside the FAT gate, before the first relevant mount. Keep their
registration and fixups with the modules. Keep the card controller, FAT,
exFAT, loop, recovery, display, input, power, GPU and sound in the first part.

**About 4.27 MB packed before the jump, 179 ms to read, 10.3 ms less than
the modeled first set** (E). The gain comes from moving about 244 KB off the
serial read. The packed modules should already be in RAM by the menu. The distinction
between bytes needed at the jump, bytes in RAM at the menu and code executed
by then matters here.

**There is no proved minimum below the whole current Image.** Six emulated
starts used 8,086 code intervals and touched 7,790 data or zero-fill intervals
(G). A static reference can reach code that never ran. An interrupt can arrive
before its normal caller. See the [closure](#what-the-closure-establishes)
and [remaining proof](#how-it-could-fail). This is an analysis of a retained
development kernel, with no kernel, firmware, release or installed change.

M = measured on the host unless a device is named. G = emulated.
E = estimated, including all read-time conversions at the
[study's](LOADER_STUDY.md) measured 23.8 MB/s (23,800 B/ms, decimal).
Addresses, hashes, versions and config values identify measured inputs.
Counts in proposed budgets are estimates. No device or Docker run here.

### Cuts after [Dot's set](BOOT_STAGES.md#modules-in-the-smaller-kernel)

Each [cut after Dot](../tools/kernel-split/cuts.tsv) starts from the same
baseline with both size cuts modeled. Packed
differences are measured on masked copies of the real Image. Their value in a
relinked build is estimated. Rank favors useful time subject to recovery.

| Rank | Move | Fewer packed B (M, proxy) | Read ms saved (E) | Decision |
|---:|---|---:|---:|---|
| 1 | ext4 and JBD2 | 194,827 | 8.19 | Main prize. First test a dirty journal and an immediate launch |
| 2 | overlayfs | 35,897 | 1.51 | Same bundle, needed before writable views |
| 3 | SquashFS | 12,648 | 0.53 | Same bundle. Must be independent of SYSTEM |
| 4 | Embedded config blob | 37,864 | 1.59 | Only with equivalent offline diagnosis and a checked first reader |
| 5 | HID core and generic driver | 17,355 | 0.73 | Hold for boot-attached controllers and accessibility |
| 6 | QRTR and its tunnel | 5,800 | 0.24 | Little return. Its name service already runs before the menu |
| 7 | INET and TCP diagnostics | 4,648 | 0.20 | Hold until recovery tools are checked |

Rows 1–3 together save **244,070 B** (M proxy). Rows 4–7 together save
65,709 B (M proxy). Always repack the union. Dropping a capability is
outside this proposal.

## Which kernel and which evidence

Mac, 2026-12-23, repository `185ce57`. **No matching vmlinux was retained.**
[The recipe](../tools/system/kernel.sh) inspects it, then copies out Image,
System.map and Module.symvers. Of the two surviving Image/map pairs under
`kernel/work/release-main`, `kernel-rng/kernel` at 05:18 is newer than
`b16/kernel` at 04:30. The later b17 log has hashes but no pair to inspect.
No ELF was fabricated. This prevents precise ELF symbol sizes, object-file
ownership and relocation-based reference checks. The named build also has
`nameless=0`. An exact measurement of a built nameless split is unavailable.

| Retained input | SHA-256 (M) |
|---|---|
| Image, 15,437,832 B | `c011443be440194bd101b752277eed0d0284ddbf5bfed2bcbbc7e5517ff40e97` |
| KERNEL, Image.zst | `6c5e45af02f5f02b1b89799fb356b813218290b5fbbb28fa2d1410b12cd5ed16` |
| System.map | `c430ed224bbba6dac4676f6523d03e1e4f4f28185019be692221a144a2084712` |
| config, also extracted and compared byte for byte from IKCONFIG | `a7a91cd177f24981376f6bd3f94c486a6fc2f35d568a152728fe0c7213bbb9df` |
| Module.symvers | `73b799058ca2e2bf746ab6e5e6ffa4a9fb048f8d4424b58aaf71732aa4a26dc4` |
| Original panel DTB | `cd9d26485537db23cc2404ad6ba29caf02b4c1c9874f88f3ea6efdd81cff9d26` |
| Revised panel DTB | `2b9331a6504551964d358a01ed8a87042f57920afd7777dce75d4a35e7f834de` |
| Build 16 early archive | `ff92399ce1c6aacffe4b8cf412a0ff6dd013e36034f5bb7df5cd0d5aab205b02` |
| Its launcher | `f8763c0d31d1ee3533b491a44ee0658deef67d7d6c388e7c13bb13d7102f4913` |
| Build 16 SYSTEM, module imports only | `b0ce81109d505dbc034633569ed43803e0d7ec01af27260d0634b54b92fe0ab5` |

Linux/arm64 7.0.11, Buildroot 2025.02.20 GCC 14.4.0, binutils 2.43.1,
little endian, 4 KiB pages, 48-bit VA, NR_CPUS=4. MODULES, MODVERSIONS,
STRICT_KERNEL_RWX, STRICT_MODULE_RWX, JUMP_LABEL, KALLSYMS, DEBUG_BUGVERBOSE,
IKCONFIG_PROC, COMPAT, SUNXI_WATCHDOG, CRYPTO_DEV_SUN8I_CE_TRNG and
ZSTD_DECOMPRESS are on. RELOCATABLE, RANDOMIZE_BASE, MODULE_SIG,
TRIM_UNUSED_KSYMS and RD_ZSTD are off. Keep rodata protection on.

## What the closure establishes

The [six runs](../tools/kernel-split/runs.tsv) are summarized below.
The [query tool and reproduction steps](../tools/kernel-split/README.md)
cover the complete interval inventory and edge tables. The Mac report is in
`kernel/work/kernel-split/` in the main checkout, including the resolved
config. `query.py hit` lists every observed interval. `list` includes unobserved
ones, `init` lists every slot in order and `why` gives a path. Use an address
when the same name occurs twice. All offsets below are hex from
`_text = ffff800080000000`, loaded at `40200000`.

**G.** Project H700 QEMU 8.2.2, single-threaded TCG, both raw panel DTBs,
PMIC slowdowns 1, 5 and 40, one start each. Build 16 command line and early
archive, blank 256 MiB emulated TF1. Start at Image offset 0. Stop on the
launcher's return at PC `212c24` after executing `212c20`, the close on
successful creation of `/run/bird/bird-first-frame-ready`.
[The launcher](../launcher/bird-launcher.c) has opened input and drawn the
interactive frame there. This measures neither photons nor a physical key.
The model reported different wake sequences. Some runs ended before the
panel logged picture-on. No real card contents, LPDDR training, final crash
overlay, rescue, applications or split ran in these traces.

| Coverage | Result |
|---|---|
| G, per start | 353,298–356,953 distinct instruction addresses, 7,937–8,003 executing intervals |
| G, union | 361,488 addresses (1,445,952 instruction bytes), 2,441,428 B in their map intervals including gaps and the 65,536 B header interval |
| G, loads and stores | 7,392 intervals read, 5,687 written, overlapping each other and code. 6,709 file-data and 1,081 zero-fill intervals touched |
| G, pages | 1,548 instruction pages and 759 read/write pages, 2,194 distinct in all. Physical aliases count once |
| M, map | 66,846 map labels plus one synthetic pool boundary at 66,366 interval starts. Excludes absolute constants and nonloaded metadata beyond `_end` |
| M and G, initcalls | 662 ordinary slots dispatched by `do_one_initcall`, two by `console_init`. All 664 targets executed |
| M and G, indirect | 8,710 decoded BR/BLR sites, successors seen at 869. The rest and unseen targets of observed sites stay open |

The [audit's](BOOT_AUDIT.md) 2.1 of 10.6 MB (G, build 15) counted functions.
Different build, runs and interval boundaries here. Map intervals extend
to the next label, so they can include padding, literals, aliases, anonymous
objects or multiple functions. Reads and writes are access endpoints, including
zeroing, patching and possible reuse of freed init pages. Heap objects, copies
of per-CPU data, device DMA and uninstrumented helpers have no reliable named
object inventory here. A symbol hit cannot establish which field was needed.

[study.py](../tools/kernel-split/study.py) computes a fixed point from entry,
the observed union, init and setup ranges, safety roots and the tables below.
It follows calls and data references in both code and callback tables.
Each edge has one evidence class. A pair can have several witnesses.

| Class | Rows | What the evidence says |
|---|---:|---|
| Proven P (M) | 206,364 | Encoded A64 direct targets, ADR and literals, relative initcall, alternative, exception, jump, BUG and export fields. Proof is of the encoded address, conditional on code/data classification. No claim the branch runs |
| Traced T (G) | 85,874 | Instruction transitions, indirect successors and data accesses, plus observed roots. A transition can include an interrupt or return |
| Assumed A (M count) | 109,491 | Aligned in-image pointer candidates, short ADRP pairs, safety and unresolved edges. The page heuristic can follow a clobbered register |

**M, graph result.** 25,226 roots reach 49,957 intervals before the wildcard.
The other 16,409 must also be available at entry under this model. Unknown dispatches and computed addresses
can reach the remainder through `*`. This conservative closure covers the
entire 15,859,712 B Image reservation including zero-fill. It cannot prove
every true edge or the smallest safe subset. In particular, runtime writes to
ops, timers, notifiers and static keys, assembly address construction, PAC,
switch tables and late error unwinding need source or relocation evidence.
A raw unobserved interval is never permission to defer it.

### Always resident until its normal Linux lifetime ends

| Obligation | Evidence and earliest user |
|---|---|
| Entry, MMU and CPUs | P branch `4 → cff068` (`primary_entry`), G `__pi_early_map_kernel`, `start_kernel`, swapper tables and secondary start. Keep idmap, vectors, page tables, stacks, barriers, memblock, GIC, arch timer, IPIs and CPU hotplug callbacks |
| Exceptions and patching | M 1,007 exception entries with fault and fixup, 12,423 alternatives including callbacks, 966 jump labels, 7,687 BUG records. Keep both ends, replacement bytes, keys, runtime constants, cache maintenance and stop-machine. The static-call text range is empty but 206 `__SCK__` keys exist, including LSM slots populated at runtime |
| Interrupt, failure and reset | A all EL0/EL1 and compat traps, synchronous aborts, IRQ/FIQ/SError, softirq, RCU, workqueues, OOM, allocation unwind, panic, printk, console, pstore, watchdog and PSCI. G `sunxi_wdt_probe`. No hit on `panic`, `emergency_restart` or `sunxi_wdt_restart` |
| Per CPU and userspace | M template `da4000..db0858`, 51,288 B before alignment and copies. Keep offsets, allocator, scheduler, VM, VFS, binfmt, native and compat syscall tables, signals, timekeeping, fd/ppoll, devtmpfs, sysfs, proc, tmpfs, initramfs and gzip, firmware and driver core |
| Board suppliers | A both RAM types with live training upstream, both panel firmware blobs, DT data, clocks, resets, pinctrl, GPIO, regulators, DMA, AXP717 bus/IRQs, battery, thermal, RTC, ADC, PWM, backlight, SPI, DSI, TCON, mixer, DRM, CMA, HDMI and its clock/CEC dependencies |
| TF1 and recovery | G `platform_probe → sunxi_mmc_probe` and `sunxi_mmc_irq`. Keep MMC block, partitions, I/O scheduler, DMA and timeouts, FAT/NLS, exFAT, loop, configfs, MUSB and PHY, role switch, mass storage, NCM, network core, IPv4, DHCP and SSH dependencies. Include failure paths before trusting SYSTEM |
| Controls and sound | G `platform_probe → axp20x_pek_probe` and `gamepad_probe`, `spi_probe → panel_mipi_spi_probe`. Keep PEK IRQ and long press, lid and volume debounce, gamepad ADC/poll, evdev, joydev, reconnect, codec jack, ALSA, Panfrost and display registration order |

Keep all 23 fixed identities including their sysfs paths (M). The
[device table](../tools/system/dev-table.txt) supplies 21 of them. Four sound nodes `116:{0,1,16,33}`, sound card0, joystick
`13:0`, events `13:64–68` and input0–4 (power, jack, volume, lid, pad),
DRM `226:{0,1,128}` (GPU, display, render), `29:0` fb0 and card1-DSI-1.
[The guest check](../tools/cloud/check-boot-order.py) adds ttyS0
(`4:64`, 5000000.serial) and mmcblk0 (`179:0`, 4020000.mmc).
Keep the [regulator barrier and final retry](KERNEL_SPECIALIZATION.md#kernel-entry-to-init).
The [crash window](CRASH_LOG.md) at `58000000..58020000` stays reserved.
Ramoops is already a module loaded by the second replay before the collector.
Missing it loses RAM evidence. Keep the card note, PMIC cause and exact
System.map for address decoding. Early crashes have no guaranteed RAM log.

## Comparing the three splits

**Prior work.** [Android first-stage init](https://source.android.com/docs/core/architecture/kernel/kernel-module-support)
loads ordered modules and their dependencies from a ramdisk before it can
mount partitions. It has a separate recovery list. [Rockchip ThunderBoot](https://github.com/rockchip-linux/kernel/blob/develop-5.10/drivers/soc/rockchip/rockchip_thunderboot_mmc.c)
checks controller and DMA state before consuming a transfer. The
[arm64 boot protocol](https://docs.kernel.org/arch/arm64/booting.html)
expects DMA quiescent at entry, so even our narrowly reserved exception
needs platform proof. Linux [arm64 alternatives](https://github.com/torvalds/linux/blob/v7.0/arch/arm64/kernel/alternative.c)
already have a module path. [Strict permissions](https://docs.kernel.org/security/self-protection.html)
and [livepatch consistency](https://docs.kernel.org/livepatch/livepatch.html)
show why mapping arbitrary executable pages into an active kernel is harder.
None demonstrates this split on H700.

### Cost basis

M. [pack.py](../tools/kernel-split/pack.py) reproduces the original
5,946,283 B frame, applies [branch.py](../kernel/bird-boot/branch.py)
and verifies its inverse, then counts the 16 B mark and zstd 1.5.7
`-19 -T1 --check`. Calls retain their original Image coordinates.
Every early result recompresses the entire Image with the selected ranges
zeroed in memory. Zero runs still cost bytes. No executable is produced.

* The real named Image with branch encoding is 5,578,457 B. The nameless
  **model** removes kallsyms tables, compacts verbose BUG records and
  suppresses unused export records, names and CRCs. It retains 1,608 of
  10,882 exports using undefined symbols from 95 build 16 modules less the
  two now built in, plus module_layout. It leaves file strings and code
  in place. A rebuild can change those, addresses, export demand and padding.
* The combined base is 5,007,491 B (M proxy). The
  [actual nameless plus branch cloud build](KERNEL_SPECIALIZATION.md#names-and-unused-exports)
  was 4,977,426 B (M, different compiler and config). No subtraction of
  the earlier 25 or 15 ms estimates. As a check, moving the filesystem
  ranges from the named Image alone saves 240,532 B. With the first set
  masked the named delta is 244,059 B, the nameless proxy delta 244,070 B.
  Similar deltas do not bound module packaging costs.
* Dot's proxy covers the BPF syscall region, ext2, FUSE/CUSE, Ethernet
  PHY/MDIO, CEC, conntrack/NAT and IPv6 neighborhoods in
  [CUTS](../tools/kernel-split/study.py). Their union packs to a **493,661 B
  difference** (20.74 ms E), leaving **4,513,830 B**. The separate
  [Ubuntu rebuild](BOOT_STAGES.md#modules-in-the-smaller-kernel) saved
  665,563 B (M) or 28 ms E. These are different experiments. The masks
  miss scattered init, data and shared dependencies and may include unrelated
  neighbors. They are a common cost control, never an approved removal list.
* For scale only, keeping observed intervals in the combined base gives
  1,513,210 B (M proxy), adding the explicit closure gives 4,730,910 B,
  and admitting unknown references gives 5,007,491 B. None is a boot test.
  Compression and interval attribution make even the smallest figure an
  unreliable lower bound on a differently linked kernel.

### Cost and failure at the same boundary

Assume the archive is already moving across the jump for every row. The
first column counts packed kernel bytes before Linux. The next includes
the 832,603 B archive (M) and estimated tail through the menu, before
sector padding, excluding common loader and DTB. Times are **kernel read**
and **saving relative to Dot's proxy**. They exclude any new CPU cost.

| Placement after Dot | Before jump B (M proxy) | Through menu B (E) | Read / saved ms (E) | Extra memory and apps-ready effect (E) |
|---|---:|---:|---:|---|
| Existing first set as modeled | 4,513,830 | 5,346,433 | 189.66 / 0 | Comparison point |
| SYSTEM modules for ranks 4–7 | 4,448,121 | 5,280,724 | 186.90 / 2.76 | About 104 KB of ranges absent until requested. About 71 KB packed later, 3.0 ms serial read if all needed. Best 2.76 ms earlier to apps, already 0.2 ms later if forced onto that path, plus load cost |
| **Streamed filesystem modules**, ranks 1–3 | **4,269,760** | **5,419,253** | **179.40 / 10.26** | About 317 KB compressed plus 555 KB expanded and a similar destination during load, about 1.43 MB temporary peak including destination before ELF overhead. Best 10.26 ms earlier to apps |
| Late-map whole interior filesystem pages | 4,277,545 | 5,369,166 | 179.73 / 9.93 | 537 KB reserved destination, 259 KB staged plus decoder workspace, tables and any bounce copy. No final page saving. Best 9.93 ms earlier to apps |

Memory estimates use raw linked spans only as a proxy for memory, never card
time. Module headers, relocations, data, alignment, exported symbols, cache,
allocator and verification buffers still need accounting. After load,
expect approximately the original resident code plus module overhead, less
released init sections. New critical work of **C ms** makes the apps gain
**saving minus C**. Linux-clock apps readiness has no benefit from a shorter
loader read. On the [715 ms measured A path](APPS_READY_PATH.md), a 12 ms
unhidden load would give 727 ms after Linux and lose about 1.7 ms from reset
for the stream (E example). Measure a queued game's first input and sound too.

For the stream, the separate marked zstd sample is 266,452 B (M). The
table instead budgets **316,890 B** (M, gzip -9 on the same unfiltered
ranges) because this kernel accepts gzip initramfs. Neither is a .ko package.
The page case rounds only the new cuts inward to 4 KiB. It needs a separate
decoder and offsets for reversing the branch transform at the original
addresses. A tiny delay in unpacking before Linux buys nothing while the
card is still reading.

### First user and failure for each moved part

Timings here are gates. A feature that cannot preserve its gate stays built in.

| Part | Who needs it first after a split | Missing or corrupt |
|---|---|---|
| [SquashFS](https://github.com/torvalds/linux/blob/v7.0/fs/squashfs/Kconfig) | Early /init mounts SYSTEM or an update image on loop. Include all required decompressors | No final root or apps. Reject before mount, recovery below |
| [JBD2](https://github.com/torvalds/linux/blob/v7.0/fs/jbd2/Kconfig) then [ext4](https://github.com/torvalds/linux/blob/v7.0/fs/ext4/Kconfig) | Journal support before ext4 registration, then [mount-storage](../kernel/rocknix/stock-root/mount-storage.sh) opens the writable loop image. Include any earlier update or ext2 mount | No writable saves. No fallback to an empty directory, format or skipped replay |
| [Overlayfs](https://github.com/torvalds/linux/blob/v7.0/fs/overlayfs/Kconfig) | [bird-mounts](../tools/system/bird-init.c) before application readiness, or any earlier recovery overlay | No writable views. Block launch and report the failed mount |
| IKCONFIG | Earliest diagnostic reading /proc/config.gz, including offline repair | Diagnosis loses its config. Retain unless equivalent access is proved |
| [HID](https://github.com/torvalds/linux/blob/v7.0/drivers/hid/Kconfig) core and generic | Before USB HID coldplug or UHID/Bluetooth, including a controller attached at power-on | External pad or keyboard absent. Keep built-in pad independent and fail the accessory test |
| QRTR and tunnel | Move the kernel name service too. Afterward first AF_QIPCRTR socket or tunnel opener | Client cannot discover its peer. No identified board user, preserve availability |
| INET/TCP diagnostics | First diagnostic netlink dump, possibly a recovery tool | Socket listings missing. Preserve normal TCP and SSH |
| Dot IPv6, conntrack/NAT and matching xt modules | Before automatic IPv6 profiles, packet rules or shared-link traffic. Check USB clients first | Network setup or forwarding fails. Never bypass requested policy |
| Dot PHY/MDIO, FUSE/CUSE | First Ethernet adapter, first FUSE mount or CUSE client including ports | Adapter, mount or device unavailable. Keep USB and MIPI PHY separate |
| Dot media, ext2 and BPF | HDMI may need CEC at bind. This config filters out most media classes. ext4 must accept older ext2 cards before mount. A program may issue bpf() at startup | Lost TV controls, unreadable cards or failed syscall. Keep CEC, ext2 compatibility and BPF capability until resolved. Preserve classic filters and seccomp |

**SYSTEM** is first available after storage setup. Keep required mount and
rescue dependencies out of it. Load optional modules and dependencies from
the matched verified release before their clients. Reject wrong versions
and failed verification, report the affected feature and preserve the menu.
Do not synchronously autoload on a keypress.

**Late mapping** has the filesystem consumers above, plus much earlier
kernel readers. A plausible design would isolate full page-aligned regions
at link time, sequester their metadata, remove early registrations and keep
addresses invalid until verified. Fill via writable non-executable staging,
remove writable aliases, maintain D/I caches and TLBs on all CPUs, apply
local fixups safely and publish RX text and RO data under strict permissions.
No on-fault card reads from IRQ, allocation, abort or MMC paths. A missing
region must force a controlled restart before publication. An unexpected
early fetch could instead panic or hang before a message. Reject this design.

## Recommended handoff

1. Keep one release and one kernel. Replace built-in filesystem registration
   with normal module registration. Generate an explicit dependency order
   from the same build, keeping shared libraries early or carrying their
   complete dependencies. Check mbcache, JBD2, CRC, compression and required
   exports with MODVERSIONS and TRIM_UNUSED_KSYMS. No module may fetch
   itself from the filesystem it enables.
2. Keep the rescue-capable early archive first. Append an independently
   bounded and checked module member in the same contiguous read, with a
   known base length. Reserve the whole rounded region and descriptor list.
   The [current code](../kernel/bird-boot/boot.c) rounds the archive
   address down below `4fa00000`. The example moves
   the base from `4f900000` to `4f800000` (E). Recheck every overlap and
   preserve the crash window. No controller DMA into kernel text.
3. The archive plus sample rounds to 1,149,952 B, **48.3 ms** (E).
   Under the 2 MB working cap that leaves 850,048 B (E) before allowances.
   Budget against **60 ms** for first archive use as well as **97 ms**
   before MMC0 reset (prior device milestones). With a common conservative
   origin, margin is 11.7 and 48.7 ms respectively (E). Do not spend the
   clock-start offset twice. At 60 ms the total budget is only 1,428,000 B
   (E). A card stall erases it. This competes with any other post-jump pack.
4. Extend [the emulated archive protocol](../tools/system/late-archive.patch).
   Require the unfinished counter and compatible selector. Before parsing,
   check bounds, overflow, sector rounding, reservations and descriptor count.
   Wait in Linux before external unpack and before any MMC0 reset, clock
   change or reuse. Check completion, card and DMA errors, ownership and
   piece marks, invalidate stale lines and validate **content** against
   expected lengths and digests bound to the same approved release.
   A sentinel, gzip CRC or MODVERSIONS alone cannot establish identity.
   Decide how the early expected digest is supplied without relying on the
   later SYSTEM check or a circular build. Preserve all existing verification.
5. Keep the extra member opaque until verified. Put its expansion and
   module load alongside the FAT gate, normally behind the usable menu. Use the normal module loader from the early environment,
   with explicit completion before each mount, independent of a working
   launcher. Never make USB or rescue wait for a menu marker. Free
   temporary copies promptly. Prove the unpacker can separate the members
   without adding pre-menu inflation or accepting an unverified prefix.
6. On a missing, damaged, stalled or wrong-build late part, do not mount
   writable storage. Keep the unfinished count, restart into U-Boot
   (watchdog backstop) and reread synchronously. The user sees a restart
   and a slower boot. A persistent fault must give repair with the intact
   base, L2+R2 and USB card mode, or a verified stop for host repair if
   the base itself is lost. No retry loop. Do not claim an alternative
   kernel exists. A fragmented file or a normal U-Boot start needs a
   complete synchronous read and the same checks without the late flag.
7. **Compatibility blocker.** [U-Boot rejects branch.py today](../kernel/bird-boot/README.md#a-smaller-kernel-file).
   Use ordinary zstd for both paths until the same decoding and checks
   exist there. The reported combined numbers assume that blocker is
   solved. Loader, trust and release changes need a separate decision.

## How it could fail

* **Registration outruns delivery.** G all four filesystem initcalls ran
  through `do_one_initcall` at `2114c`, even with no filesystem body hit.
  P slots `da34dc`, `da34e4`, `da34e8` and `da3514` lead to `ext4_init_fs`,
  `journal_init`, `init_squashfs_fs`, `ovl_init`. M 19 incoming BL pairs
  into the ext4/JBD2 mask include `ext4_init_fs → ext4_exit_mballoc`
  and JBD2 cache cleanup. Force allocation failures. Move init, unwind,
  exit, constructors and callbacks together.
* **The patcher gets there first.** M 585 alternative sites, four jump
  sites and 11 exception records point into ext4/JBD2 alone. A further
  55 and 13 alternative sites target overlayfs and SquashFS. The 150 incoming
  pointer candidates include ext4 file operations. Check relocations,
  assignments and indirect users with retained vmlinux, map and objects of
  the exact future build. Confirm no built-in reference to module-only code.
* **Asynchronous work beats the planned consumer.** G `bus_for_each_drv`
  called `__hid_bus_driver_added`, QRTR sent its hello and IPv6 work
  ran before the marker. Exercise preattached USB, HDMI, network, timers,
  alarm/power events, panel variants, deferrals, secondaries and error IRQs.
  Preserve every fixed ID under [the full device check](../tools/cloud/check-boot-order.py).
* **Rescue needs the missing part.** Test L2+R2, card export and update
  before trusting SYSTEM. Verify independent USB access with a dead menu
  and separately with failed storage. [The SSH helper](../kernel/rocknix/stock-root/bird-usb-link.sh)
  defaults to keys and state under /storage. Retaining NCM cannot by itself
  guarantee authorized SSH. Prove key and service availability without
  weakening authentication. Card mode alone does not establish SSH.
* **DMA, cache or restart failure.** Inject short, stale, reordered,
  bit-flipped, timed-out and wrong-version data, missing base or tail,
  clock changes, fragmented reads and watchdog expiry. Prove the next
  ROM read, BL31 restart, synchronous U-Boot, safe stop and crash evidence.
  The existing archive-only emulator test cannot prove physical coherency.
* **It moves the wait.** Require real packed module and kernel deltas, both
  panel and RAM types, dirty journals and immediate queued launches. Compare
  usable, storage, apps, first input/sound, peak and settled memory on matched
  starts. The proposal loses if verification, inflation or loading takes
  back the saved time or a recovery case fails. No promotion on this evidence.
