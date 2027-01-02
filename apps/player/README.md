# bird-play, the small game player

A player of our own for the light consoles: Game Boy, Color and Advance, NES, SNES, Mega Drive, Master System, Game Gear
and SG-1000. It runs the same emulator cores as RetroArch, draws straight to the display and plays straight into the
sound chip. **It is off.** Since 2026-12-25 it has run on a handheld ([results](#results-on-a-handheld-2026-12-25)). RetroArch stays the default.

Why: the first game after power-on. RetroArch, Mesa and the sound client have to come off the card first
([study](../../docs/GAME_LAUNCH.md#the-first-game-after-power-on)). It is also the first piece of
[how birdOS plays games](../../docs/PLAYING_GAMES.md), with whole pictures and no drawing ahead of the light.

## Turning it on

An empty file `Bird/dev/small-player` on the card, from a build that has `/usr/bin/bird-play`. `late` in it reads the
buttons as late as the core allows (`bird-pace.h`), `log` writes every message, late picture and sound break to
`/var/log/exec.log`. Without the file nothing changes: `bird-scope` starts RetroArch, and `bird-ready` reads its files.

`bird-play --fit PLATFORM CORE GAME SAVES STATES` only says whether it would play this game, and if not, why.

## How it works

| File | What it does |
| --- | --- |
| `bird-play.c` | Start, loop, hold button, in-game menu, the end |
| `play-fit.h` | Reads the settings RetroArch would get. At the first one it can't honor it becomes RetroArch, with the same arguments, before anything was opened or written |
| `play-core.h` | The core: loading, options (the same `.opt` files), games in a `.zip` |
| `play-saves.h` | Battery files, states, slots, undo. It compiles the files RetroArch gets as patches (`bird-save.h`, `bird-pair.h`, `bird-kept.h`, `bird-slots.h`, `bird-handover.h`, `bird-resume.h`), so there is one save code and one set of guarantees ([saves](../../tools/save-model/README.md)) |
| `play-screen.h` | The kernel's display calls. Two pictures, for GBA three. RetroArch's picture size, refresh rates and pacing (`bird-pace.h`) |
| `play-sound.h` | 48 kHz, 53 ms at most and about 27 as a rule. RetroArch's resampler settings and 0.5% rate control |
| `play-pad.h` | The built-in buttons, sticks and motor |
| `play-libretro.h` | The part of libretro.h it uses (MIT). `check-libretro.c` compares it with the whole one |

For a game inside a ZIP, the handheld build uses the same static libdeflate library as RetroArch's
state reader. The player checks the game's size and CRC, including for an uncompressed entry.
On a host, set `BIRD_LIBDEFLATE` to the directory holding `libdeflate.h` and `libdeflate.a` to
build with it and run `./run-host-tests.sh player-archive` with both readers. Without it, host
builds and the test use zlib.

- **The exit chord, sleep, volume, profiles and play time** work outside the player, as before. Volume is the sound chip's own.
- **The sound chip has one user at a time.** The player starts without waiting for PipeWire. Once that has set the volume,
  `bird-gain release` makes it let go, and the player opens the chip. The next program that plays gets it back. An alarm and
  a sleep tell the player to let go first (`BIRD_SOUND_AWAY`), even in the menu or guide.
  The player needs an exclusive lock on `/run/bird-player.sound`. A sound service that restarts
  waits for that lock. Standby holds a shared lock until the freeze request finishes. The player
  checks the freeze record too, in case its sound thread still gets a turn before it stops.
- **The first sound.** The codec thread builds the filter before it makes the open descriptor visible.
  While it waits, the converter's existing input space holds up to two thirds of the hardware buffer.
  Those samples replace the usual leading silence. One full period must be queued before playback can
  start. A late service cannot leave an accumulating delay. Pausing, stopping and changing sample rate
  clear the old input. The log's first sound time marks the codec opening. To test actual output,
  [the sample test](../../tools/system/check-player-sound.c) checks both channels after conversion,
  including a short write, a dry buffer and a slow handoff.
- **A battery save** goes to the card while the game runs. Every ten seconds the player checks for changes. Once it sees one, it checks again
  after 60 pictures and writes when the game has left the save alone. RetroArch checks a second later and waits for at least 45 frames of play.
  After eight seconds in the menu the player can publish a snapshot without waiting for more pictures. RetroArch does the same
  after eight checks without a frame. Both first sync the prior cartridge file in a [pause slot](../../docs/DATA_V1.md#what-a-game-keeps-to-go-back-to), independent of the saves from loads.
  A failed copy blocks replacement and is retried. The clock and the game save are checked separately.
  A game can keep changing a counter forever. From the sixth extra check, the writer tracks which areas changed in a 128-byte table.
  From the eighth, it can write when all changes are in areas already seen. A slow save moving through new sectors gets more time.
  A core gives no general signal that a save is finished, so this cannot catch every partial write.
  If the card refuses a save, the player says so once, tries again, and says when it is stored.
  A slot load stops the writer. If the card refuses the current save, the load stops too. The writer tries again without waiting for the game to change it.
- **ALL SETTINGS** in the in-game menu saves this moment, starts RetroArch and goes on there, with its menu open
  (`BIRD_ALL_SETTINGS`, [`bird-menu.h`](../../tools/system/bird-menu.h)).
  Before the game is closed for this, the card has to take as many bytes as its state needs. On a full card the game stays in the
  player and says so.
- **A pad, a headset or a TV that comes during a game** does the same without the menu. The kernel's own messages say so: one look
  a picture that finds nothing. A size chosen under PERFORMANCE goes there too, because the display counts what RetroArch does.
- **The panel** reads complete pictures from display memory. The processor converts each source line once
  and reuses it for every matching screen line. [Horizontal placement](play-row.h) follows the same pixel centers
  after zoom or clipping. On ARM64 it repeats whole pixels in groups or gathers eight at once using NEON.
  The scalar path handles shrinking and partial groups. The [row test](../../kernel/rocknix/tests/test-player-row.py)
  compares the resulting pixels with the geometric rule.
- **A bezel** is drawn once into the black around the picture, by the drawing half of [`bird-frame.h`](../../tools/system/bird-frame.h).
  After the first two pictures it costs nothing, and it needs no plane of the display engine. **Zoom** draws a part of the picture larger.
- What somebody chose for one game (a bezel, the performance display) counts for that game, read by the same code as in RetroArch.

## What it lacks

These start RetroArch instead, by themselves:

- rewind, run-ahead, smoothing, shaders, filters, scanlines, LCD grid, whole-number scaling, rotation, frames per second
- achievements, clips, netplay, kept songs, the performance display, the last-time film
- a TV, Bluetooth, USB sound, a second pad, own shortcuts or button settings
- settings or buttons of its own for this game, folder or core, `.7z` files, a `.zip` with several games
- a core that faults while opening its library, reporting its version or loading the game. The player hands over
  before it opens the saves. A fault during play never starts a second session

These are missing or different in play:

- All settings, and what is connected during a game, are a restart away: about as long as a RetroArch start, and only with
  automatic saving on. Cheats are there only.
- The sound chip belongs to the game: the menu's own sounds, or a second program's, wait until it ends.
- RetroArch's own play-time log and history are not written. birdOS keeps its own.
- The processor draws each picture, 1.4 MB, where RetroArch uses the GPU. What that costs in battery is not known.
- On a slow moment the sound has at most 53 ms, RetroArch 64 and PipeWire behind it. Breaks have to be counted on a handheld.

## Results on a handheld, 2026-12-25

One unit, build 20, laid over RetroArch with [trial.sh](trial.sh). Medians in ms from the press of A in the menu, ten starts in memory, three of
the others. RetroArch behind the slash.

| | First buffer | Picture | Sound |
| --- | --- | --- | --- |
| Game Boy, in memory | 46/83 | 46/151 | 82/137 |
| Game Boy, first game after a start | 70/177 | 70/293 | 110/254 |
| Game Boy, nothing in memory | 146/520 | 146/720 | 181/675 |
| SNES, in memory | 74/109 | 1442/1544 | 98/158 |
| SNES, first game after a start | 209/286 | 1575/1786 | 200/364 |
| SNES, nothing in memory | 274/623 | 1640/2206 | 275/767 |

The SNES game shows a dark start of its own first. The counting games on six cores, ten seconds each and RetroArch and this player by
turns: 52 of 52 rounds whole, no save lost or older. Late pictures, sound breaks, delay of a press, sleep and battery are not measured yet.

## Results on a computer, 2026-12-24

**Host** (x86, [check-player.py](../../tools/system/check-player.py), a counting game on each core, against birdOS's RetroArch):

- Gambatte, mGBA, Nestopia, Snes9x, Genesis Plus GX and Gearsystem: after 240 pictures the battery file and state are the same
  bytes as RetroArch's. A game goes on four times each way. A slot opens on both sides.
- Killed in play, ended three times during a save, a torn state, an unreadable battery file and a card that takes nothing: each
  ends as with RetroArch, with nothing lost.
- Instructions from start to end with two pictures, without drivers: Game Boy 16.8 million against 35.8, NES 25.6 against 29.2 (most
  is the core). For each picture after that about the same: 1,614,000 against 1,641,000 on Game Boy.

**Files a cold start needs** (arm64 build with Ubuntu's compiler, packed as SYSTEM is), next to
[33.0 MB, 10.6 MB packed](../../docs/GAME_LAUNCH.md#what-the-unpacking-holds-c) for RetroArch on Game Boy:

| Core | Player, core and C++ library | Packed |
| --- | ---: | ---: |
| Gambatte | 4.4 MB | 1.0 MB |
| mGBA | 3.7 MB | 0.5 MB |
| Nestopia, Snes9x | 6 MB | 1.4 MB |
| Gearsystem | 4.2 MB | 1.0 MB |

**Guest** ([guest/run.py](guest/run.py), a whole arm64 machine with a real kernel's display, sound and input). Eight seconds of
refreshes filmed one by one, on a game whose picture is its count:

- SNES and Master System: in 480 refreshes no picture was left out and none came back. SNES showed 3 to 11 twice, Master System 11 to 61, because the emulated processor
  was late. Game Boy: none twice, none out of step (its count shows only four shades). On GBA with three pictures the camera
  sees a picture as soon as it is queued, so it can only say that none came back.
- The first picture and the open sound chip, a slot saved and loaded by buttons, the in-game menu's panel over the game and
  silence meanwhile, an alarm that takes the sound, the way to RetroArch, and the menu's picture afterward: all as meant.
- Found there and mended: with a game that doesn't read the buttons, the hold button did nothing.

**Trying it without installing:** [trial.sh](trial.sh) builds the program and lays it over RetroArch until a restart.

An emulated machine says nothing about time. **What it must show on C** is in HANDHELD_CHECKS.

## What others do

Read on 2026-12-24 for ideas. No code was taken.

| Player | License | How it plays |
| --- | --- | --- |
| minarch in [NextUI](https://github.com/LoveRetro/NextUI) | PolyForm Noncommercial | Not usable in GPL code, not read closely |
| minarch in [MinUI](https://github.com/shauninman/MinUI) | none given, so ideas only | One SDL file. Writes the battery file over the old one, then `sync()`. States without a container. Nearest-neighbor sound, waits in steps of 1 ms. The core can run on its own thread |
| [picoarch](https://github.com/shauninman/picoarch) | GPL, LGPL or MAME | SDL, the same way to save |
| [nanoarch](https://github.com/heuripedes/nanoarch) | BSD-like | 600 lines, OpenGL and ALSA, no saves |
| [ludo](https://github.com/libretro/ludo) | GPL-3.0 | Go and OpenGL, a desktop program |
| [minir](https://github.com/Alcaro/minir) | permissive | Desktop |

None replaces a save safely, shares states with RetroArch or shows pictures without SDL or a GPU library. So what was reused is
our own: the save code, the pacing, the settings reader and RetroArch's formulas.

## Tests

```sh
./run-host-tests.sh app-player          # a made-up core: which games it takes, saves, becoming RetroArch
tools/system/check-player.py --retroarch RETROARCH --cores DIR     # both ways with RetroArch, one core in about 20 s
apps/player/guest/run.py --kernel DIR --cores DIR CORE...           # the emulated machine, about 40 s each
```

License: GPL-3.0-or-later, because it contains code that follows RetroArch's.
