# Bezels and screen filters

A frame around a game's picture and an effect over it, for all games, one system
or one game. Off unless chosen. State: tested on a computer. In no build, on no
unit. Chosen in the [Game picture app](../apps/picture/README.md).

| Choice | Looks |
| --- | --- |
| Frame | **Slate**, a dark grey frame. **Shell**, a frame in a colour for that kind of machine. **Glow**, a soft light around the picture |
| Effect | **Scanlines**, a dark line at the foot of each of the game's rows. **LCD grid**, a fine line around each of its pixels |

Every look is drawn by [our own code](../tools/system/bird-frame.h) from numbers
(GPL, like the rest of birdOS). There are no picture files, logos or artwork to
license.

## How it works

The H700's display engine can lay a second picture over the game while it sends
it to the panel. birdOS draws that picture once, when the game's first picture
is ready, and leaves it there. RetroArch's own shaders and overlays instead draw
on the GPU again for every picture.

| | Cost with a look on | Off |
| --- | --- | --- |
| GPU | None. No pass is added | Nothing |
| Delay | No extra frame. The plane changes nothing about when a picture is shown | Nothing |
| Memory | 0.7 MB of contiguous memory | Nothing |
| Memory bandwidth | 41 MB/s with a frame, less for an effect alone (25 MB/s on a Game Boy picture) | Nothing |
| Game start | Drawing the plane (1 ms on a PC, unknown here) and up to one refresh, once | One failed `open` of the choices file |
| Leaving a game | Up to one refresh to take the plane away | Nothing |

The bandwidth is arithmetic, not measured. Battery cost is unknown.

- **Choices** are lines of `bird-data/Bird/state/picture-look`:
  `<frame> <effect> <scope>`, where the scope is `*`, a folder of ROMS or
  `folder/file`. `-` leaves that half to a wider line. A game reads it once.
  Nothing here sends a game down the slow start path.
- **Effects need whole steps**, so choosing one turns them on for that game,
  and the picture may get smaller. Where the game's pixels still aren't a whole
  number of panel pixels (a 480-line picture), there is no effect. The LCD grid
  also needs three panel pixels each way, so it fits Game Boy, Game Boy Color,
  Advance, Game Gear and Neo Geo Pocket, not the television consoles.
- **A frame shows only where there is black** around the picture. A Game Boy
  Advance game at three times fills the panel.
- The bottom 48 rows and top 32 stay clear of the frame's background, so
  RetroArch's messages and frame counter can be read.
- RetroArch's menu gets the whole panel. The frame returns with the game.
- With a TV connected there is no frame or effect.
- **The panel has one plane above the game.** The [performance display](PERFORMANCE_DISPLAY.md) is drawn into the
  frame's picture, in a box that the frame's drawing leaves alone. In a zoomed game the frame goes and the display stays.
  The [in-game menu](GAME_MENU.md) takes the plane while it is open.

## What is left out

- **GPU shaders** (CRT curve and glow and the like). Each is another pass over
  the whole picture on a Mali-G31 that Nintendo 64 games already keep about 90 %
  busy, their folders are [left out of SYSTEM](../kernel/rocknix/system-prune.tsv),
  and neither their frame time nor their delay can be measured off a handheld.
- **Picture files** as bezels. A card's own `roms/bezels` still works as before,
  through RetroArch's overlay and the slow start path.
- **PSP, DS and ports** draw their own picture and get none.
- The [plane video driver](PLANE_DISPLAY.md) experiment uses the same top plane
  for its messages. The two have to share it before that driver goes in a build.

## On a handheld

On C, with the next RetroArch build and the app added.

- **F1** A Game Boy game with Shell and LCD grid. The frame shows, the game shows
  through it, and the lines lie between the game's pixels. This is the first proof
  that the panel's top plane blends as written.
- **F2** Off against Shell and scanlines, the same minute of a SNES, a
  PlayStation, a Nintendo 64 and a Dreamcast game: pictures a second, late flips,
  sound breaks and GPU load are the same.
- **F3** Press to picture is the same with a look on and off.
- **F4** Start and leave a game, on and off: no flash of a frame over the menu,
  also with `/run/bird/quick-close`, and the times differ by a refresh at most.
- **F5** Open RetroArch's menu, save a state, show the frame counter. All readable,
  and the frame is back after the menu.
- **F6** Kill RetroArch with a frame up. The menu shows without it.
- **F7** Nothing chosen: no `Bird picture` line in the log.
