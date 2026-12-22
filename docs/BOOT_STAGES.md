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
   A restart of C reaches a usable menu 1056 ms after the ARM counter starts
   (measured, build 12, n=6). A power-on of B took 1090 ms (measured, n=5, an
   older system). PaperPlane states under 1.6 s from the start of the boot ROM.
2. **That comparison is not yet fair, because our mark is not light.** The menu
   is drawn into screen memory at 141 ms of kernel time, but the panel driver
   then waits 120 ms twice. The first visible menu is probably near 1.3 s after
   the counter starts on a restart (estimate, never filmed). This is the largest
   wait in the whole start that does no work.
3. **The initramfs is not our problem. It is why our menu is early.** It costs
   about 19 ms to read. It lets the menu draw 90 ms before Linux has even found
   the card. Removing it would make the menu later, not sooner.
4. **The largest real stage is reading the kernel from the card**, about 350 to
   430 ms of the 1056. The card bus is at its limit, so only fewer bytes help.
5. **The second largest is everything before U-Boot proper**, 372 ms on a
   restart and 492 ms on a power-on, which has never been split.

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

Restart of C on build 12 or 13 unless the row says otherwise. "Counter" is the
ARM counter, which starts when the SoC leaves reset. The loader rows are from B,
because only B has detailed loader records, and B's loader stages are about
100 ms shorter in total than C's (Linux starts at 817 ms on B and about 915 ms
on C). The cause of that difference is open.

| # | Stage | Time | Source | Needed? |
| ---: | --- | ---: | --- | --- |
| 0 | Power key held until the SoC leaves reset | unknown | Never measured. Not in any log | The power chip's key time is a setting. **Measure first** |
| 1 | Boot ROM: finds the card at 400 kHz, reads the 40 KiB first stage | inside row 5 | | Yes. It is in the chip |
| 2 | First stage: clocks, rails, RAM type, geometry and read calibration | inside row 5 | | Yes, live at every start (dani's rule) |
| 3 | First stage: sets the card up again, reads 433 KB with the CPU moving each word, then copies 431 KB one byte at a time, without caches | inside row 5. The copy alone 60 to 128 ms | Estimate, [LOADER_START](LOADER_START.md) | **The reading is needed, the copy is not** |
| 4 | BL31 (secure firmware) | inside row 5 | | Yes: it brings up the other CPUs and cuts power at shutdown |
| 5 | **Rows 1 to 4 and the first lines of U-Boot proper together** | **372 ms** restart (n=60), **492 ms** power-on (n=5) | Measured on B, [LPDDR3](LPDDR3.md) | Never split. The 120 ms extra on a power-on is unexplained |
| 6 | U-Boot proper: its own start, to the main loop | 48 ms | Measured on B in the harness, older loader | **Not in principle.** See [U-Boot proper](#u-boot-proper) |
| 7 | Sets the card up a third time, reads `extlinux.conf` | 19 ms, of which 2.65 ms is reading | Measured on B, [harness](../kernel/uboot-fast/jump/README.md#time-outside-file-reads) | The choice of release is needed. A text file and a directory walk are not |
| 8 | **Reads the kernel**, LZ4, decoding while it reads | about 42 ms per MB: **350 ms** for today's 8.4 MB, 430 ms for the 10.2 MB one that was timed | Measured rate on B. Today's size from the Mac build | **Yes, but not this many bytes** |
| 9 | Reads the early archive | 19 ms for 445 KB | Measured on B, harness | Yes. See [the initramfs](#the-initramfs) |
| 10 | Reads the device tree, patches it, jumps | about 10 ms | Measured on B (rest of the 78 ms outside reads) | Yes |
| 11 | Linux before its clock starts: page records for 2 GB | 28 ms. It was 84 ms before the set-up was deferred | Measured on B, n=1 and 5, [harness](../kernel/uboot-fast/jump/README.md#the-kernel-before-its-clock-starts). C's log confirms the deferred set-up is installed | Done. The rest (20 ms) now runs on four CPUs beside the drivers |
| 12 | Linux: clock start to `/init` | about 135 ms | Measured on C as part of the 141 | 30 to 45 ms is drivers waiting for the power chip, [boot-order.patch](KERNEL_SPECIALIZATION.md#kernel-entry-to-init). Network, pty, loop and perf set-up (about 12 ms) serve nothing before the menu |
| 13 | `/init` script, `bird-early.sh`, menu program, first frame in memory | about 6 ms | Measured on C ([BASELINE](BASELINE.md)) | Yes. A shell before the menu is not, worth 2 to 3 ms |
| | **Usable menu in memory** | **1056 ms** from the counter (1024 to 1081, n=6). Kernel time 141 ms | Measured on C | |
| 14 | Panel: reset, commands, wait 120 ms, picture on, wait 120 ms | about 250 ms after `/init`, so the picture near **1.3 s** | Estimate from the driver source and C's log. **Never filmed** | **One wait of 115 ms is not needed at all. The rest could run during row 8** |
| 15 | Linux finds the card, a fourth set-up | at 231 ms of kernel time | Measured on C, [log](../kernel/boot-logs/dmesg-C.txt) | Yes. 18 ms of fixed waits are not (same patch as row 12) |
| 16 | Full file check of BIRD | 114 to 123 ms | Measured on C | **Not at every start** |
| 17 | Release check: hashes of the boot files | 83 ms | Measured on C | Yes, it is the verification |
| | **Storage ready** | 550 ms of kernel time (n=6) | Measured on C, build 13 | |
| 18 | Start-up scripts, sound chip (270 ms beside them), device replay | about 1 s | Measured on C | [bird-ready](BASELINE.md#fixed-hardware-that-start-up-still-checks) replaces 0.5 s of scripts with 0.024 s, isolated on C. In source |
| | **A game can start** | 1530 ms of kernel time (n=6) | Measured on C, build 13 | |

Rows 5 to 11 are about 915 ms on C and rows 12 and 13 are 141 ms. So 87% of
the time to the menu passes before Linux's clock starts.

Asked of the supervisor, not yet in: one set of restarts of C on build 13 with
every loader stage and a current kernel log. It replaces B's loader rows and
settles why C's 21 December log shows `/init` at 189 ms while the bench reports
the menu at 141 ms.

## The initramfs

It is small and cheap: 445 KB on the card in the build that was timed, 19 ms
to read, and its unpacking runs on another CPU beside the driver set-up (65 to
95 ms of kernel time in C's log), so `/init` does not wait for it.

It holds the menu. That is the point: the menu draws at 141 ms, and Linux first
sees the card at 231 ms. Without the archive the menu would have to come from
the card:

| | With the archive (today) | Without it |
| --- | ---: | ---: |
| Loader reads | 19 ms | 0 |
| Menu in memory, kernel time | 141 ms, measured | card at 231 ms, then mount and start: about 245 ms, estimate |
| Net, to the menu | | **about 85 ms later** |

The boot-order patch would bring the card earlier in both columns, and the menu
with it, so the gap stays.

One variant keeps the early menu and drops the separate file: build the archive
into the kernel image. It saves a file lookup and the gzip unpack, perhaps 5 to
10 ms (estimate). It costs something real: each theme's menu lives in the
archive, so every theme would need its own kernel file, and the archive is
signed and updated as its own part today. **Verdict: keep the initramfs as a
file.** Shrink it only by what it carries.

What is not needed in it is work, not bytes: it runs a full file check of BIRD
(row 16) and it starts a shell before the menu (row 13).

## U-Boot proper

Proper is not necessary in principle. The first stage could load Linux itself
(SPL-to-Linux, [P5](BOOT_CONTRACT.md#p5-direct-spl-to-linux-boot-proposed-owner-review)).
What it would save is proper's own start, the selector, part of the jump and the
loading of proper's 390 KB: about 80 ms measured outside the reads, plus an
unknown share of row 5.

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
19 ms) and unknown in the first stage. On a power-on the card also needs its
own power-up time, which may be the unexplained 120 ms. Split row 5 before
changing anything here.

## Ranked proposals

Gains are to the usable menu unless the row says otherwise. "Without a person"
asks whether it can be proven with no hands on a unit. Any new kernel or loader
that fails to start leaves a unit dark until its card is in the Mac's reader,
so "yes" below means the proof up to the install, plus the usual install risk.

| # | Change | Expected gain | Evidence | Risk | Without a person? | Touches |
| ---: | --- | ---: | --- | --- | --- | --- |
| 1 | **zstd kernel.** The loader on A, B and C already decodes it | **about 95 ms** | Measured: 94 ms on B in the harness, n=8, older kernel. Estimate for today's kernel: 8.4 to 6.2 MB | Low. The harness can start the exact file from memory first | **Yes** | The kernel file and the updater's size limit. No loader write |
| 2 | **Kernel carries only what the menu and the card need.** GPU, sound, USB, HID, HDMI, IPv6, packet filters, FUSE, media, perf and BPF become modules that bird-init loads behind the menu | 60 to 120 ms, plus about 10 ms of driver set-up | Estimate: 1,493 options are built in and 96 are modules. Each MB less is 42 ms | Medium. A game needs those modules, so "a game can start" must not get later. USB access for development must still come up | Guest for function. C for time | Kernel config, bird-init, SYSTEM |
| 3 | **One panel wait instead of two** (`panel_light=1`) | **115 ms sooner light**, at every start and every panel switch | Estimate from source. Patch exists, compiles, never run | Low for function. A white flash or a fade-in is possible | **No: it needs eyes or a camera** | Kernel patch |
| 4 | **Start the panel in the loader, during the kernel read.** Linux takes over a running panel | up to 245 ms sooner light | Estimate | High. New loader, and a driver that must not reset the panel | No | Loader, kernel |
| 5 | **fit-direct loader**: no byte copy in the first stage | 55 to 125 ms | Estimate. Built on the Mac, emulated | Medium. A loader write | No. Needs dani at B | Loader |
| 6 | **boot-order patch**: power chip early, shorter first card waits | 30 to 45 ms to the menu, 18 ms more to storage | Guest: `/init` 16% earlier, n=10. Estimate for the device | Medium. Device numbers are a contract, and the guest check holds them | Guest yes. C for time | Kernel patch |
| 7 | **File check of BIRD only when needed**: when the volume is marked dirty, after card mode, after an update | 110 ms to storage and to a game. None to the menu | Measured cost on C. The gate is a proposal | Medium. The check exists because macOS can leave a damaged BIRD. Decide which writers can do that first | Guest yes | Early `/init` |
| 8 | **bird-ready and the short device replay** | about 0.45 s sooner to a game | Measured isolated on C | Low. On main already | Yes | Final build |
| 9 | **Menu as `/init`**, with the rest of the script as its child | 2 to 3 ms | Estimate from the 3.3 ms measured between PID 1 and the menu | Low to medium. Recovery keys are read in that script | Guest yes | Early archive |
| 10 | **A fixed boot record instead of `extlinux.conf`** | 5 to 15 ms | Estimate from the 19 ms measured | Medium | No | Loader, updater |
| 11 | **First stage with caches and the controller moving card data** | unknown until row 5 is split | Source only | High | No | Loader |
| 12 | **No U-Boot proper** | 80 ms and more, after 11 | Estimate | Highest | No | Loader |

If 1, 2 and 6 all held their estimates, the menu in memory would come at
about 0.8 s after the counter on C. Adding 3 would put the first light near
0.95 s instead of 1.3 s. Do not add the estimates as a promise: they come from
different units, kernels and methods.

**Small and safe enough for the final build:** only 8, which is already on
main. Number 1 is the
best gain for its risk, but it is a new kernel file on every unit and should get
its own harness proof and install, not ride along in a cleanup build.

## What should be measured before building anything

1. **The requested restart set on C**, to replace B's loader rows.
2. **Row 14, filmed once**: a phone at 240 frames a second on a power-on, from
   key press to the first lit menu. It gives row 0 too. This one clip decides
   whether proposals 3 and 4 are the most valuable on the page or not. It needs
   dani for a minute, so it waits for the next cycle with hands.
3. **Row 5 split.** One traced start with early timestamps in the first stage
   (a lab loader, so with dani's approval), or the same over FEL without a card
   write once the [FEL tools](FEL.md) have had their device check.
4. **The kernel's size by part.** A cloud build with each candidate group as
   modules gives proposal 2 real bytes before anyone designs the loading.

## The other way to skip stages

Not starting at all skips every row. [Deep sleep](DEEP_SLEEP.md) keeps RAM
powered and returns without the kernel read, the driver set-up or the menu's
start. It is a separate piece of work with its own decisions, and it does not
replace a fast power-on: a flat battery and an update still end in one.
