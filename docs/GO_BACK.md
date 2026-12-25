# Go back to any second

Pick any second of the current session in an older console and play on from there.

State (2026-12-25): **a study.** The first question is answered on a computer: yes, a moment comes back exactly in a
running emulator, on every console tried, with a few kinds of game to refuse. The recorder is written and tested by itself. It isn't connected to RetroArch, there is no screen for
it, and it is in no build and on no unit. It waits until earlier features have been tried on a handheld.

## How it works

The recorder ([bird-back.h](../tools/system/bird-back.h)) keeps the buttons of every frame, the wall clock when a
cartridge reads it, and the whole machine every 5 seconds. To show a moment it loads the state before it and plays the
buttons again.

**It proves every moment before it offers it.** What is played again goes on to the next stored state, and must reach
that one byte for byte, battery memory included. If it doesn't, nothing in that stretch is offered.
A difference that disappears before the next state would be missed. That is why the cores have to be exact too.

## The answer

An earlier test found that sound differs in a running emulator and that one long Game Boy replay went wrong. That was
with a Python package's cores. With the cores as birdOS patches them, a session is exact, with these exceptions:

| Where | What differed | Now |
| --- | --- | --- |
| Game Boy Advance | mGBA forgets some things in every state: where the old sound channels stood in a wave, the transfers to the sound queue, and what it had learned of the game's waiting loop. After a load it also held up the first writes to picture memory, and lost the speed a game had set for the work memory. In 9 of 82 games the game itself then ran differently | Mended by [mgba-rest.patch](../tools/system/mgba-rest.patch), whose switch in the recipe is [off until build 22](#the-repair-alone). **Without it, refuse the console.** A state grows by 532 bytes. Older states load |
| Game Boy, NES | Rapid fire (X, Y) counts frames outside the state | No state is taken while such a button is held |
| Mega Drive | A battery's size changes while the game writes to it | The recorder leaves room and keeps the size |
| Mega Drive, some others | The first pictures after power-on | The first state is taken a second into the game |
| Any | Skipping the drawing while a moment is worked out changes some Mega Drive states | Everything is drawn, only not shown |

**Refuse:** Master System games in Genesis Plus GX, which aren't exact (birdOS uses Gearsystem for them). The proof refuses
such games by itself. SNES games with streamed sound (MSU-1, an `.msu` file beside the game) have to be refused **by name**: a byte of the
stream comes back wrong and heals, and the proof missed it in all 6 programs tried. Also Game Boy games in mGBA, whose one
test program came back wrong: that is Super Game Boy, and Game Boy when somebody picks mGBA over Gambatte. And every core
that isn't in the table below, PicoDrive for example.
Also netplay, run-ahead, cheats, and achievements in hardcore mode. Loading a state, a reset or a
changed option starts a new stretch, and both sides of it can still be reached.

### What was run

About 15 seconds of play, walked through twice, on a computer. The Game Boy Advance games were played four times with other buttons:

| Console | Core | Free games that run, all exact | Test programs, exact |
| --- | --- | --- | --- |
| Game Boy, Color | Gambatte | 76 of 76 | - |
| NES | Nestopia | 82 of 82 | 287 of 289 |
| Mega Drive | Genesis Plus GX | 62 of 62 | - |
| Master System, Game Gear | Gearsystem | 58 of 58 | - |
| SNES | Snes9x | 14 of 14, one with a clock chip | 156 of 173 |
| Game Boy Advance | mGBA with the patch | 82 of 82 | 104 of 104 |
| PC Engine | Beetle PCE Fast | our own cartridge | - |

- In 3 to 7 of the 82 Game Boy Advance games the proof refused one stretch near the start. The looked-at ones use their save
  memory there for the first time, and only then does mGBA find out which kind the game has.
- The two NES programs stop the recorder: Nestopia measures the size of a state once, and one 11-byte piece can appear later. Nothing is
  offered then.
- Six of the 17 SNES programs are the streamed sound above. The other 11 have wide or interlaced pictures: the machine is
  exact, but the still picture of a moment right at a stored state can show old lines.
- One Master System file, `bacachase.sms`, ends Gearsystem in its first picture, with or without the recorder ([why](ALPHA.md#known-problems)).

[check-back.c](../tools/system/check-back.c) plays with random buttons and a clock that ticks, writes down each frame,
walks back through every second and forward again, goes to a moment, plays on, and returns to what was given up.
Each offered moment has to equal the frame that was played, state, battery and picture. CI runs it with a small core of its own,
which can also forget something on purpose.
No commercial game was tried. The homebrew has no PC Engine games, so only our own test cartridge speaks for that one.

## What it would cost

Nothing here was measured on a handheld. Times are from a PC core, and a Cortex-A53 is several times slower.

| Price | In play | While choosing |
| --- | --- | --- |
| Button to picture | None intended. A state is only taken in time the frame has left over, never forced. Its copy pushes game data out of the cache, so the next frame could take longer, and late pad reading would then read earlier. **C has to measure that** | - |
| Main thread | A comparison for each pad read. A state every 5 s: typically 0.02 ms (Game Boy, NES, Master System), 0.1 ms (Mega Drive), 0.3 ms (GBA), 0.4 ms (SNES) on a busy PC | Up to 8 ms at a time |
| Another core | Hash and pack a state every 5 s: 0.2 to 6 ms on an idle PC, at the lowest priority | Unpack one |
| Memory | At most 16 MB for states, 8 bytes for each change of a button, and two raw states (0.1 to 2.2 MB) | Up to 16 MB more, given back |
| Card | Nothing | One state, if the game was saved after the chosen moment |
| Battery | Not measured. Less than a thousandth of a core's time on a PC | - |
| Start, exit, power off | Nothing. It starts later, and is thrown away at the end | - |

When 16 MB are full, older states are thinned to one in 10, 30 and then 60 seconds. Every second can still be reached, with a
longer wait: a minute of SNES played again takes about 2 s on a PC. After that the beginning of the session goes.
Homebrew states pack to 2 to 60 KB each. Commercial games will need more. At 100 KB, 16 MB hold 13 minutes at full
density and well over an hour thinned.

A smaller limit costs no speed in play, only longer waits for old moments.

## Not built, but decided

- **Saves in the game.** Battery memory goes back with the moment. If the game was saved after it, the present is
  first written to a free state slot and the menu says so. The save file on the card stays until the game saves again,
  as when a state is loaded today.
- **Nothing is lost by going back.** The record is only ever added to. What was given up stays in it, and "Undo load"
  works too.
- **The screen** is a row of the [menu inside a game](GAME_MENU.md). Left and right move by a second, the game's own
  picture shows the moment, A plays on, B stays.
- **When a state is taken:** in the wait before the pad is read ([late reading](FRAME_LATENCY.md)), if that wait is
  longer than a state takes.
- **Switch:** off. The word `on` in `Bird/state/go-back`, read by the thread and never at the start.
- **Race yourself**, a ghost of the best run, needs just what is recorded here: a state and the buttons after it.
  Two machines would then have to run at once.

## The repair alone

`mgba-rest.patch` helps without the recorder: every Game Boy Advance game that goes on from a state does so just as it was.
Its switch is `mgba_rest` in [cores.sh](../tools/system/cores.sh), **off**, meant for build 22. It is in no build and on no unit.

**Going back a build is safe.** Played in 82 free games on a computer (2026-12-25), the emulator with and without the repair:

- A state is the same up to the 532 bytes at its end. The emulator without the repair opens it, and 600 frames later picture, sound,
  battery, memory and state are the same as from its own state. It passes over the end.
- The emulator with the repair opens a state without the end. So `state-formats.tsv` keeps number 1.
- This was the emulator's own interface, not RetroArch with a file on the card. GB4 below is that.

**Speed.** The same count of instructions for 300 frames of two games (778,538,474 and 778,538,563, and 1,370,183,766 twice), and the same picture
and sound over 600 frames. Built for the A53 with the recipe's flags (GCC 13, not the build's own compiler), only the functions that load and
save a state and those around a frame differ. The code is 3 KB bigger.

**Checks in the build**, with the switch on: `check-runahead.py --mended` (exact but for the battery while running ahead, which mGBA may not do) and the
two directions above in `check-mgba-state.c`. Both passed here, the first with emulated ARM code.

**On C, ten minutes, the first build with it.** Any game with music, and one more:

| | What | Good is |
| --- | --- | --- |
| GB1 | Before the update: a state in a numbered slot and a resume point, in both games | - |
| GB2 | After it: load both | The game goes on, music in tune, no crackle that wasn't there |
| GB3 | Save a new state, load it five times while music plays. Leave the game, come back | The same each time. Leaving is no slower than before (`bird-bench.py`) |
| GB4 | Go back to the build before. Load the state of GB3 and the resume point | Both open. The game's own save is unchanged |

If GB4 fails, the switch stays off and number 2 in `state-formats.tsv` would mend it: each build then keeps states of its own.

## Next

1. [The repair for the Game Boy Advance](#the-repair-alone) goes on alone, in build 22.
2. Connect the recorder to RetroArch, then the row in the menu. mGBA finds out what kind of battery a game has only when the
   game uses it, and its state grows then: ask for the size again and start a new record.
3. On C: time of a state for each console, late pictures and the pad's read time with it on and off, in a real game.

## Where the idea comes from

States every few seconds with the input between them is how [BizHawk](https://github.com/TASEmulators/BizHawk)'s TAStudio, [Mesen](https://github.com/SourMesen/Mesen2)'s history
viewer and RetroArch's replays work. No code is taken from them. RetroArch's own rewind keeps every frame and so
only the last seconds to minutes. New here are the proof and that any moment of a whole session is meant to be
reachable on a handheld. A [patent of Sony's](https://patents.google.com/patent/US9248374B2/en) describes replaying a suspended game on a remote server.
All of this stays on the handheld. That is not legal advice.
