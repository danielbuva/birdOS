# What Linux has to do before the menu

Study, 2026-12-23. The [list](#ranked-list) says what is on, written or only an idea since. It takes the time from
the jump into Linux to the usable menu and asks of each piece of work: does the
first usable picture need it, can its result be made at build time or taken
over from the loader, can it move, can it go? It leaves out what
[BOOT_STAGES](BOOT_STAGES.md), [APPS_READY_PATH](APPS_READY_PATH.md), the
[audit](BOOT_AUDIT.md) or the kernel recipes already do or have rejected. RAM
training and the panel's waits stay as they are.

**M** is measured on a handheld, **G** is counted in the emulator, **E** is an
estimate. Emulated milliseconds count instructions of all cores, not time on
A: use them to compare two variants, not as a forecast.

## Ranked list

| # | Change | Gain on A | Risk | Owner | What proves it |
|---|---|---:|---|---|---|
| 1 | Don't search for the display clock | **10 ms** in every ordinary start (M: the difference exists; G: its cause) | Low | Dot, tried by the boot thread | Same PLL-DE and `de` rate and same picture after an ordinary restart. A start from memory cannot show the gain |
| 2 | Write the page records once, in order, on one core. Still wait for all of them. **On for the build after 18** (`page_records=1`) | **12 ms**, measured on A | Low | A53 optimizer thread | [Below](#row-2-write-them-once). From memory on A, 2026-12-24, 6 starts each, alternating, build 17's userland: menu 118.5 against 130.5 ms, picture 104 against 115, storage 410.5 against 424.5, applications 605 against 620, `/init` 112.7 against 124.6. Same memory total. One of the six was slow to storage (444) and applications (650), as the control sometimes is. Every record compared byte for byte in the emulator |
| 3 | `fw_devlink=off`. **On for the build after 18** (`links_off=1`) | **4 ms**, measured on A | Medium | Boot thread | From memory on A, 2026-12-24, 5 starts each, alternating, build 15's userland: menu 124 (123 to 125) against 128 (127 to 131), picture 109 against 113, storage 425 against 429. Same device numbers, names and regulator users. New: `Couldn't request ID GPIO` from the USB driver at 59 ms. Harmless: the pin controller isn't there yet, the driver gives up, prints even that as an error (`phy-sun4i-usb.c`), and is tried again once it is. That line alone costs 6 ms on the serial port ([row 14](#a-line-on-the-serial-port)), so without it this row gives about 10 ms (E). Owed: sleep order, HDMI, cable pulled and put back, build 17's userland |
| 4 | Device tree without the parts this board switches off. Written, off, on no handheld | about 2 ms (E), 1.8 million instructions beside rows 6 to 8 (G) | Low to medium | Boot thread, as a step of the build | Same device numbers, overlays and the rescue still work. Checked again on 2026-12-24 with rows 6 to 9 on: both panels keep their numbers and messages |
| 5 | No files in `/sys/kernel/irq`, which nobody reads. **On for the build after 18** (`interrupt_files_off=1`) | about 5 ms (E, 5.1 of 124 million instructions) | Low | A53 optimizer thread | Dot's branch `dot/pinctrl-irq-review` (interrupts for pins only when a pin asks) is correct and saves the same 5.0 million, both together 6.1. It touches pin code, so it isn't merged |
| 6 | The power chip starts first. **On for the build after 20** (`power_chip_first=1`) | 4 ms, with `packet_numbers` (M) | Medium: driver order | Boot thread, on A | [Below](#four-cuts-that-wait-for-a). Filling the wait with other work stays **dropped**: Dot's branch `dot/pmic-overlap-review` moves under 0.1 ms, and all steps nearby add up to 1 ms |
| 7 | Device-tree files in `/sys` on another core, all there before `/init`. **Written, off**, one start in eight was late (`tree_files_late=1`) | 3 ms (M) | Low | Boot thread, on A | [Below](#four-cuts-that-wait-for-a) |
| 8 | Less memory set-up before the clock. **On for the build after 20** (`early_records=1`) | 4 ms (M) | Low to medium | As above | [Below](#four-cuts-that-wait-for-a) |
| 9 | Go on while the page records are written. **On for the build after 20** (`records_beside=1`) | 6 to 7 ms (M) | **High**: memory | As above | [Below](#four-cuts-that-wait-for-a). [Its thread gives way](#the-thread-that-should-give-way) (`records_give_way`, off): no gain on A |
| 10 | Names compared, formatted and numbered in fewer steps. **On for build 23** (`start_names=1`) | 5 ms (E) | Low | A53 optimizer's reading, then A | [Below](#names) |
| 11 | A driver and a device told apart by one test. **On for build 23** (`driver_bits=1`) | 2.7 ms (E) | Low | As above | [Below](#names) |
| 12 | Four in ten names in `/sys` after the menu. **On for build 25** (`files_later=1`), takes the place of row 7 | 2.7 ms (E) | Low to medium | Supervisor's reading, a complete start, then A | [Below](#files-after-the-menu) |
| 13 | Files in `/dev` beside the start. **On for build 23** (`nodes_beside=1`) | 1.3 ms (E) | Low | As above | [Below](#files-in-dev) |
| 14 | No error line for a driver that is only early. **On for build 23** (`quiet_retry=1`) | 6 ms (E, from a gap measured in 42 starts) | Low | As above | [Below](#a-line-on-the-serial-port) |
| 15 | Drivers that missed the pin controller tried again at once, on another core. **On for build 25** (`retry_early=1`) | 8 ms (E) | Medium: driver order | As above | [Below](#drivers-that-are-tried-twice) |
| 16 | The graphics chip starts beside the others. **On for build 25** (`graphics_beside=1`) | 4 ms (E) | Low | As above | [Below](#drivers-that-are-tried-twice) |
| 17 | Four longer reads of the power chip in place of 24 short ones. **On for build 25** (`power_chip_blocks=1`) | about 2 ms (E) | Low: it only reads | As above | [Below](#fewer-questions-to-the-power-chip) |
| 18 | No thread stands in the start's way: the card's reader, the notices to each core and a serial port. **Written, off** (`files_ahead`, `notices_first`, `serial_beside`, `inputs_beside`, `screen_memory_beside`, `network_beside`, `loop_beside`, `pool_at_start`, `free_range`, `probe_later`, `idle_looks`) | 8 to 16 ms (E) | Low to medium | Supervisor's reading, then A | [Below](#threads-that-stood-in-the-way) |
| 19 | The tree's folders after the menu too. **Written, off** (`tree_later=1`) | 1 ms (E), 4 to 7 more at applications | Low | As above | [Below](#files-after-the-menu) |

Rows 3, 4 and 7 overlap a little and row 2 shares memory bandwidth with the
rest, so the sum is not exact: about 35 ms without row 2 and 45 to 50 with it
(E). Row 1 first: it is certain to exist, the smallest change and the lowest
risk.

**The starting point is 10 ms later than we thought.** The 129 ms from
Linux's clock to the menu comes from starts from memory. Those never pay
row 1, because the Linux before them left the clock set. An ordinary start
reaches the menu at about 139 ms. With the kernel split the sum from reset is
therefore about 335 ms (170 to the jump, 27, 139), and all rows together would
give 285 to 300 ms (E). The panel sets its own floor at about 223 ms
(original) or 274 ms (revised), see
[MENU_BEFORE_LINUX](MENU_BEFORE_LINUX.md).

## Where the time goes

Before Linux's clock starts: **18.2 ms on A** with main's kernel before `start_code`, **16.4 with it** (M, 2026-12-24, from memory, two
starts each, within 0.2 ms). C's 27 ms came from an older kernel. In ms, and what the emulator counts for the same piece (G, millions of instructions):

| Piece | Before | With `start_code` | Instructions |
|---|---:|---:|---:|
| First instruction to C code: page tables with the memory unit off, map the kernel | 2.4 | 2.3 | 0.5 |
| Find and check the device tree, jump labels | 1.2 | 1.0 | 1.7 |
| Memory blocks, paging | 0.7 | 0.7 | 0.9 |
| Unpack the device tree | 3.1 | 2.6 | 3.8 |
| Zones, records of the first 128 MB, memory for each core | 2.0 | 2.0 | 2.5 |
| Bounce buffer, records of reserved memory, free blocks, slab | **6.2** | **6.2** | 2.5 |
| Scheduler, RCU, interrupts | 1.7 | 1.1 | 0.5 |
| Clock | 0.9 | 0.4 | 0.3 |

Two pieces take far more time than their instructions explain, so there the memory is the wait: the sixth and the first. `tree_sum` and the last
form of `tree_names` were not in that kernel. `early_marks=1` in `kernel.sh` now has 24 points instead of 13 (`dmesg | grep bird_marks`), with
the sixth piece cut into five. That form has run in the emulator only.

After it, on A with build 15's kernel (M, medians of 20 starts, ranges about
±1 ms; the driver names between two messages come from the emulator):

| At, ms | Work | ms | Verdict |
|---|---|---:|---|
| 0 to 4.6 | Console, RCU, the other three cores | 4.6 | Needed |
| 4.6 to 23.6 | Wait for the page records of all 2 GB | 19.0 | Row 2 |
| 24.9 to 31.7 | Every device-tree node and property as a file | 6.8 | Rows 4 and 7 |
| 31.7 to 35.0 | Core subsystems | 3.3 | Needed |
| 35.0 to 51.4 | Devices from the tree, half of it the search for links between them | 16.5 | Rows 3 and 4 |
| 51.4 to 57.6 | IOMMU, USB core, clock, sound core, power chip found | 6 | Needed or known |
| 57.6 to 60.2 | Network core | 2.6 | Known (audit 14), stays |
| 60.2 to 65.5 | Boot core stands still for the regulators | 5 | Row 6 |
| 66.4 to 69.0 | squashfs, fuse, crypto | 2.7 | Fills row 6's wait |
| 69.0 to 75.7 | Pin controller | 6.6 | Row 5 |
| 75.7 to 83 | LED, serial ports | 7 | Known: moving serial lost `ttyS0` |
| 83 to 88.4 | GPU | 5.4 | Known (audit 15) |
| 88.4 to 97.7 | loop, SPI, watchdog, card controller | 9 | Known |
| 97.7 to 102.4 | Sound codec | 4 | Known |
| 102.4 to 105.5 | conntrack, IPv6, packet, certificates | 3 | Fills row 6's wait |
| 105.5 to 115.8 | Panel, display, `fb0` | 10, **20 in an ordinary start** | Row 1 |
| 115.8 to 120.5 | USB, second card slot | 4.7 | Known (audit 15) |
| 120.5 to 123.6 | Volume, lid, gamepad, `/init` | 3 | Needed |
| to 128 to 130 | bird-init and the launcher's first picture | 5 | Needed |

## Slow code

The rows above and below remove work. This is about work that stays and was done in a slow way.
**Written on 2026-12-24, on for the build after 18 (`start_code` in [kernel.sh](../tools/system/kernel.sh), or one switch each), in no build yet.
Measured on A from memory, 6 starts against 9 (M, medians): picture 95 instead of 115 ms, menu 110 instead of 130, storage 412 instead of 425,
applications 610 instead of 620.** That kernel didn't have `tree_sum` and the last form of `tree_names`, which get their first starts with the build.
Counted with main's kernel on the emulated board (G), all four cores, millions of instructions from the first one to the start of `/init`.
Unpacking the archive and waiting are in the total, so it is not a share of the time.

| Switch | What was slow | Before the clock starts | After it |
|---|---|---:|---:|
| none | | 16.1 | 135.3 |
| `page_records` | Every page record is written, then walked over twice more to mark it as free. Now written once, as free | | -14.1 |
| `driver_match` | For each entry of each driver's table, Linux looks for the node's `compatible` again and compares letter by letter without regard to case | -1.8 | -10.5 |
| `quiet_events` | The text of about 1,100 events is put together while no program can listen | | -9.9 |
| `sysfs_activate` | For each of 14,000 new files the lock is let go, taken again and an empty tree walked | | -3.3 |
| `tree_names` | For each piece of the packed device tree, and each letter of a name, four numbers of its header are read again | -2.6 | |
| `tree_sum` | A CRC over the tree, twice, before the CPU's instructions for it are switched on. xxh64 does the same job | -0.7 | -0.7 |
| all | | **11.0** | **99.3** |

**Page records: about 12 of the 19 ms** (E, from [the measured loop](#row-2-write-them-once)). The form matters: four pairs of stores in rising
order and no read in between. On A clearing the line first takes 70 ms and `stnp` 8 with one core and 13 with four (M). GCC reordered the
stores of the same loop in C, so the patch writes them in assembly, and Linux no longer wakes helpers for it.

**The other pieces: about 8 ms on A** (M, the 20 of all less the 12 of the page records, two different series). 1.8 of the 20 come before Linux's clock starts (M). Before the starts I expected 10 for four of them (E): together 27 million instructions fewer, and `fw_devlink=off` gave 4 ms for its 10 million (M).

**Then nothing sticks out any more.** After these six no single function on the way to the menu costs more than about 5% (G). What is
left in quantity is files in `/sys`: 12,911 names, about 1,100 instructions each. 2,729 are `/sys/kernel/irq`, 2,148 the
device tree (row 7), 1,789 the `power` folders of devices. Two more switches, off:

| Switch | What it does | Millions of instructions |
|---|---|---:|
| `interrupt_files_off` | No `/sys/kernel/irq`: eight files for each of 340 interrupts, most of them unused pins. Nothing here reads them, `/proc/interrupts` stays. This is most of row 5 without touching how pins work | about -5.5 on the start's own core |
| `packet_numbers` | The network start fills a 128 KB table with random numbers. Another core does it, done before `/init`, same size and same randomness | -2.7 on the start's own core, moved, not saved. Counts only once row 6 has removed the wait behind it |

Compared with Dot's two branches (G, one core, no panel, millions of instructions in the pin controller's step and from `kernel_init` to `/init`):

| | Pin controller | Whole stretch |
|---|---:|---:|
| main | 7.0 | 124.1 |
| `interrupt_files_off` | 3.3 | 119.0 |
| Pin interrupts made when asked for (`dot/pinctrl-irq-review`) | 1.7 | 119.1 |
| both | 1.6 | 118.0 |

SquashFS and FUSE before the wait for the power chip (`dot/pmic-overlap-review`) moves 0.08 million, less than 0.1 ms. To count a step again:
`maxcpus=1 initcall_debug console=ttyS0` with QEMU's `-icount shift=0,sleep=off`. Then "after N usecs" means thousands of instructions, apart from
jumps of 3333 when another task gets a turn.

**Same results.** [check-start-code.py](../tools/cloud/check-start-code.py) compares an old and a new kernel on the emulated board: what Linux manages in
memory with five ways to reserve parts of it, all 12,911 names in `/sys` with modes and targets, and the text of 605 events for a program that
listens only after the start and asks for them, as `bird-dev` and udev do. With `page-records-check.patch` the kernel also makes every record the old way beside
the new one: 2,256 blocks of 1,024, no difference, and one wrong record put in on purpose is found. `check-boot-order.py --all-devices` passes.

- **The packed tree:** [check-tree-tags.sh](../tools/cloud/check-tree-tags.sh) asks the old and the new code 90 million times, on our tree and on damaged ones. Same answers.
- **Another loader:** only free blocks of 4 MB that nothing touches take the short way. What a loader reserves, down to one page, goes the old way.
  Linux still waits for all records, so row 2's risk is not in here.
- **An event before anyone listens** is lost with the old kernel too. The count in `/sys/kernel/uevent_seqnum` still rises.
- **Parsing the links between devices** clears a buffer about 35,000 times for nothing. Not written up, because row 3 would remove all of it.

**Only work to remove, no slow code:** the files of the device tree, the devices' files in `/sys` (12,900 names, roughly 15 of the 100 million), pin
interrupts (rows 5 and 7). **Not touched:** until the random numbers are ready each request for one makes a new key, about 4 million instructions. A seed from
the loader would end that, but it is a question of trust, not of speed.

## Four cuts that wait for A

Written on 2026-12-24, in no build. Since A tried them [all but `tree_files_late` are on](#four-cuts-that-wait-for-a) for the build after 20. One switch each in [kernel.sh](../tools/system/kernel.sh). All of it is work after
the jump, so it still counts after the [kernel split](KERNEL_SPLIT.md). Instructions are counted on one emulated core (G), gains on A are estimates (E).

| Switch | Before | Now | Counted |
|---|---|---|---:|
| `tree_files_late` | About 1,900 files of the device tree are made one by one before any driver, in case something looks for one or adds a property | The folders come first, because devices link to them. Another core makes the files beside the later initcalls. `/init` waits for the last one, so no program sees a difference | 4.3 of that step's 5.6 million leave the boot core |
| `power_chip_first` | The power chip is found in tree order, on a slow bus, and the boot core waits for its regulators before the pin controller | Its bus and what the bus needs come before the other devices. The chip answers on another core while those are made. The wait stays as a guard | The wait falls from 2.7 to 0 ms, with the emulated bus |
| `early_records` | 128 MB of page records are made one by one, those of reserved memory too, and the bounce buffer is cleared twice | 64 MB, the rest by the quicker walk. Records of reserved memory above that are copies of the first in each block. Cleared once | 9.7 to 7.7 million before the clock |
| `records_beside` | The boot core waits for the records of all memory before the first device | It goes on and waits at the first subsys initcall | Nothing saved, 6 million run beside |

**On A (M, 2026-12-25),** from memory, eight starts each in turn with build 18's programs, medians and ranges in ms:

| | Without | `tree_files_late` | `power_chip_first` with `packet_numbers` | `early_records` |
|---|---:|---:|---:|---:|
| Jump to the menu, chip's counter | 383.6 (382.5–385.3) | 380.9 (379.4–393) | **379.6** (377.8–383.4) | **379.3** (378–380.7) |
| Menu, Linux's clock | 92.5 (92–94) | 90.5 (89–103) | 87.5 (86–91) | 92 (91–94) |
| Loader's hand-over to Linux's first moment | 20.0 | 19.3 | 20.6 | 15.9 |
| Storage | 274 | 275.5 | 271 | 277 |
| Applications | 430 | 430 | 430 | 440 |

`power_chip_first`, `packet_numbers` and `early_records` are **on for the build after 20**: about 4 ms each way, devices, numbers, regulators, Wi-Fi, sound and buttons as before,
nothing new in the log. `tree_files_late` stays **off**: in one of its
eight starts the mixer found no reset line, the display's parts were bound a second time and the menu came 10 ms late.

The gains don't add up: together 10 to 15 ms (E). The walk fills the memory's bandwidth alone, so what runs beside it gets slower.
With the wait for the chip gone, `packet_numbers` pays as well, about 2 ms (E).

**Checked in the emulator:** same numbers for all devices at three bus speeds, same `/sys` and events, same memory in five layouts, every page record
compared with the old way (up to 51,000 copies for reserved memory), same zone limits. 42 starts in a row without a warning. Three starts
without clearing RAM in between, using and checking 1.7 GB each time. The complete early start with a whole release, and stopping for the right reason with
each of ten damaged ones. `late_archive` and `packet_numbers` on beside them. `fs.file-max` and `vm.user_reserve_kbytes` differ by about 1%, because
they come from the free memory of that moment.

**Why `records_beside` is the risky one.** Three things could go wrong, and each has an answer in the patch:

- **Memory runs out during the walk,** when no zone can grow. At least 32 MB have to be free before it starts. The initcalls up to the wait take under 2 MB.
  Passed with the walk slowed to 0.9 s, 28 MB taken in the middle of it and most of the first 64 MB reserved.
- **A freed block looks at a neighbor whose record isn't written yet,** and finds what the last start left in RAM. Only the DMA pool is freed that early,
  so it now begins and ends at whole 4 MB blocks.
- **Something reads a zone's size too early.** Only the watermarks do, and they are set again after the wait.

A second reader found no fault. In the emulator every record not written yet was filled with a false free block, the walk was slowed to between 0.7 and 1.5 s,
and four cores took, filled, checked and gave back memory beside it (up to 126,000 requests, none failed). Afterward every free page was in exactly one list, the sum
was right and all 8,668 records of reserved memory were as Linux makes them. The same test stops at once when the walk is made to free a block before
the next one is written. The boot core has about 20 million instructions to do before the wait, the walk under 4 million, so the walk should be done by then on A (E).

**What only A can show:** the gains, and for `power_chip_first` the real bus, sleep and wake. The bus now sleeps after the devices that use it, which is the safer order,
but no one has tried it. Try each alone from memory with `early_marks=1` in two starts, `records_beside` last.

**`records_beside` on A (M, 2026-12-25),** on top of `early_records`, eight starts each in turn with a control: jump to the menu 383.3 (381.8–385.2) to **373.2 ms** (370.8–375.6),
menu by Linux's clock 92 to 88, applications 430 both. No new line in the log, the same devices and free memory. It is **on for the build after 20** since
twenty clean starts with everything together, each followed by filling 1.6 GB of memory and checking it three times, 0 wrong.

**Everything together on A,** eight each in turn: this kernel's switches as they were on December 24, then with `power_chip_first`, `packet_numbers`, `early_records` and the two exFAT
patches, then with `records_beside` too. Jump to the menu 384 → 377.9 → **370.6 ms**. Menu by Linux's clock 92.5 → 91 → **84.5** (twenty starts: 85.5, 82–91). Storage 278.5 → 275 → 270.5. The same kernel in
[two halves](../kernel/bird-boot/README.md#two-halves-on-two-cores) on both cores: **334.8 ms** (331–337.7, ten starts), storage 270, applications 440, memory test 0 wrong. The halves need the loader file that is written nowhere yet.
Three standbys and wake-ups with the power chip's bus in its new order passed, started by the button's event over USB. The button and the lid themselves are owed by hand.

### The thread that should give way

`records_beside` writes for 14 ms on one of cores 1 to 3, as a thread like any other. Early Linux often needs something from every core in turn, and waits
for the answer. The core that writes answers only when the scheduler takes it away for a turn, about 4 ms later. In 11 of 15 starts of handheld C (M, build 33 and trial
kernels, 2026-12-28) the first core stood still that long in the notice of the clock's event stream to each core (`cpuhp_setup_state`): its next line in the log
came within 0.1 ms of the walk's end or of a turn's end. The split kernel's two unpacking threads are as patient as a thread can be, so one of them stood behind the walk as well.

`records_give_way=1` (`records-give-way.patch`) gives the walk the same lowest rank. Whoever is woken on its core gets it at once. Nothing else changes: the same memory
is free before it starts, no zone grows during it, and the first subsys initcall still waits for its end. That wait is the limit of the gain. Today the first core gets there 5 to 7 ms
after the walk has ended (M), so up to about 5 ms could go (E).

**On A it brought nothing** (2026-12-28, from memory, card at 1.8 V, ten starts each by turns): menu 100.9 ms with it and 99.0 without, services 185.2 and
185.9. The wait for the notices fell from 8.3 to 1.6 and 3.6 ms in the recorded starts, but the reader and the tree's folders took the time
([below](#threads-that-stood-in-the-way)). It stays off. `notices_first` ends the same wait and leaves the walk its core, so that it is over before the first subsys initcall asks.

### Threads that stood in the way

A recording of who ran on which core, and who waited for whom (`/proc/bird-look`, a test kernel with
[look.patch](../tools/kernel-split/look.patch), read with [waits.py](../tools/kernel-split/waits.py)), four starts of handheld A on 2026-12-28. The first core works
for 42 to 45 of the 57 to 59 ms between Linux's clock and the menu program. What it waited for without need (M):

| Who | What happened | Now, off |
| --- | --- | --- |
| The thread that reads the card (split kernel) | It had a real-time rank. Such a thread wakes on the core where it last ran, whoever is there. Three times it took 0.6 to 1.1 ms from the start itself, with other cores idle | `files_ahead`: an ordinary thread of the highest rank. It goes to an idle core, and comes first where there is none |
| The threads that tell each core of a new state (`cpuhp`) | The start waits for one core after another, about a dozen times. Each needs microseconds, but stood behind a driver for up to 1.4 ms | `notices_first`: a real-time rank |
| The serial driver, 1.9 ms | Bluetooth's port and the console's were set up in line | `serial_beside`: on other cores. The ports' numbers were fixed already. The number on the serial bus is with this change: a port with nothing behind it takes none |
| Sound 2.9 ms, the volume keys and the lid 0.85, the gamepad 1.2 | Programs know the inputs by number, and Linux numbers them as they come. So they came in line, sound first | `inputs_beside`: on other cores. Each of the five inputs keeps its number whoever is first, and everything that is plugged in later begins at 5, as now |
| 32 MB for the screen and for devices, 1.3 ms | 8,192 page records on the first core, for pages that nobody takes yet | `screen_memory_beside`: on another core. Who takes a page from there first waits for it |
| The network's own start, 3.8 to 4.4 ms | IPv4, IPv6, filters and sockets: the last 31 functions of the levels `fs` and `device`. None touches a device | `network_beside`: on another core in the same order. The level `late` begins only when they are done. What the command line says to them is read first, as before |
| Eight loop devices, 0.7 ms | Made in line, and nobody opens one before `/init` | `loop_beside`: on another core. Names and numbers are fixed |
| 128 KB of spare memory for drivers, 0.75 ms | Cut out of the screen's 32 MB, for which each core gives back the pages it keeps | `pool_at_start`: from ordinary pages. If it has to grow later, that goes as before |
| Any piece of the screen's 32 MB, the same 128 KB among them | Every core is asked for the pages it keeps, and the start waits for each, though the piece is free | `free_range`: a free piece is taken at once. One in use is moved as before. With it `pool_at_start` has nothing left to save |
| USB, the crypto unit and the temperature sensor | They were the last three, and `/init` begins when all are done. The menu needs none of them | `probe_later`: they are probed as `/init` begins, on another core, and `bird-init` waits for them where it waits for the [files that come later](#files-after-the-menu) |
| Whoever is ready while another core has nothing to do, 1 to 3.5 ms, in two of eight starts 10 | An idle core sleeps. It learns of a task that waits behind another one only at the next tick, up to 3.3 ms later, or doesn't search at all because earlier searches brought little | `idle_looks`: for Linux's first 0.3 s an idle core stays awake, looks every 20 µs and takes such a task at once |

`probe_later` takes away: random numbers from the crypto unit come some ms after `/init` has begun (Linux's own were there before). The numbers of the `hwmon` folders change,
and nothing of ours goes by them. Any other device is probed as before.

`idle_looks` takes nothing away. The cores that would sleep in those 0.3 s run instead. After that one variable is tested at each search and each idle turn, and nothing else is left.
In the emulator, where Linux's clock runs so slowly that a test kernel got 6 s instead of 0.3, the time lost this way on the path to the menu fell from 37 and 103 ms to 4, 0.3 and 2.

`files_ahead` also has an idle core unpack the files of the [second archive](KERNEL_SPLIT.md#the-archive-in-two) long before `/init` asks for them. `/init` did that itself, right after it
had started the menu, and worked for 10 ms there in all (M). About 5 of them go (E), at applications and not at the menu. If `/init` asks before that core is done, the
thread gets an ordinary rank at once.

**It has run in the emulator only.** With all of them `/sys` has the same names, links and numbers, 692 values of the network are the same, and connections by IPv4 and IPv6
work. `inputs_beside` is refused together with TV mode, where a second sound card could take number 0.

## What a start does with names

Written on 2026-12-26, on no unit yet. On for build 23, `files_later` for build 25. Priced with the [model of the core](../tools/a53/README.md#linuxs-start-in-the-model),
which runs the whole of Linux's start on one core and adds up what every instruction costs. Medians of three, milliseconds are estimates (E):

| Kernel | Linux's start | Million instructions |
| --- | ---: | ---: |
| With the [smaller code](KERNEL_SPECIALIZATION.md#bytes-before-the-menu) and `nodes_beside` | 75.3 | 67.6 |
| and `start_names` | 69.9 | 60.8 |
| and `driver_bits` | 67.1 | 57.9 |
| and `files_later` | 64.5 | 53.6 |

### Names

[`start_names`](../tools/system/start-names.patch), the same answers in fewer steps:

- **Comparing.** Linux calls `strcmp()` 169,000 times before `/init`, 150,000 times for two names that differ in the first letter. Looking at the
  first two letters first leaves about 40,000 calls.
- **Drivers and devices.** A new driver was compared with every device of its bus, also with those that have their driver already.
- **Formatting.** The name of a file or device was formatted twice, first for its length. A short one now goes into a buffer once.
- **Numbering.** Every name in `/sys` took a number from a tree that finds a name by its number. Nothing asks for that in `/sys`, so a count is enough.
- **Locking.** A new name took its parent's lock twice.

[`driver_bits`](../tools/system/driver-bits.patch): a driver and a device match by a shared word, their compatible string. Each pair of the 7,300 at a start used
to look the device's words up under a lock and walk the driver's list. Now each driver and each device gets one of 63 bits for each of its words, once. A pair
without a common bit can't match. A pair with one is compared the old way, so a wrong answer isn't possible, only a wasted look.

### Files after the menu

`/sys` has about 8,900 names when `/init` starts. 3,500 of them are the `power` folder of each device and the files of the device tree, and nothing before the menu
reads them. [`files_later`](../tools/system/files-later.patch) makes them 100 ms after `/init` has started, when the menu is usable and the card not yet mounted.

- **Who must not miss them:** everything from bird-init on. bird-init reads `/sys/kernel/files_later` before it starts anything, and that read ends when all files are
  there. The folders of the tree exist from the start, because devices link to them.
- **What the menu program reads:** the loader's mark in `/chosen`. That folder and the tree's root have their files from the start.
- **Who adds a file** to a device's `power` folder, as USB does, gets the folder at once. A device that goes before its folder was made is only struck from the list.

`tree_files_late` (row 7) moved half of these files to another core, but waited for them before `/init`, and one start in eight came late. The recipe refuses both at once.

- **What the wait costs:** nothing as long as a start was slow. bird-init asked about 250 ms after `/init` then. If somebody asks before the 100 ms are over, the files are
  made at once and he waits for them. With the split kernel and the card at 1.8 V that is every start: 4 to 7 ms in each of 18 on A and C (M, 2026-12-28). bird-init's log has
  a mark after it, `boot-mark files-later-done`.
- **[`tree_later`](../tools/system/tree-later.patch) (off):** all of it begins 20 ms after `/init` has started, when the menu is usable and two of four cores have nothing to do (M). The tree's
  268 folders come then too, except its root and `/chosen`, which the menu program reads. The 115 devices that link to a folder are written down and get their
  link right behind the folders. One that goes before is struck from the list, whether it belongs to a class or only to a bus. After that `/sys` has the same 8,941 names and the same links as without it (emulator, two starts each).
- **The one gap known:** a driver that offers a latency tolerance (`dev_pm_qos_expose_latency_tolerance`) in the very moment its `power` folder is made could be told
  "exists already". No driver for a part of the RG34XX-SP does that.

### Files in /dev

[`nodes_beside`](../tools/system/nodes-beside.patch): one kernel thread makes every file in `/dev`, and each driver waited for it, 63 times before `/init`. Now a driver
hands the name over and goes on. Three waits are left: the console, the last one before `/init`, and one of a driver that looks at its file.

**Checked in the emulator:** the four switches keep every device number at three bus speeds, and `/sys` (8,948 names with modes and links), the events and the memory
in five layouts are the same as without them. Of 4,896 pairs that `driver_bits` turned away none would have matched. With `files_later`, taking drivers off
their devices and putting them back while the folders waited left the same `/sys` and no warning. Complete starts to applications ready give the same names, numbers and voltages, and 60 starts with random delays end with the same devices. **Owed:** A.

## Before Linux's clock

Written on 2026-12-28, on for build 34. B has started with them in a build with the split kernel, their own share not timed. From its first instruction to its clock Linux ran 7.23 million instructions, now 4.24, counted in the
emulator with the split kernel. 2.1 ms by the model of the core (E). Three switches in kernel.sh:

| Switch | Before | Now |
| --- | --- | --- |
| `tree_once` | libfdt looked for each tag of the device tree from an offset, three or four times for a property, in two passes | one walk from tag to tag, with the same checks once: 1.6 million fewer |
| `less_early` | 855 places that static keys change were sorted at each start | sorted when Linux is linked, 0.5 million fewer |
| `less_early` | the records of the first 64 MB of memory were made one by one | the first of each 2 MB is copied: 0.8 million fewer |
| `less_early` | the bounce buffer's 2 MB were cleared | not cleared, because a mapping fills all that its device may see |
| `log_tables` | the log's empty tables, 459 KB, were unpacked with Linux | made by Linux itself (KERNEL is no smaller) |

**Same results.** [check-tree-walk.py](../tools/cloud/check-tree-walk.py) unpacks our trees with the old and the new code, as they are, with parts
taken out, and damaged: the same nodes to the last pointer, and what was refused is refused. [check-start-code.py](../tools/cloud/check-start-code.py)
finds the same memory in five layouts, the same 9,081 names in `/sys` and 502 events, and every copied record as the old code makes it.

**What a node lacks.** `absent_names`, on too, needs `tree_once`. Drivers ask the tree 14,300 questions before `/init`, half of them for a property
that isn't there. A node keeps 32 bits, one set for each name by its first three letters, so seven of eight such questions end at once. About 1 ms (E).
A node that gets or loses a property later is searched as before.

With a [split kernel](KERNEL_SPLIT.md), `dt_walk_next` has to stand in `before-mount.txt`: Linux needs it long before the late code arrives.

## The rows

**1. The display clock.** From the panel's message to the first display part
Linux takes 14.2 to 15.9 ms in ordinary starts of A and 4.0 to 5.3 ms in starts
from memory. No value lies in between, with the same kernel on the same day
(M, 286 logs, some copied twice). The mixer asks for 600 MHz. The clock core tries 16 dividers,
and for each of them `ccu_nkmp_determine_rate` walks every factor of PLL-DE:
785 searches, 11.6 million instructions, for an answer that is always N=25.
Writing that one factor into the PLL's register before the start takes the
same stretch in the emulator from 18.6 to 4.2 ms and `/init` from 176.0 to
162.6 (G). The sound start has the same kind of search on another clock
(audit 3); its patch doesn't touch this one.

**Written, in another way:** [h700-pll-search.patch](../tools/system/h700-pll-search.patch) keeps the question and works
the answer out instead of trying 980 combinations each time. A host test runs the old and the new function on 162,324 rates
and gets the same factors each time. So nothing changes in what is written to the clock or in who waits for its lock, and no register is set early.
In the emulator the stretch falls from 19.9 to 7.1 ms and `/init` comes at 132.5 instead of 145.6 (G, n=2 each, original panel, power chip at normal speed).
The other possible form, for the record: a fixed setting in our kernel's H616 clock start-up, so that
no loader has to know it. Mind the lock: today the rate change waits until the
PLL is stable. With the rate already right, nobody waits, so the start-up must
switch the PLL on and wait for its lock bit itself. Stopping the general
divider search at the first exact match looks simpler but is not the same: a
later divider may fit the parent's current rate and leave it alone.

**2. Page records.** Already step 6 in BOOT_STAGES. New is the evidence that
the menu doesn't need the memory: with `mem=128M` the emulator reaches
`/init` and the menu with 74 MB free, 31 ms sooner in emulated time (G). On A
the other cores would still be writing records beside the boot core, so 10 to
15 of the 19 ms is the honest range. Memory cannot grow on demand once the
workers have started, so a fixed first part must be complete before the boot
core goes on, and the totals and zone sums come after the last part.

**3. Links between devices.** Linux reads every reference in the device tree,
links supplier and consumer, and searches the links for cycles. The order of
our drivers is already fixed by `boot-order.patch` and deferred retries. With
`fw_devlink=off`, populating the tree falls from 19.3 to 9.5 million
instructions and `/init` comes 14 ms sooner (G). Input 0 to 4, both serial
ports, the display minors, `fb0` and the sound card keep their numbers. One new
line appears, `sun4i-usb-phy: Couldn't request ID GPIO`; USB then registers as
before. What the links also give is the order of suspend and resume and the
moment when a supplier may switch off unused parts. Both need a look before
this leaves a trial.

**4. The device tree.** 48 of 266 nodes are `disabled` and 186 of 1,607
properties are `__symbols__`, which only overlays use. Without them the file
is 30,448 instead of 49,524 bytes, `/init` comes 5.6 ms sooner and the part
before the clock runs 2.3 million fewer instructions (G). All device numbers
stay. The audit's rule still holds: remove no node without its reason, so this
list has to be made from the final tree of each panel, after the overlays, and
the rescue's and bird-boot's edits must not look for a removed node.
**Written on 2026-12-24, off** (`SMALL_TREE` in `card.py`): [small_tree.py](../tools/system/small_tree.py) runs on the finished tree and removes 24
disabled parts that nothing refers to, 33 instead of 49 KB. Both panels and the HDMI-off tree give the same devices, numbers and messages, and all 26
cases of `check-bird-boot.py` pass, the way back to U-Boot among them. On main's newer kernel it brings `/init` about 3 ms sooner, counted from the
kernel's first instruction (medians 147.4 and 149.4, means 146.5 and 149.1, n=5 each), not the 8 of the study.

**5. Pin interrupts.** The pin driver creates an interrupt for each of about
288 possible pins, with descriptor, counters and a folder in `/sys`. About 20
are used. This loop is 5 of the driver's 6.8 million instructions (G). An
interrupt made when a pin first asks for it does the same work 20 times and
saves some hundred KB (E). Linux's interrupt numbers change; our tools read
`/proc/interrupts` by name.

**6. The wait for the power chip.** The boot core waits about 5 ms on a
400 kHz bus so that no driver starts without its regulator. Other work in the
wait was tried and gives nothing. [The chip now starts first](#four-cuts-that-wait-for-a) instead.

**7. Files for the tree.** Nothing before the menu reads
`/sys/firmware/devicetree`. The folders have to exist early because devices
link to them. The property files don't. All our readers are programs, so they
come after `/init`.

**Trials together:** rows 1, 3 and 4 add up in the emulator: `/init` at 176.0
as it is, 151.0 with rows 1 and 3, 146.6 with all three (G).

### Row 2: write them once

Linux writes the 30 MB of page records three times: as in use, cleared, cleared again. The boot core waits 19.0 ms for that.
On A, 2026-12-24, [page-records](../tools/a53/page-records.c) wrote the same bytes, middle of 5, at 1416 MHz:

| | 1 core | 2 | 4 |
| --- | ---: | ---: | ---: |
| As Linux does it | 47.6 ms | 27.8 | 19.8 |
| Once, 16 bytes at a time, in order | **7.2** | 7.3 | 7.3 |

The single pass writes 4.3 GB/s, so memory is the limit and more cores don't help. At 1008 MHz it takes the same 7.2 ms.

## A line on the serial port

`quiet` hides messages, not errors, and an error also goes out on the serial port nobody listens to, at 115,200 baud: 87 microseconds for each character, while the
printing core stands still. Every start of A since `links_off` had 7.2 ms between its first and its second serial port (M, 42 logs), and 5.9 of them are one line of
68 characters: `sun4i-usb-phy … Couldn't request ID GPIO`. It isn't a fault. The pin controller comes later and Linux then tries USB again.

[`quiet_retry`](../tools/system/quiet-retry.patch) keeps "try again later" apart from a real failure (`dev_err_probe`), which is still printed. In the emulator the
serial port gets 68 characters before `/init` without it and none with it, and every device keeps its number and driver.
[check-boot-order.py](../tools/cloud/check-boot-order.py) now counts those characters, so a new line of this kind shows up as 87 microseconds each.

## Drivers that are tried twice

A driver whose supplier isn't there yet is put off. Linux tries it again when all drivers have had their first turn, and the boot core waits for that. On this
board nearly every one of them only misses the pin controller, which starts beside the others and is ready half way (46 of 87 ms on A). So the display, its panel,
USB, the light and the speed control all start at the very end, one after another, for 12 ms on A (M).

[`retry_early`](../tools/system/retry-early.patch):

- **Tried again as soon as the pins are there,** on another core, while the boot core goes on with the drivers that never waited.
- **Buttons and gamepad** start beside the last of them, if the pins and the sound chip are there. The sound chip has to be first, because its headphone detection takes an input number.
- **One wait for everything** stays where it was needed: in front of the steps that switch off clocks and supplies nobody uses, and in front of `/init`.
- **The power chip's voltage reader** registers right after the sticks' one, not at the end. The charger waits for it, and USB for the charger.
- **Until nothing more starts.** The wait at the end used to be two rounds. Now it goes on until a whole round has started nothing.

**Tested with random delays:** a test kernel holds back every driver by up to 40 ms and puts one in eight off once more, the same delays with and without the patch, and
compares the numbers and drivers of all devices. 54 of 60 delays gave the same devices. In the other six the console never came,
with and without the patch, because the test had told the made-up supply `reg-dummy` to come back later. Linux tries that one only once, and it waits for nothing by itself. At three bus speeds every number stays. In the emulator `/init` runs 92 of 965 emulated ms sooner, which rank two kernels and are no forecast for A.

`graphics_beside` starts the graphics chip's driver beside the others too, another 45 emulated ms. It passes the same tests (41 of 45 delays, the same
exception). Any kernel can try it with `driver_async_probe=` and the list in [kernel.sh](../tools/system/kernel.sh) plus `panfrost`.

**Three kinds of numbers change from start to start,** since build 20 and not because of these switches: `/sys/class/hwmon/hwmonN`, `regulator.N` and `wakeupN`. Nothing
of ours uses them. Find a sensor by its device, not by its number.

## Fewer questions to the power chip

The boot core waits about 5 ms for the power chip (row 6), and most of that is a 400 kHz bus. Counted on the emulated bus: 104 transfers in a start, 29 of them single
reads before the first voltage is set. A single read is 38 bits and four interrupts. Each further register in the same read is 9 bits.

[`power_chip_blocks`](../tools/system/power-chip-blocks.patch) reads the interrupt switches (0x40 to 0x44), the voltages of the big supplies (0x83 to 0x86), the
switches of the small ones (0x90, 0x91) and their voltages (0x93 to 0x9f) in one read each. They go into the register cache that Linux keeps anyway, before anybody
asks.

- **No new register:** each of these 24 is read by itself at every start today. 0x81, 0x82 and 0x92, which Linux never reads, lie between them, so the reads stop
  before them.
- **None changes by being read.** They are plain settings, not among the registers Linux treats as changing by themselves.
- **Not the battery gauge.** Its percentage is at 0xa4, its curve goes through 0xa1 and 0xa2. The last read ends at 0x9f, where a single read ends today.
- **The same writes** with the same values in the same order. The five interrupt states (0x48 to 0x4c) are still read one by one: Linux switches off the interrupts of one
  register, reads and clears its old states and goes on to the next. One read for all five would have to change that order. It would save another 0.3 ms.
- **Counted:** 4 transfers instead of 24, all on the path the boot core waits for. 1.5 ms less on the bus, and 20 waits for a transfer less.
- **If a long read fails,** Linux asks one by one as today. The values read count as the cache's starting values. That matters only when a driver writes its whole cache
  back, and none of this chip's drivers does.
- **Checked in the emulator:** a complete start gives the same 72 voltages, switches and charger values and the same device numbers, and every write to the chip has the
  same value. Drivers that start beside each other (`drivers_beside`, on since build 20) write in an order of their own at every start, with this switch or
  without: today's kernel gave five orders in six starts. Within each driver the order never changes.
- **Owed on A:** one look that a long read gives what single reads give (`i2ctransfer`, reading only), then starts as for the others.

### Acknowledged once

[`power_chip_acks`](../tools/system/power-chip-acks.patch), written on 2026-12-28, on for build 38, and in 33 on all three units. After the longer reads a start still sent 84 messages. 45 of them
repeated an acknowledgment: whenever a driver asks for one of the chip's interrupts, Linux clears the states (0x48 to 0x4c) of all masked ones in all
five registers again, and drivers ask nine times. Now Linux writes such a register when an interrupt in it has been masked since the last time, and all
five once at the beginning, as before.

- **39 messages instead of 84**, 3.9 ms of bus instead of 7.2 (counted in the emulator). About ten of them come before the first voltage is set. How much
  sooner the menu comes is not measured, 1 to 3 ms (E).
- **It leaves writes out and adds none.** The 18 others have the same values, within each driver in the same order. With old states in the chip
  at the start, the same five writes clear them.
- **The five states are read at once** in the beginning, after all five registers are masked. Before, each was masked, read and cleared in turn.
- **A masked interrupt can't pull the chip's line,** so nothing waits for its state to be cleared. If a driver asks for it later, it hears of an event that
  came in between. That one was lost before.

## Two serial ports, one name

Those random delays found a fault that is in today's builds too, since drivers start side by side. The console's port waits for the pin controller, Bluetooth's port as
well, and only the console's has a number in the device tree. If the pins come up exactly between the two, the console is put off, Bluetooth's port takes the first free
name, `ttyS0`, and Linux writes its console to the Bluetooth chip. On A the pins were ready 0.7 to 0.9 ms before the first port in 40 of 42 starts, so it never
happened there, but every faster start makes that distance smaller. [uart-number.patch](../tools/system/uart-number.patch) gives Bluetooth's port its number, 1, and is always on.

## What the start waits for

The model above counts work. Waiting is the other half, and only a unit can show it. A test kernel with `early_marks=1`, `boot_waits=1` and `early_spans=1`
in [kernel.sh](../tools/system/kernel.sh) writes one line for each time a thread stopped before `/init` and why. [bird-waits.py](../tools/a53/bird-waits.py)
adds the lines up by the code that asked:

```sh
python3 -B tools/a53/bird-waits.py dmesg.txt System.map
```

In the emulator the boot's own thread hands over to another one 162 times and never pauses for a fixed time. The one driver whose start may
be worth moving beside the others is the graphics chip's: 1.4 ms of work in the model against 5.4 ms on A with build 15's kernel, so about 4 ms of it may be waiting.
The sound chip has to stay in its place, because its headphone detection takes the number of an input device that a game may know.

## Which cuts can pay

A step can be made faster without the menu coming sooner, if something else is waited for. The delay test asks before anyone writes the
cut: make one step 20 ms slower and see what moves. A step that moves nothing gains no time, though a cut there may still save space.

[bird-delay.patch](../tools/system/bird-delay.patch) (`delay_test=1` in `kernel.sh`, in no build) adds `bird_delay=KIND:NAME:MS` to the
command line, given with `trial.py --append`. An `s` after the number sleeps instead of keeping the core busy.

| Step | Example |
| --- | --- |
| One function of the start, by its offset from `_text` in `System.map` | `bird_delay=init:be4784:20` |
| A driver, or one device | `bird_delay=probe:panel-mipi:20s`, `bird_delay=probe:4020000.mmc:20` |
| A program, by the end of its path | `bird_delay=exec:/bird-ready:20` |

The log says `bird_delay:` each time it held something up. A trial without that line counts for nothing, and neither does one with more
lines than expected. The steps inside a program need another way. First on A: `/init`, which has to move the menu by 20 ms, and one
thing after the menu, which must not. Then the rows above and those of [APPS_READY_PATH](APPS_READY_PATH.md), 3 starts each.
**The switch works in the emulator, 2026-12-24. No unit has run it.**

## From the menu to the first game picture

**Under one second from reset is not in reach with today's way of starting
RetroArch.** About 1.2 to 1.4 s is, once the known steps are done (E).

| Step | When or how long | |
|---|---:|---|
| Menu | 0.29 to 0.34 s | E, with the split |
| Quickest press on a game in 256 logged starts | 0.40 s after the menu | M |
| Applications ready | 0.56 to 0.74 s | E |
| First Game Boy game after a restart, press to running sound | about 0.82 s with nothing read, 0.48 with the files in memory but packed | M, on A |
| The same game again | about 0.19 s | M, on A |
| First launch with the files unpacked | about 0.25 s, after the caches were dropped, not after a restart | M, on A |

A press at 0.73 s would have to become a picture in about 0.27 s. The 500 ms
launch used in some of our tables is an assumption, not a measurement.

What stands in the way, largest first:

1. **Loading RetroArch and what it opens: about 0.65 s of the first start (M).** About 340 ms
   is the card and 300 ms is unpacking and page faults (the three rows above, subtracted). The
   "0.9 s that nobody can explain", which stood here before, set an old build's start with only
   SYSTEM's first 20 MB in memory, still packed ([SD_CARD](SD_CARD.md)), against a later warm
   start. [The first game's read](SD_CARD.md#needs-c) brings the files in unpacked from build 19,
   but takes about 1 s after applications are ready, so a quicker press still waits for part of it.
   Still to measure: a first start after a restart with the files unpacked, which would show
   whether the codec, PipeWire, Mesa or the GPU add a set-up cost of their own.
2. **How many bytes that is.** Counted in build 19's SYSTEM: the Game Boy list is 56 files,
   51 MB, 17.8 MB packed. `bird-ready unpack` skips most of Mesa and reads 15.8 MB, much of it
   already in memory from the start of the system. The largest that only a game needs: RetroArch
   5.4 MB packed, Mesa 1.5, the menu font `font.ttf` 1.2. [Code laid out by use](SD_CARD.md#needs-c)
   would let RetroArch be read in part too.
3. **The speaker's power-up, 270 ms.** Known. It may finish after the first
   picture as long as sound starts cleanly.
4. **The hand-over through `supervisor.sh`.** Known.

One second needs a first launch of about 0.3 s. With the files already unpacked today's
RetroArch is near that, so what decides it is how early they are in memory. A player waiting
beside the menu ([PLAYING_GAMES](PLAYING_GAMES.md)) needs the same bytes read first.

## Repeating it

The emulator runs used build 15's SYSTEM and kernel on copies of one card
image and changed one thing at a time: the command line, the device tree or
one register (`0x03001060 = 0x1800`) before the loader started. How to set
that up is in the [audit](BOOT_AUDIT.md). The times of A come from the
`dmesg` files of the trials from memory of 2026-12-23. In those folders
`before` files are ordinary starts and `trial` files starts from memory, which
is what shows row 1.
