# Performance display

A small panel in the top right corner of a game. Off unless chosen, per game or
for all. State: ran on C with build 20 (2026-12-25, below). In 21 it is a row of the in-game menu (SHOW STATS), off until chosen.

| Size | Shows |
| --- | --- |
| Small | Frames a second, late frames |
| Medium | And the CPU and GPU clock, heat, battery percent |
| Large | And the slowest frame of the last second, free memory, battery volts |

- **FPS** counts new pictures from the emulator. A picture shown twice counts once.
- **LATE** counts refreshes of the panel that had no new picture when one was
  due, from a second after the panel appeared. It turns yellow for a second when
  it grows. A game that draws 30 or 20 pictures a second says itself when a
  picture stays, so those refreshes don't count (build 20 counts them: Super
  Mario 64 stood at a steady 30 on C and LATE grew all the time). A 50 Hz game
  on the 60 Hz panel counts its repeats too.
- **SLOWEST** is the longest time between two page flips in the last second.
- Heat is the CPU sensor. MEM is what Linux says is available.
- **No watts.** The power chip can't read the current that leaves the battery,
  so none is made up.

The choice is the SHOW STATS row of the in-game menu. It is one line, `<size> <scope>`, in
`bird-data/Bird/state/perf-look`: the scope is `*`, a folder of ROMS or
`folder/file` ([bird-stats-choice.h](../tools/system/bird-stats-choice.h)).

## How it works

[bird-stats.h](../tools/system/bird-stats.h) puts the panel on a plane of
the display engine above the game. There is one such plane, so with a
[frame](PICTURE_FRAMES.md) chosen the panel is drawn into the frame's picture. The
game's picture is not drawn on, so there is no GPU work and no extra frame. The
thread that draws the game only counts pictures and page flips. A second thread,
at the lowest priority, wakes once a second, reads the numbers and writes the
text. The battery sits behind a slow bus, so it is read every fifth second.

It is in RetroArch only. PSP, DS and ports draw their own picture and have none.
There is none on a TV or over RetroArch's own menu.

## What it costs

A display that changes what it measures is useless, so this is the whole bill.
The figures are arithmetic or measured on a computer. None is from a handheld.

| | Off | Small | Medium | Large |
| --- | --- | --- | --- | --- |
| Memory read by the display engine | none | 0.8 MB/s | 2.1 MB/s | 3.3 MB/s |
| Buffer | none | 14 KB | 34 KB | 55 KB |
| Second thread | none | wakes once a second | and 3 files a second, the battery every 5 s | and free memory, battery volts |
| Thread that draws the game | one comparison a picture and a flip | two atomic counts a picture | same | same |
| GPU, delay | nothing | nothing | nothing | nothing |

One second's reading and drawing at Large took 55 µs on an x86 computer. On the
A53 the guess is under 1 ms, a tenth of a percent of one core. Off, a game start
pays one failed `open`. On, the plane is set once, which waits for up to one
refresh, at the start and after each visit to the menu. With a frame chosen the
panel has no plane or buffer of its own, and the frame's plane is set once for both.

## On C with build 20

2026-12-25, nobody there. The panel was whole and in its place at every size, alone, with the menu open and after 20 visits
to it, in Game Boy, SNES, PlayStation, GBA and Nintendo 64. No plane and no process was left.

Press to picture, the middle of 40 presses in ms, both runs of each (order: off, closed, small, large, and back). "Closed" is
the in-game menu switched on and not opened:

| | Off | Closed | Small | Large |
| --- | --- | --- | --- | --- |
| Game Boy | 25.3, 24.6 | 24.4, 25.5 | 25.3, 24.4 | 25.2, 25.1 |
| SNES | 24.3, 23.6 | 23.9, 24.6 | 24.1, 25.4 | 24.2, 23.6 |
| PlayStation | 36.9, 35.1 | 39.4, 37.0 | 35.0, 32.1 | 40.0, 37.1 |

No late picture in any of the 24 runs, the sound card never ran dry, and the time from a refresh to the game's next picture
moved by at most 0.05 ms. PlayStation spreads by 5 ms between runs with the same setting, so its 2 ms say nothing yet; it is
measured again with more presses. One of eight Game Boy runs had 0.8 s of silence in short pieces, also to be repeated.

Not covered: PSP, DS, Dreamcast, heat and battery against another reading, the lid.

## On a handheld

On C with 21. On 20 the in-game menu that holds the row works only while
`/run/bird/game-menu` exists: make that file first.

[visits.py and late.py](../tools/a53/gaming-trial/README.md#what-each-one-does) do PD1, PD2, PD3 and PD5 without hands.

- **PD1** A Game Boy game at each size, with and without the Shell frame. The
  panel is top right and above the frame, the frame is whole around it, and the log has no `no plane` line.
- **PD2** Off against Large, the same minute of a SNES, a PlayStation, a
  Nintendo 64 and a Dreamcast game: pictures a second, late flips (the log's
  `Bird late reading` line) and sound breaks are the same. CPU time of the
  `bird-stats` thread over that minute.
- **PD3** Press to picture is the same off and at Large.
- **PD4** Clocks, heat, memory and battery agree with a reading over SSH. FPS
  matches RetroArch's own counter.
- **PD5** Twenty visits to the menu, a change of size each time, the lid closed
  and opened, and the game left: no leftover panel, no crash, LATE doesn't jump.
- **PD6** With a TV connected there is no panel.
