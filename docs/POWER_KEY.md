# How long the power button is held to start

**State, 2026-12-23: source only, on no unit.** dani chose 128 ms, first on A.
**The write on A is on hold** until its [hang of 2026-12-23](#the-hang-on-a) is
explained. A holds the chip's defaults (read 2026-12-23,
nothing written): 26H = `0x16`, so **1 s to start, 6 s to cut power**. The cut
is enabled (22H = `0x16`), and so is the 16 second chip reset (27H = `0x04`).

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
  from finger to menu (from the datasheet, not measured).
- No shorter choice exists. The chip has other switch-on sources, such as a
  cable, which this does not touch.
- The cut-off hold stays as it is: it is the way out of a hang.

## What keeps the value

The datasheet resets 26H only by "POR", when the chip itself loses all power.
So it should survive a normal power-off, and go back to the factory value after
an empty or unplugged battery, or after the 16 second hold that resets the
chip. The next start then needs the old, longer hold once. The July trial below
supports the first part. The battery part is untested.

## The first attempt, July 2026, under muOS

The vendor's Linux programmed 512 ms at every start. A test image changed that
one device tree value to 128. After one start and a normal shutdown, dani
confirmed that a **quick tap switched the unit on**: the chip kept the value
while off (one confirmation by hand, no count or timing in the note, and it
does not name the unit). The full note:
`git show 977a864:docs/history/POWER_BUTTON_DEFERRED.md`.

It was never finished: ten taps, presses that are too short, forced-off, lid
and charging were still to be tested. The notes hold no decision against it.
dani remembers dropping it, but not why, so there may be a reason that is not
written down. ROCKNIX's Linux never writes 26H, so the setting did not come
along with the move, and A is back at the chip's 1 s.

## The hang on A

On 2026-12-23 A stayed black after a restart that followed a trial start from
memory. **The new hold was not on it:** the write program was never run there,
and 26H read `0x16` before the trial. The cause is still being looked for.

Holding the power button did nothing visible, and only the reset button R
helped. How long it was held is not known. With 22H = `0x16` a 6 s hold should
cut the power, so **the way out of a hang is not proven on A**: test it on
purpose before relying on it.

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

## Trial on A

Once the hang is explained and A is free. Its installed build has neither part, so a small program
writes the value over `/dev/i2c-0`:

1. Film one start at 240 frames a second from the press.
2. Write 128 ms, read it back, and check that only bits 1:0 changed.
3. Power off from the menu, leave it off for a minute, start with a short tap.
   Five times. Film one.
4. Read 26H again after a start: it kept the value.
5. Hold the button for 3 seconds at a start: the menu comes up and stays on.
6. From the July list: ten normal taps, a few that are too short, a forced-off
   with a counted 6 s hold, the lid, and a start by plugging in the cable.
7. Carry it closed in a bag for a while.
