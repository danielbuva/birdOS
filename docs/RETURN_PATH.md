# From the exit chord to the menu

What runs between Select+Start in a game and a usable menu, what was cut on
2026-12-21, and what other owners could cut next. Written from source and
host tests. The changes are **installed since build 12**, where a Game Boy game
reaches the menu 111 ms after the exit helper starts ([baseline](BASELINE.md)).
The proposed hooks are not built.

## The path today

Device numbers are earlier isolated trials on C, from the
[runtime evidence](BOOT_TO_GAME_HANDOFF.md). They come from different runs,
so do not add them up.

| Step | Code | Known cost on C |
| --- | --- | --- |
| Chord to helper | `bird-fixed-controls.c` starts a detached shell | Not separated |
| Helper to stop signal | `bird-fixed-control-exit.sh`, then `bird-scope stop` | Not separated |
| Signal to frontend exit | RetroArch saves, then closes video, sound and input | 107 ms, 131 to 162 when it saves a resumed game |
| Frontend exit to owner done | `bird-run.h`: record, logs, compositor | 1 ms for RetroArch. Kiosk games also stop the compositor here |
| Owner done to first menu frame | `supervisor.sh`, then the launcher | About 13 ms, of which the launcher is 3 |
| Whole path | Helper start to usable menu | 178 ms [173–186] |

RetroArch's own shutdown is most of it. The glue on both sides is what
this change touches.

## What changed

1. **The game gets its signal sooner.** The helper ran `flock` and `cat`,
   forked for its lock and record, and wrote its log on the card before it
   signalled. The lock guards a record that is still being published. An
   active record already names one exact invocation, which is never reused
   and which `bird-scope` checks again before it signals. So the helper now
   reads an active record with shell builtins, signals, and logs afterwards
   with the original request time. Any other record still waits for the lock.
2. **The helper no longer competes for the lock.** After the game ended it
   held the session lock while it queried the scope again and ran up to seven
   small programs. The game's owner needs that lock to finish, and the menu
   waits for the owner. Now a live owner removes its own record. The helper
   steps in after 100 ms, or at once when no owner is left. It still never
   reports success while the record exists.
3. **No program runs just to clear the frame marker.** The supervisor ran
   `rm` before every menu. The final launcher now removes its own marker as
   it leaves, with one system call. The supervisor still removes one left by
   a crash, by the early launcher (whose marker proves a completed boot) or
   by the slot launcher. The marker is therefore absent during a game.

A failed redirection could also have looked like the client's "game is gone"
answer, since both are status 1. The helper now stops with an error instead.

| Host measurement, x86, stub client | Before | After |
| --- | ---: | ---: |
| Forks before the signal | 4 | 1 |
| Programs started before the client | 2 | 0 |
| Helper start to client start, median of 60 | 10.2 ms | 5.5 ms |
| Programs between owner and launcher, final launcher | 1 | 0 |

The host times show direction only. The early launcher binary is unchanged,
byte for byte. The final one is 96 bytes smaller.

The launch side has no equivalent waste left in `supervisor.sh`: the menu's
exit leads straight to `bird-scope run`. What remains is inside the owner and
the frontend.

## Proposed hooks

For the supervisor owner, in `bird-scope.c` and `bird-run.h`. In order of
expected value:

1. **Stop the compositor before the paperwork.** `play()` waits for the group
   to empty, removes the record and copies the application log to the card.
   Only then does `run_game()` signal the kiosk. Signal it as soon as the
   group is empty and wait for it where it is waited for now, so both overlap.
2. **`bird-scope exit`.** One command that reads the active record, stops that
   scope and removes the record, started directly by `bird-fixed-controls`.
   It removes the shell, which is now most of the helper's own time. It must
   set the governor, keep exit codes 0, 1 and 2, and leave pending records to
   the script. The controls change is one path and one fallback.
3. **Finish logs after the menu.** The session log is copied to
   `stock-root-content-latest.log` before the lease goes. The median is about
   1 ms, but the card may be busy with the save just written. A detached
   child could copy it once the lease is gone.
4. **Wake on the cgroup event.** Under bird-init `wait_change` sleeps 20 ms
   between looks. Polling `cgroup.events` for `POLLPRI`, as `wait_empty`
   already does, ends the wait at once. This helps standby power-off, not the
   menu, which no longer waits for the helper.

## Where RetroArch spends its exit

Traced on B, 2026-12-21, one game per system. Signal to process end without
tracing, median (range) in ms:

| | With a resume state | Without |
| --- | --- | --- |
| GB | 126 (116 to 130), n=10 | 128 (121 to 140), n=10 |
| N64 | **3150** (3095 to 3259), n=10 | 327 (280 to 343), n=10 |
| PlayStation | 1286 (1280 to 1291), n=2 | |
| Dreamcast | **4397** (4333 to 5866), n=3 | |

- **Large states.** The save writer mostly compresses. States use zlib level
  6, and the thumbnail PNG uses level 9 with five filters a row. On N64 the
  state is safe at 1609 ms and the thumbnail at 3123 ms. On Dreamcast (n=2)
  they are safe at 4151 and 4410 ms.
- **Light games.** GB spends about 75 ms closing video: removing framebuffers
  17, restoring the mode 16, destroying the GBM device 20, closing the display
  14. Much of that is separate waits for a screen refresh. Sound adds 15 and
  kernel teardown 9.
- **Data risk, fixed in source.** `bird-scope` killed at four seconds, before
  a Dreamcast state was safe. See
  [foreground saves](../tools/system/README.md#foreground-save-completion).

No cut may end the process before its saves are safe or handed over.

## What a PSP game waited for

PPSSPP keeps a thread for opening ports on a router. Without that setting it sleeps half a second at a time, and
closing PPSSPP waits for it: 0 to 500 ms, 250 on average, at every exit. Found on a computer on 2026-12-23 with the whole
emulator, where the wait went from 480 ms to under 1. The [patch](../tools/system/ppsspp.patch) wakes the thread. The
same exit copies the state for the [resume point](RECENT_GAMES.md#psp-games-go-on-too), 34 ms there. A53 times are
owed (PR1).

## Saving behind the menu

**Installed on A, B and C as v6.23-ic1f945a.** On B, installed, two exits each of
Crazy Taxi, Mario 64 and Vagrant Story resumed at the same spot, three from the
card and three from the copy still in RAM. The states read back from the card
matched byte for byte. The timings below were taken in isolation. dani, 2026-12-21: a person never waits for work that
can run in the background. Leaving a game should need only what the next
screen needs: a copy of the state, and the display.

| Step | Who | Waits for the card |
| --- | --- | --- |
| Copy the state and thumbnail pixels, write the game's own battery save | RetroArch | Battery save only, as now, because it is small and must land first |
| Hand the state over in RAM, release the display, end | RetroArch | No |
| Start the writer, bring back the menu | `bird-scope run` | No |
| Compress, write, sync, rename, then the thumbnail | Writer, in its own scope | Yes, unseen |

**Handover.** The claim `/run/bird/unsaved-ID` already blocks power-off until a
save is complete, and already holds `N.path` and `N.data` for recovery. The
handover uses the same files, uncompressed, so a dead writer leaves exactly
what the [recovery steps](../DEV_WORKFLOW.md#recovering-a-failed-game-save)
expect. RetroArch writes a file named `job` last, by rename. Only a claim with
a `job` belongs to the writer. RetroArch then ends without deleting the claim.

**Writer.** `retroarch --bird-write-save ID`, or `ppsspp` when the `job` starts with
`BIRDPSP1`, so one implementation owns each state format. `bird-scope run` starts it in `bird-save.scope` before it
drops its lease, and never waits for it. `bird-scope recover` starts a missing
one. One queue ([bird-save-queue.h](../tools/system/bird-save-queue.h)) writes the
claims oldest first. Each writer works beside the old state, syncs, then
renames, so the old state stays until the new one is safe. Only then does it
rename the claim to `done-ID` in one step and delete it. A killed or stuck
writer (45 seconds) is run once more. After that `job` becomes `failed`, the
copies stay and power-off is refused. `bird-scope save` waits for the queue. It runs at lower CPU priority than a game, not idle priority, since a
heavy game must not leave a save in RAM.

**What a game wrote by itself.** Arcade games, DOSBox, ScummVM, ports and apps write their files without `fsync`,
and Linux kept them in RAM for up to 30 s more. The same process now syncs both volumes one second after a game or
an app has ended, once its saves are written: `/storage` first, since it is a file on the data partition, then that
partition and the card's own cache. The second gives the menu the card first, and when the next game is starting by
then the sync waits five more. A shutdown ends this process at once and syncs by itself. The menu does not wait, but
every exit now starts this process, which so far only a saved state did.

A, build 17 with this `bird-scope`, against its own, 2026-12-24, medians: exit to menu 121 ms against 122 for a Game Boy game and
282 against 278 for an arcade game, a game started right after leaving another no slower, and a restart from the menu
after 0.3 s no slower. Both volumes were synced 1.5 to 2.8 s after the exit, before that 5.7 to 6.9 s. With little to
write the sync takes up to 15 ms. In no build yet.

**What may run into a pending save**

| Action | Behavior |
| --- | --- |
| Browse, or start another game | Never waits |
| Start the same game | Resumes from the copy in RAM, no wait. Periodic states for it pause until the writer is done |
| Start it after its state failed to reach the card | Still resumes from the copy in RAM, until a later state reaches the card. The failed copy then stays for rescue, marked `superseded` |
| Leave that game again | A second claim, written after the first |
| Keep an earlier state in a slot | Moves into the writer, which copies it there: exFAT can [lose a renamed file](../tools/save-model/README.md#power-cuts). No room for the copy keeps the old state and leaves the new one in RAM |
| Shut down | Screen off at once, then wait for writers, then power off. A failed save still refuses |
| Standby | Writers are outside the game's scope and keep running. Timed power-off waits |
| Too little free RAM for the copy | Save before leaving, as today, with the longer kill limit |
| Power lost before the sync | The old state remains. The exposed time is no longer than today, and faster compression shortens it |

**RetroArch half** ([bird-handover.h](../tools/system/bird-handover.h),
[patch](../tools/system/bird-handover.patch)). It hands over only on the final
exit, only when the session has `BIRD_SAVE_WRITER=1`, and only after the
battery save landed. It then ends once the core has closed and the display is
released, without freeing the rest. Every core still closes first, since any
core may write files of its own then. Skipping that for reviewed cores would
save about 150 ms on N64, from the trace. If a resume is refused while a
writer is pending, the state moves to a slot on exit, after that writer.

[check-handover.py](../tools/system/check-handover.py) stops the real writer
before every file change and runs it again, with and without compression and
while an earlier state moves to a slot. It also covers three queued saves for
one game, a relaunch before the save landed, too little RAM, a file size limit
in place of a full card, and missing or damaged jobs. The old state always
survived. The worst leftover on the card is an empty file, from a stop between
creating a file and noting its name. These are container results.

[check-behind-menu.py](../tools/system/check-behind-menu.py) does it for real
in the system guest, with bird-init, the launch owner and gambatte: it stops
the card as the game exits, restarts the menu's service while the writer is
stuck, resumes from RAM, then lets both saves land in order.

**On B**, isolated, 2026-12-21, v6.23-i19f7bd7 with only RetroArch swapped,
five real exits each, alternating. Seconds from the exit request, median
(range). "Menu" is the launcher process, not its first frame. The new columns
use [level 1 and an unfiltered thumbnail](../tools/system/bird-compress.patch).

| | Installed, menu | New, menu | New, state on card | Same at level 6 | State size at level 1 |
| --- | --- | --- | --- | --- | --- |
| GB | 0.158 (0.151 to 0.162) | 0.124 (0.111 to 0.128) | 0.179 (0.167 to 0.196) | 0.229 | +4% |
| PlayStation | 1.309 (1.300 to 1.325) | 0.158 (0.154 to 0.165) | 0.644 (0.611 to 0.666) | 1.412 | +6% |
| N64 | 3.188 (3.077 to 3.352) | 0.539 (0.521 to 0.619) | 1.229 (1.173 to 1.489) | 3.315 | +12% |
| Dreamcast | 4.213 (4.132 to 4.954) | 0.334 (0.314 to 0.361) | 2.830 (2.777 to 3.885) | 4.711 | +5% |

All 40 new exits saved with result 0, and each next launch resumed. The
installed build was killed near 4 s in 5 of 5 Dreamcast exits and kept none of
those states. A relaunch while the save was still in RAM resumed on GB, N64
and Dreamcast. States cross-load between levels 1, 3 and 6. Level 3 was no
faster than level 1 on the build host and at most 3% smaller, so it was not
timed on B.

**The box that stayed.** A load finished without its title, so the "Loading
state" box never heard of it. It stayed until the game closed and held one of
four message places. It never expired, so it never touched the freed task.
Resumes had this since f0cc321, slot loads since 9ffb230. On B, 2026-12-21,
v6.23-ic1f945a: slot loads left it on Dreamcast, N64 and PlayStation (1 of 1
each) and a Dreamcast resume in 4 of 4 with only the state out of the cache.
With the [fix](../tools/system/bird-load-box.patch) it was gone in every one of
these cases (resumes 3 of 3). A resume no longer draws progress. It still
reports success or failure. `check-load.py` fails without the fix.
Installed on A, B and C as v6.23-i3fca818.

**Checked so far**, on the host: order, one retry, failure, a second waiter,
and both shutdown requests with a finished and a failed save. In a real
cgroup2 tree starting the writer took 2 ms, and it finished after the menu's
whole group was killed. Nothing here is a device result.

**Order.** The kill fix first, since it is also the fallback. Then the
handover, writer, resume from RAM and shutdown wait together, since none is
safe without the others. Then faster compression.

Starting the launcher before the game has gone could hide at most the roughly
10 ms before its own 3. It needs a second owner of the panel and input, so
measure what is left first.

## Needs C

1. `bird-return-latency.py -n 10 --auto-exit 8` for old and new, alternating,
   on Gambatte, DraStic and one port. Compare `provider` and `menu`.
2. The same with a real Select+Start, at least five times.
3. Leave a game within a second of starting it, several times. This covers a
   record that is still pending.
4. Press the chord twice quickly. The menu must come back once.
5. Sleep during a game, then let standby power off. The save must survive and
   no session record may remain.
6. Kill the owner (`bird-scope run`) in a game. The menu must return, and the
   record must be gone.
7. Read `content-exit-latest.log` after each. It must hold the request, the
   signal and `state=empty`.
