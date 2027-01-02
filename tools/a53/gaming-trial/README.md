# Gaming trial on a unit

Lab only: nothing here goes into SYSTEM. These programs repeat the gaming
measurements of December 2026: game speed, how long each picture stays, press to
picture, exact pictures, saves and sound, for one set of cores, driver and
RetroArch against another, without installing anything. What they found is in
[GAMING_STACK](../../../docs/GAMING_STACK.md).

They run on the unit as root, at the menu, from `/run/bird-lab` (memory, about
150 MB with every trial build). Each program checks battery, health, cable and
temperature first (20%, 85 °C) and drives the game through the pad's own event
node and RetroArch's command port. Game names and paths are in the table at the
top of `pace2.py`: use your own files under those names.

## Setting up and taking back

1. Build the preload helpers with the SDK of the installed build, on the Mac:
   `CC -O2 -shared -fPIC -o NAME.so NAME.c -ldl` for `probe2`, `run`, `glwait` and
   `glprof`. `dry-sound` is `../press-sound.c` with `dry-sound.patch`, built like
   `press-sound` in [AUDIO_SESSION](../../../docs/AUDIO_SESSION.md#measuring-it-on-a-unit).
   `play-trace` and `kiosk-latency` are in the folder above.
2. Copy this folder, the helpers and the trial builds (`fix/`, below) to `/run/bird-lab`.
3. **Always, whatever the game is:** `bash shadow.sh on` lays memory copies over all saves, states, memory cards, lists and settings, by every path
   that leads to them, also where DraStic writes beside its games. Games show through and can't be written. The trial's own games go into `ROMS/NDS`
   or `ROMS/PSP` after it, then they never reach the card. A folder of another tested program: `shadow.sh on ports/NAME`.
   **Tell the unit's owner first**: what they play meanwhile is kept in memory only. Then `bash lab.sh on`. It puts `wrap` over `/usr/bin/retroarch` with a bind mount.
   `wrap` preloads the helper named in `mode` and reads `env`, where a script can set
   `BIN` (another RetroArch, named `retroarch`) and `LIBGL_DRIVERS_PATH` (a folder with a driver).
4. Trial cores are bind-mounted over `/usr/lib/libretro/NAME.so` by the scripts for one launch at a time.
5. Run scripts detached, `(setsid bash X >/dev/null 2>&1 &)`, so they finish without the
   link. `touch /run/bird-lab/stop` ends most of them after the current launch.
   Never kill RetroArch: it is saving.
6. Copy the results off and check them on the host, then `bash lab.sh off`, `bash shadow.sh off`. The first unmounts its own, puts the
   Dreamcast memory cards back and prints the clocks. The second names what changed in memory and compares the whole card with how it was before: it
   ends with 3 when something got past the covers. `bash shadow.sh drop ZZTEST` then deletes the copies, and refuses while a save changed in them that
   isn't one of the named: a person may have played it.
   A restart undoes the mounts too, but not the cards.

### Timing the return to the menu

When testing a replacement `bird-scope`, check what the launcher and the button
program see. A bind mount in the shell can be invisible to the button program.
With the menu up and the trial mount in place, run this in a subshell.

```sh
(
    for name in bird-launcher bird-fixed-controls; do
        pid=$(pidof "$name") || exit 1
        test "/proc/$pid/root/usr/bin/bird-scope" -ef /usr/bin/bird-scope || exit 1
    done
)
```

If this fails, stop the timing run. The program that handles the exit chord
checks the device and inode of the running executable before signaling it.
Even a second copy with the same bytes fails that check. The game can still
close, but the menu can wait for the save. For a game that closes in the
background, check for `Bird game closed behind the menu` in that launch's log.
See [Leaving a game](../../../docs/RETURN_PATH.md).

| In `fix/` | What it is |
| --- | --- |
| `flycast2021_libretro.so`, `wait/` | Flycast with only `flycast-range.patch`, and with `flycast-wait.patch` too |
| `drv3/` | Mesa's `panfrost_dri.so` and `sun4i-drm_dri.so` with `mesa-readpixels.patch` |
| `ra/`, `ra0/` | RetroArch with and without `bird-repeat.patch`, each named `retroarch` |
| `kiosk/bird-kiosk` | The kiosk under test |

`build.sh` makes both RetroArchs.

## Time inside an ordinary core

[`frame-clock.c`](frame-clock.c) measures a run of a libretro core in its usual player. It
counts new pictures, requests to repeat a picture and runs that send no picture. It
measures elapsed time, CPU time of the thread that calls `retro_run`, and how much of that
CPU time the player spends inside the video callback. This leaves out work on other
threads. A call from another thread or outside a run adds to `outside_total`. Check that
number before interpreting the picture count.

Use the same headers and libraries as the player. On the host, check the counters and
the reading of a short or interrupted run with
`python3 -B check-frame-clock.py PATH/TO/libretro.h`. With the SDK's compiler build
`CC -O2 -fPIC -shared -o frame-clock.so frame-clock.c -ldl -lz`.

With the covers on as above, work from `/run/bird-lab`. Put the core there as
`frame-core.so` and mount `frame-clock.so` over the core the player opens. Keep a
separate copy of the original file. A link to the mount point would open the clock
again. The clock uses an empty file made by `python3 -B frame_clock.py create frame-clock`.
Use a new one each time.

1. Open the game. `python3 -B frame_clock.py progress frame-clock` gives the number
   of complete runs so far. Leave before the file fills at 65,536 runs.
2. After the game closes and the save finishes, take the mount back.
3. `python3 -B frame_clock.py report frame-clock --skip 300 --runs 3200` measures
   runs 301 to 3,500. The interval runs from the previous return to this return.
   The first interval starts when the game finishes loading. Compare the same
   section in the same game with both cores under the clock.

To compare a position saved by one core and reopened by another, make an empty
`frame-verify` file alongside the clock. The log gives the length and CRC-32 of each
successful save or load and says when a core refused one. Remove the file before
timing an opening. Reading all those bytes takes time.

## Does Box64 reuse the right code?

From the host with clang and ld.lld on PATH, run
`python3 ports/box-cache.py make samples`. Copy the three files and the script to
a fresh folder in `/run/bird-lab` on the handheld. In there, with the covers on,
run `bash ../quiet.sh python3 -B box-cache.py try .`. The test also runs on an
ARM64 Linux host with `--box PATH/TO/box64`. It keeps the home and the cache
in its own temporary directory. Only use the three programs you just built.

The programs do arithmetic and print four bytes. They have enough code to
pass Box64's minimum for writing a cache. One update changes a single operand
and the answer. Another changes the file length. The check uses one path
throughout. It checks the answer and Box64's report of whether it loaded a
cache, including when going back to an earlier version.

Mode 0 ignores the cache, 1 can write it and 2 only reads it. The times
include starting and leaving the program. The first group starts with an empty
cache directory every time. The second has a cache available. Both run without
logging. The results describe translation and reuse in isolation. To see what
a person gains in a port, time the whole opening.

## Does a port keep running without sound?

Some ports wait until SDL2 takes more samples. If the sound process ends,
they can stop drawing too. The check in `ports/` plays silence on a private
PipeWire server, stops that server and counts frames of sound the client
takes. It never connects to the speaker. The installed server stays up.

Build `ports/sound-clock.c` against the target SDL2 with
`$CC -std=gnu11 -O2 -o sound-clock ports/sound-clock.c -lSDL2`. Use
the same folder for that program, `ports/sound-loss.py` and
`ports/silent.conf`. At the menu, under the covers, run
`bash quiet.sh python3 -B sound-loss.py --unit`. Add `--sdl PATH`
to use a trial library. On Linux with PipeWire and its tools installed,
run `python3 -B sound-loss.py` in that folder.

Each run starts with two active links to a silent sink. After one
control, the server comes back after 50 or 2,000 ms or stays down
(`delay` of −1). Check both the queue and callback interfaces.
`empty` counts consecutive 100 ms intervals without a sample.
`fraction` is the rate divided by the requested rate, `last` the
same over the last 800 ms. The last interval matters because a client
could stand still at the end. `first_ms` and `again_ms` include
setting up ports, connecting both channels and seeing them active.
Listen for breaks separately.

## Loading a heavy scene and proving it loaded

Play to the scene once and leave: RetroArch saves the position by itself. The first
run keeps that file as `fixture-SYSTEMGAME` and every later run starts from
the same bytes. A run is refused unless RetroArch logged `Resume applied`
(`"resumed": true`); a run without it is worthless.

**Dreamcast needs one more step.** A position names the memory cards it belongs to and is
refused when they changed, which every launch does. Move the original positions to `orig/`,
keep one set of cards in `vmu0/`, then run `pairdc.py`: it writes that set into the
positions. `pace2.py` puts the cards back before every start. `lab.sh on` takes the unit's own
cards as `vmu0/`; keep a copy on the host.

## What each one does

| Program | Measures |
| --- | --- |
| `many-arms.sh` (or `cores-arms.sh`: every core in `fix/cores/`), then `many.py OUT GAMES ARM...`, then `manysum.py DIR SHEETS` on the host | **Before a new emulator replaces the installed one**: many games, each with both, played by a script for 85 s. Speed, the card's own count of sound breaks, crashes, seven pictures a game side by side, the way out and back into the position. A run below 60% speed ends after 24 s |
| `drv.sh DRIVER LABEL START SECONDS COMMAND...` with `thr.py` | One run with another Mesa driver laid over the installed one, and each thread's share of a core, its waits and the memory meanwhile. Not yet tried on a unit |
| `speed.py GAME LABEL` with `run.so` | **Game speed**: sound samples made per second against the core's rate. Also new pictures and repeats a second, and how many refreshes each picture stayed. `CFGADD` adds RetroArch lines |
| `opt.py GAME LABEL` with `probe2.so` | Pictures queued in a quiet 20 s, CPU idle, presses, two screens. Shows the option set and hashes of what was loaded |
| `pace2.py GAME PRESSES f1416`, then `pacing.py FILE` on the host | Press to picture. The checksum of the panel's buffer is off in `pace2.py` (its `Watch` is never started), so use `press.py` |
| `scene2.py`, `gsum.py` on the host | One matched scene at several CPU speeds: pictures, late ones, CPU time a picture, memory, sound. `clocks.sh` runs all games |
| `check.py GAME LABEL SECONDS` with `glwait.so` | Byte check of pictures read back on the GPU against the CPU path |
| `glwait.c`, `glprof.c`, `glsum.py` | Tracers: which GL call waits for the GPU, and time by call. They cost time, so never quote their speed |
| `pix.py` | The same position stepped picture by picture, for comparing two builds |
| `act.py GAME LABEL` | Volume message, menu, pause, fast forward, save and load a state, a screen after each |
| `save4.py GAME LABEL save\|load` | Leaves as the menu does, starts again from that state |
| `clk.py` | The game's own clock, a second way to get speed |
| `kiosk2.py`, `kiosksum.py`, `kgame.py`, `kgsum.py` | The kiosk with a test program, and DS or PSP through it |
| `file-arms.sh` | `starts.py` with one file of the system against another, such as a library or RetroArch |
| `scanout.py` | Whether the kiosk shows a program's own picture, and the graphics time, pictures and memory with and without it. `PROBE=1` adds press to panel, `ARMS=control,control+3` compares the kiosk's wait. `sum` says what fails |
| `heat2.py GAME SECONDS` | Clock, heat and pictures over 30 minutes |
| `press-sound.py LATENCY` | Press to speaker, RetroArch and SDL |
| `unplugged.py` | Battery comparison without the cable. Needs a person to pull it |
| `late.py cores`, then `latesum.py` | Button to picture, arqGBA against the installed mGBA in two GBA games, ABBA. Put arqGBA's core at `fix/arq_gba_libretro.so` |
| `power-cores.sh` after it | Battery draw of the two in one scene, ABBA. A person pulls the cable once |
| `ds-run.sh GAME...` | DSperate against DraStic with [ds-bench.sh](../../dsperate/ds-bench.sh), log synced to the card for each line |
| `two-saves.py GAME LABEL` with `run.so` | How long a game stands still at a save, and at a second one 0.1 s and 0.6 s after it. The states go to a folder of their own on the card. Tried with a small game on a computer, not yet on a unit |
| `save-watch.py SECONDS FOLDER...` | How a program writes a save, seen from outside: every file made, renamed or deleted there, and when the card got the bytes. For programs whose code we don't have |
| `grab.py OUT` | The panel's current buffer |
| `choppy.py GAME LABEL fix\|power`, then `choppy-sum.py DIR` on the host | **Sound breaks**: records the speaker's monitor for a minute, counts stretches of 2 ms or more that don't change, with speed, batch times and the card's counter beside them. `PAIRS=10` adds presses in the same launch |
| `sound.py GAME LABEL` | Sound and speed with `dry-sound` only. Its `gaps` also count quiet sound: use `choppy.py` |
| `visits.py planes\|rows\|open\|save\|keys GAME`, `now N`, `png FILE...` on the host | The [menu inside a game](../../../docs/GAME_MENU.md) and the [performance display](../../../docs/PERFORMANCE_DISPLAY.md) without hands: press to menu, closing to the game's next picture, saving, loading, Quit, what Menu does with other buttons, and pictures of all planes together. `mode` has to be empty. Tried against a pretend display only |
| `late.py beside`, then `latesum.py` on the host | What both cost: the menu switched on but closed, the display small and large, each against off. Late pictures, press to picture, the work for a picture, ms a second of each thread, sound |
| `press.py FILE...` on the host | Button to the first picture queued after RetroArch read it, from any run with presses. It does not check that the picture shows the answer |
| `pipewire.py OUT I T T I` | Installed PipeWire against the trial in `/storage/pw`: the table in [AUDIO_SESSION](../../../docs/AUDIO_SESSION.md#pipewire-1612) |
| `sched.c`, `slow.c`, `stall.sh LABEL...`, then `stallsum.py DIR LABEL [MS]` on the host | Soulcalibur from power-on: every switch between threads, a sample of the program counter each ms and card reads, beside graphics calls and reads over 5 ms. The reader takes each gap in the sound and says whether each thread ran, waited for a core or slept |
| `n64list.py STATE` on the host | What an N64 game last sent to the graphics chip, read from a saved position of ParaLLEl: its graphics program, where it draws and what the TV shows, as text. For a picture that is wrong or missing |
| `n64cmp.sh CORE GAME LABEL STEP...`, `n64sum.py DIR` on the host | One N64 game from power-on with today's core or ParaLLEl. Presses follow the **game's own clock**, so a slow core gets them at the same game moments. Speed, pictures, CPU by thread, memory, sound, presses, pictures, battery save. `n64sum.py sheet` puts pictures side by side |
| `dc.sh CORE LABEL STEP...` | A Dreamcast game from power-on with presses by the game's own clock, for loading times |
| `psppr.py OUT old\|new SECONDS COUNT [ROM]` | PR1 and PR2: starts and leaves a PSP game, with and without the resume point |
| `psp-state.py FILE...` | What a PSP resume point or position says about sound: who made it, timers, channels, voices, who waits. For one that comes back silent. Runs on the computer, prints none of the game's memory |
| `menu-path.c`, `plane-first.c`, `plane-regs.c` | The in-game menu from the tap to the panel: RetroArch's steps, how its display plane appears, and when the display engine's registers change. Lab libraries, never in a build |
| `wonderswan.py OUT.ws` | A cartridge of our own that runs at 75.47 pictures a second |
| `ports/zznet.cs` | A stand-in for a port on .NET, for `closing.py`, as `zzgame` is for the others |
| `midsave.sh CORE.so save`, then `load N LABEL` | Soulcalibur saved while a disc read is under way, and started again in either core |
| `threads.py`, `keys.py` | Every thread's priority and cores. Every button of every device: `keys.py check` says which presses were a person's |
| [flycast-ahead.patch](../../system/flycast-ahead.patch) | The fix for the stalls in Soulcalibur's intro, measured below |
| [PARALLEL.md](PARALLEL.md) | ParaLLEl N64 without Angrylion: build, findings and what the switch needs |
| `steps.c` | Every step behind one game start, with times: programs, files, waits, the first picture. Attach it to the program that starts games, then press A. `steps PID SECONDS`, needs nothing preloaded |
| `dcsum.py RUN-FOLDER...`, on the host, after `many.py` with Dreamcast games | Speed by the sound samples, breaks, the two busiest threads beside the speed for each ten seconds, and what changed on the memory card. In `many.py` every Dreamcast run begins with the cards in `blank/`; `CARDS=1` also starts each core with the card the other one left, `PLAY=G` holds the right trigger after the menus |
| `core-sound.py OLD.core.pcm NEW.core.pcm SECOND...`, on the host, after `many.py` with `SNDREC=1` | Whether a sound is missing in one of two cores: lays what both handed to RetroArch on each other by the game's own clock, then loudness in steps of 100 ms and the loudest frequencies. The recordings stay on the host |
| `quiet.sh COMMAND...` | Runs a test muted, and puts mute, volume, governor and its limit back afterward. Every game start unmutes, so it follows `pactl subscribe`: read every 20 ms, a GBA start was never unmuted. A look every 2 s alone let up to 1.6 s be heard |
| `starts.py OUT N LABEL=SYSTEM/FILE=CORE...` | How long a game takes to start: the first of its system, a new game, the same again. Session, picture, sound, and leaving it |
| `firsts.py` | A game's start from the A button in the menu, program, core, first picture, sound: warm, speaker asleep, out of memory, only packed, right after a restart, or loaded ahead by `preload` |
| [`exit/probe.patch`](exit/probe.patch), with `opening/run.sh exits` | For a RetroArch of the lab only, on top of all of the build's patches: at the first moment of quitting it puts the menu's old picture on the panel, and makes and ends one copy of its process, then goes on as usual. Put it into `/run/bird-lab` as `probe-retroarch`. Each exit's line then says, in ms from the chord, when the request came, when the last picture was done, when the menu's picture was there (`shown`, with the refresh it came with) and how long the copy took (`copied` less `shown`). It shows how early a menu could be seen, not that one would work |
| [`people/`](people): `aside.sh`, `view.py`, then one of `switch.py`, `kiosk_menu.py`, `players.py`, `film.py`, `hold.py` | What a person does, without one, on copies in memory: from game to game (GS1 to GS7), the in-game menu over PSP, DS and ports, two players, the film and the kept song, one game held open. Each file's first lines say how. Pictures go to `shots/` and have to be looked at |
| [`opening/run.sh STEP...`](opening/run.sh), then `opening/report.py OUT` and [`opening/split.py OUT`](opening/split.py) on the host | Opening and leaving light games on build 20, with RetroArch and with the [small player](../../../apps/player/README.md), and SP1 and SP5. Copy `quiet.sh`, `shadow.sh`, `firsts.py`, `starts.py`, `grab.py`, [`rom.py`](../../system/save-count/rom.py), and that folder's files (it has a `drive.py` of its own) into `/run/bird-lab`, the player's trial into `small-player/`, and correct the names in `games.txt`. Run on C with build 20. The first step, [`b48`](opening/b48.py), asks what reading the game under the cursor ahead gains and costs; it needs a `bird-ready` of `main` in `/run/bird-lab` and the menu left on the SNES list, a few rows down. `exits` times leaving a game: when the menu's picture is back, how long the panel had none, and when the menu works; with `new-retroarch` there, that one too. By name only: `button` times a press and a release to the refresh that shows the answer, with [`button.py`](opening/button.py)'s three small games, whatever program plays them, `port` (with `PORT=PORTS/Name.sh`) times closing a port and lists which of its processes were still there when, and `scene` watches the listed games from one kept position in both programs (refreshes without a new picture, sound breaks with `dry-sound` there, processor, memory). `closing` leaves [three ports of our own](ports/closing.py) that save in their last second and looks whether the save is whole; with `ARMS='new first first new'` the [menu comes first](../../../docs/RETURN_PATH.md#the-menu-first), and it also does what a person does while a port still closes. `split` parts a start into card, unpacking and the rest; it also needs `steps` and [`game-start`](../../bench/game-start.c) |
| [`overlay-probe.py`](overlay-probe.py) | Which depths of a Dreamcast overlay the graphics chip still draws, at the menu, one second, nothing on the screen |
| `ahead.py OUT N GAME...` | An emulator read ahead by the real reader against a plain start, also when the game is chosen meanwhile, and what the menu would feel. Not yet run on a unit |
| `probe3.c`, `pre.c` | Helpers of `kgame.py`: presses and pictures of an SDL game, and the static starter that adds it |
| `drive.py STEP...` | Drives a game by hand: launch, keys, waits, screens, leave |

| Script | Runs |
| --- | --- |
| `dreamcast.sh` | Soulcalibur and Crazy Taxi: shipped, range, wait, both. Then sound, pictures, saves |
| `kiosk-games.sh` | DS and PSP in a race with both kiosk timings |
| `kiosk.sh` | The adaptive kiosk. `GAMES=1` adds the two games |

A process moved into its own cgroup by a write to `cgroup.procs`, as bird-init and bird-scope do, waits 0.07 ms for it on A,
0.17 after a pause. Born there with `CLONE_INTO_CGROUP` it is ready 0.01 to 0.09 ms sooner (2026-12-24, `cgspawn.c` in cdeedb94).
Not worth a change while `rcu_expedited` is on.

## Traps

- Our kernel has no schedstat and no ftrace. Thread states come from perf events (`sched.c`).
- `A.py ssh` prints a line of its own before a program's output. Cut it before unpacking, and compare checksums before deleting on the unit.
- A saved position can be silent. Kirby's is, so its "no breaks" meant nothing. Check that the recording has sound.
- `speed.txt` and `aud.txt` are started again by a second RetroArch when a game is left. Read them before leaving.
- The trial RetroArch has neither ALSA nor PulseAudio. A helper that insists on their symbols ends it with code 125.
- A PSP game's race clock is its speed. Pictures a second stay the same while `FrameSkip = 0` slows the race to a quarter.
- Pictures a second is not game speed. Super Mario 64 showed 30 at half speed.
- `ThreadedRenderer` is on, so the N64 emulator runs ahead of the GL thread. A mark must
  travel in the command queue, or it belongs to the wrong picture.
- A trial RetroArch really ran only if its hash is in `loaded`. An old `wrap` ignored `BIN`.
- The unit's clock starts in 1970. BusyBox `tar` has no `-z` and `chrt` has no `-R`.

## Soulcalibur's intro: where the sound stops

One run on A, build 15, installed core, power-on, 2026-12-23 (`stall.sh st-cold1`). After the
first ten seconds the core made no sound for 40 ms or more in 11 stretches, 57 to 225 ms long.
In each of them the emulation thread was **running for 93 to 99% of the stretch**, up to 3 ms
of it waiting for a core and up to 3 ms asleep. Of its samples in those stretches 61% are in the LZMA decoder, 26%
in the disc's error-correction codes and 5% in the block checksum. So neither the graphics thread, the
shader cache, a shared core nor the card holds it up. The one stretch that belongs to
texture uploads (110 ms, six of 10 ms each) is at 5 seconds, before the intro.

**Cause:** without a BIOS file in `bios/dc`, Flycast's built-in BIOS answers disc requests. It
works out when a disc would be done, about 2 MB/s, but unpacks the whole request at once on
the thread that also makes the sound. With a BIOS file the read goes in 32-sector parts.
Any packed Dreamcast game that loads during play is open to it.

**Correction:** in our settings nothing was paced. `gdrom_fast_loading`, "inaccurate" and on by
default, ends every read at once, and the first version of the fix leaves that mode alone. In it the fix changed nothing.

**Fix, measured on A, 2026-12-23** (build 15, 1416 MHz, no presses, breaks counted by `choppy-sum.py`):

| Intro from power-on | Breaks of sound in the recording | Same moment of the intro reached after |
| --- | ---: | ---: |
| Installed core, fast reads (as shipped), 2 runs | 7, 7 | 42.0, 42.0 s |
| Installed core, a disc's speed, 2 runs | 9, 9 | 42.4, 42.4 s |
| Fix, fast reads, 2 runs | 7, 7 | 41.9, 41.9 s |
| **Fix, a disc's speed**, 2 runs | **1, 1** | **40.9, 40.9 s** |

The one that is left starts out of silence and is in every run, so it is the game's own. 78 reads, 8,240
sectors: 0.33 ms to unpack a sector against 1 ms for the disc. The game waited for the other thread
4 times, 6 ms in all, 2.8 ms at worst. No wait over 1 ms on the disc's lock. The new thread has normal
priority and all four cores.

A state saved while a read was open, twice, loads in the new and in the installed core and plays on for
ten seconds, pictures compared by eye. The installed core's saved fight loads in the new one.

**As it ships, 0.4 ms a sector with the range patch** (recipe build `fd2e2429`, A, same day): 7 breaks
installed, then 2, 1 and 1, the last with a log. The second one of the first run is 20 ms long and did
not come back. The same moment is reached about 1.3 s before the installed core and 0.4 s before the fix
at 1 ms. The game waits more often: 28 times in 80 reads, 179 ms in all, 16 ms at worst.

**Loading times** (`dc.sh`, two runs each, a picture every half second of the game): seconds from launch,
installed and `fd2e2429`. Crazy Taxi title 15.9 and 15.7, in the car 44.0 and 43.9. Power Stone title 34.6 and
34.5, fight 69.6 and 69.5. ChuChu Rocket (music from the disc) title 14.9 and 14.8, board 40.3 and 39.4. In 20 s
of play all run at 100% without a break. Pictures a second: Crazy Taxi 34 and 36, Power Stone 41 / 38 and
51 / 50, ChuChu Rocket 60 / 55 and 60 / 54. The game waits for the disc 26, 33 and 266 ms in all, 6 ms at
worst. 18 pairs of pictures, no fault seen. Not tried: a disc change, fast driving, sound while loading.

**After a state is loaded** every version breaks for a while. In each gap of 30 ms or more of the two installed
fight runs the emulation thread was busy recompiling SH-4 code: decoder, optimizer, assembler, allocator. In the
first one, 130 ms, the graphics thread unpacks textures too. No disc and no waiting for a core.

**The fight was measured without the fix.** Its saved state carried the fast setting and switched the
paced reads off. So these runs say nothing about the fix, only about the range patch: 54.6 pictures a
second against 37.6, but 36 breaks of sound a minute against 9 and 0, and 111 when kept to CPUs 1 to 3.

**With the fix, at 0.4 ms a sector** (A, build 15, same saved fight, two runs each, the first 20 s left out):

| | installed | fix | fix and range |
| --- | --- | --- | --- |
| pictures a second | 37.4 / 37.7 | 35.6 / 35.8 | 55.5 / 55.5 |
| breaks of sound a minute | 2 / 0 | 0 / 0 | 2 / 0 |
| emulation thread busy | 91 / 91% | 84 / 84% | 93 / 93% |

So range needs the fix, and the two belong together. The fix alone shows 2 pictures a second fewer,
not explained. 642 reads in the logged run, all of 8 sectors: one waited, 0.6 ms. The one break with
range was 42 ms, the installed core's 26 ms. All versions break 9 to 15 times a minute in the first 20 s after the
state is loaded.

What the emulation thread does in the fight, one sample a millisecond for 60 s:

| | Shipped | Range patch |
| --- | ---: | ---: |
| Thread busy | 91% | 97% |
| Recompiled SH-4 code | 68.3 | 68.7 |
| Unpacking the disc | **7.3** | 6.8 |
| Memory access called from that code | 7.2 | 7.0 |
| Sound chip and its ARM processor | 5.6 | 5.9 |
| Picture list | 4.5 | 4.3 |
| Frontend | 2.3 | 2.3 |
| Kernel | 1.0 | 1.1 |
| Recompiler and block lookup | 0.9 | 0.8 |
| Other | 2.9 | 3.0 |

The rows below the first are per cent of the busy time. The disc is read all through the fight, about
65 ms of unpacking a second. The sound DSP has no sample: it is off, the core's default. The core is
already built with `-O3` and fast maths. `-flto` is only in its link step, so nothing is optimized across files.

From the source: no thread of Flycast raises its priority, and birdOS leaves the game's
threads at normal priority on any core, so the unpacking thread inherits just that, as seen on A. The fork's libchdr has `WANT_RAW_DATA_SECTOR`, on. Turning it off
would skip the error-correction codes, but each block's checksum covers them, so
`VERIFY_BLOCK_CRC` would have to go as well, and a game that asks for whole 2352-byte sectors
would get wrong ones. That is battery only, and not worth the check: leave it.
