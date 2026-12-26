# Pipit

The menu as a game store walked in first person, drawn at 360 x 240 in the
manner of an early 3D console and shown twice the size. The shelves hold the
library on the card. Asked for by the owner on 2026-12-26.

## What a person does

The person starts inside the store, in the aisle between the shelves. The first
picture shows the room with its lights off. When the card is read and the shelves
hold the library, the lights come up (0.16 s, one fade). With the menu set to
hold still they are simply on. Buttons work from the first picture: A opens Play
there; a step, a turn or L1 and R1 sets off into the shelves.

| Where | Buttons |
| --- | --- |
| Home, the store | Stick or D-pad: walk and turn. L1 and R1: the place before or after. A: open what is in front |
| A game in the hand | The box comes off its shelf to you from where you stand. The camera stays still, and the room behind goes a little dim, pale and soft. A: play. L1 and R1: turn the box. X: read it. Up and Down: the game before or after. Left and Right: ten. L2 and R2: by letter. Y: add to. B: put it back on its shelf |
| Reading | The room is dimmed; the front is shown sharp beside the year, maker, genre, players and text. B or X: back to the box |
| Any other page | A card of rows over the dimmed store |

Every system on the card has its shelves, and each other row of Home its own
place in the store: Listen, Read, Watch and so on stay one A away.

## The shelves

- A box has the shape its console's games were sold in (USA releases), in true
  relative size.
- Its front is the scraper's small picture. A game without one gets a plain box
  with its title.
- The store grows with the library, up to 72 runs of shelf (about 6,000 games of
  an average box). Past that the longest systems are cut first; every game is
  still in its system's list. A small library has several copies of each game,
  so that no shelf is empty.
- The store is laid out from the counts alone, so a game is in the same place
  the next time.
- No shop's or console's name, logo or art is copied. The store's name is made
  up.

## Cost

The table is counted on a computer.

| What (AArch64, counted in an emulator) | 1,000 games | 5,000 games |
| --- | --- | --- |
| First picture | about 0.5 million instructions | the same |
| Building the store, once, after the card is read | about 9 million | about 29 million |
| A frame while walking | about 8 million | about 12 million |
| Lifting a box: the room behind, once | about 8 million | about 12 million |
| A frame of a box lifting or turning | about 0.9 million | about 0.9 million |

The first picture is the aisle with the lights off, drawn ahead of time and kept
in the program (`tools/pipit/door.sh` draws it for the handheld's processor; the
test fails if the kept one is old). It is the same for every library: shelves of
stock too far or too dark to tell apart, and signs without their words. The store
is built when the card is ready, or after 3 s without it, and the lights then
show it. A step or a turn before that walks the dark store.

The early menu program is 218 KB with gzip -9 (the kept view is part of it; the
plain menu's is 79 KB, a look with smooth letters about 170 KB). The store holds
up to about 11.5 MB more memory than the plain menu. Nothing is drawn while
nothing moves. Pictures are read one at a time, after what is on screen.

`tools/pipit/kit.sh OUT` builds a program that walks the store on a handheld,
with made-up libraries of 100, 1,000 and 5,000 games, and prints the frame
times, the time to build and the first picture. It draws to the screen and
changes nothing; `pipit-kit ram` draws into memory.

While something moves the store is drawn 60 times a second with up to 2,000
games, and 30 times a second with more. Measured on a handheld with the store
alone (no price card, no box art from the card): a frame takes about 8 ms at
1,000 games and 14 ms at 5,000, which drawn 60 times a second came late about
half the time.

On that handheld (governor `ondemand`, the store alone, two runs), in ms a frame:

| Games | Drawn back to back | Drawn 60 a second | Late at 60, of 600 |
| --- | --- | --- | --- |
| 100 | 8.0 to 8.3 | 10.8 to 11.1 | 0 |
| 1,000 | 8.2 | 11.0 | 1 to 5 |
| 5,000 | 13.9 | 16.6 | 281 to 290 |

A frame takes 20% to 35% longer when there is a pause before it. That fits the
processor's clock stepping down between frames, but it is not shown: the program
read the clock only between runs. To settle it, `kit.c` would note the clock at
each frame. If it is the clock, the look would hold it up while something moves
and let it go when the store stands still, which costs battery while walking and
needs the part of the system that owns the clock. Not built.

Faces seen from behind are left out before their corners are turned, and faces
wholly behind what is already drawn before their dots are looked at (the
farthest depth in each 8 x 8 square). Neither changes the picture. Together they
take about a quarter off a frame at 5,000 games.

## Where things are

| File | What |
| --- | --- |
| `launcher/pipit/psx.h` | The small 3D renderer |
| `launcher/pipit/shop3d.h` | The store, built from the library |
| `launcher/pipit/pipit.h` | Walking, the box in the hand |
| `launcher/pipit/read.h` | The reading view |
| `launcher/pipit/door.generated.h`, `tools/pipit/door.sh`, `door.c` | The kept dark view |
| `tools/pipit/tour.txt`, `clip.txt` | The test's tour and the page's clip |
| `tools/pipit/still.sh` | Stills of stores of 100 to 20,000 games |
| `tools/pipit/kit.sh`, `kit.c` | The handheld's measuring program |
