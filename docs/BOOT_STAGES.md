# Every boot stage, questioned

**An investigation, 2026-12-22, with some of it built since. Nothing here is
installed. What is in the next build and what comes after it:
[next boot work](#next-boot-work).** dani asked
for every stage from power-on to the menu to be judged as necessary, movable or
removable, after PaperPlane, another H700 system, claimed a start in 1.3 s
without an initramfs. This page collects numbers that other pages own and adds
the verdicts. Each number says where it comes from:

* **Measured**: on a handheld, with unit, build and n.
* **Guest**: an emulated board. Shows order and function, not device time.
* **Estimate**: counted work times an assumed rate, or read from source.

## Answer in short

1. **By its own clock birdOS already starts faster than PaperPlane claims.**
   A restart of C reaches a usable menu 1067 ms after the ARM counter starts
   (measured, build 13, n=12). A power-on of B took 1090 ms (measured, n=5, an
   older system). PaperPlane states under 1.6 s from the start of the boot ROM.
2. **That comparison is not yet fair, because our mark is not light.** The menu
   is drawn into screen memory at 140 ms of kernel time, but the panel driver
   then waits 120 ms twice. The first visible menu is probably near 1.3 s after
   the counter starts on a restart (estimate, never filmed). This is the largest
   wait in the whole start that does no work.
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

## PaperPlane: what could be checked

Its site, [paperplane.gg](https://paperplane.gg/), states: "Under 1.3 s from
power LED to menu, under 1.6 s from boot ROM start. Measured on an RG SP."
U-Boot 2026.01, mainline Linux 7.2, no service manager, a native menu under
1 MB, Wi-Fi and other services after the menu.

Its source was not public on the morning of 2026-12-22 and was later that day.
[PAPERPLANE_BOOT](PAPERPLANE_BOOT.md) reads it: its panel lights inside the
kernel, before `/init`, and its menu starts from the system partition. First
light is about level with ours (estimate, nobody filmed either). A game can probably start sooner, because nothing
runs between the card and the menu. The items worth taking are ranked there.

dani allowed a run on A if an image turns up. The supervisor's notes for that
are in the project thread: start it from memory with
[birdjump](../kernel/uboot-fast/jump/README.md), time it from the same origin as
birdOS on the same unit, and say that a jump skips the ROM and first stage.

## The stages today

Restarts of C on build 13, measured on 2026-12-22, n=12 for the loader and the
bold marks and n=6 for marks read from the kernel log
([table and log](../kernel/boot-logs/README.md#build-13-on-c-stage-by-stage)).
"Counter" is the ARM counter, which starts when the SoC leaves reset. Where a
row is from another unit or is an estimate, it says so.

| # | Stage | Time | Needed? |
| ---: | --- | ---: | --- |
| 0 | Power key held until the SoC leaves reset | unknown, in no log | The power chip's key time is a setting. **Measure first** |
| 1 | Boot ROM: finds the card at 400 kHz, reads the 40 KiB first stage | inside row 5 | Yes. It is in the chip |
| 2 | First stage: clocks, rails, RAM type, geometry and read calibration | inside row 5 | Yes, live at every start (dani's rule) |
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
| 19 | Hand-over to SYSTEM (0.29 s of it, [unexplained](PAPERPLANE_BOOT.md#2-ready-for-a-game)), start-up scripts, sound chip (270 ms beside them), device replay | 985 ms | [bird-ready](BASELINE.md#fixed-hardware-that-start-up-still-checks) replaces 0.5 s of scripts with 0.024 s, isolated on C. In source |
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

So PaperPlane's choice is reasonable for a menu that lives on the card, and for
us it would be worth nearly nothing. It would cost the menu that draws before
the card is found and with a card Linux cannot read, which is also where the
recovery keys are sampled.

**The better cut is the archive's size.** It is 816 KB because it also carries
BusyBox, a C library, `fsck.fat` and the checking tools. The menu and a small
native `/init` that mounts the card itself would be a fraction of that. Each
100 KB less is 4.2 ms: **15 to 25 ms** if the tools move to BIRD or SYSTEM and
are fetched only when a check has to run (estimate, no build).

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

Proper is not necessary in principle. The first stage could load Linux itself
(SPL-to-Linux, [P5](BOOT_CONTRACT.md#p5-direct-spl-to-linux-boot-proposed-owner-review)).
What it would save is proper's own start and the selector, 66 ms measured on C,
and the loading of proper's 390 KB, an unknown share of row 5.

But today proper is the only part that reads the card well. The first stage
runs without caches and moves card data with the CPU. Reading an 8 MB kernel
that way would cost far more than proper does. So removing proper means writing
a new first stage with caches, the card controller's own data transfer, the
zstd decoder, safe mode and the choice of release. That is the largest and
riskiest change on this page, it needs dani at a unit, and it belongs to the
[loader review](BOOT_CONTRACT.md#pre-release-architecture-pass-deferred).

The cheap step in that direction is already proposed:
[fit-direct](LOADER_START.md) removes the byte copy in row 3 with the first
stage unchanged.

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
| 5 | **fit-direct loader**: no byte copy in the first stage | 55 to 125 ms | Estimate. Built on the Mac, emulated | Medium. A loader write | No. Needs dani at B | Loader |
| 6 | **Small early archive**: the menu and a native `/init`, tools fetched from the card when needed | 15 to 25 ms | Estimate from 42 ms per MB, measured | Medium. Recovery and card mode start from this archive | Guest yes. C for time | Early archive |
| 7 | **Menu as `/init`**, with the rest as its child | 2 to 3 ms | Estimate from the 4.4 ms measured | Low to medium. Recovery keys are read in that script | Guest yes | Early archive. Do it with 6 |
| 8 | **A fixed boot record instead of `extlinux.conf`** | 5 to 15 ms | Estimate from the 18 ms measured | Medium | No | Loader, updater |
| 9 | **First stage with caches and the controller moving card data** | unknown until row 5 is split. It is the largest stage, so possibly the largest gain | Source only | High | No | Loader |
| 10 | **No U-Boot proper** | 66 ms measured (rows 6 and 7), and its own loading, after 9 | Estimate | Highest | No | Loader |

### To the first game after a start

| # | Change | Expected gain | Evidence | Risk | Without a person? | Touches |
| ---: | --- | ---: | --- | --- | --- | --- |
| G1 | **bird-ready and the short device replay** | about 0.45 s | Measured isolated on C | Low. On main already | Yes | Final build |
| G2 | **File check of BIRD only when its tables or folders changed.** `fsck.vfat` compares a digest of what the check reads with a seal from the last clean check ([early-fatseal.c](../tools/system/early-fatseal.c)) | about 90 ms of the 122 | Estimate: one 520 KB read instead of both tables. Host test with the real `fsck.fat`, 73 checks. In the next build | Low to medium. Any change, unclean stop or unknown layout runs the full check | Guest yes | Early `/init` |
| G3 | **Release check beside the mounts, not before them** | small | The check already runs beside the DATA mount, and its hashing mostly reads `bird/` files that are used straight after. Little is left to overlap | Medium. A failed check must still stop before anything runs from SYSTEM | Guest yes. C for time | Early `/init` |
| G4 | **Release check in one native process** ([bird-release-verify.c](../kernel/rocknix/stock-root/bird-release-verify.c)) in front of the shell checks, which still decide every failure | about 45 ms | Estimate from the 51 ms of shell, awk and stat measured on C. Host test: 867 damaged releases, never accepts what the shell refuses. In the next build | Low | Guest yes | Early `/init` |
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

## What should be measured before building anything

1. **Row 14, filmed once**: a phone at 240 frames a second on a power-on, from
   key press to the first lit menu. It gives row 0 too. This one clip decides
   whether proposals 3 and 4 are the most valuable on the page or not. It needs
   dani for a minute ([check 6b](HANDHELD_CHECKS.md#what-needs-a-person)).
2. **Row 5 split.** Done for PaperPlane's loader on B, 169 ms against our 372
   ([steps](PAPERPLANE_BOOT.md#their-first-stage-step-by-step)), not for ours. One traced start with early timestamps in the first stage
   (a lab loader, so with dani's approval), or the same over FEL without a card
   write once the [FEL tools](FEL.md) have had their device check.
3. **The kernel's size by part.** A cloud build with each candidate group as
   modules gives proposal 2 real bytes before anyone designs the loading.

## The other way to skip stages

Not starting at all skips every row. [Deep sleep](DEEP_SLEEP.md) keeps RAM
powered and returns without the kernel read, the driver set-up or the menu's
start. It is a separate piece of work with its own decisions, and it does not
replace a fast power-on: a flat battery and an update still end in one.

## Next boot work

On main since 2026-12-23. The first three are **in the next build**, installed
on no unit. The rest is saved here, in no build, and is the first work after it.
Each part passes a complete guest start (the real SYSTEM, bird-init, storage and
the USB link) before a unit. No loader goes on a card until dani approves that
exact file.

| Part | State | Proven, and how | Still owed |
| --- | --- | --- | --- |
| **zstd kernel** (1) | In the next build | **On A, from memory**: menu 90 ms sooner, 5 starts each. Guest: 108 cases with the installed loader | A start from the card. KERNEL must be in one piece there, else the start loses about 190 ms: the updater places it and reports `kernel_pieces` |
| **FAT gate** (G2) | In the next build | **Host**: 65 checks with the real fsck.fat. **Guest**: passes the complete start. An unchanged card costs 2,680 sectors (2,048 of them the table), a changed one 4,760, the full check alone 4,216. Linux reads 2 MiB for one 1 MiB request, so the gate reads tables in 128 KiB pieces and folders without read-ahead | Time on a unit |
| **Release check** (G4) | In the next build | **Host**: 867 damaged releases, same result as the shell. **Guest**: the device build on an Ubuntu 6.8 arm64 kernel, hashing in the kernel (AF_ALG), accepts an intact release and refuses five damaged ones. Without AF_ALG it leaves the decision to the shell | The complete guest start. Time on a unit |
| **Panel 1**, wake at driver start (3) | Patch, `panel_early=0` | Compiles | On A, five starts each with `early_wake=0` and `1`, then `wake_ms` 120, 80, 40, 20, 5, then `light_ms` 60, 20, 0. The status line must show bits 0x10 and 0x04. Then dani watches ([P2b](HANDHELD_CHECKS.md)) |
| **Panel 2**, loader wake (4) | [Source](../kernel/uboot-fast/panel/README.md), in no loader | **Host model** of the panel's bus, compiles into the loader | Card replay with the patch, a start on the emulated board, from memory on A. After Panel 1 |
| **Panel 3**, loader picture | [Design](#panel-3-the-loader-shows-the-menus-background) | Nothing | All of it, after Panel 2 |
| **Smaller kernel** (2) | [Module list](#modules-in-the-smaller-kernel), not in the recipe | **Size only**, cloud GCC build | The open rows, then a guest start with a game, Wi-Fi and USB |
| **Small early archive** (6, 7), **first stage** (9) | Not started | | One combined loader (fit-direct, Panel 2, and 3 if ready) saves dani a session |

To take one of the first three out of a build: install `Image.lz4` instead of
`Image.zst` in card.py, link `fsck.vfat` to `fsck.fat` in early.sh, or leave
`bird-release-verify` out of the early archive's worker list.

[PaperPlane's start set](PAPERPLANE_BOOT.md#worth-taking-ranked) has more
candidates. Its item 1 (check FAT only when its dirty bit is set) misses writes
by a computer that clear the bit, which the FAT gate notices.

### Modules in the smaller kernel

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
  cost goes to dani as a choice.
* Any failure falls back to the start without a picture. The device tree picks
  the panel, never a guess. The installed loader and kernel must each work with
  the other's new version.
* Waking the panel in the first stage could give 0.53 s. A note, not a plan.
