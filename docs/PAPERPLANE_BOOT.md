# What PaperPlane's start teaches birdOS

**What to do about it: the [attack plan](#attack-plan).**

PaperPlane is another firmware for H700 handhelds, the RG34XX-SP among them.
Its source was read on 2026-12-22: github.com/PaperPlaneOS/paperplane at
4c6443b and paperplane-menu at 180538a, and its release 0.1.0 was then
[measured on B](#measured-on-b-2026-12-22). Everything outside that section is
**source only**: there their numbers are their README's; ours are from
[BOOT_STAGES](BOOT_STAGES.md) and [BASELINE](BASELINE.md), build 13 on C.
Savings are estimates unless marked measured. None of it goes into the build of
2026-12-23. It is input for the boot latency work that follows.

## Measured on B, 2026-12-22

PaperPlane 0.1.0 (`pp-84dd3df9`, the official RG34XX SP image, checksum matched),
unmodified, on handheld B: 2 GB LPDDR4, on battery, 72 to 75%, Wi-Fi and SSH on.
Its own marks were read over SSH after 12 restarts and set against the ARM
counter with the probe `bird-bench.py --clock` uses. The loader marks come from
the stage list PaperPlane's U-Boot leaves in the device tree. Medians in ms. Each system's own mark nearest to
the stage's end is used, so a few ms between them can be the marks.

**birdOS is C on build 13** ([log](../kernel/boot-logs/README.md#build-13-on-c-stage-by-stage)),
except where B is named. Different units: C's first stage is about 80 ms slower
than B's on the same loader. PaperPlane stays on B for good as the baseline to beat (dani,
2026-12-23), so the same film and restarts with birdOS will come from A with the finished build:
two handhelds of one model. B's own older birdOS times are used where they exist. If PaperPlane on B no
longer reports `pp-84dd3df9`, these numbers are for an older version. Its emulators are in
[PAPERPLANE_GAMES](PAPERPLANE_GAMES.md).

| Stage, on a restart | PaperPlane, B | birdOS, C | Faster |
| --- | ---: | ---: | --- |
| Counter to U-Boot proper | **169** (168.7 to 169.4) | 451. **On B: 372** (n=60, `fe50103b`, [LPDDR3](LPDDR3.md)) | **PaperPlane by 203, on the same unit** |
| The same, on a power-on | 285, n=1 | **On B: 492** (490 to 508), n=5, `fe50103b` | **PaperPlane by 206, on the same unit** |
| U-Boot proper's own start | 94 | 48 | birdOS by 46 |
| Choosing the system | 25 | 18 | birdOS by 7 |
| Kernel read and unpacked | 330 | 339 | level |
| Early archive | none | 34 | PaperPlane by 34 |
| Device tree, jump | 10 | 8 | level |
| Linux before its clock starts | 131 | 27 | birdOS by 104. Theirs clears its page list early (53 ms) |
| **Linux time 0, on the counter** | **759** (757.5 to 759.7) | **925** (899 to 951) | PaperPlane by 166. On B about 90 (worked out: ours less 79) |
| Linux time 0 to `/init` | 506, of which the lit panel is about 260 | 136 | birdOS by 370 |
| **First menu frame in memory, on the counter** | **1366** (header and "Reading the card") | **1067** (usable) | **birdOS by about 300** |
| Panel switched on, on the counter | 1204, its driver's mark | about 1300, estimate | not decided until birdOS is filmed |
| Game partition mounted, kernel time | 623 | 550 | birdOS by 73 |
| Full menu with systems, kernel time | 697 | 140 | birdOS |
| **A game can start, kernel time** | **about 790** (GPU driver ready, worked out. Earliest press tried: 3.1 s) | **1535** | **PaperPlane by about 0.75 s** |

| After the start | PaperPlane, B | birdOS | |
| --- | ---: | ---: | --- |
| First Game Boy game after a start | 758 to 841, n=4, press to first picture | 1400 to 1800, n=3, chosen as soon as possible, to running sound | PaperPlane, but the end points and moments differ |
| Same game again | 242 (239 to 244), n=9, press to first picture | 100 to 110, n=5, hand-over to running sound | birdOS |
| Back to the menu | 211 (194 to 237), n=8, from Menu + Start | 111 (max 137), n=6, from the exit helper, which is later | birdOS |
| Restart command to the next Linux start | 3.3 s (3.0 to 3.7), n=12, over Wi-Fi, which it stops first | 2.31 s, n=8 | birdOS |
| "Powering off" to a dark screen | 0.90 and 0.95 s, film | never filmed | |
| Memory not available at the menu (MemTotal less MemAvailable) | **56 MB** with Wi-Fi on, 60 MB with it off after ten games | **120 MB** | PaperPlane by about 60 MB |
| Processes at the menu, PSS | 6.2 MB with Wi-Fi off, 4.7 MB of it the menu | 33.2 MB with the SSH probe, 8.5 MB of it sound | PaperPlane |
| Interrupts at the menu | 921/s: 505 timer, 299 stick converter | about 290/s from the same converter, total not compared | |

**Film.** 240 frames a second, two power-ons, ±0.05 s. Red light to first light on
the panel 0.95 and 1.0 s, to the full menu 1.25 and 1.3 s. Their claim of under
1.3 s from the light roughly holds. The light comes on about 0.24 s after the
counter starts (worked out from the film and the log), because their first stage
switches it on. **The light is therefore no common start for two systems.** Compare
films from the key press.

**A power-on against a restart.** One power-on was traced. Its first stage began at
144.7 ms on the counter, against 28.1 on every restart. All later steps took the
same time. So the extra 120 ms birdOS also sees on a power-on
([LPDDR3](LPDDR3.md)) is most likely spent in the boot ROM, before any code of ours.

**Battery is not compared.** The current reading stayed at 441 to 444 mA with Wi-Fi
on, with it off and in a game. That sensor value is not a measurement.

### Does a picture theme slow the start?

Asked for the [SlotOS-style menu experiment](FRONTENDS.md). Measured on B on 2026-12-23 with Cart, PaperPlane's own
cartridge theme: five restarts, beside the twelve earlier ones with Hangar Grid. Same card, same build. Median (range).

| Kernel time, ms | Hangar Grid, n=12 | Cart, n=5 | Cart costs |
| --- | ---: | ---: | ---: |
| First frame in memory (header, "Reading the card") | 607 (604 to 608) | 607 (605 to 608) | **0** |
| Systems known, home screen can be drawn | 693 (689 to 694) | 712 (709 to 714) | 19 |
| Home screen drawn and on the menu's own buffer | 718.5 (709 to 726) | 743 (741 to 744) | **about 25** |

On the counter that is 1366 for the first frame with either theme, and about 1477 against 1502 for the home screen. Everything
before the menu is unchanged. In the source, pictures that are in by the first themed screen appear without a fade, so
743 is taken as the finished screen. That was not checked on film. The menu process holds 9.2 MB (PSS) with Cart. Both numbers of
the "full menu" row above (697 and birdOS's 140) are for plain menus.

**Its movement**, from a watcher that checksums the panel's buffer after each vertical blank, at 1512 MHz. Injected press to the
blank that shows a new picture: one step 18 (5.6 to 34.9, n=30), open a system 23 (14.5 to 29.6, n=15), back 29 (21.4 to 34.9, n=15),
open Settings 12 (6.3 to 18.2, n=15). A step moves for 12 to 13 refreshes, opening for 19 to 20, closing for 10 to 11, and every
refresh had a new picture, also with a held direction and with taps 130 ms apart. No late copies. The watcher itself
missed 1 to 6 refreshes a run, so a single drop could hide there. The menu used 25% of one core over the held-direction run, pauses included.

### Their first stage, step by step

The 169 ms that birdOS needs 372 for on the same unit:

| Step | ms |
| --- | ---: |
| Boot ROM, to the first instruction | 28.1 |
| Clocks and rails | 22.5 |
| RAM set-up | 22.4 |
| Card set-up | 22.5 |
| Reading the firmware parts, straight to their addresses, instruction cache on | 60.3 |
| Rail record and hand-over | 5.3 |
| BL31 (quiet) to U-Boot proper | 7.9 |

## Attack plan

2026-12-23, for the work after build 15. dani wants birdOS ahead of
PaperPlane everywhere. **Nothing here is built unless it says so.** Causes come from both
sources, both linked first stages and the runs above. Parts that other pages own are only linked.

### Why PaperPlane leads, and what ends it

| Lead | Cause | Change in birdOS | Worth | Risk | Proof |
| --- | --- | --- | ---: | --- | --- |
| **First stage**, 203 ms | Same U-Boot code, same card loop. Ours also copies 431 KB one byte at a time, runs without the instruction cache, and BL31 prints on the serial port | [One loader](#1-one-first-stage-loader): `fit-direct`, instruction cache, and a wait both systems have | about 215 ms (estimate) | A loader write: A can stay dark until its card is in the reader | 20 restarts and 5 power-ons on A, first marker and RAM training record |
| **Linux start**, 166 ms against C, about 90 on B (worked out) | Only the first stage. After it we are level or faster, except for the 34 ms early archive | The zstd kernel, in build 15 | 90 ms, measured on A from memory | Low | `bird-bench.py boot --clock` on A |
| **Ready for a game**, 0.75 s | [Four waits in a row](#2-ready-for-a-game). PaperPlane mounts and checks one dirty bit | Three are cut in build 15. The fourth, 0.29 s, was on no list | 0.6 s (estimate), then up to 0.29 s | Low, then medium | Kernel time of both contracts, then a game chosen before storage is ready |
| **Memory at the menu**, about 60 MB | [44 MB is one kernel reserve](#3-memory), not use, and it stays | Only the memory really in use: sound, the Bash supervisor, kernel objects | Part of 19 MB | Low, if sound stays running | `bird-bench.py mem` 90 s after start |

### Order of work

It is the [boot roadmap](BOOT_STAGES.md#next-boot-work), kept only there. The film and the final comparison
with PaperPlane come last, once birdOS's start is at its best (dani, 2026-12-23). Every step
before that has its own times on A. bird-init's log from build 15's first start splits the 0.29 s below.

A smaller memory reserve was on this list for a short time. It had already been tried on C and B and
[rejected](#3-memory).

### 1. One first-stage loader

The 203 ms are measured. The split is an estimate from counting both linked files.

| Part | PaperPlane | birdOS `fe50103b` |
| --- | --- | --- |
| Firmware parts | 514,657 bytes, on card sectors, read to their address | 431,209 bytes inside the header, 4 bytes off, read and then copied: 6 instructions a byte |
| Card loop | 6 instructions a word, from the cache | The same 6, fetched uncached |
| BL31 | Prints nothing | Four lines, about 20 ms |

**A wait neither system needs.** Resetting the power chip's I2C bus waits 20 ms. The comment
in U-Boot's `mvtwsi.c` says 2 ms, the code says `udelay(20000)`, and both linked first stages
contain it. It is nearly all of PaperPlane's 22.5 ms "clocks and rails" step. Our
`twsi-reset-2ms.patch` has been in the tree since 2026-12-14, in no loader and on no list.
**18 ms on every start**, and it takes us past PaperPlane. A too short wait would show as a failed
power chip access, so check the rails and 60 restarts.

**Proposal:** put `fit-direct`, the instruction cache after RAM set-up and the 2 ms wait into one
file, with stage marks. PaperPlane shows that the first two start on B. `fit-direct` alone
(`50e09ff4`, [built](LOADER_START.md)) would need a second session with dani for the rest.
Write our own cache change: turn it on after RAM training, off and invalidated before BL31.
Expected, from B's times: 372 to about 157 ms on a restart, PaperPlane 169.

**Then past it**, in a second file:

| Change | Worth (estimate) |
| --- | ---: |
| The card controller writes to RAM itself. PaperPlane's CPU loop gets 9 MB/s from a card that gives 23.8 | about 30 ms |
| BL31 without its four lines. It ends the byte-for-byte match with ROCKNIX's BL31, so it rides with [deep sleep](DEEP_SLEEP.md) | about 20 ms |
| Card waits as in `card-quick`, with the full wait after a failure | up to 6 ms |

That is near 100 ms, against 169. Boot ROM (28) and live RAM training (22) stay.

### 2. Ready for a game

Kernel time, build 13 on C.

| Wait | From to | PaperPlane | State |
| --- | ---: | --- | --- |
| Full FAT check | 161 to 283 | Reads one dirty bit | FAT gate, build 15: about 90 ms |
| Release check | 287 to 426 | At install only | Native check, build 15: about 45 ms. The rest is verification and stays |
| **Hand-over to SYSTEM** | **563 to 855** | None: its root is the card's own ext4 | **New.** 0.29 s from the early archive's last step to the first service's first line ([log](../kernel/boot-logs/dmesg-C.txt), n=1). On no list. Cause unknown |
| Start-up scripts | about 1030 to 1535 (worked out) | None | `bird-ready`, build 15: about 0.48 s |

* **The 0.75 s is too large for RetroArch games.** They wait only for the profile contract, not for
  "applications ready". On build 13 that came near 1.2 s (worked out), so the gap was about 0.4 s.
  `bird-bench.py` should report both.
* **With build 15** a game could start near 0.92 s of kernel time (estimate). PaperPlane's 0.79 is
  when its GPU driver is ready. With the loader above we would be ahead on the counter: about 1.46 s against 1.55.
* **The hand-over.** In those 0.29 s Linux enters SYSTEM, PID 1 mounts, makes its folders and starts the
  first programs from a cold compressed image, while the card is busy. Candidates, to be chosen by the log:
  bird-init and bird-ready in memory before the switch, storage steps that no game needs moved behind the contract.
* **The first game.** PaperPlane reads 43 MB ahead, done at 2.7 s, and cannot know the game. We read 20 MB,
  and only after the device replay. Start at storage ready, idle priority, with RetroArch's files, then the last game's core.
  Worth 0.2 to 0.3 s on C when it had time to finish ([measured](SD_CARD.md)). It must not slow the contract. Prove it with equal end points on both.

### 3. Memory

`MemAvailable` leaves out what the kernel holds back. Linux's formula with each system's settings gives both
readings within 130 kB, so this split is certain:

| | PaperPlane, B | birdOS, C |
| --- | ---: | ---: |
| Held back by the kernel's reserve | 17.5 MB | **62 MB** |
| Everything else not available | 39 MB | 58 MB (build 12) |

Our kernel offers 2 MB pages, which raises the reserve from 5.7 to 22.5 MB. PaperPlane's does not. The values in
[IDLE_MEMORY](IDLE_MEMORY.md#where-it-goes) (5632 and 28) gave back 33 MB on C at idle, and were **[rejected on 2026-12-21](IDLE_MEMORY.md#proposed-for-bird-init)**: with a full page cache, Crazy Taxi
stopped to free memory 7 to 27 times a run instead of 0 to 4 (n=4 each), and B agreed. Launch times matched and frame rates matched on B, but latency comes
before memory. So PaperPlane keeps this lead in `MemAvailable` by choice of ours. The remaining 19 MB is
real: SSH during our measurement, sound (8.5 MB) and kernel objects. **Keep sound running:** starting it at
the first game would cost latency.

### Buttons and sound in games

**No lead.** Measured since: 61 ms from press to picture in a Mega Drive game where ours took 23, though it leads on
the N64 ([games](PAPERPLANE_GAMES.md#press-to-picture)). From its RetroArch settings:

| | PaperPlane | birdOS |
| --- | --- | --- |
| Pictures queued | RetroArch's default of three, no video thread. That setting took 41.6 to 43.3 ms on our B | 24 to 26 ms on six cores, the old queue on the others ([FRAME_LATENCY](FRAME_LATENCY.md)) |
| Late reading of the pad | Off | In source |
| Sound buffer | 64 ms, 128 for PSP, through ALSA's mixer at 44.1 kHz | 64 ms at 48 kHz, one graph cycle after it. 48 ms is a trial |
| Sticks | 299 readings a second | About 290 |

Its advantage is less machinery, one fewer process between game and speaker. What wins here is ours already:
finish two images on the remaining cores, and late reading.

### Where birdOS can pull away

Already designed, so only the order is new: [light sooner](BOOT_STAGES.md#next-boot-work) (panel parts 1 to 3, the
largest wait left before a person sees the menu), the [small early archive](BOOT_STAGES.md#the-initramfs) (15 to 25 ms, PaperPlane's
last lead inside Linux's loading), the [smaller kernel](BOOT_STAGES.md#modules-in-the-smaller-kernel) (28 ms) and
[our own player](PLAYING_GAMES.md), which removes RetroArch's start. We already lead at the first menu picture (0.3 s), warm launches,
return and restart. Do not trade any of that for the items above.

## The two starts side by side, from source

Written before the measurement. Where they differ, the table above counts.

Same clock for both: the ARM counter, from the moment the SoC leaves reset.

| Point | PaperPlane (RG SP / RG34XX, their README) | birdOS (C, measured) |
| --- | ---: | ---: |
| Linux starts | 0.8 to 0.9 s | 0.93 s |
| Menu's first frame | 1.5 to 1.6 s | 1.07 s, in memory |
| A game can start | not published | 2.47 s |

**Why theirs looks comparable.** Their panel lights inside the kernel: fbcon
takes the screen as the display driver binds (no deferred takeover), so the
panel's 255 ms of waits and their logo come before `/init`. The menu then draws
straight into `/dev/fb0` with no mode set, onto a panel that is already lit.
Ours draws in memory at 140 ms of kernel time and the panel lights about 250 ms
after that (estimate, never filmed). First light is therefore similar for both,
roughly 0.4 s of kernel time each (estimate). Where PaperPlane is clearly ahead
is the time to a game, because nothing runs between the card and the menu.

Their kernel itself is not faster: no probe-order, async-probe, card or panel
speed-ups, and the panel's Display ID reads and both 120 ms waits are still in.
Our boot-order patch, card power waits, deferred Wi-Fi power-up and removed ID
reads are all ahead of it. Dropping the initramfs was already weighed in
BOOT_STAGES: about level for us.

## Worth taking, ranked

| # | Item | PaperPlane source | Where it helps us | Gain (estimate) |
| ---: | --- | --- | --- | ---: |
| 1 | **Check FAT only when its dirty bit is set.** Shell builtins read the boot sector; `fsck.fat -a` runs only then, with a 60 s limit and a "Checking card" screen | `system/lib/paperplane/common.sh` `fat_marked_dirty`, `fatrepair.sh`, `boot.sh` 609 | Row 16: the full BIRD check at every start. Keep the check after card mode and updates, which macOS can leave unmarked (`launcher/bird-fat-check.c` already runs after card mode) | 120 ms off storage ready (row 16 measured 122) |
| 2 | **No speaker warm-up in the start-up chain.** Their codec patch cuts the amplifier's 700 ms sleep to 50 ms. The menu switches the playback path on by ioctl without opening a stream | kernel patch 2010, menu `src/chip/h700/kernel_h700_mainline.h` | Our `h700-codec.patch` already removes the sleep but has not run on C. Once it has, a launch need not wait for the 270 ms codec job | up to 270 ms off "a game can start" |
| 3 | **Read the first game's files ahead, by exact list.** On main, in no build, with the last game itself ([result](SD_CARD.md#needs-c)). RetroArch, the loader, its libraries, Mesa's GBM backend, configs, ALSA config, in 128 KiB `pread`s at nice 19 and idle I/O, paused while the menu reads the card, stopped at hand-over. Their note: the first launch is about 2 s slower without it | menu `src/chip/h700/readahead.c` | `bird-readahead` copies SYSTEM's first 20 MB, and only after the device replay. **Our variation:** start it at storage ready and add the last-played core, which PaperPlane cannot (its menu keeps no last game) | 0.2 to 0.8 s on the first game after a start |
| 4 | **GPU driver as a module, loaded after the list and sound.** A launch waits for it, about 87 ms on their RG SP | menu `src/core/main.c` 2462, `kernel_h700_mainline.h` 62-70 | Row 12: ours starts in the kernel before `/init`. This is BOOT_STAGES proposal 2; their order (list, sound, GPU, then read-ahead) shows how to keep it off a game's path | 60 to 120 ms to the menu (BOOT_STAGES) |
| 5 | **Quieter secure firmware.** TF-A built with `LOG_LEVEL=10`; ours prints four NOTICE lines at 115200 baud, about 230 characters | `chips/h700/loader/loader.json` `tf_a_make_args` | A new BL31, so ride with the deep-sleep loader | about 20 ms per start |
| 6 | **System checked at install, not at every start.** An update is read back and hashed once | `docs/updates.md` | Row 17, 139 ms measured. Our docs keep the check on purpose; moving it beside the mounts (BOOT_STAGES) is the safe half. Dropping it is dani's call | up to 139 ms |
| 7 | **Panel timing in the kernel log.** `pp_boot: panel prepare ms= cmds_ms= id_ms=` and `panel enable ms=` | kernel patch 2009 | First light and check P2 from dmesg, without a camera | measurement only |
| 8 | **SPL stage marks kept for Linux**, including the fix for marks U-Boot drops before RAM is up | loader patches 2001, 2002 | Row 5 (451 ms) has never been split | measurement only |
| 9 | **`loglevel=3`, no serial console by default** (their 8250 driver is a module) | `chips/h700/chip.json` 113-127, `linux.config` | Ours prints errors on a synchronous serial console before `/init`. A serial console could be a configurator option | 1 to 2 ms, plus about 7 ms per error line |
| 10 | **`video=HDMI-A-1:d`** | `chip.json` | HDMI-on builds only | 0 to 20 ms with a cable in |
| 11 | **`CONFIG_TRIM_UNUSED_KSYMS`** | `linux.config` | A smaller kernel, read at 42 ms per MB | a few ms |
| 12 | **Their FIT layout ships**: external data aligned to 512 bytes, as our untried `fit-direct` | `tools/build_loader_h700.sh` 433-446 | Evidence for the fit-direct trial on A | 55 to 125 ms (LOADER_START) |
| 13 | **Shorter strap wait.** Two samples 100 us apart | loader patch 2013 | Our 0110 waits 5 ms on LPDDR3 units ([LPDDR3](LPDDR3.md) asks for a measurement first) | about 5 ms, LPDDR3 only |
| 14 | **Guard tests on the first frame.** A census of what runs before it, and a budget test that fails if it grows | `tests/fixtures/first-frame/census.json`, `tests/unit/test_first_frame_budget.py` | Protects our 4.4 ms row 13 | 0 |

Items 1 to 4 and 6 act on the gap between storage ready (550 ms) and "a game
can start" (1535 ms). With [bird-ready](BASELINE.md) (about 0.45 s, measured in
isolation, in source), they could take most of it.

## Not worth taking

- No initramfs: about level for us, and it would cost the menu that draws before
  the card is found.
- Panel lit by fbcon at the display driver's bind: about 15 ms sooner light,
  but `/init` waits about 250 ms longer unless moved off the main path. Our own
  `panel_light` (115 ms) and starting the panel in the loader are larger.
- Panel revision read at every start (about 3 ms): our setup finds it once, by
  dani's rule.
- Slot record plus extlinux on ext4: one more read than ours. Its two-copy,
  checksummed raw record is still a good shape for BOOT_STAGES proposal 8.
- Their card patches 2012 and 2013 change nothing at boot. 2013 (180 degree
  phases at 50 MHz) may help write reliability on some cards.
- Already ours or better: no kernel move, decoding while reading, no DTB copy,
  menu catalogue before storage, first-start partition marker, static first-frame
  code, saved random seed.

## Open questions

- Their `boot.sh` comment puts the menu's start near 0.9 s of uptime, which does
  not match their README's 0.6 to 0.7 s. No device logs are in either repo.
- What our compositor costs a game launch. PaperPlane shows that RetroArch does
  not need one.
- Whether BIRD-DATA (exFAT) could use the same dirty-flag trick.

Settled 2026-12-23: deferred page set-up is on. `kernel.sh` enables it and stops the
build if it is missing, and build 13 had the same lines. The recorded configs in
`kernel/rocknix/trim/expected/` that say otherwise belong to the older ROCKNIX kernel.

## Licences

PaperPlane is GPL-3.0-or-later. Its THIRD_PARTY.md says its kernel and U-Boot
patches keep their GPL-2.0 terms, and the menu is GPL-3.0-or-later. Check each
file's own header before copying anything.
