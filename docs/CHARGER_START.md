# Charging while switched off: start from the cable

**Built and switched off, 2026-12-25. No build has it and nothing was tried on a unit.** dani asked: could plugging in the charger start the handheld and put it
to sleep, so that birdOS itself holds the charge limit?

## Recommendation

**Start into a charging state: screen off, the ordinary software standby, the charger policy of today.** Not deep sleep.
Keep [the lower charge voltage](../tools/system/README.md#the-limit-while-switched-off) for Shutdown on a cable.

## Does a cable start the handheld?

**It has on A.** After the 2026-12-22 trial A's power chip read `on 0x04` in register 20H
([crash log](CRASH_LOG.md)), and [the datasheet](https://dl.100ask.net/Hardware/MPU/R818-DshanPI-ROSx/AXP717_Datasheet_V1.0_en.pdf)
gives bit 2 as "VBUS inserted" being what switched the chip on. A hangs on the Mac's USB port, so this was not watched.
Whether a wall charger starts an off unit with the lid shut is still [B38](HANDHELD_CHECKS.md) step 3, and needs hands.
The datasheet lets the factory turn this source on or off; no register for it is named.

## Others

| System | On plugging in while off | How sure |
| --- | --- | --- |
| Knulli | Boots fully, also with the lid shut; its command line says `bootreason=charger` ([issue 112](https://github.com/knulli-cfw/knulli-linux/issues/112), RG35XX-SP) | Read |
| ROCKNIX | Has a charge-only power-on, by the title of [a port of it](https://github.com/wilcox101-maker/ReduxOS-Allwinner-H700/pull/102) | Title only; the page could not be fetched |
| muOS | Starts ([forum thread](https://community.muos.dev/t/my-rg-35xxsp-boots-when-put-on-charger/1651)) | Title only |
| Anbernic's system | Not found | |

## The ways

| | (a) Lower voltage at Shutdown (on main) | (b) Charging state in standby | (c) Deep sleep, waking to look | (d) Charge to the limit in (b), then switch off |
| --- | --- | --- | --- | --- |
| Stops at | 4.0 or 4.1 V, not a percent. May be well under 70 (unmeasured, B38) | The gauge's percent, as when on | The percent, but only checked at each waking | The percent, once |
| While plugged in | Nothing runs | Standby, from the charger. Not measured in mW | Less. Not measured | Nothing runs after the limit |
| Wear | Lowest | As today when on | As (b) after the limit | Low. Never topped up again |
| Glance | Charging lamp only | Charging lamp; screen or Power shows the percent | As (b) | Lamp only |
| Power button | Cold start | Menu at once, like a wake | Wake, 0.6 to 0.8 s estimated | Cold start |
| Cable pulled | Stays off | Switches off after a few seconds | Wakes, switches off | |
| Needs | B38 | New state in `bird-standby`, a battery picture | A loader no unit has | (b) |

**Why not (c):** asleep, nothing can stop the charger at a percent. An hourly look could be far past the limit, so it
would have to stay awake until the limit anyway, and deep sleep would then only save mains power.

**Why (b) over (d):** (d) saves mains power and nothing else, and Power is a cold start again.

The lamp: it is the chip's own charging output (Type A: lit only while charging), so it should go out at the limit.
Inferred, not watched on a unit.

## What is built

`BIRD_CHARGER_START 0` in [bird-charger-start.h](../launcher/bird-charger-start.h) keeps every build as before; 1 turns
it on. With it off, the one change on a unit is that `bird-suspend.sh` ignores the new word on an older provider.

| Step | Where |
| --- | --- |
| Once, after the menu: was it the cable alone? (`on 0x04`, cable in, our own charge limit running) | `bird-powerstate` |
| A mark goes on the card before anything goes dark | `Bird/state/charger-start` |
| Battery and percent for 5 s, then the ordinary standby, also with sleep switched off | `bird-standby`, `power charger`, [the picture](../tools/system/bird-charge-picture.h) |
| Power or opening the lid: the menu | As after any sleep |
| Any other button during the picture: an ordinary start, and the press is not passed to the menu | `bird-standby` |
| Lid shut before or during the picture: dark, and the rule below holds there too | `bird-standby`, `/run/bird/standby.charger` |
| Cable gone for 10 s: switch off, also with OFF AFTER off; it is asked before any deep sleep | `bird-standby` |
| Woken by hand: an ordinary session, pulling the cable switches nothing off | `bird-standby` |
| The sleeper leaves `bird-powerstate`'s group, so it lives on if that fails | `bird-powerstate` |
| Power off removes the mark, unless the battery is empty with a cable; a restart writes into it | `bird-init` |
| A game saved by holding Power stays unopened at a charger start; playing something else drops it. RESUME GAME on LAST opens nothing then either | the menu |

Left as an ordinary start: the power button pressed with the cable (the chip records both), a TV, a game already
running. A press on Power during the picture brings the menu and goes no further, held or not.

**Telling it apart costs an ordinary start nothing before the menu.** The cause is one register read. `bird-crashlog`
already makes it once after the menu; `bird-powerstate` makes the same read, also after the menu, only with the switch
on. The menu asks it only when there is a game to go back to, and then looks for the mark and a TV too.

**The mark** is there because the chip keeps the cause through a restart. A restart after a charger start finds it and
starts as usual. So does the start after one that fell over, was forced off or lost the battery: **one failed charger
start cannot repeat itself**, and the next Shutdown clears it. After such a fall the mark is empty, so the menu takes
that one start for a charger start and leaves a waiting game for the next.

## For the boot work

The logo and menu show before the screen goes to the battery. Only the loader can keep the screen dark from the start:
one read of register 20H at every start, about 0.1 to 0.4 ms (estimated from I2C timing, not measured). Not added.

## An empty battery

No level is set, because none is known ([B32](HANDHELD_CHECKS.md) is not run). What holds without one: the charger start
asks less of the cable than the menu it replaces, and the mark stops a second attempt by our software. A start that
falls over before Linux has written the mark is the same as today's, and whether the chip then tries again with the
cable still in is not known. The lower charge voltage at power off stays, under all of this.

With the [empty-battery switch-off](LOW_BATTERY.md) also on, a cable too weak for an empty cell starts the handheld and
the empty battery switches it off. Said while dark, or during the battery picture, it goes off with the cable still in.
**This must not become a loop**, so a power off while the battery reads empty (`/run/bird/battery-empty`) leaves a
**guard** in the mark if the cable is in, if the cable made this start and nobody has woken it (a weak cable may read 0
for a moment), or if the guard is already there. While it is there every start the cable makes is ordinary. It goes with
a reading above 10 % that does not say empty, or with a power off with a battery that isn't. Without that last rule a
weak cable that reads 0 at an ordinary start's power off would make dark and ordinary starts alternate. Played until
empty with no cable and no guard, the mark goes as at any shutdown, so the charger an hour later starts dark: that is
when holding the limit matters. What software can't stop is a chip that itself starts again because the cable is there;
[B38](HANDHELD_CHECKS.md) and B46 look for that. In the guest, with both switches on, weak-cable starts one after another
each switched off again, only the first dark.

`bird-init` can end `bird-standby` while it is still asking for the power off. It took that for a failed power off: the
screen came back on, the note of the cable went (and with it, sometimes, the mark) and a game's resume note too (6 of 18
guest runs). A SIGTERM at that point is now read as the switch-off it is.

`bird-standby` for an empty battery leaves `bird-powerstate`'s group as the charger's sleeper does, so a
`bird-powerstate` that dies does not take a save with it.

## Before it can be switched on

- **A clean Shutdown with the cable in must stay off.** A clean power off removes the mark, except for an empty
  battery with a cable (above). If the chip then started again because of the cable, it would go round: start, empty, off, start. The chip
  decides that, so [B38](HANDHELD_CHECKS.md) step 1 has to pass first, and once more with a nearly empty battery and a
  weak cable.
- [B46](HANDHELD_CHECKS.md) on a unit, and [standby-draw.sh](../tools/system/standby-draw.sh) for what standby draws.
  What a charger feeds with the cable in needs a USB power meter; the handheld can't read it.
- A press tapped and released before the battery shows is not seen. A press held is.

## Checked without a handheld

- [The sleeper](../kernel/rocknix/tests/test-charger-start.py) as built, against a fake panel, cable and battery.
- [Starts and power offs in the AArch64 guest](../tools/cloud/check-charger-start-guest.py), switch off, on, and on with the empty battery's: real
  `bird-init`, `bird-powerstate`, `bird-suspend.sh` and `bird-standby`, with plain files for the chip, cable and panel.
  It is not the complete start: no menu, no full SYSTEM, no charger.
- [The power model](../tools/power-model/README.md) has the charger start.
- The early menu fits its size limit with the switch on.

## What a trial writes to the power chip

Nothing new. The charger enable, input limit and charge voltage are written as `bird-powerstate` writes them today.
No register for the cable start is changed.
