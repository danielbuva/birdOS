# One audio process

How sound works on birdOS: one program plays everything, to the speaker, headphones or Bluetooth.

State: **installed on C** in build 11, where it replaced WirePlumber and
pipewire-pulse ([results](#on-c)), and on A and B since build 12, which also has
the [start-up](#start-up) change. Build 13 adds RetroArch's
[reconnect](#if-the-sound-process-dies-in-a-game), not yet tried on a unit.

birdOS keeps PipeWire's daemon, mixer and Pulse protocol. It replaces the
two processes around them. [bird-audio.c](../tools/system/bird-audio.c) is a
PipeWire module holding the audio policy one handheld needs, and the Pulse
server is loaded into the same daemon by
[bird-pipewire.conf](../tools/system/bird-pipewire.conf).

## Why audio first

Bluetooth already starts only on request. WirePlumber runs on every boot. On
C it was about 430 ms of CPU, 7.4 MB PSS and some 60 cold files: a Lua
interpreter and about 40 scripts that decide, for one codec, what is known at
build time.

## What the module does

| Job | How |
| --- | --- |
| Find cards | PipeWire's own ALSA udev monitor, so HDMI and USB cards still appear |
| Pick a profile | Best available one, `pro-audio` never. The codec has only [its fixed profile](../tools/system/audio.sh) |
| Follow the jack | PipeWire's ACP switches between `bird-speaker` and `bird-headphones` |
| Volume | The saved `audio.volume`, set when a card appears and kept across routes |
| Default output and input | Highest priority, or the client's choice while that device exists |
| Follow a TV | An attached TV outranks the codec; unplugged, the codec returns. The connector decides ([HDMI](HDMI.md#sound)) |
| Connect streams | Named target or default, moved when either changes |
| Close idle devices | Five seconds after the last sound, as WirePlumber did |
| Retry a busy output | Start after 10 ms and double the wait at each retry ([why](#when-the-player-still-has-the-speaker)) |
| Hold its place in a busy game | The server's main thread runs at round-robin 5 while a Pulse program plays ([why](SCHEDULING.md#sound-under-load)) |

It works from events and has no periodic wakeup. Node names match
WirePlumber's, so `bird-volume.sh`, `bird-gain` and `bird-standby` need no
change.

## What changes on purpose

- The first volume is the saved one. WirePlumber starts at 40% and
  `bird-volume.sh` corrects it later.
- Volume no longer depends on the jack, and a new card gets the saved level.
- Nothing is written to the card. Mute, per-stream volume and a chosen default
  output are not remembered across a restart. A new route starts unmuted.
- `bird-standby` still owns mute during standby. Because no mute is stored, the
  `state-routes.lua` patch in `audio.sh` has no job left.
- A wake releases the output that standby muted, even when a headset has taken over by then. The
  [sound model](../tools/sound-model/README.md) checks who holds the codec and who muted what.
- A stream that starts before any card waits for one.
- The optional [small player](../apps/player/README.md) gives up the sound chip for alarms
  even in the game menu or guide. Standby checks that the player released its lock before
  freezing it. If the request was lost, standby tries again while the screen is off.
- A stream that asked not to be moved stays silent if its output disappears.
- Local clients get full access. There are no sandboxed clients to restrict.

Costs to accept: a crash in the Pulse server now restarts all audio, not only
Pulse clients. The Pulse code also runs in the daemon, so its security fixes
matter more. The [idle memory notes](IDLE_MEMORY.md) judged that move alone not
worth its 0.6 MB. It is separable: drop `protocol-pulse` from `bird.conf` and
keep `pipewire-pulse` running, and the WirePlumber saving stays. On A with build 20 a killed sound process was back after 1.07 s (once, December 26, 2026);
up to build 26 one that is asked to end stays off, because the supervisor only brings back what crashed. On `main` it comes back too, except after
`systemctl stop` and during a power off (tests on a computer, on no handheld yet).

## Guest results

[audio_guest.py](../tools/cloud/audio_guest.py) boots Ubuntu's arm64 PipeWire
1.2.7 and WirePlumber 0.5.8 on an emulated Cortex-A53 with a dummy card
carrying the codec's controls. SYSTEM had PipeWire 1.2.8 and WirePlumber
0.5.5 then. The WirePlumber arm includes the day's [trim](IDLE_MEMORY.md). No D-Bus, warm page cache, December 21, 2026, n=3 boots, first sound
n=15. Median and range. Emulated times show direction only.

| | WirePlumber | birdOS |
| --- | ---: | ---: |
| Speaker is the default output | 3075 ms (2459–3175) | 1534 ms (1184–1727) |
| Pulse socket exists | 871 ms (763–916) | 1199 ms (892–1339) |
| CPU until two seconds after ready | 4160 ms (3390–4330) | 1220 ms (940–1290) |
| PSS, all audio processes | 21831 KiB (21813–21831) | 10982 KiB (10982–10984) |
| Private memory | 14988 KiB (14968–14988) | 10512 KiB (10512–10516) |
| Context switches in five idle seconds | 0 | 0 |
| First sound, Pulse client | 785 ms (571–1070) | 687 ms (527–978) |
| First sound, ALSA client | 855 ms (753–1270) | 777 ms (623–1028) |

The Pulse socket appears later because it now follows the session, so
whatever waits only for that socket would start later. The ranges of both
first-sound rows overlap: treat them as no worse, not as faster.

The same guest passes names, volume, `bird-gain`, jack, mute, a second card
added and removed, default changes, stream moves, recording, idle close, a
killed daemon, and 40 streams without growth. WirePlumber's Bluetooth
instance runs beside it without changing output or volume. WirePlumber itself
fails seven of the checks, all on the volume differences above.

```sh
python3 tools/cloud/audio_guest.py check bird   # behaviour
python3 tools/cloud/audio_guest.py time 3       # both arms, about 8 minutes
```

## Bluetooth headsets

**Builds 11 to 13 have no Bluetooth sound** (from the source and the guest; no headset was
tried on a unit). Removing WirePlumber's main instance took three things with it, fixed on
main on December 22, 2026 and in no build yet:

- Its Bluetooth instance waited for ever for the settings the main one published, so BlueZ
  was never offered an audio profile. It now publishes its own (`audio.sh`).
- A headset connects with its profile off and nothing switched it on. `bird-audio.c` now
  picks the best profile, by its rule for cards, when the headset's process announces one.
- It would then have played at full volume. It now starts at the saved one.

`python3 tools/cloud/headset_guest.py` pairs two emulated adapters and plays a tone from one
to the other through both SBC ends ([check-headset.sh](../tools/system/check-headset.sh)). It
arrives whole and at the saved volume, the speaker takes over when the headset leaves, and a
reconnect brings it back. Same result on PipeWire 1.2.7 and 1.6.12 (n=4 each). Both ends
together took 14% of an emulated core on 1.2.7 and 13.5% on 1.6.12 in the Bluetooth process,
and 4 to 5% in `pipewire` on both.
The guest's clock counts instructions: on the host's clock some runs broke up, more of them on 1.6.12.
Nothing here covers the radio, delay, AAC, aptX, LDAC, a headset's own volume or
its buttons.

### Two units

[headset-trial.sh](../tools/system/headset-trial.sh) tries it over the real radio with nobody
there: a second unit is the headset. C may be the headset, which only listens, but never
the unit under test, whose cores are all kept busy. No unit has run it yet. Build its tone in the SDK, put both files in
one folder on each unit, and start the headset first. Both remove the bond and switch
Bluetooth back by themselves:

```sh
aarch64-birdos-linux-gnu-gcc -O2 -std=gnu11 -o check-tone tools/system/check-tone.c -lpulse-simple -lpulse
sh headset-trial.sh ear              # the headset: prints its address and waits
sh headset-trial.sh play ADDRESS     # the unit under test
```

The headset prints `peak= gaps= jumps= hz=` for a minute whose second half has every core of the
other unit busy. Pass: the default output becomes the headset at the speaker's volume and
returns to the speaker afterward, gaps and jumps are 0, and hz is 439 to 441.

## The switch in bird-init

1. `pipewire` runs
   `/usr/bin/busybox sh -c "exec /usr/bin/pipewire -c bird.conf"`
   with the codec's job in front of it ([start-up](#start-up)), `.after =
   "bird-mounts bird-dev"` and `.ready_path =
   "/var/run/0-runtime-dir/pulse/native"`.
2. `wireplumber`, `pipewire-pulse` and `bird-codec` are gone. `bird-check`
   waits for `pipewire`. `rocknix-autostart` does not.
3. `wireplumber-bluetooth` follows `bluetooth pipewire`. It holds
   nothing of WirePlumber's policy, see [Bluetooth headsets](#bluetooth-headsets).

Everything that named the old services changed in the same commit:
`bird-run.h` waits for `pipewire` alone, `run-content.sh` and
`bird-volume.sh` start it, and `capture-boot-state.sh`, `check-system.py`,
`check-run.py` and `trial.py` follow. `audio.sh` keeps the codec's profile
and paths and the Bluetooth instance's profile only, since the stock daemon,
Pulse and WirePlumber main configs are no longer read. Boot order reads
`bird.conf` and the module instead of WirePlumber's files; refresh it on C
with the measured method in [tools/system](../tools/system/README.md).
`test-bird-audio.py` fails if the table or a caller drifts back.

Nothing in the audio path is optional on its own: games, MPV and the menu
all need the daemon and its Pulse server. Headset audio already lives and
stops with Bluetooth, so it follows Bluetooth's configurator choice.

Play-time buffer sizes are not set here: each program asks for its own
([press to sound](#press-to-sound)). Drop-ins for this daemon go in `bird.conf.d`.

## Start-up

Powering the codec up took 0.27 s on C before `h700-codec.patch` was on a unit. **On A with build 18 it takes 1 to 2 ms**
(isolated, 2026-12-24, service stopped, codec closed for 8 s, 48 kHz, n=4 after one with library loading): from open to the
first moving pointer 2.0 to 2.6 ms, warm 1.7 to 1.8. A change between 44.1 and 48 kHz costs 40 ms more, all in the clock search
(n=3), and the first open after a start should pay that once (E). When the first sample can be heard was not measured: the
pointer shows data on its way to the chip, not sound. The job holds the PCM meanwhile, which the probe
needs. Until build 11 the whole daemon waited for that job, and applications
waited for the daemon. Now only the probe waits:

1. The service's shell starts `aplay` with empty input, exports its pid as
   `BIRD_CODEC_JOB` and becomes the daemon, so the job is the daemon's child.
2. The daemon loads and opens its sockets. bird-audio watches the child
   through a pidfd and probes the card when it ends, whether it worked or not.
   Without the variable it probes at once.
3. A client that comes first plays on the Pulse server's dummy output, so it
   never blocks. It moves to the speaker when the card appears. The saved
   volume is read at that moment and set on the codec before any stream is
   connected to it, so nothing the dummy output or a key did meanwhile can make
   the first sample louder.
4. `application-contract-ready` no longer waits for sound at all. A launch
   starts and waits for `pipewire` itself (`bird-run.h`). The quick start
   (`bird-ready`) has no volume worker of its own any more: the session has set the
   saved volume before the first sample, so that worker found nothing to write and
   only read Pulse's libraries beside the first game. A first start or a repair,
   which run the scripts, still have it. Each game checks volume, mute and route
   again. A game that opens while the start still reads ahead does so when that
   reading is over, 4 s later at most.

The boot no longer loads Pulse's `module-switch-on-connect`. With the server up
before the card, it would record the speaker as the chosen output, and a TV
could then never take over. The session already prefers a headset, then a TV,
then the speaker. One difference: with two headsets, the higher priority wins
instead of the last one connected.

Emulated guest, December 22, 2026, 1.2.7, the job holding the PCM for 0.27 s,
n=5 each, alternating, median and range. Direction only:

| From start to | Daemon after the job | Beside it |
| --- | ---: | ---: |
| Pulse socket | 1790 ms (1784–2256) | 687 ms (493–1001) |
| Speaker is the default output | 2296 ms (2102–2621) | 1969 ms (1530–2664) |

`audio_guest.py check` holds the PCM for four seconds and passes: the server
answers, an early client plays on the dummy output and moves to the speaker at
the saved volume, the child is reaped, and a job that fails costs nothing.

### A game that starts beside the sound server

Written 2026-12-25 and **off**, on no handheld: only a card with the file `Bird/dev/sound-late` on BIRD-DATA has it, and only a
build with this `bird-scope` and RetroArch. A game chosen right after a start used to wait, before RetroArch was even started,
until the sound server answered: **390 ms on A with build 20** (15 of 15 starts).

With the file, and only while the server isn't running yet, `bird-run.h` asks for it and starts RetroArch at once. RetroArch
loads the core and opens the picture, and waits just before it connects its sound ([bird-sound-gate.patch](../tools/system/bird-sound-gate.patch))
for the file `/run/bird/sound-gate`. The owner makes it once the server answers and the volume worker has ended, which is the
order as before. So no sound is lost: the game runs no frame before it. If the server fails, or 3 s pass, the gate is made
anyway and the game plays without sound. Before this it did not start.

The most it can save is those 390 ms, and less where RetroArch gets to its sound sooner than the server is up. Loading the two
side by side also shares the card.

**On A it does not pay (2026-12-25): closed, it stays off.** Starts from memory into the same Game Boy game, eight each in turn, the two programs of build 20
with only this change, the panel's buffer read at every refresh ([game-start.c](../tools/bench/game-start.c)). In seconds after Linux begins, median:

| | RetroArch starts | First picture of the game | Sound starts |
| --- | --- | --- | --- |
| As it is | 1.106 | **1.940** (1.913 to 1.963) | 1.903 |
| Late sound | 0.840 | **1.908** (1.863 to 1.926) | 1.868 |
| As it is, `bird-readahead` stopped once the game starts | 1.100 | **1.947** (1.915 to 1.971) | 1.903 |

RetroArch opens its sound before the game's first frame, so the picture can't come before it. By round the picture is 0.043 s sooner, not the 0.1 s that were asked for.
What it did 0.27 s sooner took longer: it then reads its files while the start reads others. An earlier run of 16 starts gave the same for the sound (0.036 s).
Stopping `bird-readahead` changes nothing either: RetroArch then waits more often for the card itself. No game failed, nobody listened. RetroArch and `bird-scope` lay on the
data partition as plain copies in all three, which costs about 0.17 s: with the installed programs the first picture comes at 1.774 s. The rows compare with each other, not with an
installed start.

PSP, DS, ports, films and books wait as before.
[test-sound-late.py](../kernel/rocknix/tests/test-sound-late.py) runs the owner's side against a stand-in for PID 1.

## Menu sounds

`bird-chime` ([MENU](MENU.md#sounds-screensaver-and-clips)) is an ordinary Pulse client of the sound process, only
when a person turns menu sounds on. It holds no stream while a game runs, in standby, or at rest, so it adds nothing
to a game's sound path. Host-tested against a PulseAudio null sink.

It has two streams, because [the smallest request wins](#every-buffer-on-the-way) and the sound process then wakes that often for everybody:

| Stream | Written ahead | Turn it asks for | When it runs |
| --- | --- | --- | --- |
| Our tune | 1 s, half of it at a time | 21 ms (1,024 frames), or 43 ms (2,048) without clicks | While the menu may play music |
| Clicks | Nothing. A press is written where the sound process reads next (`PA_SEEK_RELATIVE_ON_READ`) | 5 ms (256 frames) | From a press until 8 s after the last one. Then it pauses beside the tune, or ends without it |

Up to build 26 one stream carried both, 40 ms long and filled 10 ms at a time. Measured on a computer with PipeWire 1.6.12 and
a null sink (2026-12-27); the first column gives the same wakes as C with builds 23 and 25:

| Menu sound on Both, volume up | One stream | Two streams |
| --- | ---: | ---: |
| Wakes a second at rest, `bird-chime` and PipeWire | 563 | 98 |
| With music only | 563 | 50 |
| Processor time a second at rest, that computer | 15.2 ms | 3.6 ms |
| Press to its first sample at the card, middle of 60 | 40 ms | 13 ms |
| The first press after a rest, middle of 25 | 39 ms | 20 ms |

What the sink got was compared with the tune sample by sample, over 46 s with 40 presses and with eight busy programs beside it: nothing
missing, nothing twice, also where the turns change their length. No press was timed on a handheld yet.

A handheld with build 24, idle menu, the tune at a volume of 1%, 60 s each in the order old, new, new, old (2026-12-27):

| Share of one core | Sound off | One stream | Two streams |
| --- | ---: | ---: | ---: |
| Whole system | 2.3% | 10.2% | 5.4 and 6.3% |
| `bird-chime` | | 2.7% | 0.4% |
| PipeWire | | 4.0% | 1.4% |
| Wakes a second, `bird-chime` and PipeWire | | 563 | 99 |

The processor stood at its lowest clock for 59.6 of the 60 s with one stream and for 58.5 with two: the longer turns lift it to 720 MHz for about a
second altogether. Muted, both programs have no stream and don't wake.

Until build 24 the press that starts a game could leave its stream behind. With no stream open, the press asks for one, and the
menu goes while the sound process is still making it. Pulse refuses to end such a stream, so it stayed there, silent, until the
next restart. On C with build 24, after 56 starts at volume 0 (2026-12-27): 38% of a core all the time, 320 MB, the card never closed,
and DS games at 19 to 37 pictures a second instead of 60. Since 25 such a stream is ended as soon as it is made.
On C, 60 starts of a small game muted and 60 at volume 0 with clicks only (2026-12-27): no stream left, memory and processor time as
at the start. Build 24 leaves one with every start, ten after ten. Press to picture 451 ms and back to the menu 117 ms in both.

Music that nobody hears costs as much as music at full volume. On C with build 23, in the idle menu with the volume
at 0 (2026-12-26, windows of 10 s):

| Menu sound | Sound card | `bird-chime` | PipeWire |
| --- | --- | --- | --- |
| Both | Runs all the time | 94 wakes a second, 2.7% of one core | 470 wakes a second, 4% |
| Clicks | Closes 13 s after the last press | None | None |
| Off | Closed | Not running | None |

So the music rests while the volume is 0 or muted. `bird-chime` asks the sound process once and is then told of
each change. It keeps the stream for 8 s, so someone who only passes 0 closes nothing. While a game has the screen a
change is only noted, and asked for once the menu is back. Clicks keep their way at any volume.

The same program on C with build 23, laid over in memory (2026-12-26), Menu sound on Both:

- At volume 0 the sound card closes 13 s after the last press, and nothing wakes any more.
- From the call that turns the volume up to a running sound card: 38 ms (36 to 40, n = 10), starting that program included. A
  press at volume 0 with the card closed: 26 ms (25 to 27, n = 10), as before.
- Twenty changes between 0 and 3% in 5 s: the card stays open.
- Turned up during a game, the music is there 12 ms after the menu.

Nobody has listened to the first note, or tried headphones that come while it rests.

With clicks on, `bird-click` opens the codec directly before the service starts, and the service waits for it in
place of its own `aplay` job ([MENU](MENU.md#the-first-press)).

### When the player still has the speaker

[The small player](../apps/player/README.md) uses the codec directly. The menu can take a
press before the player closes it. If the first click finds the codec busy, PipeWire
leaves the output in an error state. The menu keeps one stream open for eight seconds
after the last press. Each press used to extend the silence.

On a failed start, `bird-audio` closes the device and reconnects only the streams still
waiting for it. The first wait is 10 ms. Each wait doubles, up to 5.12 seconds for the
tenth and last retry. A successful start or a new stream resets the count. An idle
device still closes after five seconds. The session uses the existing timer and
schedules no checks while the device plays.

`check-audio.sh` gives the codec to `aplay`, checks which process owns it while a
second stream waits, then checks that the same stream plays after `aplay` leaves.
A running card alone can be misleading. It can still be playing the game's sound.

## If the sound process dies in a game

The daemon returns in 1.1 s on C, but clients do not reconnect by themselves.
RetroArch does since the [driver patch](../tools/system/bird-pipewire.patch):

- When its stream is unconnected, the driver starts a thread that opens a new
  connection, at most twice a second. The game never waits for it. While sound
  runs, the cost is one pointer test per call.
- The driver no longer stops its own loop from inside that loop on a server
  error, and three waits for the server end after two seconds instead of never.

Emulated guest, a harness around the real driver writing at 60 Hz, with
1.2.7 and 1.6.12: the server killed during play, twice in one run, during a
pause and for good, with and without audio sync. Sound is back 1.2 to 2.1 s
after the server restarts, no call took longer than the 34 ms a synced write
takes, and it exits cleanly. The unpatched driver stays silent. Not built with
the pinned SDK, not run on a unit.

The ALSA plugin, Pulse and SDL clients have no such place: each application
would have to reopen its device, so they stay silent until left.

## How a game's sound begins

**On `main` since December 24, 2026, in no build, not yet heard on a unit.** The owner heard Crazy Taxi on C (build 17)
begin suddenly and with a click at every start. Recordings of the speaker's monitor show a fault in
what the program delivers, before the amplifier:

| Going on from a saved position | After the first sound |
| --- | --- |
| Crazy Taxi on C, build 17, six of six, with its Flycast and build 18's | From nothing to 0.2 of full scale within five samples, 9 to 12 ms of it, a hole of 106 to 118 ms, then clean but for one break of 9 ms |
| Crazy Taxi on A, two older runs | 12 ms at up to 0.33 of full scale, a hole of 106 and 117 ms, then eight or nine short ones up to 0.65 s |
| Soulcalibur on A, eleven runs, five Flycast builds | The same burst, a hole of 116 to 127 ms, then two to six short ones up to 0.71 s |

The core with the disc fix c5be20f (build 18) does it too. Flycast probably has to translate the game's code again
after a position is loaded; that cause is likely, not measured. From power-on Crazy Taxi fades in by itself (C, four runs),
and a Game Boy game on C starts small (largest step 0.044). The recordings can't hear the amplifier, which also switches on
at every start: a click of its own is neither shown nor ruled out.

A game started from power-on is left exactly as it was. When a saved position has been loaded,
[bird-resume.h](../tools/system/bird-resume.h) tells the [driver](../tools/system/bird-pipewire.patch), and that sound begins like this:

- The first sound waits for the next batch, until one and a half pictures are there. A game that brings them
  within 50 ms starts there, from its first sample, with a fade of 20 ms. **It loses nothing.**
- One that doesn't, like Flycast, is behind. The graph gets silence while the ring fills to the level rate control holds
  anyway and is then read at the normal pace, still silent. After 150 ms without a miss the sound fades in. A miss starts this
  again, and after one second it is heard anyway. The game's own sound of that time is dropped, so play has no extra delay.
- Once the sound has begun, the cost is two tests a cycle. The picture never waits for any of this.

**Measured in the emulated guest** (64 ms, twelve starts each, December 24, 2026): from the core handing over its first sound to
the speaker's monitor, median and range in ms. The core is a stand-in with each system's picture and sound rate, not the real
one, and plays from its third picture on, where a position is loaded.

| | Before the change | From power-on | Going on |
| --- | --- | --- | --- |
| Game Boy (59.73 Hz, 32768 a second) | 33.6 (30.3 to 34.9) | 33.9 (27.8 to 36.0) | 47.9 (42.1 to 51.7), nothing missing, no break |
| SNES (60.10 Hz, 32040 a second) | 33.7 (30.6 to 34.8) | 33.4 (30.6 to 34.6) | 49.0 (47.3 to 52.7), nothing missing, no break |
| Stalls 110 ms after its first batch, as Flycast does | 33.8 (30.5 to 35.0), then a hole of 101 to 104 | The same | 314.7 (310.6 to 317.1), no burst, no break |

Only RetroArch does this. PSP, DS and ports have their own sound. Loading a position during play, and pause, are as before.
Not covered: a game that keeps up for two pictures and stalls after that.

## The crackle in every game

The owner heard crackling in games on C and A (2026-12-24). The sound had not run out:
C's V-Rally 3 had 480 to 576 frames waiting each time it broke off. Linux misread
how far the sound engine had come.

The driver `sun6i-dma.c` reads the address of the engine's next block, then the
bytes left in this one. On the H700 the count becomes the next block's under 0.5 us
before the address does. Read in that moment, the position is one block (1024
frames, 21 ms) back. ALSA takes that for a trip round the buffer, finds more
played than was queued, reports an underrun and stops. PipeWire starts the
stream again about 11 ms later, and that hole is the crackle. Whatever plays
can be hit, whatever its buffer.

| | Now | With the fix |
| --- | --- | --- |
| C, V-Rally 3, stops in four minutes, build 17 | 5, then 1, 4 and 3 | owed |
| A, N64 games, stops in 11 minutes, build 18 | at least 7 | not repeated |
| A, Majora's Mask, Paper Mario, Banjo-Kazooie, stops in five minutes each from power-on, build 19 from memory | 4, 3 and 3 | **0, 0 and 0** |
| C, block ends read wrong when asked without a pause | 953 of 1876 | 0 of 5628 |

The fix is Linux's own, [c90b6973daa3](https://git.kernel.org/linus/c90b6973daa3)
(August 2026; in 7.3 and [7.2.8](https://cdn.kernel.org/pub/linux/kernel/v7.x/ChangeLog-7.2.8),
not in 7.0.11): read the address again, and start over if it moved. It is in [h700-dma-position.patch](../tools/system/h700-dma-position.patch).
The last row is that rule run beside a playing game from a small program that
only reads the engine's registers. It costs one more register read, and at worst
about 1.5 us at a block's end. The buffers stay as they are, so a press is heard
no later. With it A's sound ran at 48,000.0 frames a second for the whole 15 minutes, without an underrun or a new kernel
message (2026-12-24, volume 0). Owed: V-Rally 3 on C, three times four minutes, with a build that has it, and a person listening.

### Clicks at a game's edges

**Off, in no build, not heard on a unit.** A game's sound also broke off in the middle of a wave at every
pause, at a game's end and wherever a picture came too late, and began again the same way. Each edge is a
click. Recordings of the speaker's monitor on C show it at the end of two PlayStation games.

[sound-soft-edge.patch](../tools/system/sound-soft-edge.patch) lets the last value fall to silence within 5 ms and
blends what comes next in over 2 ms. The graph's own thread does both, so nothing is held back, and rate control
sees the same ring. A pause no longer waits for the sound server's answer (0.9 ms on a computer, now 0). In play it costs one
copy of two numbers a turn.

**Leaving takes no longer.** The signal that ends a game starts the fade, while the last picture is still being made. The first version waited for the
fade at the very end, which "Fix sound cutting in" pointed out. From the signal to the end of a very light core, 38 exits each on a computer:

| | Installed | First version | Now |
| --- | ---: | ---: | ---: |
| With a saved position, middle / slowest tenth | 15.6 / 31.6 ms | 31.8 / 63.9 ms (15 exits) | 15.4 / 15.6 ms |
| Without | 15.6 / 31.7 ms | 31.9 / 64.0 ms (15 exits) | 7.5 / 15.6 ms |

A pause shorter than one turn of the graph fills the ring to its half again, which matters with [48 ms](#review-of-the-smaller-buffers).

[check-sound-edges.py](../tools/cloud/check-sound-edges.py) plays an even tone through a real RetroArch and sound
server on a computer, with a late picture every 0.8 s, two pauses and an end in each of six games: **66 clicks
before, none after**, the same 16 s of tone (again with `main` of 2026-12-25). `soft_edge=1` in
[apps.sh](../tools/system/apps.sh) switches it on. Next: a build with it, heavy N64 and Dreamcast games on C, Crazy Taxi going on from a
position (B39, where two ways to begin meet), a person listening.

**PSP, DS and ports** play through the PulseAudio server, so their edges are smoothed there, in
[pipewire-soft-edge.patch](../tools/system/pipewire-soft-edge.patch), off as well: where a program is late, pauses, closes its sound or ends. The
program is answered at once, as before. Its stream then fades out and rests or goes by itself, after 0.1 s at the latest.
[check-server-edges.py](../tools/cloud/check-server-edges.py) runs eight programs against PipeWire 1.6.12 on a computer: **64 clicks before, none after**,
and no stream stays awake in a pause. What it can't smooth is silence that a program writes into its own sound, as SDL does
for `SDL_PauseAudioDevice`. Next: the same build, one PSP, one DS game and one port on C, left with the exit chord.

The amplifier is another matter: it comes on within 3.6 ms after the line output in six cold starts on C, because
[h700-codec.patch](../tools/system/h700-codec.patch) took out Linux's wait of 700 ms. Whether that pops, only an ear
can tell.

## Press to sound

From a button to the first changed sample leaving the card's buffer. Before
2026-12-22 nobody had measured it. **Nothing here changes a shipped default.**

### Every buffer on the way

At 48 kHz, from the pinned sources (PipeWire 1.2.8, RetroArch bdba046, SDL
2.30.12, PPSSPP afbc66a, mpv 02254b9, Linux 7.0). Milliseconds.

| Path | The program's own buffer | In the sound process | At the card | Who sets it |
| --- | --- | --- | --- | --- |
| RetroArch, 64 ms (shipped) | 32: rate control keeps half of `audio_latency` waiting before each picture's sound | none, its stream runs in the graph | 10.7, one graph cycle of 512 | `audiolatency`, the [driver patch](../tools/system/bird-pipewire.patch) |
| SDL game that names no size | one callback of 85.3 (4096 frames) | 62.7 in the Pulse server | 21.3 (1024) | SDL's default, then the server from that size |
| SDL game, 2048 frames | 42.7 | 32 | 10.7 (512) | The game |
| SDL game, 1024 frames | 21.3 | 16 | 5.3 (256) | The game, or `SDL_AUDIO_SAMPLES` when it names none |
| PPSSPP | 46 to 63 in its mixer (A, two games), 5.8 a callback (256 at 44.1 kHz) | about 9 | 2.7 (128) | `AudioBufferSize`; the mixer sets its own |
| MPV | 200, plus 21.3 for a stream without a request | none | 21.3 (1024) | `--audio-buffer`. Pause drops it, so it is no delay a person feels |
| DraStic | Unknown, closed. It asks through SDL | As SDL above | As SDL above | Read `node.latency` with `pw-dump` while it runs |

- **The card adds exactly one graph cycle.** PipeWire wakes on its own timer when
  one cycle is left to play. The codec's 1024-frame period and 16 periods add
  nothing. Its DMA driver reports its position in bursts, so PipeWire adds no
  headroom either. USB cards get an extra period and Bluetooth its own buffers
  from PipeWire; no value below touches them.
- **The smallest request wins.** The graph takes the smallest `node.latency` of
  the playing streams, rounded down to a power of two.
- **Priorities.** The graph and the part of a stream that feeds it run at
  real-time 88 and 83. Builds 11 and 12 miss that for RetroArch: PipeWire 1.2's
  plain `client.conf` leaves its thread at normal priority, and the graph waits
  for it. The driver patch now asks for `client-rt.conf`, as the ALSA plugin and
  MPV do (guest, in source, not installed). RetroArch's loop and an SDL game's callback do not, so
  the buffers in the second column are what protects them from a late picture.

### RetroArch below 64 ms

The driver could not go lower safely, for three reasons, all in the patch now.
At 64 ms and above its sizes are the same as before.

1. **One missed refresh was heard.** The graph must take less than the half that
   waits, by one 60 Hz refresh. The patch works the cycle out from that: 256
   frames at 48 ms, 128 at 40. At 36 and below a missed refresh costs a gap.
2. **A picture's sound stopped fitting.** Below about 34 ms a full ring makes the
   game wait. The ring now has room for one more picture, unknown to rate control.
3. **It started empty.** Rate control adds at most 0.5%, so it took seconds to
   reach the half, with a small gap at each late picture. It now starts there with silence.
   At 64 ms it started empty until [the start was changed](#how-a-games-sound-begins): one to three gaps in the first
   five seconds in some guest runs. The new default should fix that too.

### What the guest shows

[press_guest.py](../tools/cloud/press_guest.py), 2026-12-22: the real RetroArch,
SDL and sound process on an emulated A53, snd-dummy as the card, 30 presses at
random moments, then ten seconds of listening. The guest's clock counts
instructions, so the host's load does not matter, but its speed is a model:
at rest four cores share a billion instructions a second, busy is one such core
for the game (3 ms a picture), the sound process, a busy loop and synced card
writes together. **Not device latency.** Includes the wait for the game's next read, 0
to 16.7 ms. Medians move 5 to 8 ms between launches, 17 for SDL's default.

| | Press to sound, ms | Graph cycle, frames | Gaps | Dry, ms | Left, ms |
| --- | --- | ---: | ---: | ---: | ---: |
| RetroArch 64 ms (shipped) | 53.8 (42.9 to 60.2) | 512 | 0 | 0 | 10.42 |
| RetroArch 48 ms | 35.2 (29.6 to 45.6) | 256 | 0 | 0 | 5.23 |
| RetroArch 40 ms | 32.5 (22.5 to 39.6) | 128 | 0 | 0 | 2.52 |
| RetroArch 32 ms | 29.9 (19.5 to 36.3) | 128 | 0 | 0 | 2.45 |
| 48 ms, one refresh missed every ten seconds | 31.5 (16.2 to 45.0) | 256 | 0 | 0 | 5.23 |
| 40 ms, the same | 25.6 (9.1 to 38.0) | 128 | 0 | 0 | 2.51 |
| 32 ms, the same | 25.4 (10.4 to 34.9) | 128 | 3 | 0 | 2.5 |
| 64 ms, busy | 51.3 (40.7 to 61.5) | 512 | 0 | 0 | 8.02 |
| 48 ms, busy | 39.4 (30.7 to 44.8) | 256 | 0 | 0 | 2.85 |
| 48 ms, busy and missing refreshes | 31.7 (17.8 to 47.6) | 256 | 0 | 0 | 2.74 |
| 40 ms, busy | 33.0 (25.5 to 42.6) | 128 | 0 | 0 | -0.11 |
| SDL game, no size named (shipped) | 146.9 (92.3 to 177.3) | 1024 | 0 | 0 | 20.94 |
| SDL game asking for 2048 | 83.4 (59.0 to 103.1) | 512 | 0 | 0 | 10.36 |
| SDL game, `SDL_AUDIO_SAMPLES=1024` | 45.7 (29.5 to 56.9) | 256 | 0 | 0 | 5.11 |
| SDL game, `SDL_AUDIO_SAMPLES=512` | 26.0 (16.3 to 38.2) | 128 | 0 | 0 | 2.38 |
| The same at 1024, busy | 47.7 (28.8 to 58.5) | 256 | 0 | 0 | 1.66 |

"Left" is the least time the card still had to play when a cycle finished. "Dry"
is how long the card had nothing to play. After the sound process was killed and
restarted in play, 48 and 64 ms came back at the same size without gaps.

### Review of the smaller buffers

2026-12-22, same guest, after the priority fix above. PipeWire 1.2.7, two runs each unless
noted. The table above predates that fix.

| | 64 ms | 48 ms |
| --- | ---: | ---: |
| Press to sound, ms | 49.1, 49.4 | 39.2, 39.6 |
| Least left at the card with one busy core, ms | 9.1, 9.0 | 3.7, 3.5 (2.7 before the fix, one run) |
| Lost sound with one refresh missed every two seconds, ms in 18 s | 87, 88 | 87, 88 |
| The same with two refreshes missed | 235, 238 | 236, 238 |
| Lost sound over six missed refreshes every five seconds, as a save state may take | 256, 258 | 259, 259 |

- **48 loses no more than 64.** Both ride out one late refresh. Repeated every two
  seconds neither recovers in between, because rate control wins back half a percent.
- **An SDL game that names its own size keeps it.** 512 and 2048 gave the same sizes with and
  without `SDL_AUDIO_SAMPLES=1024`.
- **Low sample rates get worse.** The value counts frames, so an 11025 Hz game that names no
  size goes from 512 to 1024 frames and from about 80 to 150 ms. 22050 Hz does not change,
  44.1 kHz goes from 82 to 44. A better home is SDL's own default: 21 instead of 46 in
  `GetDefaultSamplesFromFreq` gives 256, 512, 1024 and 1024 frames at 11025, 22050, 44100 and
  48000 Hz. It needs the base rebuilt, and misses games that bring their own SDL.
- **Slow callbacks, as in Box86 games.** A callback that takes 40% of a busy core loses
  nothing at 1024 frames. At 70% both the default and 1024 break up, for about as long in
  total. SDL runs the callback at nice -20. No real Box86 or 32-bit game was tried.
- Not tried: real save states, SD card stalls, DraStic, USB, Bluetooth and HDMI.

**48 ms needs no code of its own any more** (2026-12-24). `audio_latency` is already a setting for each
system, so `gb.audiolatency=48`, or a core's override, is the whole change. It stays 64 everywhere until the trial on light
systems (`late.py sound`, [how](FRAME_LATENCY.md#trial-on-a-unit-check-b6)) has passed.

**First run at 48 ms on C** (build 17, 2026-12-24, Kirby on Game Boy and Yoshi's Island on SNES, two starts each way, speaker muted, 1416 MHz):

| | 64 ms, as installed | 48 ms |
| --- | --- | --- |
| Taken at a time | 512 samples, 10.7 ms | 256 samples, 5.3 ms |
| Waiting at the card, one look a start | 12.7 to 19.0 ms | 5.7 to 9.3 ms |
| Least left at the card | 9.6 to 9.9 ms | 4.2 to 4.8 ms |
| Card dry, sum of four starts | 42.8 ms | 10.6 ms |
| Late pictures in play | 0 | 0 |

No worse than 64, with about half the reserve. The card alone is about 8 ms sooner by these averages. The whole way from a press to the sound
wasn't measured in this run, nor listened to. Still owed before it is switched on for light systems: `press-sound` at both values, also with a busy
handheld, and headphones.

The SDL value for ports waits in [sound-ports.patch](../tools/system/sound-ports.patch), which no build
reads: `git apply tools/system/sound-ports.patch` once it has passed on a unit.

**USB and Bluetooth headsets keep today's buffers**, because 48 ms and 1024 frames are measured on
the handheld's own outputs only. RetroArch looks at the outputs when a game starts its sound and
stays at 64 ms if one of them is a headset (guest: 49.9 ms and 512 frames, as at 64; in `bird-pipewire.patch` since 2026-12-24). A port gets
the SDL value only with no USB sound card and nothing connected over Bluetooth, a pad included. A headset connected
during a game meets the shorter buffer until the next game.

**Left out of the build of December 23, 2026, untried on a unit.** Soulcalibur stalled for up to
114 ms in its intro on A (build 13, PipeWire 1.2.8), so 64 ms is already too little there and 48 can only
break up more. That patch set one value for every core, so it was taken apart. Next step: set 48
only for light systems that hold full speed, such as Game Boy, and run the trial on those. Heavy
systems (Dreamcast, N64) keep 64 or need more.

**Proposed, not shipped:**

| | Today | Proposed | Why not lower |
| --- | --- | --- | --- |
| RetroArch `audiolatency` | 64 | **48** | At 40 the cycle is 2.7 ms, and with one busy core the guest used all of it (dry in one run of two). Try 40 on the unit when `cycle_ms_max` stays under 1 |
| SDL games that name no size | 4096 frames | **`SDL_AUDIO_SAMPLES=1024`** | 512 saves about 20 ms more but leaves the game's callback 8 ms to be late |
| Everything else | | No change | `PULSE_LATENCY_MSEC` would also raise the small buffers of programs that chose well, such as PPSSPP's |

[bird-run.h](../tools/system/bird-run.h) gives the SDL value to ports, the only games it starts that use SDL and may name
no size. A game that names its own size keeps it. Neither is a choice for the configurator: nobody loses by it.
The graph wakes more often in play: 188 times a second, from 94 for RetroArch
and 47 for such an SDL game. Latency comes before battery, but that cost still
needs its reading on the unit.

### Measuring it on a unit

[press-sound.c](../tools/a53/press-sound.c) is lab only and never goes into
SYSTEM. One file makes three programs: the measuring tool, a RetroArch core and
an SDL game. The games play a constant level that changes sign while a button is
held, so there is no tone, only a faint click, and any missing sample shows.
The tool writes the button into the pad's own event node, listens at the
speaker's monitor, finds the monitor's lag with a mark of its own, and prints one JSON line.
It opens no stream that asks for a size, so it does not change what it measures.

The unit needs a RetroArch with today's `bird-pipewire.patch` (smaller blocks and a real-time
sound thread, both after build 13). Rebuild only the 64-bit one and start it from a test folder.

Build all three with the SDK of the build under test:

```sh
cc="$SDK/bin/aarch64-buildroot-linux-gnu-gcc -mcpu=cortex-a53 -O2 -std=gnu11"
$cc tools/a53/press-sound.c $(pkg-config --cflags --libs libpipewire-0.3) -o press-sound
$cc -DPRESS_CORE -shared -fPIC -I RETROARCH/libretro-common/include tools/a53/press-sound.c -o press_sound_libretro.so
$cc -DPRESS_SDL tools/a53/press-sound.c $(pkg-config --cflags --libs sdl2) -o press-sdl
```

On the unit, menu stopped as for a RetroArch trial, a disposable config, volume low:

1. RetroArch: `retroarch -c COPY -L press_sound_libretro.so` with a copy of the
   managed config that has `audio_driver = "pipewire"` and `audio_out_rate =
   "48000"`. Set `audio_latency` to 64, 48 and 40, in the order 64 48 40 40 48 64.
   Beside each run `press-sound --presses 40 --listen 60`.
2. SDL: `press-sdl 48000 0`, then the same with `SDL_AUDIO_SAMPLES=1024`, twice each.
3. Repeat 48 and 1024 with four busy loops and a 200 MB copy to BIRD running, then with
   headphones in.
4. Pass: `gaps` 0, `card_xrun_ms` 0, `least_left_ms` above 1, and a lower median.
   Use games that hold full speed: a game that runs too slowly can count 0 and still sound
   broken (Super Mario 64 on build 12). `quantum` is 256. Reject a setting at the first gap that 64 or the default does not have.
   Without a person, stop here and take the CPU and battery numbers of step 7: that decides the
   speaker. Steps 5 and 6 and headphones need ears.
5. Then a real game for ten minutes each: Gambatte, Snes9x and one Dreamcast or N64 game that
   misses pictures, with `audiolatency=48` (or `gb.audiolatency=48`) in the system
   settings. That line is the per-run switch, no rebuild. Listen in the menu, after
   pause and after fast-forward. One port with no size of its own.
6. A Bluetooth or USB headset at 48: it must sound as it does at 64.
7. CPU time of `pipewire` over a minute at 64 and 48, and battery voltage over ten minutes, ABBA.

## PipeWire 1.6.12

For [two security faults](UPSTREAM_SECURITY_REVIEW.md) PipeWire went from 1.2.8
to 1.6.12 with four patches, and WirePlumber, which only serves Bluetooth
headsets, from 0.5.5 to 0.5.14: 0.5.5 does not compile against it with GCC 14.
bird-audio.c is the same for both. What
else moved:

- `pulse.min.req`, `.frag` and `.quantum` went from 128 to 256 frames upstream.
  A Pulse client that asks for the least delay then waited behind up to 671
  frames instead of 214. `bird.conf` keeps 128.
- `client-rt.conf` no longer exists; every client reads `client.conf`.
- The codec plugin interface is version 16. AAC now encodes at a variable rate,
  so its reference sums in `apps.sh` changed. aptX and LDAC are bit-identical.

Emulated guest, both built from source with GCC 14 and the birdOS session,
December 22, 2026, instruction-counted clock so host load does not count. Not
device latency:

| Median and range, n=3 boots | 1.2.8 | 1.6.12 with our patches |
| --- | ---: | ---: |
| Pulse socket | 329 ms (328–331) | 328 ms (328–329) |
| Speaker is the default output | 367 ms (366–370) | 368 ms (368–368) |
| Process CPU to two seconds after ready | 337 ms (333–337) | 339 ms (338–339) |
| CPU per second of 48 kHz sound | 6.8 ms (6.1–7.0) | 6.9 ms (6.4–7.2) |
| CPU per second of 44.1 kHz sound | 27.0 ms (26.1–28.3) | 28.4 ms (27.8–29.5) |
| Frames waiting at the codec, least delay | 180 (179–181) | 176 (169–199) |
| First sound, Pulse client, n=15 | 101 ms (83–104) | 83 ms (82–103) |
| First sound, ALSA client, n=15 | 78 ms (77–93) | 77 ms (76–92) |
| PSS | 10719 KiB | 10893 KiB |
| Context switches in five idle seconds | 0 | 0 |

**First sound.** Plain 1.6.12 was 4 to 16 ms later. For each new stream the
server cleared four tables of 674 KB, 183 KB in 1.2.8: about 400 page faults
instead of 150, and 27 ms of server CPU instead of 20.
[pipewire-tables.patch](../tools/system/pipewire-tables.patch) sizes them for 16
blocks per buffer instead of 256 and puts the channel limit back to 1.2.8's 64.
A second measurement of 12 starts each gave 75, 89 and 73 ms for an ALSA client
on 1.2.8, plain and patched 1.6.12, and 79, 84 and 79 ms for a Pulse client.

**Libraries nobody used.** The Pulse server linked GLib's settings (GIO, GObject,
GLib and what they need) for a module that is not in `bird.conf`, and D-Bus for a
name on a session bus that does not exist. The realtime module linked D-Bus for
RTKit, which SYSTEM does not have. Pulse's own client library linked D-Bus for the
same two purposes, and it, D-Bus and seatd's library linked libsystemd. A first game that opens early waited while the card read them: about
1.5 MB packed, 60 ms of the card's time at A's 24 MB/s (an estimate, for the build
after 25). GSettings, libsystemd and the Pulse client's D-Bus are configured out in `buildroot.patch`,
[pipewire-no-bus.patch](../tools/system/pipewire-no-bus.patch) takes D-Bus out of the
two modules, and `client.conf` no longer loads it in every client. Bluetooth sound
keeps its D-Bus. Host check on x86: the modules link neither library, the sound
thread still gets realtime priority 88, and the Pulse server answers.

**Memory.** Plain 1.6.12 held 276 KiB more, patched about 170. Half of that is
program code, which the kernel can drop, and half is written memory: larger
nodes and tables. No unused module is behind it. The process also keeps
600 to 800 KiB freed after start-up, on both versions. `malloc_trim` returns it,
but the next first sound then takes about 150 more page faults, so it stays:
latency comes before memory.

A 997 Hz tone recorded from the speaker's monitor is the same on 1.2.8 and
patched 1.6.12: level -6.02 dBFS, noise and distortion -89 dB when resampled
from 44.1 kHz and -92 dB at 48 kHz (the 16-bit limit), no gaps in 1.8 s.

**On A**, December 23, 2026: build 13 with the trial's files mounted over it, order
1.2.8, 1.6.12, 1.6.12, 1.2.8. Built with the pinned SDK.

| | 1.2.8 | 1.6.12 |
| --- | ---: | ---: |
| Speaker back after the switch, n=1 | 1.8 s | 1.4 s |
| Game Boy, start to first sound, median and range, n=6 | 257 ms (246–264) | 253 ms (242–261) |
| PSS 30 s after a switch, n=1 | 8389 KiB | 8591 KiB |
| CPU time in a minute of that game, n=2 | 0.44, 0.46 s | 0.44, 0.47 s |
| Crazy Taxi, 5 minutes, busy cores in the last: gaps | 0 | 0 |
| The same: CPU time, card underrun counter | 4.81 s, 85 ms | 4.86 s, 32 ms |

Then a recorder that counts 2 ms or more of one unchanging value with audible sound beside it,
one 60 s run each, after the first 20 s:

| Breaks a minute, sound lost a minute | 1.2.8 | 1.6.12 |
| --- | ---: | ---: |
| Super Mario 64 with the waiting N64 patches, full speed | 0 | 0 |
| Crazy Taxi, full speed | 2, 18 ms | 2, 11 ms |
| Soulcalibur, fight | 2, 48 ms | 2, 18 ms |
| Soulcalibur from its start | 14 and 15, 1.25 and 1.20 s | 15, 1.19 s |
| Super Mario 64 as shipped, half speed | 1409, 29.9 s | 1351, 29.9 s |

**The choppy sound the owner heard on A that night is the same on both versions.** Super Mario 64 as shipped runs at half
speed, so half its sound is missing. Soulcalibur has short stalls of its own, cause still open. In the first 20 s, while a position loads, both versions
break up, neither always more than the other. In Super Mario 64 at full speed the card's underrun counter
never rose and at least 9.5 and 9.2 ms stayed queued. It rose on 1.2.8 in a silent minute of Kirby.

The saved volume held. MPV, PPSSPP, DraStic and an SDL test program each opened a stream, and
sound worked after switching back. Not settled: memory after longer use (9069 against 9815 KiB, but after
different use, so not comparable), a real port, Bluetooth, and the new version's own log, which was not kept.
The checks owed are item 11.

**First full build with it.** Use new volumes (`BIRD_SOURCE_VOLUME=bird-source-pw1612`, 32-bit adds
`-armhf`) and the full stage list of the source handoff. `base` applies all
three patches without fuzz (the fourth came later). The AAC sums in `apps.sh` were made with Ubuntu's fdk-aac: if only
AAC differs, run the probe twice, check that it repeats and take the new sums. aptX or
LDAC differing is a fault. The 32-bit client library was not built in the cloud.

**Owed: Bluetooth on real units.** It has only played in the guest. Once A and C both run the build, run
[the two-unit check](#two-units) with the after-install checks. If it fails, take 1.6.12 out again.

**To undo it**, revert its one commit on `main` and build in a volume pair other than the 1.6.12 one:

```sh
git revert "$(git log -1 --format=%H --grep='^PipeWire 1.6.12 and WirePlumber 0.5.14' origin/main)"
```

That brings back 1.2.8, its archive locks and the waiting patch. The headset fix (0a39e6b4) and
the 48 ms change are separate commits and stay.

## On C

2026-12-22, build 11 (v0.1.0-alpha.1-i7b90e03) against build 10 (-i394ff33),
which has WirePlumber. Sound was judged from recordings of the speaker's
monitor, not by ear.

| | Build 10 | Build 11 |
| --- | ---: | ---: |
| PSS at the menu, all audio processes | 15,554 KiB | 8,548 KiB |
| CPU since boot, all audio processes | 0.76 s | 0.18 s |
| RetroArch stream, graph and codec rate | 44.1 to 48 kHz | 48 kHz throughout |
| Request a stream makes, 64 ms setting | 705 frames at 44.1 kHz | 768 frames at 48 kHz |
| Launcher handoff to sound, Game Boy | 0.28 to 0.31 s, n=6 | 0.24 to 0.28 s, n=5 warm |
| Counter to usable menu | 1071 ms (1036–1087), n=6 | 1052 ms (1034–1060), n=6 |
| Application contract ready, kernel time | 1560 ms (1560–1580), n=6 | **1750 ms (1740–1760), n=6** |

- **A game can start about 0.19 s later after power-on.** The daemon
  waited for the codec job (0.27 s) and the contract for its socket
  (0.64 s). Before, PipeWire started at 0.06 s beside the codec job. Changed
  in [build 12](#start-up): about 1564 ms, n=6, and the saved volume is set at 1540 ms.
  A game launched 1.6 s after kernel start had the codec at the saved level before
  its first sample in 3 of 3 restarts, read from the mixer, not recorded.
- Clean recordings: Crazy Taxi (40 s, three times), a 32-bit Pulse client,
  ALSA, MPV, `paplay`, the player app and a port under the kiosk. PPSSPP opened
  its stream on a dummy file, without real game sound.
- Volume starts at the saved level. The real volume keys were pressed by a
  person during a test and worked.
- Daemon killed at the menu: back in 1.1 s at the saved volume. Killed during a
  game: the game runs on, silent until it is left, because RetroArch did not
  [reconnect](#if-the-sound-process-dies-in-a-game) in that build. Build 10 was worse: WirePlumber did not come back and there was no
  output at all until a restart.
- The log has one "node 20: ports: Input/output error" per daemon start, when a
  recording first opens the monitor. No effect seen.

## Needs C

- [The crackle](#the-crackle-in-every-game): V-Rally 3 for four minutes, three times,
  with the stream's stops counted. Pass: none.
- First game sound with a game queued before boot.
- Kill `pipewire` during a RetroArch game, playing and in its menu: sound returns
  in about three seconds, no hitch in the picture, the game still quits normally.
- Headphones in and out, during play and with the lid closed.
- Lid close and wake: muted while closed, back at the same level.
- Pause, fast-forward and rewind in RetroArch, and [press to sound](#measuring-it-on-a-unit).
- USB headset plugged in and removed after the idle udevd stop.
- Bluetooth headset, and an HDMI build with a TV.
