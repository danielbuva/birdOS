# Gaming stack

What every kind of game on birdOS shares: the way to the screen and the speaker, the settings a game
starts with, the clocks, and how play is measured. What is changed in each emulator is in
[EMULATORS](EMULATORS.md) and, for its size, [SATURN](SATURN.md).

| Read | For |
| --- | --- |
| [FRAME_LATENCY](FRAME_LATENCY.md), [FRAME_PATH](FRAME_PATH.md) | From the button to the picture, and every copy on the way |
| [AUDIO_SESSION](AUDIO_SESSION.md) | The one sound path |
| [SCHEDULING](SCHEDULING.md) | Threads, cores and priority in play |
| [GAME_LAUNCH](GAME_LAUNCH.md), [RETURN_PATH](RETURN_PATH.md) | Starting and leaving a game |
| [gaming-trial](../tools/a53/gaming-trial/README.md) | How a changed part is tried in front of the installed one, from memory, and taken back |

Labels: **source** was read in our tree or a pinned input, **measured** has a device number behind it,
**estimate** is arithmetic, **unknown** needs a device.

## How each source runs

The table has emulators that birdOS builds and engines that ports from PortMaster bring along; those are examples,
not parts of SYSTEM. The 64-bit cores come from [cores.sh](../tools/system/cores.sh), PPSSPP, OpenBOR and Box64 from
[providers.sh](../tools/system/providers.sh), which also puts the closed DraStic in place, Box86 and its libraries from
[armhf.sh](../tools/system/armhf.sh). The [generated inventory](GAMING_INVENTORY.md) lists each with its source,
license and libraries.

| Source | Path to screen | Path to sound | Execution | We can change | Likely limit |
| --- | --- | --- | --- | --- | --- |
| Software libretro cores (GB, GBA, NES, SNES, MD, PCE, arcade, most others) | RetroArch, GLES, direct KMS | RetroArch, PipeWire | Mostly interpreters, one main thread | Core, frontend, flags, options: all source | Buffering, not CPU. GB costs about 2.5 ms a frame at 480 MHz (measured, isolated) |
| Hardware-rendered cores (N64, Dreamcast, Naomi, Saturn) | Same, rendered by the GPU | Same | Dynarec for N64 and Dreamcast, extra render thread | All source | Render thread, GPU, shader compilation |
| PPSSPP | GLES in the kiosk | SDL or native, PipeWire | JIT, several threads | Source | GPU and main thread. Defaults to skipping frames |
| DraStic | SDL2 with our shim, kiosk | SDL2, PipeWire | JIT, closed binary | Shim, settings, scheduling only | CPU. Defaults to skipping frames |
| OpenBOR | SDL2, kiosk | SDL2, PipeWire | Native | Source | Pak loading |
| GameMaker ports (gmloader, gmloadernext) | SDL2 and GLES, kiosk | OpenAL or SDL2 | Android runner loaded on Linux | Environment, libraries, sometimes loader | One main thread, texture memory |
| Godot, LÖVE, Ren'Py, Pyxel | SDL2 or engine backend, kiosk | Engine | Script VM or LuaJIT | Shared runtime and libraries | Script time, garbage collection |
| Mono, FNA, MonoGame, Java | SDL2, kiosk | FAudio, OpenAL | Managed JIT | Shared runtime | JIT warm-up, collection pauses, memory |
| box86 and box64 games | Translated GL to GLES, kiosk | Wrapped | x86 translated to ARM | Translator, its settings | Translation, memory |
| Source ports (idTech, devilutionx, nxengine and similar) | SDL2, kiosk | SDL2 | Native | Libraries, often source | Varies |
| Future birdOS-native games | Direct KMS or kiosk | One native client | Native | Everything | Our own design |

Consequences:

- **Two presentation paths carry everything**: RetroArch on KMS, and the kiosk.
- **One sound path carries everything**: PipeWire to the H700 codec.
- **SDL2 and Mesa** sit under almost all kiosk games. Improvements there reach
  ports without per-port work, which the house rules forbid.
- Closed code (DraStic, many ports) only responds to shared changes and to
  scheduling. A plan that depends on editing each game cannot cover it.

### Box64 and the second start

Box64 can keep ARM code it translated for an x86-64 program. The
[pinned version](../tools/system/providers.sources) defaults to reading
an existing translation cache (`BOX64_DYNACACHE=2`). It can create the
directory even in this mode. With 0 it skips the cache. With 1 it can also
write a `.box64` file when it unmaps the program or a library, or on exit.
The default minimum is 350 KiB of allocated code. The file includes space
reserved for translations and can be much larger than the original program.

With the launcher's `HOME=/storage`, the usual directory is
`/storage/.cache/box64`. A port can set `XDG_CACHE_HOME` to move the
parent or `BOX64_DYNACACHE_FOLDER` to pick the directory itself.

Box64 picks a file by program path and translation settings. It checks
the cache and translator versions, page size and original file length.
A same-length edit can still load a cache. Box64 marks the translated
blocks for checking against the x86 code when they run. The
[opening test](../tools/a53/gaming-trial/ports/box-cache.py) checks the
answer after each kind of edit and times the first write separately from
reuse.

## RetroArch: upstream now, and later

RetroArch stays easy to pull in, and so do future
ROCKNIX patches, wherever we judge them beneficial. The end product is expected to differ a great deal from
today's, so being close to upstream is a way to take good work, not the goal.

What that means for a change:

- [apps.sh](../tools/system/apps.sh) builds a pinned upstream commit. Our changes are
  separate patches on top, one subject each, and larger new code goes in files of its own
  with a small hook, so a new pin moves with little rework.
- A new RetroArch pin or ROCKNIX patch gets a verdict: what a person gains here, what it
  costs, and take or leave. Being upstream is no reason to take it, and an inherited
  patch needs a reason to stay.
- What is fixed on this handheld belongs in the C code or the build, not in a script
  that checks it at each launch.

A [small player of our own](../apps/player/README.md) for light consoles exists and is off. It isn't a smaller RetroArch but
[made for this device](PLAYING_GAMES.md). RetroArch stays as the control for speed and correct behavior, and saves, positions
and settings must keep working in both.

## Inherited settings

What a game starts with. RetroArch's values are set at each start by [bird-session.h](../tools/system/bird-session.h);
what a person sets for a core or a game wins. The [pinned-source audit](RETROARCH_LATENCY.md) has the rest.

| Setting | Value | Why |
| --- | --- | --- |
| Video thread and queue | No thread and two pictures for [six cores](#retroarch-frame-queue-on-b), a thread and three for the rest | About 15 ms sooner. A core gets it once it has kept every picture that way on a handheld |
| `video_frame_delay` | 0 | [Late reading](FRAME_LATENCY.md#late-reading) is built and off |
| `run_ahead` | Off, and offered only for cores that restore a position [exactly](RETROARCH_LATENCY.md) | |
| Sound | The `pipewire` driver at 48,000 Hz, 64 ms | No resampling behind it. 48 ms is [written and off](AUDIO_SESSION.md#press-to-sound) |
| PPSSPP frame skip | Automatic, at most three | A late picture is left out, so sound and speed hold ([PSP](EMULATORS.md#wipeout-on-psp)) |
| DraStic frame skip | Automatic, three | Same |
| DraStic `hires_3d` | 0, written once for each profile from build 22 on, at every start before | Four times the 3D pixels, 2.5 to 3.5 ms more a picture |
| DraStic `threaded_3d` | 0, the same | 1 saves about 2 ms a picture in Mario Kart, and shows a press 13 ms later in 3D |
| CPU governor in play | `performance`, 1416 MHz | [Modes](#modes) can lower it |

## Hardware facts that shape policy

**CPU.** Voltages come from the H616 table with our upstream patch (source).
A, B and C are all bin 5, by the speeds Linux offers, and chip revision 2. For
that chip we use the maker's own voltages
([cpu-volts.dtso](../tools/system/cpu-volts.dtso)): 1008 MHz 0.95 V, 1104 1.00,
1200 1.05, 1320 1.10, 1416 1.15. Linux gives it 0.90, 0.95, 1.02, 1.10 and 1.10.
They hold from the moment Linux's speed driver starts
([cpu-first-volts.patch](../tools/system/cpu-first-volts.patch)).

| Clock | Voltage |
| --- | --- |
| 480 to 936 MHz | 0.90 V |
| 1008 MHz | 0.94 to 1.02 V by bin |
| 1104 MHz | 1.00 V |
| 1200 MHz | 1.02 to 1.10 V |
| 1320 MHz | 1.10 V |
| 1416 MHz | 1.10 V, 1.15 on bin 5 |
| 1512 MHz, off by default | 1.10 to 1.16 V |

Running at 480 MHz saves no voltage over 936 MHz, so there is little reason to
go below it in a game. At 0.95 V each cycle costs about two thirds of the
dynamic energy it costs at 1.15 V (estimate, square of voltage). Leakage,
memory and the display are not included.

**GPU.** All steps from 420 to 600 MHz use 0.90 V (source). Scaling between
them may cost ramp time for little saving. **Holding 600 MHz brings a start nothing**
(measured on B, 2026-12-26, three PSP games, two starts each way, press to first picture):
904 and 912 ms free against 910 and 910 held, 743 and 709 against 777 and 715, 988 and 988
against 958 and 988. Closed for starts. In play it is still a candidate, but Dreamcast and
Nintendo 64 games already stand at 600 MHz for 80 to 93% of the time (table below).
The GPU still powers down when idle.

**Display.** The 60 Hz mode is 26 MHz over 813 by 533. One of the two panel
descriptions we carry also lists 52 MHz, which is 120 Hz. The other does not.
B's driver lists both 60.0006 and
120.0012 Hz (read on the device, 120 Hz never tried). A and C are unknown. At 120 Hz with each frame shown twice,
scanout takes half as long. We also own the panel description, so a refresh
that matches 59.73 Hz or 50 Hz systems is possible. New timings need care and
a person watching the screen.

**Heat.** The CPU's trips at 60 and 70 °C are tied to its clock in the device tree
([cooling maps](GAMING_THERMAL_PROPOSAL.md)). The 60 °C step slows nothing: the kernel counts steps from 1512 MHz, which is
switched off, so one step down is the usual 1416 MHz. Slowing starts at 70 °C, as far as needed. Left like this on
purpose: 60 °C is far from harmful. 30 minutes of Crazy Taxi at 1416 MHz on USB power (B) reached 57.4 °C.

## Modes

Performance, balanced (the default) and battery saver, chosen in **Settings > Games > PERFORMANCE MODE**.
Battery saver is the only mode allowed to give up latency, and only because the user asked for it. No mode gives up
accuracy, saves or full game speed without saying so. The rules behind it:

- The mode is decided once, at the launch, by the program that owns the game. No service stays running, and the menu
  gains no work.
- What the user set wins. Limits start after the first pictures, so a launch always runs at full speed.
- The old values are recorded before anything changes and put back on every way out.
- No CPU is switched off, and voltage, DRAM and overclock stay as they are. Heat limits stay in the kernel.
- The video queue is the largest latency lever measured, and it is [per core](#retroarch-frame-queue-on-b), not per mode.
- 1008 instead of 1416 MHz [drew less](IDLE_POWER.md#first-unplugged-run-on-b) in Vagrant Story, but is
  [not proven free](#1008-mhz-in-play-on-b) for any game tested. So balanced stays at 1416.
- The chip has no reading of the current it draws. Power is measured by the battery's voltage.

### Modes in the launch owner

[bird-perf.h](../tools/system/bird-perf.h) is compiled into `bird-scope run`, the program that owns a game's life, and applies a
mode to every game, port, player and reader it starts. Launches that fall back to `run-content.sh` have no mode. Tried on C:
5 s into a game saver holds 1008 MHz and performance holds the GPU, a launch is as fast as in balanced (n=8 each), and
a normal exit, a forced stop and a killed owner all restore the defaults.

| | Performance | Balanced | Saver |
| --- | --- | --- | --- |
| CPU | 1416 MHz, as the frontends set it | Same | Capped for Gambatte, mGBA, Snes9x, Genesis Plus GX, PCSX-ReARMed and the reader. Everything else 1416 |
| GPU | Held at its top step from 3 s into the game | Automatic | Automatic |
| Cost at launch | One file read, one record. The hold waits 3 s | One missing file, nothing written | One file read, one record. The cap waits 3 s |

- **Balanced** opens one missing file and writes nothing.
  It changes when a measurement here says a game can lose its 1416 MHz or
  hold its GPU for free, not before.
- **The cap** is the fastest step of the lowest voltage at or above 1008 MHz
  for the unit's speed bin, worked out from `scaling_available_frequencies`
  against the CPU table we ship: 1008 MHz on every bin. Steps
  that match no bin cap nothing. PlayStation kept its frames at 1008
  ([measured](#1008-mhz-in-play-on-b)) with 1 to 2 ms extra delay not ruled out,
  which saver may spend because the user chose it. GB, GBA, SNES and MD are
  inferred from their busiest thread (at most 49% at 1416, so about 69% at
  1008), not measured. Dreamcast and N64 lost frames at 1008 and are not
  capped.
- **Holding the GPU** costs no voltage, since every step is 0.90 V, and
  panfrost still powers it off when idle. Whether it saves time in play is not measured.
- **Launch and return stay at full speed.** The cap and the hold start 3 s after
  the game runs. Before a game the GPU sleeps with its PLL off: on C that write
  took 71 to 73 ms (n=16) with a kernel warning, against 0.6 ms in play (n=6). The owner lifts it and gives back the GPU governor before the menu
  returns, and `bird-scope recover` does the same for a dead owner. Heat
  limits stay in the kernel and still apply on top.
- **What is restored** is in `/run/bird/perf.state`, written before anything
  changes. The CPU ceiling goes back to `cpuinfo_max_freq`, never to what
  `scaling_max_freq` read at launch, because that reading includes heat.
- **One game or system** can have its own mode, chosen with Start ([Emulator and power](MENU.md#emulator-and-power)). It
  counts over the one below.
- **In a running game** the menu has a POWER MODE row ([the menu inside a game](GAME_MENU.md#power-mode)). It
  writes this game's own choice. The CPU ceiling changes at once. The GPU's governor is written 0.3 s after the game
  goes on, because a write to the sleeping GPU takes 70 ms. The menu is another program than the launch owner, so it
  writes the owner's record first, marked `live=1`: the owner restores after the game as usual, and drops a mode that
  was still waiting from the start. Both take `/run/bird/perf.lock`, and the menu changes nothing once the game has
  ended or is closing behind the menu. Saver is offered only for the cores it slows. A fourth mode is a word in
  `enum perf_mode`, a line in `power_modes` ([power.h](../apps/game-menu/power.h)) and its launcher word.
- **The choice** is one word in `Bird/state/power-mode` on BIRD-DATA,
  absent by default, like [menu dimming](IDLE_POWER.md#menu-dimming).
  **Settings > Games > PERFORMANCE MODE** cycles balanced, performance and saver in place; the
  menu stays open, balanced removes the file, and the choice applies from the
  next launch. Over SSH:
  `echo saver >/storage/bird-data/Bird/state/power-mode`.
- **Not in the configurator.** Every card carries all three modes for a few
  hundred bytes, and picking one is an everyday preference, so it belongs on
  the device ([feature policy](../DEV_PLAN.md#feature-policy)).

`test-perf-modes.sh` checks bin detection for all six bins, the default
writing nothing, the hold, the deferred cap, a change from the menu, restore after heat lowered the
limit, a dead owner's record and a damaged one, against a fake sysfs.

## Benchmarks

These extend the [development plan metrics](../DEV_PLAN.md#metrics).

| ID | Metric | Method |
| --- | --- | --- |
| G1 | Button to displayed frame | Injected press to the page flip that shows the response. Light output needs a camera or sensor |
| G2 | Frame intervals: p50, p99, max, missed and repeated | Page flip times, or the kiosk's presentation feedback. [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only) reads both paths from outside the game |
| G3 | Core time per frame at 936, 1008, 1200 and 1416 MHz | `tools/a53` core probe, then the same scene on the device |
| G4 | Sound delay and underruns | [press-sound](AUDIO_SESSION.md#measuring-it-on-a-unit): injected press to the sample leaving the card, gaps and dry time. The codec and speaker after it need a microphone |
| G5 | Average power over ten minutes | On battery only. USB power hides the draw |
| G6 | Settled temperature and time to first trip | Thirty minutes, lid open, noted room temperature |
| G7 | Memory and wakeups in play | PSS, context switches, interrupts. play-trace counts the last two per thread |

Use one fixed scene per class: GB, GBA, SNES, MD, PS1, N64, Dreamcast, PSP, DS,
a GameMaker port and one other engine. Alternate old and new runs, at least
ten presses each, and report medians with the range. Include a heavy title
per class so the easy one does not set policy.

## First baselines on B

Measured on B on 2026-12-21, on USB power. Each row
is one run of 60 one-second samples. The CPU stayed at 1416 MHz throughout.
Scenes are not matched for load, so do not rank systems from this table.

| Game (scene) | CPU use, 100 = one core: median (range) | Busiest thread | GPU clock, fragment busy | CPU zone °C: median (max) | PSS |
| --- | --- | --- | --- | --- | --- |
| GB Kirby (play) | 23 (19 to 27) | 9% | 420 MHz, 3% | 35.1 (36.0) | 55 MB |
| GBA Metroid Fusion (title) | 49 (38 to 62) | 44% | 420 MHz, 3% | 37.2 (38.0) | 74 MB |
| SNES Yoshi's Island (play) | 51 (45 to 70) | 49% | 420 MHz, 3% | 38.0 (38.8) | 75 MB |
| MD Sonic 2 (play) | 60 (41 to 66) | 30% | 420 MHz, 3% | 37.6 (38.6) | 65 MB |
| PS1 Vagrant Story (story) | 52 (39 to 62) | 30% | 420 MHz, 3% | 37.8 (39.2) | 91 MB |
| N64 Mario 64 (play) | 88 (80 to 106) | 49% | 600 MHz for 80% of the time, 46% | 40.4 (41.6) | 189 MB |
| Dreamcast Crazy Taxi (play) | 147 (63 to 165) | 63% | 600 MHz for 93%, 54% | 44.7 (45.9) | 187 MB |
| DS Mario Kart (scene not seen) | 47 (40 to 50) | 30% | 420 MHz, 3%, plus 6% compositor | 40.7 (41.4) | 98 MB |
| PSP WipEout Pulse (probably menus) | 45 (30 to 70) | 24% | 420 MHz, 4% | 39.7 (40.5) | 187 MB |

- No thread filled a core on average in these scenes, so there is room for
  shorter buffering and lower clocks. One-second averages hide single slow
  frames, so this does not prove either is safe.
- RetroArch logged these dropped frames over whole sessions: GB 1 of 4961,
  GBA 5 of 5242, SNES 0 of 5242, MD 0 of 4943, PS1 8 of 5544. N64, Dreamcast,
  DS and PSP have no frame count.
- The CPU zone stayed at least 14 °C under the first passive trip. One minute
  is too short to show settled heat.
- All device interrupts run on CPU 0. The pad's ADC fires about 290 times a
  second. Sound runs at realtime priority 83 and 88, game threads at normal.
- Battery current is not usable, on USB or [unplugged](IDLE_POWER.md#first-unplugged-run-on-b),
  and no ports were on the card. By battery voltage, Vagrant Story at 1008 MHz
  draws less than at 1416.

### Frames and button delay on build 12

B, v0.1.0-alpha.1-if50566a, 1416 MHz, balanced, USB power, 2026-12-22. One launch
and 20 injected presses each. Late means more than 25 ms after the picture before.

| Game | Pictures a second | Late in 20 s | Press to picture, median |
| --- | ---: | ---: | ---: |
| GB Kirby | 59.95 | 0 | 25.0 ms |
| SNES Yoshi's Island | 59.95 | 0 | 23.1 ms |
| MD Batman & Robin | 59.95 | 0 | 22.9 ms |
| GBA V-Rally 3 | 59.95 | 0 | 41.8 ms |
| PS1 Vagrant Story | 59.95 | 0 | 36.3 ms |
| N64 Super Mario 64 | 29.95, at half speed, full speed [since then](EMULATORS.md#why-soulcalibur-and-f-zero-x-show-few-pictures) | | 92.9 ms |
| Dreamcast Crazy Taxi | 59.9 screen updates, 34.2 pictures | 1 | 44.0 ms |
| Dreamcast Soulcalibur | 38.25, [since then 55](EMULATORS.md#soulcaliburs-sound) | 397 | 62.1 ms |
| N64 F-Zero X | 18.95, [97 % of full speed](../tools/a53/gaming-trial/PARALLEL.md) since build 20 | 379 | 140.4 ms |

Super Mario 64's own counters in memory show 15 game frames and 30 screen
updates a second in the castle grounds, where the console has 30 and 60 (two
launches). Pictures a second alone do not show that a core runs slow, and a
sound underrun count of 0 does not either.

**Game speed**, from sound samples made per second: Crazy Taxi and Soulcalibur
100% (one run each), Super Mario 64 50% and F-Zero X 26% (three runs each).

**CPU time a picture (G3)**, two passes each. Asking for 936 MHz gives 720.

| Game | 1416 MHz | 1200 | 1008 | 720 |
| --- | ---: | ---: | ---: | ---: |
| GB | 2.1 ms | 2.3 | 2.6 | 3.3 |
| GBA | 6.7 ms | 7.6 | 8.9 | 11.9 |
| SNES | 8.3 ms | 9.4 | 10.8 | 16.5, and only 50 to 52 pictures a second |

GB and GBA hold full speed at every clock. The other classes are not done.

**Memory of the game alone (PSS)**: GB 43 MB, GBA 53, SNES 62, MD 54, PS1 78,
Super Mario 64 138, Crazy Taxi 150, Soulcalibur 157, F-Zero X 162. PSP 155 and DS
72, both in menus. **Press to speaker (G4)**, test programs, 40 presses, no gaps:
RetroArch 52.7 and 54.1 ms, SDL 130.1 and 128.6 ms.

**Context switches and interrupts a second (G7)**, one launch each, averaged over a
run that stepped through 1416, 1200, 1008 and 720 MHz with tracing on, so only a
rough picture. These runs also had the `GET_STATUS` stall below. A repeat of GB,
GBA and SNES was within 15%.

| Game | Switches | Interrupts |
| --- | ---: | ---: |
| GB Kirby | 4,986 | 4,181 |
| GBA V-Rally 3 | 5,223 | 4,354 |
| SNES Yoshi's Island | 4,896 | 4,201 |
| MD Batman & Robin | 4,916 | 4,191 |
| PS1 Vagrant Story | 5,135 | 4,181 |
| N64 Super Mario 64 | 5,557 | 4,448 |
| N64 F-Zero X | 5,190 | 4,306 |
| Dreamcast Crazy Taxi | 6,717 | 5,094 |
| Dreamcast Soulcalibur | 5,799 | 4,724 |
| PSP, in a menu | 8,317 | 5,969 |
| DS, in a menu | 13,976 | 8,910 |

Do not ask RetroArch for `GET_STATUS` while measuring: 5 of 5 launches that did
stopped for 2.8 to 2.9 s and read 64 MB from the card, 0 of 5 without.

## RetroArch frame queue on B

Isolated on B, 2026-12-21, with a disposable override and the CPU at 1416 MHz.
Two launches and 40 presses per setting (39 for N64 default). Injected press
to the next queued page flip, median (range) in ms. The last two columns are
unthreaded as well.

| | Default | Unthreaded | And two images | And automatic frame delay, cap 1 |
| --- | --- | --- | --- | --- |
| GB | 41.3 (33.5 to 48.9) | 43.3 (34.0 to 49.5) | **26.5** (17.4 to 32.8) | 25.2 (16.6 to 31.2) |
| SNES | 39.3 (32.7 to 48.7) | 41.6 (33.9 to 49.6) | **24.9** (17.5 to 32.9) | 22.6 (16.6 to 32.8) |
| N64 | 85.6 (52.1 to 140.1) | 77.5 (52.6 to 111.8) | 47.0 (19.1 to 98.6) | 53.3 (16.6 to 102.1) |
| N64 flips a second | 30.9 | 31.2 | **24.4** | 24.5 |

GB and SNES kept p99 at 16.7 ms and missed no flips in normal play. A 0.7 s
burst of eight busy processes made one late flip, on SNES with frame delay.
N64 lost 21% of its flips with two images.

**More cores, 2026-12-21 and 22.** The same test up to the first picture sent
after the game read the button, installed builds, two launches and 40 presses
per setting, one game each on two builds. Press to picture, median ms,
threaded with three images against unthreaded with two:

| Core | First game | Heavier or second game | Verdict |
| --- | --- | --- | --- |
| genesis_plus_gx | 39.4 / 24.2 | 40.9 / 24.9 (Sega CD) | Switched |
| nestopia | 41.0 / 26.3 | 41.0 / 26.5 | Switched |
| beetle_pce_fast | 40.4 / 26.2 | 39.9 / 25.5 | Switched |
| gearsystem | 40.5 / 26.3 | 40.7 / 26.4 | Switched |
| picodrive (32X) | 39.7 / 24.1 | 40.7 / 23.9, lost 2 frames each launch | Kept |
| mgba | 35.5 / 20.2, lost a frame, 4.5 under load | | Kept |
| pcsx_rearmed | 39.7 / 26.6, fell to 58.7 fps | | Kept |

The four switched cores had no extra late frames in play on either game. NeoCD,
FBNeo and MAME are not measured.

**Decision, installed since build 12.** `bird-session.h` gives Gambatte, Snes9x, Genesis Plus
GX, Nestopia, Beetle PCE Fast and Gearsystem an unthreaded driver and two
images. Every other core keeps the thread and three images until it passes the
same test. Core and game overrides still
win. Launches that use the script path keep the old settings. Frame delay
stays off, because its gain is within the spread.

**Limits.** The flip after a press may not show its effect, mostly with the
threaded driver, so the default could really be slower than shown. There were
no ALSA underrun errors, but gaps filled inside PipeWire or RetroArch would not
be seen. Light from the screen was not measured.

## 1008 MHz in play on B

2026-12-22, v0.1.0-alpha.1-i4e5879b, four launches and 80 presses per game and
speed. Late means more than 25 ms between pictures, in 20 s.

| Game | Pictures a second, 1416 / 1008 | Late frames | Press to picture, median ms |
| --- | --- | --- | --- |
| Soulcalibur (Dreamcast) | 37.3 / 36.4 | 463 / 492 | 64.7 / 78.7 |
| Super Mario 64 (N64) | 30.0 / 24.0 (three of four launches) | not comparable | 93.2 / 104.2 |
| F-Zero X (N64) | 18.9 / 18.3 | not comparable | 142.5 / 148.4 |
| Silent Hill (PlayStation) | 60 / 60 | 0 / 0 | 39.8 / 41.4 |
| Vagrant Story (PlayStation) | 60 / 60 | 0 / 0 | 39.5 / 40.7 |

Dreamcast and N64 lose frames or delay. PlayStation keeps its frames and runs
about 1.6 °C cooler, but 1 to 2 ms of extra delay is inside a 37 to 44 ms
spread and so is not ruled out. No ceiling changes.

## Core options on a card

RetroArch wrote every option of a core into the card's file at the end of each game, also those nobody had touched, and
the file wins over the core. So a better default in a later build never reached a card that had played the console once.
[bird-options.patch](../tools/system/bird-options.patch) writes only what somebody chose: a value that isn't the core's
own, one changed in this game, or one the file names already. ([check](../tools/cloud/check-core-options.py)). Upstream writes them all as well.

Files that builds up to 20 wrote are full lists, and nobody can tell a choice from an old default in them. A trial that
changes a default looks for `/storage/.config/retroarch/config/<core>/<core>.opt` first: one left over on C cost
Harvest Moon 64 five percent of its speed.
