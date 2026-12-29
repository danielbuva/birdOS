# Deep sleep

A deeper sleep than the one birdOS uses today. It would save battery, but waking up would take longer.

**Source and host only, 2026-12-22.** No loader with deep sleep has been written
to a card or started on a unit, and the owner has approved none. No normal
build makes one. `bird-standby` knows how to use deep sleep, but does nothing
new on today's loader, which does not offer it.

**Saved for a later cycle:** it needs the owner at B, and the trial of the
[faster loader start](LOADER_START.md) comes first.

The owner decides whether it stays, by [what it adds to latency](#latency).

## The decision for the owner

**The question:** may one loader, named by its digest, run on B? Not asked yet,
and there is no file to approve yet.

| | |
| --- | --- |
| Order | After the trial of the [faster loader start](LOADER_START.md), `direct`. Deep sleep is then built on top of `direct`, or on today's `fe50103b` if `direct` was not kept |
| Digest | To be filled in after two identical builds of `sleep` on that base |
| What changes against the base | Only BL31, 41,065 to 65,641 bytes. First stage and U-Boot proper stay equal |
| Earlier candidate | `a17a664a9a01923b8674853cf97f1a474921a3fd3324dd329e2e10e210c6aa2d` on `fe50103b`, built twice alike. The file was not kept and is not for a trial |

**What could go wrong**

| Risk | What happens | Way back |
| --- | --- | --- |
| The loader does not start | B stays dark | From USB: hold power until off, start normally. From the card: put the card in the Mac's reader and write today's loader back |
| A wake hangs | The stub's watchdog restarts B after 16 s if the stub itself hangs. A hang later, in Linux, may need the power button. Unsaved progress is lost | Hold power until off |
| RAM comes back damaged | Wrong data could reach the card. No simulation can rule this out | The trial tool compares 64 MB per sleep and writes pending data first. B's card holds nothing that must be kept |
| B misses updates | With another loader on its card, B refuses birdOS updates. A USB start does not have this problem | Write today's loader back |

**Recommended order:** first [from USB](#starting-it-from-usb-first), which
writes nothing to the card. Only if every sleep passes there, write it to B's
card to measure starts. A and C are not touched.

**What the owner needs to do:** for USB, take B's card out, connect the cable, press
power, put the card back when asked. For the card, be near the Mac's reader.

## What it still needs besides the loader

Checked against the source on 2026-12-23.

| Needed | State |
| --- | --- |
| Standby that uses it | In every build, inert without the loader. Its checks also pass as AArch64 code, under user emulation (2026-12-23). A run in the AArch64 guest with a real kernel is still owed |
| Kernel | Today's can suspend. The first trial uses it unchanged |
| Display, panel pins, codec and second card off while asleep | [h700-sleep.patch](../tools/system/h700-sleep.patch) and overlay, in no build. Without them these stay clocked, so **the loss per hour has to be measured with them in**, or it looks worse than it is |
| A game that still has a job on the GPU | Linux refuses to sleep and `bird-standby` tries five times, then saves and powers off as today. nuubOS waits for the job. Take that only if trial step 5 shows a refusal |
| Wi-Fi card without power | Not taken. Wi-Fi is off when nothing uses it, but its 3.3 V supply stays on. nuubOS's patch 0104 cuts it. Second step, if the loss per hour is high |
| Bluetooth after a wake | The driver turns the chip off and starts it again (source). A controller has to reconnect. Unchecked |
| Limits | 12 hours, 10% battery and the 70% cap are written. 12 hours waits for the loss per hour |
| The clock's alarm that switches a turned-off handheld on | The sleeper clears the chip's one alarm after each wake. Before deep sleep is turned on it has to put back the time the [clock app](../apps/clock/README.md#switched-off) set |
| Switch | `system.suspend.deep=0`. A row in the menu only once the owner keeps it |
| License | The stub's source has to ship with a release. The owner's call |

## What it is

Today's standby is software only: the game is frozen, the screen is off, the
CPU cores are parked, and RAM and the chip stay powered. In deep sleep RAM
refreshes itself and the chip stops until the lid, the power key, a cable or
the clock wakes it.

1. `bird-standby` writes `mem` to `/sys/power/state`. Linux suspends its
   devices and calls BL31, the firmware part of the loader.
2. BL31 copies a small program, the stub, into on-chip memory (SRAM A1) and
   jumps to it. The stub puts RAM into self-refresh, stops clocks and waits.
3. An interrupt ends the wait. The stub restarts the clocks and repeats U-Boot's own
   RAM setup without erasing RAM, and returns to BL31 and Linux.

| Part | Where | Origin |
| --- | --- | --- |
| BL31 support | [tfa-system-suspend.patch](../kernel/uboot-fast/sleep/tfa-system-suspend.patch) | ROCKNIX `001-allwinner-h616-psci-system-suspend.patch` by kailashrs, BSD-3-Clause |
| Stub | [stub.tgz](../kernel/uboot-fast/sleep/stub.tgz), plus [stub-wake-tick.patch](../kernel/uboot-fast/sleep/stub-wake-tick.patch) | [h700-suspend-stub](https://github.com/MagnominusGit/h700-suspend-stub) `712653d1`, GPL-2.0-or-later |
| Build of both | [sleep/build.sh](../kernel/uboot-fast/sleep/build.sh) | birdOS |
| Policy | [bird-deep.h](../tools/system/bird-deep.h) in `bird-standby` | birdOS |
| Kernel parts, if needed | [h700-sleep.patch](../tools/system/h700-sleep.patch), [h700-sleep.dtso](../tools/system/h700-sleep.dtso) | ROCKNIX 0158, 0159, 0161 to 0163, GPL-2.0 |

Only LPDDR4 gets a stub. All our units have it, so an LPDDR3 stub could not
be tested. BL31 compares the RAM type at boot and offers no deep sleep on
LPDDR3, so those units keep today's standby.

## Policy

Deep sleep replaces the **timed shutdown**, not the first minutes of standby.

| Lid closed for | Today | With deep sleep |
| --- | --- | --- |
| Up to 15 minutes (`system.shutdown_delay`) | Software standby | The same |
| Longer, on battery | Saves and powers off. The next start is a cold boot | Deep sleep. The lid brings the same game back |
| 12 hours of that, or 10% battery | Off | Saves and powers off |
| Any time on a cable | Software standby while charging policy needs it | The same, never deep sleep |

The unit wakes itself once an hour with the screen off to look at the
battery. After five refused sleeps in a row it powers off as today.

**The 70% cap.** Deep sleep never starts on a cable. Before sleeping,
`bird-standby` stops the charger and checks that it stopped, and looks once more
right before sleeping, for a cable that arrived in between. A cable wakes the
unit and `bird-powerstate` then applies its policy. If that wake ever failed,
the battery would not charge at all, instead of charging past the cap with
nobody watching. Without the native charge owner there is no deep sleep.

**The cost.** Today a long standby ends with a save and a power-off. In
deep sleep the game waits in RAM, so a wake that fails loses what was not
saved. The trial below has to show that this does not happen.

**Off switch:** `system.suspend.deep=0`. **Removal:** delete `bird-deep.h`, its
few uses in `bird-standby.c`, `kernel/uboot-fast/sleep/` and the two
`h700-sleep` files, and go back to the previous loader. Nothing else depends on it.

## Latency

Every "with deep sleep" figure is an **estimate, not a measurement**.

| Wait | Today | With deep sleep (estimate) | Adds |
| --- | --- | --- | --- |
| Going to sleep: lid to dark screen | 23 ms (C) | 23 ms. Deep sleep starts 15 minutes later, unseen | 0 |
| Opening the lid within 15 minutes, to a lit screen | 262 ms (C) | 262 ms, the same code | 0 |
| Opening the lid after 15 minutes | Cold boot: 1311.6 ms to the menu, then loading the game | 0.6 to 0.8 s to the same game | About 0.5 to 0.7 s **less** |
| Power button to a usable menu | 1311.6 ms | 1316 to 1320 ms as built. With the [faster loader start](LOADER_START.md) about 1 ms more than the same loader without deep sleep | [4 to 8 ms, or about 1](#what-the-larger-loader-costs-at-every-start) |

Today's figures are from standby on C,
in software and not by camera, and the [boot contract](BOOT_CONTRACT.md),
from the start of the ARM counter.

Where the estimates come from:

- **Power button.** See the next section. ROCKNIX's patch also prints messages,
  about 6 ms of serial output on every start. birdOS's copy leaves them out.
- **Deep wake.** The stub waits 2.4 ms in total on the simulated board and
  needs perhaps 5 to 10 ms in all. The panel's own setup file asks for 251 ms of
  waits (120 ms after leaving sleep and 120 ms before the backlight). Other
  devices may take 50 to 150 ms. Then comes today's 0.29 s wake, which may
  overlap in part.

If deep sleep replaced standby from the first second, every short lid close
would pay about 0.35 to 0.5 s more. That is why it does not.

### What the larger loader costs at every start

BL31 grows by 24,576 bytes with the Mac's toolchain. An earlier version of this
page said about 1 ms, which counted only the card read. There are two parts:

1. **Reading it from the card:** 1.0 ms at 23.8 MB/s.
2. **Copying it into place.** The first stage has no data cache on, and its
   `memcpy` moves 8 bytes at a time only when both ends are 8-byte aligned. In
   today's loader all three images sit 4 bytes off, so every byte is a
   separate RAM access. The extra 24,576 bytes make 49,152 accesses. At an
   assumed 70 to 150 ns each that is 3.4 to 7.4 ms.

BL31's own check of the RAM type is a few register reads.

The same copy already costs every start today. [A separate change](LOADER_START.md)
removes it, with or without deep sleep. With it, only the 1.0 ms of reading is
left of the cost of deep sleep.

### Measuring it

Use B for both sides, the same build and game, with only the loader changed.
Report median, range and n.

| Wait | How | n |
| --- | --- | --- |
| Interrupt to userspace | `sleep-trial.py run 20 10`, no hands needed | 20 |
| Lid to lit screen, software | `suspend-latest.log`. For a deep wake: `woke_tick` minus RTC word 0x114, over 24,000, plus `boottime_s` of `restored` minus `woke_boottime_ms`. For software standby: `restored` minus `resume-request` | 10 each |
| Lid to first picture | Film lid and screen at 240 frames/s: today within 15 minutes, today after power-off, deep | 5 each |
| Power button to usable menu | `bird-bench.py boot -n 20 --clock` with each loader, and 5 power-ons by hand | 20 + 5 |
| Going to sleep | The same trial as on C, with each loader | 10 each |

For quick deep-sleep trials set `system.shutdown_delay=10` and the running-game
delay likewise, and restore both afterward.

**Keep it if** the short lid close and going to sleep are unchanged within
their ranges, the start costs no more than 3 ms against the same loader without
the `sleep` item, and every wake works.

## What the review checked

| Question | Answer |
| --- | --- |
| Does anything else use SRAM A1? | No. BL31 runs from RAM with nothing linked below 0x40000000, which the build now checks, and Linux only describes SRAM C |
| Do the log messages cost time? | Yes, about 6 ms per start and 7 ms per wake. Removed. The stub leaves the same facts in RTC registers |
| Does the patch change BL31 when switched off? | No, the file is byte-identical. The build checks it |
| How much larger is the loader? | 24,576 bytes with the Mac's toolchain and the LPDDR4 stub alone (20,480 with Ubuntu's), not the 41 KB first noted for two stubs |
| Do ROCKNIX's kernel patches all fit? | 0157 must **not** be used: it hides the power key press that woke the unit, and `bird-standby` needs that press. birdOS already has 0160, 0164 and 0166 in its own form. 0163 is taken without the amplifier switch, which waits 100 ms before a first sound. 0165 is left for later |
| License | The stub is GPL-2.0-or-later. A release with it must ship its source. That belongs in the license inventory and is the owner's call |

Host results, with Ubuntu's compiler, so the digests are not those of a
candidate:

- Two clean builds of BL31 and the stub are identical.
- [sleep-stub.py](../kernel/uboot-fast/check/sleep-stub.py) runs the real stub
  against a simulated H700 for four RAM sizes. Its RAM setup writes match the
  first stage's, and clocks and RAM settings come back. RAM that will not sleep
  returns to Linux. A failed wake ends in a watchdog restart. The simulation
  does not model electrical behavior.
- A full loader with this BL31 passes `fel-image.py`.
- `check-standby.py` covers cable wake, repeated sleep, the reserve, the off
  switch and the refusals, on x86 and as AArch64 code under user emulation, with a
  simulated `/sys`. The run in an AArch64 guest is still owed.
- The kernel patch applies to the exact 7.0.11 build tree and its files compile
  with warnings as errors. The rest of that kernel was not built. The overlay
  changes only the second card's supply and the panel's pins.

## What nuubOS measured (elsewhere)

[nuubOS](https://github.com/baf93/nuubOS/blob/7be237d/docs/dev/platform.md) has
deep sleep on other H700 handhelds (RG CubeXX, RG40XX-V). Its notes were read on
2026-12-22. Nothing here was tried on an RG34XX-SP, and its code is not in birdOS.

| What | Their result | For birdOS |
| --- | --- | --- |
| Sleep like ours: RAM refreshes itself, clocks off, power chip on | 3 to 4% of the battery an hour | **12 hours could cost 35 to 50%.** Measure the loss per hour on B before the 12 hour limit stays |
| Power chip also cuts CPU, system and I/O supplies ("HyperSleep") | 0 to 0.1% an hour over 8.6 hours | The real goal for a long lid close. Only the power key wakes it, **not the lid**, and U-Boot has to bring RAM back |
| GPU still drawing when sleep starts | Panfrost refuses with `-EBUSY`, so the unit stays awake | Freezing the game doesn't finish its last job. Their fix waits up to 1 s for it ([patch 0029](https://github.com/baf93/nuubOS/blob/7be237d/patches/linux/h700/0029-drm-panfrost-wait-for-jobs-before-system-suspend.patch)). Trial step 5 should also sleep out of a running game |
| Battery percent changes wake the unit | About once a minute | [h700-power.patch](../tools/system/h700-power.patch) already switches that interrupt off for sleep |
| Charge limit during sleep | Nobody reads the gauge, so they lower the charge voltage to 4.1 V, about 90% | birdOS stops the charger first, or doesn't sleep. Their way would allow charging in sleep, but not at a 70% limit |
| Switching off the RAM controller's clock as well | It never came back | Don't try |
| A wake that looks fine | Some supplies damaged RAM without an error | Fill memory with random data, hash it before and after. `sleep-trial.py` compares 64 MB, so use more before trusting a supply change |

**If birdOS ever cuts the system supply,** the chip forgets its registers. Their
firmware writes these back, each one found as a hang or a dead part: clocks (never
RAM's own), pins and their voltages, the power chip's interrupt, system control,
both timers, display clocks and routing, both display timing blocks, backlight
PWM, the stick ADC, the sound codec, the display's address translation, then
security, the interrupt controller and the CPU entry points. Pending button
interrupts are cleared last, or the key that woke the unit starts a game. The
RAM hand-over uses U-Boot's first stage. Today's plan keeps that supply on and needs none of it.

So the order stays: today's plan on B first, with its loss per hour. If that is
near 3%, the deeper sleep is worth its own proposal.

## Starting it from USB first

Yes, [USB boot](FEL.md) can run this whole loader on B from RAM, by the
source and `fel-image.py`. Nobody has tried it on an RG34XX-SP.

- **What it proves:** that BL31 starts, that Linux sees `deep`, and that real RAM
  survives sleep. Steps 4 and 5 below run unchanged, because the card's own
  system starts as usual.
- **What it cannot show:** start time. USB skips the first stage's read and copy.
- **Safer than the card:** any restart, also the stub's watchdog, starts today's
  loader from the card again. The RTC words survive that, so
  `sleep-trial.py status` still says where it stopped.
- **It needs hands at every start.** The ROM only waits for USB when no card
  has a loader, so the card must come out first and go back in after.
- **It needs `sunxi-fel` built from Git**, `2549daa` or later. The last release,
  v1.4.2, has neither H616 support nor FIT loading.
- **Order:** `check`, `strap`, then `boot` with today's loader. Only if
  that reaches the menu, `boot` with the candidate.

## Trial on B

**The owner approves the exact loader digest before step 3.** Never on C. Keep the
lid open and the battery between 20% and 60%.

1. **Build on the Mac.** `IN` holds `uboot.tgz` and `atf.tgz` from
   [boot.sources](../tools/system/boot.sources), `gcc-asm.patch` (ROCKNIX's
   `000-use-gcc-for-asm.patch` from `patches.tgz`) and a copy of
   [stub.tgz](../kernel/uboot-fast/sleep/stub.tgz), the stub's unchanged source at
   `712653d11230b2450061ddb8e25f31e072da7a48` with its license. `build.sh` checks all four digests.
   Run it twice in the container of `jump/build.sh`, with its toolchain mount
   and `CROSS_COMPILE=aarch64-rocknix-linux-gnu-`, and compare:

   ```sh
   kernel/uboot-fast/sleep/build.sh IN/uboot.tgz IN/atf.tgz IN/stub.tgz IN/gcc-asm.patch OUT
   ```

   Then build the loader `sleep` in a separate `OUT`, with the item list from the
   [loader page](../kernel/uboot-fast/README.md#build), `sleep` added after
   `package`, and `SLEEP_BL31=OUT/bl31.bin`. Add `fit-direct` as well, unless its
   [trial](LOADER_START.md#trial-on-b) failed or the owner did not take it. Keep
   `kernel/work/loader/loader.bin` as it is.
2. **Check the files:** `sleep-stub.py` on this build, `fel-image.py` and
   `spl-read.py`, which takes the current loader first and the new one second.
   First stage and U-Boot proper must equal those of the base. Send the owner the digests and results.
3. **Start it** [from USB](#starting-it-from-usb-first), then do steps 4 and 5.
   Then, or if USB does not work and the owner agrees, write B's card under the
   [usual rules](../kernel/uboot-fast/README.md#writing-a-card). A bad loader
   needs the card in the Mac's reader. On the card, measure
   `sleep` against the loader without it: `bird-bench.py boot -n 20 --clock` and 5
   power-ons each.
4. **Look before sleeping.** `sleep-trial.py status` must list `deep`. Record
   the RAM size and `dram-training.py`, and run the boot benchmark. Set
   `system.suspend.deep=0` until step 6.
5. **Sleep by clock, with today's kernel:** `sleep-trial.py run 1 10`, then
   `run 20 10`. It checks 64 MB of memory each time. Do the same out of a running
   N64 game, which sleep may refuse ([why](#what-nuubos-measured-elsewhere)). Then check screen, sound,
   both cards, buttons, Wi-Fi and `dmesg`. If B hangs, restart it and run
   `status`: the RTC words say where it stopped. Only if a device does not come
   back, or draws power asleep, build a trial kernel with `h700-sleep.patch` and the overlay.
6. **Sleep by standby**, unplugged, with deep sleep on and a short delay. Wake
   by lid, power key and cable, 5 times each. After the cable wake, check that
   charging resumes and still stops at the cap.
7. **Accept:** 50 lid cycles of 10 s, 5 of at least an hour, one full 12 h
   run to the power-off, a game with an unsaved position resumed each time, the
   training record after wakes within the usual `gate` step, and battery lost
   overnight against software standby. Then the [latency table](#measuring-it).
8. **Go back** to the current loader if anything fails, or if the owner says no.

If the owner keeps it, the new digest goes to the updater, the card image and the
loader page in one change, and the stub's source joins the release.
