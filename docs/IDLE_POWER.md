# Idle and menu power

What keeps the console busy while nobody presses anything, what can stop, and
what to measure. Battery is the third [priority](../DEV_PLAN.md#performance-priorities):
nothing here may cost latency or memory. Play-time policy belongs to the
[gaming stack](GAMING_STACK.md), standby to the
[power owners](../tools/system/README.md#power-owners).

Labels: **source** was read in our tree or Linux 7.0.11, **guest** ran in an
emulated AArch64 kernel, **device** was measured. **No saving on this page has
been measured on a battery.** Wakeups are counts, not energy.

## What still runs at the menu

| Source | Rate | Verdict |
| --- | --- | --- |
| Stick polling | About 290 ADC interrupts/s installed (device, B). About 600 with the [new driver](INPUT_LATENCY.md#sticks) (guest), plus as many short sleeps | Largest by far. The menu ignores sticks. [Change ready](#sticks-rest-without-a-reader) |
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
  clock and never loses power. Deeper states stay off the table until the
  [reset](SOURCE_SYSTEM_HANDOFF.md#reset-evidence) is explained. The tick does
  stop when a core is idle.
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

## Standby core parking

**Off from the development build after `cb1bbcd` (dani, 2026-12-22), host
only.** Standby used to take cores 1 to 3 offline while the lid was closed.
Every boot enforces the device contract's value
(`suspend.core_parking_required` in `bird-device-contract.tsv`, read by
`mount-storage.sh`), so the change reaches existing cards too, and the seed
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
boot nothing. **Tools > MENU DIMMING** writes the same file (development
build, host only): a press turns it off or on and the menu stays open. The
row shows the value read when Tools opens, so a change over SSH shows too.
Before the card is ready the press only says so. The slot launcher does not
dim yet.

**For the supervisor, before installing:** `bird-dev watch` starts udevd for a
`change` event on any device with a udev record. If the backlight has one,
every dim and wake would run udevd for 30 seconds, as brightness keys may
already do. Skip `backlight` next to `power_supply` in `watch()`; nothing here
listens for it. `trial.py` saves and restores raw brightness, so run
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
speed bin: 936 MHz on bins 0, 2 and 3, up to 1032 MHz on bin 5, 792 MHz on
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
reader at 1008 or 1032 MHz ([modes](GAMING_STACK.md#modes-in-the-launch-owner)).
Putting the reader on ondemand by default waits on B: page turn time at both,
then ten minutes unplugged on one page.

## Sticks rest without a reader

Ready on branch `claude/project-thread-517b2a`, not on `main`. The gaming
thread [accepts it](GAMING_STACK.md#workload-aware-optimization-manager) once a
device shows that menu polling costs measurable power.

evdev readers can already say which event types they want. The controls daemon
does. The branch lets the launcher do the same and lets the kernel pause the
pad's poll while every open reader ignores the sticks.

- Nothing has to be restored. A game, SDL, RetroArch, joydev or the input
  tester opens the pad without such a mask, and polling resumes. If the
  launcher or a game crashes, the kernel closes its reader and counts again.
- The first interested reader gets a fresh sample before its open returns, so
  no game sees an old position. That open takes one scan longer, four
  conversions. Games keep the full scan rate.
- Buttons are interrupts and are untouched. Standby's own pause still works.
- A write to the sysfs `poll` file still sets the interval but cannot start
  polling nobody asked for.

The [gamepad guest](INPUT_LATENCY.md#tests) runs the real driver through menu,
game, joydev, killed readers, sysfs writes, inhibit and 240 racing opens with
lock checking on: scans stop at zero without a reader and resume with one.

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
to 50 a second with no visible saving, so the branch below stays unmerged. The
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

1. **Sticks: 3, 10 and 0 ms.** Needs the kernel with the new input driver
   (`7f175f2`). There `base` equals `poll=3`, and their difference is the
   noise. If 0 beats 3 by more than that, merge the branch, then check
   sticks in a game, the input tester, a Bluetooth pad and standby and wake.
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
