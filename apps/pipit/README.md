# Pipit

The menu as a little game store walked in first person, drawn blocky at
240 x 160 and shown three times the size. Asked for by the owner on 2026-12-26.

## What a person does

| Where | Buttons |
| --- | --- |
| Home, the shop floor | Up and Down (or the stick) walk, Left and Right turn. L1 and R1 go to the corner before or after. A opens the corner in front |
| A page, an aisle | The rows are cases on two shelves. Up and Down go case by case, Left and Right column by column, L1 and R1 eight cases, L2 and R2 by letter |

Each row of Home has its own corner: shelves of games for Play, record bins for
Listen, a magazine rack for Read, a screen for Watch, the counter for Manage,
the door one came in by for Quit. Home's first row is straight ahead at start,
so A opens it without walking. A game's box art is put on its case once the menu
has read it, and stays there.

Nothing moves unless a button is held or a short movement is under way. There
are no picture files and no fonts: textures are made in code and the letters are
the menu's own.

## Cost

Counted or built on a computer, not measured on a handheld.

| What | |
| --- | --- |
| Early menu program, gzip -9 | 116 KB (the plain menu's 79 KB, birdCube's 155 KB; programs only) |
| A frame composed, in the shop or in an aisle | about 2.7 million x86 instructions |

While the player walks, a frame is composed every 16 ms. Only the lines that
changed are written to the screen.

## Where things are

| File | What |
| --- | --- |
| `launcher/pipit/raster.h` | The small 3D renderer |
| `launcher/pipit/pipit.h` | The shop, walking, the aisles |
| `tools/pipit/tour.txt`, `clip.txt` | The test's tour and the page's clip |

The store and its name are made up. No shop's name, logo or art is used.
