# Every boot stage, questioned

Everything that happens between pressing power and seeing the menu, how long each part takes, and whether it is
needed.

**The plan is the [boot roadmap](#next-boot-work).** The rest of this page is the
investigation of 2026-12-22 behind it, measured on build 13. The owner asked
for every stage from power-on to the menu to be judged as necessary, movable or
removable, after another system for this chip claimed a start in 1.3 s
without an initramfs. This page collects numbers that other pages own and adds
the verdicts. Each number says where it comes from:

* **Measured**: on a handheld, with unit, build and n.
* **Guest**: an emulated board. Shows order and function, not device time.
* **Estimate**: counted work times an assumed rate, or read from source.

## Answer in short

1. **A restart of C reaches a usable menu 1067 ms after the ARM counter starts**
   (measured, build 13, n=12). A power-on of B took 1090 ms (measured, n=5, an
   older system).
2. **Our mark is not light.** The menu is drawn into screen memory at 140 ms of
   kernel time, but the panel driver then waits 120 ms twice. The first visible
   menu is probably near 1.3 s after the counter starts on a restart (estimate,
   never filmed). This is the largest wait in the whole start that does no work.
3. **The initramfs is not our problem.** Reading it costs 34 ms. It lets the
   menu draw 15 ms before Linux has found the card and about 30 ms before a
   menu on the card could start. Removing it would gain almost nothing and lose
   the menu that works without a card. Making it smaller gains more.
4. **87% of the time to the menu passes before Linux's clock starts.** The
   largest stage is everything before U-Boot proper: 451 ms on C, 372 ms on B,
   492 ms on a power-on of B. It has never been split. The second is reading
   the kernel from the card, 339 ms. The card bus is at its limit, so only
   fewer bytes help there.
5. **A game waits for two checks the menu does not**: a full file check of
   BIRD (122 ms) and the release check (139 ms), one after the other, at every
   start.

## The stages today

Restarts of C on build 13, measured on 2026-12-22, n=12 for the loader and the
bold marks and n=6 for marks read from the kernel log
([table and log](../kernel/boot-logs/README.md#build-13-on-c-stage-by-stage)).
"Counter" is the ARM counter, which starts when the SoC leaves reset. Where a
row is from another unit or is an estimate, it says so.

| # | Stage | Time | Needed? |
| ---: | --- | ---: | --- |
| 0 | Power key held until the SoC leaves reset | unknown, in no log | The power chip's hold time is a setting: 1 s by default, [128 ms on A](POWER_KEY.md), the shortest |
| 1 | Boot ROM: finds the card at 400 kHz, reads the 40 KiB first stage | inside row 5 | Yes. It is in the chip |
| 2 | First stage: clocks, rails, RAM type, geometry and read calibration | inside row 5 | Yes, live at every start (the owner's rule) |
| 3 | First stage: sets the card up again, reads 433 KB with the CPU moving each word, then copies 431 KB one byte at a time, without caches | inside row 5. The copy alone 60 to 128 ms (estimate, [LOADER_START](LOADER_START.md)) | **The reading is needed, the copy is not** |
| 4 | BL31 (secure firmware) | inside row 5 | Yes: it brings up the other CPUs and cuts power at shutdown |
| 5 | **Rows 1 to 4 together, to U-Boot proper's first mark** | **451 ms** (425 to 475). On B 372 ms on a restart (n=60) and 492 ms on a power-on (n=5, [LPDDR3](LPDDR3.md)) | Never split. Nearly all variation between starts is here. Why C needs 80 ms more than B, and a power-on 120 ms more than a restart, is open |
| 6 | U-Boot proper's own start: first set-up 23.7, relocation 9.4, drivers 14.9 | 48 ms | **Not in principle.** See [U-Boot proper](#u-boot-proper) |
| 7 | Sets the card up a third time, reads `extlinux.conf` (388 bytes) | 18 ms | The choice of release is needed. A text file and a directory walk are not |
| 8 | **Reads the kernel**, 8.09 MB of LZ4, decoding while it reads | **339 ms**, 42 ms per MB | **Yes, but not this many bytes** |
| 9 | Reads the early archive, 816 KB | 34 ms | Yes, but not this many bytes. See [the initramfs](#the-initramfs) |
| 10 | Reads the device tree, patches it, jumps | 8 ms | Yes |
| 11 | Linux before its clock starts | 27 ms | Done: it was 84 ms on B before page set-up was deferred |
| | **Linux time 0** | **925 ms** from the counter | |
| 12 | Linux: clock start to `/init` | 136 ms | It was 189 ms before the [boot-order patch](KERNEL_SPECIALIZATION.md#kernel-entry-to-init), which build 13 has. Network, pty, loop and perf set-up, about 12 ms in an [older profile](../kernel/boot-logs/initcall-report-20261212-prescan.md), serve nothing before the menu. The GPU driver starts here too |
| 13 | `/init` script, `bird-early.sh`, menu program, input, first frame in memory | 4.4 ms | Yes. A shell before the menu is not, worth 2 to 3 ms |
| | **Usable menu in memory** | **1067 ms** from the counter (1041 to 1091). Kernel time 140 ms | |
| 14 | Panel: reset, commands, wait 120 ms, picture on, wait 120 ms | about 250 ms from the first mode switch, so the picture near **1.3 s** from the counter. Estimate from the driver source. **Never filmed** | **One wait of 115 ms is not needed at all. The rest could run during row 8** |
| 15 | Linux finds the card, a fourth set-up | at 155 ms of kernel time. It was 231 ms before the boot-order patch | Yes |
| 16 | Full file check of BIRD (`fsck.fat`) | 122 ms | **Not at every start.** See [after the menu](#after-the-menu-what-a-game-waits-for) |
| 17 | Release check: 43 ms of set-up and inventory, 9 ms of sizes, 82 ms of hashes | 139 ms | The verification is needed. Its place in the queue is not |
| 18 | Mounts SYSTEM (20 ms), then sets storage up: image mount 28, policy 29, names 10, services 25 | 122 ms | The mounts are needed. The supervisor thread is cutting the set-up. The "not properly unmounted" line in the log is an old mark on the volume, not a sign of an unclean stop |
| | **Storage ready** | 550 ms of kernel time, 1476 ms from the counter | |
| 19 | Hand-over to SYSTEM (0.29 s of it, unexplained), start-up scripts, sound chip (270 ms beside them), device replay | 985 ms | bird-ready replaces 0.5 s of scripts with 0.024 s, isolated on C. In source |
| | **A game can start** | 1535 ms of kernel time, 2473 ms from the counter | |

## The initramfs

It holds the menu, so the menu needs nothing from the card. Its unpacking runs
on another CPU beside the driver set-up (60 to 90 ms of kernel time) and
`/init` does not wait for it.

| | With the archive (today) | Without it |
| --- | ---: | ---: |
| Loader reads | 34 ms, measured | 0 |
| Menu in memory, kernel time | 140 ms, measured | card and partitions at 157 ms, measured, then mount and start the menu from the card: about 170 to 175 ms, estimate |
| Net, to the menu | | **about level: 0 to 5 ms sooner, estimate** |

So starting without an archive is reasonable for a menu that lives on the card, but
for us it would be worth nearly nothing. It would cost the menu that draws before
the card is found and with a card Linux cannot read, which is also where the
recovery keys are sampled.

**The better cut is the archive's size.** It is 816 KB because it also carries
BusyBox, a C library, `fsck.fat` and the checking tools. The menu and a small
native `/init` that mounts the card itself would be a fraction of that. Each
100 KB less is 4.2 ms: **15 to 25 ms** if the tools move to BIRD or SYSTEM and
are fetched only when a check has to run (estimate, no build).

**Current early archive.** [The build](../tools/system/early.sh) cuts
[unused BusyBox applets](../tools/system/early-tools-off.txt) and compiles
the FAT repair tool for size. The scripts, repair tool, rescue and full
SYSTEM BusyBox stay available. The compressed archive in the matched test
lost 99,747 bytes. The split path reads it behind the menu, so this is
less work before storage readiness. A guest exercised forced FAT repair,
an interrupted continuation and the script fallback. The standalone
archive timing above belongs to the earlier loader.

One variant drops the separate file and builds the archive into the kernel
image. It saves a file lookup, a few ms. Each theme's menu lives in the archive,
so every theme would need its own kernel file, and the archive is signed and
updated as its own part today. **Verdict: keep the initramfs as a file, and
make it small.**

## After the menu: what a game waits for

None of this delays the menu. All of it delays storage, and with it the first
game after a start, which counts as latency too. Storage is ready 410 ms after
the menu, and 261 ms of that is two checks in a row.

| Step | Cost | Verdict |
| --- | ---: | --- |
| File check of BIRD | 122 ms | BIRD is read-only except during updates and card mode. A full check at every start repairs what nothing has touched. **Run it only after an unclean stop, card mode or an update.** macOS can damage BIRD in a card reader without marking it, so the start must also know the card was out. If no cheap and certain sign exists, run the check beside other work instead of skipping it |
| Release check, set-up and inventory | 43 ms | Not verification. Shell and small file work, the kind bird-ready removed elsewhere |
| Release check, sizes and hashes | 91 ms | **Keep the check, change its place.** The kernel, archive and device tree it covers have already started this system. The files in the release's `bird/` folder have not: they are used after the check, and a damaged one stops the start today. So it may run beside the SYSTEM and storage mounts only if nothing from `bird/` is used before it has passed |
| Storage set-up | 102 ms | Image mount 28 ms (mostly ext4), policy 29, names 10, services 25 (the supervisor thread's split). That thread is cutting it |

## U-Boot proper

Not necessary in principle. Its own start and the selector cost 66 ms on C, and
loading its 390 KB is part of row 5. But it is the only part that reads the card
well: the first stage runs without a data cache. The answer is a small second
stage of our own: [starting Linux without U-Boot](#starting-linux-without-u-boot).

## The card is set up four times

The ROM, the first stage, proper and Linux each identify the card from
nothing. Each has a reason today: none passes its state to the next. The cost
is small where it is known (about 15 ms in proper, part of the selector's
18 ms) and unknown in the first stage. On a power-on the card also needs its
own power-up time, which may be the unexplained 120 ms. Split row 5 before
changing anything here.

## Ranked proposals

"Without a person" asks whether it can be proven with no hands on a unit. Any
new kernel or loader that fails to start leaves a unit dark until its card is
in the Mac's reader, so "yes" means the proof up to the install, plus the usual
install risk.

### To the menu

| # | Change | Expected gain | Evidence | Risk | Without a person? | Touches |
| ---: | --- | ---: | --- | --- | --- | --- |
| 1 | **zstd kernel.** The loader on A, B and C already decodes it | **90 ms** | Measured on A, build 13's kernel started from memory through birdjump, 5 starts each, alternating: loader entry to Linux 386.8 ms against 476.7, to the usable menu 515.1 against 605.7, ranges under 1.7 ms. 5,940,063 bytes in, 15,368,200 out. The first loader stage and a start from the card are not covered. The exact file also passed 108 guest cases against the installed loader ([stream-card.py](../kernel/uboot-fast/check/stream-card.py)). KERNEL must be in one piece on the card: split, the loader decodes after the read and loses more than the gain | Low. The harness can start the exact file from memory first | **Yes** | The kernel file and the updater's size limit. No loader write |
| 2 | **Kernel carries only what must be there before bird-init.** HID, HDMI, IPv6, packet filters, FUSE, media, perf and BPF become modules loaded behind the menu. Sound, GPU and the USB link stay built in: the device numbers and the developer link depend on them | 28 ms for the first set, more to find | Built twice here with Ubuntu GCC from the recipe's configuration, without the vendor patches: Image.zst 5,914,456 to 5,248,893 bytes (666 KB) with IPv6, connection tracking, FUSE, media and Ethernet PHYs as modules and ext2 and the `bpf()` call off. overlayfs and HDMI stay built in: with them as modules too it was 729 KB. Times 42 ms per MB. Who needs each at start is not settled | Medium. A game needs those modules, so "a game can start" must not get later. USB access for development must still come up | Guest for function. C for time | Kernel config, bird-init, SYSTEM |
| 3 | **Wake the panel when its driver binds**, with both waits settable for trials (`panel_early=1`, [first light](KERNEL_SPECIALIZATION.md#first-light)) | 23 ms as it is, up to about 250 ms with shorter waits | Estimate from C's log and the driver. Patch compiles, never run | Low for function. A white flash or a fade-in is possible | **No: it needs eyes or a camera** | Kernel patch |
| 4 | **Wake the panel in the loader, during the kernel read** ([source](../kernel/uboot-fast/panel/README.md)) | up to 245 ms sooner light | Estimate. Host test against a model of the panel's bus | High. New loader, and a driver that must not reset the panel | No | Loader, kernel |
| 5 | **fit-direct loader**: no byte copy in the first stage | 55 to 125 ms | Estimate. Built on the Mac, emulated | Medium. A loader write | No. Needs the owner at B | Loader |
| 6 | **Small early archive**: the menu and a native `/init`, tools fetched from the card when needed | 15 to 25 ms | Estimate from 42 ms per MB, measured | Medium. Recovery and card mode start from this archive | Guest yes. C for time | Early archive |
| 7 | **Menu as `/init`**, with the rest as its child | 2 to 3 ms | Estimate from the 4.4 ms measured | Low to medium. Recovery keys are read in that script | Guest yes | Early archive. Do it with 6 |
| 8 | **A fixed boot record instead of `extlinux.conf`** | 5 to 15 ms | Estimate from the 18 ms measured | Medium | No | Loader, updater |
| 9 | **First stage with caches and the controller moving card data** | unknown until row 5 is split. It is the largest stage, so possibly the largest gain | Source only | High | No | Loader |
| 10 | **No U-Boot proper** | 66 ms measured (rows 6 and 7), and its own loading, after 9 | Estimate | Highest | No | Loader |

### To the first game after a start

| # | Change | Expected gain | Evidence | Risk | Without a person? | Touches |
| ---: | --- | ---: | --- | --- | --- | --- |
| G1 | **bird-ready and the short device replay** | about 0.45 s | Measured isolated on C | Low. On main already | Yes | Final build |
| G2 | **File check of BIRD only when its tables or folders changed.** `fsck.vfat` compares a digest of what the check reads with a seal from the last clean check ([early-fatseal.c](../tools/system/early-fatseal.c)) | about 90 ms of the 122 | Estimate: one 520 KB read instead of both tables. Host test with the real `fsck.fat`, 65 checks. In build 15 | Low to medium. Any change, unclean stop or unknown layout runs the full check | Guest yes | Early `/init` |
| G3 | **Release check beside the mounts, not before them** | small | The check already runs beside the DATA mount, and its hashing mostly reads `bird/` files that are used straight after. Little is left to overlap | Medium. A failed check must still stop before anything runs from SYSTEM | Guest yes. C for time | Early `/init` |
| G4 | **Release check in one native process** ([bird-release-verify.c](../kernel/rocknix/stock-root/bird-release-verify.c)) in front of the shell checks, which still decide every failure | about 45 ms | Estimate from the 51 ms of shell, awk and stat measured on C. Host test: 867 damaged releases, never accepts what the shell refuses. In build 15 | Low | Guest yes | Early `/init` |
| G5 | **Storage set-up**, 102 ms | the supervisor thread's | Measured split | | Yes | bird-init |

If 1 and 2 held their estimates, the menu in memory would come at about
0.88 s after the counter on C. Adding 3 would put the first light near 1.0 s
instead of 1.3 s. G1 to G4 together could bring "a game can start" from about
2.5 s to about 1.8 s after the counter. Do not add the estimates as a promise:
they come from different units, kernels and methods.

**Small and safe enough for the final build:** only G1, which is already on
main. Number 1 is the best gain for its risk, but it is a new kernel file on
every unit and should get its own harness proof and install, not ride along in
a cleanup build.

## What should be measured

1. **Row 5 split.** Codex's first loader carries marks for every step of the first stage, so its first start on A does this.
2. **Every step's own before and after, on A**, as the [roadmap](#next-boot-work) says.
3. **Last, the film**: a phone at 240 frames a second from the key press, both systems on one unit
   (check 6b). It gives row 0 and the real first light.

## The other way to skip stages

Not starting at all skips every row. [Deep sleep](DEEP_SLEEP.md) keeps RAM
powered and returns without the kernel read, the driver set-up or the menu's
start. It is a separate piece of work with its own decisions, and it does not
replace a fast power-on: a flat battery and an update still end in one.

## Next boot work

**The boot roadmap, agreed with the owner on 2026-12-23.** Two goals at once: birdOS starts faster
than anything else on this handheld, and every piece on the way from the first instruction to the
first game becomes our own version, holding only what this handheld needs. The film of the
whole start comes **last**, once our start is at its best. Every step before it still has to
prove itself with its own times on A.

Build 15 (607a8df1), with the zstd kernel, FAT gate and release check, is on A and C. "Gain" is an estimate
unless it says measured.

| # | Step | Gain | Needs | Who, state |
| ---: | --- | ---: | --- | --- |
| 1 | **First stage, loader 1**: parts read to their place, instruction cache, 2 ms bus wait | about 215 ms, everything | The owner at A | **A keeps it** since 2026-12-23 (`3fa22401`, the owner's decision for A only): 690 ms to the usable menu after a restart (n=20, 689 to 695), 900 before (n=15). After a switch-on 710 ms (n=5, 707 to 714; no such figure for the loader before). Its parts, ms: entry 27.8, rails 35.6, RAM trained 58.0, card ready 80.0, files read 130.9, jump 132.6, U-Boot proper 160.6, so **BL31 takes 28 ms**. By count (estimate) 18 to 20 of them are its four serial lines at 115200 baud, and 4 to 8 its search of U-Boot's 36 KB control tree, which bird-boot doesn't need. SPL's own banner is another 4.4. A's one failed restart that day was not the loader's: BL31 can miss its own reset. One of 20 restarts reached storage and applications later, unexplained. The RAM record differed by one step in one lane in 2 of 7 readings, as it did in 1 of 16 with `fe50103b`. Codex (results) |
| 2 | **The panel wakes early**: in Linux, then in the loader during the kernel read | light 23 ms sooner, then about 245 | **Filmed on A from memory, 2026-12-24: dark for 710 ms with the loader's wake, 870 without. No flash, noise or stripes.** In both, the old picture shows shifted for 20 to 35 ms, and only in starts from memory: probably the display engine still holds the old kernel's layer, because Linux doesn't clear it on this chip. Eyes for shorter waits. Loader part: the owner at A | Here. Both parts [ready for A](#panel-1-and-2-the-panel-wakes-early) |
| 3 | **`bird-boot` instead of U-Boot** on every normal start, U-Boot kept behind it for trouble | about 65 to 95 ms, everything | The owner at A | Here. [Design](#starting-linux-without-u-boot), [source](../kernel/bird-boot/README.md). It started A once from memory on 2026-12-23: menu 129 ms, storage 427, applications 780 in kernel time, as usual. **Ten starts each on A from memory, the same day: 306.5 ms from its first mark to Linux (306.3 to 306.8) against 363.2 for Loader 2's U-Boot (363.2 to 363.4), so 57 ms sooner.** Kernel step 264.9 against 252.3, early archive 34.6 against 35.6. In Linux nothing moved: menu 128 against 129.5, storage 427 against 429.5, applications 790 against 795. A start from memory has no BL31 pass, so what that saves comes on top. A [loader file](../kernel/bird-boot/README.md#into-a-loader-file) with it passes the first stage's replays (emulated). BL31 then also saves 4.2 million of its 5.5 million instructions, because the tree it searches is 336 bytes instead of 35 KB. Next: why its kernel step is 12.6 ms longer, then the file, reviewed |
| 4 | **Hand-over to SYSTEM and the first game's files** | up to 0.29 s to a game, then 0.2 to 0.3 on the first one | A, no hands | Dot, `dot/first-game`. Timing marks are on main |
| 5 | **First stage, loader 2**: the card writes to RAM itself, quiet BL31, short card waits | **62 ms, everything (measured)** | done on A | **On A** from 2026-12-23 to 24, when `1c9d2aa6` took its place (`3b970cbb`, the owner's typed OK, A only). Result |
| 6 | **Linux for this board only**: smaller file, no wait for page set-up, fixed driver order | 28 ms for the file, up to about 18 for page set-up, the rest unknown | A, from memory | Dot, `dot/board-kernel`. [Modules](#modules-in-the-smaller-kernel) paused for the split by function, about 120 ms (idea 3 below) |
| 7 | **Small early archive with a native `/init`** | 2 to 3 ms (estimate). The 15 to 28 were for a smaller archive, which this isn't, and go to the late archive | A, from memory | Dot. **The shell `/init` stays.** The [native one](NATIVE_EARLY_INIT.md) is on main, off, and adds 2 KB. Once the late archive runs on A, eight starts with each: under 2 ms sooner to the usable menu, it is removed. Keep [these six things](FRONTENDS.md#what-must-stay-open-in-the-boot-work) open for other frontends |
| 7a | **No start waits for one write to the card**: [random numbers from the H700's generator](KERNEL_SPECIALIZATION.md#random-numbers-before-pid-1), [mounts that write nothing](KERNEL_SPECIALIZATION.md#overlays-without-a-write), the seed written later, storage and profiles in one `bird-ready` | **85 ms to applications (measured on A)**: 715 ms against 800, n=8 each, and no late start among the 8 | the next build | **On main, installed nowhere** since 2026-12-23. The kernel part alone gives about 20 ms, `bird-ready` alone 30 |
| 8 | **The loader shows the menu's background** ([design](#panel-3-the-loader-shows-the-menus-background)) | A picture up to 0.3 s sooner than the current plan, about 0.05 to 0.1 s sooner than with the kernel split. The usable menu about 15 ms later either way ([study](MENU_BEFORE_LINUX.md), estimates) | the split's result | **Not now** (2026-12-23): it makes the menu later. Looked at again only if the split stops |
| 9 | **The film of the start**, key press to light, menu and first game | | The owner | Last |

**The [loader study's](LOADER_STUDY.md) ideas, judged, in the order they get done** (all gains are estimates):

1. **`bird-boot` as it is** in `next-b` (`1c9d2aa6`, from `5939d035`). Everything below builds on it. **Run on A from memory, 2026-12-23: 11 of 11 starts
   clean, 292.2 ms (292.2 to 292.4, n=10) from its first mark to Linux** against 363.2 for Loader 2's U-Boot, so 71 ms. Nothing changed in Linux: menu 129, storage 427.5,
   applications 790. Told that the last start did not finish, it handed over to U-Boot, which started the card's build (n=1). That start took 963 ms
   to Linux, probably U-Boot's safe mode. **The loader file is on A since 2026-12-24** (the owner's typed OK, A only):
   [Linux 92 ms sooner on eight restarts, 90 on three starts from power-off](../kernel/bird-boot/README.md#on-a), turning off with the small tree included.
   **In the same slot on A: the panel woken by `bird-boot`.** It does that already, but Linux only takes the panel over with
   `panel_early=1`. Today the menu is usable at about 130 ms of kernel time and the picture comes at 263 (260 to 263, n=5), so
   **a person waits 133 ms for a menu that is ready.** With the loader's wake the picture should come at the first mode switch,
   near 130, with every wait kept. The panel's own status proves it is awake. It stays off until the owner has watched it once.
   **Run on A from memory: the picture comes at 114 ms of kernel time (113 to 118) instead of 260 (256 to 266), n=5 each**, the backlight at about 234 instead of 380
   (sums), menu and applications as before. The panel answered awake and on in all ten. Nobody was watching the screen.
   The film must also show whether the light flashes: `bird-early.sh` turns the backlight on by itself, before the panel
   driver's second 120 ms wait is over.
2. **Linux waits for the archive** instead of the loader. **Done, 2026-12-25: 29 ms sooner on A from memory, 33 with two halves, 28 of 28 starts clean**
   ([numbers](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives)). The boot ROM could read the card after a restart in the middle of a read,
   three of three. Off in build 21, on in the build that goes with a loader file that has it.
3. **Only the kernel code a start uses comes before the jump**, the rest arrives while Linux starts, about 120 ms. The largest
   gain left. [Judged in KERNEL_SPLIT](KERNEL_SPLIT.md#the-finer-split), and accepted here as the way to do "less kernel before the menu". Dot builds its steps 1 and 2 on
   `dot/kernel-split`, emulator only. On A only after 1 and 2 have run there, because it stands on both.
   Codex's no-go of 2026-12-24 is checked: [it goes on with one change](KERNEL_SPLIT.md#after-codexs-contract-alive-with-one-change), 70 ms first, up to about 100 later.
   - **Step 1 is done** (Dot, 040b936, host link): 74.6 ms less to read with the branch filter, 81.7 without. The 120 were a model;
     Dot keeps more in front on purpose. Step 2 goes on.
   - **Dot's set of modules is paused**, not dropped. It gives 21 to 28 ms alone and about 1 after the split, so it is
     the way on if the split stops at one of its steps.
   - **Late code is handled like a module that arrives:** Linux already has the routines that settle processor-specific places and switches for a
     module when it is loaded. The late half needs the same at its arrival, not a patching method of its own.
   - **It must cost games nothing:** after the arrival the kernel's code is mapped in blocks as large as today's, and hot functions stay in front.
   - **The panel's wake must fit before the jump.** On the revised panel it goes out only 15 to 25 ms before the planned jump at about 170 ms (estimate),
     and a shorter read would make `bird-boot` wait for it. Then Linux has to send the rest. Picture-on is Linux's work in any case.
   - Late code needs a checksum of its own before anything in it runs, and reads of constants inside it wait like jumps into it.
4. **BIRD and the data partition as two lines** instead of one, 30 to 50 ms to applications
   ([study](APPS_READY_PATH.md#what-could-change-ranked)). After build 18's marks from A, which show what is left there.
   [BIRD's 70 files as one hashed pack](BIRD_PACK.md) gains about 30 ms alone and 10 to 15 after this, so it waits for that answer. The two lines are written, off, and pass in the emulator, which can't show their gain.
5. **25 MHz once the card has its address**, about 4 ms. Holds up on paper. It goes with the next change to the first stage, and
   the full second attempt must stay at 400 kHz. [Keeping the ROM's card session](BOOT_ROM.md#written-splcard-session) is
   written since (2026-12-24, about 10 ms by estimate) and takes over most of this.
6. **A shorter first stage:** first a test of whether the ROM reads by the length in the header. That needs a loader write, so the owner.

**Linux's own work before the menu** ([study](LINUX_BEFORE_MENU.md), gains on A are estimates unless it says measured), in the order it gets done:

- **The display clock's search, 10 ms in every ordinary start** (the difference is measured on A). [Written](../tools/system/h700-pll-search.patch), on main
  for build 18. A start from memory can't show it, so it shows only once 18 is installed.
- **`fw_devlink=off`, about 8 ms.** One word on the command line, tried on A from memory in build 18's slot, after 18's own eight
  starts. It goes in only if the device numbers and HDMI stay the same, and suspend order and unused supplies have been looked at.
- **A device tree without disabled nodes and `__symbols__`, about 3 ms in the emulator** instead of the 6 to 8 estimated. Written, off. On A after `next-b`, because `bird-boot`'s edits and the overlays use the tree.
- **Four cuts, 10 to 15 ms together**: tree files on another core, the power chip first, less memory set-up, and not waiting for the page records.
  [Measured on A](LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a), 13 ms together. All but `tree_files_late` are on for the build after 20.
- [Page records written once](LINUX_BEFORE_MENU.md#row-2-write-them-once), about 12 ms with no risk of a missing record. The A53 optimizer thread writes it.

**Looked at and left: Linux keeps the card session `bird-boot` already has.** [Codex's study](https://github.com/danielbuva/birdOS/blob/codex/card-handover/docs/CARD_HANDOVER.md)
(2026-12-24, 18 starts on A): Linux takes 50 ms to find the card again, but only the last 5.0 ms (n=8) or 7.3 ms (n=10) are waited for. The rest runs
beside the menu's start. So 5 to 8 ms for storage at best, none for the menu, for a record of the card's identity that must never outlive a swap or a restart.
`TWO_LINES` doesn't change that, because both lines start only when the card is there. **The [kernel split](KERNEL_SPLIT.md#after-codexs-contract-alive-with-one-change)
could**: Linux then starts sooner and its card driver later, so most of the 50 ms would be waited for. Look again once the split runs on A. First try the cheap part,
Linux's own pause of 10 to 20 ms when the card's first answer is "busy" (`SD_APP_OP_COND_PERIOD_US` in `mmc_send_app_op_cond`), at 1 ms. How often A's card says so is not measured.

**Written after all, 2026-12-27: [card-kept.patch](../tools/system/card-kept.patch), off (`card_kept`).** With the split nothing is left beside the card's search, so storage waits for all of it: 17.3 ms on C,
4 to 5 ms this way (both M, two starts from memory). There is no record of the card's identity. START says in the device tree under which address the first stage left the card (`bird,spl-card`). Linux asks the card at that address for its state,
number, size and modes, sets the modes itself and goes on as always. A card that was swapped has another number, like after any start. Any other answer, a wrong address or an error: Linux's full search
follows, which begins with a reset of the card. With a wrong address that cost 33 ms in the emulator, and the start was complete. It is tried once, for TF1 only, and ends before anybody reads from the card.
**The first version had a fault, never on a card:** the second slot's card, found at the same moment, got TF1's address and stayed missing. And a reset after a bad read would have asked for the old address again. Both have an
emulated case now (`SESSION=1` in [check-bird-boot.py](../tools/cloud/check-bird-boot.py)).

That moment is here:

#### Linux finds the card

**19 ms instead of 47 on A, 2026-12-25 (M, from memory).** `card_find` in [kernel.sh](../tools/system/kernel.sh), on for the build after 20, on no unit. **Its first try only:** the pause at "busy" starts at 0.5 ms
and doubles, four waits of 1 ms for a chip select go, because this controller has none, and TF1 isn't asked for a network card. Every question to a memory card stays.
A runs before this form had it for every try and every slot.

| ms, medians | Starts | Menu | Card found after | Storage | Applications |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before | 3 | 94 | 47.1 | 307 | 410 |
| `card_find` | 3 | 93 | 18.9 | 293 | 400 |
| `card_find` and the split | 5 | 91 | 17.4 | 317 | 420 |

Its present form, with every other gain on, build 19's archive and SYSTEM, from memory (M, 2026-12-25, 21 clean starts, one ordinary standby and wake-up):

| ms, medians | Starts | Menu | Card found after | Storage | Applications | First instruction to menu |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Every gain, without `card_find` | 5 | 87 | 46.7 | 233 | 380 | 372.9 |
| With it | 5 | 84 | 20.3 | 217 | 360 | 370.0 |
| With it, in two halves | 10 | 86.5 | 18.8 | 220.5 | 370 | 335.7 |

- A recorder listed every question. A's card answers "busy" exactly once in all 11 starts and is ready within 1.7 ms; Linux slept 18 ms for that. The search for a network card took 5.
- No card error in 11 starts, Wi-Fi as before. TF2 and Wi-Fi keep today's pauses in the form that is in the repo now.
- **A slow card gets more time than today.** If the first try finds nothing, Linux's own try follows with all its pauses, then up to ten more, 0.1 s apart. Linux
  gave up after one, and without the card nothing starts. Emulated cards (guest, 2026-12-25), found or not:

  | Card | Before | First form | Now |
  | --- | --- | --- | --- |
  | Silent for 5 to 20 ms after its first reset | found | found, once not | found |
  | Silent for 60 ms | found | **never** | found |
  | Silent for 150 ms, 700 ms | **never** | **never**, not tried | found |
  | Busy for 1.5 s | found | found | found |
  | Busy for 3 s, longer than SD allows | not tried | not tried | found on the second try |
  | Silent for 2 s, far longer than SD allows | **never** | **never** | **never** |
- The price for a broken card that is always busy (read, not tried): about 45 s of looking in the background instead of 2, and power off may wait up to 4 s for the look that is running.
- **What is left, about 17 ms, is mostly the bus at 400 kHz.** Seven milliseconds of it are questions after the card has its address, which SD allows at 25 MHz. In an ordinary start nobody would
  notice, because the card is there before the shell asks. With the split it would be storage's. Not written.

Not now: a sector record and reading before BL31 (2 to 3 ms each, more to keep right). RAM training and anything beside it stay as they are.

**What is left in the loader, by time** (2026-12-23, from Codex's [map](LOADER_WEB.md) and A's own marks; a count of
instructions says little here, because most of the time is the card's):

| Piece | Time | Decision |
| --- | --- | --- |
| Reading U-Boot's 390 KB | about 13 ms (estimate) | Gone with `bird-boot`, step 3 |
| RAM training | 22 ms on A | Stays, live on every start. [Once instead of four times](LPDDR3.md#trained-once) would save about 16 ms (estimate). The owner decided against it on 2026-12-25 |
| Card start | 22 ms on A with loader 1, about 11 with loader 2 (a sum, not read off its marks) | About 4 of them are commands still sent at 400 kHz after the card has its address (1,614 of 2,230 clocks, counted), where the SD rules allow a faster clock. Worth a look, tried nowhere |
| `bird-boot`: the device tree edited after the last read | 4 to 5 ms (estimate) | **Done in source**: edited while the card reads the kernel |
| `bird-boot`: finding the panel before the kernel's read | 1.5 to 2 ms (estimate) | **Done in source**, the same way |
| Power chip's bus reset | 2 ms | Written, in the next loader file |
| First stage moves U-Boot's tree by eight bytes | about 1 ms (estimate) | Gone with `bird-boot` |
| BL31 sets up the power chip's bus twice | 0.2 ms | Stays: turning off uses the same path |
| `bird-boot` reads the kernel's first sector twice | a few tenths of a ms (estimate) | Stays: it decides about U-Boot before the panel is touched |
| Waiting for the early archive before the jump | 35 ms on A, all of it if Linux waits instead (estimate) | **[Works on the emulated board](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives)**, off. After `next-b` has run on A |
| Everything else on the map | far below 1 ms each | Not before the next file has run on A |

**What could overlap or move** beyond these steps, first of all the card running on across the jump, is studied in [LOADER_STUDY](LOADER_STUDY.md). Nothing of it is built.

**What each step should pick up** from the count of every instruction is ranked in the [boot audit](BOOT_AUDIT.md#what-is-left-ranked).

**For the loader after 2**, from Codex's map of the first stage ([LOADER_WEB](LOADER_WEB.md)). Source and counts only, tried nowhere:

- **The 2 ms after the power chip's bus reset can go** (`spl:twsi_i2c_init`). Linux's `i2c-mv64xxx` writes the same 0
  to the same register and goes on at once, on every start of every unit. The first exchange still has to be checked by its
  acknowledge, as it is today, and a unit's bus must come up over many starts. Written as `spl:twsi-reset-5us`: 42 RAM
  set-up traces are unchanged but for the wait. On no unit.
- **The loader's own device tree moves down by eight bytes** with the data cache off, 35,848 bytes, about 1 ms by guess.
  Placing it right when the package is made saves the move, if the card controller's alignment still holds.
  `bird-boot` needs no such tree, so step 3 removes this without a change here. Not worth doing before it.
- **`spl:card-landed`**, a safety net for the controller's own copying: a mark in the last word of each of the 15 pieces.
  If one is still there after a transfer that was reported as good, the card is read again through the CPU. Without it
  BL31 would start from memory that never got it, and A would stay dark (found by the review of loader 2). 116 bytes. The
  linked replay drops each of the 15 pieces in turn and gets one retry with the right images. On no unit.
- **`spl:card-25mhz`**: the card's set-up leaves 400 kHz once the card has its address, about 4 ms (estimate, by its clocks). Any
  wrong answer there ends in the full second attempt at 400 kHz. 85 linked set-up replays, and 42 RAM set-up traces
  are unchanged ([what is covered](../kernel/uboot-fast/README.md#build)). On no unit.
- **`spl:card-session`**, better than the line above: the card stays as the boot ROM left it, about 10 ms (estimate), 6
  beyond `card-25mhz`. Source and linked replay only ([what it does and what is proven](BOOT_ROM.md#written-splcard-session)). On no unit.
- **The small cuts go in with those two** (2026-12-23), each worth well under a millisecond by its count:
  - three lookups of absolute image positions that always miss (6,792 instructions). Our packager must then guarantee
    offsets, and the bounds checks of all three targets stay
  - the package's first sector, read twice. The length checks stay
  - hooks that do nothing
  - the schedule check inside `udelay()`, only if no retry or error path needs it

  What turns out to be needed stays, with the reason written here. The RAM code isn't touched. Sites and risks are in
  [LOADER_WEB](LOADER_WEB.md), "Ranked cuts for review".
- **More handhelds may come later** (decided 2026-12-23: birdOS should support more devices in time). In this
  loader and in `bird-boot`, a cut that is right only for the RG34XX-SP (hardware type, sizes, waits) is therefore a
  build choice for the device, decided at build time and not checked at start. Cuts to our own file format hold everywhere.
  No other device is being added now.

**Where this could end.** If every estimate held on a unit whose first stage behaves like B's, the
usable menu would come near **0.5 s** on the counter. These estimates come from different units, so this is a direction and
not a promise. C needed 80 ms more than B in the first stage, for an unknown reason.

**Rules for every step.** RAM training runs live at every start. Every change first passes a complete guest
start: the real SYSTEM, bird-init, storage and the USB link. Then it runs from memory on A with `bird-bench.py boot --clock`,
alternating with the old one, and only then goes into a build. A loader file goes on a card only after the owner approves its digest.
Two numbers are always kept apart: **light with a picture** and **usable menu**.

### Every part on the way, and our own version of it

"No time gained" is a verdict too. Such a part becomes ours only where owning it buys something else.

| Part | What we use of it | Our version keeps | It removes or moves | Gain | What proves it |
| --- | --- | --- | --- | ---: | --- |
| **Boot ROM** | Finds the card, reads 40 KiB | - | Nothing. It is in the chip. About 28 ms | none | - |
| **First stage** (U-Boot SPL) | Clocks, power chip, live RAM training, card, FIT | RAM code untouched, power chip set-up, card reading | The byte copy, uncached code, 18 ms of a 20 ms wait, the CPU moving card data | 215, then about 30 | Register trace equal for RAM. A: 20 restarts, 5 power-ons, training record |
| **BL31** (TF-A) | Starting CPUs, power off, restart, later deep sleep | All of that. **Follow** the original | Its four serial lines | up to 28 measured on A, how much is the messages is open. Otherwise **no time gained** | Same code but the messages. Power off and restart on A |
| **U-Boot proper** | Reading three files from FAT, zstd, the device tree's fix-ups, safe mode, the jump | [bird-boot](#starting-linux-without-u-boot) | Its driver model, environment, command shell, console, relocation, second card set-up, and most of its 390 KB on every start | 65 to 95 | Emulated start of the linked file, every fault case, then A |
| **Kernel core** | Memory, processes, file systems, scheduling | **Cut**: options, order and small patches on the maintained version | IPv6, connection tracking, media and network adapters move behind the menu. The start waits 18 ms while all page records are written | 28, and up to 18 | Guest with every driver number unchanged, then A |
| **Panel driver** (vendor, generic) | Two panel files, 145 commands, two 120 ms waits | Our driver for our two panels | The generic file format, ID reads, reset and set-up once the loader has done them | about 245 of light | [Below](#panel-1-and-2-the-panel-wakes-early) |
| **Display driver** (sun4i-drm) | One 720 x 480 screen, HDMI as an option | **Cut** | The reset at bind once the loader shows a picture. It binds 15 ms after the panel, not looked into yet | Light only | Picture on A, HDMI builds too |
| **Card driver** | One slot at 50 MHz, four lines | **Follow**. User data runs through it | Nothing found: Linux has the card at 155 ms, after the menu. The loader could pass on the card's state | None to the menu, a few ms to a game, risky | - |
| **Power chip driver** (AXP717) | Rails, battery, power key | Ours already in part: early probe | Done: that patch gave about 50 ms with others | none left known | - |
| **Pad driver** | Buttons and sticks | Ours already | It binds last, at 135 ms, and the menu needs it. Could bind earlier | a few ms | Input ready on A |
| **GPU driver** | Nothing before the first game | **Follow** | Could bind behind the menu. It takes about 5 ms beside other work, and a game must never wait for it | 0 to 5 | A game chosen before storage |
| **Early archive** (BusyBox, musl, fsck.fat, shell scripts) | Menu, mounts, FAT gate, release check, rescue keys | Native `/init`, the menu, both checks. fsck.fat stays the original | BusyBox and musl move to BIRD and are read only for repair and rescue | 15 to 28 | Every failure screen, L2+R2, a damaged card in the guest |
| **Hand-over** (switch_root, mounts) | Moves the mounts, starts PID 1 | Direct mounts by our `/init`, one step | The shell, the second look at each mount | Part of 290, unknown | Dot's marks on A |
| **bird-init** | PID 1, services | Ours already | Work no game needs before the "ready" mark | Part of 290 | Dot's marks on A |
| **Menu** | - | Ours already, 4.4 ms from `/init` | A shell before it, 2 to 3 ms, goes with the native `/init` | with the archive | A |

**Honest limits.** What owning can't change: the ROM (28 ms), live RAM training (22 ms), the card's speed (42 ms per MB)
and the panel's own 120 ms after it wakes. The kernel's bytes are the largest part left at the end, about 220 ms, so
**every 100 KB out of the kernel or the archive counts 4 ms**, more than most code we could rewrite.

### Starting Linux without U-Boot

**Can the first stage start Linux itself? It could, and it would be slower.** It runs from on-chip memory
without a data cache, in at most 40 KiB, and BL31 has to run before Linux anyway. Unpacking a 15 MB
kernel there would cost more than U-Boot does.

**Instead: [`bird-boot`](../kernel/bird-boot/README.md), our own second stage in U-Boot's place.** The first stage loads it to the same address and
BL31 enters it the same way, so neither changes. It is one program of 79 KB instead of 390, for one board:

1. Turn on the caches and count this start in the RTC word, as today's safe mode does.
2. Read `extlinux.conf`, the kernel, archive and device tree from BIRD with the controller writing to RAM, and unpack the kernel meanwhile.
   Our [reader and zstd overlap](../kernel/uboot-fast/jump/README.md) already do this inside U-Boot.
3. Wake the panel during that read, later show the picture.
4. Fix up the device tree (memory size, command line, archive address, our reports), clear the RTC word, jump.

**Where the time goes:** U-Boot's own start is 48 ms and choosing the release 18 ms (measured on C), of which about 5 remain.
Not reading its 390 KB saves about 14 ms with the controller writing to RAM and about 35 without. That is 65 to 95 in all (estimate).

| Question | Answer |
| --- | --- |
| **What chooses the build?** | The same `extlinux.conf` on BIRD, written by the same updater. `bird-boot` accepts exactly the form our tools write. Anything else goes to U-Boot |
| **What if it fails?** | **U-Boot stays on the card, behind it, and is only read when needed.** An unknown file layout, a read error, a bad zstd checksum or an unfinished last start loads U-Boot from its own place, and that start runs as today |
| **And if `bird-boot` hangs?** | The watchdog restarts, the RTC word says so, and the next start goes straight to U-Boot and its own safe mode |
| **Rescue with L2+R2?** | Unchanged. The early archive reads those keys, in Linux. Later `bird-boot` could read them too, so that rescue works with a broken kernel, which today it can't |
| **A build that starts Linux but not the menu?** | As today: the updater's "keep this version?" and L2+R2. Going back by itself after a failed start would be a new rule for the owner to decide |
| **Both memory types, both panels?** | Memory: the first stage's work, unchanged. Panel: named by the device tree on the card |
| **What does it cost us?** | A FAT reader, a card reader and a device tree writer of our own, all reading only our own files. Bugs there mean a slower start through U-Boot, unless the fallback itself is wrong. So the fallback is built and tested first |

### From the menu to storage and applications

**Where the time goes on A** (2026-12-23, from memory: build 15's early archive with the kernel and start-up of the build
after 16, medians of eight, ms after Linux starts):

| Step | From | To | What it waits for |
| --- | ---: | ---: | --- |
| Usable menu | | 130 | |
| Card found | | 147 | |
| File check of BIRD, though it is skipped | 150 | 206 | Reading the whole file table and every folder: 1.3 MB |
| BIRD mounted, release check | 210 | 351 | Lists and sizes 47, hashes 88 for about 1.7 MB in 70 files |
| SYSTEM, data partition, `/storage`, folders | 352 | 438 | `/storage`'s ext4 25, folders 25, the menu's answer 24 |
| Hand-over to SYSTEM's PID 1 | 438 | 619 | Not split in that run. Shell steps, the module folder's link, reading BusyBox, the loader, the C library and PID 1 from the card |
| PID 1, its mounts | 619 | 680 | `bird-mounts` 48 |
| `bird-ready` | 681 | 715 | About 20 small files on `/storage`, 2 ms of work |

The card gives 23.8 MB/s whatever we do ([SD_CARD](SD_CARD.md#the-bus-is-at-its-limit)), so every cut below is something
that is no longer read, or is read beside something else. **On main, installed nowhere, no time on a handheld yet:**

- **File check:** the seal has a map of the file table's used pages and only those are read, 76 to 117 KB instead of 540 to
  1,037 KB on host images made like BIRD. [What it can't see](../tools/system/early-fatseal.c) is a chain that nothing leads
  to, which costs free space and no file. The first start with it runs the full check once.
- **Release check:** the menu's background is half of the bytes. Its size is still checked at once, its digest by
  `bird-ready picture` when the start is over. A damaged one no longer stops the start: it is hidden and the menu draws
  its plain background. Every other file is checked as before, by both checks (902 damaged releases). Guest: accepted and hidden.
- **Hand-over:** [PID 1, `bird-ready` and `bird-dev`](../tools/system/alone.sh) are one file each, linked with musl. The first
  two no longer wait for the loader and the C library. The early archive also makes the module folder's link itself,
  so nothing of SYSTEM runs before PID 1. For the build after 18 [one program](NATIVE_EARLY_INIT.md#the-hand-over-in-one-program)
  does the whole hand-over.
- **The menu's answer:** the early menu now opens `/storage` itself while init does its next steps, and init waits for it only
  before the mount moves. Before, init moved the mount first and then stood still. The menu needs 1 ms (guest), the rest of
  the 24 was starting the script and asking. Also gone: the search for a ROCKNIX update file when the folder is empty, and a
  kernel log line about removable media, together seven programs started (counted in the script). A menu that never
  answers still leaves the watchdog armed. Our menu and `plain` pass [the frontend check](FRONTENDS.md#adding-one).
- **`bird-ready warm`** reads the settings files beside `bird-mounts`.

Next here: the marks of the hand-over from A, with `supervisor.sh`'s log kept, then the two lines above. Which step needs which, and what
could run side by side, is in [APPS_READY_PATH](APPS_READY_PATH.md).

### Panel 1 and 2: the panel wakes early

| Part | State | Still owed |
| --- | --- | --- |
| **Panel 1**, wake at driver start | [Patch](KERNEL_SPECIALIZATION.md#first-light), `panel_early=0`. **Emulated board**: [18 starts](../tools/cloud/README.md#boot-order-guest), both panels, the old order on the same kernel, shorter waits, a panel the loader woke, off and on again. The panel gets the same commands in each case and all 23 device numbers stay. The patch had been made against a newer ROCKNIX and did not apply to ours, which is fixed | Complete guest start passed, and [first starts on A](KERNEL_SPECIALIZATION.md#first-light): picture 13 ms sooner (n=5 each). Next on A `wake_ms` 120, 80, 40, 20, 5, then `light_ms` 60, 20, 0. The status line must show bits 0x10 and 0x04. Then the owner watches (P2b) |
| **Panel 2**, wake in the loader | [Source](../kernel/uboot-fast/panel/README.md), in no loader. **Emulated board**: the real U-Boot proper wakes both panels while it reads the kernel, and Linux takes them over without a reset. With an old kernel or in safe mode everything runs as today | From memory on A. It moves into `bird-boot` with step 3 |

Panel 2 needs no shorter wait: the kernel read alone is longer than the panel's 120 ms.

### What build 15 brought

Installed on A and C on 2026-12-23. Warm restarts, idle menu, n=6 each, median:

| | A | C | Before |
| --- | ---: | ---: | ---: |
| Counter start to usable menu | not measured | 970 ms (960–980) | 1056 on C, build 12 |
| Menu, kernel time | 139.5 ms (138–141) | 139.5 (138–143) | 141 on C, build 13 |
| Storage ready, kernel time | 430.5 ms (424–438) | 420.5 (419–424) | 550 on C, build 13 |
| Applications ready, kernel time | 785 ms (780–850) | 815 (780–860) | 1530 on C, build 13 |

`fsck.fat skipped` on every start after the first, so the FAT gate works on both.

**What bird-init starts, and when.** One start each, from bird-init's own log:
ms since **final PID 1's** entry, "start–end", only the start for what keeps
running. The installed Build 15 source sets `boot_ns = now()` in
[bird-init.c](../tools/system/bird-init.c), and `say()` subtracts it from
CLOCK_MONOTONIC. These are not kernel-start times. Build 15's columns are
its first start after the update, distinct from the six warm restarts above.
Neither this origin nor these specific sessions can be mixed with the
warm-series menu, storage, or application medians.

| | Build 13, A | Build 15, A | Build 15, C |
| --- | ---: | ---: | ---: |
| `bird-mounts` | 13–56 | 13–50 | 13–57 |
| `bird-dev` | 13–22 | 13–22 | 13–26 |
| `seatd` | 14 | 14 | 13 |
| `bird-dev-watch` | 22 | 22 | 26 |
| `input` | 23 | 23 | 27 |
| `pipewire` | 57 | 51 | 58 |
| `rocknix-automount` | 57–134 | 51–107 | 58–119 |
| `powerstate` | 135 | 108 | 121 |
| `essway` | 135 | 108 | 122 |
| `bird-prepare-profiles` | 136–471 | 108–166 | 122–175 |
| `systemd-udevd` | 224 | 152 | 163 |
| `rocknix-autostart` | 471–830 | 166–262 | 175–223 |
| `bird-usb-link` | 828–932 | 260–808 | 220–776 |
| `bird-hwdb` | 831–836 | 262–267 | 223–228 |
| `bird-coldplug` | 836–1474 | 268–984 | 229–985 |
| `bird-usb-dhcp` | 926 | 803 | 769 |
| `bird-usb-sshd` | 930 | 806 | 774 |
| `bird-readahead` | 1475–1914 | 985–1501 | 986–1458 |
| `bird-crashlog` | 1475–1496 | 985–1024 | 986–1012 |
| `bird-bluetooth` | 1476–1483 | 986–997 | 987–995 |

**On main for the build after 16** (passed the complete guest start and six starts from memory on A): `rocknix-automount` becomes a check in `bird-ready`
instead of a shell script and no longer waits for `bird-mounts`. `bird-prepare-profiles` and
`rocknix-autostart` become one process, `bird-ready start`. In the table for A, applications are ready
at the end of a chain of 13–50, 51–107, 108–166 and 166–262. The second link leaves the chain and the last two
lose one program start and one reading of every file. On A 750 ms instead of 780 (n=6 each), less than estimated, because the earlier services and the mounts then read the card at the same time; [with the kernel's two changes](KERNEL_SPECIALIZATION.md#random-numbers-before-pid-1) 715. `/var/log/boot.log` then has
the time of each step.
The same branch takes the CPU and GPU defaults out of `bird-powerstate`. It wrote `ondemand` in the
middle of this chain (when exactly was never measured), and could overwrite the owner's choice when it was late.
Linux starts with the `performance` governor, and `bird-ready` sets the final policy once.

The wait for the start-up scripts (`rocknix-autostart`) is what went. The USB link now
starts earlier and waits longer for its controller, beside everything else.

#### Re-measure step 4 before moving any work (cloud source/host)

Build 15's reported median endpoints leave 291 ms (A) / 281 ms (C) from
menu to storage, and 354.5 / 394.5 ms from storage to application ready,
as **differences of medians only**. These are not medians of the
same-boot intervals and neither measures the first content frame.
The service table supports internal spans only: preparation took 58/53 ms
on A/C, autostart 96/48 ms, coldplug 716/756 ms. Coldplug and readahead
are not prerequisites of the native Game Boy runner's
[contracts](../tools/system/bird-run.h); advancing them speculatively
would repeat the rejected competing-read warmup. The existing overlay
fast path remains selected; no service, read-ahead, file ordering or
runtime default was changed here.

The merged instrumentation buffers nine absolute CLOCK_BOOTTIME marks
from final PID1 entry to initial scheduling and emits them after schedule.
The updated [bird-bench.py](../bird-bench.py) optionally reads the current
`/run/bird/log/init` and emits only numeric timing fields, no raw log.
`native_init_*_boottime` is the absolute mark (ms); `*_since_prior` is
the delta between consecutive recorded payloads (ms), not their
print-time prefixes. A single exact PID1 banner and all nine ordered
marks are required. Native service `*_start_pid1_relative` and
`*_exit_pid1_relative` use the service log's monotonic offset; `*_duration`
uses the actual logged duration, not subtraction of rounded log stamps.
Incomplete, failed, stopped or multiply started services are omitted.
Older logs can still supply complete service timings without marks.
The report keeps optional fields only when every valid boot in a series
has them. It computes intervals before summarizing, within each boot.
`readiness_menu_to_storage` and `readiness_storage_to_application`
use the menu's ms and the file's whole centiseconds. When the precise
publication stamps agree with the files, `readiness_*_to_application_publish`
gives separate intervals from the menu, storage, native PID 1 entry
and profile publication. The report never fills a missing precise
time with a rounded one.

**Keep the two clocks separate.** `init_disk_checks_to_switch_root`
stays on the kernel log clock. `readiness_menu_to_native_init` and
the intervals to publication stay on the boot clock. The older
`native_init_switch_root_to_main_entry` is a raw difference across
those clocks. Their origins can differ even on a boot with no suspend.
It can understate a positive interval or be absent because the
timestamps look reversed. Do not use it to price the handover.
See [the breakdown](APPS_READY_PATH.md#the-line-today).

On the Mac, after the complete source-built guest acceptance for the
exact marked build (both profiles), collect on A in the same lid/power,
card, loader, clock, profile, save and game conditions. Build 15 itself
does not carry the merged nine native marks; use Build 15 as the
comparison control, and use the marked build to locate the remaining
step. Preserve each boot/manifest identity and use separate output
directories. For the unsuspended idle-menu warm series:

```sh
./bird-bench.py boot -n 6 --clock --settle 15 --out kernel/work/bench/build15-warm
./bird-bench.py report --navigate-ms 0 kernel/work/bench/build15-warm/boot.jsonl
./bird-bench.py boot -n 6 --clock --settle 15 --out kernel/work/bench/marked-warm
./bird-bench.py report --navigate-ms 0 kernel/work/bench/build15-warm/boot.jsonl kernel/work/bench/marked-warm/boot.jsonl
./bird-bench.py report --navigate-ms 2000 kernel/work/bench/marked-warm/boot.jsonl
```

The two `boot` commands are separate builds, not consecutive changes
to one running image. The navigate estimates are readiness waits, not
launch times. Separately repeat the same legitimate Game Boy title on
fresh restarts: first selection as soon as the usable menu arrives
(including pending storage), then another arm with selection at a fixed
delay after both readiness gates. Record actual selection delay, first
picture and sound, input and save/load/exit correctness. Use the existing
[boot-to-direct-KMS journey](../tools/a53/README.md#boot-to-direct-kms-and-back)
observer to join each launch to a same-boot `boot-sample --clock` capture
after the run; no repeated launch is cold. Report:

```sh
python3 -B tools/a53/tune.py journey --boots boot.jsonl --launches launches.jsonl
```

Choose a single candidate only if that interval actually dominates:
the marked handoff split (`init_mount_moves`, `init_overlays_call`,
`init_overlays_to_switch_root` and switch-root-to-main), profile/application
coverage, or first-game cold reads. If the latter, inspect the current
source-built client inventory (path, size, hash and links), then actual
read order and block attribution in the exact SYSTEM on the Mac. Distinguish
file aliases and reads from surviving mappings; keep profiles, udev's
early users and the core's own configuration needed by first use.
Compare any new sort placement on the same complete fixture and both
first and repeat launch, including the menu, storage, application,
recoverability and save correctness. No runtime timing was measured
in this cloud pass and no canonical fixture is available here.

| Part | Proven, and how | Still owed |
| --- | --- | --- |
| **zstd kernel** | **On A, from memory**: menu 90 ms sooner, 5 starts each | Counter time on A |
| **FAT gate** | **Host**: 84 checks with the real fsck.fat. **Guest**: complete start. An unchanged card costs 2,680 sectors, a changed one 4,760, the full check alone 4,216. **A and C**: skipped on later starts | Nothing |
| **Release check** | **Host**: 867 damaged releases, same result as the shell. **Guest**: hashing in the kernel on arm64. **A and C**: part of the times above | Its own share |

To take one out of a build: install `Image.lz4` instead of `Image.zst` in card.py, link `fsck.vfat` to `fsck.fat`
in early.sh, or leave `bird-release-verify` out of the early archive's worker list.

### Modules in the smaller kernel

**Written on 2026-12-26 as [`on_demand`](KERNEL_SPECIALIZATION.md#bytes-before-the-menu), off.** The table is the older study. It was paused for the
[split by function](KERNEL_SPLIT.md#the-finer-split), after which this set is worth about 1 ms.

Changed from the recipe's configuration, giving 5,248,893 bytes. "Who" comes
from reading our source and is not a trace.

| Setting | Who needs it, and when | State |
| --- | --- | --- |
| `IPV6=m` | NetworkManager profiles ask for automatic IPv6 (bird-network.sh). After Wi-Fi is switched on | Must load before the network starts |
| `NF_CONNTRACK=m`, and with it NAT and the matching xt modules | No user found in tools/, kernel/rocknix/ or docs/ | Check on a unit with Wi-Fi and with the USB link |
| `FUSE_FS=m` | Not settled. units.sh only says its control filesystem is unused | Search SYSTEM and PortMaster for users before choosing |
| `MEDIA_SUPPORT=m` | The video decoder experiment, when a film starts | Fits a module |
| `PHYLIB=m`, `MDIO_*`, `FIXED_PHY` | No Ethernet port. USB adapters, when plugged in | Fits a module |
| `EXT2_FS` off, `EXT4_USE_FOR_EXT2=y` | ext4 takes over old ext2 cards | No loss expected |
| `BPF_SYSCALL` off | No user found. systemd used it, bird-init does not | Check SYSTEM's programs |

Must stay built in: overlayfs (bird-init mounts overlays before applications),
HDMI unless the HDMI-off device tree is used, sound, GPU and the USB link
(fixed device numbers and the developer link).

### Panel 3: the loader shows the menu's background

* Once the panel is awake, the loader sets up the display engine, the timing
  controller and the backlight directly (about 8 KB of code) and shows the
  launcher's own background. It reads the picture as a separate zstd file
  (349 KB) from BIRD and passes the decoded one to Linux in reserved memory.
* The picture leaves the early archive, where it is 48% of the bytes. The
  launcher takes it over through the existing `BIRD_REUSE_UBOOT_FRAME` contract.
* Linux gets three patches, off by default: the panel driver keeps the panel,
  the display driver does not reset the engine at bind and keeps the same
  clock, and the first framebuffer starts from the loader's picture.
* Estimates on C from the counter: light with the background near 0.63 s
  (today 1.2 to 1.3), usable menu unchanged near 1.07. Always report both, and
  never call the first one "booted".
* Open: about 8 ms of set-up that must not reach the menu. Hide it in waits the
  loader already has or run it on a second core. If neither works, the smallest
  cost goes to the owner as a choice.
* Any failure falls back to the start without a picture. The device tree picks
  the panel, never a guess. The installed loader and kernel must each work with
  the other's new version.
* Waking the panel in the first stage could give 0.53 s. A note, not a plan.
