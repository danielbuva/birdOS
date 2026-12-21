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
| Long title scrolling | 6.7 small redraws/s while a long name is selected, forever (source) | Stopping after a few passes is a visual change, so it is dani's choice |
| Temperature sensor | 4 interrupts/s, plus one zone poll a second (source) | Keep. The [cooling work](GAMING_THERMAL_PROPOSAL.md) needs it |
| Charge policy | Every 10 s on a cable, every 40 s on battery (source) | Keep. Too rare to matter |
| Launcher, bird-init, bird-dev, controls | None. They block without a timer (source) | Done |
| Console cursor, lockup, hung-task and workqueue watchdogs | Off in the command line or kernel (source) | Done |
| Sound | Output suspends after 5 s in [bird-audio](AUDIO_SESSION.md) (source) | Check that the amplifier turns off |

## What stays powered

- **Backlight.** Probably the largest load at the menu (estimate). It changes
  only by hand today. Dimming after a minute without input is a visible
  change and would need dani's yes. The first button must restore it at once.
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
alternates settings in ABBA order, records power, interrupts and context
switches for each window, restores everything and stops if the cable, lid,
screen, a game or a battery under 20% changes the conditions. Its two-second
samples cost the same in every arm. The gauge is uncalibrated, so compare arms
and never quote its absolute numbers.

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
5. **Count wakeups.** Two reads of `/proc/interrupts` a minute apart at the
   menu. Anything above one a second that this page does not name is new.
