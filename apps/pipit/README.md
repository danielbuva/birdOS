# Pipit

The menu as a game store walked in first person, drawn at 360 x 240 in the
manner of an early 3D console and shown twice the size. The shelves hold the
library on the card. Asked for by the owner on 2026-12-26.

## What a person does

The person starts inside the store.

| Where | Buttons |
| --- | --- |
| Home, the store | Stick or D-pad: walk and turn. L1 and R1: the place before or after. A: open what is in front |
| A game in the hand | A: play. L1 and R1: turn the box. X: read it. Up and Down: the game before or after. Left and Right: ten. L2 and R2: by letter. Y: add to. B: put it back |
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

Counted on a computer, not measured on a handheld.

| What | 1,000 games | 5,000 games |
| --- | --- | --- |
| Building the store, once | about 10 million instructions | about 30 million |
| A frame while walking (AArch64, in an emulator) | about 8 million | about 13 million |

The early menu program is 176 KB with gzip -9 (the plain menu's is 79 KB). The
store and the box art take about 5 MB more memory than a flat look. Nothing is
drawn while nothing moves. Pictures are read one at a time, after what is on
screen.

## Where things are

| File | What |
| --- | --- |
| `launcher/pipit/psx.h` | The small 3D renderer |
| `launcher/pipit/shop3d.h` | The store, built from the library |
| `launcher/pipit/pipit.h` | Walking, the box in the hand |
| `launcher/pipit/read.h` | The reading view |
| `tools/pipit/tour.txt`, `clip.txt` | The test's tour and the page's clip |
| `tools/pipit/still.sh` | Stills of stores of 100 to 20,000 games |
