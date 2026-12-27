# What runs where

Every thread that runs during play, what wakes it, and where it should run.
Started 2026-12-22 for phase 4. Labels as in
[GAMING_STACK](GAMING_STACK.md): **source** was read in our tree, a pinned
input or Linux 7.0, **guest** ran in an emulator, **device** was measured,
**model** and **estimate** are arithmetic. **No proposal in the tables has run on a unit
and none is in a build**, except [the sound threads](#sound-under-load). [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only)
is how each one gets its answer.

## Rules that follow from the chip

1. **Moving a thread saves no energy by itself.** All four cores share one
   clock and one voltage, and without a CPU idle driver an idle core only stops
   its clock (source). A cycle costs the same on every core, and packing work
   onto fewer cores turns nothing off. That changes only outside games if
   [idle cores power down](IDLE_POWER.md#idle-cores-that-power-down) one day; in a
   game no core loses power.
2. **Only two things save CPU energy:** fewer cycles, or the same cycles at a
   lower voltage. The lowest voltage ends at 1008 MHz on B, where a cycle
   costs two thirds of what it costs at 1416 (model). **The busiest thread
   decides that for all of them**, so making it shorter is worth more than
   moving anything.
3. **CPU 0 is the busy one.** Every device interrupt goes there (device), and
   so do the interrupt threads of the GPU and the SD card, at real-time 50
   (source: Linux moves an interrupt's thread to the interrupt's core). A game
   thread on CPU 0 is stopped by all of them, one on 1 to 3 by none.
4. **Give a thread a set of cores, never a single one.** A thread bound to one
   core waits when that core is taken, while another sits idle.
5. **Real-time is for short work that sleeps.** A game thread at real-time
   priority that loops, like the [PSP hang](PPSSPP_HANG.md), would lock out
   its core. Games stay at normal priority. The threads that only pass sound on are the
   short kind: [sound under load](#sound-under-load).

Nobody chooses any placement today: nothing in birdOS sets a thread's cores
(source). Linux puts a waking thread on an idle core, often a different one.

## In every session

| Thread | Class today | Woken by | Rate in play | Proposal |
| --- | --- | --- | --- | --- |
| Interrupts, CPU 0 | - | Pad sticks, refresh, sound DMA, GPU, card | Sticks about 290/s (device), 600 with the new driver (guest). Refresh 60 | Leave on CPU 0 |
| `irq/…-panfros` (GPU jobs), `irq/…-sunxi-m` (card) | fifo 50, CPU 0 | Their interrupt | At least 2 per GPU-drawn picture | Leave |
| `kworker/u…` | normal | Each page flip's commit, each GPU job handed over | 1 per flip plus 1 or more per GPU job | Leave. Fewer jobs is the only cure: pictures without the GPU |
| `pipewire`, main | normal, nice -11. From build 24 round-robin 5 while a Pulse program plays | A stream starting, volume, a jack. With a Pulse program each piece of its sound, twice | Near 0; with PPSSPP about 700/s | [Done](#sound-under-load) |
| `pipewire`, data loop | fifo 88 | Its timer, once a quantum, then the client finishing | 47/s at 1024 frames, 63/s at 768 | Leave free. On CPU 0 it would hold up the GPU's interrupt thread |
| `bird-fixed-contr` | normal | Buttons it watches (source) | 0 unless pressed | Leave |
| `bird-powerstate`, `bird-dev`, `bird-init`, `seatd`, the launch owner | normal | Cable, 40 s timer, device events, the game's exit | Under 1/s | Leave |

## RetroArch

RetroArch does not name its threads, so all but the sound ones read `retroarch`.

| Session | Thread | Class | Woken by | Proposal | Reject if |
| --- | --- | --- | --- | --- | --- |
| **Short queue** (Gambatte, Snes9x, Genesis Plus GX, Nestopia, Beetle PCE Fast, Gearsystem) | Main: input, core, drawing, flip, resampling | normal | The flip's end, 60/s. The sound ring when full, up to once a quantum | CPUs 1 to 3 | Any late picture that no placement does not have |
| **Long queue** (mGBA, PCSX, PicoDrive, arcade, the rest) | Main: input, core, resampling | normal | The video thread taking the last picture, sound ring | CPUs 1 to 3 | Same |
| | Video: copy, GL, waits for the flip | normal | Main, 60/s; the flip's end | CPUs 1 to 3 | Same |
| All | `data-loop.0` of RetroArch: copies sound out | fifo 83 from the next build; normal on builds 11 and 12 | PipeWire, once a quantum | CPUs 1 to 3, comes with the game | An underrun |
| All | `audio_driver`: PipeWire's client loop | normal | Stream changes | Comes with the game | - |
| All | Task and save threads | normal | Saves, 10 s timer for battery saves | Comes with the game | - |
| **PlayStation** adds | Compiler thread | normal | A block of game code not yet compiled | CPUs 1 to 3 | More late pictures in the first minutes |
| | CD read-ahead, 12 sectors | normal | A disc read | CPUs 1 to 3. Then its card waits stay off the game's core anyway | Longer loads |
| **DOS** adds | The DOS machine; main only hands over pictures | normal | Main, once a picture | CPUs 1 to 3 | - |

PCSX's threads for its GPU and sound are off by default (source).

**Hardware-drawn cores** have two heavy threads, so placement matters most here:

| Session | Thread | Woken by | Proposal | Reject if |
| --- | --- | --- | --- | --- |
| **N64** | Main: runs the queue of GL calls | Each GL call that finds the queue empty | CPUs 1 to 3 | Fewer pictures a second |
| | Emulation: CPU, sound list, resampling. Unnamed | GL calls that need an answer; the sound ring, which paces the game | CPUs 1 to 3 | Same |
| **Dreamcast** | Main: draws, then flips | The emulation's finished display list, up to 60/s | CPUs 1 to 3 | Fewer pictures, more late ones |
| | Emulation: SH-4, sound. Unnamed | The sound ring, about 86/s, paces it | CPUs 1 to 3 | Sound breaks up |
| **Saturn** | Main: both SH-2s and drawing | The flip, sound's finished frame | CPUs 1 to 2 | Fewer pictures |
| | Sound chip, nice -20, **binds itself to CPU 3** | Main, once a frame, then [never sleeps](#work-that-spins). In batches: about 16 times a frame, and no core of its own | Batches, [P3](#the-first-placement-to-try) | Sound differs, or fewer pictures |

## Under the kiosk

| Session | Thread | Class | Woken by | Proposal | Reject if |
| --- | --- | --- | --- | --- | --- |
| All | `bird-kiosk` | normal | Each buffer, each flip's end, its commit timer: about 3 per refresh | fifo 1, any core. Its deadline is 3 ms before the refresh | More refreshes without a new frame, in [B1 step 3](FRAME_LATENCY.md#device-checks) |
| All SDL games | `SDLAudioP…` | normal, nice -20 (source: SDL asks, and root gets it). From build 24 round-robin 5 | The sound server wanting a buffer: 12/s at 85 ms, 47/s at 21 | Comes with the game | - |
| | `PulseMainloop`: the Pulse client | normal. From build 24 round-robin 5 | Every message from the server, and `SDLAudioP…` | [Done](#sound-under-load) | - |
| **PSP** | Main: runs the GL queue, swaps | normal | `EmuThread`, 60/s; the kiosk's frame-done | CPUs 1 to 3 | More late pictures |
| | `EmuThread`: the game, builds the GL queue | normal | Its own timer at the end of a frame | CPUs 1 to 3 | Same |
| | `SAS` sound mixer, `IO` | normal | `EmuThread` | CPUs 1 to 3 | Same |
| | `PoolW 0` to `3`, `PoolW IO 4` to `7` | normal | Texture and vertex work, cut into four | CPUs 1 to 3. Four parts on three cores: check this one first | Longer worst frame |
| **DS, DraStic** | Main: both ARM cores | normal | Its frame timer (`SDL_Delay`) | CPUs 1 to 3 | More skipped pictures |
| | 2D thread, 3D thread | normal | Main, each frame | CPUs 1 to 3 | Same |
| **DS, DSperate** ([proposal](DSPERATE.md)) | One role per core, sound on CPU 0 | fifo 5 | Itself | Keep its own plan, it already follows rule 3 | - |
| **Ports** | Whatever the engine starts, plus `gptokeyb` | normal | Unknown per port | CPUs 1 to 3 for the whole scope. Never per port | Any port that starts slower or drops pictures |
| **Film** | `mpv` core, `vo`, `ao`, `demux`, and FFmpeg's five decoding threads | normal | The next picture's time | No placement. It has a buffer, and five threads want four cores | - |
| **Reader** | `luajit` | normal | Buttons | No placement | - |

**Menu:** the launcher runs alone at fifo 1 and sleeps between presses. No
change. Background work after boot (index, log pruning, save adoption) already
runs at nice 19.

The rows for DraStic come from the names in its binary, those for ports from
[the kinds of engine](GAMING_STACK.md#how-each-source-runs). A trace replaces both.

## Sound under load

**A busy game broke its own sound.** Every piece of sound from a program that uses the Pulse interface (SDL
games, ports, PPSSPP) passes through five wakeups before it reaches the speaker's buffer:

| Step | Thread | Priority before |
| --- | --- | --- |
| "Next piece, please" | The server's main thread | normal, nice -11 |
| Receives it | `PulseMainloop` in the game | **normal, 0** |
| Makes the piece | `SDLAudioP…` in the game | normal, nice -20 |
| Sends it | `PulseMainloop` again | **normal, 0** |
| Takes it | The server's main thread | normal, nice -11 |

PPSSPP's piece lasts 2.9 ms. When all four cores are busy, a thread at normal priority waits about that long for
its turn, and the piece is missed. The game's mixer had the sound ready all along.

On A (device; God of War, OpenGL, skipping, 50 s, recorded behind the server; holes in the first and second round):

| | Holes | Together |
| --- | --- | --- |
| As it was | 109, 87 | 407, 311 ms |
| Both threads of the game at round-robin 5 | 21, 10 | 66, 29 ms |
| **The same and the server's main thread** | **0, 1** | 0, 3 ms |

Pictures a second, processor time and button to picture stayed the same. The threads together use about 5% of a core.

**What the build does (from 24, on no handheld as a build yet):**

- [pulse-thread.patch](../tools/system/pulse-thread.patch): the Pulse library puts its own thread at round-robin 5, and
  with it the thread that hands over sound, if that one asked for nice -20. SDL's sound thread does. A program's main
  thread is never raised, because its game may run there. The change is in the Pulse library and not in SDL because
  many ports bring an SDL of their own.
- [bird-audio.c](../tools/system/bird-audio.c) puts the server's main thread there while a Pulse program plays, and
  back afterward. Not before: at the start this thread looks for the sound cards, which is long work beside the menu.

**What A said to it** (build 20 with these files mounted, the same game, two rounds of 50 s):

| | Holes | Together |
| --- | --- | --- |
| As it was | 69, 99 | 256, 383 ms |
| The server and `PulseMainloop` raised, `SDLAudioP…` at nice -20 | 15, 20 | 68, 77 ms |
| `SDLAudioP…` at round-robin 5 too, by hand | 0, 0 | 0 |
| **The library as it is on `main`, nothing by hand** (A, build 23) | **0, 0** | 0 |

A computer had called the second row enough (no holes in twelve runs of 7 s), so the handheld decides here. The library
does the last step by itself now, and leaves children and other threads alone. The same files on A with build 23
(2026-12-26):

- A port has no holes either way, and the same processor time and memory.
- A DS game has 11 short gaps in 40 s in all four runs, at the same moments with and without the files: its own.
- After the Menu button the sound comes back, and the threads keep their priority.
- With another program looping at the same priority for 5 s, a volume press works and Select + Start is back in the menu in 0.6 s.
- Five seconds after the game the server's thread is at normal priority again.

The 32-bit library for older ports has the same change and has not run on a handheld.

RetroArch uses PipeWire directly, with a thread of its own at fifo 83, so nothing changes for it.

**If such a thread ever loops** it takes one core of four and Linux still gives normal threads their share of that one.
The menu (fifo 1) and the game move to another core, and Select + Start still ends the game. There is no limit that kills:
it would hit the game's sound thread after one slow piece, and end the game with it.

**Why not SDL's own switches.** `SDL_THREAD_FORCE_REALTIME_TIME_CRITICAL` asks a service we don't ship and leaves the
thread at nice 0, which is worse than before.

**Without the Pulse server between them** (from 27). PPSSPP speaks to PipeWire itself:
[sdl3-pipewire.patch](../tools/system/sdl3-pipewire.patch) and one variable in `bird-run.h`. Two wakeups instead of
five are left, both on a thread of round-robin 5, and the sound process does no copying at normal priority. The old
objection is gone: SDL doesn't ask for `PW_STREAM_FLAG_RT_PROCESS`, so PipeWire 1.6 runs the stream asynchronously and
waits for no program that the Menu button has stopped. If the sound process ends while a game opens its sound, the
game goes on without: SDL waited for it forever, until our patch (upstream has since set the same limit of 2 s).

On a computer, PipeWire 1.6.12, pieces of 128 at 44,100 Hz:

| | Through the Pulse server | PipeWire itself |
| --- | --- | --- |
| Processor time a second, program and sound process | 17.3 + 15.6 ms | 4.9 + 8.0 ms |
| A sound the program makes is out after (middle, latest) | 9.5, 11.8 ms | 6.0, 8.3 ms |
| SDL's sound set up, and closed at the end | 14 ms, 19 ms | 5 ms, 1 ms |
| Another program's sound while this one is stopped for 2 s | whole | whole |

On C, build 26's PPSSPP with this SDL laid over it, two runs of 50 s each, no holes in any of them:

| | Through the Pulse server | PipeWire itself |
| --- | --- | --- |
| Sound's share of a core in a heavy fight, all its threads and the sound process | 21.9, 23.1% | 10.1, 10.2% |
| The same in a race | 25.1, 25.2% | 11.0, 11.1% |
| Sound open after the start | 479 to 481 ms | 477 to 488 ms |
| Sound back after the Menu button, ten times | 50 ms | 40 to 50 ms |

First picture, volume, fast-forward and leaving are as before. Not tried this way: headphones, a TV, a Bluetooth headset.

## Work that spins

Found by reading, so the size is an estimate until a trace shows it.

1. **Saturn's sound chip never sleeps while the game computes.** Yabasanshiro
   gives it a thread that asks again and again whether the SH-2s have moved on
   (`ScspAsynMainCpuTime` in `scsp.c`), without a pause. It sleeps only once it
   has finished the frame. So it takes a second core for as long as the main
   thread emulates, at nice -20 on a core nobody else can win. **Largest single
   find here.** A sleep per step can't work: the SH-2s step it every 6 µs. The
   core can now [run the chip in batches](SATURN.md#saturns-sound-chip-in-batches)
   behind an option that is off. On the host the sound is the same and, with a
   game slowed to 5.5 ms a frame, the thread's work fell from about 6 ms to 0.4 to
   1.5 ms. What B saves is the time a game computes beyond what the chip itself
   needs, so only a trace on B gives the size.
2. **N64's GL queue spins before it sleeps**, 10,000 turns on every empty queue
   (`atomicops.h`, a value its author tuned on a desktop Core i7). That is about
   35 µs at 1416 MHz (estimate), close to what a sleep and a wakeup cost, so it
   may be right by luck. Count the main thread's wakeups first.
3. **Not spinning, checked:** RetroArch, Flycast, PPSSPP's frame timer, PCSX's
   threads, DOSBox Pure, DraStic's timer, OpenBOR, the kiosk, the launcher and
   the sound path all block.

## Fewer wakeups

- **Sticks** are most of the interrupts in play as at the menu. On B, not reading
  them [changed no voltage anyone could see](IDLE_POWER.md#first-unplugged-run-on-b).
  Leave them.
- **Sound once per picture** would need a quantum of 800 frames. Press to sound
  comes first, so the quantum should get shorter instead. Leave it to that work.
- **The GPU chain** wakes the main thread, a worker for each job, the interrupt
  thread and a worker for the flip, for one Game Boy picture. Drawing on the
  display's own plane removes all but the flip. That is the one large grouping.

## What the CPU costs now (model)

From the [first baselines on B](GAMING_STACK.md#first-baselines-on-b). 1.00 is one
core flat out at 1416 MHz. The last column is the baseline's busiest thread
stretched to 1008 MHz, a one-minute average that hides slow frames.

| Game | Index now | Same cycles at 1008 MHz | Busiest thread at 1008 |
| --- | ---: | ---: | ---: |
| GB Kirby | 0.23 | 0.15 | 13% |
| GBA Metroid Fusion | 0.49 | 0.33 | 62% |
| SNES Yoshi's Island | 0.51 | 0.34 | 69% |
| MD Sonic 2 | 0.60 | 0.40 | 42% |
| PS1 Vagrant Story | 0.52 | 0.35 | 42% |
| N64 Mario 64 | 0.88 | 0.59 | 69%, but it [lost pictures](GAMING_STACK.md#1008-mhz-in-play-on-b) |
| Dreamcast Crazy Taxi | 1.47 | 0.98 | 89% |
| DS Mario Kart | 0.47 | 0.31 | 42% |
| PSP WipEout Pulse | 0.45 | 0.30 | 34% |

The index leaves out leakage, memory, GPU and panel, so it can rank two runs of
one game and nothing else. Mario 64 shows its limit: 69% on average, and still too
slow at 1008.

## The first placement to try

**P1: keep games off CPU 0.** The launch owner gives the game's first process
the cores 1 to 3 before it starts, and everything it creates inherits that. One
system call per launch, nothing to restore, because it ends with the game.

- **Expected:** fewer late pictures and a shorter worst frame in N64 and
  Dreamcast. Little in GB. No energy change beyond noise (rule 1).
- **Could go wrong:** three cores for PSP's four workers, and for N64 while a
  save is written.
- **Kept only if** late pictures and the longest stay are no worse in all nine
  games and better in at least one, sound has no new gaps, and the voltage
  difference is inside the control's own spread. No gain anywhere means no
  change: today's behavior is the simpler one.
- **No configurator option and no setting.** Nobody would miss either answer.

**The change if it passes**, for whoever owns `bird-run.h`: in `child()`, after
`oom_score(OOM_GAME)`, call `sched_setaffinity` on itself with cores 1 to 3, for
RetroArch, PSP, DS and ports, not for the player and the reader. The fallback in
`run-content.sh` stays as it is.

**P2: `bird-kiosk` at fifo 1**, only if B1 shows late commits under load.

**P3: Saturn's sound thread in batches.** Built, off, and the same on every host
case. It becomes the default if B18 shows less CPU time and
no more late pictures in two games.

## Trial on B

Build the tool as its
[section](../tools/a53/README.md#play-trace-isolated-lab-only) says.

1. **Its own cost.** `play-trace --cost` at the menu. Then in one Dreamcast game
   compare late pictures with and without `--no-counters`. If the counters add
   late pictures, leave them off for step 3.
2. **Nine baseline games**, same scenes, balanced mode: `play-trace --seconds 60
   --label GAME`. Add Saturn and one port. `play_trace.py report` prints each.
   Compare the threads with the tables above and correct them here. Look for
   anything it marks as never sleeping.
3. **P1 against none**, in one running game, on battery, screen brightness fixed:

   ```sh
   for i in 1 2 3; do
       play-trace --seconds 30 --label mario64
       play-trace --seconds 30 --label mario64 --place 'retroarch=e'
       play-trace --seconds 30 --label mario64 --place 'retroarch=e'
       play-trace --seconds 30 --label mario64
   done >>/tmp/p1.jsonl
   ```

   Then `play_trace.py compare p1.jsonl`. Mario 64 and Crazy Taxi first, then
   Yoshi's Island as the light control, then PSP with `--place 'ppsspp=e'` and DS
   with `--place 'drastic=e'`. A scene that repeats by itself, like an attract
   mode, beats playing. Press to picture comes from G1 with the winner only.

## Conditional wakes still worth measuring (task 76)

**Analysis** of source at `13c42c0` (not a wakeup trace or chip
measurement). The normal blocked menu path is not the same as
exceptional recovery or one-shot background work.

| Owner and condition | Nominal wake interval | Decision |
| --- | --- | --- |
| Supervisor library index waits while content is active | 5 s; indexer waits 1 s if a game starts mid-scan | Preserve launch priority, consider event wait on the existing markers with watch-before-recheck and timed fallback. Measure checks and resume delay. |
| Launcher exceptional power socket / unreadable favorites | 100 ms exponential to 3.2 s; power retry bounded, favorites I/O retry remains | Keep initial recovery latency and stored paths. No event alone guarantees media recovery; only consider slower persistent-error backoff with visible error state. |
| Fixed controls | Held-volume repeat 300 then 100 ms; resume marker 25 ms up to 10 s; missing input 250 ms only without inotify | Preserve accessibility and user repeat. Consider event-based resume-marker wake with same hard deadline, fallback and queued-press tests. |
| bird-dev while external accessories keep udevd needed | 30 s rescan; stopped daemon blocks; stop wait 10 ms bounded 20 s | Retain external USB/input handling. Ignored battery/backlight changes still wake netlink reception, but do not start udevd or reset its timer. |
| Standby | Event/FIFO wait; timed-shutdown default 900 s, 30 s retry if safety blocks shutdown | Keep deadlines and save/cable protections. Early audio readiness is a bounded event wait; no ordinary process-list polling. |

The index and resume-marker proposals are source-only, no default
or foreground behavior change. Count timer wakes and paired resume/input
latency first; include missing-watch fallback, overflow, already-existing
marker, timeout, second lid event, and accessibility. Do not equate a
process timer count to battery savings until a hardware trace confirms it.

### Source delta at 47e6b45 (analysis)

The previous normal menu, readiness and active-game power owners have
no new periodic timer since the audit. The changes below are transient,
conditional paths, not recurring healthy-menu load.

| Changed owner | New or removed work | Decision |
| --- | --- | --- |
| Initramfs watchdog (`16f06d2`, `bird-early.sh:178–221`) | The existing 1-second wait up to 30 s now checks RAM boot-failure/disarm markers only, no repeated attempts to open a record on the card after 5 s. On failure (not healthy boot), the new notice countdown alternates the status LED once a second for 15 s instead of the old 3 s, then one bounded poweroff fallback wait. Recording runs separately so failed storage cannot hold the countdown. | Keep the independent deadline and accessible failure notice. An event-based RAM-marker wake would require a tiny initramfs owner and verified timeout/disarm/failed-storage parity; no reason to add that complexity for a bounded transition. Never move the deadline into the failing storage owner or final-root service. |
| Explicit developer USB link (`bc26878`, `bird-usb-link.sh:36–64,152–163`) | New controller-appearance and bind retry loops, each 100 ms and up to 100 attempts; the existing interface-appearance loop is unchanged. Runs only when the development link is enabled, not on an ordinary card or in a healthy menu. | Device events could replace the appearance waits, but successful binding is a separate readiness condition. Retain the bounded fast retry for busy/missing controllers and accessibility of the authorized recovery link; no ongoing polling after completion. |

### Surviving content descendant (task 76, analysis/host)

At `083523d`, the generic [runner](../kernel/rocknix/stock-root/run-content.sh)
waits for the provider first, then waits for scoped descendants if any
survive. Its existing host-only `BIRD_TEST_SCOPE_POLL_STEPS=400` self-test
reports nominal cumulative outer sleeps: 106 / 20.1 seconds and
266 / 60.1 seconds. The existing scope test checks this outer budget;
it does not count the native helper's inner wait. In
[bird-scope.c](../tools/system/bird-scope.c), `complete(false)` calls
`wait_scope` and the native `wait_change` uses a poll with at most 20 ms
between scope checks. Actual wakes and wall time have not been measured.
This is a conditional return-path cost, not healthy idle-menu polling.

Use the existing descendant lifecycle test to count wrapper iterations
and actual native waits separately for a naturally exiting descendant.
The event-based scope wait already proposed in [RETURN_PATH](RETURN_PATH.md)
also serves this path. Keep cancellation, exact ownership, save holds
and confirmed exit before cleanup. This VM has no usable cgroup facility
for the native trace; no code/default change, latency or battery claim.

The log-prune change (`fee893a`) removes an unavailable ionice prerequisite,
not a timer; indexing's existing 5 s/1 s waits remain. The pruner checks
its current idle and application-ready state while doing bounded work and
uses SCHED_IDLE itself. The new Bluetooth audio profile/route work
(`0a39e6b`, `bird-audio.c:673–740`) is driven by device add, parameter
change and asynchronous answers, not a new timer. Keep its stored-volume
behavior and existing one-shot node suspend (1210–1227); only a measured
event trace could establish needless repeated work. No change to wakeup
defaults, no execution or physical timing result.
