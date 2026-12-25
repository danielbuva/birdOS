# One press, from the button to the picture and the sound

Every stage a press goes through, what each costs, and what can go, best first. 2026-12-24.
The details stay with their subject: [frame latency](FRAME_LATENCY.md), [input](INPUT_LATENCY.md),
[sound](AUDIO_SESSION.md#press-to-sound).
**Device** was measured on the unit named, **guest** in the emulator, **model** is calculated,
**estimate** is a guess with a reason. Milliseconds, medians.

## The picture

A press waits for the game to look at the buttons, and the finished picture waits for the screen. The
rest is small.

| Stage | Menu | RetroArch, two images (six light systems) | RetroArch, three images (all others) | Through the kiosk (DS, PSP, ports) |
| --- | ---: | ---: | ---: | ---: |
| Contact to interrupt (estimate) | 0.05 | 0.05 | 0.05 | 0.05 |
| Pad driver (guest) | 0.3 | 0.3 | 0.3 | 0.3 |
| A stick instead of a button (guest) | not read | 3.2 | 3.2 | 3.2 |
| Wait until the game reads (model, 0 to 16.7) | none | 8.3 | 8.3 | 8.3 |
| Emulator, drawing and waiting for the screen | 3.2 (device, C) | 16.7, of which a Game Boy works about 3 | 33.3 | DS 26 to 32, PSP about 125 (device, A, less the wait above) |
| Window system to the start of the picture | none | none | none | 18 to 33 (device, A) |
| Until the light reaches the middle of the screen (model) | 8.3 | 8.3 | 8.3 | 8.3 |
| The liquid crystal itself | unknown | unknown | unknown | unknown |
| **To the middle of the screen, added up** | **about 12** | **about 34** | **about 50** | **DS 60 to 80, PSP about 165** |
| Checked: press to the picture's start | 3.2 to pixels written (C) | 23 to 26 (B) | 35 to 42 (B) | DS 34 to 40, PSP about 135, to the hand-over (A) |

A game adds its own delay on top: most answer in the next picture or the one after, 16.7 to 33. Slow
systems add their missed pictures: Super Mario 64 took 93, Soulcalibur 62, Crazy Taxi 44 (device, B,
build 12).

## The sound

| Stage | RetroArch | A port that names no buffer size |
| --- | ---: | ---: |
| Button, driver and the wait for the read | 8.7 | 8.7, less if it reads more often |
| Emulator makes the picture's sound (estimate) | 2 to 5 | small |
| Waits in the program | 32 | up to 85, one SDL callback |
| Waits in the sound process | none | 63 |
| Waits at the codec | 10.7 | 21 |
| **To the codec** | **53 to 54 (device, B)** | **129 to 130 (device, B)** |
| Amplifier and speaker | unknown, a fraction of 1 | the same |

PSP adds 38 fixed in PPSSPP's own resampler (source). The two waits that matter are again queues, held in
case a picture comes late.

## What can go, best first

Ranked by the time saved times how many games have it. Nothing here is on in a build. Every change waits for its trial
on a unit.

| | Change | Saves | State |
| --- | --- | --- | --- |
| 1 | [The queue that shrinks](FRAME_LATENCY.md#the-queue-that-shrinks): the spare third image goes away while a game keeps up, for every RetroArch system that has it today | 9 to 17 (model). A fixed short queue gave 13 to 16 on a GBA and a PlayStation game (device, C) | **Written**, off. Trial `late.py shrink`, needs a RetroArch built after today |
| 2 | [Late reading](FRAME_LATENCY.md#late-reading): the game looks at the buttons just before it must | about 10 on light systems, 4 on middling ones (model). **2 to 5 in the first run (device, C)**, which pressed too early in the game. RetroArch's own cruder one took Kirby from 23.7 to 13.5 (device, B) | **Written**, off. Trial `late.py late`, build 17 is enough |
| 3 | [1,024 samples for ports](AUDIO_SESSION.md#review-of-the-smaller-buffers) that name no sound buffer | about 85 of 130, sound only (guest) | **Written**, [sound-ports.patch](../tools/system/sound-ports.patch) |
| 4 | [48 ms of sound for light systems](AUDIO_SESSION.md#review-of-the-smaller-buffers) | 10 to 18, sound only (guest). First run held on C, the press to the sound not measured yet | **Written**, one setting per system. Trial `late.py sound`, build 17 is enough |
| 5 | [One picture calculated ahead](RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames) hides a picture of the game's own delay | 16.7 (model) | In RetroArch. Only the five exact cores. Trial `late.py hidden` |
| 6 | PPSSPP: [its frames in flight](https://www.ppsspp.org/docs/settings/graphics/) ("Buffer graphics commands") and the 38 ms resampler | up to a picture or two, and part of the 38 (estimate) | Proposed to the gaming thread. It can cost speed, and PSP's speed comes first |
| 7 | Kiosk: [the program's own picture on the panel](FRAME_PATH.md#the-kiosk-change), then its [wait](FRAME_LATENCY.md#the-kiosk-that-waits-only-while-it-helps-a-build-13) for games with a steady rate | a copy, then up to 16.7 (device with a test program, no clear gain in two real games) | Written, check B14 first |
| 8 | [120 Hz](DISPLAY_REFRESH_PROPOSAL.md) | 4 in the middle, 8 on the last line (model) | Only if the panel takes it |
| 9 | [A stick read twice as often while held](INPUT_LATENCY.md#sticks) | 1.6, at worst 3 (guest) | **Written**, [h700-sticks-between.patch](../tools/system/h700-sticks-between.patch), needs a kernel |

- **1 and 2 add up:** with both, a light system goes from 41.6 to 15.0 to the start of the picture, one that
  almost fills the frame to 27 (model).
- **Nothing left to win:** the button driver, the event queue and RetroArch's own work (0.1 ms a picture).
- **Drawing just ahead of the screen** is the only idea that beats 2: by 0.9 to 3.5 ms with a flip and 2.3 to 4.7
  with a copy, on five cores in our own player (model, [the study](AHEAD_OF_LIGHT.md), 2026-12-25). Its lab ran on a
  computer and a kit for a unit is ready. dani parked building it.

What others do: [GNOME's window system](https://gitlab.gnome.org/GNOME/mutter/-/merge_requests/1441) adds a third
image only while the last picture was late, which gave the idea for 1. No code was taken. RetroArch has a fixed
number of images and an automatic delay that [guesses where ours can know](FRAME_LATENCY.md#late-reading).

## The film that would settle the total

**Not asked for yet.** It answers what no log can: the liquid crystal, the amplifier, and whether the sums
above are right. Best after the trials, so that one session shows before and after. About 25 minutes.

Set up:

- Handheld taped flat on a table, screen at full brightness, volume at half, Wi-Fi off, 1416 MHz mode.
- Phone on a tripod above it, 240 frames a second, exposure and focus locked. Screen and buttons fill
  the picture, and the screen's long side runs along the phone's long side in every take.
- A steady lamp, no daylight, a quiet room: the phone's microphone hears the button's click and the
  game's sound, which times the sound far better than pictures can.

Each take: 20 firm presses with a fingertip, about one a second, **unevenly**, so that they meet the screen at
every moment.

| Take | Press | Watch and hear |
| --- | --- | --- |
| 1 | D-pad down in the menu | The marked row moves |
| 2 | START in a Game Boy game, at a place where the picture stands still when paused | Pause sign and its sound |
| 3 | The same in a SNES game | The same |
| 4 | The same in a GBA and a PlayStation game | The same |
| 5 | START in a DS and a PSP game | The same |
| 6 | Takes 2 to 4 again with the changes that passed | The same |
| 7 | Takes 2 to 5 with PaperPlane on a card of its own, same games and places | The same |

Send the original files. [film.py](CFW_BENCHMARK.md#reading-a-film) reads them: `click` for the press, `change` on
a patch in the middle of the screen for the picture. A frame is 4.2 ms, and 20 uneven presses bring the median to about 1 to 2.
The click is heard a little after the contact closes, the same in every take, so differences are
exact and totals up to a few ms short. The game's sound is read from the sound track with
`ffmpeg` and a threshold.
