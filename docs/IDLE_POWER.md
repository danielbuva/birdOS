# Idle and menu power

What keeps the console busy while nobody presses anything, what can stop, and
what to measure. Battery is the third [priority](../DEV_PLAN.md#performance-priorities):
nothing here may cost latency or memory. Play-time policy belongs to the
[gaming stack](GAMING_STACK.md), standby to the
[power owners](../tools/system/README.md#power-owners).

Labels: **source** was read in our tree or Linux 7.0.11, **guest** ran in an
emulated AArch64 kernel, **device** was measured. **Nothing on this page is known
in milliwatts**, and the only battery figures are voltage differences from the
[first unplugged run on B](#first-unplugged-run-on-b). Wakeups are counts, not energy.

## What still runs at the menu

| Source | Rate | Verdict |
| --- | --- | --- |
| Stick polling | About 290 ADC interrupts/s installed (device, B). About 600 with the [new driver](INPUT_LATENCY.md#sticks) (guest), plus as many short sleeps | Largest by count. The menu ignores sticks. [Pausing it showed no saving](#sticks-rest-without-a-reader-not-merged) |
| Long title scrolling | 6.7 small redraws/s while a long name is selected (source) | Rests while the menu is [dimmed](#menu-dimming) |
| Temperature sensor | 4 interrupts/s, plus one zone poll a second (source) | Keep. The [cooling work](GAMING_THERMAL_PROPOSAL.md) needs it |
| Charge policy | Every 10 s on a cable, every 40 s on battery (source) | Keep. Too rare to matter |
| Launcher, bird-init, bird-dev, controls | None. They block without a timer (source) | Done |
| Console cursor, lockup, hung-task and workqueue watchdogs | Off in the command line or kernel (source) | Done |
| Sound | Output suspends after 5 s in [bird-audio](AUDIO_SESSION.md) (source) | Check that the amplifier turns off |

## What stays powered

- **Backlight.** Probably the largest load at the menu (estimate). The menu
  now [dims it](#menu-dimming).
- **CPU.** Linux has no CPU idle driver here, so an idle core only stops its
  clock and never loses power. A state that takes its power is
  [written, not in a build](#idle-cores-that-power-down). The tick does stop when a
  core is idle.
- **GPU.** The menu draws without it. Panfrost suspends it 50 ms after the
  last job (source). Check that it really is suspended.
- **Wi-Fi and Bluetooth.** Both drivers load about a second after the menu is
  usable, even with radios off (device, C's boot log). Each should power its
  chip down after reading it (source). Loading them only when a radio is
  switched on would spare that and over 1 MB of module memory, but the first
  connection would wait for the load, roughly 0.7 s on C. That is a latency
  cost, so it is not proposed unless the chips prove to draw power while off.
- **USB.** The cable detector uses interrupts on this chip, no polling
  (source). The host controllers load at boot for accessories. Check whether
  they suspend with nothing attached.

## Idle cores that power down

**Host and guest only, 2026-12-22. Not in any build, never run on a unit.** Today
an idle core stops its clock and keeps leaking. The chip can also take the power
off one core at a time. [nuubOS](https://github.com/nuubcore/nuubOS) does that on
an RG CubeXX, the same chip: at an idle menu its cores were without power 74 to
78% of the time, 92% with the screen off (its figures, `7be237d`). It measured
time, not battery, and so far nobody has measured battery.

| Who | Pays | Gets |
| --- | --- | --- |
| A game | Nothing worth a decision: about 100 more instructions on a wake from a timer, about 0.1 µs (estimate), and fewer instructions per sleep than today (guest). No core loses power | Nothing |
| Menu, reader, films, music | The first work on a sleeping core starts later. Declared at up to 0.5 ms, probably far less (estimate), unmeasured | Cores 1 to 3 without power while idle. What that saves is unknown |
| A press at the menu | Nothing, if the launcher runs on core 0 | - |
| Standby from the menu | Nothing | The same, for longer |
| Standby in a game | Nothing | Nothing. The frozen game still holds the cores |
| A card without the option | The same 0.1 µs. The state stays off in the kernel | Nothing |

### How it is kept away from games

1. **Core 0 never uses it.** Every interrupt from the pad, the screen, sound and
   the card goes there.
2. **The kernel starts with it off** on every core, unlike Linux and nuubOS, which
   use it from the middle of the start on
   ([h700-cpu-idle.patch](../tools/system/h700-cpu-idle.patch)). Only a card with
   the option turns it on, for cores 1 to 3, after the menu is usable.
3. **A game holds a zero latency request.** While `/dev/cpu_dma_latency` is open
   with 0 written to it, Linux keeps every core on the clock stop. The write
   also wakes the cores that are down. The kernel ends the request with the
   process that holds it, so a crash can't leave it behind.
4. **The launch owner holds it**, not the game, from before the frontend starts
   until it has ended: `bird-run.h`, and `run-content.sh` for its fallback.
   RetroArch, PSP, DS and ports are games. MPV and the reader are not and don't
   get it. A frontend that forgets, or a port we don't build, is covered too.
5. **The launcher runs on core 0** on a card with the option. It is a real-time
   thread, and Linux leaves those on the core they last ran on, which could be one
   without power. That needs one call when it first goes idle, not at the start.

Points 3 to 5 are not written. `bird-run.h` opens the file close-on-exec, writes a
32-bit 0 and closes it once the game's scope has ended. The script does the same
with `exec 9>/dev/cpu_dma_latency; echo 0 >&9`. These two files wait for the birdOS project,
which owns them; the third only makes sense once B shows a gain.

### What we did not take over from nuubOS and Linux

- **One set of firmware code for both sleeps.** nuubOS has no deep sleep. Ours
  comes on top of [birdOS's](DEEP_SLEEP.md), so there is one loader to approve.
- **A loader without it must change nothing.** Linux would register the state on
  today's loader and then have every idle core ask in vain, without ever
  sleeping. The patch makes the driver step back instead.
- **Its own wake-up timer.** A core without power loses its timer, and Linux then
  borrows another core's, which so has to stay up. Mainline's `timer0` node
  frees it. [cpu-idle.dtso](../tools/system/cpu-idle.dtso) has it, nuubOS doesn't.
- **The times are a guess.** 100 µs in, 500 µs out and 5 ms to be worth it are
  nuubOS's declared values. [core-wake](../tools/a53/README.md#core-wake-isolated-lab-only)
  measures the real one on B, and then the overlay gets it.
- **Still nuubOS's:** the firmware sets up the core's interrupt controller part
  again on each wake. It may be possible to leave out. Not without a unit.

### The firmware

[idle/build.sh](../kernel/uboot-fast/idle/build.sh) takes the output of
[sleep/build.sh](../kernel/uboot-fast/sleep/build.sh) and adds
[tfa-cpu-idle.patch](../kernel/uboot-fast/idle/tfa-cpu-idle.patch).

| BL31 | Bytes | Ends at |
| --- | ---: | --- |
| Without either | 45,161 | |
| Deep sleep | 65,641 | |
| Idle cores | 45,161 | `0x40012000` |
| **Both, for the loader** | **65,641** | `0x40017000`, limit `0x40040000` (256 KiB) |

Host, Ubuntu's GCC 13.3, built twice alike. The sizes don't grow because each
part is padded to whole pages. With the flag off, both earlier files come out
byte for byte. The Mac's compiler gives other bytes and another digest.

The chip exists with two versions of the block that powers cores. The firmware
reads which one it is and handles both.
[cpu-idle.py](../kernel/uboot-fast/check/cpu-idle.py) runs the real BL31 in an
emulator and plays that block: both versions, core 0 to 3, with and without deep
sleep. Going down is about 3,390 instructions, coming back 826, of which 235
run without the data cache. The time the power itself needs is not in that.

**For the birdOS project:** build the deep sleep loader with
`SLEEP_BL31=OUT/bl31-both.bin` instead of `bl31.bin`, so dani approves one digest
for both. Nothing uses the new part until a kernel asks. If the deep sleep trial
fails, `bl31-idle.bin` stands alone.

### In a kernel

[check-cpu-idle-guest.sh](../tools/cloud/check-cpu-idle-guest.sh) runs the default
kernel with the patch on four emulated cores. Without the state nothing
registers. With it, no core uses it during the start, core 0 never does, cores 1
to 3 do once asked, none does while a game's request is held, and it comes back
when the holder ends.

| Instructions | Today | State off | State on | Held for a game |
| --- | ---: | ---: | ---: | ---: |
| One sleep and wake, all of the core's work | 31,800 | 25,900 | 14,400 | 26,900 |
| From the core's own timer to the thread | 5,700 | 5,800 | 6,600 | 5,800 |

Today's kernel lets one more tick run before it stops it, which is where the
larger first number comes from (source). QEMU never takes the power away, so "state on"
leaves out saving and restoring the core.

### The restarts on C

It neither explains them nor is cleared by them:
[what this says about C](C_RESTART.md#what-powering-down-idle-cores-says-about-it).
The state cycles a core's power many times a second, so it stays off C whatever
B shows, until dani decides otherwise.

### Before it can be an option

It is in the configurator as `idle-cores`, hidden. The steps on B are
[B22](HANDHELD_CHECKS.md#3-on-b-speed-and-power). Drop all of it if ten minutes at
the menu show no difference in battery voltage: then it is only risk.

## Standby core parking

**Off from the development build after `cb1bbcd` (dani, 2026-12-22), host
only.** Standby used to take cores 1 to 3 offline while the lid was closed.
Every boot enforces the device contract's value
(`suspend.core_parking_required` in `bird-device-contract.tsv`, compared by
bird-ready, repaired by `bird-storage-policy.sh`), so the change reaches existing cards too, and the seed
for new cards says 0.

- **Why off:** bringing cores back on wake takes milliseconds before the menu
  answers, and CPU hotplug is the path the [C restart](C_RESTART.md) points
  at. The CLAUDE.md rules already forbid it on C.
- **What it gave up:** some standby battery, unmeasured. Without a CPU idle
  driver an idle core only stops its clock, so an offline core saves its
  leakage. Real [deep sleep](DEEP_SLEEP.md) would save far more than parking.
- **No configurator option.** A boot-time contract value cannot differ by
  unit, so "never on C" could not hold, and deep sleep replaces it. Revisit
  only if deep sleep fails and a battery run shows parking is worth it.
- Games are unaffected: standby is the only path that parked cores. The
  `threads` setting is the user's own and stays.

## Menu dimming

Installed on A, B and C since 2026-12-21. dani chose it on 2026-12-21: on by
default, a user option later.

- After a minute without a press the launcher lowers the backlight to raw 25,
  about 1%, the lowest level the brightness keys reach. Games never dim: the
  launcher is not running then. A panel already that low stays as it is.
  Boot starts at 5%, so units left at that level gain little.
- **Any pad button ends it and still does its job.** The launcher unlinks a
  RAM record and writes the old level before it handles that press. Stick
  noise does not count. Volume keys wake it too, and a brightness step starts
  from the user's level.
- Cost: one timer wakeup per idle minute, one more for the kernel's report of
  the brightness change, then none. No wakeups are added to a press.
- `/run/bird/menu-dim` holds the level to return to while dimmed. **Whoever
  unlinks it writes that level**, so the launcher, volume keys, standby and
  `bird-dim` never fight over it. Standby saves the recorded level, not the
  dimmed one. A launcher that exits restores it, and one that starts after a
  crash does too.
- When something else restores the light, the backlight uevent reaches the
  launcher on its battery socket and the minute starts again.

`bird-dim`, over SSH:

| Command | Effect |
| --- | --- |
| `bird-dim wake` | Lights the screen, also out of standby. It may dim again a minute later |
| `bird-dim off` | Lights it and keeps it lit, also after a restart. Use it for longer work |
| `bird-dim on` | Back to the default. Counts from the next press |
| `bird-dim status` | `on` or `off`, then `lit`, `dimmed` or `standby` |

The choice is three bytes in `Bird/state/menu-dim` on BIRD-DATA, absent by
default. The launcher reads it only when a minute has passed, so it costs
boot nothing. **Manage > Hardware > Display > MENU DIMMING** writes the same file (development
build, host only): a press turns it off or on and the menu stays open. The
row shows the value read when its page opens, so a change over SSH shows too.
Before the card is ready the press only says so. The slot launcher does not
dim yet.

**Verified source, not device (task 76):** `bird-dev watch` now ignores
`change` events for `backlight` and `power_supply`, avoiding a udevd start
or timer reset from those events. The netlink reception itself still
wakes the reader. Confirm actual dim/wake behavior and power on a matched
hardware trial. `trial.py` saves and restores raw brightness, so run
`bird-dim off` before a trial.

## The lowest clock probably helps nobody

`ondemand` rests at 480 MHz. On most speed bins 480 MHz has the same 0.90 V as
936 MHz ([table](GAMING_STACK.md#hardware-facts-that-shape-policy)), so a cycle
costs the same dynamic energy at both and the work takes twice as long at 480.
The governor cannot react in less than two ticks, 6.7 ms (source), so a short
menu redraw may finish before the clock rises at all.

Raising the floor to the fastest 0.90 V step could make every button answer
sooner **and** cost nothing, if an idle core really stops its clock. That last
part is what a battery run must show. The right step depends on the unit's
speed bin: 936 MHz on bins 0, 2 and 3, 1008 MHz on bin 5, 792 MHz on
bin 1. On bin 4 it is 600 MHz. Standby keeps 480 MHz.
[bird-perf.h](../tools/system/bird-perf.h) works this step out from the unit's
offered steps (`perf_step(offered, 0)`, host-tested for all six bins), so an
adopted floor needs no per-unit number.

## Reading and listening at full clock

The kiosk start sets the CPU governor to `performance` for every app, the
reader and the player included (source, `bird-run.h`). A page on screen leaves
the cores idle almost all the time, but at 1416 MHz and 1.10 V instead of
ondemand's 480 MHz and 0.90 V. An idle core stops its clock, so what is left
is leakage at the higher voltage (estimate, not measured). Saver mode caps the
reader at 1008 MHz ([modes](GAMING_STACK.md#modes-in-the-launch-owner)).
Putting the reader on ondemand by default waits on B: page turn time at both,
then ten minutes unplugged on one page.

## Sticks rest without a reader (not merged)

**Not in any build.** It was written and guest-tested on 2026-12-21. The code is
kept in two files that no build uses:
[h700-sticks.patch](../tools/system/h700-sticks.patch) for the kernel, and
[h700-sticks-users.patch](../tools/system/h700-sticks-users.patch) for the
launchers, driver, kernel recipe and tests. To try it, run
`git apply tools/system/h700-sticks-users.patch`. It was not merged because the [unplugged run on B](#first-unplugged-run-on-b) found no
difference between polling the sticks and not reading them.

**How it works.** evdev readers can already name the event types they want
(`EVIOCSMASK`), and the controls daemon does. The change has three parts:

- A patch to the pinned Linux 7.0.11. evdev counts whether any open reader of a
  pad still wants `EV_ABS`. The input core parks the poller of a device marked
  "poll reads only axes" while every handle ignores them. Passive observers
  do not count.
- `h700-gamepad.c` marks the pad so (`input_set_poll_axes_only`).
- Both launchers mask their pad reader to `EV_SYN` and `EV_KEY`. A kernel that
  refuses the mask behaves as before.

Properties that a new version should keep:

- Nothing has to be restored. A game, SDL, RetroArch, joydev or the input
  tester opens the pad without a mask, and polling resumes. If the launcher or
  a game crashes, the kernel closes its reader and counts again.
- The first interested reader gets a fresh sample before its open returns, so
  no game sees an old position. That open takes one scan longer, four
  conversions. Games keep the full scan rate.
- Buttons are interrupts and are untouched. Standby's own pause still works.
- A write to the sysfs `poll` file still sets the interval but cannot start
  polling nobody asked for.

**Guest results.** The [gamepad guest](INPUT_LATENCY.md#tests) ran the real
driver with lock checking on through menu, game, joydev, killed readers, sysfs
writes, inhibit and 240 racing opens. Conversions stopped with no stick reader
and resumed with one. The launcher host tests passed with the mask. It never ran
on a device and was not built with the canonical kernel recipe.

**What would reopen it.** Evidence that menu stick polling costs something: a
battery difference beyond the noise, from a better instrument or a longer run on
the current 3 ms driver, which B's run did not have; or
[core power-off](#idle-cores-that-power-down) showing that these wakeups keep
cores from staying down. Then apply the [two patches](#sticks-rest-without-a-reader-not-merged), run the
guest cases above, and on a unit check sticks in a game, the input tester, a
Bluetooth pad and standby and wake. A lighter option without a kernel patch is
to write `0` to the pad's sysfs `poll` in the menu
([input latency](INPUT_LATENCY.md#sticks)), but something must then restore it.

## Measuring it

The cable powers the console, so a battery comparison needs someone to unplug
it. [idle_power.py](../tools/a53/idle_power.py) does the rest on the device. It
turns menu dimming off for the run, alternates settings in ABBA order, records battery voltage, interrupts and context
switches for each window, restores everything and stops if the cable, lid,
screen, a game or a battery under 20% changes the conditions. Its two-second
samples cost the same in every arm. It reports each arm's voltage over the
first one, round by round: above zero draws less. It cannot give milliwatts.

## First unplugged run on B

2026-12-22, installed build, unplugged, 36 one-minute windows, six per
setting, order reversed every other round. Battery 70% to 63%.

**The gauge's current reading does not follow the load** on B: about 447 to
450 mA at the idle menu and in a game alike, and 463 to 482 mA on USB with
little or no battery current. The AXP717 measures current only while charging:
`current_now` is its charger channel, and about 450 is that channel's zero
offset, going by the driver (`axp20x_adc.c`) and datasheet (not tested on a
device). Never read it as discharge. The run used battery voltage, where more
draw reads lower. Going from the menu to a game lowered it about 10 mV.

| Against the current setting | Voltage difference, mV (range of six) | Verdict |
| --- | --- | --- |
| Vagrant Story at 1008 instead of 1416 MHz | +2.9 (+1.0 to +4.4) | Less draw. About 1.2 °C cooler, both near 60 fps |
| Menu, sticks every 10 ms instead of 3 | +0.1 (-2.0 to +1.7) | No difference found |
| Menu, sticks not read | -0.1 (-4.0 to +3.3) | No difference found |
| Menu, lowest clock 1008 instead of 480 MHz | -0.3 (-5.9 to +3.9) | No difference found |

The voltage falls as the battery drains, so ranges are wide and about 1 mV
stays uncertain. Not reading the sticks cut context switches from about 2800
to 50 a second with no visible saving, so [pausing them](#sticks-rest-without-a-reader-not-merged)
was not merged. The
new driver itself was not in this kernel. This says nothing in milliwatts or
hours.

## Needs C

B works too. Unplug at the menu with a short title selected, radios off and
fixed brightness. With the default six rounds each arm takes 7.5 minutes.

Copy the script to `/tmp` on the device, then:

```sh
systemd-run --unit=bird-idle-power python3 /tmp/idle_power.py \
    /storage/bird-data/Bird/log/idle-power.json base poll=3 poll=10 poll=0
```

1. **Sticks: 3, 10 and 0 ms.** B's run found no difference, on a kernel without
   the new input driver (`7f175f2`). Repeat only as a reason to
   [reopen the pause](#sticks-rest-without-a-reader-not-merged); with that driver
   `base` equals `poll=3`, and their difference is the noise.
2. **CPU floor.** Same command with `base floor=936000`. Read
   `scaling_available_frequencies` first and use the unit's own step. Then
   compare `bird-nav-latency.py` at both floors. Adopt it if navigation is
   faster and power is not higher.
3. **Brightness.** One run each at two brightness levels. This says how much
   everything else on this page can matter.
4. **What is asleep.** One minute after boot with radios off, read
   `power/runtime_status` for the GPU (`1800000.gpu`), MMC hosts, `musb` and
   the two USB hosts, `rfkill list` and
   `/proc/asound/card0/pcm0p/sub0/status`.
5. **Count wakeups.** C, 60 s at the menu over USB SSH: 925 timer ticks, 600
   ADC interrupts, 509 function-call IPIs, 125 IRQ-work IPIs and about 2800
   context switches a second. The silent Bluetooth radio adds 10 UART
   interrupts a second until its driver loads on request. The ADC is the
   sticks, item 1. Two reads of `/proc/interrupts` a minute apart at the
   menu. Anything above one a second that this page does not name is new.
6. **Menu dimming.** On a cable is fine for all but the last. Done on C: it
   dims after a minute, `bird-dim wake` restores the level, and neither starts
   udevd. The buttons, lid and power key below still need hands.
   - Set 50% brightness and wait a minute: it dims without a flash. `bird-dim
     status` says `on dimmed`. One d-pad press lights it and moves one row.
   - Dim again, then try each on its own: volume, Menu+volume (steps from
     50%), closing and opening the lid, the power button twice. Each ends at
     the right level and it dims again a minute later.
   - `bird-dim wake` lights a dimmed screen and one in standby. After
     `bird-dim off` and a restart it stays lit. Then `bird-dim on`.
   - Do it once right after a cold boot and once after leaving a game: those
     are two different launchers.
   - No `starting udevd` from bird-dev around a dim or wake.
   - Navigation time from `bird-nav-latency.py` is unchanged while lit.
   - Unplugged, item 3 at 50% and at raw 25 gives the saving.
