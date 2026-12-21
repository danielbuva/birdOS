# One audio process

State: **experiment**, checked in an emulated guest. SYSTEM will carry the
module and its config, but nothing starts them until [bird-init's table
changes](#hooks-for-bird-init). Every unit still runs PipeWire, WirePlumber
and pipewire-pulse.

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
0.5.5. The WirePlumber arm predates the [0.8 MB trim](IDLE_MEMORY.md) of the same
day. No D-Bus, warm page cache, December 21, 2026, n=3 boots, first sound
n=15. Median and range. Emulated times show direction only.

| | WirePlumber | birdOS |
| --- | ---: | ---: |
| Speaker is the default output | 2772 ms (2639–3422) | 1332 ms (1209–1488) |
| Pulse socket exists | 825 ms (748–1009) | 989 ms (892–1003) |
| CPU until two seconds after ready | 3790 ms (3630–4770) | 1060 ms (900–1090) |
| PSS, all audio processes | 22360 KiB (22345–22400) | 10986 KiB (10978–10986) |
| Private memory | 15252 KiB (15240–15292) | 10516 KiB (10512–10516) |
| Context switches in five idle seconds | 0 | 0 |
| First sound, Pulse client | 806 ms (586–1182) | 740 ms (589–879) |
| First sound, ALSA client | 959 ms (767–1234) | 794 ms (602–1052) |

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

## Hooks for bird-init

One change to `bird-init.h`, owned by the supervisor work:

1. `pipewire` runs
   `/bin/sh -c "mkdir -p /var/run/0-runtime-dir/pulse && exec /usr/bin/pipewire -c bird.conf"`
   with `.after = "bird-mounts bird-codec"` and `.ready_path =
   "/var/run/0-runtime-dir/pulse/native"`. It must follow the codec job,
   because probing the card collides with the PCM that job holds open.
2. Remove `wireplumber` and `pipewire-pulse`. `rocknix-autostart` and
   `bird-check` wait for `pipewire` instead.
3. Replace `bird-audio-bus`, which restarts WirePlumber, with an on-demand
   `wireplumber -p bluetooth` after `bluetooth`, using `PW_ENV`.
   `bluetooth-agent` follows it.

Point 3 also looks like a repair. `audio.sh` disables Bluetooth in the main
WirePlumber profile, and the table has no `bluetooth` instance, so by reading
the source a headset gets no audio under bird-init today. Not confirmed on a
device. The instance probably also needs `policy.device.profile`, since the
module does not pick profiles for Bluetooth cards.

These name the old services and change in the same commit:
`run-content.sh`, `bird-volume.sh`, `mount-storage.sh` (codec unit order),
`capture-boot-state.sh`, `bird-run.h`, `check-system.py`, `check-run.py` and
`trial.py`. Then `audio.sh` keeps the codec profile and the Bluetooth profile
only, WirePlumber's files leave `system-boot-order.txt`, and the module and
`bird.conf` join it.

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
