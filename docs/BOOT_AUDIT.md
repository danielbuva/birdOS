# What the CPU runs, from the first instruction to a ready app

An audit of 2026-12-23, asked for by dani: every instruction birdOS runs from reset
until an app can start, counted in the finished programs and not in the source.
Nothing was changed. The [boot roadmap](BOOT_STAGES.md#next-boot-work) stays the plan;
this page adds the counts, what they found and who should have each finding.

* **Counted**: instructions executed in an emulator, the same at every run of the loader
  and within a few percent in Linux up to the usable menu. **A count is not a time.** Waiting for the card, power chip or
  panel costs few instructions and much time, and code without caches the opposite.
* **Measured**: a time from a handheld's own log.
* **Estimate**: worked out from a count or a log, never seen on a handheld.

## What was traced

The newest version of every part that existed as a finished file.

| Part | Version | File |
| --- | --- | --- |
| First stage | Loader 1, on trial on A | `loader.bin` `3fa22401` |
| BL31 | TF-A v2.12, inside Loader 1 | same file |
| Second stage, today | U-Boot 2026.01 with our patches, inside Loader 1 | same file |
| Second stage, next | [bird-boot](../kernel/bird-boot/README.md), built from `9e1af582` | in no loader image yet |
| Linux 7.0.11 | build 15, commit `607a8df1` | `KERNEL` `1531e4dc` |
| Early archive | build 15 | `6797bab6` |
| SYSTEM, with bird-init | build 15 | `48060ac8` |

Build 15 is on A and C. No later kernel or SYSTEM has been built. Main has
changes since then that no finished file contains, in the menu, `bird-init`, the crash log and
the power key driver, so they are not counted.

## The whole start

A normal start with a clean card. Times are A's medians on build 15 (n=6) for Linux, and A's
Loader 1 parts for the first two rows.

| Stage | Instructions | Real time | What it is spent on |
| --- | ---: | ---: | --- |
| First stage | 0.81 million (`fe50103b`: 3.37) | 105 ms, from entry to jump | 97% moves card data word by word. RAM training is 11,000 instructions and 22 ms |
| BL31 | 5.5 million | 28 ms | About 98% searches U-Boot's control tree or prints. Starting CPUs and power off are the other 0.1 million |
| U-Boot proper | 328 million | 362 ms on A with `fe50103b` to the end of its fix-ups | 231 unpacks the kernel, 54 waits for the card, **42 is U-Boot itself, mostly device-tree searches** |
| *bird-boot instead* | *310 million* | *not run on a unit* | *231 unpacks, 73 waits, **6 is bird-boot itself*** |
| Linux to its first process | 16 million | in the next row | Page records, interrupt and timer set-up |
| Linux to the menu program | 163 million | 137 ms | 56 on the boot CPU in 654 driver starts. The rest runs beside it: 42 unpacks the early archive |
| Menu program to **usable menu** | 5.5 million | 2.5 ms | The menu itself is 0.9 |
| Usable menu to bird-init | 200 million | part of the next row | Mostly shell work, see findings 1 and 2 |
| bird-init to **apps ready** | 319 million (159 and 392 in the two runs with a change below) | 645 ms from the usable menu | A third is one clock search, see finding 3. Another third unpacks SYSTEM's files |
| After apps ready | about 660 million | not measured | Device replay by udev about 400, sound about 145 |

## Findings, ranked by what they give

None is applied. "Tried" means the change was made to a copy of build 15 and that
copy reached a ready app in the emulator.

### To the first app

| # | Finding | Gives | Owner |
| ---: | --- | --- | --- |
| 1 | **The fast release check always gives up.** [`bird-release-verify`](../kernel/rocknix/stock-root/bird-release-verify.c) has a fixed list of 14 old build inputs. Our builds list 10 others. `bind_inputs()` in [`card.py`](../tools/system/card.py) corrects the list in the shell script and not in this program. So it reads the manifest, exits with 1, and the slow shell check does it all again. This also happens on A and C: their logs hold the marks `sizes` and `hashes`, which only the shell check writes. **Tried** with the right list: the check passes, the shell part is gone and this step takes 19 million instructions instead of 47. Nothing was ever unchecked: the shell check is complete. A test with a manifest from a real build would have caught it | about 35 ms to storage. The shell's inventory and sizes take 27.9 + 8.6 ms on A (measured); the program needs little of that (estimate) | Dot, step 7 |
| 2 | **One symlink costs 78 million instructions.** The hand-over starts a shell, `uname` and `ln` from SYSTEM through `kernel-overlays-setup`, and most of the work is unpacking those programs. The result is always `/run/kernel-overlays` pointing at `/usr/lib/kernel-overlays/base/lib`. **Tried**: the link made directly by the early BusyBox. The stretch from menu to bird-init lost 42 million more than with finding 1 alone, and bird-init then unpacks the C library that the shell had already fetched | 25 to 50 ms to a game (estimate), part of the unexplained 0.29 s | Dot, step 7 |
| 3 | **Starting the sound searches 92 million instructions for a clock.** `ccu_nm_find_best` in Linux tries every divider pair and asks for the clock's limits again for each one. It holds the clock lock meanwhile. `bird-ready` then waits for that lock when it sets the CPU speed, so apps ready can wait for the sound. Whether the two meet differs between runs. Ask for the limits once before the loop. The result stays the same. **On main for the next build** ([Dot's patch](../tools/system/h700-clock-range.patch): 26,514 searches give the same dividers on the host). Likely what puts apps ready at 870 ms instead of 790 in some of A's starts. Not run on a unit | 20 to 70 ms to a game (inferred: this part takes 95 ms on A and 47 on C, and 24 alone) | Dot, step 6 |
| 4 | **Some H700 chips would always take the slow scripts.** `bird-ready` writes 0 to `cpufreq/boost`. Chips whose speed grade has no 1512 MHz step refuse that write (a program sees `EINVAL`), and `control()` answers any refusal with the old scripts. Seen in the emulator with grade 0: 750 million instructions more, at every start. A and C are not affected. Units of alpha testers could be. **Fixed in source, not in a build:** the step is [asked once and stored on the card](PROVISIONING.md#cpu-boost-step-source-only). Later starts write nothing unless the 1512 MHz setting is on | nothing on A and C. Several tenths of a second elsewhere (estimate) | Supervisor thread (`bird-ready`), **before the alpha** |
| 5 | Shell processes before bird-init: about 140 of them, 41 million instructions in `/init` alone, `cat`, `kill -0` and single mounts among them | in step 7's 15 to 28 ms | Dot, step 7 |
| 6 | `supervisor.sh`, `fixed-storage.sh` and the shell that starts the sound run 73 million before apps ready, a third of it unpacking. `modprobe` for USB host is 18 | unknown, partly beside other work | Supervisor thread (bird-init) |
| 7 | udev replays every device right after apps ready, about 400 million, just when a chosen game starts | the first game after a start. Measure with a game waiting | Dot, step 4 |

### To the menu

| # | Finding | Gives | Owner |
| ---: | --- | --- | --- |
| 8 | **BL31 prints four lines, and SPL one.** At 115200 baud a character takes 87 microseconds | about 18 to 20 ms, and 4.4 ms for SPL's banner (`CONFIG_SPL_BANNER_PRINT`), estimate | Codex, Loader 2. **The SPL banner was on no list** |
| 9 | U-Boot walks its device tree again and again: 40 million instructions with BL31's part | in step 3, bird-boot. Count confirms it: 42 million become 6 | loader thread, step 3 |
| 10 | RAM set-up runs the full training **four times** (rank and width, columns, rows, then the final one). It could train once with the size every one of our units has, check that size, and fall back to the search | 16 to 17 of the 22 ms (estimate) | **Written, in no loader** ([result](LPDDR3.md#trained-once)). A trial needs dani's OK. Training stays live at every start |
| 11 | 6.3 ms of fixed waits in the first stage's card start | up to 5 ms (estimate) | Codex, Loader 2 |
| 12 | The unpacking of the early archive is 42 million instructions on another CPU, `inflate` | nothing by itself, less memory traffic beside the drivers. Comes with the small archive | Dot, step 7 |
| 13 | Creating every device in the tree is 12.9 of the 56 million on the boot CPU. Parts this handheld never uses still get a device | a few ms (estimate) | Dot, step 6 |
| 14 | Network start draws 65,536 random numbers for a TCP port table, 2.4 million. A smaller `CONFIG_INET_TABLE_PERTURB_ORDER` would do for one handheld. Linux's help advises against changing it, so ask first what it protects | about 2 ms (estimate) | Dot, step 6 |
| 15 | Sound, GPU, HDMI, USB, network and connection tracking start before the menu: 12 million in 74 driver starts | up to 8 ms if all move behind it (estimate). The GPU and sound must still be there for the first app | Dot, step 6 |
| 16 | The CPU clock table is built with a search too, 11.6 million, on another CPU | nothing to the menu | goes with 3 |

Kept on purpose: the kernel's own checksum (8 million, hidden behind the card), live RAM
training, the FAT gate, the release check, the page records and the menu.

## Every function

Four tables go with this page, in the project's files under `boot-audit/`. They are too
long for the repository.

| File | Holds |
| --- | --- |
| `loader-functions.csv` | Every function that ran in the first stage, BL31, U-Boot and bird-boot, with its count and verdict |
| `linux-initcalls.csv` | Every driver and subsystem start in order, with its count and verdict |
| `linux-programs.csv` | Every process in order: what started it, its arguments, its count per phase and verdict |
| `linux-functions.csv` | Every kernel function and program file per phase, counts only |

The verdicts there are given by group, not one by one. "Review" means nobody has checked
yet what depends on it.

## What this can't show

* The boot ROM, which is in the chip, and real RAM training, whose answers were modelled.
* Time. The emulator runs one instruction per nanosecond, has no caches and a rough card speed.
* The order of parallel work after the menu. Two runs of the same card differ there.
* The emulated card differs from a real one in two places: a random seed in the device
  tree, because the emulator has no noise source, and 1512 MHz allowed for its speed grade.
* C. All times here are A's unless a row says C.
