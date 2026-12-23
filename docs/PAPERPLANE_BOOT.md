# What PaperPlane's start teaches birdOS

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
than B's on the same loader. The same film and restarts with birdOS on B are owed.

| Stage, on a restart | PaperPlane, B | birdOS, C | Faster |
| --- | ---: | ---: | --- |
| Counter to U-Boot proper | **169** (168.7 to 169.4) | 451. **On B: 372** (n=60, loader not named) | **PaperPlane by 203, on the same unit** |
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
| Back to the menu | 213 (194 to 237), n=8, from Menu + Start | 111 (max 137), n=6, from the exit helper, which is later | birdOS |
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

### What to take first

By the time it could save. Gains are the measured gap, not a promise.

1. **A game can start: up to 0.75 s sooner.** Theirs mounts the games and is ready.
   Ours waits for scripts, checks, sound and device replay. `bird-ready`, the FAT
   gate and the moved release check are on main and take part of it (items 1, 2 and 6 below).
2. **The first stage: up to 200 ms on every start.** This is the largest gap before
   the menu, and it is measured on the same unit. It matches the two items we
   already know: parts read straight to their address (`fit-direct`, built) and the
   instruction cache after RAM set-up (their patch 2007). PaperPlane's
   loader shows that both together start on B. [LOADER_START](LOADER_START.md) estimated 55 to
   125 ms for the first alone. A new loader needs dani's approval.
3. **The first game after a start: some hundred ms.** Their list of 21 files, 43 MB,
   is read ahead by 2.7 s (item 3 below). Repeat it with equal end points first.
4. **About 60 MB of memory.** No sound process or device manager
   runs at their menu. Find out which part of our 120 MB is kernel
   before cutting processes.

Not worth taking: their U-Boot proper, their kernel start and their return to the
menu are all slower than ours.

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
| 3 | **Read the first game's files ahead, by exact list.** RetroArch, the loader, its libraries, Mesa's GBM backend, configs, ALSA config, in 128 KiB `pread`s at nice 19 and idle I/O, paused while the menu reads the card, stopped at hand-over. Their note: the first launch is about 2 s slower without it | menu `src/chip/h700/readahead.c` | `bird-readahead` copies SYSTEM's first 20 MB, and only after the device replay. **Our variation:** start it at storage ready and add the last-played core, which PaperPlane cannot (its menu keeps no last game) | 0.2 to 0.8 s on the first game after a start |
| 4 | **GPU driver as a module, loaded after the list and sound.** A launch waits for it, about 87 ms on their RG SP | menu `src/core/main.c` 2462, `kernel_h700_mainline.h` 62-70 | Row 12: ours starts in the kernel before `/init`. This is BOOT_STAGES proposal 2; their order (list, sound, GPU, then read-ahead) shows how to keep it off a game's path | 60 to 120 ms to the menu (BOOT_STAGES) |
| 5 | **Quieter secure firmware.** TF-A built with `LOG_LEVEL=10`; ours prints four NOTICE lines at 115200 baud, about 230 characters | `chips/h700/loader/loader.json` `tf_a_make_args` | A new BL31, so ride with the deep-sleep loader | about 20 ms per start |
| 6 | **System checked at install, not at every start.** An update is read back and hashed once | `docs/updates.md` | Row 17, 139 ms measured. Our docs keep the check on purpose; moving it beside the mounts (BOOT_STAGES) is the safe half. Dropping it is dani's call | up to 139 ms |
| 7 | **Panel timing in the kernel log.** `pp_boot: panel prepare ms= cmds_ms= id_ms=` and `panel enable ms=` | kernel patch 2009 | First light and check P2 from dmesg, without a camera | measurement only |
| 8 | **SPL stage marks kept for Linux**, including the fix for marks U-Boot drops before RAM is up | loader patches 2001, 2002 | Row 5 (451 ms) has never been split | measurement only |
| 9 | **`loglevel=3`, no serial console by default** (their 8250 driver is a module) | `chips/h700/chip.json` 113-127, `linux.config` | Ours prints errors on a synchronous serial console before `/init`. A serial console could be a configurator option | 1 to 2 ms, plus about 7 ms per error line |
| 10 | **`video=HDMI-A-1:d`** | `chip.json` | HDMI-on builds only | 0 to 20 ms with a cable in |
| 11 | **`CONFIG_TRIM_UNUSED_KSYMS`** | `linux.config` | A smaller kernel, read at 42 ms per MB | a few ms |
| 12 | **Their FIT layout ships**: external data aligned to 512 bytes, as our untried `fit-direct` | `tools/build_loader_h700.sh` 433-446 | Evidence for the fit-direct trial on B | 55 to 125 ms (LOADER_START) |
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
