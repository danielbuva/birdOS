# Charging while switched off: start from the cable

**Study, 2026-12-24. Nothing here is built.** dani asked: could plugging in the charger start the handheld and put it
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

## Telling a charger start apart

An ordinary start must not pay for it.

- **In Linux, after the menu (first version).** `bird-powerstate` already runs then. It reads
  [`power_reason`](CRASH_LOG.md) once: `on 0x04` with the cable in and no button pressed since means a charger start.
  Nothing is added before the menu. The cost is on the charger start: the logo and menu show for a moment first.
- **In the loader (later, only if that moment bothers).** One register read at every start, about 0.1 to 0.4 ms
  (estimate from I2C timing), to keep the screen dark from the beginning. It costs every start something, so not first.

**Trap:** 20H survives a restart on A and B (C reads zeros). Restart after a charger start would look like another one.
Restart has to leave a mark that the next start consumes.

## (b) in steps

1. Charger start seen: show a battery picture with the percent for a few seconds, then ordinary standby.
2. The charger policy ticks as it does in standby today and stops at the limit.
3. A button or the lid shows the picture; Power goes to the menu.
4. Cable gone: switch off after about 10 s, not after OFF AFTER.
5. A flat battery: the same path. It starts less than the menu does today.

If Linux hangs in this state, the charger stays on at 4.2 V, as when the handheld is on today.

## What a trial would write to the power chip

Nothing new. The charger enable, input limit and charge voltage are written as `bird-powerstate` writes them today.
No register for the cable start is changed.
