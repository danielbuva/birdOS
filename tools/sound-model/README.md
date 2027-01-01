# Who has the speaker, and who muted it?

Three models of the sound around birdOS, checked over every order of events with
[Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** It checks a model of the code, not the code.

- [start.blood](start.blood): the codec can be open once. `bird-click`, the sound service's `aplay`, the service itself,
  and whom the menu's "a game starts" reaches, from the start to the first game and back. Each of the service and
  `bird-chime` may die once and come back, `bird-click` may die too.
  In that model, losing the device before opening it can already end the click process.
  [One separate test](model_tests.blood) counts the 15 orders of moving two mounts during
  four file operations in the native startup experiment. It assumes a working device,
  good settings and successful opens before the moves. Holding just the working directory
  loses access to a device in 12 orders. Also keeping a handle to the device directory for
  both the control and the PCM loses none. The [guest check](../cloud/check-two-lines.py)
  uses a real mount move and the serial device. Neither test can tell whether a press was audible.
- [route.blood](route.blood): sleep and wake while headphones, a headset or a TV come and go, the amplifier's switch
  (`standby-amp`), and the level `bird-chime` keeps for the next start.
- [tv.blood](tv.blood): the TV cable (off): the module's look at the plug, what it tells, and the sound session that follows,
  while a sound plays. The service may die once.

## Result, 2026-12-24 (host, on no handheld)

The code before 8143e0a3 is found: the service ends up without a speaker, or `bird-click` changes the mixer under another's sound.
With it, and the fixes below, nothing is broken: the service always finds the speaker, no music plays over a game,
no output is silent after a wake, headphones and speaker never play together. Every rule left out is found.

| Found | How likely | State |
| --- | --- | --- |
| Asleep on the speaker, a headset connects, wake, the headset goes: the speaker stayed muted until a volume key or the next game. The wake only released the output in use | Switching a headset on before opening the lid is enough | Fixed in `bird-gain`, `test-bird-gain.py` fails on the old one |
| Menu sounds on, asleep within 8 s of a press, then switched off by the timer: `bird-chime` had kept the muted level, so the next start's first clicks were silent | Likely with clicks on | Fixed in `bird-chime`, by reading: no host test, it needs the codec |
| TV cable: more device events than the session's socket holds, the TV's own among them. Sound stayed on the old side until the next plug | Rare: a stalled service and hundreds of events | Fixed in `bird-audio.c`: it reads after an overflow. `check-audio.sh` fails on the old one |
| An output that refused a stream's links five times (a TV, a headset): that game stayed silent also on the speaker, until it ended | Rare | Fixed in `bird-audio.c`. Tried in the guest with a link made to fail |
| Menu music on, a game chosen in the few milliseconds in which `bird-chime` starts: it missed the word and played on over the game | Rare | Fixed in `bird-chime`: it looks again after a second |

**The small player** ([apps/player](../../apps/player/README.md), off) opens the codec itself, after `bird-gain release`. A sound service
that died during its game found the codec taken and had no speaker until the next start. Since 2026-12-24 the player holds
`/run/bird-player.sound` locked beside the codec, and a new service waits for that. Standby holds the other side of that lock until the foreground freeze. A missed request keeps the game running until the retry succeeds or the lid opens. The game menu also listens for a request. The service model covers routing and mute state. The competing locks and missed requests are checked in the Linux fixtures `test-bird-standby-awake.py` and `test-app-player.py`.

Run it like the [others](../power-model/README.md#run-it). A second on four cores.

## Assumed or left out

- **Time.** `bird-click` lets go after 8 s at the latest, a menu that is leaving is gone within a second.
- Each wake, sleep and change of route is one step. Bluetooth itself, volume keys during a wake and the TV's own mute are not in it.
- `bird-init` ends the whole group of a service that died before it starts it again, so no old `aplay` is left.
- `tv.blood`: a switch of the display that fails is not in it, nor whether a TV takes the signal. What a new panel mode does in the middle
  of a plug is put right by the module's next look, two seconds at most (`check-tv.py`). The lid and the button are in the power model.
- A headset and a TV are one kind of output in `route.blood`. Standby with an app that plays on mutes later, as one step.
