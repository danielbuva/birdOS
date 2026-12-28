# From the exit chord to the menu

What runs between Select+Start in a game and a usable menu, what was cut on
2026-12-21, and what other owners could cut next. Written from source and
host tests. The changes are **installed since build 12**, where a Game Boy game
reaches the menu 111 ms after the exit helper starts (baseline).
A second round, 2026-12-24, is in build 20 and later: [counted and cut again](#counted-again-2026-12-24).

## The path today

Device numbers are earlier isolated trials on C, from the
runtime evidence. They come from different runs,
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
   reads an active record with shell builtins, signals, and logs afterward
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

## Counted again, 2026-12-24

From the chord to a usable menu, a Game Boy game, 121 ms on A (build 17, from the helper's start). E is an estimate, B is the
trace [below](#where-retroarch-spends-its-exit).

| # | Step | Waits for | Before | Now | With the trial |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | Chord to a program: controls fork and exec | Nothing | 2 E | same | same |
| 2 | Shell reads the record, starts `bird-scope stop` | Two programs to load | 10 to 14 E | 5 E | 5 E |
| 3 | RetroArch copies its state, the core closes | The core. Battery save first | About 15 | same | same |
| 4 | Sound closes | The sound process | 15 B | same | same |
| 5 | Wait for the last flip | A refresh | up to 17 | same | same |
| 6 | Take away its pictures | A refresh, black | 17 B | 0 E, after step 7 | 0 |
| 7 | Put the menu's picture back | A refresh | 16 B | same | 16 |
| 8 | Free the GPU's memory | The GPU driver | 20 B | same | Left to step 10 |
| 9 | Close the display. The last one to close it makes the kernel set the menu's picture up again | A refresh | 14 B | same | 0, waited for behind the menu |
| 10 | Process ends | Memory | 9 B | same | 9 and part of 8 |
| 11 | Owner: record, logs, compositor of kiosk games | The compositor | 1, more for kiosk games | Overlaps | same |
| 12 | Supervisor, then the launcher's first frame | Nothing | 13 | same | same |

**Built, on:**

1. **No shell between the chord and the signal.** The controls start `bird-scope exit`. It reads the active record, raises the
   governor, stops that one scope as before and writes the log last. A record still being published, one of another
   start or one whose owner died goes to the script, which stays. `test-exit-chord.py` runs both ways on real cgroups.
2. **The compositor closes beside the paperwork.** A kiosk game's owner signals it once the game's group is empty and
   waits for it where it did before.

3. **RetroArch sees the request one picture sooner, 16 ms, in every system with a drawing thread** (GBA, PlayStation, arcade and all others
   without the short queue; in build 22 and later). It asked only the display, and there the thread answers after its next picture. A game that
   drew nothing at that moment never heard the request, was killed after 4 s and lost its place. Seen on C with a kept GBA song, 5 of 5. Now the
   request itself counts (`bird-early.patch`). [check-quit.c](../tools/system/check-quit.c) on a computer: 1 picture later before, 0 now,
   and never against 0 with nothing drawn. Owed on C: the exits of a GBA, a PlayStation and an arcade game against 21.
4. **RetroArch puts the menu's picture back before it takes its own away**, on every exit ([bird-leave.patch](../tools/system/bird-leave.patch),
   in build 22 and later). In RetroArch's own order the panel loses its picture first: black for a refresh, and a refresh of
   waiting. It frees everything as before, only later, so nothing else changes.
   Expected: no black and the menu 17 ms sooner. Owed on C: [step 9](#needs-c).

**Built, off, for a trial on C:** the file `/run/bird/quick-close` turns both on until the next start.

5. **RetroArch then just ends** (the same patch). Step 8 goes too: with another picture on the screen the kernel frees the old ones without a wait. The core has closed and the saves have
   been handed over or written exactly as before, and only the final exit takes this way.
6. **The owner keeps the display open**, so RetroArch's end is not the last close (step 9). The process that writes the
   saves closes it behind the menu. After a game that failed the owner closes it at once, so the kernel restores the
   picture as today.

The two in an arm64 guest, Linux 6.8 with a virtual 60 Hz display, a small program making RetroArch's calls, two runs of 12
exits each, mean from the last flip to the end of the process:

| | Pictures away | Menu's picture back | To the process's end | All |
| --- | ---: | ---: | ---: | ---: |
| Today | 10 to 11 ms | 16 | 25 | 50 to 52 |
| Restore first, then end (4 and 5) | 0 | 11 | 25 | 36 |
| The same, display held open (4 to 6) | 0 | 11 | 10 | 21 |

The menu's picture was back every time. The guest shows the waits for a refresh, not the GPU's 20 ms or A53 times, and neither
part has run inside the real RetroArch: the changed file compiles, no more. If C agrees, 121 ms becomes
about 70 E.

**Left, in order:**

1. **What an arcade game does with 160 ms more** (282 against 121 ms). Measured on C and mostly explained,
   [below](#an-arcade-games-160-ms-more). Two parts are cut for build 20, untried on a unit.
   The largest open number.
2. **Sound, 15 ms.** Let it close beside the display.
3. **Step 5 and 7 as one flip**: flip to the menu's picture instead of setting the mode, when the mode is the same. One refresh
   less at most. After the trial.
4. **Copy logs after the menu.** `append_log` and `stock-root-content-latest.log` come before the lease goes. About 1 ms, more only
   when the card is busy. It would let two games' logs overtake each other, so it needs a sign that it is worth it.
5. **Wake on the cgroup event** in `wait_change` instead of looking every 20 ms. Not on the menu's path.
6. **Start the menu before the game has gone.** It needs a second owner of the panel and input. Not now.

## An arcade game's 160 ms more

Traced in source and in the real RetroArch with all patches on an x86 host, without display and sound, 2026-12-24. Milliseconds from
TERM to the end of the process, median of 8 exits (range). Not a device result.

| Game | Core of build 17 | Core that builds no list of names |
| --- | --- | --- |
| Game Boy (Gambatte) | 3.3 (2.2 to 5.0) | |
| CPS2, Street Fighter Alpha 3 | 12.1 (11.9 to 14.3) | 7.1 (5.9 to 8.2) |
| CPS1, Street Fighter II | 11.5 (10.6 to 13.1) | 5.3 (4.7 to 6.1) |
| Neo Geo, Metal Slug | 12.7 (11.1 to 13.4) | 7.4 (6.4 to 8.9) |

- **The names of 24,858 games** are over half of the difference. FBNeo allocates them one by one at start. On leaving it frees them one by one
  (2.5 ms) and the C library then joins the pieces (2.7 ms). `fbneo-start.patch` (in build 20 and later) never
  allocates them. The freeing alone is 12 million instructions and 99,000 cache misses in a simulated 512 KB cache, so the handheld pays
  many times the host's figure. How many is not known.
- **The rest that the host sees** is small: freeing the game's memory, writing its settings and high scores, unloading the core, one checksum.
  FBNeo writes files while it closes, so all of it runs in turn, where a Game Boy game's save runs beside the closing.
- **What the host can't see** is the display. Gambatte draws without a video thread and with 2 pictures, FBNeo with the thread and 3
  (`bird_short_queue`). Closing then waits for more refreshes: 3 to 10 ms on C, less than expected.
- **Not it:** the screen's mode (the same 60 Hz for both), synchronous writes on exFAT (one a mount), copying the state (0.1 ms).

**Measured on C**, build 17, 2026-12-24, ten exits each, median ms from the press to the end of the game / to the menu:

| Run of [step 10](#needs-c) | Game over | Menu back (range) |
| --- | --- | --- |
| A: Street Fighter III (CPS3) as installed | 240 | 254 (249 to 265) |
| C: the same, no video thread, 2 pictures | 230 | 251 (238 to 267) |
| D: Game Boy with the video thread and 3 pictures | 104 | 123 (107 to 134) |
| E: Game Boy as installed | 81 | 99 (90 to 104) |

So the thread and the longer queue cost a Game Boy game 23 ms, but an arcade game 3 to 10. They are not the main part. One recorded exit of A, a sample a
millisecond, main thread:

| ms | What | What is done about it |
| --- | --- | --- |
| 0 to 38 | FBNeo finishes its picture | Nothing |
| 38 to 95 | Copies the position, 10.3 MB, into new memory, 4 KB at a time | Large pages, below |
| 95 to 150 | Almost only `malloc` and `free` | The list of names, which `fbneo-start.patch` never builds. On main |
| 150 to 183 | Waits for another thread, probably the video thread | [`quick-close`](#needs-c), step 9 |
| 183 to 206 | Gives memory back | Smaller without the names |
| 206 to 245 | Waits for the thread that hands the position over | Beside the closing, below |

**The last 39 ms are no compression.** From the source, that thread takes a checksum of the 10.3 MB (`crc32` lives in zlib) and copies them to RAM for the
writer behind the menu. It only started after the core had closed, because a core that writes files while it closes must be done before the
position can name those files. That holds for the record, a few hundred bytes, not for the position.
[bird-early.patch](../tools/system/bird-early.patch), for build 20:

1. For FinalBurn Neo, MAME 2003-Plus, Nestopia and fake-08, checksum and copy run beside the closing, on another processor core. Afterward only
   the record is added and the file gets its name. Until then it has none, so a killed game leaves nothing half done. The battery save still goes to the card first
   and waits for nothing of this.
2. For every core, a position of 4 MB or more is copied into 2 MB pages where the kernel has them free. N64 and Dreamcast positions gain too.

Host, a stand-in core with a 10.3 MB position that takes 60 ms to close: 81.4 ms (79.7 to 84.5) before, 68.6 (68.1 to 74.7) after, n=12 each. The copy into new
memory alone: 4.2 ms with 4 KB pages, 2.8 with large ones. With a core that closes at once nothing changes.
[check-handover.py](../tools/system/check-handover.py) now also kills the game at each file change in RAM on its way out, with an ordinary and with a late core:
the next start always goes on from the whole new state, the battery save or the earlier pair. No handheld has run it.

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
matched byte for byte. The timings below were taken in isolation. Decided 2026-12-21: a person never waits for work that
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
claims oldest first. A claim is as old as its `0.path`, which gets the time since power-on as its date: by the
wall clock, set back in between, a state the card had refused could pass for newer than the one after it. Each writer works beside the old state, syncs, then
renames, so the old state stays until the new one is safe. Only then does it
rename the claim to `done-ID` in one step and delete it. A killed or stuck
writer (45 seconds) is run once more. After that `job` becomes `failed`, the
copies stay and power-off is refused. `bird-scope save` waits for the queue, and `save-again` first puts refused saves back
into it ([Players](PLAYERS.md#rules-that-keep-saves-apart)). It runs at lower CPU priority than a game, not idle priority, since a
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
write the sync takes up to 15 ms. In build 20 and later.

**ScummVM.** Select, the first button of the chord, opens ScummVM's on-screen keyboard, and that keyboard kept the
one quit event for itself. The game's main loop asks for the quit another way and ended, 1.6 s later, but an opening
film looks for the event alone and played on until it was killed after 20 s: C, 2026-12-26, builds 20 and 21, every
time in a film, never in play. A question before leaving, if someone turns it on in ScummVM, held it the same way.
[scummvm-leave.patch](../tools/system/scummvm-leave.patch) offers the quit again at every turn until the engine has
ended, turns that question off, lets the engine's pauses at the end pass at once (Beneath a Steel Sky waits 1.5 s) and
gives up on an engine that has not ended after 5 s. It also makes ScummVM's own autosave first, unless one is less
than 5 s old: before, only the one it makes every five minutes was there. On a PC with that game: 10 to 60 ms from
leaving to the end in a film, in play and with its menus open, and the autosave loads at the same place. In no build
yet, not tried on a handheld.

**What may run into a pending save**

| Action | Behavior |
| --- | --- |
| Browse, or start another game | Never waits |
| Start the same game | Resumes from the copy in RAM, no wait. Periodic states for it pause until the writer is done |
| Start it after its state failed to reach the card | Still resumes from the copy in RAM, until a later state reaches the card. The failed copy then stays for rescue, marked `superseded` |
| Leave that game again | A second claim, written after the first |
| Keep an earlier state in a slot | Moves into the writer, which copies it there: exFAT can [lose a renamed file](../tools/save-model/README.md#power-cuts). No room for the copy keeps the old state and leaves the new one in RAM |
| Shut down | Screen off at once, then wait for writers, then power off. A failed save still refuses |
| A save failed and the handheld stays on | The menu says at once: "A save is not on the card" ([toast](MENU.md#the-toast)), for a position from build 24 on, for a RetroArch game's own save from 27 on. And once, after the next game ends (at once if the menu waited for the game): A SAVE IS NOT ON THE CARD, with the game's name, unless a later save of that game is still being written. Before, only a power off said so |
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

## Who is asked

Read from the sources of PortMaster's helpers and of its 1,603 start scripts, 2026-12-26. In no build yet. Tried on C the same day with
build 21 and the two changed files, mounted from memory ([`run.sh closing`](../tools/a53/gaming-trial/README.md)).

**What PortMaster does.** `gptokeyb` turns the pad into keys and also ends the game on Select + Start. The older one (1,411 scripts) sends TERM to every
process whose command line has the game's name, sleeps for 3 s without looking, and then kills what is left. `gptokeyb2` (183 scripts) sends KILL at once, so
the game gets no chance to save. birdOS answers the same buttons itself, so a port was ended twice.

**What was wrong in birdOS's own exit.** It sent TERM to every process of the port:

- 1,489 scripts send the game's output through `tee`. With `tee` gone, the next line a game prints ends it, in the middle of its save if that is where it was.
  `test-exit-chord.py` shows it with a program that prints, waits and saves: no save with the old exit, a whole one with the new.
- About 100 scripts start a display program of their own (weston). Without it the game loses its window at the same moment.
- The start script ended too, so what it does after the game never ran: 352 lines unmount files, and a few copy the save back to the port's folder.

**Now** ([bird-ask.h](../tools/system/bird-ask.h)):

1. Only the game is asked. `gptokeyb` was started with its name, so the port itself says which program that is. Without a name, or with one that fits
   nothing, all programs are asked except shells, `tee`, `gptokeyb` and small commands. A group with only scripts is asked as a whole.
2. The helpers can't end a game any more. They look for `pkill` on a path where there is none. PortMaster's files stay as they are, since it updates itself.
3. The script then does its rest, as it does when one leaves by the game's own menu. A game it starts after that is asked once it is a second old.
   What is still there two seconds after the game has gone, and writes nothing, is asked as well.
4. Force comes after four seconds, as before, but not while the game still writes to the card, up to 20 seconds. The files that it has open for
   writing say so: four times a second bird-scope looks at when each was last written and how large it is. A thread that waits for the card
   while such a file is open counts as well (`fsync`). A log or a settings file that is only open changes nothing, so a game that hangs is still ended
   after four seconds. After those four, one that writes nothing for a whole second and doesn't compute either is taken for hanging,
   also if it only paused between two parts of its save. PSP and DS games have the same limit. RetroArch says itself when it saves.
   Build 23 asked `/proc/PID/io` instead, which [our kernel doesn't have](IDLE_MEMORY.md), so on C a save of ten seconds was cut off, 5 of 5 times.

**On C.** Three ports of our own, one for each helper, save in their last second and take 1.1 to 1.4 s for it. Two real ones, 6 Feet Under and A Tower
in the Forest, were timed only. Milliseconds from Select + Start to the usable menu:

| Port | Before | Now | Closes, before and now | The save before | The save now |
| --- | ---: | ---: | ---: | --- | --- |
| `tee` only | 172 to 242 | 1,700 to 1,937 | 6, 6 | lost in all | whole in all |
| `gptokeyb` | 3,153 to 3,189 | 1,710 to 1,762 | 9, 6 | lost in all | whole in all |
| `gptokeyb2` | 1,135 to 1,186 | 1,679 to 1,759 | 9, 6 | lost in all | whole in all |
| 6 Feet Under | 3,161 to 3,190 | 448 to 470 | 6, 6 | not tried | not tried |
| A Tower in the Forest | 3,168 to 3,193 | 721 to 761 | 6, 6 | not tried | not tried |

In all 18 the script also ran to its end, the log was whole and the mounts were as before; in all 24 before, none of that, and A Tower in the Forest
left its runtime mounted. The game was asked once each time. What was left in 21: 130 to 150 ms of small commands in `runemu.sh` after the port's own script,
then 130 ms (6 Feet Under) to 380 ms (A Tower in the Forest) between the empty group and the menu. The first of these is gone from build 22 on: there a
port starts without `runemu.sh` ([bird-port-ready.h](../tools/system/bird-port-ready.h)), which runs 65 small programs for one port, counted on a computer.

For RetroArch nothing changes: one process, one signal, one `readlink` more. DS games had the same second order to kill (`-sudokill drastic`), but the end of
our start script removed the helper first, so it never came through in 13 exits on C. Now it can't.

**Which games save when they are asked** (from their sources; TERM reaches SDL programs as a closed window):

| Made with | Scripts | On TERM |
| --- | ---: | --- |
| GameMaker (gmloader) | 578 | Leaves its loop after the current picture. Saves are written by the game during play |
| Godot 2 and 3 on SDL (FRT) | 152 | The game gets Godot's "quit" notice and can save |
| Godot with its own window | 53 | Ends at once, no notice. PortMaster ends it the same way |
| LÖVE | 102 | `love.quit()` runs, where many games save |
| Mono with FNA or MonoGame | 47 | The game's own exit code runs |
| Java, .NET | 18 | Their end-of-program code runs, not the game's window code |
| Ren'Py | 9 | Asks "really quit?" on the screen, which nobody can answer: ended after four seconds. Save in the game first |
| Box64, Box86, Wine | 28 | Passed on to the program inside, which decides |
| Other native programs | 607 | Most are SDL and close as with a closed window |

## The menu first

A port that saves for two seconds needs those two seconds, but the person doesn't. On for ports and PSP games from build 24, and for DS games and everything
that runs in RetroArch from build 27, [tried on two handhelds](#the-menu-first-on-c). A file `Bird/dev/menu-waits`
turns all of it off. The game's owner looks for it before the game starts, and makes `/run/bird/menu-first`. "Port" stands for all of them from here on.

**Which games.** Leaving a PSP game takes 236 ms on C (build 22, ten exits each, medians), Dreamcast 268, N64 222, CPS-3 117, PlayStation 106, SNES 79, Game Boy 76, DS 67.
Most of it is the emulator packing the position and letting go of the display. A PSP game and RetroArch leave their position in memory before they end, and
`bird-scope exit` starts [the writer](#saving-behind-the-menu) for it once the game has gone, as the game's owner does otherwise. A power off waits for both. The button program sees the mounts
as they were when it started, so it takes process 1's view first: without it C left the first PSP position in memory, because the emulator to write it with was
missing. DS games have the PSP's compositor and close the same way.

**What happens** ([bird-behind.h](../tools/system/bird-behind.h), all of it inside `bird-scope exit`, the program that the exit buttons start):

1. The port can no longer hear a button. Its open controller files are told to deliver nothing (`EVIOCSMASK`), and a pad it kept for itself is let go.
   With the old kind of controller file (`/dev/input/js0`), which knows no such order, everything stays as [above](#who-is-asked).
2. The game is asked to end, once, as always. In the same moment the compositor is told `LEAVE`: it puts the menu's last picture back on the panel and gives the
   display back to the kernel. It lives on without a picture and goes on telling the game "shown" every 16 ms, because many games would otherwise wait
   for that instead of saving.
3. `bird-gain silence` mutes the port's own sound streams, and no others. The mute goes when they end, so nothing has to be put back.
4. The port's record becomes `/run/bird/content-runner-closing.state` with one rename that never replaces another, and the game's owner is told to let go. It
   ends with 76, "nothing to say", and the supervisor starts the menu.
5. `bird-scope exit` stays: it waits, ends a port that hangs, ends the compositor, finishes the log and removes the file. It moves into a group of its own
   first, so a restart of the menu or of the button program doesn't take it along.

If the compositor doesn't answer within 100 ms, or anything else says no, the menu waits for the port as today.

**RetroArch has no compositor**, and isn't changed for this. `bird-scope exit` copies RetroArch's own open file of `/dev/dri/card1` (`pidfd_getfd`). After the
request it gives up the display's ownership on that copy (`DRM_IOCTL_DROP_MASTER`), which holds for RetroArch too: the kernel refuses its pictures from then on, and
it goes on saving. One `FBIOPAN_DISPLAY` on `/dev/fb0` then makes the kernel show its own picture, the menu's, with the menu's refresh rate and without a
frame, a zoom or a message over it, all in one step. That waits two refreshes at most, beside the start of the menu. If the kernel says no, RetroArch
gets the display back and the menu waits. A refused picture goes back to RetroArch's own surface ([bird-leave.patch](../tools/system/bird-leave.patch)): without that the
fourth lost one ends RetroArch in the middle of its save. The handheld showed it with build 23, whose RetroArch doesn't have this yet: a game left in the moment
in which a state of 16 MB or more was saved draws often enough for it, and lost its position 9 of 9 times (Nintendo 64, Dreamcast). So the menu may come first
for RetroArch only with the RetroArch of 24 or later. Songs and our small player keep the ordinary way.

**One file says it all.** Everything that waits until no game is open looks for `content-runner-*.state`: backups, the scraper, the library's
index, updates, the save queue, the second card, clips. So they wait for this one too, without a change. Only the supervisor lets the menu come beside it.

| Who | Does what while a port closes |
| --- | --- |
| The menu | Works. What would leave it [waits](MENU.md#a-game-that-still-closes): a game, an app, a restart |
| Supervisor | Asks `bird-scope closed` before it starts anything, for what the menu can't know. A reload and sleep don't wait |
| Restart, power off | Wait for it with `bird-scope closed`, in the same 27 s that an open game would get, then for its save |
| Power held for a second | The same. Who goes on holding cuts the power after six seconds, as with an open game, but the game was asked earlier |
| Sleep | The screen goes dark at once. The processor is slowed only when the port has gone, also while music plays on, unless the lid opens before |
| The exit buttons again | Nothing: the menu leaves out Select and Start for its first two seconds |

**The limits** are those of the ordinary exit, counted from the one request: four seconds, or 20 while it writes to the card. A port that computes for a while and
draws nothing (it packs its save) gets the 20 seconds too; one that goes on with its pictures didn't hear and doesn't.

**When something dies.** The owner of the file holds a lock on it for as long as it works. If the lock is free, whoever runs `bird-scope closed` takes over with
the time that is left, and doesn't ask the port again. The supervisor starts one beside each menu that comes while a port closes, because the menu
itself only waits for the file to go. It stands by for 27 s and is gone. If the game's first owner died too,
`bird-scope recover` sees the file and leaves the port alone. Whatever happens, nothing waits in the menu for longer than 28 s: then the menu is left
all the same, and the supervisor asks once more before it starts anything.

**Not for a [switch to another game](GAME_SWITCH.md).** That game comes next, not the menu, and only the owner of the first can say that it ended
well. So a switch from a port waits for it as before.

### The menu first, on C

2026-12-26, build 21 with this menu, `bird-scope`, `bird-kiosk` and supervisor mounted from memory. Median and range in ms after Start is pressed, saves
of one second:

| Port | Menu, as always | Menu first | The port is gone |
| --- | ---: | ---: | ---: |
| Saves on its own, output through `tee` (5 each way) | 1,472 (1,445 to 1,483) | 12 (11 to 16) | 1,273 |
| With `gptokeyb` (10 each way) | 1,462 (1,433 to 1,772) | 13 (12 to 15) | 1,277 |
| With `gptokeyb2` (10 and 11) | 1,447 (1,428 to 1,499) | 14 (12 to 16) | 1,268 |

The menu's column is the time of its ready file. The first press it answered came at 19 to 21 ms, five times out of five. Every save was whole, the panel had
a picture in every look, and the port's sound was silent from the first look at 78 ms on while the volume stayed as it was.

While a port was still closing, with two kinds of ports: the same port chosen again waited and found the whole save; the exit buttons pressed again changed
nothing for the port, but opened a page in the menu, which it now leaves out; with the lid shut the screen went dark after 135 ms and the processor stayed
awake until the save was done; with `bird-scope exit` killed the next start took over; a port that hangs was ended after 4.2 s. A restart asked for while a port had written 0.15 of 1 MB waited 2.9 s for the rest, and the save was whole
after it (once).

**Two real ports**, five exits each way, median and range in ms after the buttons:

| Port | Menu, ordinary way | Menu first | The port is gone, ordinary way | Menu first |
| --- | ---: | ---: | ---: | ---: |
| 6 Feet Under (GameMaker) | 205 (197 to 219) | 24 (17 to 30) | 240 | 253 |
| A Tower in the Forest (Godot) | 475 (466 to 503) | 25 (16 to 31) | 512 | 283 |

"Ordinary way" is the repaired exit of build 23. Build 21 took 3,158 for the first one. In all 40 exits a picture stood on the panel, no program and no mount was left, and every file of both ports was as before. The
sound was muted at the first look, after about 120 ms. The same port chosen again at once began after 620 ms and ran. The ordinary way ran with build 21's menu, the other with the newer one.

**Again on build 23, installed**, with only the new `bird-scope` in memory, ten exits each way:

| Port | Menu, ordinary way | Menu first | The port is gone, ordinary way | Menu first |
| --- | ---: | ---: | ---: | ---: |
| A program of ours on .NET that saves as it ends | 1,559 (1,546 to 1,566) | 25 (16 to 30) | 1,590 | 1,366 |
| A Tower in the Forest (Godot) | 478 (465 to 523) | 22 (16 to 31) | 226 | 236 |

All 20 of the .NET program's saves were whole. While one still closed: the same port at once, the buttons again, the lid, and its keeper killed lost nothing, and
one that hangs was ended after 4.2 s with the menu there all the time.

**A PSP game** (build 22 with the new `bird-scope`, Wipeout, ten exits each way in the order old, new, new, old, ms after the buttons):

| | Ordinary way | Menu first |
| --- | ---: | ---: |
| Menu | 236 (221 to 340) | 14 (12 to 24) |
| The menu's picture is back | 188 (168 to 267) | 4 (4 to 16) |
| The game is gone | 207 (189 to 289) | 207 (199 to 223) |

The position reached the card in 20 of 20. In the new order, too: a save of four files left 261 to 301 ms after its button was whole (3 of 3); the same game chosen the moment the menu
worked went on from the position just left (3 of 3), its program 620 ms after Start; another PSP game chosen at once kept both positions; with the lid shut
right after the exit the screen was off after 134 and 141 ms and the game gone after 223 and 244, everything whole; and a restart asked for as the menu came back lost nothing. That
game had ended a quarter of a second before the restart began, so the waiting itself was only seen with ports.

### DS, the menu first

2026-12-27, build 24 on a handheld with the new `bird-scope`, touch library and compositor laid over in memory, five exits each way:

| | Ordinary way | Menu first |
| --- | ---: | ---: |
| Menu | 75 to 85 ms | 18 to 33 ms |
| The game's program is gone | 46 to 53 ms | 62 to 72 ms |

- **A state saved and the game left at once**, 5 of 5 whole: menu after 23 to 33 ms, the game closes behind it in 0.83 to 1.02 s. Before, the menu waited for all of that.
- **The same game chosen again** while the old one closes, 3 of 3: never two at once, the new picture after 201 to 229 ms.
- **A restart asked for while the state still had its temporary name** waited until 799 ms. State and the game's own save were whole, and no temporary file was left.
- **With the compositor built from our source,** five exits more: menu after 14 to 29 ms, the game's own save unchanged. Once DraStic took 4.2 s to end behind the
  menu. Nothing was lost, and why is not known. A state saved and the game left at once, twice: 21 and 32 ms, whole.

### RetroArch, the menu first

2026-12-27, build 24 on two handhelds, as installed, on a card that asked for it. Five exits each way, medians in ms after Start goes down:

| System | Menu, ordinary way | Menu first | The emulator is gone |
| --- | ---: | ---: | ---: |
| SNES | 77 | 29 | 69 |
| PlayStation | 105 | 35 | 99 |
| CPS-3 | 132 | 31 | 124 |
| Dreamcast | 275 | 38 | 270 |
| Nintendo 64 | 348 | 28 | 352 |

With the menu first it took 21 to 52 ms over all 25. Each of the 50 exits wrote a new position, and each game opened again from it.

- **Every system once**, 29 games on 25 systems, left and opened again: 23 systems wrote a new position and went on from it. Laserdisc and ONScripter write
  none and began anew. Six programs that count and save (Game Boy, GBA, NES, SNES, Mega Drive, Master System) had their own save whole. No crash in a log.
- **The panel** was never without a picture in 100 exits followed on the way (build 23). One frame around a game went with it. A Mega Drive game from Europe leaves
  the panel at 60 Hz, and so does a WonderSwan game (75.47 a second): the panel has no other rate, so none can be left behind. Six exits from our own WonderSwan
  program on another handheld: menu after 22 to 37 ms instead of 93 to 96, and its picture was whole each time.
- **A state saved and the game left at once** (0.03 s later on one handheld): 23 of 23 states and positions whole, menu after 20 to 39 ms. A Nintendo 64
  game's last save was on the card after about 1.1 s, a Dreamcast game's after 3.6.
- **The same game chosen again** 33 to 58 ms after Start, 8 of 8: it waits for the old one and goes on from the position just left.
- **A restart asked for while one closes** waits for it: Nintendo 64 twice, Dreamcast, SNES, PlayStation and CPS-3, the last two 2 ms after the menu's first
  picture. Position and the game's own save were whole, for these two the same bytes as without a restart.
- **A full card,** RetroArch and DS once each: the menu is there after 33 and 34 ms, "A save is not on the card" 1.2 s after Start, and the older save on the card
  stays whole. The new save, and with RetroArch the position too, waited in memory through the next game. An ordinary restart copied everything to `Bird/unsaved`, byte for
  byte. The menu doesn't say after the restart that something lies there.
- **The lid closed while a game closes:** a Nintendo 64 game with a state just saved, and a port that saves for 10 s. The screen goes dark after about 30 ms, both
  finish and every byte is on the card. The screen is back 27 and 31 ms after the lid opens.

**Measured on C** (build 21, by hand, four times with two real ports): the menu's picture was on the panel 12.1 to 18.7 ms after the port lost the display, with
no picture between the two, and the ports lived on and could take the display back. Not measured: from the buttons to a usable menu.

`test-menu-first.py` runs the real owner and the real exit program through its twenty-one cases, five with a PSP game that leaves a position and three with a stand-in for RetroArch and the kernel's display, `test-shutdown-open-game.py` restarts and switches off
behind a closing port, `test-bird-gain.py` mutes with a real sound server, and `test-bird-kiosk.sh` asks the real compositor. What only a unit can show:
the real panel, a real controller file, how the menu feels beside a port that saves, and memory with both open.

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
8. Build 20 or later, against 19: step 1's ten runs again. The gap from the chord to `provider` shows the shell's end.
   The probe uses `bird-scope exit` when the build has it.
9. The new RetroArch against the last build's, each with and without `touch /run/bird/quick-close`, alternating, ten exits each: a Game Boy, an N64 and an arcade
   game, 60 Hz and one at 50 ([`run.sh exits`](../tools/a53/gaming-trial/README.md), which also says how long the panel had no picture). `black` must be 0 with the new
   one, and the menu sooner. A first run on build 20 looked for the menu's process only every 20 ms, too coarse to say anything about these waits.
   The menu's picture must be whole after every one. Then a DraStic and a PSP game after such an exit, and a game ended with
   `kill -9` of RetroArch: the menu must come back each time. Then it can be on for everyone.
   Leave `/run/bird/game-switch` away meanwhile: the [switch](GAME_SWITCH.md) does nothing beside it.
10. **An arcade game's 160 ms**, with build 17 and one named Neo Geo or CPS game. Ten exits each with
    `bird-return-latency.py -n 10 --auto-exit 8`, in the order A B C D D C B A, five at a time. Compare the median of `provider` and `menu`.

    | Run | Game | Core | Override in the game's own file |
    | --- | --- | --- | --- |
    | A | arcade | installed | none |
    | B | arcade | FBNeo with `fbneo-start.patch` | none |
    | C | arcade | installed | `video_threaded = "false"`, `video_max_swapchain_images = "2"` |
    | D | Game Boy | installed | `video_threaded = "true"`, `video_max_swapchain_images = "3"` |

    A minus B is the names. A minus C is the video thread and the longer queue, and D minus an ordinary Game Boy exit (121 ms) should
    show the same amount. What A keeps over 121 ms after both is still unexplained, and only then is a sample by function needed.
    A large A minus C does not by itself allow the short queue in play: FBNeo has to pass its
    own [test](GAMING_STACK.md#retroarch-frame-queue-on-b) first.

    Done for A, C and D on 2026-12-24, [results](#an-arcade-games-160-ms-more). B waits for a build with the patch.
11. **The position beside the closing**, build with `bird-early.patch`: A of step 10 again, and one N64 and one Dreamcast game, ten exits each, against the
    build before. Then five exits each after `echo never >/sys/kernel/mm/transparent_hugepage/enabled`, and `madvise` to put it back: that
    shows what the large pages do. They must not make a single exit slower than the old range, which could happen when memory is in pieces: try it after an hour
    of play too. Resume must continue at the last picture every time.
12. **Ports**: done on C, [above](#who-is-asked). Left: a port with a display program of its own, and one real port played, saved and left by a person.
13. **[The menu first](#the-menu-first)**: [done on C](#the-menu-first-on-c) with build 21 and the new files in memory. Left for the build that has it: ten exits, one port
    with .NET, one that saves for long, and while one still closes, Power off chosen in the menu, and another game chosen and taken back. If a byte is lost, it goes off again.
    A PSP game, with the files in memory, has passed all of it, and RetroArch [most of it](#retroarch-the-menu-first).
