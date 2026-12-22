# Every boot stage, questioned

**An investigation, 2026-12-22. Nothing here is built or installed.** dani asked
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

**A claim we could not check.** On 2026-12-22 its source repositories and every
image link on the site returned "not found". Only the website's repository is
public. Its update index names a loader `ppslot` and one 163 MB update file per
model. Its troubleshooting page says the card is checked only after an unclean
power-off. Nothing public says how it starts without an initramfs, or whether
"menu" means a picture on the panel.

What "no initramfs" most likely means: the kernel mounts the system partition
itself and starts the menu from it. That fits a menu that needs themes and box
art from the card. It saves one file read in the loader and one unpack. It
means the menu cannot draw before the kernel has found the card.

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
| 12 | Linux: clock start to `/init` | 136 ms | 30 to 45 ms is drivers waiting for the power chip ([boot-order.patch](KERNEL_SPECIALIZATION.md#kernel-entry-to-init), guest). Network, pty, loop and perf set-up, about 12 ms in an [older profile](../kernel/boot-logs/initcall-report-20261212-prescan.md), serve nothing before the menu. The GPU driver starts here too |
| 13 | `/init` script, `bird-early.sh`, menu program, input, first frame in memory | 4.4 ms | Yes. A shell before the menu is not, worth 2 to 3 ms |
| | **Usable menu in memory** | **1067 ms** from the counter (1041 to 1091). Kernel time 140 ms | |
| 14 | Panel: reset, commands, wait 120 ms, picture on, wait 120 ms | about 250 ms from the first mode switch, so the picture near **1.3 s** from the counter. Estimate from the driver source. **Never filmed** | **One wait of 115 ms is not needed at all. The rest could run during row 8** |
| 15 | Linux finds the card, a fourth set-up | at 155 ms of kernel time | Yes. Fixed waits of 18 ms are not (same patch as row 12) |
| 16 | Full file check of BIRD (`fsck.fat`) | 122 ms | **Not at every start.** See [after the menu](#after-the-menu-what-a-game-waits-for) |
| 17 | Release check: 43 ms of set-up and inventory, 9 ms of sizes, 82 ms of hashes | 139 ms | The verification is needed. Its place in the queue is not |
| 18 | Mounts SYSTEM (20 ms) and the storage volume (102 ms) | 122 ms | Yes. The 102 ms deserve a look: the volume reports "not properly unmounted" in this log |
| | **Storage ready** | 550 ms of kernel time, 1476 ms from the counter | |
| 19 | Start-up scripts, sound chip (270 ms beside them), device replay | 985 ms | [bird-ready](BASELINE.md#fixed-hardware-that-start-up-still-checks) replaces 0.5 s of scripts with 0.024 s, isolated on C. In source |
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
| File check of BIRD | 122 ms | BIRD is written only by the updater and by card mode. A full check at every start repairs what nothing has touched. **Run it only when the volume is marked dirty, after card mode and after an update.** PaperPlane's site describes the same rule. Before that, decide which writers can leave damage that the dirty mark does not show: macOS can, and card mode already has [its own check](../launcher/bird-fat-check.c) |
| Release check, set-up and inventory | 43 ms | Not verification. Shell and small file work, the kind bird-ready removed elsewhere |
| Release check, sizes and hashes | 91 ms | **Keep the check, change its place.** It verifies files that have already started this system, so it can protect the next start, not this one. It could run beside the SYSTEM and storage mounts on another CPU, with the same stop if it fails. What exactly it hashes in 82 ms should be read first: 8.9 MB from the card would take far longer |
| Storage volume mount | 102 ms | Find out why. If every start mounts a volume that was not closed cleanly, shutdown is leaving work for the next start |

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
| 1 | **zstd kernel.** The loader on A, B and C already decodes it | **about 90 ms** | Measured: 94 ms on B in the harness, n=8, older kernel. Estimate for today's: 8.09 MB to about 6 MB | Low. The harness can start the exact file from memory first | **Yes** | The kernel file and the updater's size limit. No loader write |
| 2 | **Kernel carries only what the menu and the card need.** GPU, sound, USB, HID, HDMI, IPv6, packet filters, FUSE, media, perf and BPF become modules that bird-init loads behind the menu | 60 to 120 ms, plus about 10 ms of driver set-up | Estimate: 1,493 options are built in and 96 are modules. Each MB less is 42 ms | Medium. A game needs those modules, so "a game can start" must not get later. USB access for development must still come up | Guest for function. C for time | Kernel config, bird-init, SYSTEM |
| 3 | **One panel wait instead of two** (`panel_light=1`) | **115 ms sooner light**, at every start and every panel switch | Estimate from source. Patch exists, compiles, never run | Low for function. A white flash or a fade-in is possible | **No: it needs eyes or a camera** | Kernel patch |
| 4 | **Start the panel in the loader, during the kernel read.** Linux takes over a running panel | up to 245 ms sooner light | Estimate | High. New loader, and a driver that must not reset the panel | No | Loader, kernel |
| 5 | **fit-direct loader**: no byte copy in the first stage | 55 to 125 ms | Estimate. Built on the Mac, emulated | Medium. A loader write | No. Needs dani at B | Loader |
| 6 | **boot-order patch**: power chip early, shorter first card waits | 30 to 45 ms to the menu, 18 ms more to storage | Guest: `/init` 16% earlier, n=10. Estimate for the device | Medium. Device numbers are a contract, and the guest check holds them | Guest yes. C for time | Kernel patch |
| 7 | **Small early archive**: the menu and a native `/init`, tools fetched from the card when needed | 15 to 25 ms | Estimate from 42 ms per MB, measured | Medium. Recovery and card mode start from this archive | Guest yes. C for time | Early archive |
| 8 | **Menu as `/init`**, with the rest as its child | 2 to 3 ms | Estimate from the 4.4 ms measured | Low to medium. Recovery keys are read in that script | Guest yes | Early archive. Do it with 7 |
| 9 | **A fixed boot record instead of `extlinux.conf`** | 5 to 15 ms | Estimate from the 18 ms measured | Medium | No | Loader, updater |
| 10 | **First stage with caches and the controller moving card data** | unknown until row 5 is split. It is the largest stage, so possibly the largest gain | Source only | High | No | Loader |
| 11 | **No U-Boot proper** | 66 ms measured (rows 6 and 7), and its own loading, after 10 | Estimate | Highest | No | Loader |

### To the first game after a start

| # | Change | Expected gain | Evidence | Risk | Without a person? | Touches |
| ---: | --- | ---: | --- | --- | --- | --- |
| G1 | **bird-ready and the short device replay** | about 0.45 s | Measured isolated on C | Low. On main already | Yes | Final build |
| G2 | **File check of BIRD only when needed** | 122 ms | Measured cost on C. The gate is a proposal | Medium. Settle first which writers can damage BIRD without the dirty mark | Guest yes | Early `/init` |
| G3 | **Release check beside the mounts, not before them** | up to 91 ms | Measured cost on C. The overlap is an estimate: both use the card | Medium. A failed check must still stop before anything runs from SYSTEM | Guest yes. C for time | Early `/init` |
| G4 | **Release check's set-up in native code** | up to about 40 ms | Measured cost on C | Low | Guest yes | Early `/init` |
| G5 | **Storage volume mount**: find the 102 ms | unknown | Measured cost, cause not looked at | | Yes, read-only on C | Shutdown or mount |

If 1, 2 and 6 all held their estimates, the menu in memory would come at about
0.85 s after the counter on C. Adding 3 would put the first light near 0.95 s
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
2. **Row 5 split.** One traced start with early timestamps in the first stage
   (a lab loader, so with dani's approval), or the same over FEL without a card
   write once the [FEL tools](FEL.md) have had their device check.
3. **The kernel's size by part.** A cloud build with each candidate group as
   modules gives proposal 2 real bytes before anyone designs the loading.

## The other way to skip stages

Not starting at all skips every row. [Deep sleep](DEEP_SLEEP.md) keeps RAM
powered and returns without the kernel read, the driver set-up or the menu's
start. It is a separate piece of work with its own decisions, and it does not
replace a fast power-on: a flat battery and an update still end in one.
