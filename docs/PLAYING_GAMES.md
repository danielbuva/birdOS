# How birdOS plays games

**Proposal, 2026-12-22.** Nothing here is in a build or has run on a unit. dani approved step 0 on
2026-12-23, and its [two lab programs](#step-0-the-two-lab-programs) are written. dani asked for
the plan the same day: "we aren't just building a player we are building birdOS itself. so
the player can be completely reimagined to fit our goals and priorities because we control
the whole stack." [What needs dani](#decisions-for-dani) is at the end.

**2026-12-24:** a first [`bird-play`](../apps/player/README.md) is on `main`, off: whole pictures, both save formats shared with
RetroArch, today's menu and launch. It is steps 1 and 4 without drawing ahead of the light, which still waits for step 0.

Labels: **source** was read, **host** ran on an x86 PC, **guest** in an emulated machine,
**device** was measured on a unit, **model** and **estimate** are arithmetic. A host time
is never a handheld time.

## In short

A person presses a button and wants to see and hear it. They want to leave without
waiting, come back to the same moment, and never lose a save. For that birdOS needs four things,
and none of them has to be a program called a player:

1. **The menu never leaves.** It stays alive on its own layer of the screen. Starting,
   pausing and leaving a game shows or hides a layer.
2. **One small game program, `bird-play`,** holds the emulator, the buttons, the game's
   layer and the codec, in one thread for a game drawn by the CPU. No window system, GPU or
   sound server in between.
3. **Games are drawn just ahead of the screen.** The panel lights a picture from top to
   bottom over 15 ms. An emulator also draws from top to bottom. So it only has to stay ahead
   of the light, not finish the picture first.
4. **A save has one owner,** from the emulator's memory to the card, and power-off asks it.

RetroArch adds only about 0.1 ms of work to a frame (guest count, [cost](FRAME_LATENCY.md#what-retroarch-itself-costs-per-frame)),
so writing a leaner RetroArch would gain almost nothing. The gain is in deciding **when**
things happen and who owns the screen.

## What happens today

| Moment | What runs | Cost | Basis |
| --- | --- | --- | --- |
| Start | The menu writes a request and exits. The [launch owner](../tools/system/bird-run.h) reads the settings files, makes a scope and starts RetroArch, which maps 35 files and opens the GPU, PipeWire, fonts and the core | 0.10 s from hand-over to sound, GB, warm | device, C, [build 12](BASELINE.md) |
| of which | RetroArch's start: about 80 ms of video setup, 47 connecting to PipeWire, 31 loading fonts, in an older build | about 200 ms then | device, C, [isolated](BOOT_TO_GAME_HANDOFF.md#frontend-work-nobody-uses) |
| Press to the next picture | Six cores wait for each flip | 24 to 26 ms median | device, B, isolated |
| | Every other core: video thread, three images | 35 to 41 ms | device, B |
| | The same six with [late reading](FRAME_LATENCY.md#late-reading), off until check B6 | 15 to 25 ms | model |
| Picture | Core's memory, copy to a texture, GPU draw, flip, then 15 ms of scanout | 2.9 to 3.2 MB moved each picture | source, [table](PLANE_DISPLAY.md#what-it-saves) |
| Press to sound | Resampler, 32 ms waiting in RetroArch, one PipeWire cycle | 54 ms at 64 ms, 35 at the proposed 48 | guest |
| Leave | Exit chord, a shell helper, RetroArch closes, the owner cleans up, a new menu starts | 111 ms on GB (device, C). 539 on N64 and 334 on Dreamcast (device, B, older build) | |
| Save | The state is copied to RAM at exit and [written behind the menu](RETURN_PATH.md#saving-behind-the-menu) | N64 is on the card after 1.2 s, Dreamcast after 2.8 | device, B |
| Resume | A new process loads the state file after two pictures | inside the start | source |
| Lid | The scope is frozen in RAM, off after 15 minutes with the state saved | 23 ms to dark, 262 ms to a lit screen | device, C |
| Memory | RetroArch, Mesa and the core | 47 to 55 MB PSS on GB, 187 to 189 on N64 and Dreamcast | device, C and B |

On an ordinary launch `run-content.sh` doesn't run. The C owner reads the whole RetroArch config to see
whether five lines still have their values, and uses the script only if they don't.

## What was checked for this plan

**1. Emulators do draw from top to bottom** (host). Five pinned cores got a one-line hook
that notes the time after each line. Each played 2,000 pictures of an
[authored test game](../tools/a53/frame_roms.py), 1,861 of them counted. "Head start" is how long before the
panel's first line the core must begin so that no line is late, for a frame that costs 11 ms in all.

| Core | Work done when the first line is ready | Head start, median and p99 | Finishing the picture first |
| --- | ---: | ---: | ---: |
| Genesis Plus GX (Mega Drive) | 7% | 0.8 and 1.5 ms | 11 ms |
| Genesis Plus GX (Master System) | 12% | 1.3 and 2.7 ms | 11 ms |
| Gearsystem | 11% | 1.3 and 1.7 ms | 11 ms |
| Beetle PCE Fast | 6% | 0.6 and 2.0 ms | 11 ms |
| mGBA | 22% | 2.5 and 2.9 ms | 11 ms |

One simple game per system on a PC, not a unit. Real games have heavier moments, and those decide.

**2. The screen part** (source). The display engine reads the picture from RAM while it lights
the panel, and [scales one layer itself](PLANE_DISPLAY.md). In play this design never changes the
picture's address, so there is no flip to wait for. The kernel puts the menu's
page back by itself when the last program using the display goes away
(`drm_lastclose`, Linux 7.0), so a crashed game ends at the menu.

**3. Picture and sound can't drift apart** (source). The panel's and the codec's clocks both come
from the one 24 MHz crystal (`ccu-sun50i-h616.c`). RetroArch's rate control
corrects for two independent clocks, which this handheld doesn't have on its own speaker and
headphones. The sound PLL has a fraction with 131,072 steps, so it can be set to a core's
own rate, such as 32,040 or 32,768 Hz times the codec's divider, to better than 0.5 ppm (arithmetic). Then
nothing is resampled: that is 50,000 to 72,000 of the 130,000 to 180,000 instructions a frame that RetroArch
still spends outside the core ([counts and the rates of the cores](FRAME_LATENCY.md#does-anything-have-to-be-resampled)).
Whether the PLL can be moved without a click is **unknown**.

**4. The program is small** (host). A throwaway C program of under 100 lines played six pinned cores. It
answered eight kinds of request that cores make and turned down the rest.

| Core | Memory in all, PSS | Start to first picture on a PC |
| --- | ---: | ---: |
| Gearsystem | 4.3 MB | 2.4 ms |
| mGBA | 5.0 MB | 1.5 ms |
| Gambatte | 6.8 MB | 2.7 ms |
| Beetle PCE Fast | 8.2 MB | 4.5 ms |
| Genesis Plus GX | 15.0 MB | 7.9 ms |
| Nestopia | 16.1 MB | 23.4 ms |

It drew and played nothing, and x86 cores differ from ours in size.

**5. GPU cores can skip a pass** (source). They draw upside down into a texture, which RetroArch
draws again on the screen. Mesa 24.0.9 turns `GL_MESA_framebuffer_flip_y` on for every driver, so
a core can draw the right way up straight into the buffer that is shown.

## The design

```
buttons ──> bird-play: emulator ──> game layer ─────┐
                          │                         ├─> display engine ─> panel
                          └──────> codec            │
menu (always alive) ───────────> menu layer ────────┘
```

| Job | Who | How |
| --- | --- | --- |
| Buttons | `bird-play` | Reads the built-in pad once a frame as one word of bits, as late as possible. Hotkeys are a mask on that word. Another pad is an event, and costs nothing until it comes. The menu stops listening while a game is in front and drops what is queued when it returns |
| Emulator | `bird-play`, a libretro core as today | One process for each game. A crash, a leak or a bad game file ends there |
| Picture | The core writes into the buffer on the panel | One buffer and no flip in play. A core that can't is copied line by line. [Which of the seven can](FRAME_LATENCY.md#which-cores-can-draw-into-a-buffer-they-are-given) |
| Sound | `bird-play` writes into the codec's own ring | At the core's rate, with no server, thread or resampler. A USB, Bluetooth or HDMI output goes through PipeWire as today, and a plugged one takes over in play |
| Time | `bird-play` | One timer a frame, set from the panel's clock |
| Menu over a game | The launcher | Its page shows only the panel it needs: go on, save, load, disc, speed, screen, options, leave. `bird-play` tells it which options the core has |
| Settings | One small file, written by the settings screen | Resolved when a setting **changes**, for system, core and game. A launch reads one finished record. Fixed facts are in the build |
| Saves | `bird-play`, then today's [writer](RETURN_PATH.md#saving-behind-the-menu) | Same folders, names and bytes. `bird-play` says when a save is safe, and power-off waits for that |
| Cleanup and limits | `bird-scope`, as today | It must be able to end a game that hangs, so it can't be the same program |

### Drawing ahead of the light

**Since 2026-12-25 [AHEAD_OF_LIGHT](AHEAD_OF_LIGHT.md) has worked this out with real cores.** The table below is for
frames of 5 to 15 ms. The games of the light systems take 1.3 to 6 (counted from 316 of them), so there the gain over
late reading is 1 to 4 ms. Two things below no longer hold. A line that is not ready must not tear: the frame stays
off the screen and the picture before it is shown whole. And one buffer without a flip leaves a hole in that promise,
so a frame goes on screen with a flip.

`bird-pace.h` already predicts the slowest recent frame and reads the pad that long before the
flip. The change is what it waits for: **the first line, not the whole picture.** A few time marks
in each frame replace the one at its end. The core reads the pad, then runs flat out. It writes each line after the
panel has shown the old one and before it needs the new one. That takes one wakeup a frame, so it costs no battery.

Press to the first line of the picture, median and p99, 400,000 presses, 60 Hz, 1.5 ms spare (model):

| Slowest frame of the core | Today, two images | Late reading | Ahead of the light |
| --- | ---: | ---: | ---: |
| 5 ms | 25.0, 33.2 | 14.8, 23.0 | **11.1, 19.3** |
| 11 ms | 25.0, 33.2 | 20.8, 29.0 | **12.7, 20.9** |
| 15 ms | 25.0, 33.2 | 24.8, 33.0 | **13.9, 22.1** |

The first two columns repeat [the earlier model](FRAME_LATENCY.md#late-reading), which matched B for
today's. The last uses the worst head start of the five cores. Half a refresh of each is the wait for the pad to be
read, which no design at 60 Hz removes. Heavier cores gain most, and those are the ones that late reading can't help.

**When it goes wrong,** a line that isn't ready shows the previous picture below it for one
refresh: a tear, where today the whole picture comes a refresh late. The head start then grows, as in
`bird-pace.h`. A core with no room goes back to finished pictures and two buffers.

**Which cores.** Ready line by line: Genesis Plus GX, Gearsystem, mGBA and Beetle PCE Fast, with one hook each
(source). Gambatte, Nestopia and Snes9x put drawing off until something changes, and need a call that
makes them catch up every few lines. Gearsystem and Nestopia convert colors at the end, which has to move to each line.
PlayStation, arcade boards that draw whole pictures, and every GPU core keep whole pictures and late reading.
Untried: Beetle PCE Fast reads the pad when its frame starts, while games read it near the end of that frame.
Moving where its frame begins could save more there.

### Sound

A frame's samples go behind what is still in the ring. The ring needs only the time by which a
frame may be late, because a late picture no longer holds up the next frame. With 4 ms spare a light core is heard
about 17 ms after the press (model), against 35 at RetroArch's proposed setting and 54 as shipped (guest).
The spare time grows after a gap. The codec has its own volume steps, and the fine rest is one multiplication.

### Starting, leaving and coming back

- **Start.** No GPU, font, sound server or mode change. The menu stays until the game's first line is ready.
  Estimate: 40 to 60 ms to picture and sound for GB, against 0.10 s.
- **Leave.** `bird-play` sees the chord, stops the core at the end of the frame and hides its layer. The menu
  is there within two refreshes, 17 to 33 ms (estimate), on every system. The state is copied after that.
- **Come back.** The last game may stay in RAM, stopped, after its state is safe on the card. Choosing
  it again shows it at the next refresh. It goes as soon as another game starts, RAM is short, or something else
  changes its saves. The [recent games list](RECENT_GAMES.md) opens the others from their resume points.
- **Lid.** As today. A game drawn by the CPU has no GPU job, which is
  [one reason](DEEP_SLEEP.md#what-nuubos-measured-elsewhere) others saw deep sleep refused.

### Everything that isn't a libretro core

`bird-play`'s parts (layer, codec, timer, buttons, menu link) are a small library first. The
libretro side is its first user.

| Today | Plan |
| --- | --- |
| PPSSPP, under the kiosk | We build it from source, so it uses the library in place of SDL and the kiosk. That drops a process, [one redraw of each picture](FRAME_PATH.md) and the kiosk's 92 ms start (device, C, part of which overlaps) |
| DS | DSperate, if dani picks it, already drives the panel itself and takes the same library. DraStic is closed and stays under the kiosk |
| N64, Dreamcast, Saturn | In `bird-play`, with the GPU drawing straight into the shown buffers, two of them |
| OpenBOR | Later. It works under the kiosk |
| Ports | Unchanged, under the kiosk and PipeWire. No work for single ports |
| Films, music, books | Unchanged. Films have [their own plan](VIDEO_DECODE.md) |

So the kiosk and PipeWire stay, for the programs that need them.

### What was turned down

| Alternative | Why not |
| --- | --- |
| Keep trimming RetroArch | It leaves 0.1 ms to win. Late reading, the plane driver and the shorter sound buffer fit in it and should be tried there first. The menu that stays and the codec without a server don't fit |
| Emulators inside the menu's own program | Saves a few ms at a start and nothing in play. A bad game would take the menu down. Some cores forbid commercial use and most are GPL, which the menu (GPL-2.0-or-later) cannot be combined with if they are linked into it ([inventory](GAMING_INVENTORY.md)) |
| `bird-play` waiting in RAM before a game is chosen | Worth it only if its start turns out to cost more than a refresh. Measure first |
| Our own interface in place of libretro | It costs a few function calls a frame and brings 36 cores that others maintain. Two optional calls add what is missing: "line N is done" and "my exact sound rate" |
| Emulating in step with the light, in slices | Same delay, but 16 or more wakeups a frame. Running ahead needs one |
| Real-time priority for the game | A looping core would lock its CPU ([rule](SCHEDULING.md#rules-that-follow-from-the-chip)). Only if B shows late wakeups, and with a watchdog |
| A new save format | It would strand existing saves and close the way back |
| 120 Hz instead | It halves scanout, but the core must then outrun a light twice as fast. Light cores could have both. Try after 60 Hz works |

## What we keep taking from others

- **Cores** stay pinned in [cores.lock](../tools/system/cores.lock), unmodified but for small patches.
  A core without our two calls still runs, with whole pictures. So a new pin needs no work from us to play.
- **RetroArch and ROCKNIX** fixes are judged one by one, as [decided](GAMING_STACK.md#retroarch-upstream-now-and-later).
  Most fixes that matter to us are in the cores. We also keep using RetroArch's pad profiles and compressed state files.
- **RetroArch is the control.** Every core is compared with it, on the same pin, before and after a change.

## Features

**Must survive.** Battery saves and clocks, save states and slots with undo, resume and its regular
background saves, the exit chord and today's hotkeys, fast-forward, rewind where it is on, core options and existing option
files, disc change, more pads and pads that connect in play, rumble, D-pad as stick, picture size, whole-number scaling,
smoothing, rotation (turned while copying), screenshots, volume and brightness messages, HDMI and headsets.

**Only where proven.** Hidden frames ([run-ahead](RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames)), for cores that restore exactly.

**An optional RetroArch part in the configurator.** Shaders, picture filters, bezels, network play,
achievements, cheats, recording and RetroArch's own menus. Someone who picks it can open a game that way. Same saves.

**Gone for everyone else.** RetroArch's config files, its generated settings, the script route for its games,
the network command port, the glcore driver, the video thread and the five-player polling. An existing setting that still
has a meaning is read once and carried over. The rest is listed for the person, never dropped silently.

**Saves.** The state file stays RetroArch's container with [birdOS's battery block](DATA_V1.md#managed-core-ownership).
A core moves only when a save, a state and a resume point made on each side open on the other.

## Build order

Each step ships alone. Until a core has moved, RetroArch plays it, chosen by a table in the
build, not a setting. Going back is one line in that table, because the saves are the same.
"Mac" is a build or a unit check, or a file that belongs to the birdOS project.

| | Step | Ships | Measured against | Passes if | Way back |
| ---: | --- | --- | --- | --- | --- |
| 0 | **[Two lab programs](#step-0-the-two-lab-programs)**, on A or B. One draws a moving pattern a set distance ahead of the light, on the [scaled layer](PLANE_DISPLAY.md). One plays a tone straight into the codec at 32,040, 32,768, 44,100, 48,000 and 65,536 Hz and changes the rate | Nothing, it decides the rest. Checks [B6 and B6b](HANDHELD_CHECKS.md) run beside it, in RetroArch | - | No tear with 1.5 ms spare in ten minutes, also with busy loops. No click or gap, right pitch | Nothing installed |
| 1 | **`bird-play` for GBA** (Mac). It is the best first core: line by line already, and on the slow queue today | GBA with less delay and memory | RetroArch as shipped (35.5 ms on B) and with two images and late reading. `play-trace --arm play`, press-sound, PSS | Press to picture at least 15 ms better than shipped and 3 ms better than any RetroArch setting that keeps every picture, no more late or torn pictures in ten minutes in three games, no sound gap, saves cross over | Table line |
| 2 | **The menu stays** (Mac: launcher, launch owner, exit helper) | Leaving and pausing at once, birdOS's own menu over a game, for moved cores | Build 12: 111 ms to return, 0.10 s to start, 3.3 ms menu press | Return under 40 ms, start no slower, menu press unchanged, 100 killed games all end at the menu | The menu exits at launch as today |
| 3 | **On-device settings record** | Game settings on the handheld, no settings work at launch | Launch time | Every carried setting shows its old value | RetroArch's files are left as they were |
| 4 | **The other CPU cores**: Mega Drive, Master System, PC Engine, GB, SNES, NES, PlayStation, then the rest | Each core when it passes | As step 1 | As step 1 | Table line |
| 5 | **The last game stays in RAM** (Mac) | Coming back at once | Memory at the menu, resume time | Saves right after 50 rounds of leave, return and power cut. RAM always freed in time | A constant |
| 6 | **GPU cores** | N64, Dreamcast and Saturn without the second pass | Pictures a second, late pictures, GPU busy share | No fewer pictures, less delay | Table line |
| 7 | **PPSSPP**, and DS after dani's choice, on the library | PSP without the kiosk | Start 479 ms to sound on C, B1's kiosk numbers | Better on both | The kiosk route |
| 8 | **RetroArch leaves the base** | A smaller SYSTEM, one way to play | Size, and every [feature](#features) checked off | Nothing in the first list missing | It is still a part |

If step 0 shows tears, steps 1 to 8 keep their shape with whole pictures and late reading. The
menu, the memory, the start, the return and the sound still gain. If step 1 fails its bar, stop: RetroArch
stays and gets whatever worked as a patch.

Step 0 and the code of 1, 3, 4, 6 and 7 can be written in the cloud. Each step also adds its reader to
[tools/a53](../tools/a53/README.md#which-reader-covers-what).

### Step 0: the two lab programs

Written 2026-12-23, run on no unit. How to build and run them:
[light-race](../tools/a53/README.md#drawing-ahead-of-the-light-isolated-lab-only) and
[codec-rate](../tools/a53/README.md#a-tone-at-a-games-own-rate-isolated-lab-only). The check is
[A1](HANDHELD_CHECKS.md#3-on-b-speed-and-power).

- **No trial kernel.** `light-race` takes the scaled layer when a kernel has it and otherwise the menu's own, which reads
  memory the same way. That answers the timing. Whether the scaled layer itself is clean stays with B6b.
- **A picture that is late everywhere looks fine,** one refresh old. So the sweep holds back only a band in the middle, which
  must show a break, and the long runs count lines by the clock.
- **The PLL's settings** (source, arithmetic): multiplier and fraction over divider 24.6067/3, 25.1658/3, 22.5792/3, 24.576/3 and
  33.5544/6 for the five rates in the order above. Each is within 0.13 ppm and inside the multipliers the kernel uses, 22 to 40.
  All leave half a percent either way. The kernel's own 48 kHz setting, 40.96/5, has only 0.1% upward.
- **65,536 Hz** opens the codec at 96 kHz and slows its clock by a third. That is the boldest of the five.
- **For step 1,** the codec driver would have to accept these rates. Writing the PLL from a program is for the lab only.

## What it should gain

| Priority | Today | Expected | Basis |
| --- | --- | --- | --- |
| **1. Latency**, press to picture | 24 to 26 ms on six cores, 35 to 41 on the rest (device) | 11 to 14 ms for CPU cores that draw by line | model, needs step 0 |
| Press to sound | 54 ms, 35 proposed (guest) | about 17 ms on a light core | model, needs step 0 |
| Leave | 111 to 539 ms (device) | 17 to 33 ms | estimate |
| Start, GB | 0.10 s (device) | 40 to 60 ms | estimate |
| Back to the last game | A full start | One refresh | estimate |
| **2. Memory** in a GB game | 47 to 55 MB (device) | 10 to 20 MB | estimate from the host table |
| At the menu | - | About the same. With a stopped game, that game's memory until something needs it | estimate |
| **3. Battery**, CPU games | About 490 wakeups a second in a GB game (added up from the [thread map](SCHEDULING.md)) and a GPU that wakes for each picture | 60 to 120, and the GPU off | model. Voltage on B decides |
| **4. Storage** | RetroArch, menus and filters in every card | Up to 25 MB less unpacked: menus, bezels, filters and sounds. Part of that is [planned already](COMPONENTS.md#first-cuts) | estimate |

## Largest risks

1. **The light catches up.** The head start comes from simple games on a PC. A heavy moment tears where
   today it is late. Steps 0 and 1 measure it, and each core can fall back alone.
2. **The codec's clock clicks or can't hit a rate.** Then those cores are resampled once, as now, still without the server.
3. **The scaled layer flashes** or shows a wrong column. It has never run on our units ([B6b](PLANE_DISPLAY.md#trial-on-b)).
4. **A lost feature or setting.** RetroArch is large, and someone uses each corner. The table in this page is the
   contract, and RetroArch stays selectable.
5. **Two players for a while.** Fixes to saves must land in both until step 8. The save code is already birdOS's own
   files, so both should compile the same ones.
6. **HDMI.** A TV has its own timing. It keeps whole pictures until someone tests more.

## Decisions for dani

1. **Start with step 0?** Yes (dani, 2026-12-23). Everything else waits for its result.
2. **After step 0: is a rare torn line better than a late picture?** A can show both side by side.
3. **RetroArch in the end:** an optional part, off by default (proposed), or gone completely.
4. **May the last game stay in memory at the menu?** It makes coming back instant and uses 10 to 190 MB
   until something else needs it. Proposed: yes.

## Repeating the host checks

Build the pinned cores with their own Makefiles. For the first table add a global
function pointer `bird_line(int)`, call it after `render_line` (Genesis Plus GX, `core/system.c`), `ScanLine`
(Gearsystem, `src/Video.cpp`), `drawScanline` (mGBA, `src/gba/video.c`) and each line of `VDC_RunFrame` (Beetle PCE Fast),
and export it. Read the CPU's time stamp there for 2,000 frames, drop the first 120 and the slowest 1%. Head start is the largest
difference between a line's share of an 11 ms frame and its place in 15.01 ms of scanout. The model draws presses evenly over
one refresh and adds the head start or the whole frame, plus 1.5 ms. The sound model adds half a refresh, a 5 ms
frame and the 4 ms spare, up to the first sample that can change.

Two builds need care: Gambatte fails with other compiler flags than its own, and Gearsystem and mGBA
hide the hook unless `link.T` names it. The test host was thrown away, since `bird-play` starts from the design.
