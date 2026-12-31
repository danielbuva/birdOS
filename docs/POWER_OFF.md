# From the press to off

Every step of Quit > Shutdown, what it waits for, what was cut on 2026-12-24 and what is left. The end is a handheld
that is really off with a card that is safe. The screen goes dark at the first step, which is all a person sees.
Restart takes the same road up to the last row.

The cuts are in build 20 and later. Times marked E are estimates, from source and from what
programs cost to start on C. **Power off has never been timed to its real end.** One number exists: on C a restart
took 265 ms from the request to the last USB reply (n=5), and USB ends before the panel and the power chip.

## Every step

| # | Step | Code | Waits for | Before | Now |
| --- | --- | --- | --- | ---: | ---: |
| 1 | Menu ends with 11 | launcher | Nothing | 1 ms E | same |
| 2 | End a game that is still open (never from the menu), refuse if a save is in doubt, light off | `request_poweroff` | Nothing. **The screen is dark** | 1 E | same |
| 3 | Log line, governor, playtime note | same | One small write each | 2 E | same |
| 4 | Saves still being written | `bird-scope save` | The writer and the card. Usually there are none | 0 | same |
| 5 | Settings equal to their copy? | `bird-save-config.sh`: three programs | Reading two small files | 25 E | 1 E |
| 6 | Ask PID 1 | `timeout`, then `systemctl` | Its answer | 18 E | 9 E |
| 7 | TERM to everything, wait until all have ended | bird-init | The slowest program. `bird-powerstate` sets the charge limit for the time it is off here | that + 5 to 15 E | that |
| 8 | Write everything out, mark the start as cleanly ended | `put_card_away` | The card | Not measured | same |
| 9 | Unmount, read-only, empty the card's cache | same | The card | Not measured | same |
| 10 | Kernel stops its devices | `device_shutdown` | **The panel's sleep, 120 ms + 1 ms**, then the card's power | 121 + the rest | 121, or about 0 with the trial |
| 11 | Power chip cuts the power | `axp20x_power_off` | The chip | Not measured | same |

In step 7, PID 1 read `/proc/*/stat` of every process, kernel threads too, and then slept 10 ms, until nobody was left. The
last process to end is always a child of PID 1, so its SIGCHLD now ends the wait.

Step 10 is the panel driver's `ENTER_SLEEP` and `msleep(120)`. The panel needs that time before its power goes. We
don't shorten it.

## What was cut

1. **Wait for the last process, not for a clock** (step 7). TERM, up to 21 s, KILL, up to 5 s. 21 s
   is what `bird-scope` gives a live save. The old "10 s" lasted 11 to 13 E, since it also read `/proc` every round.
   During that wait PID 1 gives the Wi-Fi daemon (`iwd`) its usual 100 ms to stop. It normally waits a fixed
   second after TERM and has no persistent state to save. Only the service's own process can be ended early.
   Its deadline runs alongside the wait for games and other writers.
2. **Settings compared without a program** (step 5). bash compares the two files itself. A difference, a missing or empty
   file or a zero byte starts the script as before. The log keeps its lines, so `bird-bench.py shutdown` reads it.
   Before replacing a settings backup, the script checks the copy for a complete last line,
   invalid bytes and a missing host name. A failed check leaves the previous backup in place.
3. **No `timeout` around `systemctl --force`** (step 6). The client now gives up by itself after 2 s for asking and 2 s for
   the answer. That also holds for its other calls.
4. **Off by default: the panel sleeps from the press** (step 10). The same 120 ms, beside steps 3 to 7 instead of after
   them. Not beside 8 and 9: the process writing `blank` is inside the driver for the whole wait, and PID 1 ends step 7
   only when it too has ended (from the source, not run). The file `/run/bird/panel-early` turns it on until the next start. A refused or failed shutdown wakes the panel
   before the light. It is off because no unit has blanked its panel this way.

Together 35 to 50 ms E without the trial and up to 120 more with it.

**Checked** in a guest with the real bird-init as PID 1 over exFAT, with the root and `/storage` as images on it
([check-session-note-qemu.py](../tools/system/check-session-note-qemu.py)): eleven endings, among them 24 programs of which
half are orphans, one that writes its save 400 ms after TERM, or 12 s, and one that ignores TERM. Every save was whole at the
next start and the volume was marked clean after every orderly ending. The host test covers the settings,
the refusals and the panel. No unit has run it.

## A card pulled after the dark

The screen is dark at step 2, and the card is still written to until step 9. Somebody who takes the card out in between
to copy games did nothing wrong. Until build 36 the program of step 6 could then not be read from the card any more, the
supervisor took that for a refusal, and the menu came back from memory, with the light on and over whatever card was put
in next.

Now the supervisor tells PID 1 by a signal at step 2 that a power off (50) or a restart (51) begins. PID 1 starts a small
process that keeps all of its code in memory and looks every 50 ms whether `/sys/block/mmcblk0` is still there. If it
isn't, nothing is left to write and 0.3 s later it asks the kernel to switch off (or restart). Not sooner: Linux takes the
disk away first and the rest of the card after it, and a power off in between stops the kernel, which then restarts. After a refusal (52) it looks
for three more seconds, since Linux takes a pulled card away a moment after its reads begin to fail, and the light stays
out for that long if the program could not be started at all. Without a request to switch off nothing of this runs.

The pull itself is like a power cut at that moment: what holds for a save then holds here
too ([DATA_V1](DATA_V1.md)). What only the memory still had is gone.

[check-card-pulled.py](../tools/cloud/check-card-pulled.py) starts a finished build whole in the emulator, chooses Quit >
Shutdown with the buttons and takes the card away at different moments. A card pulled while the menu runs, with nobody
switching off, is not covered by this.

## A goodbye on the screen (in no build)

The owner asked for it on 2026-12-24, and on 2026-12-25 saw every look's picture and likes them all. The picture is a small program of its own: `bird-launcher.c` built with
`-DBIRD_GOODBYE` ([bird-goodbye.h](../launcher/bird-goodbye.h)) draws one still picture and ends. No start reads it,
and the early and final launchers are byte for byte what they are without it. The plain one is 15 KB (8 KB packed),
`build-bird-local-binary.sh --build goodbye`; a look's is `BIRD_GOODBYE_PROGRAM=1 tools/look/build.sh`, 75 to 570 KB. A look's picture is what it shows before the buttons work and one word in its own lettering, in the place of any
name it writes (`LOOK_SAYS`); plumage and, without its art pack, artbook get the plain one, and Phoebe's is not drawn.

For the menu's own Shutdown `request_poweroff` starts the program beside the chosen menu (`goodbye` in a theme's
folder) or `/flash/bird/bird-goodbye`, leaves the light on and waits for nothing. No file, as in every build so far,
and the light goes out at once. A theme chosen in the early menu
whose folder is not known yet gets the plain one. Restart, the sleep timer,
a held button and the empty battery show nothing new. PID 1 ends the program with everything else.

The picture stays until the kernel puts the panel to sleep (step 10), or only until step 7 with the switch below. How
long either is on a unit is not measured: P1 with the marks of steps 7 to 9 tells, and P3 by eye. Nor is the read of
the program from the card while the saves are written.

**Owed before it is switched on:**

1. A build that puts `/flash/bird/bird-goodbye` and each theme's `goodbye` on the card and in its inventory.
2. On A, P1 with the marks of steps 7 to 9, with and without the file: switching off gets no longer and saves are whole.
3. On A, P3 by eye: how long the picture shows, and that it looks right on the panel.

The panel switch below is separate and has its own check.

## The panel beside the card (off)

With `/run/bird/panel-beside` there, PID 1 darkens the panel once every program has ended (step 7), in a process of its
own, and waits for it only after the card is put away, at most 1 s. A panel still not done then is left to it: PID 1
does not call `reboot()` itself, which would probably wait behind the same driver, but takes its way past a stuck card
(a process calls `reboot()`, a forced restart after 5 s, also when a power off was asked for). The panel's 120 ms run beside steps 8 and 9, so a
power off or restart gets shorter by the time those take, up to 120 ms. It does not depend on the goodbye. The driver
allows it: its whole power-down, ENTER_SLEEP, the 120 ms, reset and supply off, is done by the one write to
`fb0/blank` (from the source). `panel-early` (step 10, idea 4) can't give this gain: PID 1 waits for the supervisor's
writer before step 8.

**Not known until a unit has run it:** what is gained (P1: from `all ended` to `card put away`, at most 120 ms),
and that a panel blanked this way, with the card written while the driver holds the console's lock, is fine.

**Before the switch goes on, on A:** the guest's stuck panel is only a long sleep in the panel's place, not a driver
that really hangs. That PID 1 still gets the handheld off then is not seen until a unit shows it.

**In a guest** ([check-session-note-qemu.py](../tools/system/check-session-note-qemu.py)), with a 120 ms sleep in the
panel's place, the card is put away while it sleeps: `all ended` 8 ms, `card put away` 106, `panel asleep` 137. A
program that can't end for 120 ms holds `all ended` back that long.

## A game still open

Quit > Shutdown never meets one, and standby ends it first. `supervisor.sh --request-reboot` over USB (`bird-bench.py
shutdown`) can. For RetroArch, builds up to 19 refuse it: its folder `/run/bird/unsaved-ID` stands as long as it runs. **A save
could only be lost when PID 1 is asked directly**, with `systemctl --force reboot` typed over USB: TERM reaches the game and its
owner, the owner sends a second one, and RetroArch leaves at once at a second TERM, in the middle of its save. The state on the
card then stays the one before it. Programs without the folder (DS, ports, apps) got both TERMs from the request too; whether one of
them minds is not known. Since build 20:

1. **The request ends the game first**, with the script of the exit buttons, before the light goes off, and then waits for its
   save as for any other. If the script can't tell (its status 2) and a content group still has processes, the request is refused,
   once per start (`/run/bird/shutdown-refused-game`): the next one goes on, and PID 1 still gives everything its 21 s.
   A record without a game, of another start or torn, holds nothing up, and the script gets 27 s at most.
2. **RetroArch ignores a second TERM** ([bird-leave.patch](../tools/system/bird-leave.patch)). Whoever asks kills one that does not
   leave: `bird-scope` after 4 s, or 20 with a live save, PID 1 after 21.

[test-shutdown-open-game.py](../kernel/rocknix/tests/test-shutdown-open-game.py) runs the real bird-init as PID 1 of its own
namespaces with the real request, script and `bird-scope`, and a stand-in for the game with RetroArch's folder. Asked of PID 1 directly the save
is lost, with the request it is whole at a restart and a power off. A deaf game is killed after 4 s and three kinds of stale record
hold nothing up. The second change compiles, but RetroArch has not run with it: P5.

## After a game that crashed

**Builds up to 19 can't be switched off after RetroArch crashed or was killed**, also by the 4 s limit or for lack of memory. Its folder
stays, and Shutdown, Restart and the sleep timer's power off refuse until the button is held. Since build 20:

| What is in the folder | What happens |
| --- | --- |
| Nothing, the usual case | The game's owner removes it once the game's group is empty, or whoever cleans up after a dead owner. The request also passes over it |
| A state that is complete, with its `job` | Written to the card as always, before power off |
| Anything else: a state or battery save the card refused, or one cut short by the kill | Copied whole to `Bird/unsaved/START-ID` on the data partition, then power off goes on. START is the start's first eight digits: an ID alone comes back in other starts. `0.path` names the save it belongs to. It never replaces one by itself, as nobody knows which is newer or whole. On a full card the [room held for saves](DATA_V1.md#room-for-saves) is given up for it |
| The same, and the card won't take the copy | The screen names the saves and why, and the menu returns. The next request goes on. Holding the button would lose the same |

**A card that no longer answers** (for build 20): no unwritten save holds the request up. A program stuck in the card's driver can't be
killed, and `timeout` with TERM first waits for it for ever. `card_work` sends KILL to the whole group, itself included, so the request goes on without
the stuck program: after 60 s for a copy and 100 s for each state still being written. It then leaves `/run/bird/shutdown-card-silent`. While that is
there, a small file is written and synced first, with 5 s: a card that answers gets the full time again, one that doesn't is given up for this
request. Tried on the host with a frozen ext4, whose writers can't be killed.

This covers saves only. The request's own log, the previous start's logs, the settings, the playtime line and the read of the look chosen to start with go to the card without such a limit, as
that would start another program for each in every power off (not timed). Normally they only reach memory, but a dead card can still stop one of them.

**A game that hangs beside an older unwritten save** (for build 20): after the one refusal only the running game's own folder is passed over. Every other
is copied, or named on the screen. A game that runs without a session record gets "a game is still open", not the message about the card.

Until the power is off the RAM copy stays and the next start of that game resumes from it. The sleep timer still refuses for a folder
with something in it, since nobody is there to be told: Shutdown from the menu then does the above. Host-tested, on no unit. What a crash itself
costs is unchanged: the play since the last state or battery save.

A program that ignores TERM now makes a power off last up to 26 s behind a dark screen. If `not all ended, kill` shows up in an
ordinary one on a unit, that program gets fixed, not the limit.

## Ranked, what is left

| Rank | Idea | Gain | Why not yet |
| --- | --- | --- | --- |
| 1 | Turn on the panel's early sleep | Up to 120 ms | Needs the trial below |
| 2 | Start writing out while programs end, so step 8 finds little | Unknown | Measure step 8 first. The last sync stays in any case |
| 3 | Fewer passes and flushes in step 9 | Unknown | Measure first. The order save, note, unmount must stay |
| 4 | A program that ends slowly at TERM | Unknown | The marks show how long step 7 takes |

Not worth it: skipping the unmount or the last flush, which is what makes the card safe, and the panel's 120 ms itself.

A restart also loses about half a second to the chip's watchdog: the shortest it can be set to is 0.5 s
(`sunxi_system_reset` in BL31). That is loader code and the owner's decision.

**A restart that stays dark (from build 23 on repaired in the kernel).** That code in the loader most cards have sets 0.5 s but does not start
the count again. If the watchdog is running, its count may already be past 0.5 s, and the chip never restarts: only the reset button
helps. With [restart-sure.patch](../tools/system/restart-sure.patch) Linux restarts the chip itself, before the firmware is asked, and starts the
count again. A stopped watchdog is no danger: on A, seven restarts after a start and stop of the watchdog all came back (2026-12-26). A crash so
early that Linux has not set up its watchdog still goes the loader's way.

## Marks

bird-init writes these lines to the kernel's log, below the console's level: `end everything`, `not all ended, kill` (only
then), `all ended`, `saves on the card` and `card put away, on to the kernel`, each after `bird-init: off: `.

**P1, a restart step by step** (needs build 20 or later, A, no hands). The RAM log survives a restart, not a power off.

```sh
L=/storage/bird-data/Bird/log; rm -f $L/last-restart.txt; mkdir $L/last-restart.txt  # bird-crashlog now keeps the record
echo 8 >/proc/sys/kernel/printk; echo Y >/sys/module/kernel/parameters/initcall_debug
/flash/bird/supervisor.sh --request-reboot
# after the next start
mkdir -p /sys/fs/pstore; mountpoint -q /sys/fs/pstore || mount -t pstore pstore /sys/fs/pstore
cp /sys/fs/pstore/console-ramoops-0 /tmp/ && grep -E 'bird-init: off|shutdown|reboot:' /tmp/console-ramoops-0
rm /sys/fs/pstore/console-ramoops-0; rmdir /storage/bird-data/Bird/log/last-restart.txt
```

Five restarts, then five with `touch /run/bird/panel-early` before each. The gap around the display's `shutdown` line is
the panel. On build 18 the same commands give
step 10 but not the marks of steps 7 to 9.

**P2, request to the last USB reply** (A or C, no hands): `bird-bench.py shutdown --action reboot --mode fast -n 10` on 19 and
on the build after it. It reports the checkpoint and the hand-over to PID 1 too.

**The value before, build 18 on A, 2026-12-24:** P2 gives 216.7 ms (208.3 to 221.0, n=10), the checkpoint after 10 ms (10 to 20). P1 on 18 (n=5) sees only
step 10. Its two gaps that mean something are the display with 132.4 ms (131.6 to 133.3) and 40.8 ms (37.8 to 53.0) between the last unmount
and the first device. With printk at 8 the lines also go out on the serial port, 5 to 9 ms each, so P1's total of 575 ms is not what a restart costs.

**P3, power off to really off** (the owner's hands): film the green light and the screen, or watch the current on a USB meter with
the charger in, five times. Afterward the card must show no new `bird-init-shutdown.log` entry.

**P4, the panel wakes again** (with P1's file, A): make a shutdown fail with
`mkdir /run/bird/unsaved-00000000000000000000000000000000; touch /run/bird/unsaved-00000000000000000000000000000000/job; touch /storage/bird-data/Bird/unsaved`
(the file stops the copy), choose Shutdown: a message, then the menu comes back lit and whole. Remove both afterward.

**P5, two TERMs during a save** (C, no hands, **before a build with the changed RetroArch is signed**): in a game with a large state
(N64 or Dreamcast), play some seconds, note the state file's time, then
`p=$(pidof retroarch); kill -TERM $p; usleep 50000; kill -TERM $p`. The menu comes back, the state is new, and Resume continues at the
last picture. Five times, with 20, 50, 100, 200 and 400 ms between the two.
