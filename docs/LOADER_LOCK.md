# The last loader: every idea, in or out

Decided 2026-12-25: a loader change may need a reflash, so the loader is to be exhausted and then locked.
**Order, decided 2026-12-26: the final candidate ships in the [alpha](ALPHA.md#the-loader-in-the-alpha) and is locked after it,** so testers try cards and handhelds we don't have.
If the alpha finds a fault, there is a new candidate, and testers write their card again.
This page is the one list. Each idea that would change the loader has a verdict. **The only candidate is `da698e313fec`** (2026-12-25,
[every path of it](LOADER_PATHS.md)), which has F1 to F8, the split, the fallback and the second copy. **It is on no unit and will not be locked as it is** (2026-12-26): a second review found faults in how failed starts end, listed under [the agreement](#the-agreement) and being repaired. `43ded73e`, `cd6db788` and `677cf337` before it are dropped and never written.
[Its description in Blood](../tools/loader-model/README.md#against-the-final-candidate) is current: every failure row of its map ends as in the model, and its `lock.c` differs in 0 of 11.9 million runs.

**M** measured on A unless it says B, **R** read or counted in code, **E** estimate. Bytes are taken at the card's 23.8 MB/s (M), so 1 KB is
0.04 ms, and one more read command at 0.24 ms in a row and 0.38 ms elsewhere (M, [A](SD_CARD.md#what-one-card-request-costs)). What the boot ROM reads is slower: 1 KB is 0.17 ms (R).

## In short

1. **The loader can be locked and birdOS can still get faster.** [bird-boot splits in two](#bird-boot-in-two-parts): a small part that is locked, and the
   rest as a file of each build, replaced by ordinary updates. The split alone is about 1.6 ms later, and what its second part already does better gives about 2.4 ms back (both calculated).
2. **Then only the first stage and BL31 have to be final.** What is left there is about 3 ms (E), all in the first stage, listed as F1 to F5.
3. **Everything larger is on the other side of that line:** 29 to 33 ms from the late archive (M, from memory), the kernel split, denser packing.
4. **Both kinds of [deep sleep](#deep-sleep-what-it-really-costs) stay possible** (2026-12-25), off: a hook in BL31 for free and an opening in the first stage for 0.15 ms (E).

## Into the final loader

| # | Change | Gain | Risk | What proves it |
| --- | --- | ---: | --- | --- |
| F1 | **[bird-boot in two parts](#bird-boot-in-two-parts)** | About 1 ms with [what `START` does better since](#not-in-the-loader-any-more-each-can-come-with-an-ordinary-update) (calculated), and no loader write for any later idea on this page | Medium. A frozen agreement between the two parts | Every fault case of `check-bird-boot.py` again, with a missing, old, damaged and hanging second part. Ten starts on A from memory |
| F2 | **No eMMC code in the first stage** ([`spl:sd-only`](BOOT_ROM.md#could-the-first-stage-be-smaller), written), and a header that names the shorter length ([rom-length.py](../kernel/uboot-fast/check/rom-length.py) with `used`) | 0.4 ms (R for the bytes) | Low. All card replays pass. New is only the length | The ROM under [brom.py](../kernel/uboot-fast/check/brom.py) with the exact file, then the ROM's own time marks on A |
| F3 | **Two reads for BL31 and bird-boot, from fixed places,** instead of five reads through a general image format. Our packer writes the places into the first stage. **Written as `spl:fixed-places`,** with two reads: one for both would need a new kind of descriptor list for 0.2 ms | 1 ms for four commands, 0.8 for 4.5 KB less in the ROM's read (E) | Medium: a new way to load, where a fault means a dark unit | The linked replays with each piece missing, late or damaged. If it isn't clean, F3 stays out and the rest goes ahead |
| F4 | **No error texts for the serial pads** in the first stage. **Written as `spl:silent`**: driver, texts and their timers are left out of the build, the pads' clock and pins stay set | 0.9 ms (E), 5.4 KB (R) | Low. The notes in on-chip memory stay. Nobody has pads soldered | Same replays, same register trace for RAM |
| F5 | **The 16 s watchdog from the first instruction on,** at every start and not only when the card's session is kept. Not in a USB recovery start, and at most three times in a row, or a broken card would restart for ever. It counts a failed memory set-up too, which today restarts twice a second without end | 0. For safety: today a hang in the first stage **or in BL31** stays dark | Low | **Written as [`spl:stage-watchdog`](../kernel/uboot-fast/README.md), replayed, in no loader file.** [Loader model](../tools/loader-model/README.md) and the replays |
| F6 | **BL31 runs a sleep program that the system hands over.** The loader holds none, so both kinds of deep sleep, or neither, come with a build. **Written as [`program-bl31`](#the-hook-in-bl31)** | 0: 288 bytes in a hole that BL31 already has, and one branch. Nothing moves (R) | Low: no start and no power off comes past it | BL31's own handler on an emulated A53 with 25 calls, each with and without it. Power off and restart on A |
| F7 | **[An opening](#an-opening-for-the-deeper-kind) for the deeper sleep's wake. Written as `spl:opening`** | costs 872 bytes, 0.15 ms (E) | Low while nothing sets the word | All replays pass, and 39 with the word unset, set, and set with a bad program: RAM set-up is the same, write for write |
| F8 | **Images that can't be read twice are read from the loader's second copy.** Found by the [map of the failures](LOADER_PATHS.md). **Written as `spl:second-copy`.** Without a second copy, or with another version in it, the first stage stops as today. The checksum is asked for on that path alone | 0. For safety: without it the second copy helps only if the first stage itself is damaged | Low: runs only where today's start stops | Replays with each image unreadable in one copy and in both |

F2 to F4 are separate items, so each can fall out alone. The RAM code stays byte for byte the source it is, and its register trace must not change.
With F2, F4 and F5 the first stage is 33.3 instead of 40.9 KB, so the ROM reads 14 sectors less: 1.2 ms (E). With F3 too it is 27.8 KB: 25 sectors less, 2.2 ms (E),
and three read commands less, 0.7 to 1.1 ms (E). F7 and F8 take two sectors of it back. The memory set-up's writes and waits are the same
ones in all fourteen emulated cases (seven memory shapes, both supplies), and the card replays pass. In no loader file.
Also in the final file: the [fallback for a build that hangs](LOADER_SAFETY.md). That page also answers the second copy of the loader.

## bird-boot in two parts

| | Locked, in the raw area | In a file of each build on BIRD |
| --- | --- | --- |
| Holds | Unfinished count, watchdog, which build to try, card reader, FAT, selector, checksum, U-Boot | Processor clock, panel, both unpackers, device tree edits, late archive, the jump |
| Size | 20.7 KB, 4 of them the memory map and the gap before it | 117 KB with both unpackers, 70 without zstd, as in build 26 |
| Changes with | Never | Each update, like the kernel |

- **What it costs.** These bytes are read at every start already, only from another place. From memory on A (2026-12-25, 12 starts, 3 of a kind) every
  1,000 bytes cost 0.042 ms, and looking `START` up, opening and checking it 0.9 ms. Both parts together are 16 KB larger than one (0.7 ms). So the split alone is
  about 1.6 ms later (calculated, no real start yet). What `START` itself saves since is in the [list below](#not-in-the-loader-any-more-each-can-come-with-an-ordinary-update).
  Against it stand 43 KB of zstd (R, 1.8 ms) that a build with a kernel in two halves doesn't carry any more.
- **If the file is missing, damaged or needs a newer** agreement, U-Boot starts at once, as for an unknown kernel today. If it hangs, the watchdog and the
  count lead there.
- **What U-Boot can start is then frozen too:** zstd and the two halves. A later build with another packing has to bring a kernel U-Boot can read, or a damaged
  second part ends in a light that blinks. That belongs in the updater's check.

State, 2026-12-27: in the loaders from `87feeab5` on (`TWO_PARTS=1` of [build.sh](../kernel/bird-boot/build.sh)). Every build since 22 brings a `START`. The [fallback for a new build](LOADER_SAFETY.md)
and its second selector are in it.

### The agreement

The one thing that is frozen between the two. Agreed on 2026-12-25 with the thread for the loader's safety part. As code: [agreement.h](../kernel/bird-boot/agreement.h), which decides where the two differ.

| | |
| --- | --- |
| Name | `START` in the folder of the kernel that the selector names. No new selector line, so U-Boot and older tools read the selector as today. An old build brings its own |
| Head, 64 bytes | Magic, CRC-32 of everything behind these two words, version of the agreement, file length, entry, flags. The length must equal the folder entry's |
| Place | Always 0x4a100000, up to 1 MiB. The locked part stays whole below it until the jump into Linux |
| Entered | As an ordinary function with one pointer: second level (EL2), one core, both caches on, memory mapped where it is, watchdog running with 16 s, interrupts and SError masked, card selected and idle, its controller's DMA off |
| Told | Version, length of this record, counter at entry, when the card's 8 s began, the selector's text and which selector it was (`extlinux.conf` or `trial.conf`), the tree word BL31 found, the folder and FAT sectors read so far, where BIRD begins, how many starts in a row did not finish |
| Returns | "Unknown": U-Boot at once. Before that the card is quiet, its controller's DMA off, no second core runs, and memory map, vectors and caches are as they were. "Broken": a restart, and the count decides. Not returning is a jump into Linux, or the watchdog |
| Must not | Write the locked part, or return "unknown" while the card still sends or a second core runs |

- **The locked part looks at three things only:** the count and the fallback word, the `LINUX` line, and the file's head and checksum. How the rest of the selector is
  read, what a kernel looks like, how much memory there is and what Linux is told belong to the file.
- **The sectors already read go with it.** Otherwise the file would read the same folders again, about 1 ms (E). It may ignore them.
- **Version 2 is for a `START` with a second core:** the memory map it takes over has 32 bits of address and four entries on a 64-byte boundary, no longer 39 bits on 4 KiB.
  A `START` asks for what it needs, so one without a second core still says 1. No build brought a second core with version 1.
- **A new version only adds fields at the end.** The locked part refuses a file that asks for a higher version than its own, and that is the same case as a damaged file.
- **No file, a damaged or a refused one:** U-Boot at once, at a first start. At a new build's one [try](LOADER_SAFETY.md) it is a restart, and the old build starts with its own `START`. A build known only from `trial.conf` counts as one that U-Boot can't start.
- **`START` never writes the count or the fallback's word.** Every build made after the split carries `bird.unfinished=1`, and its Linux clears both.
- **One bit in the head says "U-Boot can't start this kernel".** Then an unfinished start tries `START` again instead of U-Boot, at a count of 1 and 2. From 3 on [one rule](#how-a-chain-of-failed-starts-ends) holds for all. The locked part reads the
  selector and `START` without DMA then, the way it reads U-Boot, so a start after a failure needs nothing that U-Boot's would not.
- **A selector that is missing, empty or damaged:** the other selector is tried before U-Boot. Damaged means that neither "linux" nor "kernel" stands anywhere in it. One that speaks of a kernel in a form this
  part doesn't read (line ends of Windows, `KERNEL`, over 4 KB) is a person's: it stays U-Boot's.
- **One spare build,** named by `/extlinux/spare.conf`. The updater writes it (below), and without it all is as before. (`trial.conf` can't serve, as the [model](../tools/loader-model/README.md) showed:
  it may name a build that was never tried or failed, and a hang in it would then stay dark.)
  - A build with a `START` says so in its selector: the word `bird.start=1` inside `APPEND`, as `bird.unfinished=1` is. **Without it nothing leads to the spare,** so a build from before the split
    is never taken for a broken one. No selector that names a kernel at all counts like the word.
  - With it two things lead there. The selected `START` is proven bad (missing, damaged, refused). Or three tries are used up, because `START` can't be read or U-Boot can't start the build.
    One or two unfinished starts never do, because switching off says nothing about the build. Three in a row do: the owner decided on 2026-12-26 that the older build may come by itself
    then, and after a failed first start of an update.
  - **Not built yet, in the system and not in the loader:** a note on the screen after such a start, and a way to stay on the spare. Today only Updates says that an update didn't start, nothing speaks of a spare
    start, and the chosen build is tried again at the next switch-on.
    It is to stay on the spare by itself, written once the menu runs, and to offer the newer build again.
  - It comes before U-Boot. Its start writes the count 4, read back, so **the spare gets one turn per chain.**
  - **`da698e313fec` and every loader before it** had a fault here, found 2026-12-26: U-Boot cleared the count right before Linux, so a build whose Linux dies early restarted without end, with or
    without a spare. One fault is enough. Repaired 2026-12-26, in no loader file yet: [below](#how-a-chain-of-failed-starts-ends).
  - **Who writes it:** the updater, when a new build has started once (the old one becomes the spare) and, for build 23, when somebody goes back (the newer one does, and Tools > Update says so). Only a build that has run:
    going back straight after an install, before the new build was ever started, leaves no spare. After "Keep" there is one build and no spare. After the spare has started, the updater selects it and removes the file ([staying](LOADER_SAFETY.md#saying-so-and-staying)).
    So after going back the spare is a build that somebody had turned down. It did start, and it comes only when the chosen one can't.
  - Missing, empty, damaged, without a `START` of its own, or a word that doesn't take the 4: as if there were none, without a restart.
  - Not in a new build's try, and not if the clock chip keeps no count. A `START` that is bad beside a selector that a person changed doesn't lead to it either. **After three failed starts it comes whatever the selector says:** that
    selector isn't read then, because reading it may be what fails.
  - **For whoever writes it later:** only a build that reached its menu and cleared the count, with `bird.unfinished=1` in its line. Delete it, synced, before that build is deleted.
- **Every count a restart or a second try depends on is read back.** If the clock chip didn't take it, the watchdog goes off before the next risky step, so nothing can loop. An exception while the watchdog is off stops too, dark and without blinking.
- **What comes next is one function without registers** ([step.c](../kernel/bird-boot/step.c)). A test asks it for every count and result, and the [model](../tools/loader-model/README.md) can.
- **The checksum uses the processor's own CRC-32 instruction,** eight bytes at a time.
- **Half written:** can't be reached, as the updater writes the selector last. The checksum is for a card that forgot something.
- **Trials need no loader write:** a new `START` can be tried on a unit from memory, like the lab builds today.


### How a chain of failed starts ends

Repaired 2026-12-26 on `main`, in no loader file and on no handheld. **Every start raises the count before anything of a build runs, and only a system that runs clears it.** U-Boot follows it too: it leaves
the count to a build that says `bird.unfinished=1`.

| Count | What starts |
| --- | --- |
| 0 | `START` |
| 1, 2 | U-Boot in its safe mode, or `START` again if only that can start the build |
| 3 | The spare build. Without one, U-Boot |
| 4 | U-Boot once more |
| 5 | Nothing. The light blinks for a minute, then the handheld switches off, so a loop can't empty the battery. The count is 0 |

- **A normal press of the power button starts again from the top.** Nothing has to be held or reset.
- **A person who switches off early each time** gets there only after five starts in a row that never reached the menu. One start that reaches it clears the count. On a card with a spare the
  fourth start brings that one, and the chosen build is back at the next switch-on.
- **All of these starts are watched,** U-Boot's last one too. Without a working clock chip there is no count, and then there is no watchdog either.
- **Checked by playing whole chains** with the real `lock.c`, `step.c` and U-Boot's own counting ([chain.c](../kernel/bird-boot/check/chain.c)): 1.8 million, each with a fault once, twice or always. All end in a
  system that runs or at the light, after at most 14 starts, and never at the light beside a spare that is good. Five starts that end in or right behind the read of U-Boot lead to the count 3 for that. With the U-Boot of `da698e313fec` tens of thousands don't.
- **Played with people too:** somebody who switches off at any moment of a start, up to eight starts in a row, comes to a system that runs with the next press, or with the one after the light.
- **A Linux that runs but can't clear the count** would be punished: every fourth start would be the spare build and every sixth the light. So Linux looks for the clock chip by its fixed path and by its class
  ([bird-unfinished.h](../tools/system/bird-unfinished.h)), and [check-bird-boot.py](../tools/cloud/check-bird-boot.py) fails if the word isn't 0 after that. **Run it with every release's kernel and tree.**
- **A slow card has time enough.** The 16 s begin again when U-Boot does and end with Linux's watchdog driver. A safe start took 1.1 s of them on B (M, 2026-12-19: 10.8 MB in 46 reads, 0.46 s, and 0.65 s that no card
  changes). A card at the lowest speed class, 2 MB/s, that takes the longest time the SD rules allow before each read, 0.1 s, would need 10.7 s (E). So 5 s are left in the worst case, and B's card could be 33 times
  slower. Such a card also gets here only after a start that failed: `START` reads less, and faster. No slow card was timed on a handheld.
- **It costs an ordinary start nothing:** the count is written once, as before.
- **The first stage has a light of its own,** after three starts in a row that ended in it or in BL31. That one blinks until somebody switches off or the battery is empty: no BL31 runs yet that could cut the
  power, and an own way to the power chip would make every start read one sector more, 0.09 ms (R). Holding the power button ends it, the next press tries everything again.

## Not in the loader any more: each can come with an ordinary update

With F1 these need no decision before the lock. Without F1 every one of them would.

| Idea | Gain | State |
| --- | ---: | --- |
| [Linux waits for the archive](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives), not the loader | 15 ms (M, build 24's kernel from memory, 5 starts with it and 4 without, 2026-12-27). Smaller kernels before it: 29, 33 with two halves | Written, in the candidate too. The card-cut trial passed 3 of 3 on A, 2026-12-25. On for build 25 |
| [Kernel split](KERNEL_SPLIT.md) | nothing at today's sizes (M) | Stopped, off |
| Device tree packed: 49,524 bytes become about 9,000 (R) | 1.7 ms (E) | **New.** Unpacked while the kernel is read. The panel wakes 1 ms later, which nobody waits for |
| The sectors of the file table that the kernel and the archive need come in one read each, not eight sectors at a time | about 1.5 ms (E): five or six commands less at 1 KiB clusters | **Written, in `START`.** Reading the kernel before its chain is checked would save one more, but a kernel in pieces would then always go the slow way |
| Processor voltage set while the card sends the device tree, not before it | 0.3 to 0.5 ms (R, 14 bytes on the power chip's bus) | **Written, in `START`.** All four rows with this mark together: 1.5 ms on A (M, from memory) |
| Kernel's first sector not read twice: its first 16 KB say what kind it is, before the panel is touched | 0.25 ms | **Written, in `START`.** All four rows with this mark together: 1.5 ms on A (M, from memory) |
| `START` uses the locked part's memory map, not its own | 0.2 to 0.3 ms: 4 to 8 KB less to read | **Written, in `START`.** All four rows with this mark together: 1.5 ms on A (M, from memory) |
| [Turns of 16 KB](../kernel/bird-boot/README.md#two-halves-on-two-cores) instead of 64 | under 1 ms, only with the late archive | Known |
| Idle cores do Linux's memory work | up to 10 ms (E), partly gained in Linux since | [After the split](BOOT_TECHNIQUES.md#never-judged-before-today) |
| Any denser packing of the kernel | 0.3% left in this format (M) | Its unpacker travels with the build |
| Full speed with 512 MiB, 1 GiB or 4 GiB. Today anything but 2 GiB takes the slow way through U-Boot | about 90 ms on such a unit (E) | No such unit here |
| Repair with L2+R2 when the kernel itself is broken, a dark start from the charger, another panel | 0 | Each reads a register or two (0.1 to 0.4 ms, E) if it is ever wanted |

## Out, with the reason

| Idea | Gain | Why not |
| --- | ---: | --- |
| RAM set up once instead of four times | about 16 ms (E) | decided 2026-12-25 |
| Card set-up, or a read into on-chip memory, beside RAM training | 1 ms and up to 5 (E) | It changes what goes on while RAM is trained. A bad result is not a failed start but wrong data later. Today's rule excludes it, and I would keep the rule |
| Faster card clock, 1.8 V modes | large | The owner. A card in 1.8 V mode may be unreadable to the boot ROM after a hang |
| [`spl:card-25mhz`](../kernel/uboot-fast/README.md#build) | none any more | The kept card session leaves out the commands it sped up. Both together don't fit |
| A record of the files' places on the card | 2 to 3 ms (E) | A second truth about which build starts. After a power cut or a change on a computer it can name the old one. Reading the folders costs less than one such mistake |
| Kernel's read started before BL31 | 0.6 ms (R: BL31 has 177,000 instructions and 0.2 ms of waits left) | Needs the record above |
| bird-boot arrives while BL31 runs | 0.6 ms (R) | BL31 reads the tree behind it. Not worth a new order for that |
| Smaller BL31, no tree in it, its bus set-up reused | 0.2 to 0.5 ms (E) | Power off uses the same code. A unit that can't switch off costs more |
| A small first program that loads the real first stage faster | less than F2 to F4 | It would need the RAM, power and card code itself |
| Data cache, higher clock or instruction cache earlier in the first stage | under 0.1 ms (E) | 110,000 instructions in all. The instruction cache would run during RAM training |
| Power chip's bus faster than 400 kHz, fewer rail writes | 0.3 ms (E) | Voltages stay as they are |
| Small cuts one by one: empty hooks, schedule check, eight-byte move of the tree, repeated clean-ups in BL31 | under 0.05 ms each (R) | The move and the image lookups go with F3. The others don't pay for a changed file |
| [Power chip's switch-on order](BOOT_TECHNIQUES.md#the-power-chip) | unknown | No write to those registers on any unit. A wrong value means no start until the battery is off |
| Shorter hold of the power button | 0 | At the chip's shortest |
| [Panel woken in the first stage](MENU_BEFORE_LINUX.md) | 0 | It is ready before Linux's first picture already |
| Menu or its background shown by the loader | - | [No](MENU_BEFORE_LINUX.md): the usable menu gets later |
| Snapshot of a started system | - | [No](BOOT_TECHNIQUES.md#a-snapshot): more bytes than it saves |
| LZMA or xz on four cores | negative | One core each would finish after the card |
| Restart without the watchdog's half second | up to 0.5 s of a restart, nothing of a start | The chip's shortest. A restart through the power chip would lose the crash record in RAM |
| 4 ms the ROM waits if a bit in its clock register is off | 0 on A (M) | Not a loader change. **Look once on B and C** with `rom-facts.py` |

## Deep sleep: what it really costs

**Two kinds, and the lock treats them differently.** Neither is ready, and a trial of either needs the owner's own yes.

| | RAM asleep, power chip on ([planned](DEEP_SLEEP.md)) | Almost everything off |
| --- | --- | --- |
| Battery | 3 to 4% an hour elsewhere, unmeasured here | 0 to 0.1% an hour elsewhere |
| Opening the lid wakes it | Yes | No, only the power button |
| In the loader | BL31 | BL31 **and the first stage**, which has to bring RAM back without erasing it |
| Cost at every start | [0.9 ms as designed](DEEP_SLEEP.md#what-the-larger-loader-costs-at-every-start), **about 0 in the form below** | **About 0.15 ms** as an [opening](#an-opening-for-the-deeper-kind), 1.5 with all of it in the first stage (E) |
| After the lock | Can still come, if F6 is in | Can still come **only if the opening is in** |

**The 0.9 ms can go.** 18,904 of BL31's 20,480 extra bytes are the program that runs while RAM sleeps. Nobody needs it at a start. Linux can put it into BL31's reserved memory
just before it sleeps, and BL31 checks it there. BL31 with everything but that program is **exactly as long as without deep sleep** (built here with GCC 13.3:
41,061 bytes both ways, 61,541 with the program inside). The program then also comes with an update, so a fault in it, or RAM of the other type, needs no new loader.
Without it, or with a damaged one, BL31 has to refuse the sleep. Neither the hand-over nor that check is written. The Mac's compiler lays BL31 out differently: if the
remaining code misses its page there, the price is 4 KB, 0.17 ms.

### The hook in BL31

[`program-bl31`](../kernel/uboot-fast/jump/patches/program-bl31.S), off, in no loader. A new call to BL31 (`0xc4004257`, with the program's address) checks the program's head, length and CRC-32,
switches translation and the data cache off, copies it to on-chip memory, takes the checksum over that copy and runs it there. When it returns, everything is as before and Linux gets its answer. A wrong or damaged program is refused.

The supervisor's rules for it (2026-12-25), and how each is met:

1. **BL31 never says by itself that it can sleep.** It is no part of PSCI, so Linux lists no `deep` because of this loader, and builds 17 to 20 can't try it. Only a kernel with a driver of its own makes the call.
2. **The copy that runs is the one checked:** mark with version, length from 48 to 24,576 bytes, checksum. The entry is always byte 16. It always runs at 0x20000. Linux does name the address it is read from, any 64 bytes above BL31's own 256 KiB.
   A fixed one would take that memory from every build for good, and the copy is checked anyway. A wrong or damaged program is refused, a wrong address isn't: it ends in a fault at the highest level, and the unit hangs or restarts.
3. **A refusal is an answer to the call,** before anything went to sleep. Handing over and sleeping are one call, so there is no later point where BL31 finds a bad program and can't return, and nothing left over from an earlier hand-over.
4. **BL31 knows no RAM type and no power chip.** All that is in the program. It doesn't check that the other cores are off either: that is the driver's job, and the first test of any build that brings a program.
5. **Power off and restart run the same instructions as today:** PSCI calls branch away before the one changed instruction. Owed: the map of the final file, and both on A.

- **Why not the [older design](DEEP_SLEEP.md) with the program inside BL31:** it adds 24 KB to every start, fits one RAM type, and a fault in it would be locked.
- **What it leaves to a build:** the program itself (today's stub needs a small frame around it), a small Linux driver that switches the other cores off and makes the call, and for the deeper kind keeping
  the whole state of the processor. The program returns like a function, also after a wake through the [opening](#an-opening-for-the-deeper-kind). PSCI knows nothing of it, so Linux doesn't offer `deep` by itself.
- **Who may call it:** only Linux's own kernel can. It gets more power than before: code at the highest level. Whoever has the kernel on this handheld can already write the loader, and nothing secret lives there.
- An older loader answers -1 to the call, this one -2 to the question alone, so a build can tell.

### An opening for the deeper kind

Decided 2026-12-25: what does it cost? Worked out from [nuubOS's patches](https://github.com/baf93/nuubOS/tree/7be237d/patches/u-boot/platform/h700) (0003 and 0007) and our
first stage. Nothing built. nuubOS puts the wake into the first stage: the power key starts the unit from cold, the first stage finds a word in the clock chip, sets
the RAM controller up without erasing RAM, and jumps back into BL31.

| Where the wake code lives | First stage | Every ordinary start | RAM code of an ordinary start |
| --- | ---: | ---: | --- |
| nuubOS's way: conditions inside the RAM code | about +1 KB | 0.2 ms (E) | Changed, though it should write the same values |
| A second copy beside it | about +9 KB (R: today's is 7.2 KB, with tables) | 1.5 ms (E) | Same |
| **An opening:** with the word set, read a program from the card into **on-chip memory**, check it, run it | **under 1 KB** (E) | **0.15 ms** (E), one register read and the bytes | **Same source and register trace. All wake code is in the build's own files** |

- **Nothing overwrites the sleeping RAM,** because the program never goes there. The system notes the program's place on the card in the clock chip before it sleeps.
  The read goes on from the card session the ROM leaves. Without one the wake is given up.
- **The way into this sleep comes with a build too,** if BL31 runs a program handed over by Linux, as in F6. So F6 should take any such program, not only the planned one.
- **Never dark:** the word is cleared before anything else, so there is one try, under the watchdog. Any failure is an ordinary start. What was in RAM is lost, as with an empty battery, so
  the game's position has to be on the card before the sleep.
- **Damaged memory can't be ruled out, only found.** nuubOS had flipped bits after wakes: games crashed within 1 to 3 minutes, until it kept every trained value.
  Our RAM code is U-Boot's, not theirs. The [planned kind's program](DEEP_SLEEP.md#what-it-is) repeats it without erasing RAM and is used on ROCKNIX, but with the chip's own supply on. A checksum over the memory in use at each wake would find it, for up to a second of wake time (E).
- **Work:** the opening is small, and that program is a good part of the wake. The rest is large: nuubOS's part in BL31 is 1,100 lines, and clocks, pins, display, sound and sticks each have to be written back.
- **Tests:** about 15 to 20 trials on a unit, among them 100 wakes with hashed memory, a whole night, and other temperatures. **Unless the clock's alarm turns out to work, somebody has to press the power button each time.**
  It also writes the power chip's sleep registers, which needs the owner's yes. Units with the other RAM type can't be tried here.

**Rules the model of the split, F5 and the opening found** (2026-12-25, before any code):

- **F5 counts to three.** With one watchdog in a row, switching off during the first stage and one hang after it are enough to stay dark. It counts in a word of its own,
  `0x07000104`, as `0x42435301` to `03`. bird-boot's count in `0x07000118` is never touched, so the watchdog runs over a count too.
- **The wake program clears the first stage's own word first, and only that word, never a count.** A wake doesn't pass bird-boot, which clears it otherwise. The watchdog runs until Linux has it back.
- **The wake program checks that RAM is whole and that the card is the same with the same contents.** Linux remembers the old folders, so a card changed on a computer meanwhile could damage saves.
  Any difference is an ordinary start. The planned kind has the same question.

**Decided (2026-12-25): both kinds, off until each is proven, and a person can choose.** F6 and the opening go into the final loader as two items: F6 costs no time, the opening 0.15 ms (E). Either falls out alone if its
checks fail. No wake program now, and no trial of either kind without the owner's yes to exactly that file.

**The opening's two words** in the clock chip: `0x07000104` says wake (shared with F5's count, below), `0x07000108` is the program's sector. Length and checksum are in the program's own head. Nobody but birdOS's loader uses them: not the ROM, the
unfinished count (`118`), the trial word (`11c`), the launcher (`100`), the crash log or the planned kind's own notes. The wake word is cleared before anything is read. A wrong or old word, no program, or a bad checksum end in an ordinary start.
**One word, two meanings, never mixed up:** the wake is one exact value, `0x4b415742` ("BWAK"), and the count is `0x424353` with the number in the last byte, so no count is a wake and
no wake is a count. Each reader compares all it knows and takes anything else for nothing. A count can only stand while starts fail before bird-boot, and no system runs then that could ask
for a wake. bird-boot clears the word at every start. Linux writes the wake last before it sleeps. F7's code has to keep that value apart by an assertion when it is written.

**In stages while the lid is shut:** possible. From the planned kind the clock already wakes the unit [once an hour](DEEP_SLEEP.md#policy) with the screen off, by design and untried here. That wake can decide to go deeper.
What can follow the deeper kind is below. First measure what the planned kind loses in an hour: near 1% nobody needs the deeper one.

**Can the deeper kind end by switching off?** (2026-12-25; from documents, nothing tried.) Yes for a low battery, open for a timer.

- **Known:** in that sleep the power chip wakes the unit from its own events. nuubOS leaves two on: the power button and the lower battery warning, which can be set from 0 to 15%
  ([AXP717 datasheet](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf), `1BH`, `40H`). The wake program can read which it was (`48H`) and switch off instead of waking.
- **Known:** the power chip has no clock that could wait for hours. Its only general timer is a watchdog of up to 128 s.
- **Likely:** the main chip's clock keeps running and has an alarm that can "wake external devices" (H616 manual). The power chip wakes when its interrupt line is held low for 4 ms (`25H` bit 5), and
  it can even start from off after 16 ms if the factory left that on. Not known: whether the alarm pulls that line on this board. [Check K3](../apps/clock/README.md#on-a-handheld) tells the off case: set an alarm, power off, see if it starts.
  A yes there proves the wire. A no leaves the sleep case open, because the factory setting could be the reason.
- **Without any of it:** the planned kind wakes once an hour and can choose to switch off itself, so the order can be planned kind, then either the deeper one or off.
- **Worth it?** nuubOS lost 0 to 1% in 8.6 hours in this sleep. Switching off adds little beyond a safe end at a low battery, and the wake after it is a whole start. The locked part needs nothing extra for any of this.

## What the lock then means

**A rule, not a switch.** Nothing in the handheld changes, and nothing stops anyone from writing that part of the card. It means that we don't change those bytes any more: no update writes them, and every later
build is made to work with them. The loader is on the SD card, so a card reader can always replace it. What is locked is the file with exactly one checksum, named here on the day.

Locked: first stage, BL31, the first part of bird-boot, U-Boot behind it. **The list of ideas is closed** (2026-12-25): only F1 to F8, the fallback and faults in safety
still go in. F2, F3 and F8 fall out if they aren't clean. The owner buys a newer RG34XX-SP before the lock, so it waits for that unit too.

**The bar** (the owner, 2026-12-26): clean code in the locked part, nothing left to make faster, and every instruction in its best place.

## What must be true before the lock

In this order. "Done" needs a result behind it, not a plan. 2026-12-26. Rows 6 to 8 and 12b were done for `da698e313fec`, which will not be locked: **they are owed again for the next file.**

| # | Condition | State | Owed by |
| --- | --- | --- | --- |
| **On a computer** | | | |
| 1 | The split and the fallback agree with the [model](../tools/loader-model/README.md), and pass every emulated start | Done for `c2d2fb9dc`: 450,500 runs of `lock.c`, `step.c` and `choice.c` on a PC, none ends elsewhere, and every emulated start. Done for the later rules too (one spare build, no loop with a faulty clock chip, a restart after a failed try): 11.9 million runs agree in the model, on a PC, and every emulated start with them. One start failed once on a panel wait and then passed 40 times; its cause isn't known | Models thread, boot audit thread |
| 2 | Split and fallback read by the safety thread and the supervisor, then on `main` | **Done** 2026-12-25: yes from both, on `main`, off | - |
| 3 | F2, F4, F5: every card replay passes, memory set-up writes the same | Done with the cloud's compiler | Boot audit thread |
| 4 | F3 and F8, or left out | **Written, all linked replays pass** | Boot audit thread |
| 5 | F6 and F7, off, or left out: an ordinary start is unchanged | **Written, off.** F2 to F8 together in one first stage pass every linked replay with the cloud's compiler, 28.8 KB | Boot audit thread |
| 5a | Every line of the locked part read again by someone who didn't write it, with a list of what can go; the list judged, the changes made and read by the supervisor | Open (2026-12-26). The locked source stays as it is until then | Boot audit thread |
| 5b | **The last change to the code: placement.** A build step sets the order of the functions, the alignment of the hot ones and what fills the gaps. First measure: sectors read. Second: instruction cache lines touched. [What it can give](#placement) | A trial on a computer, nothing on `main` | Boot audit thread |
| 5c | The hand-over to `START` with files of a later agreement version, longer heads, wrong lengths and damaged bytes | A later version, an empty, a cut and a damaged file (head, body, last byte) pass emulated. To be run again with the final file | Boot audit thread |
| 6 | One final file from the pinned compiler, all replays and emulated starts again with exactly that file and a signed build | **Done for `da698e313fec`** (2026-12-25): locked part and `START` built again in the cloud give the same bytes, all linked replays pass, 105 of 105 emulated starts pass. The Mac's six with the signed 20 pass too: from the first copy and from the one at sector 512, with `START` twice each by bird-boot, without it once each by U-Boot | Boot thread builds, boot audit thread checks |
| 6a | **The same source gives the same file, byte for byte, on two computers** with the pinned compiler | The locked part and `START` did, for `da698e313fec`. The first stage, BL31, U-Boot and the whole file: open | Boot thread, boot audit thread |
| 7 | [Every path of that file mapped again](LOADER_PATHS.md), and the model compared with it | **Mapped for `da698e313fec`**, and `lock.c` agrees with the model in 11.9 million whole runs | Boot audit thread, models thread |
| 8 | The boot ROM takes the shorter first stage ([brom.py](../kernel/uboot-fast/check/brom.py)) | In the replay with a cut stand-in: it takes the length, checks the checksum, enters at the same place, and tries sector 512 if the first copy is bad. 7,680 bytes less are 1.30 ms less on the bus. With the candidate's exact first stage and the exact ROM: taken with 28,672 bytes, 6.84 instead of 8.92 ms on the bus. With sector 16 empty it takes the copy at 512, 6.94 ms | Boot thread |
| 9 | Updater: `START` in its file lists, `trial.conf` before `extlinux.conf`, a `START` for a newer locked part refused. Linux: watchdog kept through a new build's try | Open | Updater and safety threads |
| 10 | A build for this loader carries `START`, and `bird.unfinished=1` and `bird.start=1` in both signed selectors | On for build 22 on `main` (2026-12-25), and tried on A from memory. bird-ready clears the count, bird-init at every ordered stop | Boot thread |
| 10a | **No loader with a second copy is written before [write-cuts.py](../tools/loader-model/write-cuts.py) has passed with the writer that writes it**, with the way back to `1c9d2aa6` and to `fe50103b` | Passed 2026-12-25: no cut leaves a mixture, and only `fe50103b` as the old or the new file has a moment without a loader | Models thread, boot thread |
| 10b | Any file in **one** part from this source is a new file too: its own emulated starts and trial on A. | Rule | Boot thread |
| **On A** | | | |
| 11 | The [card-cut trial](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives) | **Done** 2026-12-25: 3 of 3, back by itself after about 23 s each time | - |
| 12 | The new bird-boot with `START` from memory: ten starts, then a missing, a damaged and a hanging `START`, and a build that hangs on its one try | First round with an earlier version (`ae2666462`): **22 of 22 clean** (M), menu, storage and apps as in one part. 309 instead of 303 ms from the first instruction, because a start from memory reads `START`'s 120 KB in addition; a written loader has them out of its own read. **Second round** (2026-12-25, `START` of 19f8f82dd, installed 20): ten starts in turn, choice to kernel 256.8 against 258.3 ms with the `START` before it, no overlap (M). A damaged `START` led to U-Boot, a hanging one through the watchdog to A's own loader, a damaged one with a spare build to that build. Each came back to the menu by itself. Still owed: a build that hangs on its one try | Boot thread |
| 12b | **Before the write, in this order:** the candidate's parts and ten starts of its exact locked part from memory, [the way back](LOADER_SAFETY.md) tried with the exact files, then a build with `START` and `bird.unfinished=1` on A | The locked part of `da698e313fec` in its lab form (same source and compiler, `START` to the byte) from memory on A, 2026-12-25: ten of ten starts by bird-boot, and with 1 and 2 unfinished before it U-Boot starts the card's own build, as the model says. **The exact bytes wait for build 22 on A:** they look for `START` beside the card's own kernel. The writer and the way back tried with the exact files on the Mac. Build 22: open | Boot thread |
| 13 | **Only with the owner's OK for exactly this file and someone with a card reader beside A.** The file written: 20 starts and 5 from off, read back, times noted. Power off and restart. A start with 1, 2 and 3 unfinished before it | Open | Boot thread, the owner for "from off" |
| 14 | An ordinary update and going back, over the new loader | Open | Updater thread |
| **On B, then C** | | | |
| 15 | The same file: 20 starts, 5 from off, power off | Open, only after A | Boot thread, the owner |
| **On the newer unit** | | | |
| 16 | **Nothing written:** its stock card read in the Mac ([boot0-dram.py](../kernel/uboot-fast/check/boot0-dram.py)), and that card kept as the way back. Expected: set 14, no difference but `tpr11` and `tpr12` | Waits for the unit | [LPDDR3](LPDDR3.md#before-writing-a-unit), step 4 |
| 17 | A second card with our loader, then [strap.py](../kernel/uboot-fast/check/strap.py): PH6 low, 1200000 uV, 1024 MiB. The screen pin read | Waits for the unit | The same, and [UNIT_SETUP](UNIT_SETUP.md) |
| 18 | [load.sh](../kernel/uboot-fast/check/load.sh), then the final file: 20 starts, 5 from off, standby | Waits for the unit | The same, step 5 |
| **In the alpha** | | | |
| 19 | The owner says yes to shipping exactly that file | Open | The owner |
| 20 | **Many starts with many kinds of SD card,** also cold and with a nearly empty battery. A fault of the loader ends the row, a card that no system can read doesn't | Open. Our own handhelds have seen few cards | Testers |
| 21 | **Each memory type and size we don't own is started by someone, or named here as untested:** 1 GB, 512 MB, LPDDR3 | All three untested | Testers, and the newer unit |
| 22 | Nothing in the testers' reports points at the loader: no start counted as unfinished without a reason | Open | Boot audit thread |
| **The lock** | | | |
| 23 | The owner says yes to locking exactly that file, by its checksum | Open | The owner |

**Known and accepted: a healthy handheld can blink once.** After five starts in a row that lost their power while the locked part or U-Boot read the card, as with a nearly empty battery, the next one takes them for
[crashes](LOADER_PATHS.md#what-the-map-found) and stops with the blinking light. That clears the word, so switching off and on starts normally.

## Placement

Counted on a computer with the cloud's compiler (2026-12-26), for a trial copy that is on no branch. One sector is about 0.02 ms for what bird-boot's own part of the file costs, and 0.09 ms for what the boot ROM reads (R).

| Piece | Today | Of it filler | What placement could give |
| --- | --- | --- | --- |
| Locked part of bird-boot | 20,808 bytes, 41 sectors | About 8,600: 4,076 are the unused end of a page table with three entries, 840 stand before it, 1,784 before the exception table, 1,900 inside it | 9 sectors with a page table of four entries, 3 to 4 more with functions in the gap. **About 0.27 ms (E)** |
| BL31 | 41,065 bytes, 81 sectors | 2,752, most of it inside the exception table | 1 to 5 sectors, up to 0.1 ms (E) |
| First stage | 28,643 bytes expected with the pinned compiler, 56 sectors | 249 | Nothing by order alone. The next sector needs about 480 bytes less code |

**Tried on that copy: 10,888 bytes, 22 sectors.** The exception table begins at the file's first byte and has only the four places that can be entered, the page table has four entries, and code that waits for the
card is built for size. `START` is 5.6 KB smaller too. Together 30 sectors, about 0.6 ms (E). All 99 kinds of emulated start pass; one of them failed once on the emulated screen's timing and passed when repeated. No unit has run it.

The smaller page table changes a constant that `START`'s second core uses too, so it has to come before the lock. The order of functions alone reads no sector less and touches 115 instead of 120 cache lines.

## A unit we don't own

What in the locked parts depends on the hardware, and how it ends there. From source and the emulator; no such unit has run it.

| Differs | First stage | BL31 | Locked part and U-Boot | Together |
| --- | --- | --- | --- | --- |
| **1 GB or 512 MB** | Finds the size at every start | Doesn't ask | Everything lies in the first 256 MB. Doesn't ask | **Works, about 90 ms slower** (E): today's `START` knows 2 GB only and leaves the start to U-Boot. An update can teach it, so no reason to wait with the lock |
| **4 GB** | Finds it | Doesn't ask | Doesn't ask | Works. Nobody sells one |
| **LPDDR3** | Reads the strap pin, then sets 1.2 V and its own settings. **The one locked thing that has never run** | Doesn't ask | Doesn't ask | **Should work. If the settings don't suit, dark,** and only a new loader helps. This is what the newer unit is for |
| **Another memory type**, or chips that need other settings | Set-up fails: three restarts, then it stops | - | - | **Dark.** A new loader. None is known in this model |
| **Another power chip** | Writes the AXP717's registers without asking which chip it is. No answer: three restarts, then it stops | Finds the chip through the tree | - | **Dark** if it doesn't answer. One that answers and has other registers could get wrong voltages, so such a unit must not be tried. None is known in this model |
| **The revised screen** | Doesn't touch it | - | Doesn't touch it. Only the green light shows a stop | **The loader works.** The picture is a matter of the build: `START` wakes only the screen it knows, Linux takes the tree the card names ([UNIT_SETUP](UNIT_SETUP.md), off) |

So the newer unit decides one locked thing, LPDDR3. Screen and speed can follow with updates.
