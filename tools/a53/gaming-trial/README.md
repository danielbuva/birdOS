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
   `CC -O2 -shared -fPIC -o NAME.so NAME.c -ldl` for `probe2`, `run`, `proof`, `glwait` and
   `glprof`. `dry-sound` is `../press-sound.c` with `dry-sound.patch`, built like
   `press-sound` in [AUDIO_SESSION](../../../docs/AUDIO_SESSION.md#measuring-it-on-a-unit).
   `play-trace` and `kiosk-latency` are in the folder above.
2. Copy this folder, the helpers and the trial builds (`fix/`, below) to `/run/bird-lab`.
3. `bash shadow.sh on` lays memory copies over saves, positions, settings and logs, so the trial leaves the card's alone.
   **Tell the unit's owner first**: what they play meanwhile is kept in memory only. Then `bash lab.sh on`. It puts `wrap` over `/usr/bin/retroarch` with a bind mount.
   `wrap` preloads the helper named in `mode` and reads `env`, where a script can set
   `BIN` (another RetroArch, named `retroarch`) and `LIBGL_DRIVERS_PATH` (a folder with a driver).
4. Trial cores are bind-mounted over `/usr/lib/libretro/NAME.so` by the scripts for one launch at a time.
5. Run scripts detached, `(setsid bash X >/dev/null 2>&1 &)`, so they finish without the
   link. `touch /run/bird-lab/stop` ends most of them after the current launch.
   Never kill RetroArch: it is saving.
6. Copy the results off and check them on the host, then `bash lab.sh off`, `bash shadow.sh off`. It unmounts everything, puts the
   Dreamcast memory cards back and prints the clocks.
   A restart undoes the mounts too, but not the cards.

| In `fix/` | What it is |
| --- | --- |
| `flycast2021_libretro.so`, `wait/` | Flycast with only `flycast-range.patch`, and with `flycast-wait.patch` too |
| `mupen64plus_next_libretro.so` | The N64 core with only `mupen-blit.patch` |
| `repeat/` | The core with `mupen-repeat.patch` too, and `mupen-proof.so` |
| `drv3/` | Mesa's `panfrost_dri.so` and `sun4i-drm_dri.so` with `mesa-readpixels.patch` |
| `ra/`, `ra0/` | RetroArch with and without `bird-repeat.patch`, each named `retroarch` |
| `kiosk/bird-kiosk` | The kiosk under test |

`build.sh` makes the N64 core, the proof core and both RetroArchs.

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
| `many-arms.sh`, then `many.py OUT GAMES ARM...`, then `manysum.py DIR SHEETS` on the host | **Before a new emulator replaces the installed one**: many games, each with both, played by a script for 85 s (PSP 105 s). Speed, the card's own count of sound breaks, crashes, seven pictures a game side by side (each PSP arm starts from the card's own saves), the way out and back into the position. A run below 60% speed ends after 24 s. `pspspeed.py` reads PPSSPP's own speed and pictures a second out of the corner pictures. With `SCENES=FOLDER`, PSP games start from one saved position in every arm |
| `core-sound.py OLD.core.pcm NEW.core.pcm SECOND...`, on the host, after `many.py` with `SNDREC=1` | Whether a sound is missing in one of two cores: lays what both handed to RetroArch on each other by the game's own clock, then loudness in steps of 100 ms and the loudest frequencies. The recordings stay on the host |
| `dcsum.py RUN-FOLDER...`, on the host, after `many.py` with Dreamcast games | Speed by the sound samples, breaks, the two busiest threads beside the speed for each ten seconds, and what changed on the memory card. In `many.py` every Dreamcast run begins with the cards in `blank/`; `CARDS=1` also starts each core with the card the other one left, `PLAY=G` holds the right trigger after the menus |
| `arm.sh on ARM SYSTEM`, `off`, `saves` | One of `many-arms.sh`'s builds laid over the installed one for driving by hand, and the PSP's own saves in the memory copy: names, sizes, sums, leftovers |
| `drv.sh DRIVER LABEL START SECONDS COMMAND...` with `thr.py` | One run with another Mesa driver laid over the installed one, and each thread's share of a core, its waits and the memory meanwhile. Not yet tried on a unit |
| `speed.py GAME LABEL` with `run.so` | **Game speed**: sound samples made per second against the core's rate. Also new pictures and repeats a second, and how many refreshes each picture stayed. `CFGADD` adds RetroArch lines |
| `opt.py GAME LABEL` with `probe2.so` | Pictures queued in a quiet 20 s, CPU idle, presses, two screens. Shows the option set and hashes of what was loaded |
| `pace2.py GAME PRESSES f1416`, then `pacing.py FILE` on the host | Press to picture. The checksum of the panel's buffer is off in `pace2.py` (its `Watch` is never started), so use `press.py` |
| `scene2.py`, `gsum.py` on the host | One matched scene at several CPU speeds: pictures, late ones, CPU time a picture, memory, sound. `clocks.sh` runs all games |
| `proof.py GAME LABEL` with `proof.so` | Compares every picture the core calls a repeat with the one before, over a minute of play |
| `check.py GAME LABEL SECONDS` with `glwait.so` | Byte check of pictures read back on the GPU against the CPU path |
| `glwait.c`, `glprof.c`, `glsum.py` | Tracers: which GL call waits for the GPU, and time by call. They cost time, so never quote their speed |
| `pix.py` | The same position stepped picture by picture, for comparing two builds |
| `act.py GAME LABEL` | Volume message, menu, pause, fast forward, save and load a state, a screen after each |
| `save4.py GAME LABEL save\|load` | Leaves as the menu does, starts again from that state |
| `clk.py` | The game's own clock, a second way to get speed |
| `kiosk2.py`, `kiosksum.py`, `kgame.py`, `kgsum.py` | The kiosk with a test program, and DS or PSP through it |
| `heat2.py GAME SECONDS` | Clock, heat and pictures over 30 minutes |
| `press-sound.py LATENCY` | Press to speaker, RetroArch and SDL |
| `unplugged.py` | Battery comparison without the cable. Needs a person to pull it |
| `ds-run.sh GAME...` | DSperate against DraStic with [ds-bench.sh](../../dsperate/ds-bench.sh), log synced to the card for each line |
| `grab.py OUT` | The panel's current buffer |
| `choppy.py GAME LABEL fix\|power`, then `choppy-sum.py DIR` on the host | **Sound breaks**: records the speaker's monitor for a minute, counts stretches of 2 ms or more that don't change, with speed, batch times and the card's counter beside them. `PAIRS=10` adds presses in the same launch |
| `sound.py GAME LABEL` | Sound and speed with `dry-sound` only. Its `gaps` also count quiet sound: use `choppy.py` |
| `press.py FILE...` on the host | Button to the first picture queued after RetroArch read it, from any run with presses. It does not check that the picture shows the answer |
| `pipewire.py OUT I T T I` | Installed PipeWire against the trial in `/storage/pw`: the table in [AUDIO_SESSION](../../../docs/AUDIO_SESSION.md#pipewire-1612) |
| `sched.c`, `slow.c`, `stall.sh LABEL...`, then `stallsum.py DIR LABEL [MS]` on the host | Soulcalibur from power-on: every switch between threads, a sample of the program counter each ms and card reads, beside graphics calls and reads over 5 ms. The reader takes each gap in the sound and says whether each thread ran, waited for a core or slept |
| `n64cmp.sh CORE GAME LABEL STEP...`, `n64sum.py DIR` on the host | One N64 game from power-on with today's core or ParaLLEl. Presses follow the **game's own clock**, so a slow core gets them at the same game moments. Speed, pictures, CPU by thread, memory, sound, presses, pictures, battery save. `n64sum.py sheet` puts pictures side by side |
| `dc.sh CORE LABEL STEP...` | A Dreamcast game from power-on with presses by the game's own clock, for loading times |
| `psppos.py`, `schedsum.py`, `pspprof.py` | PSP pictures and saved positions; which thread is busy and what it waits in (`t:S` measures the threads, `rt:P` lists or raises the sound threads, `prof:S` samples, `pad` reads what each button and stick arrives as in the game; `SET=SECTION/KEY=VALUE` adds a setting the file lacks); what PPSSPP's thread runs |
| `quiet.sh COMMAND...` | Runs a test muted, and puts mute, volume, governor and its limit back afterwards. Every game start unmutes, so it follows `pactl subscribe`: read every 20 ms, a GBA start was never unmuted. A look every 2 s alone let up to 1.6 s be heard |
| `starts.py OUT N LABEL=SYSTEM/FILE=CORE...`, then `startsum.py FILE...` on the host | How long a game takes to start: the first of its system, a new game, the same again. Session, picture, sound, and leaving it |
| `firsts.py`, read by `firstsum.py` | A game's start from the A button in the menu, program, core, first picture, sound: warm, speaker asleep, out of memory, only packed, right after a restart, or loaded ahead by `preload` |
| `randread.py ROUNDS FILE BIRD_READY LIST` | Whether other card reads stay quick while `bird-ready unpack` runs: random 4 KiB reads alone, beside it at idle priority and at normal priority |
| `exits.py OUT N OLD NEW GAME GAME`, then `exitsum.py` on the host; `bye.py SCOPE GAME GAP` | Two bird-scope programs by turns: way out, the next game right after it, when the save and the card's sync end. bye.py: a clean restart right after a game |
| `pspmarks.py OUT N OLD ASSETS NEW ASSETS SYSTEM GAME...` | Where a PSP start goes: two PPSSPP programs by turns, both in memory, with a fresh and a used settings folder; process, EGL, GPU, first buffer, first picture, sound |
| `pspagain.py OUT N GAME...` | Starts of a PSP game in a row: whether each takes bird-scope's direct way, and the settings lines it looks at after each |
| `pspfirst.py OUT PROGRAM ASSETS GAME` | Which files a PSP start opens, in order, and what a first start gains when they are in memory already. `psp-start-list.txt` is one such start, `psp-start-gaps.txt` every long call and gap of its two main threads |
| `pspsample.py`, under `quiet.sh`, then `samplesum.py` on the Mac | What a warm PSP start computes: 1 ms samples of `sched.c` by turns with undisturbed starts, summed by function for each thread until the first picture. Not run on a unit yet |
| `drvsum.py RUNDIR` on the Mac | The runs of `drv.sh` with different Mesa drivers: speed, breaks, the two busiest threads, memory, and which pictures are the same bytes |
| `exitwhy.py OUT ARCADE GB WAY...`, `sctrace.c` | [RETURN_PATH](../../../docs/RETURN_PATH.md) step 10: ten exits a WAY, an arcade game as installed (A) and with the short picture queue (C), a Game Boy game with the long queue (D) and as installed (E), then one `sched.c` sample each. Needs `DEVICE_PROBE` of `bird-return-latency.py` as `probe-return.py`. `sctrace.c` lists every system call by ptrace: the unit has neither strace nor trace events |
| `ltpos.py GAME STEP...`, `pausecheck.py GAME` | Before `late.py`: takes a saved position on into play, then checks that it opens, that START pauses it and that the paused picture stands still. Most fixtures stood in a pause, a menu or a dialogue. A position counts only beside the in-game save it was made with, so `pace2.py` puts both back before each launch |
| `twoterms.py OUT RETROARCH SCOPE PLAN...` | [POWER_OFF](../../../docs/POWER_OFF.md) P5: a second TERM 20 to 400 ms after the first, while RetroArch saves. Is the position new and whole, and does Resume show the last picture? Build 17's RetroArch loses the save, build 19's keeps it |
| `gate.sh DRIVER LABEL PERIOD COMMAND` with `gate.py`, `calfight.sh` | The gates of [the mapped-buffer driver](../../../docs/MESA_MAPPED_BO_REVIEW.md): any run with another driver for both widths while the kernel takes the waiting graphics buffers back, and what it said about it. Run on C on 2026-12-24 |
| `kiosks.py`, under `quiet.sh` | **Before a new bird-kiosk replaces the installed one**: PSP and DS starts with both by turns, the keymap a program gets, and the volume keys in a game |
| `scanout.py`, under `quiet.sh` | Whether the trial kiosk with `kiosk-scanout.patch` puts a program's own picture on the panel: its log, pictures, the volume bar, ten exits, `CmaFree`. `GPU=1` with `many.py` then gives the graphics chip's time for each program |
| `sep.py`, `sepload.py`, `sepread.py` with `sepwrap.c` | Would an emulator start faster or slower as a separate file than inside SYSTEM, and how much does reading it ahead gain: a PSP game from press to first picture with nothing in memory, only the loading of FBNeo, DraStic and ScummVM, and the same 12 MB read from both partitions. What each needs beside it stands at its top |
| `steps.c` | Every call of all programs behind one start, with times (three times slower while it looks). `warm-start-list.txt` is one such start |
| `preload.c` | Unpacks chosen 128 KiB blocks of SYSTEM's files into memory, with one or more readers |
| `start-marks.c`, built on the Mac, in one start of `starts.py` | Where a RetroArch start's time goes: files, libraries, the core's calls, the game file's reads, first picture |
| `dcclock.sh CORE DC\|DC2 CLOCK LABEL STEP...` | A Dreamcast game with another processor clock, written into the option file. The file is no proof that the core used it: read that in the core |
| `pspstarts.py OUT N ROM BUILD ASSETS SYSTEM` | Starts of a PSP game with the installed PPSSPP and with another build, by turns, all in memory before |
| `psppr.py OUT old\|new SECONDS COUNT [ROM]` | PR1 and PR2: starts and leaves a PSP game, with and without the resume point |
| `midsave.sh CORE.so save`, then `load N LABEL` | Soulcalibur saved while a disc read is under way, and started again in either core |
| `threads.py`, `keys.py` | Every thread's priority and cores. Every button of every device: `keys.py check` says which presses were a person's |
| [flycast-ahead.patch](../../system/flycast-ahead.patch) | The fix for the stalls in Soulcalibur's intro, measured below |
| `parallel-angrylion.patch` | ParaLLEl N64 without Angrylion: [build and findings](PARALLEL.md). Trial only |
| `probe4.c`, `probe4.sh` | The same notes taken at EGL, Wayland and `read()`, for a program with its own SDL inside, such as PPSSPP 2.0.2. Builds on the Mac with clang and lld alone. Not run on a unit yet |
| `pspsum4.py DIR...` | Host. One row for each PSP run: pictures, press to picture, sound breaks with no picture taken meanwhile, memory |
| `probe3.c`, `pre.c` | Helpers of `kgame.py`: presses and pictures of an SDL game, and the static starter that adds it |
| `drive.py STEP...` | Drives a game by hand: launch, keys, waits, screens, leave |

| Script | Runs |
| --- | --- |
| `dreamcast.sh` | Soulcalibur and Crazy Taxi: shipped, range, wait, both. Then sound, pictures, saves |
| `n64-proof.sh`, `n64-speed.sh`, `n64.sh` | The N64 fix: the premise, speed, then behaviour, press to picture and saves |
| `step2.sh PART...` | December's short list by part: speed and sound per set, saves, controls, ROCKNIX's copy setting |
| `kiosk-games.sh` | DS and PSP in a race with both kiosk timings |
| `kiosk.sh` | The adaptive kiosk. `GAMES=1` adds the two games |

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
