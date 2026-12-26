# Last time

Open a game after a week or more away and it first shows the last two minutes you
played, sped up, in six seconds. Any button starts the game, and that press doesn't
reach it.

State: on `main` behind a switch that is **off**, tested on a computer with real
cores. In no build, on no unit. Turn it on with the word `on` in
`Bird/state/last-time` on BIRD-DATA. It has no menu row until C has tried it.

## What it does

1. While you play, every 150th picture (2.5 s at 60 Hz) is made small, at most
   240x160, and put in a ring of 48 in memory.
2. When you leave, the ring goes into the game's [claim](RETURN_PATH.md) by a rename.
   Once the state is on the card the ring leaves the claim, and a program of its own, which nothing
   waits for, writes `<state>.auto.film` from it. That starts a second or more after the menu is back.
3. At the next start, the frontend looks for a film only if the state file is seven or
   more days old. The film names the checksum of its state, so a film never belongs to
   another moment. With fewer than eight pictures nothing is shown.
4. The pictures play for 125 ms each while the game waits. After a press the game
   waits until that button is let go, one second at most.

A session of less than two minutes keeps the end of the film before it.
The code is [bird-recap.h](../tools/system/bird-recap.h).

**Stored pictures, not a replay.** Running the old buttons again would need no
pictures, but it is only exact in a freshly started emulator, costs a start, and a
Sony patent (US 9,248,374) is close to it. That is a reading, not legal advice.

**Which games.** Those of RetroArch whose picture the CPU draws: GB, GBC, GBA, NES,
SNES, MD, PCE and others. Not N64, Dreamcast, PSP, DS or ports, whose pictures live in the GPU
or in another program. It needs the resume point, so nothing is kept where that is off.

## What it costs

| | Switch off | Switch on |
| --- | --- | --- |
| Start | nothing | nothing: the switch is read at the first picture due, 2.5 s in |
| Start after a week | one file date | the film is read and shown |
| Each picture | one countdown | one countdown, and every 150th one small copy |
| Memory | nothing | up to 3.7 MB, one picture at a time |
| Leaving | nothing | one rename in RAM |
| Power off, also right after a game | nothing | two small writes and a rename in RAM. [The film is dropped](#power-off) |
| Card | nothing | the film: 0.1 to 1.1 MB with the noisy test games, written after the state |

A SNES-sized copy took about 20 µs on a computer. The guess for the handheld is 0.1 to
0.2 ms of a 16.7 ms frame. LT3 measures it.

**The save comes first.** The film is written after the state is complete, and a film
that can't be written is dropped without a word. A power cut leaves the state and at
worst no film.
Deleting a `.film` file is always safe.

## Power off

Switching off comes before a film. The request waits for claims only, and a film is in none. PID 1's TERM ends the
film's program at once: it removes what it had written and is gone. It packs the film in RAM first and then writes
64 KB at a time, so at the worst one such piece is on its way to the card. The older
film names an older state, so that session then has none, and never half of one.
A change of [player](PLAYERS.md) stops and drops films the same way, since the next person's folders have the same paths.
With another game open already, the film waits for that game's end, two films at most.

`check-handover.py` stops the save and the film at each of their steps, by a kill and by TERM.

## Tests

`test-bird-recap.py` (the ring, the file, damage, with sanitizers) and
`tools/system/check-handover.py` (the real frontend, in the build container).

## On C

A week can be made with `touch -d '8 days ago'` on the `.auto` state file.

- **LT1** Play a GB, a GBA and a SNES game for three minutes each, leave, age the state, start
  again. The film shows the last two minutes in order, in the right colours, and the game goes on
  from where it was left.
- **LT2** Press A during the film: the game starts at once and the A does nothing in it. Hold a button: it starts within a second.
- **LT3** Time a frame with the ring's copy in it, for GBA and SNES, with the switch on and off. Reject it for one more late frame in ten minutes.
  **C, build 20, 2026-12-25, every refresh of the panel watched, 5 minutes a run, off, on, on, off: no cost seen.** SNES (Yoshi's Island): 0 late pictures of
  18,000 in all four runs. GBA (V-Rally 3): 75 and 161 off, 72 and 116 on. About 80 of them have to be: a GBA makes 59.73 pictures a second and the panel shows 60.
  The rest scatters far too much to prove "not one more", but with the ring on the late ones don't gather at the copy, which comes every 150 pictures. First picture and exit are the same on and off.
- **LT4** Time start to first picture and exit to menu with the switch off, on, and on with a film shown. Off and on must be equal. Time a power off right after a game, and 1 to 2 s after it while the film is written, with the switch off and on (20 each): equal.
  **C, build 20, five starts of each kind: off and on are equal.** First picture, off, on, film shown: V-Rally 3 222, 219, 228 ms, Yoshi's Island 267, 264, 247. Exit to menu 165, 164, 166
  and 120, 122, 148: after a film Yoshi leaves about 28 ms later, not explained yet. The film came for 10 of 10 positions made eight days old and for none of the 20 others. Power off is owed.
- **LT5** Start the same game again the same day: no film.
- **LT6** Cut the power right after leaving: the state is whole, and the game starts.
