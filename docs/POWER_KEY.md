# How long the power button is held to start

**State, 2026-12-23: set on A by hand, and it works.** The owner chose 128 ms. A's
26H went from `0x16` (1 s to start, 6 s to cut) to `0x14` (128 ms, 6 s). In
source for every unit from build 16 on. B and C are untouched.

From off, the power chip (AXP717) counts how long the button is down before it
switches the rails on. Nothing of ours runs until then, so no loader or kernel
work can shorten it, and none of our start times contain it.

## The setting

Register **26H**, from the [AXP717 datasheet, V1.0](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf)
and Allwinner's own driver, which agree:

| Bits | What | Choices | Chip default |
| --- | --- | --- | --- |
| 1:0 | Hold to start | **128 ms**, 512 ms, 1 s, 2 s | 1 s, but the factory can burn in another |
| 3:2 | Hold to cut power, if enabled in 22H | 4, 6, 8, 10 s | 6 s |
| 5:4 | Long-press interrupt | 1, 1.5, 2, 2.5 s | 1.5 s |

- Going from 1 s to 128 ms, `0x16` to `0x14`, takes **872 ms** off the time
  from finger to menu (from the datasheet, not filmed).
- No shorter choice exists. The chip has other switch-on sources, such as a
  cable, which this does not touch.
- The cut-off hold stays as it is: it is the way out of a hang.

## What keeps the value

The datasheet resets 26H only by "POR", when the chip itself loses all power.
So it should survive a normal power-off, and go back to the factory value after
an empty or unplugged battery, or after the 16 second hold that resets the
chip. The next start then needs the old, longer hold once. **On A it survived**
every power-off from the menu and a forced one. The battery part is untested.

## The first attempt, July 2026, under muOS

The vendor's Linux programmed 512 ms at every start. A test image changed that
one device tree value to 128. After one start and a normal shutdown, the owner
confirmed that a **quick tap switched the unit on**: the chip kept the value
while off (one confirmation by hand, no count or timing in the note, and it
does not name the unit). The full note:
`git show 977a864:docs/history/POWER_BUTTON_DEFERRED.md`.

It was never finished: ten taps, presses that are too short, forced-off, lid
and charging were still to be tested. The notes hold no decision against it.
The owner remembers dropping it, but not why, so there may be a reason that is not
written down. ROCKNIX's Linux never writes 26H, so the setting did not come
along with the move, and A was at the chip's 1 s again.

## The hang on A

On 2026-12-23 A stayed black after a restart that followed a trial start from
memory. **The new hold was not on it:** 26H
read `0x16` before and after the hang.

The cause was a trial's watchdog left running. Holding the power button did
nothing visible then, for an unknown time. The [6 s cut](#the-trial-on-a) does
work on A when Linux is healthy. It was not tested in a hang.

## The change

- [axp717-power-key.patch](../tools/system/axp717-power-key.patch): Linux's
  `startup` attribute under `/sys/bus/i2c/devices/0-0034/axp20x-pek/` used the
  older chips' register 36H. It now reads and sets 26H bits 1:0, in ms.
  Nothing is read or written at probe.
- [bird-crashlog](../tools/system/bird-crashlog.c), which already runs once
  after the menu at the lowest priority, reads the hold and writes 128 only
  when it differs. The boot path gains nothing. To build without it, revert
  382a6a4f, which touches only that program and its test. The kernel patch
  alone changes nothing on a unit.

**Way back:** `echo 1000 > /sys/bus/i2c/devices/0-0034/axp20x-pek/startup`
in a build without the writer, or unplugging the battery.

**Holding on by habit** is harmless in the code: the kernel clears the press
it slept through, and a release alone does nothing. Holding for the full
cut-off time still switches off.

**The risk is a start by accident**, for example in a bag. 512 ms is the
middle choice and saves 488 ms instead.

## The trial on A

2026-12-23, build 15 with Loader 1, on the cable, written once over
`/dev/i2c-0` with a read back. No other register that was read changed.

| Check | Result |
| --- | --- |
| Quick taps after a power-off from the menu | The owner: all worked (five were asked for; the USB log shows four off periods in all, so the exact count is open) |
| 3 s hold at a start | Stayed on |
| 26H after those power-offs | `0x14`, kept |
| Forced off with a hold of about 10 s, filesystems read-only first | Power cut: 21H `0x01` (power key), link gone once, `ended-without-shutdown` in the crash log |
| Tap after the forced-off | Started once, 26H still `0x14` |

At that last start the owner saw the menu **blink** as it appeared. The logs show one
menu start, one screen set-up and no press or standby. The card's list arrived
0.45 s and the battery state 0.75 s after kernel start, as in the start before.
The cause is open; a filmed start would show it.

Still open: presses that are too short, a start from the lid or by plugging in
the cable, an empty battery, the film from finger to menu, and carrying it
closed in a bag. When testing a forced-off, make the card read-only first
(`sync`, then `u` to `/proc/sysrq-trigger`) and let go before 16 s.
