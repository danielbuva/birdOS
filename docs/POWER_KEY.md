# How long the power button is held to start

**State, 2026-12-23: source only, on no unit.** The first write to a unit's
power chip waits for dani's yes. A holds the chip's defaults (read 2026-12-23,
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
chip. The next start then needs the old, longer hold once. To be confirmed on A.

## The change

- [axp717-power-key.patch](../tools/system/axp717-power-key.patch): Linux's
  `startup` attribute under `/sys/bus/i2c/devices/0-0034/axp20x-pek/` used the
  older chips' register 36H. It now reads and sets 26H bits 1:0, in ms.
  Nothing is read or written at probe.
- The writer is not on `main` yet, so no build changes a unit before dani's yes.
  It waits on branch `dani/project-thread-cswe62`: `bird-crashlog`, which
  already runs once after the menu at the lowest priority, reads the hold and
  writes 128 only when it differs. The boot path gains nothing.

**Way back:** `echo 1000 > /sys/bus/i2c/devices/0-0034/axp20x-pek/startup`
in a build without the writer, or unplugging the battery.

**Holding on by habit** is harmless in the code: the kernel clears the press
it slept through, and a release alone does nothing. Holding for the full
cut-off time still switches off.

**The risk is a start by accident**, for example in a bag. 512 ms is the
middle choice and saves 488 ms instead.

## Trial on A

After the loader trial there has ended, and after dani's yes:

1. Film one start at 240 frames a second from the press.
2. Write 128 ms, read it back, and check that only bits 1:0 changed.
3. Power off from the menu, leave it off for a minute, start with a short tap.
   Five times. Film one.
4. Read 26H again after a start: it kept the value.
5. Hold the button for 3 seconds at a start: the menu comes up and stays on.
6. Carry it closed in a bag for a while.
