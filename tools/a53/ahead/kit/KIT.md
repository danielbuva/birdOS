# Trial on a handheld: would a picture drawn just ahead of the light hold?

Lab only, for the thread that has the unit. The study is [docs/AHEAD_OF_LIGHT.md](../../../../docs/AHEAD_OF_LIGHT.md), the
checks are AL1 to AL5 [there](../../../../docs/AHEAD_OF_LIGHT.md#on-a-handheld). `lab.sh kit DIR` builds this folder with
Ubuntu's arm64 compiler: the programs ask for glibc 2.38 (the units have 2.41), and the cores carry their own C++ library.

**What a run does.** `core-race` plays a console game with a core that hands over every row as it draws it, in step with
the panel's real refreshes. For every frame it decides what a player that draws just ahead of the light would do, and
keeps count. It draws nothing, so the menu stays on screen. It makes no sound and reads no button: a script presses. It
installs and mounts nothing, reads the game's file and never a save, and writes only below `/run/ahead-kit`. While a run
lasts the governor is `performance`, as in a game, and the script puts it back, also after Ctrl-C. One word of the panel's
timing controller is read through `/dev/mem`. Nothing is written there. Memory: 3 MB, and 21 MB for the half minutes with
the pretend screen. A run does not start at 68 degrees and stops at 70.

**What it cannot do.** It does not own the screen, so it asks for no real flip and writes no real picture. How long before
the blank a flip must be asked for, and that a write reaches the glass at once, stay for the first player that draws.

## Steps

1. Menu on screen, no game open, on the charger or above 20%. Copy the folder to the unit, for example to `/run/ahead`
   (17 MB, in memory), and there `sha256sum -c SHA256SUMS`.
2. **AL1** `sh race.sh look`: the kit's own five cartridges, a minute each, then twice half a minute each against a
   pretend screen that checks every refresh. Ten minutes.
3. **AL2** `sh race.sh game CORE FILE`: ten minutes of a real game. CORE is `gambatte`, `genesis_plus_gx`, `mgba`,
   `nestopia` or `snes9x`. FILE is the game unpacked, not a .zip. Asked for: one Game Boy or Color game, one NES, one Mega
   Drive, two SNES (one with an extra chip, such as Star Fox or Yoshi's Island), two GBA (one heavy one).
4. **AL3** `sh race.sh ways snes9x FILE`: the heavier SNES game five minutes in each of four ways of going on screen.
   Twenty minutes.
5. **AL4**, only where the unit's owner agrees to every processor at full load for three minutes:
   `sh race.sh busy snes9x FILE`.
6. `sh race.sh report`, and send back `/run/ahead-kit/*.json` (a few KB each) with the unit's letter and its build.
7. `rm -r /run/ahead /run/ahead-kit`. A restart does the same.

## Reading a result

```
game-snes9x-NAME.sfc, 52 degrees, 1416000 kHz, exit 0
    core-race: Snes9x, 35880 frames, on screen with a flip with 8 ms in hand: 35871 on screen (0 of them finished
    first), 9 waited a refresh (2 of them had their rows in time; with late reading alone: 7), 0 torn, 0 spoiled, 0 not
    played. Buttons to top row 5.31 ms, late reading 8.80, gain 3.49. Rows drawn after going on screen were at least
    9.20 ms ahead of the light (35871 frames). Woke at most 0.31 ms late. Fell behind by more than 0.3 ms in 41
    frames, 1 ms in 6, 2 ms in 1, 4 ms in 0 (kept from running, by the scheduler's count: 30, 5, 1, 0).
    core-race: bringing a picture to the panel's size as the small player does today, 640 by 480 with the processor,
    took 2.10 ms (2.60 at most, into ordinary memory). Late reading pays all of it before its flip, and none of it is
    in the times above.
    core-race: 0 flips came too late for their refresh and showed a refresh late, whole; 0 frames after such a one had
    no picture to draw into.
    core-race: the panel's line counter was -12.4 to -11.2 lines from where the clock put it (front porch: 12 lines).
```

(The numbers above are made up.)

- **on screen**: the frame's picture was in place for its own refresh. **finished first**: it was a whole picture
  before it went on.
- **waited a refresh**: the picture before it stayed for one more refresh, as a late picture does today. In brackets:
  how many of those had enough rows in time and lost their place only because the game was held up at the moment
  to decide, and what [late reading](../../../../docs/FRAME_LATENCY.md#late-reading) alone would have had in the same run.
- **torn**: refreshes in which the light read a row before the new one was written. **This is the number that must be
  0.** **spoiled**: frames whose core took rows back that were on screen already (a Game Boy game that switches its
  screen off in the middle of a picture does). **not played**: the program fell a whole refresh behind.
- **Buttons to top row**: from reading the buttons to the light on the picture's first row, with drawing ahead, with late
  reading, and the difference. Add 8.3 ms, the average wait for the game's next look at the buttons, for a press.
- **ahead of the light**: the nearest the light came to a row written after its frame went on screen.
- **Fell behind**: frames whose longest wait for rows was that much longer than in the run's middle frame, or whose
  thread was kept from running for that long in all. The first sees an interrupt too, whose time the kernel books to
  the thread, and a piece of the game that is heavy to emulate. The rule does not care which of them made a row late.
  In brackets the second alone, which is surely not the game. These are the stalls of
  [the study's table](../../../../docs/AHEAD_OF_LIGHT.md#when-to-go-on-screen), and they are what the reach and the
  lead are set by.
- **bringing a picture to the panel's size**: what our own player's scaling costs for one picture of this game, timed
  64 times after the run. No time above has it in it. In our player late reading waits for all of it and a picture
  drawn ahead for a seventh, so there the gain is larger by six sevenths of this number.
- **flips too late**: the frame went on screen, but so late that the panel would have taken its picture a refresh
  later. It tears nothing.
- **line counter**: where the timing controller says the light is, against where the kernel's refresh times put it. A
  steady number is what matters. The front porch with a minus sign means the counter starts at the sync pulse and the
  blank begins where the kernel says. 0 can mean the same, or that every picture starts a front porch earlier than this
  program thinks: then [the sweep](../../README.md#drawing-ahead-of-the-light-isolated-lab-only) has to say which.

A run that ends with exit 1 after the pretend screen found two pictures in one refresh that nothing had counted, or
after the two pictures of a flip were used wrongly, is a fault in the rules or the program, on any machine. Send its
`.json`.

## What decides

All of these, in every ten-minute run at rest (AL2), carry it to the next step, a presenter with a flip in our own player:

1. `torn` is 0.
2. `waited a refresh` is no more than late reading alone would have had, plus 36 (one frame in a thousand).
3. `gain` is at least 2 ms for NES, SNES and Mega Drive and at least 1.5 ms for GBA. The calculation says 2.7 to 3.5 and
   2.9. A Game Boy game gains under 1 ms with a flip and is only reported.
4. The line counter stays within 2 lines of itself in every run.

What ends it:

- Torn refreshes at rest that neither a longer reach nor waiting for the last moment removes:
  `sh race.sh game CORE FILE 10 --reach 8` and `--decide last`. Then stalls on this unit are longer than any head start
  worth having.
- A gain under 1.5 ms on NES, SNES and Mega Drive. Then late reading has most of it and needs no changed cores.
- A line counter that wanders by more than 6 lines (0.2 ms, the margin every write keeps): then the clock cannot say
  where the light is. A player would have to read the counter itself, which is a different design.

AL3 chooses between the ways: the one with no torn refresh and the fewest that waited. A copy is expected to be 1.2 to
1.4 ms quicker than a flip, and `torn` to stay 0 in five minutes: its fault needs a stall that begins inside a tenth of
a millisecond, which [the study](../../../../docs/AHEAD_OF_LIGHT.md#what-it-promises-and-the-hole-that-was-in-it) counts
at 0.03 to 0.45 in 100 stalls.

Under load (AL4) the numbers are only reported: no game plays beside four busy loops, but it shows how the rules fail.
`spoiled` is expected to be 0 in play and a handful where a Game Boy game switches its screen. More than that names a
game whose core needs a look.

**Stop** if the menu does not answer after a run, or the governor is not what it was before
(`cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor`). Neither is expected: tell the coordinator.

This trial cannot show that a write to the picture in memory reaches the glass at once, nor that the glass lights from
the top down as the picture lies. That needs something on the screen and eyes or a camera:
[check A1](../../../../docs/HANDHELD_CHECKS.md), `light-race --sweep`.
