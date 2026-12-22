# One audio process

State: **integrated development build**, host and emulated guest only.
bird-init's table starts it in place of WirePlumber and pipewire-pulse
([the switch](#the-switch-in-bird-init)). Installed units still run all three
until a build with it is installed; the [C checks](#needs-c) decide that.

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
   with `.after = "bird-mounts bird-codec"` and `.ready_path =
   "/var/run/0-runtime-dir/pulse/native"`. It follows the codec job,
   because probing the card collides with the PCM that job holds open.
2. `wireplumber` and `pipewire-pulse` are gone. `rocknix-autostart` and
   `bird-check` wait for `pipewire`.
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

## Needs C

- SYSTEM build with the pinned SDK (needs Docker, so not run in the cloud).
- Boot timing, CPU and PSS against the present build, cold, with ranges. Check
  the application contract, since it waits for the Pulse socket.
- Speaker audible at the saved volume, volume buttons, first game sound with a
  game queued before boot.
- Headphones in and out, during play and with the lid closed.
- Lid close and wake: muted while closed, back at the same level.
- RetroArch, MPV, one kiosk port and a 32-bit Pulse client.
- USB headset plugged in and removed after the idle udevd stop.
- Bluetooth headset, and an HDMI build with a TV.
