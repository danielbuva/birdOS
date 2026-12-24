# C's unexplained restart: likely causes

State: **analysis from source, docs and git history only.** Nothing ran on a
unit and no code changed. This ranks causes for the one restart recorded in
[reset evidence](SOURCE_SYSTEM_HANDOFF.md#reset-evidence) and lists the
checks that would confirm or rule out each one. The [stress run on C](#the-stress-run-on-c)
passed on 2026-12-24. Whether C's limits ([the rule](../CLAUDE.md#house-rules)) go is dani's decision.

## What is recorded

- **When:** 2026-12-14, evening Pacific, recorded in e963fad (21:39). The
  PLL fix below was written about 2.5 hours later in e09c329.
- **What ran:** the [software standby](BOOT_TO_GAME_HANDOFF.md#software-standby)
  input-release comparison on C/C packs1, with the **installed** (locked
  vendor snapshot) kernel, not the integrated build. The corrected parallel
  release ran twice in warmup. C restarted "during the next serial control
  after parking", so on the way out of standby: cores 1 to 3 had been taken
  offline and CPU0 and the GPU had been set to `powersave`.
- **Conditions:** last sample 70% (the development cap, limiter active),
  4.10 V battery, 5.19 V USB, 42.3 °C SoC, supplies reported healthy.
- **What was left:** nothing. Linux had a 16 s sunxi watchdog and `panic=5`,
  and the installed system had no RAM or block pstore. A hang caught by the
  watchdog, a panic with a 5 s reboot and a supply cut all look the same.

What the wake path does, in order ([bird-standby.c](../tools/system/bird-standby.c)
`restore()` and `unpark()`): release the input grabs, write the saved CPU and
GPU governors back (a large clock jump up from 480 MHz), then write `1` to
`cpu1..3/online` (PSCI CPU_ON). Entering standby did the reverse:
`powersave` on CPU and GPU, then CPU_OFF for cores 1 to 3. Each cycle
therefore makes two CPU PLL rate changes, two GPU PLL rate changes and up to
six hotplug calls.

## Likely causes, ranked

### 1. CPU or GPU clock switched back to an unrelocked PLL (most likely)

The installed kernel predates ROCKNIX H700 0164 and 0166
([clock transitions](../tools/system/README.md#clock-transitions)). In
Linux 7.0.11 the H616 CCU registers the CPU mux notifier before the PLL
relock notifier, and equal-priority notifiers run in registration order. On
every CPU rate change the mux parks the CPU on the 24 MHz bypass, the PLL is
reprogrammed, and then the mux **returns the CPU to the PLL before the relock
callback has toggled lock enable and waited for lock**. The GPU pair has the
same order. [h700-pll.patch](../tools/system/h700-pll.patch) swaps the order;
the linked 7.0.11 control showed both muxes returning first.

Why it fits:

- The restart came in the one part of the trial that forces the largest
  rate changes: `powersave` (480 MHz) to the saved governor and back, on
  CPU and GPU together, cycle after cycle.
- A core clocked from an unlocked PLL can hang outright or execute garbage.
  A hard hang leaves the 16 s watchdog to reset with no record, and a panic
  reboots in 5 s with no pstore. Both match "nothing left behind".
- The fix was written the same night, and the integrated build applies it
  ([kernel.sh](../tools/system/kernel.sh) line 51). No restart has been
  recorded on C since it moved to builds with the fix, but its trials have
  held CPU0 at 480 MHz, so that is days of evidence, not proof.

Against it: ordinary DVFS also changes the clock, often, and C did not
restart in normal use. The failure would have to be rare, which fits a race
but is not proof. The upstream patch text that explains why ROCKNIX added
0164/0166 was not readable from here.

### 2. A CPU_ON or CPU_OFF call that never returned

The restart came right around `cpu1..3/online` writes. The log only shows
PSCI 1.1 and a successful CPU_OFF entry, which says nothing about CPU_ON.
A secure-world call that wedges the boot CPU with interrupts masked would
starve the watchdog and give the same silent reset. This is why the
reset-evidence notes say not to cycle CPUs on C.

Against it: the same hotplug ran many times in that trial's warmups and
earlier trials on A, B and C without a reset. It cannot be separated from
cause 1 with what was recorded, because both happen in `unpark()` within
a few milliseconds.

### 3. A supply event at the 70% cap (less likely)

The charge limiter had been rewritten that same evening (5829a13, e336f51,
a72cef2), C sat exactly at the 70% cap where the limiter moves the USB input
limit, and wake adds a load step (cores, clock and backlight together). The
notes in a72cef2 also record C restarting with a 2 A input limit while the
host offered 2 mA.

Against it: the last sample showed 4.10 V on the battery and healthy
supplies, and a 70% cell should carry a wake load even if USB input dropped.
One more point leans against a PMIC-level power cut (inference): the AXP717
power-off cause in REG 21H "stays until the PMIC loses all power"
([axp717-reason.patch](../tools/system/axp717-reason.patch)), and C read all
zeros there on 2026-12-22 before its first menu power-off. If the 14 December
event had been a PMIC shutdown, a cause bit would probably still have been
there. That depends on which AXP717 off causes set REG 21H, which is not in
the source.

### 4. Weak DRAM on C (possible, no direct evidence)

C loses about 27% of a RAM pattern across a plain `reboot` while A and B keep
all of it, and nearly the same cells fail each time
([RAM across a restart](CRASH_LOG.md#ram-across-a-restart)). That is within
DRAM refresh rules and may only reflect C's reset path, but it means C's
cells leak faster than A's and B's. A bit error under load would show as an
oops or panic, then a 5 s reboot with no record.

### Ruled out or separate

- **The 20 December restart** when powering off the old installation on USB
  is a separate event, as the source handoff already says.
- **Today's commits** (thermal f7158aa, sound 4faa4f8, power modes fc8cb39,
  kiosk timing 1ae526a) did not exist on 14 December. Thermal and power modes
  do add CPU clock changes in normal play, so cause 1 matters for future
  restarts on every unit, not just C.
- **Low voltage at 480 MHz:** C's later trials held CPU0 at 480 MHz
  without a restart.
- **The stick poll pause:** zero is upstream's stop value for the input
  poller, and resuming only queues the work again.

## What powering down idle cores says about it

[Idle cores that power down](IDLE_POWER.md#idle-cores-that-power-down) use the
same power switch as cause 2, so its source was read against this restart
(2026-12-22, source only).

- **C may never have cut a core's power.** The chip has two versions of the block
  that does it. Today's BL31 uses the register of the first one on every chip.
  If C has the second, CPU_OFF probably left the core powered and
  waiting (inferred from nuubOS's reading of the vendor firmware). Cause 2 would
  then be weaker: a hang in the call is still possible, a fault from cutting power
  is not. `cat /sys/devices/soc0/revision` tells, read only: low three bits 0 is
  the first version. Read it on A, B and C.
- **The idle state separates causes 1 and 2 better than check 7.** With the clock
  held, ten minutes at the menu take cores 1 to 3 down and up many thousands of
  times and never change a clock. A restart there points at core power. None there,
  and one with `ondemand`, points at the clock, or at both together.
- **It proves nothing about C** when B passes. B has never restarted this way.
- **nuubOS is no evidence either way.** It noted one unexplained reboot in a PSP
  game on the day it added the state, and a freeze before it had the state. The
  RAM voltage on that unit was later found too low.

A kernel with this state must have `h700-pll.patch`: a core that comes back during
a clock change on the old order would meet cause 1.

## The stress run on C

**Passed on 2026-12-24**, build 17, C, menu, lid open, USB power, 70%, 40 to 42 °C, one boot: no restart, no kernel error, the same
saves and a clean card afterwards.

| What | Rounds |
| --- | ---: |
| CPU and GPU clock to `powersave` and back, all cores on | 300 |
| Cores 1 to 3 off and on, clocks held low | 300 |
| Both, in standby's own order | 300 |
| Real standbys, 4 s asleep, cores parked (`park_cores=1` in a private copy of the settings) | 10 |

[core-stress.py](../tools/system/core-stress.py) did the first three. It writes each step to the card before doing it, since C's memory
does not survive a restart, and holds the chip's watchdog, which birdOS leaves off: without it a hang lasts until someone holds the button.

What it does not show. The cause is not proven gone, the restart only no longer comes easily with a kernel that has the PLL fix. The old
kernel was not run, so the fix is not proven to be the reason. Panel and inputs took part only in the ten standbys. C's chip reads
revision 2 (`/sys/devices/soc0/revision`, 0x00000002), the second version of the power block, so by the section above CPU_OFF probably left
its cores powered: a fault from cutting power is still untested here.

## Checks that would confirm it

On C (read only, no hotplug or sleep):

1. Confirm the 14 December kernel: in C's recovery reference on the Mac,
   check that its `ccu-sun50i-h616` registers the CPU mux notifier before
   the PLL notifier (the README's linked probe). Confirm the installed
   alpha kernel was built with `h700-pll.patch`.
2. Read the PMIC cause and the unit's clock table:
   `cat /sys/bus/i2c/devices/*-0034/power_reason` and
   `cat /sys/devices/system/cpu/cpufreq/policy0/scaling_available_frequencies`.
   Compare the speed bin with A and B. Check the AXP717 datasheet for which
   off causes set REG 21H, which settles how much the zeros mean.
3. Check the watchdog: `cat /sys/class/watchdog/watchdog0/{timeout,state}`
   and which process holds `/dev/watchdog`, if any.
4. Check C's saved settings. Up to `cb1bbcd` the device contract made every
   boot write `system.suspend.park_cores=1`, so closing C's lid in standby
   hotplugged its cores against the CLAUDE.md rule. The contract now says 0
   ([standby core parking](IDLE_POWER.md#standby-core-parking)), and the next
   boot of a build after it rewrites the setting on every card, C included.
   Confirm it reads 0 after that boot.
5. After any future restart, read `Bird/log/last-restart.txt` and
   `Bird/log/crash/` first. On C the card note tells a crash from a clean
   restart even though RAM is lost.

On B, then A, with disposable data and stable power (separates causes 1
and 2):

6. Clock only: hold all four cores online and loop `powersave` and the saved
   governor on CPU and GPU, a few hundred cycles, once with the vendor
   kernel and once with the current kernel.
7. Hotplug only: hold CPU0 at 480 MHz with the GPU fixed and loop cores 1 to
   3 offline and online, the same number of cycles.

A restart in 6 with the vendor kernel and none with the current one points
at cause 1. A restart in 7 points at cause 2. Neither run is a reason to lift
C's restrictions by itself: that needs the same runs on C, which is dani's
call.

Needs Mac: checks 1 to 5 on C and 6 to 7 on B.
