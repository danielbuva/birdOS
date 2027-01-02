# From A on a game to its first picture

What happens between pressing A on a game and seeing its first picture, how long each part takes, and what could be
faster.

## Starting over the menu's picture

Each launch gets a fresh process. The build prepares the stock GL
programs on the builder, overlaps independent setup with loading and
avoids clearing the N64 core's empty tables twice. None of this adds
work at power-on or while browsing. A process kept
ready at the menu would either repeat most of its work or have to give
the next game its threads, devices and settings. Instead, Linux can keep
showing the page the menu left on the display.

### RetroArch

[The build](../tools/system/apps.sh) applies
[the frontend patch](../tools/system/bird-game-launch.patch).
The ordinary session still selects the emulator, files, controller
layout and settings. The changes are in the work after that choice.

- On the built-in panel alone, compare the active mode with the mode
  the game chose, including the clock and blanking intervals. Check the
  position, dimensions and format of the current buffer. If they agree,
  the first page flip can put the game on the screen. The display driver
  skips its separate black picture and initial mode change. It never
  gives the menu's buffer to GBM. A refused flip uses the ordinary
  blocking commit with the game's own buffer. A TV, another mode or a
  missing answer from the driver keeps the usual startup.
- For the system copies of Gambatte, Snes9x and PCSX ReARMed with
  glcore and KMS, make a GBM device while the core loads. ParaLLEl N64
  can start this when it requests OpenGL ES, after choosing its renderer.
  Only the normal video driver can take the device and set up the screen.
- Prepare the local PipeWire client while video starts. The server
  must still have had its chance to restore volume before the client
  connects. Choosing a route and making the stream stay in the sound
  driver. If either worker fails, the regular driver does its own setup.
  Join both workers and close anything unused, including on failed starts.
- A game can draw only black for many refreshes. After the first draw,
  the stock shader can leave the cleared buffer alone for another all-zero
  RGB565 picture. The upload, overlays, flip, sound and emulation still
  run. The check ends at the first nonzero pixel or ineligible frame.
  A hardware renderer and custom shaders keep their own drawing.

The save claim and both warmup frames before applying a saved position
stay in place. A game can show its title before it restores. A first
visible picture alone cannot establish the time to resume.

The executable keeps the GNU lookup table for dynamic symbols. The
system loader already uses it. Leaving out the duplicate System V
table makes room for the extra code without changing the list of
symbols exported to the media module. Check the read-ahead after
linking. A small shift of a section across a block boundary can add
a whole block to the work after the menu appears.

For each staged root, compare the RetroArch line from
`echo /usr/bin/retroarch | python3 -B tools/system/start-blocks.py "$ROOT"`.
It should ask for the same blocks. Also check the line in
`usr/lib/bird/first-game` in the finished system.

### Built-in OpenGL programs

The shaders for text, blending and the game picture used to pass
through a C++ translator on every launch. The [generator](../tools/system/game-programs.py)
runs the translator from this copy of RetroArch on the build computer.
It saves the GLSL source, vertex attributes and texture bindings for
OpenGL ES 3.1 and 3.2 in the executable.

The [GL driver patch](../tools/system/bird-gl-programs.patch) compares
the target version, uniform layout, both lengths and every byte of
both SPIR-V programs. Any other combination goes through the original
translator, as does a pair the driver refuses to compile or link.
The graphics driver still builds the actual program on the handheld.
Reflection, user shaders and graphics settings stay available.

The [builder check](../tools/system/check-game-programs.cpp)
compares the calls to GL for all eight combinations. It changes each
input word in turn and simulates failed shader compilation, program
creation and linking. The startup list leaves the GLSL translator code
for later. The stripped executable must fit the original read-ahead
budget of 45 blocks. Check cold launches with a custom shader as well
as the default one. A custom shader may now have to read those pages.

### ParaLLEl N64

`n64_first` in [cores.sh](../tools/system/cores.sh) applies
[the core patch](../tools/system/parallel-first.patch). The first
power-on of the core's static machine can use the zero values already
in its two address translation tables and its block pointers. It still
marks every code page invalid. Another machine, a reset and subsequent
initializations clear the tables as usual. No translator or saved state
format changes.

A separate switch, `n64_map`, applies [the page preparation](../tools/system/parallel-map.patch).
On a first start with the Ari64 recompiler, Linux must supply writable
pages for an 8 MiB address map. Ask for the whole pages inside it while
the emulated machine powers on and clears its own RAM. Join the worker
before executing the boot code. No map entry is read or written by the
worker. The original loops still initialize every entry, even if the
request failed halfway. A reset, either interpreter and the other
recompiler take the old path. Compare first pictures, time in play and
peak memory. The same pages are written a little earlier and a thread
needs a stack until power-on finishes.

### Checks

Run `./run-host-tests.sh game-launch game-programs first-picture` for the mode checks,
buffer ownership, failed preparations, black pixels, dirty resets and
measurement tests. [Counting a game start](../tools/a53/first-picture/)
covers the four consoles, the two cache conditions, a completed flip
on a real display and an injected failure. The guest draws in software,
so avoiding a black draw can save many more instructions there than on
a handheld with a GPU.

## Checked against the recordings (2026-12-24)

- **Game Boy holds.** In the first `f-pre` start and all five of `f-gb-warmcold` the save claim comes 133 to 137 ms
  after the plain buffer and the picture 13 to 17 ms after the claim. The two other warm `f-pre` starts gave 136 and 14, 159 and 8.
- **SNES: right, 346, 615 and 1227 ms are a blank buffer that RetroArch shows,** not a picture. The game's own first frame
  is the next buffer: **499 ms warm, 781 with the files read ahead, 1627 with nothing in memory.** That frame is black
  too, and the game stays black for at least a second. The recorder stopped looking after 60 frames, so its first
  visible picture is unknown. [The recorder](../tools/a53/gaming-trial/) now counts only frames that show something.
- **N64 had the same mistake.** 265, 619 and 1254 ms are the blank buffer. The game's own first frame, black too, comes at
  **448 ms warm, 819 with the files read ahead, about 1670 with nothing in memory** (one or two starts each), its first visible picture 2.1 s
  after a warm press. What reading ahead saves stays about the same: 0.85 s for both systems.
- **The order to try things is another one.** Most of the 137 ms is work that `f3d9840` and `c93d18f` on the gaming
  branch already remove (device search, keyboard layouts, fonts, core lists), and none of it has run on A. So:
  1. Measure those two on A first. What is left decides whether anything below is worth building.
  2. Then row 2 and row 4. Both are small, and mGBA's loader on that branch (`73cca61`) already hands
     a core its cartridge without a second copy, which row 4 can reuse.
  3. Row 1 deserves its trial, after build 19. It saves more than time at the start: no GPU work, and
     a Game Boy picture moves 0.14 MB through memory in place of 2.9. It is also the largest change here, because it needs a kernel patch, so
     it can't be laid over an installed build for a few minutes like the others.
  4. Row 3 goes away for every game that row 1 covers. Row 5 has the smallest gain and the most ways to go wrong. Leave it.

## The first game after power-on

Study, 2026-12-24. **M** measured, **C** counted in build 19's files, **E** estimated. Nothing here was run for this study on a unit.

### From power-on, for a person who presses as the menu appears

A, a restart with loader next-b, ms from the chip's counter. The power key's hold (128 ms) comes before.

| | Build 19 (E) | Build 20 (E) | Everything written (E) |
| --- | ---: | ---: | ---: |
| Usable menu, the press is kept | 500 | 500 | 500 |
| The game starts, its files still being read | 990 | 990 | 700 |
| First Game Boy picture | about 1750 | about 1600 | about 1200 to 1300 |

Build 19 on A, started from memory, medians of eight (M): usable menu 100 ms of Linux's clock, applications ready 420,
but a game chosen early waits until 595, when the menu's shell has adopted the menu. "Everything written" starts the
game beside that shell. The last row rests on 779 ms from a press as the read begins (M, A, build 15, [first game's read](SD_CARD.md#needs-c)).
Build 20's [lean start](EMULATORS.md#what-a-retroarch-start-leaves-out) and code order have no time from a unit.
"Everything written" adds the start-up cuts for applications ready ([audit](BOOT_AUDIT.md)), the game started beside the shell, and the read ahead below.
Someone who presses a second or more after applications are ready gets the picture about 0.3 s after the press.

### A first game pressed at the start, piece by piece (A, build 20, 2026-12-25)

Request at 0.32 s of Linux's clock, first Game Boy picture at 1.94 (M, n=8, `tools/bench/game-start.c`; raw files on
`dani/project-thread-1yozu7`, commit f6a4faf3, `game-start/A/`).

| Piece | ms |
| --- | ---: |
| Request to RetroArch: hand-over, `bird-scope`, waiting for the sound server | about 790 |
| RetroArch to the first picture | 840 |

Inside RetroArch its main thread ran 185 ms and was in uninterruptible sleep, mostly the card, in about 280 of the
samples taken every 2 to 2.5 ms: **roughly three quarters of it is waiting.** 13.5 MB left the card in that window.
**Caveat:** in all 24 starts RetroArch and `bird-scope` were plain uncompressed copies laid over build 20's from the data
partition (16.8 MB), not read from the packed SYSTEM. Part of the waiting may be the overlay's own; starts as installed
are owed.
One traced start (order and shares, E):

| Inside RetroArch | ms |
| --- | ---: |
| Loading 26 libraries and relocating (26 reads of file headers alone block 92) | 220 |
| Settings, folder and core checks | 263 |
| Core, game, per-game settings | 78 |
| Screen: GL driver, shaders, fonts | 260 |
| Sound connection and first frame | 79 |

The largest piece is the card, on both sides of RetroArch's start: that also explains why moving the sound wait
(B47) and starting early gain little. Tried next: the same packed pages of SYSTEM read in one
pass from the game's request (`tools/bench/page-replay.c`). **Closed, it is slower** (A, installed 20, `Test.gb` with resume, eight starts each
way in turn, first game picture from Linux's start, medians, M, 2026-12-25): with a list of 21.7 MB 1.862 against
1.774 s; with 16 MB in 50 stretches, only what came in after the game was asked for, 1.821 against 1.779 s, and by
pairs 0.03 s later. RetroArch waits 0.27 s longer behind the reading (0.86 s for the 16 MB) and wins only 0.23 s
of it back. So fewer bytes can help here, reading the same ones ahead does not. It stays a lab tool.

### The everyday case beside it (A)

A game opened after the start, when `bird-ready unpack` has read what every game shares. These are **older builds**
(Game Boy: 15, with a stand-in; SNES and N64: 17), medians of about four presses, so the columns compare in shape only.
From the A press to the game's first own picture, ms (M).

| State | Game Boy | SNES, 6 MB | N64, 8 MB |
| --- | ---: | ---: | ---: |
| Pressed at the start, nothing read (build 20, table above) | about 1620 | | |
| A minute later, or after another system's game: emulator read ahead | 288 | 848 | 914 |
| The same, and it is the game played last: its file read too | | 559 | 476 |
| The same game again | 242 | 499 | 448 |

| Second start, by piece | Game Boy | SNES | N64 |
| --- | ---: | ---: | ---: |
| Menu hands over to a new process | 11 | about 11 | about 11 |
| Process, settings, core, game, screen (to the first blank buffer) | 81 | about 340 | about 254 |
| Input search, shaders, fonts, sound, save claim, first frame | 150 | 148 | 183 |

**Here the card is not the largest piece for a light game.** A second start reads nothing, and the emulator read ahead
leaves a Game Boy game 46 ms from it. What is largest is RetroArch setting itself up (the last row; build 20's
[lean start](EMULATORS.md#what-a-retroarch-start-leaves-out) cuts at it and has no time yet). For a larger game not
played last, the card returns: reading the game costs SNES about 290 ms and N64 about 440. "After another game" has no
run of its own; it should match the row "a minute later" or be a little under it (E). C's split run times both again on
build 20. When the one-pass read has a number, late sound and the early first game are tried
again on top of it, because the busy card may be what hid their gain.

### What the unpacking holds (C)

Build 19's list for a Game Boy game, as `bird-ready unpack` reads it: 46.1 MB, 15.8 MB packed. About 5 MB of that is
libraries the system has already loaded (sorted by name, so approximate). Only a game needs **33.0 MB, 10.6 MB
packed**, about 0.45 s of the card.

| How those 33 MB are stored | On the card | Card time | Unpacking |
| --- | ---: | ---: | --- |
| zstd 19, as now | 10.6 MB | 0.45 s | about 0.2 s of one core |
| lz4 high | 14.2 MB | 0.60 s | a third or so of that |
| not packed | 33.0 MB | 1.39 s | none |

A faster format loses: what it saves in unpacking it pays on the card. One packed run cuts 23 separate reads to
11, a few milliseconds. Which single pages a game touches is not known: A's cold starts left about 60% of
RetroArch's and Mesa's 128 KiB blocks in memory, and a block is the least that is read.

What could win is **overlap**. `unpack` takes 0.9 to 1.0 s for about 0.75 s of card time, because one block is read,
then unpacked, then the next. A second reader that brings the packed bytes in ahead would save up to about 0.2 s (E).

### The second start, about 185 ms to sound and 242 to picture (M)

The [timeline](#timeline-on-a) has it: hand-over 11, new process and settings 27, core, game and screen 54, then
input search, shaders, fonts and the sound client about 90, and 50 more to the picture. Build 20 removes the
searches, font work, core lists and second sound connection. Mesa's device search (about 30) and 27 libraries (24) stay.

### The speaker's 270 ms

**Gone since build 18:** [2 to 45 ms on A](AUDIO_SESSION.md#start-up). The text below used the older figure.

It starts about when applications are ready. A first launch with RetroArch today lasts longer, so it is not on the
line. With the files already in memory (0.25 s to sound) it is about even, and a faster player would wait for it.
Waking it from the early archive is [row 7](APPS_READY_PATH.md) there.

### The least a light system needs (E, design only)

A small program that loads the core, shows its pictures on one [display plane](PLANE_DISPLAY.md) and writes to the
codec itself, as [PLAYING_GAMES](PLAYING_GAMES.md) describes. No Mesa, PipeWire, fonts or RetroArch.

| From the press, everything in memory | ms |
| --- | ---: |
| Hand-over and a new small process | 10 to 15 |
| Core, cartridge and save | 5 to 15 |
| First frame of the game, and the plane's buffer | 10 |
| Wait for the screen | 8 average, 17 at most |
| Sound, codec already awake | beside the above |
| **First picture** | **40 to 60** |

Right after power-on it needs about 1 MB from the card (the program, Gambatte and the C++ library), about 50 ms, and
only storage, the screen and the codec, not applications ready. That puts a Game Boy picture at **about 0.85 to 0.9 s
from the counter**, the only route here under one second. It would lose RetroArch's menus and messages, filters,
rewind, netplay, achievements and remaps until each is built again.

**Written on 2026-12-24, off, tried on no unit:** [bird-play](../apps/player/README.md). It needs 1.0 MB packed for a Game Boy
game (C) and keeps saves, states, the in-game menu and sleep. Whatever it lacks starts RetroArch by itself.

RetroArch taking over behind it is possible through a save state in memory, but it means two programs that own one
save and a visible change of picture and sound. Not advised: one of them should own the whole session.

## Ranked by time the player might save

**Try the display plane first.** On unit A, Game Boy took **242 ms** warm.
The recorder saw a plain buffer at **92 ms**, then a picture **nine
refreshes** later. Five separate repeats also spent 150 ms each between
those buffers. In the 242 ms run the save claim puts 137 of the 150 ms
before the first loop. The call trace places the cartridge read before
either buffer.

Settle fixed choices in the build and user choices when settings change.
Leave the cursor alone. Once the files are warm, the next gains depend
on what the new process has to initialize and when it can present.

Study, RG34XX-SP, 2026-12-23. These are **estimates for experiments**, in
order of likely time saved on an eligible launch. No new trials here.
Measure against the gaming branch with its existing cuts in place. Each row
can miss a refresh deadline and gain nothing on an individual press. Keep
only a repeatable gain of at least 3 ms with no regression elsewhere.

| Rank | Smallest experiment | Expected ms off the wait | Extra RAM at the menu |
|---:|---|---:|---|
| 1 | For a plain software game, try the existing [RetroArch plane driver and kernel patch](PLANE_DISPLAY.md) with whole pictures. Leave the launcher's page covering the first plane commit. | **20–35** on GB | **0** retained buffers or processes. Kernel code and data delta unmeasured |
| 2 | In the newly launched process, start the playback client's PipeWire connection and registry sync beside video setup. Join at stream setup. | **6–12** with GL, less if the plane finishes first | **0**. Temporary worker only during launch |
| 3 | For games still using GL, leave an already matching panel mode and page in place through setup. Make the first game flip the takeover. | **8** on average if the initial wait is removed | **0**. Reuse the existing page |
| 4 | For a large plain SNES cartridge, let RetroArch fill Snes9x's final cartridge buffer once. | **5–9** for the 6 MiB example, no GB credit | **0**. One fewer temporary game-sized allocation in play |
| 5 | Resolve the ordinary settings layers when written. Apply a typed base record once, then the live overrides. | **3–6** on a hit | **0** pinned. Budget one 4 KiB reclaimable page per touched record, no per-title RAM table |

**Do not add the rows.** The plane and GL experiments replace the same wait.
A faster display leaves less time to hide 2. Row 4 is specific to a large game. The ranking
is a test order, particularly close in rows 2–4. The [floor](#what-would-still-have-to-run)
is calculated separately.

1. **Avoid opening the GPU for a picture already in RAM.** The GB model
   below puts about 29 ms in DRM, GBM and Mesa before the initial screen
   set, 9 in that set and 10 around cached GL programs. Allow 13–28 ms
   back for real KMS setup, image allocation, any uncovered first refresh
   and work that survives the switch. The [plane opens](../tools/system/bird-plane.h)
   with a nonblocking covered commit. Measure how much remains at
   `bird_plane_wait`. Keep input, save and sound ownership unchanged.
   Check first-line flashes, scaling, smooth filtering, SNES size changes,
   messages, screenshots and exact themed return after a crash. Reject
   unsupported kernels, modes, effects, rotation, overlays and TV output
   before changing the screen. Keep GL for those cases. Test mGBA separately
   since this driver changes its thread arrangement.
2. **Overlap only the client work.** The [playback path](../tools/system/bird-pipewire.patch)
   creates a context, connects and synchronizes before making the stream.
   The model allows about 18 ms for the whole first client interval, about
   7 through connect alone. Try moving the connection and sync after final
   driver selection but before video. Leave stream parameters, activation,
   volume and the first samples with the current owner. Count thread creation,
   loader lock contention with Mesa and any join. Cancel and join on error.
   Recheck route changes, daemon death, exit during load and the next app's
   volume. No silent prewake and no change to the system-wide client config.
3. **Avoid waiting for a plain frame on GL.** Two traced GB starts blocked
   6.9 and 9.3 ms in `SETCRTC`. One random phase at 60 Hz averages 8.3 ms.
   Keep the existing path for changed timing, geometry, format, connector or
   lost ownership. Check the first GBM buffer's lifetime, that the old page
   looks appropriate after the launcher exits, and that a failed flip,
   hotplug, exit or another app restores the right page. Never reuse an old
   DRM object ID across an update or session. A true mode change still costs
   what it costs.
4. **Remove a copy that remains after the SNES changes.** The warm trace has
   a 15.7 ms read into a fresh allocation and a 9.2 ms gap between a later
   mapping and the first MSU probe. The branch still has
   `CMemory::LoadROMMem` copy the source. Test a destination supplied by the
   core for one uncompressed, unpatched, headerless, single cartridge. The
   estimate assumes half to all of that gap is avoidable. Time the copy
   alone before committing to a new interface. The read stays.
   Require the same complete input, identification, padding, byte order,
   patch decisions and reset behavior before exposing the cartridge. Exclude
   loaders that need an untouched source for a retry. Fail closed on short
   reads, before any save. No writable mapping of a user's file. Tie the
   interface to the provider revision and leave other cores alone.
5. **Keep the authority with the settings writer.** The two frontend
   configuration windows include roughly 15 ms of work beyond loading the
   executable and opening the core, including unrelated startup. Test saving
   a quarter to two fifths. Start with generated defaults and common
   platform values. Keep first-match and empty-value rules, shortcuts, remaps,
   directory and game overrides and the final provider-owned paths. Never bake
   in save destinations or a decision to resume. Version by build, schema and
   provider. Recheck source bytes for external edits, including same-size
   replacements. On ambiguity, changed options, theme assets, includes or
   incomplete publication use the authoritative readers. No writes on the
   menu response path and no settings cache shared with unrelated apps.

For all five, retain one cancellable launch, one owner and the existing
failure path. No game, RetroArch instance, GPU context or new service waits
behind the menu. No extra boot work, launcher checks, redraws, polling or
menu input hooks. Rebuild fixed data with the image. Invalidate derived
data on updates including rollback. Preserve settings, saves and themes.

## Timeline on A

**M** measured on A without syscall tracing. **C** counted in a recording,
binary or source. **E** estimated, including the allocation of time within
a measured interval. **U** unknown. All times below are milliseconds from
injected A unless a duration is explicitly given. The measured run is a
fresh start with warm files and no automatic position.

| M, same GB run | At | Elapsed since previous row | What this establishes |
|---|---:|---:|---|
| Inject A at the selected title | 0 | | Clock sampled immediately before injection |
| RetroArch executable opened | 11 | 11 | Menu handoff and owner admission have happened |
| Gambatte first opened | 38 | 27 | Initial program loading and frontend setup have reached the core |
| First non-menu buffer, plain | 92 | 54 | Content setup and the initial KMS takeover have happened |
| Playback PCM opened | 182 | 90 | The sound device has an opener |
| PCM observed RUNNING | 190 | 8 | Device active, first audible sample U |
| New `unsaved-…` directory | 229 | 39 | Save claim at the entrance to the main loop |
| First sampled non-uniform buffer | **242** | **13** | Candidate first game picture at scanout, light U |

The intervals total 242. PCM events are landmarks on the **same clock**,
not two barriers. In particular, 52 ms from running PCM to picture is
neither sound latency nor time spent drawing frame one. The claim separates
39 ms of remaining setup from about 13 ms for the first iteration,
submission and refresh in this run. The [claim](../tools/system/bird-close.h) protects
future writes.

### What runs inside those intervals

The last column gives the earliest useful point for the part that can move.
**Fixed** means independent of game, settings and unit for this image.
**Live** includes session ownership, removable media and attached devices.
Times in this table are **durations inside** the preceding table.

| Interval | Work and what it waits for | Depends on → earliest settlement |
|---|---|---|
| 0–11, M total, split U | [Launcher](../launcher/bird-launcher.c) `select_current → start_launch → launch_catalog_entry` resolves and tests the live ROM, writes the request and return state, records selection and exits with action 10. [Supervisor](../kernel/rocknix/stock-root/supervisor.sh) takes the result, boosts and invokes `bird-scope run`. | Game, settings, theme, live card → catalog at install, row and path candidate at cursor rest. Confirm file and preserve the exact page only on selection. Before storage, keep one replaceable, cancellable intent. |
| Same 11, C order | [Owner](../tools/system/bird-run.h) `run_game → session → play` checks request, tuple, provider, save profile, lease, profile or application contract, config and known profile, direct KMS, sound service, power policy, save adoption and safe directories. Forked child blocks until scope and session record exist and cancellation is checked. Then `execve` starts `retroarch --bird-session`. | Fixed tuples and profile → compile. Core ID → image. Game and settings → install or edit. Profile and service readiness → after menu appears. Identity, directory safety, admission and gate → live. Unrecognized cases can take the script path. No kiosk here. |
| 11–38, E 12 | Fresh address space, ELF interpreter, map libraries, resolve symbols, relocate and protect pages before frontend entry. C 26 library opens plus loader cache, 64 mappings and 28 protection calls up to `system.cfg`. Relocation time alone U. | Fixed dependencies and tables → compile/link and image. Actual addresses, private pages, constructors and permissions → new process. Warm page cache does not supply them. |
| 11–38, E 11 + 4 | [Session](../tools/system/bird-session.h) checks provider arguments, reads system settings, sets governor and supplies core and config arguments. Base config and probes, then core descriptions. C owner checked five keys, frontend opens the base twice across core open. | Fixed defaults → compile. User, system and game layers → settings change. Installed core metadata → image or pack install. Select after live validation. |
| 38–92, E 10 | Load core, resolve entry points, reload configuration and apply options. C two opens of the same core in build 15. A name probe precedes the lasting load. | Game and provider → install, options → edit. Core memory, callbacks and initialization → after admission. |
| 38–92, E 5 together | Read cartridge, apply any archive and patch rules, load content, obtain geometry and rates, inspect battery and state paths. C one 262,144-byte read, optional GB BIOS absent, no automatic state. Separate SRAM and RTC costs U. | Game, BIOS, settings, live save owner → identify at install, refresh on edits. At rest only immutable bytes could be available. Final bytes, battery, clock and state choice must be current. |
| 38–92, E 29 + 9 | Open KMS `card1`, choose connector and mode, initialize GBM, load `sun4i-drm_dri.so`, open Panfrost render node, create EGL resources and initial buffer, set CRTC. C 158 open attempts under `/sys/dev/char` before the set. GPU power-up and driver relocation split U. | Fixed GPU/display pairing → compile. Panel variant → unit setup at install. Game rate, scale, HDMI and live master → decide after options and AV info. On GL, test supplying the fixed pairing to Mesa if enumeration still matters. It is inside the 29. |
| 92–229, E 39 | Input initialization after video setup, keyboard tables and device enumeration, then open input devices. C 31 XKB opens and 1,546 opens across the following device search window. | Fixed built-in controls → compile. Remaps → settings change. Existing device records → after menu appears and on hotplug. Open current pads, reconcile held buttons and poll live before play. |
| 92–229, E 10 | GL programs after input. C cache index opened during Mesa setup, then 12 successful opens of 10 cache entries. Actual compiler time and misses U. | Fixed stock shader sources → image. User preset, filter and theme → settings change. Driver version and GPU must match. Link and bind against the live context. Keep real cache misses separate. |
| 92–229, E 17 + 37 | One font before audio, three afterward, plus widget work. C four reads of 2,207,744 bytes each. These serve messages and RetroArch menus. | Fixed assets → image. Fonts, theme and enabled widgets → install or edit. Render what a visible message needs, including a first-frame warning. |
| 92–229, E 23 | Native [PipeWire client](AUDIO_SESSION.md), modules, registry, playback and microphone setup. C seven PipeWire module and three SPA library opens, two successful server connects. Requires service, output settings and negotiated stream. | Fixed module policy → image. Rate/latency preferences → edit. Server → after menu appears. Session route, volume, live connection and graph → launch. |
| 92–229, E 11 | Second metadata pass, histories, remaining setup and save claim. C two passes of 35 descriptions across startup. Claim required before loop. | Provider list → image. History → when changed, with live updates respected. Writable claim → this invocation only. |
| 229–242, M total, split U | Poll, `retro_run`, video callback, texture upload, GPU draw, swap and KMS page flip. GPU fence and eligible vblank gate scanout. Two-image path waits for the flip event. | Game, options, inputs, battery and current machine → only now. Format policy → compile. A real frame cannot be prepared on hover. |
| From 242, U light | First affected scanline and LCD response. E about 15 ms active scan top to bottom, about 7.5 ms to center from active scan start at 60 Hz. | Unit and live refresh phase → panel timing at setup, actual light only on scanout. Do not append a second whole refresh to the sampled buffer. |

### How much of that is evidence?

**Recorded on A, build 15, 1416 MHz launch
policy, built-in panel, warm repeat, disposable save and log trees.**
Read-only sources under `kernel/work/gaming-baseline/night/run/`, each
directory's `firsts.jsonl` and matching `sums`. The local `firsts.py`
recorder uses `Panel` from `starts.py` and injects key 305 on the built-in
pad. It timestamps file notifications on receipt,
polls PCM at about 4 ms intervals and samples the current DRM framebuffer
after vblank. It removes automatic states in the shadow tree before each
run. Even warm repeats can have major faults.

* `f-pre`, warm rows 1, 17, 26, **242** median (236–250, n=3).
  Row 1 is the timeline above, with one major fault by the later process
  sample. Cold rows 2, 10, 18 give **1087** (1086–1157). The 845 ms
  difference belongs to the separate read-ahead study.
* `f-gb-warmcold`, untraced warm 1–5, **241** (231–244, n=5), zero
  major faults at the sample. Executable at 11, core at 37–38, plain
  buffer at 81–94, claim at 214–227. Plain to claim **133–134**,
  claim to picture **16–17**. In `f-pre` plain to picture was 150, 150,
  **167**. Keep that extra refresh. A separate pilot `f-gb-try` took
  262, including 150 after the plain buffer.
* The syscall recorder [on the gaming branch](https://github.com/danielbuva/birdOS/blob/8cb32a0250581e6be59b9e1cb7d6585dcde15e37/tools/a53/gaming-trial/steps.c)
  stops threads twice per call. `steps-gambatte-warm-10.txt` in the repeat
  set took **762** to picture. Its zero is the first exec, **11.27** after
  injection per `zero − mono`. On that clock, `SETCRTC` at 224.95,
  claim at 726.33, first `PAGE_FLIP` at 734.70, then 15.87 in `ppoll`
  and a DRM event read. That puts the read at 762 from injection. The
  pilot trace took 758. These establish ordering. Neither supplies the
  time of the untraced flip request.

**E, how to reproduce the rough split.** Use the RetroArch main thread
116874 in warm-10. Within each pair of anchors spread the excess traced
time uniformly per recorded main-thread call. For a portion taking t with
n calls inside a traced interval T with N calls and untraced duration W,
use `t − (T − W) × n / N`. The estimates depend on this unverified assumption.

| Approximate boundaries in trace time | T | N | W in the 242 run | Interior boundaries for checking the arithmetic |
|---|---:|---:|---:|---|
| Exec to first core open | 77.86 | 692 | 27 | System config 43.54, core directory 68.36 |
| Core open to return from initial screen set, using next call | 141.24 | 1,267 | 54 | Game 109.47, DRM directory 119.99, set 224.95 |
| After set to claim | 491.92 | 6,218 | 137 | XKB 237.44, sysfs bus 261.30, shaders 575.84, font 591.47, SPA 609.73, second font 652.01, core directory 691.73, device/history tail 714.92 |

For example, DRM directory to initial set is 104.96 traced with 1,100
calls. The model leaves 29 ms. The first 255 calls from SPA to the next
client's account lookup span 32.24 traced, leaving about 18 ms. The
nearly identical pilot trace gives about 31 and 17 with the same budgets.
Both share the same bias. Costs differ by call, other threads run,
notifications lag and the screen set can wait for a different refresh.
Just 10 microseconds error per stop pair shifts the DRM estimate by 11 ms
and the input allocation by 51 ms. **Trust the outer spans first.**
Do not infer an input, shader or sound win from the split alone.

**C, linked files in build 15.** Read the saved SYSTEM in memory, checked
its digest against the handoff and RetroArch against A's recorded hash.
Count dynamic relocation entries by type and distinct 4 KiB target pages
per ELF, then sum. The startup set uses the successful library opens before
`system.cfg`. The other open is `ld.so.cache`. Interpreter, later modules
and cores are outside that subtotal. Entries describe a single load. Actual writes, faults and
time spent relocating remain unknown.

| Binary or set | All entries | AArch64 relative | Target pages |
|---|---:|---:|---:|
| RetroArch alone | 11,689 | 10,770 | 45 |
| RetroArch including the 26 startup libraries | 31,657 | 26,876 | 159 |
| Mesa DRI driver | 20,690 | 20,310 | 117 |
| GB · Gambatte | 2,399 | 2,280 | 21 |
| SNES · Snes9x | 7,363 | 7,221 | 69 |
| GBA · mGBA | 16,946 | 16,872 | 276 |
| NES · Nestopia | 6,068 | 5,913 | 33 |
| Mega Drive · Genesis Plus GX | 134,233 | 134,101 | 296 |

Keep eager binding and RELRO. Reordering and packing can save reads
without eliminating the private fixups. The build 12 numbers on C
for `--version` and handoff to running PCM, and the
older isolated sampler,
have different endpoints. They cannot fill this timeline.

### What changes with the system

Source comparison at `main` **2f09f59** and
[claude/project-thread-cjmaol at 8cb32a0](https://github.com/danielbuva/birdOS/tree/8cb32a0250581e6be59b9e1cb7d6585dcde15e37).
Neither is the build that produced the table. Main adds play-limit and
journal work in the supervisor, second-card and [save ownership](../tools/system/bird-owner.h)
checks, shortcuts and optional achievement handling. Their added wait is U.
The plane driver is an experiment. The [separate player](PLAYING_GAMES.md)
is a proposal.

**Already covered on the gaming branch, no new credit here.**
`f3d9840` (bird-lean) narrows core descriptions, removes the extra core
load, uses device records, gates keyboard layouts, defers glyphs, icons and
microphone work. `c93d18f` lays out startup code and packs relocations.
`f9ea5e4` addresses heavy core relocations including mGBA and Genesis.
`b7e1a38` and `d70969a` cover unpacking and last-game reads. Main already
defers animated menu shaders and device lists and skips the irrelevant
Mesa workaround directory. None of the host results is an A timing for
the combined changes.

| System | What travels with the game, what the recordings support |
|---|---|
| GB | Plain 256 KiB title. Use the timeline as the shared path control. A BIOS, different palette, battery or resume can change both timing and what first counts as a picture. |
| SNES | `f-snes`, 6 MiB, warm 1–5. First **plain** buffer 351 median (340–642). The first run had 13 major faults at the late sample. Rows 2–5 have 303–313 from core open to plain buffer against GB's 44–57 on the five repeats. The next buffer is still plain at 490–501 on rows 2–5. All five have `picture: null`. **346 is a buffer time**, as are the quoted cold 1227 and prepared 615 in this series. In warm-12 the long 218 ms gap before video is consistent with the sums targeted by `b414dfe`. That patch also removes clears. No subtraction of 218 from a new build. |
| GBA | U on A here. `73cca61` allows eligible files to arrive on a worker with mGBA borrowing data. Only a fault that actually stalls a consumer counts. Test raw, zip, patched, RTC and a cartridge that forces copying. The threaded three-image path adds a queue boundary. |
| NES | U on A here. `ebe640c` selects entries in the cartridge correction database. Preserve a custom database, header corrections and mapper selection. Test a corrected cartridge and an ordinary one. |
| Mega Drive | U on A here. `8ca0029` already accelerates the required sums, byte order and table work. Check region, save type and first audio on reset and restore. The large relocation count predates the branch. |

GB, SNES, NES and Mega Drive normally use [two images and no video thread](GAMING_STACK.md#retroarch-frame-queue-on-b).
Keep overrides. In-play button measurements on B cannot stand in for any
of these launches.

### A saved position, packed and unpacked by three threads

A game that was left opens at its position, and a big one takes long to unpack. On B with build 33 a Dreamcast
position kept one processor core busy with zlib for about 300 ms, while the main thread waited for it for about 200.

The file already holds blocks of 128 KB that don't need each other. [bird-unpack.patch](../tools/system/bird-unpack.patch)
lets three threads share a read of 1 MB or more: each takes the next block from the file in turn and unpacks
it straight into its place, so the card is also read while other blocks are being unpacked. The fourth core stays with
the emulator, which starts at the same time. The file and what is written stay as they are, so older builds read them too.
Anything that isn't an ordinary whole file, such as a damaged, cut or oddly packed one, is read again the old way,
which alone decides whether to refuse it.

This is for every position RetroArch opens, at a start and in a game. Small ones stay with one thread.
In the [apps recipe](../tools/system/apps.sh) each worker has its own
[libdeflate](https://github.com/ebiggers/libdeflate) decoder. It checks the zlib header and checksum,
the bytes consumed and the exact size of the result. A short read, a failed check or a failed allocation
leaves the ordinary zlib reader in charge. The library is linked into the program. It has no service to start.

Host: 27 MB, 8 MB packed, 25.2 ms before and 9.1 after (middle of 21). [check-unpack.py](../tools/system/check-unpack.py)
reads whole, damaged and unusual files in four step sizes with and without the threads. It compares the
bytes and the refusals. Give it the patched RetroArch tree and `--libdeflate DIR` with the host's
`libdeflate.a` and `libdeflate.h` in that directory to check the new reader. Without that argument it
checks the threaded zlib reader.

On C, positions of real games in memory, unpacked by a test program with the same code (ms, middle of 33): Dreamcast, 28 MB, 290 with one
thread, 150 with two, 105 with three, 83 with four. Saturn, 9 MB: 79, 42, 30 and 24. With nothing in memory the Dreamcast one takes 331 and 185,
because then the card sets the pace. With libdeflate the three threads took 63 and 19 in that test.

**Writing.** Large positions use the same independent zlib streams as
the reader. The thread that writes to the card owns the order. Two
helpers at nice 10 can pack chunks in advance. If a chunk is late, the
writer can pack it too and discard the duplicate. It never blocks on a
helper to get the next chunk. Each encoder is private to its thread.

The build uses libdeflate at level 1 for complete chunks on the parallel
path. The last partial chunk and small writes keep the serial writer.
If the main encoder cannot be allocated the whole operation goes through
the serial path. Missing helpers reduce parallelism. A write failure
still fails the save. Compressed bytes and sizes can differ. Old and new
readers must agree on the complete position, chunk boundaries and checksums.

[check-unpack.py](../tools/system/check-unpack.py) crosses the readers and
writers and simulates allocation failure. It sets the file limit separately
for each encoding, from zero through one byte short of the actual length
and then the exact length. The [handover tests](../tools/system/check-handover.py)
cover interruptions between publication steps.

### Which waits count

* **Already concurrent.** The parent restores volume beside the child and
  monitors it. A `volume.lock` notification at 88 does not end a wait in
  RetroArch. The service can be running while the PCM is closed. PCM
  startup continues through frontend work. Count synchronous client waits
  once, never the codec's full power-up or the lifetime of a helper.
  A recording of a running PCM says nothing about the first useful sample.
* **Already concurrent on resume.** The selected battery and clock belong
  to the loaded cartridge. [Pending state in RAM](../tools/system/bird-handover.h)
  takes precedence over the older file. Reading, decompressing and checking
  can proceed beside driver initialization and warmup. At
  [two video frames](../tools/system/bird-pair.patch) the loop stops advancing
  if the read is unfinished, still polls input, then
  [applies on the core thread](../tools/system/bird-resume.h). Only
  `max(0, ready − warmup end)` plus serial application and the next picture
  delay the restored view. Keep autosave gated, newer battery progress,
  conflicting state in a slot, and the original on failure or early exit.
  The first warmup picture and first restored picture are different endpoints.
* **Possible after admission.** For independent work of lengths A and B,
  serial time becomes `max(A, B)` plus overhead. At most `min(A, B)` goes
  away. Start the private sound client beside video, and prime a covered
  plane while input and stream setup finish. Wait only at the first actual
  consumer. Never let a worker mutate the live core or compete for its
  display. Log loader contention and first audio. Recompute the overlap
  after every cut.
* **Before admission.** Storage, profile publication, supervisor adoption
  and sound-service start can already progress [beside the menu](APPS_READY_PATH.md).
  On a queued launch count only what is still missing when each gate is
  reached. Cursor rest establishes no authority over a path, save or pad.
  A cold cache can benefit from reading bytes, already covered elsewhere.
  With warm bytes the proposed extra cursor work and its credited gain are
  both zero.

### What would still have to run

For a warm fresh GB game, **roughly 70 ms to the first game buffer**
is an optimistic engineering target with a new process, today's admission
and an already lit 60 Hz panel. **E, no measured post-branch floor.**
This budget assumes a matching mode and no prior save job.

| Remaining dependency | E |
|---|---:|
| Press, live choice, owner and scope to executable open | 10 |
| Fresh mappings, binding and entry | 12 |
| Current settings and provider checks after entry | 5 |
| One core load, options, cartridge, save decision and AV info | 10–15 |
| Client, input and remaining setup alongside plane initialization and its covered commit | 20 |
| Claim, first core output and submission | 4 |
| Average residual phase to content latch | 8 |
| **Total with that scheduling** | **69–74** |

The first two terms use A's handoff and loader model. The rest are
allowances to test. Start this parallel interval at AV readiness. In particular, allow 4 ms to submit the covered
plane, then at most one 16.7 ms refresh for it to latch. It runs beside
the 20 ms of other work. If a second buffer is ready to queue at 24 ms,
the covered frame has already latched. Count only the residual phase
to the next eligible vblank, about 8 ms for uniformly phased launches.
If the driver waits before preparing the second image, or the audio
worker is still busy, move the submission time out and round to the next
eligible refresh again.

This is a scheduling target. The strict bound is causal. With a known
mode and ready storage it is the live handoff, fresh process and selected
machine, the last required resource, one real output and the next safe
scan. There is no guaranteed full refresh of waiting for an arbitrary
press. A smaller new executable could change the loader term. No evidence
here establishes a tighter absolute limit.
For another system replace the core, geometry and queue terms. For resume
also require the first frame after successful restore. Panel response and
a game's own blank frames remain outside this numeric target.

## Gaps and the marks A still owes

The [first-game study](LINUX_BEFORE_MENU.md#from-the-menu-to-the-first-game-picture)
had sound alone. These recordings add a scanout proxy. The reader checks
the first 360 pixels every 24 rows inside the margins, calling a buffer
plain if each sampled color channel spans less than 24. It stops checking
after 61 changed non-menu samples. It can miss dark or late content and
accept an overlay. It does not establish a physical switch edge, a first
core callback, a successful restore or panel light. A null SNES picture is
a censored observation. The process counters at timeout include play.

**Next measurement, on A only.** Take an untraced control first. Use a
single monotonic clock and launch ID, bounded in-memory marks drained
after presentation, with a paired marks-off control. Carry a frame number
through every queue. Check that the marks themselves leave the distribution unchanged.

| Where | Marks in order |
|---|---|
| Input and handoff | Evdev A timestamp, launcher dequeue, queued/replaced/canceled, storage acknowledged, ROM test, request and resume record complete, launcher exit, supervisor adoption and receipt, limit check, owner entry |
| Admission | Profile wait begin/end, provider and ownership checks, save adoption and folder completion, service request/ready, fork, scope recorded, gate released, exec and error or fallback |
| Loader and settings | Exec to frontend entry, map/relocate/constructor boundaries for executable, core and DRI, faults and CPU by thread. Time config validation, parse, effective overrides, selected options and input ready separately |
| Core and data | Each core open, init, ROM open/read/decompress/patch, first required and last byte, load return, AV info, SRAM/RTC accepted, pending claim or disk, state read/verify end, warmup end, apply result, new save claim |
| Display and audio | DRM master, driver load, EGL current, initial submit and completion, program cache hit or compile/link, plane test/covered latch. In parallel mark client start/sync, stream ready, route/volume, first submitted samples, PCM running and first audible output |
| Picture | First poll, first run, first valid video callback, video worker dequeue if any, swap, GPU fence, flip request/result, DRM event sequence and timestamp, matched scanout and first changed light. Repeat for first nonblank game scene and first restored frame |

Correlate known game pixels with the submitted buffer and vblank, then
film the physical press and panel together or use a synchronized sensor
at a specified row. Keep blank, repeated, message-only and missed frames.
Measure fresh and resumed separately across all five cores, at least ten
alternating warm pairs per comparison, retaining ranges and failures.
Separate boot-first, queued and cache-miss runs. Record exact build, core,
content, state, settings, clocks, thermal conditions, route and display.
Compare build 15 evidence, the integrated control and the gaming changes
before testing each new row alone, then together.

Verify paired battery, RTC and state bytes, immediate exit, interrupted
writer and relaunch, changed card or provider, external settings edits,
updated themes, accessory changes, HDMI and a non-game app before and
after. Reject slower boot, navigation, first sound, play or exact return.
Include idle menu memory, wakeups and canceled launches. A successful
build or a faster trace alone settles none of these checks.
