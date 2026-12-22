# One audio process

State: **installed on C** in build 11, where it replaced WirePlumber and
pipewire-pulse ([results](#on-c)). The [start-up](#start-up) change in build 12
is in the integrated development build, tested on the host and in an emulated
guest only.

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
| Follow a TV | An attached TV outranks the codec; unplugged, the codec returns. The connector decides ([HDMI](HDMI.md#sound-the-audio-session)) |
| Connect streams | Named target or default, moved when either changes |
| Close idle devices | Five seconds after the last sound, as WirePlumber did |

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
- A stream that starts before any card waits for one.
- A stream that asked not to be moved stays silent if its output disappears.
- Local clients get full access. There are no sandboxed clients to restrict.

Costs to accept: a crash in the Pulse server now restarts all audio, not only
Pulse clients. The Pulse code also runs in the daemon, so its security fixes
matter more. The [idle memory notes](IDLE_MEMORY.md) judged that move alone not
worth its 0.6 MB. It is separable: drop `protocol-pulse` from `bird.conf` and
keep `pipewire-pulse` running, and the WirePlumber saving stays.

## Guest results

[audio_guest.py](../tools/cloud/audio_guest.py) boots Ubuntu's arm64 PipeWire
1.2.7 and WirePlumber 0.5.8 on an emulated Cortex-A53 with a dummy card
carrying the codec's controls. SYSTEM has PipeWire 1.2.8 and WirePlumber
0.5.5. The WirePlumber arm includes the day's [trim](IDLE_MEMORY.md). No D-Bus, warm page cache, December 21, 2026, n=3 boots, first sound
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

## The switch in bird-init

1. `pipewire` runs
   `/bin/sh -c "mkdir -p /var/run/0-runtime-dir/pulse && exec /usr/bin/pipewire -c bird.conf"`
   with the codec's job in front of it ([start-up](#start-up)), `.after =
   "bird-mounts bird-dev"` and `.ready_path =
   "/var/run/0-runtime-dir/pulse/native"`.
2. `wireplumber`, `pipewire-pulse` and `bird-codec` are gone. `bird-check`
   waits for `pipewire`. `rocknix-autostart` does not.
3. `wireplumber-bluetooth` follows `bluetooth pipewire`. Bluetooth cards keep
   the profile their device picks; the module picks profiles only for ALSA
   cards, so a headset's profile is a [C check](#needs-c).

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

Play-time buffer sizes are not set here. PipeWire's defaults apply as before;
drop-ins for this daemon go in `bird.conf.d`.

## Start-up

Powering the codec up takes 0.27 s on C and holds its PCM, which the probe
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
   starts and waits for `pipewire` itself (`bird-run.h`), and the boot volume
   worker waits for the server and then the speaker.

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

- After the [start-up](#start-up) change, n=6 boots against build 11: kernel
  time of the application contract (1750 ms, 1560 before it), the Pulse socket,
  the `boot volume applied` line and the usable menu. One `pipewire` process,
  no leftover `aplay`, no `boot-volume` failure in the boot log.
- First game sound with a game queued before boot.
- Kill `pipewire` during a RetroArch game, playing and in its menu: sound returns
  in about three seconds, no hitch in the picture, the game still quits normally.
- Headphones in and out, during play and with the lid closed.
- Lid close and wake: muted while closed, back at the same level.
- Pause, fast-forward and rewind in RetroArch, and button to sound.
- USB headset plugged in and removed after the idle udevd stop.
- Bluetooth headset, and an HDMI build with a TV.
