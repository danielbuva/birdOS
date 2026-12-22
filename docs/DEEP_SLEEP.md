# Deep sleep

**Source and host only, 2026-12-22.** No loader with deep sleep has been written
to a card or started on a unit, and dani has approved none. No normal
build makes one. `bird-standby` knows how to use deep sleep, but does nothing
new on today's loader, which does not offer it.

dani decides whether it stays, by [what it adds to latency](#latency).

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
| Stub | fetched, plus [stub-wake-tick.patch](../kernel/uboot-fast/sleep/stub-wake-tick.patch) | [h700-suspend-stub](https://github.com/MagnominusGit/h700-suspend-stub) `712653d1`, GPL-2.0-or-later |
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
`bird-standby` stops the charger and checks that it stopped. A cable wakes the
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
| Power button to a usable menu | 1311.6 ms | 1312 to 1315 ms | About 1 ms, at most 3 |

Today's figures are from [standby on C](BOOT_TO_GAME_HANDOFF.md#software-standby),
in software and not by camera, and the [boot contract](BOOT_CONTRACT.md),
from the start of the ARM counter.

Where the estimates come from:

- **Power button.** The loader reads 20,480 more bytes. At the 23.8 MB/s of
  that read this is 0.9 ms. ROCKNIX's patch also prints messages, about 6 ms of
  serial output on every start. birdOS's copy leaves them out.
- **Deep wake.** The stub waits 2.4 ms in total on the simulated board and
  needs perhaps 5 to 10 ms in all. The panel's own setup file asks for 251 ms of
  waits (120 ms after leaving sleep and 120 ms before the backlight). Other
  devices may take 50 to 150 ms. Then comes today's 0.29 s wake, which may
  overlap in part.

If deep sleep replaced standby from the first second, every short lid close
would pay about 0.35 to 0.5 s more. That is why it does not.

### Measuring it

Use B for both sides, the same build and game, with only the loader changed.
Report median, range and n.

| Wait | How | n |
| --- | --- | --- |
| Interrupt to userspace | `sleep-trial.py run 20 10`, no hands needed | 20 |
| Lid to lit screen, software | `suspend-latest.log`. For a deep wake: `woke_tick` minus RTC word 0x114, over 24,000, plus `boottime_s` of `restored` minus `woke_boottime_ms`. For software standby: `restored` minus `resume-request` | 10 each |
| Lid to first picture | Film lid and screen at 240 frames/s: today within 15 minutes, today after power-off, deep | 5 each |
| Power button to usable menu | `bird-bench.py boot -n 20 --clock` with each loader, and 5 power-ons by hand | 20 + 5 |
| Going to sleep | The same trial as on [C](BOOT_TO_GAME_HANDOFF.md#software-standby), with each loader | 10 each |

For quick deep-sleep trials set `system.shutdown_delay=10` and the running-game
delay likewise, and restore both afterwards.

**Keep it if** the short lid close and going to sleep are unchanged within
their ranges, the start costs no more than 3 ms, and every wake works.

## What the review checked

| Question | Answer |
| --- | --- |
| Does anything else use SRAM A1? | No. BL31 runs from RAM with nothing linked below 0x40000000, which the build now checks, and Linux only describes SRAM C |
| Do the log messages cost time? | Yes, about 6 ms per start and 7 ms per wake. Removed. The stub leaves the same facts in RTC registers |
| Does the patch change BL31 when switched off? | No, the file is byte-identical. The build checks it |
| How much larger is the loader? | 20,480 bytes with the LPDDR4 stub alone, not the 41 KB first noted for two stubs |
| Do ROCKNIX's kernel patches all fit? | 0157 must **not** be used: it hides the power key press that woke the unit, and `bird-standby` needs that press. birdOS already has 0160, 0164 and 0166 in its own form. 0163 is taken without the amplifier switch, which waits 100 ms before a first sound. 0165 is left for later |
| Licence | The stub is GPL-2.0-or-later. A release with it must ship its source. That belongs in the licence inventory and is dani's call |

Host results, with Ubuntu's compiler, so the digests are not those of a
candidate:

- Two clean builds of BL31 and the stub are identical.
- [sleep-stub.py](../kernel/uboot-fast/check/sleep-stub.py) runs the real stub
  against a simulated H700 for four RAM sizes. Its RAM setup writes match the
  first stage's, and clocks and RAM settings come back. RAM that will not sleep
  returns to Linux. A failed wake ends in a watchdog restart. The simulation
  does not model electrical behaviour.
- A full loader with this BL31 passes `fel-image.py`.
- `check-standby.py` covers cable wake, repeated sleep, the reserve, the off
  switch and the refusals, on x86 with a simulated `/sys`. The AArch64 guest run is still owed.
- The kernel patch applies to the exact 7.0.11 build tree and its files compile
  with warnings as errors. The rest of that kernel was not built. The overlay
  changes only the second card's supply and the panel's pins.

## Trial on B

**dani approves the exact loader digest before step 3.** Never on C. Keep the
lid open and the battery between 20% and 60%.

1. **Build on the Mac.** `IN` holds `uboot.tgz` and `atf.tgz` from
   [boot.sources](../tools/system/boot.sources), `gcc-asm.patch` (ROCKNIX's
   `000-use-gcc-for-asm.patch` from `patches.tgz`) and `stub.tgz` from
   h700-suspend-stub at `712653d11230b2450061ddb8e25f31e072da7a48`, packed as
   shown in `sleep/build.sh`. `build.sh` checks all four digests.
   Run it twice in the container of `jump/build.sh`, with its toolchain mount
   and `CROSS_COMPILE=aarch64-rocknix-linux-gnu-`, and compare:

   ```sh
   kernel/uboot-fast/sleep/build.sh IN/uboot.tgz IN/atf.tgz IN/stub.tgz IN/gcc-asm.patch OUT
   ```

   Then build the loader with the item list from the
   [loader page](../kernel/uboot-fast/README.md#build), `sleep` added after
   `package`, `SLEEP_BL31=OUT/bl31.bin` and a separate `OUT`. Keep
   `kernel/work/loader/loader.bin` as it is.
2. **Check the files:** `sleep-stub.py` on this build, `fel-image.py` and
   `spl-read.py` on the loader. Its first stage and U-Boot proper must equal the
   current loader's. Send dani the digest and these results.
3. **Start it.** Prefer [USB boot](FEL.md), which writes nothing, though it is
   unproven on this handheld. Otherwise write B's card under the
   [usual rules](../kernel/uboot-fast/README.md#writing-a-card). A bad loader
   needs the card in the Mac's reader.
4. **Look before sleeping.** `sleep-trial.py status` must list `deep`. Record
   the RAM size and `dram-training.py`, and run the boot benchmark. Set
   `system.suspend.deep=0` until step 6.
5. **Sleep by clock, with today's kernel:** `sleep-trial.py run 1 10`, then
   `run 20 10`. It checks 64 MB of memory each time. Then check screen, sound,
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
8. **Go back** to the current loader if anything fails, or if dani says no.

If dani keeps it, the new digest goes to the updater, the card image and the
loader page in one change, and the stub's source joins the release.
