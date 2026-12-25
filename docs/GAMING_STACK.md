# Gaming stack

How every kind of game runs on birdOS, where the time and energy go during
play, and the plan for tuning it as one system. This began on 2026-12-21 as
an audit of source, pinned upstream inputs and existing measurements.

Labels used here: **source** was read in our tree or a pinned input,
**measured** has a device number behind it, **estimate** is arithmetic, and
**unknown** needs a device. Nothing here is installed because it is written
here.

## What the audit found

1. Launch, return and boot are measured and tuned. Sustained play had one Game
   Boy pacing probe before this audit. [First baselines](#first-baselines-on-b)
   now cover nine systems.
2. Most play-time behavior is inherited. Nobody chose three video buffers, a
   separate video thread, 44.1 kHz output or default frame skipping for this
   device.
3. The largest gains are shared. Most libretro games use one RetroArch video
   and audio path. PPSSPP, DraStic, OpenBOR and ports share the kiosk. All
   of them share the kernel, clocks and thermal policy.
4. The CPU table has cheap headroom that no policy uses, and B's display
   lists a 120 Hz mode that nothing uses.
5. Nothing slows the CPU when it is hot (confirmed on B). Fix this before
   anything adjusts clocks on its own.

## How each source runs

**Source (staging boundary, board task 24):** The table covers both
recipe-built providers and examples of user-installed PortMaster content.
Do not count every row as part of SYSTEM. The multilib recipe calls for
35 AArch64 libretro outputs and no 32-bit ones. The 32-bit side is Box86
and libraries for ports. See
[console.sh](../tools/system/console.sh),
[cores.sh](../tools/system/cores.sh) and [armhf.sh](../tools/system/armhf.sh).
PPSSPP and OpenBOR come from the standalone provider build. The full
provider stage also stages the pinned closed DraStic payload and builds
Box64; [armhf.sh](../tools/system/armhf.sh) builds Box86.

[PortMaster staging](../tools/system/install-providers.sh#L72-L104)
checks the manager and its support files, not a catalog of installed
games. The 51-member hash-verified compatibility archive has no
gmloader, Godot, LÖVE, Ren'Py, Pyxel, Mono/FNA, Java or named game-engine
entries. Those rows describe routes for external ports, not runtimes
verified present in the birdOS recipe. See the [generated inventory](GAMING_INVENTORY.md)
for pinned sources, license hints and the exact SYSTEM linkage readback command.

| Source | Path to screen | Path to sound | Execution | We can change | Likely limit |
| --- | --- | --- | --- | --- | --- |
| Software libretro cores (GB, GBA, NES, SNES, MD, PCE, arcade, most others) | RetroArch, GLES, direct KMS | RetroArch, ALSA plugin, PipeWire | Mostly interpreters, one main thread | Core, frontend, flags, options: all source | Buffering, not CPU. GB costs about 2.5 ms a frame at 480 MHz (measured, isolated) |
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

## RetroArch: upstream now, and later

**Direction (dani, 2026-12-22).** RetroArch stays easy to pull in, and so do future
ROCKNIX patches, "that we can judge as beneficial or not". dani also expects the end
product to be "very different than our current product". So being close to upstream
is a way to take good work, not the goal.

How we apply that to a change today (our reading):

- [apps.sh](../tools/system/apps.sh) builds a pinned upstream commit. Our changes are
  separate patches on top, one subject each, and larger new code goes in files of its own
  with a small hook, so a new pin moves with little rework.
- A new RetroArch pin or ROCKNIX patch gets a verdict: what a person gains here, what it
  costs, and take or leave. Being upstream is no reason to take it, and an inherited
  patch needs a reason to stay.
- What is fixed on this handheld belongs in the C code or the build, not in a script
  that checks it at each launch.

**A player of our own is [planned](PLAYING_GAMES.md)** (dani asked for the plan on 2026-12-22,
building it is not decided). It is not a smaller RetroArch: it "can be completely reimagined to fit our
goals and priorities" ([the vision](../DEV_PLAN.md#the-vision)). RetroArch stays as the
control for speed and correct behavior, and saves, states and settings must keep working.

## Inherited settings

The RetroArch values below are from the pinned H700 seed. Managed sessions
can override runahead and audio latency; existing user settings are not
reseeded. See the [pinned-source audit and trial order](RETROARCH_LATENCY.md).
B's RetroArch config file has these values (read 2026-12-21). PipeWire runs at
48000 Hz with a 1024-frame quantum and the speaker with a 1024-frame period
(21.3 ms each), so RetroArch's 44100 Hz output is resampled. These sound
values predate the new [audio session](AUDIO_SESSION.md).

| Setting | Value today | Effect | Candidate |
| --- | --- | --- | --- |
| RetroArch `video_threaded` | true | Extra copy and worker; can drop frames. Not used by hardware-rendered cores | false |
| `video_max_swapchain_images` | 3 | May return before the just-queued KMS flip finishes | 2 where the core meets its deadline |
| `video_frame_delay` | 0, auto off | No added wait before the next frame | [Late reading](FRAME_LATENCY.md#late-reading) per core after check B6 |
| `run_ahead` | off | Leaves the game's own input lag in place | Per core, only where state restore is exact |
| `audio_out_rate` | 44100 on B; managed sessions write 48000 in the development build | Requested backend/resampler output rate | Confirm the stream and sink negotiate 48 kHz on C |
| `audio_latency` | 64 ms default | Requested latency; a core can raise it | 48 ms ([guest](AUDIO_SESSION.md#press-to-sound)), after C |
| `audio_driver` | alsathread on B; managed sessions write `pipewire` in the development build | Native PipeWire stream; no ALSA plugin or extra worker | Check routes, underruns and first sound on C |
| PPSSPP frame skip | Automatic, at most 3 | A late picture is left out, so sound and speed hold | Fixed at 1 if more games run better that way |
| DraStic frame skip | automatic, 3 | Same | Off where the game holds speed |
| DraStic `hires_3d` | 1 | Four times the 3D pixels | Per mode |
| CPU governor in play | performance | 1416 MHz for a Game Boy game and a Dreamcast game alike | Per profile |

The Game Boy probe measured 41.03 ms from injected press to the next queued
frame (34.23 to 52.33, n=10), about 2.5 frames. That is the baseline to beat.

## Hardware facts that shape policy

**CPU.** Voltages come from the H616 table with our upstream patch (source).
B's available speeds match bin 5, which
allows 1008 MHz at 0.90 V. The bins of A and C are unknown.

| Clock | Voltage |
| --- | --- |
| 480 to 936 MHz | 0.90 V |
| 1008 MHz | 0.90 to 1.02 V by bin |
| 1104 MHz | 0.95 to 1.00 V |
| 1200 MHz | 1.02 to 1.10 V |
| 1320 and 1416 MHz | 1.10 V |
| 1512 MHz, off by default | 1.10 to 1.16 V |

Running at 480 MHz saves no voltage over 936 MHz, so there is little reason to
go below it in a game. At 0.90 V each cycle costs about two thirds of the
dynamic energy it costs at 1.10 V (estimate, square of voltage). Leakage,
memory and the display are not included.

**GPU.** All steps from 420 to 600 MHz use 0.90 V (source). Scaling between
them may cost ramp time for little saving. Holding 600 MHz during GPU games is
a candidate; the GPU still powers down when idle.

**Display.** The 60 Hz mode is 26 MHz over 813 by 533. One of the two panel
descriptions we carry also lists 52 MHz, which is 120 Hz. The other does not.
B's driver lists both 60.0006 and
120.0012 Hz (read on the device, 120 Hz never tried). A and C are unknown. At 120 Hz with each frame shown twice,
scanout takes half as long. We also own the panel description, so a refresh
that matches 59.73 Hz or 50 Hz systems is possible. New timings need care and
a person watching the screen.

**Heat.** The tree has CPU trip points at 60 and 70 °C. Up to build 8
nothing was attached to them: B had CPU and GPU cooling devices, but none
was bound to a zone, so the first action was the critical shutdown at 110 °C
(read on B) and a long game at a fixed 1416 MHz had no soft limit. Since
build 12 the device tree binds the CPU to both trips
([cooling maps](GAMING_THERMAL_PROPOSAL.md)). Checked on B, build 12: both bind,
but the 60 °C step slows nothing. The kernel counts steps from 1512 MHz, which
is switched off, so one step down is the usual 1416 MHz (state 1 at 65 °C under
four busy loops). Slowing starts at 70 °C, as far as needed, and has not been
seen yet. Left like this on purpose: 60 °C is far from harmful, and a real
slowdown there is untested.

## Where each optimization belongs

| Optimization | Reach | Applied at | Priority served | Check that could reject it |
| --- | --- | --- | --- | --- |
| Slow the CPU at a hot trip | Shared | Boot (device tree) | Safety | Trips during normal play |
| Unthreaded video, two images, automatic frame delay | Libretro | Build default | Latency | Missed frames in heavy cores |
| One sound rate and a smaller buffer | Shared | Build default | Latency, CPU | Underruns, Bluetooth |
| Kiosk direct scanout and latest-moment commit ([commit in source](FRAME_LATENCY.md#kiosk-games-under-bird-kiosk), [scanout proposed](FRAME_PATH.md)) | Kiosk games | Build | Latency | Missed frames, popups over the game |
| 120 Hz or content-matched refresh | Shared, panel dependent | Launch | Latency, smoothness | Flicker, blank on switch, HDMI |
| Hold the GPU at 600 MHz | GPU workloads | Launch | Latency | Energy per minute |
| CPU ceiling by profile | Workload | Launch | Battery | Any added latency in balanced mode |
| Thread placement and priority ([map and first trial](SCHEDULING.md)) | Workload | Launch | Latency | Starved sound or input |
| Run-ahead | Core | Launch | Latency | Any state difference |
| Frame skip off, internal resolution | Workload, some games | Launch | Accuracy | Sound breaking up |
| Link-time and profile-guided builds | Hot cores | Build | Latency, then battery | Accuracy, larger pages |
| Shader and JIT caches kept between runs | GPU, JIT | Launch | Latency | Stale cache after an update |
| React to missed frames or heat | Workload | Live | Latency, safety | Cost of watching, oscillation |
| Exception for one title | Game | Launch | Correctness | Only with a recorded failure |

Build defaults come first because they cost nothing at run time. Live
adjustment comes last because it has to pay for its own wakeups.

## Workload-aware optimization manager

A proposal. The manager is a small decision made at launch, not a service that
stays running.

**Profiles.** `System > Execution type > Runtime > Core or engine > Game`. A
later level replaces only the fields it names. The build compiles the table
into the existing launch owner (`bird-scope run`), so launch reads no profile
files and the menu gains no work.

**Fields.** CPU floor and ceiling, GPU floor and ceiling, video buffering and
frame delay, refresh mode, sound buffer, thread placement, frame-skip and
resolution choices, and whether live adjustment is allowed. Each field has a
validated range. A value outside it fails the build, not the launch.

**Launch.**

1. The owner already knows the system, runtime, core and path. It resolves one
   profile from the table, the selected mode and any user setting.
2. The user's explicit setting always wins.
3. Launch still runs at full speed. Limits start after the first game frame.
4. It records the previous values, then writes only those that differ.

**Exit.** The owner restores the recorded values on normal exit, crash and
forced stop. Recovery (`bird-scope recover`) repeats it, so a killed owner
cannot leave the menu on a game's clocks.

**Live adjustment, later.** Start only if static profiles leave a measured
gap. Use signals that already exist, such as missed page flips and thermal
events. Raise clocks at once after missed frames, lower them slowly, and never
leave the validated range. Heat limits stay in the kernel, so they work even
if the owner dies.

**Stick polling.** Not part of the manager. The menu ignores the sticks, so a
kernel change that pauses them while no open reader wants them is preferred
over a launch-time setting: a game gets them back by opening the pad, and a
crash leaves nothing to restore. It is
[guest-tested and not merged](IDLE_POWER.md#sticks-rest-without-a-reader-not-merged):
the unplugged run on B showed no saving.

**Limits.** No CPU hotplug: the existing `threads` setting takes cores offline,
and placement does the same job safely. No voltage, DRAM or overclock changes.
The existing turbo and GPU overclock choices stay the user's.

**First obstacle.** Setting `cpugovernor`, `gpuperf`, `threads`,
`display_mode`, `forcepack` or `cores` today sends a launch to the older and
slower script path. The manager must absorb the first three, otherwise
choosing a mode would make launches slower.

### Modes

| | High performance | Balanced (default) | Battery saver |
| --- | --- | --- | --- |
| CPU | Fixed 1416 MHz | Lowest ceiling with **no** measured latency or frame loss, else 1416 | Highest step at the lowest voltage that holds full speed |
| GPU | Held at 600 MHz | Held at 600 in GPU games, otherwise automatic | Automatic |
| Display and input | Lowest latency, 120 Hz if proven | Same latency settings | 60 Hz, one more buffer if needed |
| Run-ahead | Where proven exact | Off unless it is free | Off |
| Launch and return | Full speed | Full speed | Full speed |

Battery saver is the only mode allowed to give up latency, and only because
the user asked for it. No mode gives up accuracy, saves or full game speed
without saying so.

### What the measurements say for the modes

For whoever builds the modes (B, 2026-12-21 and 22). Conditions and ranges are
in the sections linked.

- **Video queue** is the largest latency lever measured, about 15 ms, and it
  is [per core](#retroarch-frame-queue-on-b). Modes should not change it.
- **CPU ceiling** is the one power lever that showed: 1008 instead of 1416 MHz
  [drew less](IDLE_POWER.md#first-unplugged-run-on-b) in Vagrant Story. A lower
  ceiling is [not proven free](#1008-mhz-in-play-on-b) for any game tested,
  so games stay at 1416.
- **Menu power** did not move with stick polling or a 1008 MHz floor.
- **Measure power by battery voltage.** The chip has no discharge current
  reading.
- **Memory reclaim** settings stay ([tried](IDLE_MEMORY.md#proposed-for-bird-init)).
- **Heat** can lower clocks under a profile once the cooling maps are
  installed, so record the running clock with every measurement.

### Modes in the launch owner

**On C, build 11 (-i7b90e03), 2026-12-22:** balanced writes nothing, and
every mode is restored after an exit, a forced stop and a killed owner. Saver
never capped (its table did not match our kernel) and performance held the GPU
before the launch. **Build 12 on C fixes both:** 5 s into a game saver holds 1008 MHz and
performance holds the GPU, neither yet at 1 s, a launch is as fast as in
balanced (n=8 each), and all three ways out restore the defaults. The CPU cooling device is bound to both
trips on C, not yet seen working in heat. [bird-perf.h](../tools/system/bird-perf.h)
is compiled into `bird-scope run` and applies a mode to every launch that
owner takes (RetroArch direct, PSP, DS, ports, the player and the reader).
Launches that fall back to `run-content.sh` keep today's behaviour.

| | Performance | Balanced (default) | Saver |
| --- | --- | --- | --- |
| CPU | 1416 MHz, as the frontends set it | Same | Capped for Gambatte, mGBA, Snes9x, Genesis Plus GX, PCSX-ReARMed and the reader. Everything else 1416 |
| GPU | Held at its top step from 3 s into the game | Automatic, as today | Automatic |
| Cost at launch | One file read, one record. The hold waits 3 s | One missing file, nothing written | One file read, one record. The cap waits 3 s |

- **Balanced is today's build.** It opens one missing file and writes nothing.
  It changes when a measurement here says a game can lose its 1416 MHz or
  hold its GPU for free, not before.
- **The cap** is the fastest step of the lowest voltage at or above 1008 MHz
  for the unit's speed bin, worked out from `scaling_available_frequencies`
  against the CPU table we ship: 1008 MHz on every bin. Steps
  that match no bin cap nothing. PlayStation kept its frames at 1008
  ([above](#1008-mhz-in-play-on-b)) with 1 to 2 ms extra delay not ruled out,
  which saver may spend because the user chose it. GB, GBA, SNES and MD are
  inferred from their busiest thread (at most 49% at 1416, so about 69% at
  1008), not measured. Dreamcast and N64 lost frames at 1008 and are not
  capped.
- **Holding the GPU** costs no voltage, since every step is 0.90 V, and
  panfrost still powers it off when idle. Whether it saves time in play is
  the performance mode's check.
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
- **The choice** is one word in `Bird/state/power-mode` on BIRD-DATA,
  absent by default, like [menu dimming](IDLE_POWER.md#menu-dimming).
  **Manage > Hardware > Battery > POWER** cycles balanced, performance and saver in place; the
  menu stays open, balanced removes the file, and the choice applies from the
  next launch (development build, host only). Over SSH:
  `echo saver >/storage/bird-data/Bird/state/power-mode`.
- **Not in the configurator.** Every card carries all three modes for a few
  hundred bytes, and picking one is an everyday preference, so it belongs on
  the device ([feature policy](../DEV_PLAN.md#feature-policy)).

`test-perf-modes.sh` checks bin detection for all six bins, the default
writing nothing, the hold, the deferred cap, restore after heat lowered the
limit, a dead owner's record and a damaged one, against a fake sysfs.

**Needs B.** Each with battery voltage, `scaling_cur_freq` and frames logged,
alternating modes:

**Reviewed by the gaming thread** (fc8cb39, source and host test): fit for a
build, since balanced changes nothing. Saver is not proven. Gambatte, Snes9x
and Genesis Plus GX now [wait for each page flip](#retroarch-frame-queue-on-b),
measured only at 1416 MHz, so check 1 decides whether their cap stays.

1. Saver on Gambatte, Snes9x, mGBA and Genesis Plus GX: frames, late frames and
   press to picture at the cap against balanced, then the voltage difference
   over ten minutes unplugged. Drop any core that loses a frame.
2. Saver on the reader: page turn time and voltage over ten minutes.
3. Performance on N64 and Dreamcast: frames and press to picture with the GPU
   held, against balanced.
4. Each mode: `scaling_max_freq` and the GPU governor are back at the menu
   after a normal exit, a forced stop and a killed `bird-scope`.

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

Measured on B on 2026-12-21, on the installed bird-init build, on USB power. Each row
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
  DS and PSP have no frame count yet.
- The CPU zone stayed at least 14 °C under the first passive trip. One minute
  is too short to show settled heat.
- All device interrupts run on CPU 0. The pad's ADC fires about 290 times a
  second. Sound runs at realtime priority 83 and 88, game threads at normal.
- **PSP hang, fixed and installed (v6.23-ic1f945a).** Wipeout Pure and Burnout
  Legends stuck in their opening movie in 6 of 7 launches of the installed
  build, with one thread near 100%, an idle GPU and a stop that needed a kill
  after 4.1 s. The movie reader returned 0 when its queue ran dry, and FFmpeg
  asks again forever. [The fix](../tools/system/ppsspp.patch) returns
  `AVERROR_EOF`, and [check-movie.c](../tools/system/check-movie.c) proves that
  the movie goes on after a refill. Isolated on B, 2026-12-21, on
  v6.23-i19f7bd7: 3 of 3 launches of each game passed the movie (one of each
  with a logging build, whose queue ran dry 6 and 12 times). The four launches
  of the plain fixed build ended with result 0, in 0.61 to 0.74 s. WipEout
  Pulse still ran. Nobody listened for sound in step with the picture.
- Battery current is not usable, on USB or [unplugged](IDLE_POWER.md#first-unplugged-run-on-b),
  and no ports were on the card. By battery voltage, Vagrant Story at 1008 MHz
  draws less than at 1416. A per-game 1008 needs button delay and slow frames
  checked first.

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
| N64 Super Mario 64 | 29.95, **at half speed** | | 92.9 ms |
| Dreamcast Crazy Taxi | 59.9 screen updates, 34.2 pictures | 1 | 44.0 ms |
| Dreamcast Soulcalibur | 38.25 | 397 | 62.1 ms |
| N64 F-Zero X | 18.95 | 379 | 140.4 ms |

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

**Still missing:** PSP and DS in play, a port, G3 for the other classes, G5 (a
person has to pull the cable) and G6 (thirty minutes of heat).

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

**Open for frame latency work.** At 1416 MHz Soulcalibur showed 37 pictures a
second and F-Zero X 19 while the processor was 58% and 79% idle and sound kept
its rhythm. Total CPU is not what limits them. The causes and fixes are below.

## Why Soulcalibur and F-Zero X show few pictures

B, 1416 MHz, balanced, 2026-12-22, against build 12. **The N64 fix is on `main`
since 2026-12-23**, for the build after 13. [It passed on A](#the-n64-fix-on-a), run
from memory. The Dreamcast fix is on `main` since the same day, [with a second one for its sound](#soulcaliburs-sound).

| Speed, from sound samples | Build 12 | With the fixes | Runs |
| --- | ---: | ---: | --- |
| Super Mario 64 | 50% | **100%** | 3 / 2 |
| Mario Kart 64 | not measured, 90% without the repeat fix | **99%** | 1 |
| F-Zero X | 26% | **56 to 57%** | 3 / 4 |
| Soulcalibur | 100%, 38.2 to 39.1 pictures a second | 100%, **57.5 to 57.6 pictures** | 3 / 3, speed 1 / 1 |
| Crazy Taxi | 100%, 34.2 pictures | 98.6%, 40.9 pictures. On A 100%, 35.8 | 1 / 1, 2 |

**F-Zero X runs at about a quarter speed** (15 to 19 pictures a second by scene;
its race clock moved 3.8 s in 15.3 s). It already draws at the N64's own
320 x 240, so a lower resolution is not available. A trace of one scene at 15
pictures a second, 67 ms each:

| Step, once per picture | Time | What it is |
| --- | ---: | --- |
| `glCopyImageSubData` | 43 ms | 26.5 waiting for the GPU, 16 copying: Panfrost always does this copy on the CPU |
| `glReadPixels` into a buffer | 15 ms | Unpacking the picture through uncached memory, on the CPU |
| Drawing | 3 ms | |

The GPU is busy 47% of the time, because the CPU waits for it and then it waits
for the CPU. Two changes, which only help together:

- `mupen-blit.patch`: copy with a GPU blit. Alone it gives 20 a second, since
  the wait moves into `glReadPixels`.
- `mesa-readpixels.patch`: let a shader write the buffer. Three traps in Mesa
  24.0.9 were found on the way, each silent. A texel buffer holds 65,536 pixels
  on Panfrost and 320 x 224 has 71,680, so Mesa fell back to the CPU (read in
  bands of rows). Panfrost gave the shader the whole buffer's size in a 16-bit
  field, which wrapped (use the bound range). Mesa's shader never named the type
  it stores, so the Mali compiler took 16-bit floats and wrote green pixels
  (name it). It runs only for 8-bit RGBA into a buffer.

**With both, isolated on B** (build 12, one traced launch each, same scene):
33.5 pictures a second against 14.9, the picture copy 0.7 ms against 42.8, the
read 0.4 ms against 15.0, and the GPU 98.8% busy at 600 MHz. Every picture read
back was compared with the old path: 0 differed in F-Zero X (525), Super Mario
64 (400) and Mario Kart 64's demo races (1,325; its trackside screen was not
seen). Super Mario 64 goes from 15.0 to 20.0 game frames a second, 50% to 67% of
full speed with these two alone.

**The same picture was drawn twice.** Super Mario 64 makes a picture for every
second refresh. GLideN64 drew the unchanged one again in between, and RetroArch
queued it like a new one. The GPU needs 27 to 30 ms a picture and full speed
allows 33.3, so the work fits, but the repeat waited for it, took a place in the
queue and rounded two refreshes up to three. Two patches, needed together:

- `mupen-repeat.patch`: the core says "same picture" when the buffer, the video
  registers and the picture's place are unchanged and nothing drew into it. In
  any doubt, and every fourth time, it draws.
- `bird-repeat.patch` and the gate in `bird-pace.h`: RetroArch then draws and
  queues nothing, and holds the next flip back so that each picture keeps its
  refreshes. A menu, message, shader, pause or fast forward draws as before.

All 1,251 pictures of Super Mario 64 then stayed for exactly two refreshes. In
Mario Kart 64 584 of 619 did, 31 stayed for four. F-Zero X has no repeats. With
skipping off, 364 of 367 repeats in Super Mario 64 and 475 of 478 in Mario Kart
64 equalled the picture before. The other three come 7 to 24 pictures after the
start in both games, probably RetroArch's message about the loaded position,
which the real fix never skips. Not confirmed.

With the copy back to N64 memory off (`EnableCopyColorToRDRAM`) the F-Zero X
scene gives 34.4 a second. The copy now costs less than one picture a second, so
turning it off, which breaks games that read their picture back, is not worth it.

Holding the GPU at full clock gains nothing in F-Zero X either: 33.4 to 34.0
pictures a second against 33.4 to 33.8 on automatic (one launch each, copy fixes
only). It was at 600 MHz and 99% busy both ways.

### The N64 fix on A

A, build 13's own files against the four patches, 1416 MHz, PipeWire 1.2.8, one 60 s
run each, 2026-12-23. The first 20 s, while the saved position loads, are left out: sound
breaks up there with the fix too. A break is 2 ms or more of one unchanging value
with audible sound beside it.

| Game | Speed | Sound breaks a minute | Sound lost a minute |
| --- | --- | --- | --- |
| Super Mario 64 | 50% → **100%** | 1,409 → **0** | 29.9 s → 0 |
| Mario Kart 64 | 56% → **99%** | 1,287 → **9** | 26.6 s → 0.7 s |
| F-Zero X | 25% → **56%** | 892 → 1,830 | 44.9 s → 26.1 s |

Below full speed the core makes too few samples, so sound has to break up whatever
plays it. dani heard this in Super Mario 64 on A (shipped). **F-Zero X still sounds bad.**
[ParaLLEl N64](../tools/a53/gaming-trial/PARALLEL.md) replaced it on `main`.

| Press to the first picture after it, in play | Median | Slowest tenth from | Worst | Presses |
| --- | --- | --- | --- | --- |
| Super Mario 64, without → with the repeat patches | 62 → 60 ms | 74 → 78 ms | 75 → 78 ms | 20 |
| Mario Kart 64, shipped → fixed | 74 → 82 ms | 110 → 132 ms | 110 → 132 ms | 10 |
| F-Zero X, shipped → fixed | 133 → **72 ms** | 209 → 95 ms | 209 → 95 ms | 10 |

Ten presses in one launch can't tell 74 from 82 ms.

- **Repeats are repeats:** of 836 pictures the core skipped in Super Mario 64 and Mario
  Kart 64, 831 equal the one before. The other five differ only where RetroArch's "state
  loaded" message fades, checked by eye.
- **Saves** in Super Mario 64: a position from the fixed core loads in the shipped one and
  the other way round, and the battery save stays the same.
- **Behaviour** in Mario Kart 64: volume message, menu, pause, fast forward, save and load.
- **Other systems with the new driver and RetroArch:** Vagrant Story and V-Rally 3 at 100%
  speed with the same pictures at 12 points. V-Rally 3 had two sound breaks in a minute
  (19 ms) against none.
- **Soulcalibur with the new driver:** four pairs of pictures by eye, no fault seen. It never
  draws the same picture twice, even shipped against shipped, so no exact comparison exists.

ROCKNIX hides the copy-image extensions from every program on the H700
([pull request 3363](https://github.com/ROCKNIX/distribution/pull/3363)), for the same reason
as `mupen-blit.patch`. In place of that patch it gives the same speed: 55.9% against 56.2%
in F-Zero X, 66.7% both in Super Mario 64 (without the repeat patches). Alone, without
our driver patch, F-Zero X stays at 33.9%. The core patch touches one program, so it stays.
The setting gained nothing in [WipEout Pulse](#wipeout-on-psp) either.

### Soulcalibur

**Pictures.** Flycast starts a new picture before the drawing thread is done and drops the old
one. Mesa scans every index list through slow memory, which makes that thread late.
[flycast-range.patch](../tools/system/flycast-range.patch) gives each draw its lowest and highest index.

### Soulcalibur's sound

**Cause.** dani heard it choppy from power-on. Flycast unpacked each compressed disc read at once,
on the thread that also makes the sound. In 11 stalls of 57 to 225 ms that thread was running 93 to
99% of the time, never waiting for the card, a core or the graphics thread. The option
behind it is `gdrom_fast_loading`, "inaccurate" and on by default.

**Fix.** [flycast-ahead.patch](../tools/system/flycast-ahead.patch) unpacks on another thread and
delivers a sector in 0.4 ms, two and a half times as fast as a real disc. DuckStation reads its
discs beside the game for the same reason. The option is off now, under a new name, so a card that saved the old
one gets the fix, and a saved position no longer brings the old setting back.

**Both go in together**, since 2026-12-23 on `main`. The fight reads from the disc all the time, so the first pays for the
second: alone, the range patch keeps the emulation thread busy 97% of the time and breaks the sound.

A, build 15, 1416 MHz, two runs or more each, same day. The build measured is the recipe's own (`fd2e2429`):

| | Installed | New |
| --- | ---: | ---: |
| Soulcalibur, fight, pictures a second | 37.4, 37.7 | **55.5, 55.5** |
| the same with the range patch alone | | 54.6, but 36 breaks of sound a minute |
| Soulcalibur, fight, breaks of sound a minute after 20 s | 2, 0 | 2, 0 |
| Soulcalibur, intro, breaks | 7, 7, 7 | 2, 1, 1. One is the game's own |
| Same moment of the intro | | 1.3 s sooner |
| Emulation thread busy in the fight | 91% | 93% |
| Power Stone, fight, pictures a second | 41.0, 37.7 | **51.1, 49.5** |
| Crazy Taxi, pictures a second | 34.1, 34.2 | 35.9, 35.7 |
| ChuChu Rocket, music from the disc, pictures a second | 59.9, 55.1 | 60.0, 54.4 |

- **Nothing loads later:** title and play in the last three games came at the same moment or up to
  0.9 s sooner (pictures every half second). Game speed was 100% and the sound had no break in 20 s of play.
- **Pictures:** 18 pairs by eye, no fault. **States** load both ways between the installed and the new core.
- **Not tried:** changing discs, sound while loading in the three games, WinCE games (they keep the old way).
- [How it was measured, and what the thread does](../tools/a53/gaming-trial/README.md#soulcaliburs-intro-where-the-sound-stops).

**What is left**

- After a position is loaded every version breaks 9 to 15 times a minute for 20 s. The emulation
  thread is translating the game's code again. Keeping that code across a load is an idea, not tried:
  [it depends on how many blocks a game translates again](../tools/cloud/flycast-translation-budget/README.md), which C counts next.
- 68% of that thread is the game's own translated code. Only a better translator would make real room.
- Threaded rendering off is the usual advice ([Flycast issue 1062](https://github.com/flyinghead/flycast/issues/1062)).
  It is much worse here (255 breaks a minute). Keeping the game off CPU 0 is worse too.
- `flycast-wait.patch` waits for a picture instead of dropping it. It adds nothing once the range patch is in
  (57.6 against 57.5 pictures) and cost sound. No build uses it.
- 48 ms of sound would break up more here ([left out](AUDIO_SESSION.md#review-of-the-smaller-buffers)).

### WipEout on PSP

**PPSSPP 2.0.2 replaces 1.20.2** (its recipe is in source, in no build yet). A at 1416 MHz, the same race with
the accelerator held, 2026-12-23 and 24. Speed is the race clock against real time.

| Race | Version and skip | Speed | Pictures a second | Sound breaks a minute | Press, median and slowest tenth |
| --- | --- | ---: | ---: | ---: | ---: |
| Pure | 1.20.2, 1 | 69% | not measured | 2,148 | not measured |
| Pure | **2.0.2, 1** | **99 to 100%** | 30.0 | 11, each 2 to 8 ms | 80, 121 ms |
| Pure | 2.0.2, automatic up to 3 | 100% | 25 to 29.6 | 20 to 39 | not measured |
| Pulse | 1.20.2, 3 | 84 to 97% | 13 to 15 | 4 to 5 | 134 to 142, 168 ms |
| Pulse | 1.20.2, 0 | 25% | 16 | not measured | 125, 153 ms |
| Pulse | **2.0.2, automatic up to 3** | **100%** | 29.5 | 0 | 82, 101 ms |

- **What held 1.20.2 back** was its emulation thread, 83 to 93% busy, and not the GPU: fragments kept it
  busy 25 to 34% of the time. With skip 0, 31% of that thread searched the list of textures at each write to memory,
  and Mesa read every index of a draw that came without a range. 2.0.2 has both fixes (nuubOS's
  patches gave the older version 100% at skip 3), a faster translator, and keeps its translated code when a position loads.
- **Skipping can flash.** dani filmed WipEout Pure's Load window flashing (2026-12-23). The game swaps its buffers
  between its own picture and the PSP's dialog, and PPSSPP decides about skipping at the swap. `ppsspp.patch` now
  draws every picture while a dialog is up. On A the old version flashed in about 30 of 120 looks, 2.0.2 in none.
  [The check](../tools/cloud/check-psp-dialog.py) fails without the change.
- **Start and exit on A:** first picture 1.56 to 0.93 s in Pure and 1.35 to 0.98 s in Pulse, leaving 0.64 to 0.38 s
  and 0.85 to 0.38 s, memory 127 to 140 MB against 134 to 136.
  A start no longer makes tables, fonts and menu icons that nothing shows yet, and
  [psp-boot.patch](../tools/system/psp-boot.patch) lets the game run as soon as it is loaded.
- **Positions:** 2.0.2 goes on from one that 1.20.2 saved, in both races. A damaged one says so and the game starts normally.
- **15 games**, 2026-12-24 (A for the first nine, C for the rest, muted, 1416 MHz, 105 s each from power-on): full speed and no crash
  in all of them with both versions. 1.20.2 shows 7 to 15 pictures a second of the 30 or 60 a game wants, since it runs with skip 3.
  2.0.2 with automatic skip shows **all** of them in every game, with a fixed skip of 1 half of them in seven. Leaving is faster in
  every game, by 30 to 410 ms. A start takes about 45 ms longer (1,300 against 1,345). Nine of the 15 were still in a menu or at a question.
- **Less work at the start, on C** (Ridge Racer, ten starts each by turns, everything in memory, build 20's PPSSPP against 19's): the first
  visible picture after **0.79 s instead of 1.34**, the sound card 35 ms sooner, the menu back after 0.26 s instead of 0.33.
- **Sound that follows the game** (source only). In one racing game automatic skip left 15 short holes in half a minute, a fixed skip none.
  PPSSPP holds 38 ms of sound ready for every game, too much for one that keeps up and too little after a picture that took 45 ms.
  Our build now remembers how far the sound ran down in the last half minute and keeps just that ready. In
  [a model](../tools/cloud/check-psp-sound.py) a game that keeps up gets its sound 14 to 16 ms sooner, still without a hole, and one
  that stumbles every two seconds has 2 holes a minute against 100. PPSSPP's own "lag sync" has the same idea, but only without automatic skip.
- **Settings:** automatic skip, at most three, and sound without PPSSPP's own stretching (`AudioSyncMode = 0`).
  `DepthRasterMode` 1 gained nothing. birdOS writes both at every start; what a person sets for one game stays.
- Saving, closing, resuming and achievements: `tools/cloud/check-psp-resume.py`.
- **A game's own save** is several files. PPSSPP wrote over them one by one, so a power cut in between could damage a save. Now all
  are written beside the old ones and synced first, then take their places, `PARAM.SFO` last. A small note in `SAVEDATA` names them
  while they move, and the next start of any PSP game finishes a move that was cut off (`BirdSaveFiles` in
  [bird-psp.h](../tools/system/bird-psp.h), checked in the provider build). It happens on PPSSPP's own save thread, so the game doesn't
  wait. Owed on A: one real save, left, and loaded again. Homebrew that writes files by itself is not covered.

### Before build 20

`main` has these since 2026-12-24, after 19 was closed at acc80a67. Each stays out of a signed build until its row has passed on a
unit. What it replaces is one revert away.

| Change | Passed | Owed on C |
| --- | --- | --- |
| [PPSSPP 2.0.2](#wipeout-on-psp) | 15 games, two races. On C seven games go on from their own and from 19's position, and Ridge Racer's own save works both ways between the two (2026-12-24) | The sound reserve in a saved Ridge Racer race, own saves of a second game |
| [ParaLLEl N64](../tools/a53/gaming-trial/PARALLEL.md) in place of Mupen64Plus-Next | Three games on A | 36 games old against new, battery saves with progress both ways with a Controller Pak |
| [The sound's position read right](AUDIO_SESSION.md#the-crackle-in-every-game) in the kernel | On A with 19's recipe: 10 stops in 15 minutes of three N64 games became none | V-Rally 3 on C, three times four minutes, no stop. dani's ears |
| Less work at a PSP start: no names for functions, no filling of the translator's 24 MB, branches looked up only where one can be | Every branch word gives the same target, all resume checks. On C the same replaced functions in God of War as without it, five games right | Passed: seven games, and [the ten timed starts](#wipeout-on-psp) |
| [The lean RetroArch start](#what-a-retroarch-start-leaves-out), [starting while the file comes in](#starting-while-the-file-comes-in) | Host | Ten warm starts each, pads and a USB keyboard, the first message, a save and a normal close |
| A saved position's preview picture is drawn again before it is read. Since `bird-repeat.patch` it could be black in games drawn by the GPU | Compiles, the RetroArch path read | Leave Super Mario 64 and Soulcalibur in play: the picture beside the position shows the game |
| [The menu's language](LANGUAGES.md#in-games) in PSP, DS and Dreamcast games and in RetroArch | Host | Spanish: one PSP, DS and Dreamcast game that has it, RetroArch's menu and its letters, then English again |
| Kiosk: 13 keys, keyboards after the first picture | Host | Eight starts each of a DS and a PSP game, a USB keyboard, the volume box, gptokeyb in a port |
| SDL looks for pads itself in DS and ports | Host | Buttons in both, a pad plugged in later |
| [Compressed discs read faster](CORTEX_A53.md) in eight cores | Same bytes from good and damaged blocks. Its unpacking part 29% fewer cycles on B | One Dreamcast and one PlayStation load before and after, Soulcalibur's fight |
| [Dreamcast's sound channels and display lists](CORTEX_A53.md) | Same samples, memory and saved states as the old code. About 44% and 34% fewer cycles, estimated | Soulcalibur's fight, pictures and speed, before and after |
| Light cores: quicker starts (NES, SNES, Mega Drive, Master System, PC Engine, 2600, GBA, arcade, C64, Amiga) | Same pictures, sound and memory on a computer | One game each: start, sound, own save, old position |

**One build for all of it.** Network play, frames and effects, the performance display, the game switcher, the
in-game menu, Keep this song, the choice of core and the languages all change the same RetroArch or the same launch
program, so they go into one build and one round on C. All 26 RetroArch patches apply together and the whole program
compiles and links on a computer (2026-12-24). After 19 is out, from one commit of `main`:

1. `fetch-cores` and `fetch-providers`: the N64 core and 18 new ones come from their projects' own pages.
2. `apps`: RetroArch once, with the launch programs. Its own checks run here.
3. `cores` with the 17 that changed: `fbneo mame2003_plus mgba genesis_plus_gx snes9x nestopia gambatte gearsystem
   beetle_pce_fast stella vice_x64 puae2021 flycast2021`, and for the [faster disc reader](CORTEX_A53.md) also
   `pcsx_rearmed yabasanshiro picodrive neocd`. Then `mupen64plus_next`, then the 18 new ones, `easyrpg` and `scummvm` last:
   scummvm is long (9,700 files). All 36 compiled with the recipe on a cloud computer on 2026-12-24. The other cores stay as they are.
   `flycast2021` and `mupen64plus_next` are also kept with their symbols, for [the optimizer](../tools/a53/README.md).
4. `providers`: PPSSPP, the kiosk and DraStic's parts. `port-libs` after it, for the SDL that ports use.
5. `kernel` for the module of [clips](CLIPS.md), and `bird-clip-trial` with the SDK. Neither has met the SDK yet: if one
   stops the build, it comes out and the rest goes on.
6. `clients`, `saves`, then `system-multilib`, which also builds the launch programs and the in-game menu, and its
   test. The start's file order is taken again from this SYSTEM.
   If the [guide pages](../apps/guide/README.md) stop it, `BIRD_GUIDE_PAGES=0` leaves them out.

On C, all from memory first, in this order: what can lose a save (a normal close, two stops during a save, old saves
both ways), then speed and sound of the games above, then each new feature's own list in
[HANDHELD_CHECKS](HANDHELD_CHECKS.md). A feature that costs a game start, a frame or the way back to the menu
anything while it is off comes out again. Then the switches that are still off are decided one by one.

### Resume here

Written 2026-12-24. A belongs to the start, B to the optimizer, C runs these trials in one long row by itself.
[PaperPlane's numbers](PAPERPLANE_GAMES.md) are the bar in the same games and scenes. For every game where birdOS is
behind in speed, late pictures or press to picture, look for the cause in this order:

1. Settings: resolution, frame skip, threads, queue, core options. Same settings first,
   or the comparison says nothing about the core.
2. Core version and patches, then compiler flags and link options.
3. The path around it: driver, clocks, display, sound.

Take the cause, not the file: check the license, keep accuracy and saves, and prove the change on our own unit. Where
birdOS leads, leave the core alone.

**Repeat a measurement:** [gaming-trial](../tools/a53/gaming-trial/README.md) builds each part, puts it in front of the
installed one in memory, loads the same scene and takes it all back.

| Work | State | Next |
| --- | --- | --- |
| Everything of [Before build 20](#before-build-20) | On `main` | Its rows on C |
| [Crackling in every game](AUDIO_SESSION.md#the-crackle-in-every-game) | Fixed for 20: 10 stops in 15 minutes on A became none | V-Rally 3 on C, dani's ears |
| [N64 in ParaLLEl](../tools/a53/gaming-trial/PARALLEL.md) | F-Zero X 97% instead of 53% on A. Conker and Majora's Mask draw with Glide64, Kirby 64, Mario Tennis, Harvest Moon 64 and a few more with GLideN64, the rest with gln64. **Donkey Kong 64** loses letters and parts of the floor. Build 20 gets the head of `claude/n64-build-20` once [every N64 game was seen beside 19 on C](../tools/a53/gaming-trial/PARALLEL.md#build-20s-core-on-c). Only Battle for Naboo is known to be slower than in 19. [every S2DEX background](../tools/a53/gaming-trial/PARALLEL.md#nintendos-program-for-flat-pictures), black before, is repaired, and so are [the commands of the games' own graphics programs](../tools/a53/gaming-trial/PARALLEL.md#what-the-games-own-graphics-programs-do-differently) and [what the drawing chip does with a pixel](../tools/a53/gaming-trial/PARALLEL.md#against-the-drawing-chip-itself), palettes that were mixed up and loads that ran past the memory included | 36 games on C, old against new |
| [Short picture queue for GBA and PlayStation](FRAME_LATENCY.md#heavier-games-with-the-fixed-short-queue) | About 16 ms sooner in three games on C | Again with the kernel's own flip times, with a queue that shrinks |
| [PSP, 2.0.2](#wipeout-on-psp) | 15 games and two races passed, on C also seven games' positions and an own save both ways with 19's | Longer play, own saves of a second game |
| [Dreamcast pictures and sound](#soulcaliburs-sound) | In build 18 (A and B), not in the 17 on C | A disc change. The breaks after loading a position |
| [Clicks at a pause and a game's end](AUDIO_SESSION.md#clicks-at-a-games-edges) | Written for RetroArch and, since they play through the sound server, for PSP, DS and ports. Off, after 20 | A build with both, dani's ears |
| Mario Kart DS | 40 to 55 pictures a second in a race on A, the CPU mostly idle | [DSperate](DSPERATE.md) beside DraStic |
| [Full memory](IDLE_MEMORY.md#the-trial) | Not started | With dani beside the unit |

**Option names, checked on B's cores.** `retroarch-core-options.cfg` ships 12
Dreamcast lines as `flycast_…`, but the core reads only `flycast2021_…`, so none
reach it. Only the wait would change anything; the rest equal the core's
defaults or name nothing. Other Dreamcast values made no clear difference (39.6
to 41.0 a second). N64 names are all valid. PlayStation, MAME 2003-Plus and
Amiga carry some dead names, which turn nothing off that was found to matter.

## Core options on a card

RetroArch wrote every option of a core into the card's file at the end of each game, also those nobody had touched, and
the file wins over the core. So a better default in a later build never reached a card that had played the console once.
[bird-options.patch](../tools/system/bird-options.patch) writes only what somebody chose: a value that isn't the core's
own, one changed in this game, or one the file names already. On main for the build after 20, in no build yet;
[check](../tools/cloud/check-core-options.py) on a computer. Upstream writes them all as well.

What stays: files that builds up to 20 wrote are full lists, and nobody can tell a choice from an old default in them.
No such card is with anyone but us. Until the patch is in a build, a trial that changes a default must look for
`/storage/.config/retroarch/config/<core>/<core>.opt` first. One left over on C cost Harvest Moon 64 five percent of its speed.

## mGBA version

2026-12-22. **Integrated development build** pin changed from c758314 to
0756cfb (libretro/mgba, 8 Dec 2026). Host only: nothing ran on a unit.

| Version | What it is |
| --- | --- |
| affc86e (Jul 2025) | The July 2025 rebase. muOS 2508.4 rolled back to it on the RG34XX SP. |
| c758314 (Oct 2025) | The previous pin. One commit on affc86e: GBA sound is resampled inside the core with mGBA's sinc to the rate RetroArch reports (48 kHz in managed sessions). |
| 0756cfb (Dec 2026) | Current. Sound leaves the core at a fixed 65536 Hz through exact power-of-two steps (517e518c), and RetroArch resamples once. ROCKNIX moved to e31759b, four commits earlier. |

**Speed.** x86 host, all three built with birdOS's two save patches, a
generated test ROM ([mgba-test-rom.py](../tools/system/mgba-test-rom.py)),
3600 frames, median of three, RetroArch at 48 kHz. Core time per frame, ms:

| Game's sound rate (SOUNDBIAS) | affc86e | c758314 | 0756cfb |
| --- | --- | --- | --- |
| 32768 Hz | 0.89 | 0.77 | **0.46** |
| 65536 Hz | 0.46 | 0.78 | 0.47 |
| 131072 Hz | 0.91 | 0.80 | **0.48** |
| 262144 Hz | 0.94 | 0.83 | **0.51** |

Under callgrind, c758314 spends 29% of its instructions in
`mAudioResamplerProcess` (16 double-precision taps per output sample, each a
function call into the ring buffer); emulation itself is the same in both.
RetroArch's own sinc resampler (quality 2, as birdOS sets it) costs about
0.14 ms more per second of sound at 65536 Hz input, which is small against
0.3 ms per frame. This also explains muOS's report: c758314 resamples the
many games that use 65536 Hz, which affc86e passed straight through.
Host instruction and time counts are not device latency.

**Sound.** 0756cfb's output correlates 0.984 (32768 Hz) and 0.997
(131072 Hz) with affc86e's sinc output at the same rate, arrives 14 and 5
samples earlier, and no frame came without sound. Its 2:1 and 4:1 steps
average samples, a weak filter; c758314's sinc never narrows for those
rates, so neither version filters them properly.

**Other changes since c758314.** The prefetch stall fix (26b1d85a), which
slowed games such as Advance Wars in emulated time (libretro/mgba #307),
DMA latching and address fixes, FIFO DMA source width (31223bd5), and BIOS
and ROM files opened through RetroArch's VFS. Saves still go through
RetroArch's memory, unchanged.

**Recipe.** Upstream deleted Makefile.libretro. [cores.sh](../tools/system/cores.sh)
builds the CMake libretro target with the old goadvance flags on the A53
plus `-ffast-math`, since the target appends `-O3`. The goadvance
`USE_RENDER_THREAD` was never read by the source, so nothing is lost. The
settle patch only moves to `src/core/serialize.c`, and
[check-mgba.c](../tools/system/check-mgba.c) gives the battery code a board,
which now owns the clock. Both save checks pass on the host for all three
versions.

**Rerun.** `python3 -B tools/system/mgba-test-rom.py DIR`, then build
[mgba-bench.c](../tools/system/mgba-bench.c) with RetroArch's
`libretro-common/include`, `audio/resampler/drivers/sinc_resampler.c` and
`memmap/memalign.c`, and run `mgba-bench CORE.so DIR/test0.gba 3600 48000`.
It builds and runs on the unit too.

**Needs a unit.** On B, old and new core with the same game each: frame
time and late frames, press to picture, and sound in a 32768 Hz and a
65536 Hz game (crackle, underruns, A/V drift); one save, quit and resume;
BIOS load if a BIOS is present. Keep the new pin unless it loses on any of
these.

### Starting while the file comes in

2026-12-23, host only, on `main` for build 20, **on no unit**. A GBA game waited until RetroArch had read all of
its file (16 MB: 0.7 s from the card, [23.8 MB a second](SD_CARD.md)), unzipped it and summed it, and mGBA had
copied it and summed it again. Now two patches and one header let it start at once:

- [bird-arrive.h](../tools/system/bird-arrive.h) in RetroArch gives the core an address and fills it on a
  thread, from a plain file or a zip. A part that isn't there yet can't be touched: whoever reads it waits for
  exactly that part. The kernel is built without `userfaultfd`, so a signal handler does the waiting. A damaged zip or
  an unreadable card ends RetroArch before the game can save anything.
- It is used only for a core that says it keeps the data in place, and with no patch file beside the game.
  [mgba-arrive.patch](../tools/system/mgba-arrive.patch) says so, and takes the sum from the zip or makes it on
  a thread. Games with a clock or rumble also lose a second copy of the cartridge.

[check-arrive.py](../tools/cloud/check-arrive.py), x86 host, files arriving at the card's speed. The machine after 1
and 90 pictures is the same byte for byte with the old and the new core in every row:

| 16 MB cartridge of our own | First picture before | Now, plain file | Now, zip |
| --- | --- | --- | --- |
| reads its first megabyte | 763 ms | 8 | 7 |
| reads far parts at once | 758 | 68 | 73 |
| Pokémon Ruby's header and sum, with clock | 765 | 729 | 7 |
| The same header, another sum (a hack) | 765 | 715 | 7 |

Without a zip, those Pokémon headers wait for the sum that tells a hack from the game. So does a file
whose size is no power of two (mGBA copies it), and one pirate cartridge starts again when its sum shows
what it is. The patched RetroArch itself, built for x86, shows one picture and closes after 60 ms
instead of 752. Owed on A: cold and warm starts, memory, a Pokémon game's clock and battery, resume.

### What a RetroArch start leaves out

2026-12-23, host only, on `main` for build 20, **on no unit**. On A at 1416 MHz a Game Boy game shows its first picture
241 ms after the press when everything is in memory. About half of that was work no game asked for.
[bird-lean.patch](../tools/system/bird-lean.patch) takes it out for every RetroArch system:

| Before, at every start | Now |
| --- | --- |
| All 35 core descriptions read and parsed, twice | One. The rest when a menu page asks about another core |
| The core opened, asked its name, closed, opened again | Opened once |
| Five searches for pads, keys and mice by libudev, about 1,500 opened files | `bird-dev`'s records, about 30 ([bird-udev.h](../tools/system/bird-udev.h)) |
| Keyboard layouts compiled, 31 files, on the panel | Only with a keyboard that has letters or digits |
| 256 letters drawn for each of four fonts, and the 2 MB font file read four times | Letters when a text needs them, the file mapped once |
| 14 icons read, unpacked and uploaded, 3.6 MB | When the first message, indicator or volume bar is about to show |
| A second connection to PipeWire for a microphone | When a core opens a microphone |

A full start on the x86 host, against a headless screen: 387 opened files before, 304 now (this host has no input
devices, so the search isn't in there), and 45 million instructions in FreeType became 7. The menu, a message, a saved
state, pause, fast-forward and the volume bar look the same to the pixel in both builds.
[check-input.py](../tools/system/check-input.py) played 340 scripts with pads, a keyboard and a mouse that come and
go, and both builds read the same in every frame. A pad's place as player one follows libudev's order
([test](../kernel/rocknix/tests/test-bird-udev.py)).

**Needs a unit:** the time, ten warm starts each; a USB keyboard typing in the menu's search, plugged in before and
after the start; two pads; the message after saving a position.

**Left in, with a reason:** Mesa's own search for the display device (ten walks through `/sys/dev/char`, about 30 ms of the
trace, in libdrm), 27 shared libraries (about 24 ms), PipeWire's ten client modules.

### Arcade games: names, files and graphics

2026-12-23, host only, on `main` for build 20, **on no unit**. From loading FBNeo to its first picture, before and now,
on a cloud machine (its processors are several times faster than the handheld's; made-up games with the real sizes):

| Game | Before | Now | Memory |
| --- | --- | --- | --- |
| Pac-Man | 24 ms | 10 | 71 to 37 MB |
| Street Fighter II | 50 | 18 | 81 to 46 |
| Metal Slug | 127 | 47 | 100 to 70 |
| Street Fighter Alpha 3 | 262 | 90 | 120 to 94 |
| Garou: Mark of the Wolves | 600 | about 225 | 164 to 156 |

[fbneo-start.patch](../tools/system/fbneo-start.patch) and [fbneo-names.py](../tools/system/fbneo-names.py):

- **Names.** Every start copied the names of all 24,858 games into memory, 35 MB. The project stopped that later. We
  take its fix.
- **Finding the game.** It was compared with every name, which reads 5 MB of the core from the card. Now a list of
  numbers, 100 KB, answers that.
- **Files.** The driver asks for one file after the other and waited for each to be unpacked. Three threads now unpack
  them ahead of it, 32 MB at most.
- **Graphics.** CPS2's unscrambling and Neo Geo's sprites run on four cores.

[check-fbneo-start.py](../tools/cloud/check-fbneo-start.py) starts the old and the new core with made-up games that
have the right names, sizes and checksums, and compares every large block of memory, the pictures and the sound.
400 random sets of up to 40 MB, 150 of them split from their parent, and eighteen chosen ones: none differs.
Owed on A: cold and warm starts, memory, and a real game with a saved high score.

## PCSX-ReARMed version

2026-12-22. **Proposal: move the pin** from 228c14e (Aug 2025) to e18c574
(libretro/pcsx_rearmed, 14 Dec 2026, 304 commits later) after check B13. The pin
is unchanged. Everything here ran in qemu-user on generated or freely licensed
programs, never on a unit and never with a commercial game.

**A mistake in today's build.** The AArch64 core draws everything on the
emulation thread. Our recipe sets the "threaded rendering" option to `sync`, but
the H700 platform block never defines `THREAD_RENDERING`, so the option is not
compiled in. The newer core has a new graphics thread that any plugin can use,
and turns it on by itself with two or more cores.

**Work per frame.** Millions of AArch64 instructions, recompiler thread off so
that runs repeat, 300 frames, our own checksums left out. The emulation thread is
what a frame waits for, plus whatever drawing is still unfinished at the end.

| Program | All threads, pin | Newer | Emulation thread, pin | Newer |
| --- | --- | --- | --- | --- |
| Generated scene: 60 lit textured cubes, sprites, 24 voices, reverb | 5.02 | 4.30 | 5.02 | **2.33** (-54%) |
| PSn00bSDK balls | 3.64 | 3.70 | 3.64 | **1.77** (-51%) |
| PSn00bSDK tilesasm | 1.87 | 1.92 | 1.87 | **1.11** (-40%) |
| ps1-tests spu/playback, sound only | 2.32 | 1.42 | 2.32 | **1.42** (-39%) |
| PSn00bSDK render2tex | 1.37 | 1.32 | 1.37 | **0.97** (-29%) |
| n00bdemo, 640 x 480 | 2.85 | 2.83 | 2.85 | **2.10** (-26%) |
| PSn00bSDK billboard | 1.18 | 1.15 | 1.18 | **0.95** (-19%) |
| PSn00bSDK fpscam | 1.31 | 1.34 | 1.31 | **1.14** (-13%) |
| ps1-tests mdec/movie | 1.39 | 1.34 | 1.39 | 1.34 (-4%) |

In the generated scene sound costs 44% less and drawing 9% less. Total work is
between 39% lower and 3% higher here (7% higher while reading a disc, where the
newer core read 12% more in the same time), so battery should hardly change, but a
second core wakes each frame. None of this is time: cache misses and waits are not
counted. The stripped core grows from 1719 to 1727 kB and its zeroed memory
shrinks by 1.4 MB.

**Correctness.**

- **3D maths:** ps1-tests' recorded console results, changed only to go on after
  a failure. The pin passes 561 of 1150, the newer core 1138 with its recompiler
  and 1150 with its interpreter. Many of these use operand bits few games use.
- **Drawing:** the converted arm64 assembly gave the same pixels as the C version
  in 200 random runs of 300 batches each, 120 of them at enhanced resolution. In
  40 ps1-tests programs the two cores end with the same video memory, apart from
  the mask bit of see-through untextured shapes (now cleared, as documented for the
  console) and a few pixels in two tests of undefined overlaps and texture reads.
  Two console checks that the pin failed now pass, and none got worse.
- **Pictures:** once started, the generated scene is identical, picture for
  picture, on both, also through a real boot with the free OpenBIOS (1200 of
  1200). The graphics thread changed no picture and added no frame of delay.
- **Repeatability:** with default options five runs of the pin gave three different
  picture sequences, because recompiling on another thread changes its timing.
  In three of the five the scene stayed silent: its sound upload was lost. Nine
  runs of the newer core gave one picture sequence, always with sound. A few
  samples can still differ between runs.
- **Sound:** envelopes were rewritten to the current console documentation, so
  output is not sample-equal. Loudness per 50 ms mostly stays within 5%.
- **Disc:** reads from CUE and CHD gave the same bytes, and a disc's audio track
  plays the same.

**Saves.** States are the same size, and each core takes the other's. In six
programs, and during a disc read, 199 of 199 pictures after the resume (198 in
balls, on either core) match an uninterrupted run, in both directions. Sound returns
at once, with 0.8 to 1.05 times the usual loudness in the first 50 ms. So `state-formats.tsv` can keep number 1. The first
memory card is still the 128 KB that RetroArch holds, byte for byte.

**What the recipe must change with the pin.** In [cores.sh](../tools/system/cores.sh),
the defaults in `frontend/libretro_core_options.h`:

1. `pcsx_rearmed_memcard2` defaults to `shared` now. Left alone, every game gets a
   second card, `pcsx-card2.mcd`, in the save folder, outside the managed saves.
   Set `none`, which is what the pin does.
2. `pcsx_rearmed_gpu_thread_rendering` has the values `auto`, `disabled` and
   `enabled`. The `sync` edit finds nothing and stops the build. Set `enabled`:
   four cores are a fact here, not something to count at each launch.
   `pcsx_rearmed_drc_thread` gets `enabled` for the same reason.
3. `pcsx_rearmed_display_info` shows notices such as the BIOS name in the game.
   Set `disabled`.
4. The core now looks through the whole BIOS folder at every start and opens each
   512 KB or 4 MB file there. Measure that on the card. If it shows, patch it to
   try `scph1001.bin` first.
5. Renew the source record (miniz replaces zlib, libchdr and lightrec moved), the
   state digest, and the wording in the gaming inventory. The platform patch
   applies unchanged.

With the four new defaults in 1 to 3 the core builds, draws and plays the generated
scene as before and leaves the save folder empty.

**Rerun.** Build [ps-bench.c](../tools/system/ps-bench.c) with libretro-common's
`libretro.h`, and the [scene](../tools/system/ps-test-scene.c) and
[disc](../tools/system/ps-test-disc.c) programs with PSn00bSDK.
`ps-bench -n 600 -H hashes CORE.so scene.exe` prints one line of checksums per
frame, `-s 400:FILE` and `-l FILE` save and load a state, and
[ps-count.py](../tools/system/ps-count.py) gives the table above. ps-bench also
runs on a unit. PSn00bSDK builds with Debian's `gcc-mipsel-linux-gnu`
(`-DPSN00BSDK_TARGET=mipsel-linux-gnu`) once `-Wl,--build-id=none` is added and
`elf2x` skips segments below 0x80010000.

**Needs a unit.** B13 in [HANDHELD_CHECKS](HANDHELD_CHECKS.md). Take the newer pin
unless it loses on frame time, sound or a resume. If it wins, repeat the
[short queue test](#retroarch-frame-queue-on-b): PCSX kept the long queue only
because it fell to 58.7 fps, and it now has less to do before the flip.

## Saturn games at speed

2026-12-24. **On main, off, in no build:** `saturn_nuub=1` in
[cores.sh](../tools/system/cores.sh) adds three patches from nuubOS and one of ours to
the core. The largest cost of the game's own thread was copying: 14 to 36% of its time. The core
keeps the parts of a picture in one large image, wrote it straight into the GPU's memory,
and the driver read it back from there, which is slow memory without a cache.

| Patch | What changes |
| --- | --- |
| [atlas](../tools/system/saturn-nuub-atlas.patch) | The image stays in ordinary memory. Four textures take turns, so an upload doesn't wait for the GPU |
| [dirty bitmap](../tools/system/saturn-nuub-dirty-bitmap.patch) | A write to memory finds changed code by a bit, not a search |
| [idle](../tools/system/saturn-nuub-scsp-idle.patch) | The sound thread sleeps 50 microseconds at a time when it has caught up, and no longer keeps a whole core busy |
| [waiting loop](../tools/system/saturn-wait-loop.patch) (ours) | A loop that only waits for the other processor is skipped also when it reads a byte at an offset. Two entries of the core's table were swapped |

Measured on B from memory, build 19's RetroArch, the games playing their own openings,
the same emulated frames. Medians of three starts for Virtua Fighter 2 (its last 3,000
of 9,000 frames, the heavy part) and two for the others. Full speed is 60:

| Game | Speed before | Speed after | Game's thread, ms a frame | Sound thread, ms a frame |
| --- | ---: | ---: | --- | --- |
| Virtua Fighter 2 | 19.9 | 30.9 | 34.0 to 23.5 | 30.4 to 10.2 |
| Sega Rally | 24.1 | 35.1 | 41.8 to 29.4 | 40.2 to 7.6 |
| NiGHTS | 47.5 | 56.4 | 19.3 to 15.9 | 16.5 to 5.4 |

This table is without the waiting loop. In Sega Rally the second processor spends 56%
of all SH-2 cycles waiting for the first in one small loop. With the loop skipped,
measured on B, two starts each over 7,000 frames, means: Sega Rally 37.5 to 41.3 and
20.7 to 24.7 pictures drawn a second, its game thread 29.3 to 24.6 ms a picture.
Virtua Fighter 2 (50) and NiGHTS (57) stay the same. Dot's shorter code for the sound
chip's effects (branch `dot/saturn-dsp-review`, bdf19e77) was in the same runs and added
nothing (Rally 41.2), so it is not taken.

One patch at a time in Virtua Fighter 2: atlas 29.5, dirty bitmap 20.5, idle 19.9.
Our own [sound in batches](#saturns-sound-chip-in-batches) alone changed nothing (20.0),
and together with the three it was no faster (30.9) or slower (NiGHTS 53.8): it stays
off. Memory use is the same.

**Checked.** The core with all four passes its own check: eight generated programs, 0
of 960 frames differ between its sound threads, 0 after a resume, and older states load
(`check-saturn.py source`, on the host, nothing drawn). Against the core without them
only one patch at a time was compared, with
[equal states and frames](SATURN_UPSTREAM_REVIEW.md#independent-target-object-results-verified-arm64-qemu-user-only).
The pictures in the three games show no visible damage, also with the waiting loop.
Saved positions and save files go both ways between today's core and the one with
nuubOS's three patches: 24 of 24 starts on B, and all 12 save files come back unchanged.
What is owed before it is switched on: [the list below](#before-the-saturn-changes-go-on).

**Next step, on main, off, measured on B:** `saturn_sh2=1` beside `saturn_nuub=1`. Build 19's RetroArch,
the first 7,000 pictures of each game's own opening, two rounds by turns, both within 2%:

| Game | Game's thread, ms a picture | Speed (full is 60) | Memory of the player, MB |
| --- | --- | --- | --- |
| Virtua Fighter 2 | 19.9 to 16.1 | its heavy end 31 to 38, the middle draws 60 instead of 27 pictures | 254 to 172 |
| Sega Rally | 24.5 to 20.9 | its heavy part 29 to 38, now 34 to 45 | 293 to 196 |
| NiGHTS | 15.9 to 13.5 | 52 to 59, now 60 nearly everywhere | 261 to 143 |

Translated code is now 2% of the thread in Sega Rally and 16 to 19% in the other two. The largest parts left are
the graphics driver (15 to 29%, [MESA_UPLOAD](MESA_UPLOAD.md)), copies (6 to 13%) and the sprites and tiles below.

What it does: it puts
[our own SH-2 translator](../tools/system/saturn-sh2.patch) into the core. After the three
patches about half of the game's thread is translated code of the console's two processors.
The core's translator copies a fixed piece of code for each instruction: registers come
from memory and go back, each memory access is a call, each block returns to C++ to find
the next one. Ours keeps all sixteen registers in processor registers, also from block to
block, reads and writes the work RAM directly, and jumps on by itself. What a block costs
the game, where a time slice ends and what a saved position holds stay the same to the bit.

[check-saturn-translator.py](../tools/cloud/check-saturn-translator.py) runs both side by
side in the emulator: random programs on both processors, all instructions covered, and the
whole console with its test program and a saved position. 240 runs with
109,000 translated blocks and four consoles: the same everywhere, emulated, no measure of speed.
Two faults of the core turned up. Its table for code in the cache was written past its end
when a game used an address above the cache's 32 KB: fixed in the patch. `mac.w` without
saturation loses the upper half of the sum: kept as it is, so that both give the same
results, and to be corrected in both at once.

**Tiles and sprites, on main, off:** `saturn_draw=1` adds
[shorter code](../tools/system/saturn-draw.patch) for turning the console's tiles and sprites
into a picture's parts. In the recordings from B that is 18% of the game's thread in NiGHTS,
8% in Virtua Fighter 2 and, with backgrounds that scroll line by line, 11% in Sega Rally. The core asks the same questions for every
pixel; within one tile only the pixel's number changes, so ours asks once and turns eight or
sixteen numbers into colors at a time. What hangs on the single pixel stays with the core.
[check-saturn-drawing.py](../tools/cloud/check-saturn-drawing.py) compares both, byte by byte:
60,000 random tiles, bitmaps, sprites and scrolling maps, 0 different, and all three planted faults found
(emulated, no measure of speed). Saved positions don't hold any of it.

Measured on B on 2026-12-25 together with [the shorter upload in the graphics driver](MESA_UPLOAD.md), two rounds
of the same scenes, `saturn_nuub` and `saturn_sh2` in both. Time of the game's own thread for one picture:

| Game | Old driver, old drawing | New driver, new drawing |
| --- | --- | --- |
| Sega Rally | 20.8 ms (47.3 pictures a second) | 14.8 ms (57.2) |
| Virtua Fighter 2 | 13.6 ms | 12.2 ms |
| NiGHTS | 13.0 ms | 11.4 ms |

### Before the Saturn changes go on

`saturn_nuub`, `saturn_sh2` and `saturn_draw` go on together or not at all. "Old" is the core of build 20.

| # | What has to pass | Games | Time on B | State |
| --- | --- | --- | --- | --- |
| 1 | Played exactly the same way, the console's memory is the same every 60 pictures and a whole position every 600, over 9,000 pictures: old translator against new | NiGHTS, Virtua Fighter 2, Sega Rally, Burning Rangers, Panzer Dragoon Saga (first disc) and up to six more | 10 to 15 min a game | queued |
| 2 | In the same runs, each tile, bitmap and sprite drawn by our code and by the core's: 0 different | the same | with 1 | queued |
| 3 | Positions at 1,800 and 5,400 pictures, made by either core, go on in both for 900 pictures with the same memory | the same | with 1 | queued |
| 4 | The same between build 20's core and the new one with all patches, so also across the waiting loop | NiGHTS, Virtua Fighter 2, Sega Rally | 30 min | queued |
| 5 | Out of the game and in again through birdOS, three times each way between the two cores; the picture goes on where it was | the same three | 35 min | queued |
| 6 | The save file in the console's memory is the same to the byte after each run of 1, and opens in the other core | all | with 1 | queued |
| 7 | 60,000 pictures (17 min) in one go: no standstill, memory use does not grow | NiGHTS | 20 min | queued |
| 8 | Pictures of old and new side by side, looked at one by one | all | none | after 1 |
| 9 | Speed no lower than the old core in any game of 1, with the driver of the build it goes into | all | 5 min a game | after 1 |
| 10 | Somebody listens: music and effects in three games, two minutes each, and after going on from a position | three | 15 min | needs dani |

1 to 7 take about three hours and run by themselves. A single difference in 1, 3 or 6 is a fault to find first, not a
matter of taste. The console's sound chip runs [in batches](#saturns-sound-chip-in-batches) for 1 to 4, because only
then does a game repeat itself exactly. The old core plays its first game twice to show that it does. 5, 7 and 9 use
the ordinary sound path. In the emulator, with a program of our own: two runs of the old core, one of the new and one of
build 20's give the same memory and the same position to the byte, and a position of each goes on in the others the same way.

## Saturn's sound chip in batches

2026-12-22. **In the core, off by default.** [saturn-sound.patch](../tools/system/saturn-sound.patch)
adds the core option `yabasanshiro_sound_thread`: `follow` is today's path, `batch`
the new one. It takes effect when a game starts. Everything here ran on the host with
generated programs. No unit and no commercial game has run it.

**Today.** The main thread runs both SH-2s and the drawing. The sound chip and its
68000 run in a thread of their own, which spins until the main thread has moved on
([why that costs a core](SCHEDULING.md#work-that-spins)). When the SH-2s read a sound
register they get whatever the thread has reached by then, so two runs of one game
never match exactly.

**In batches.** The thread sleeps until 32 samples are due (about 16 wakeups a frame)
or the frame ends. Whatever depends on the chip's state first brings it up to the
current time:

| Who touches the chip | What happens |
| --- | --- |
| An SH-2 or its DMA reads or writes a sound register or sound RAM | The chip runs up to now, in the game's thread or by waiting for the thread that is on it |
| Sound off, sound on, reset, a save or a load | Same |
| The 68000, the chip's timers and its interrupts to the 68000 | Nothing: they live inside the batch and keep their exact sample |
| The end of a frame | The thread finishes the frame's samples and hands them over, as today |
| The game turned on the chip's interrupt to the SH-2s | The thread follows without a pause, as today, for as long as it is on. The interrupt can't be foreseen, so a batch would deliver it late |

The thread also no longer binds itself to CPU 3: waking up there would put it on top
of whatever took that core meanwhile.

**The same sound.** The control is today's code with the SH-2s held until the chip has
caught up, because today's free run doesn't repeat. Samples, sound RAM, registers,
timers and interrupts were compared after every frame.

| Case | Frames | Different |
| --- | --- | --- |
| Eight kinds of generated program, three seeds each | 7200 | 0 |
| 50 Hz, and a reset in mid-game | 500 | 0 |
| The AArch64 core in qemu-user, a shorter run of the same | all | 0 |
| `follow` against the unpatched core | 180 | 0 |
| Save states | Byte for byte the same on both paths, and each continues the other's | 0 |

The thread sanitizer reports no race in batches and 87 in five frames of today's thread.

**Work per frame on the host**, with a game slowed to about 5.5 ms a frame:

| Program | Thread today | In batches | Sleeps a frame, today and in batches |
| --- | --- | --- | --- |
| Quiet, the chip plays by itself | 5.6 to 6.4 ms | 1.5 ms | 1 and 15.6 |
| Streams sound from the SH-2s | same | 0.4 to 0.5 ms | 1 and 12.3 |
| Everything at once | same | 0.5 to 0.6 ms | 1 and 16.4 |
| The interrupt to the SH-2s is on | 5.2 to 5.3 ms | 5.2 to 5.3 ms | It never sleeps, no gain |

The game's own thread took no longer in any of them. A game starts about 0.2 s sooner
and a save state is about 35 ms shorter, because fixed sleeps are gone.

**Rerun.** `python3 tools/system/check-saturn.py source DIR` with the patched source
(21 s). The recipe runs the same check on the objects it just built, so on the Mac's
AArch64 builder it also covers that processor's memory order, which qemu doesn't.

Its save states used to differ from the game that made them. That is fixed in the
[next section](#saturn-save-states).

**Needs a unit.** B18 in [HANDHELD_CHECKS](HANDHELD_CHECKS.md).

## Saturn save states

2026-12-22. **Fixed in the core, on for everyone.** [saturn-state.patch](../tools/system/saturn-state.patch).
A resume point on the unpatched core opened, but in a new session the game never went
on as it had been: every frame after it differed. The state left out:

- all registers of the 68000 that plays the music, and how far into the frame the
  sound chip was;
- the CD music already read, up to two seconds;
- the disc drive's timing, its half-read sector and its link to a transfer under way.
  A game saved during a transfer would follow an empty pointer in a new session
  (from the source, not seen in a game);
- interrupts waiting for the SH-2s. The recompiler counted them as zero;
- the SH-2s' watchdog timers and leftover cycles, the interlace field, and smaller
  clocks.

They go in one new chunk at the end. **Older states still load**, and go on as they
did before: what they never held can't come back. The unpatched core loads new states
too, so the state number stays 1. A state grows from 4.85 to 5.22 MB before packing,
nearly all of it the CD music. Music already played is written as zeros.

The recompiler also charged a game for reading ahead when it compiled a block. After a
load every block is compiled anew, so the game lost cycles. Compiling is now free.

**Host.** Eight generated programs, each saved and opened in a new session and in the
middle of a running one: 0 of 480 frames differ in sound, sound chip, memory, registers
and clocks. The AArch64 core with its recompiler gives the same in qemu-user. Also equal:
50 Hz, and states crossing between `follow` and `batch`. The check runs after every
build of the core.

**Not covered.** What the GPU has drawn, so the first picture after a resume can be off
as before. The check doesn't draw. No unit and no commercial game has run it: B18.

## Order of work

1. Baselines on B: [first pass done](#first-baselines-on-b). Add ports and
   heavier scenes.
2. Thermal limit in the device tree. A 30-minute Crazy Taxi run on B at
   1416 MHz (USB power, room temperature not measured) peaked at 57.4 °C,
   still rising about half a degree every five minutes. The clock never
   dropped. The CPU cooling maps are installed since build 12.
   At 60 °C [they slow nothing](#hardware-facts-that-shape-policy). The 70 °C
   map can go to 480 MHz and would cost frames, but is 12 °C above any game
   measured. Next: log the clock through a hot, heavy game.
3. RetroArch frame latency defaults: [six cores have the short queue](#retroarch-frame-queue-on-b).
   Next [late reading](FRAME_LATENCY.md#late-reading), built and off (check B6).
4. One sound path: [installed](AUDIO_SESSION.md). Its smaller buffers wait for a
   measurement on C.
5. Kiosk presentation, then SDL2, for standalone emulators and ports. Committing
   just before the refresh [gained nothing clear in games](FRAME_LATENCY.md#the-kiosk-that-waits-only-while-it-helps-a-build-13)
   and is off.
6. Profile table in the launch owner with CPU and GPU limits: the three
   [modes are in source](#modes-in-the-launch-owner), balanced unchanged.
   Manage > Hardware > Battery > POWER chooses one. Next their B checks.
7. Refresh modes, if the panel supports them.
8. Frame skipping and resolution for PSP and DS.
9. Compiler work on cores that still miss frames.
10. Live adjustment, only if the static profiles fall short.

Each step ships as the default once it passes on a device.
