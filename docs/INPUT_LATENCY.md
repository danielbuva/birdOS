# Input latency

How a button or stick reaches a game, what each step costs, and what is left.
Started 2026-12-21. Labels: **guest** is the real driver in an emulated
AArch64 kernel with simulated lines, **source** was read, **device** was
measured on a handheld. The driver change below is installed on A, B and C
since 2026-12-21 (v6.23-i19f7bd7).

## The path

| Step | Cost | State |
| --- | --- | --- |
| Contact to interrupt | One 32 kHz filter sample or two, about 0.03 to 0.06 ms (estimate) | Leave. It rejects electrical noise |
| Driver, press | Was 5 ms after the **last** bounce. Guest median 7.88 ms before, 0.30 after, with 1 ms of bounce (n=200) | Changed |
| Driver, release | 5 ms after the last bounce (guest 5.4 ms) | Kept on purpose |
| Driver, sticks | Asked for 10 ms, really scanned every 13.65 (guest). Now 6.72 | Changed |
| evdev to reader | One wakeup, or nothing for a game that reads each frame | Nothing to win when idle |
| Menu wakeup while other programs run | Waited for their time slice. The menu requests real-time priority 1 on entering the event loop at boot and on entry for later starts ([guest numbers](../launcher/README.md#after-a-move)) | Changed |
| RetroArch or SDL read | Waits for the next frame's read, 0 to 16.7 ms at 60 Hz | [When the game reads](#when-the-game-reads) |
| Game, buffers, display | About 2.5 frames in the [Game Boy probe](GAMING_STACK.md#inherited-settings) | Gaming thread |

That probe injects events above the driver, so its 41.03 ms never included
the old debounce, and it will not show this gain.

## Buttons

[h700-gamepad.c](../tools/system/h700-gamepad.c) reports a press on its first
edge if the line really reads down. Then the old 5 ms timer settles it.

- Releases still wait. A worn contact that opens briefly while held must not
  release the button. It also keeps every press visible for at least 5 ms.
- After a release, the driver waits another quiet 5 ms before it trusts a
  first edge again. A late release bounce therefore needs 5 stable ms to count
  as a press, as before.
- A pulse that has already gone when the interrupt reads the line is ignored.
  One that is still there now becomes a 5 ms press. The old driver hid it.
  This is the one new risk, and only hardware can rule it out.
- The H616 must switch a pin's mux to read it, and an edge can be missed
  meanwhile. The timer starts after that read and corrects the state. At
  most four early reads happen before the line rests.
- **A held button is read again every 50 ms** (in source, in no installed build). The timer's own
  read switches the mux too. If the release fell inside it and the edge was
  lost, nothing read the line again and the button stayed down until its next
  press. Now it is reported at most 55 ms after the release, after two reads
  5 ms apart, and the kernel log says `let go with no edge`. A press never
  comes later. A release can, very rarely: each look switches the mux again, so
  if the chip does lose edges, a look can lose one that the quiet driver would
  have seen, and it then arrives up to 55 ms late. Otherwise releases that
  have their edge are timed as before, and with nothing held nothing wakes. A held button costs 20 timer wakeups a
  second. In the guest, a release hidden during a read left the button down
  for good before and now arrives (60 ms after a press held for 5 ms). Whether
  the H616 really loses such an edge is not measured.

## Sticks

On the RG35XX SP the driver skips the two unwired stick buttons before it requests any GPIOs
or interrupts for them. Their codes stay in the pad's capabilities. Neither can start a chord
while Menu is held. The D-pad can still [move the left stick](DPAD_STICK.md).

Linux poll work sleeps in whole ticks plus one. At 300 Hz, 10 ms became four
ticks. B agrees: its ADC fired [about 290 times a second](GAMING_STACK.md#first-baselines-on-b),
which is 72 scans of four axes, or 13.8 ms. The shortest poll interval, 3 ms,
scans every two ticks. A movement reached evdev in 4.93 ms instead of 8.53
(guest medians, n=200).

**While a stick is held out it can be read twice as often** ([h700-sticks-between.patch](../tools/system/h700-sticks-between.patch),
guest, in no build). Poll work can't run on every tick, so a timer adds one scan half way between two polls. It runs only
while a stick is out of its dead zone: at rest, in the menu, with polls slowed or paused, nothing more happens. The guest now counts instructions,
which takes the host's stalls out of the times, so these are lower than the ones above:

| A held stick moves (n=200) | Scans | Median | p95 | Worst |
| --- | --- | --- | --- | --- |
| Today | every 6.67 ms | 3.15 ms | 6.14 | 6.59 |
| With the patch | every 3.33 ms | 1.53 ms | 3.07 | 3.23 |

Lock checking, 50 closes with a stick held and a pause in mid-scan passed. The cost is up to 1,200 ADC interrupts a second instead of
600 while a stick is held. It lands with the next kernel that is built for a trial, not alone.

This doubles the ADC interrupts, also in the menu, which does not use the
sticks. The launch owner can win that back without touching games: write
`0` to the pad's sysfs `poll` in the menu and `3` at launch, and restore on
exit. The input tester and controller wake need checking first. Standby
already pauses and restores whatever value it finds.

## When the game reads

1. **RetroArch already polls late.** In the pinned source,
   `config.def.h` sets `DEFAULT_INPUT_POLL_TYPE_BEHAVIOR` to 2.
   `core_run` clears a flag before the run. The first input state request
   polls the pad, then all requests see the same sample. A run that asks
   for nothing polls at the end. A core can override this, as can a
   configuration file. With 0 the poll comes before the run. With 1
   it is up to the core to call the poll callback.
2. **A later run can get a newer sample.** Compare the pad read, the
   core's answer for A, the first picture with the new color and its flip
   in the [button test](../tools/a53/press/README.md#when-the-game-reads).
   A game that still draws the old color has its own delay. Moving the
   whole run with [frame delay](FRAME_LATENCY.md#late-reading) keeps the
   core's idea of when a button changes intact. Reading again halfway
   through emulation could give two different answers in one run.
   For other games, [compare the same scene with and without a press](../tools/a53/press/README.md#a-games-own-delay).
   The first differing row shows how many more runs the game needed.
   Its position in the source image still has to be mapped to the screen
   before estimating the scan to that row.
3. **Very short taps can vanish in RetroArch.** Its udev driver keeps only the
   latest state, so a press and release between two reads are both lost. That
   needs a tap shorter than one frame, or a long stall. If a trace ever shows
   one, hold the release until the next read. Do not patch it without that.
4. **SDL needs no change for latency.** It drains evdev on each event pump and
   keeps both edges. Kiosk games read the pad directly, not through the
   compositor.

## Tests

`check-gamepad.c` runs the callbacks through bounce, blips, noise and read
errors in the normal host tests. The opt-in guest also covers the real input
core, timers, closing with a timer pending, and lock checking:

```sh
tools/cloud/check-gamepad-guest.sh LINUX_7.0.11_TREE OUTPUT_DIR [OTHER_DRIVER.c]
```

`STICKS=0` before it tests a handheld without sticks: axes at rest and no ADC reading at all.

Emulated CPUs stall, so it repeats disturbed rounds and says how many. Compare
its times with each other, never with a handheld.

## Needs C

These need a kernel built with this driver.

Done on C on 2026-12-21: item 1, no button interrupt in 60 s at rest. Item 4,
600 ADC interrupts a second. Item 6, `SCHED_FIFO` 1, and event to pixels with
injected presses (n=40) 3.2 ms median, 3.4 ms p95 at rest, 2.0 and 4.2 ms with
four busy loops. One press in each run read about 350 ms, the spacing of the
presses, so it probably changed nothing on screen. No old launcher was run
beside it, and sound was not checked.

1. At rest for a minute, no button events in `evtest`, and the 17 button
   counts in `/proc/interrupts` do not move. A climbing count would mean the
   mux switch itself makes edges.
2. Press every button at least 20 times, including light and slow presses and
   held diagonals. One press and one release each. Shake the unit and work the
   lid with nothing pressed: no presses.
3. Hold each button for ten seconds: no release.
4. With sticks at rest: about 600 ADC interrupts a second. Time the menu's CPU
   use and, on battery, its power at `poll` 3, 10 and 0.
5. Standby and wake with a stick held, then check that `poll` returns to 3.
6. The menu, which needs only the new launchers: `chrt -p` shows `SCHED_FIFO`
   priority 1. Run `bird-nav-latency.py -n 100` at rest, then with four
   `nice -n 0` busy loops, old launcher against new. Repeat during the first
   ten seconds after boot. Check sound for dropouts while moving fast.
7. Button to light with a 240 fps camera, old kernel against new, in the menu
   and one Game Boy game. The driver's gain is before the evdev timestamp, so
   no software probe can see it.
