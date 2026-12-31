# Game picture

Shape, size and sharpness of the picture for each system or for all at once, and a
[frame and screen effect](../../docs/PICTURE_FRAMES.md) for all games, a system or one game.
**Settings > Screen & sound > Game picture** once the app is added.

State: the [app recipe](build.sh) builds the Picture settings UI.
[Native layout tests](../../kernel/rocknix/tests/test-picture-compound-size.py)
and [isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-picture-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720. These do not establish an installed-image
or in-game display result. The game launcher reads the first three settings when
a game starts. BEZEL and SCREEN EFFECT need a RetroArch built with `bird-frame.patch`.

| Row | Choices |
| --- | --- |
| ASPECT RATIO | ORIGINAL, FILL (stretch to the whole screen), or SQUARE pixels |
| INTEGER SCALING | Every pixel the same size, often with a border. Off: as large as fits |
| SMOOTHING | Smoothed or sharp pixels |
| BEZEL | None, SLATE, SHELL or GLOW |
| SCREEN EFFECT | None, SCANLINES or LCD GRID |
| PER GAME | BEZEL and SCREEN EFFECT for one game of the system |

A or left and right change a row, Y brings the usual picture back. It holds from the next game on. The list
shows only systems that have games and, beside each, what differs from the usual picture.
PSP, DS and ports draw their own picture and are not in it.

## How it works

It edits lines such as `snes.ratio` in `system.cfg`, the file that `bird-session.h` reads at every start, so a game starts exactly
as fast as before. The volume keys edit the same file, so the app takes the same lock
(`bird_edit_settings` in `retroarch-settings.sh`), writes a new file beside it, syncs and renames. Other lines stay as they are. A value set by hand that the app
doesn't know shows as OTHER until it is changed.

If another program is still writing after two seconds, the app shows an error and leaves both files alone.
It reads the game names when you open PER GAME and releases them when you leave the list.

An override for one core or game, saved in RetroArch's own menu, still wins.

BEZEL and SCREEN EFFECT are lines of `bird-data/Bird/state/picture-look`, a file of its own, so a choice for one game
doesn't send that game down the slow start path. PER GAME lists the files at the top of the system's folder.

Settings for each system come from Batocera and its relatives, [Knulli](https://knulli.org/play/game-settings/) and ROCKNIX. Theirs reach through
a large settings menu with "auto" at three levels. Here each system simply has its own rows. RetroArch's own filters are left out: they
send the game's start through the slow script path, and cost time in every frame. Ours are drawn by the display hardware.

## On a handheld

- **G1** SNES: each shape, whole steps on and off, soft edges on and off. The picture matches the words, and a game starts as fast as before.
- **G2** ALL SYSTEMS to FILL, one game each on GB, PlayStation and Nintendo 64, then Y. Frame times in the N64 game are the same in both.
- **F1 to F7** [frames and effects](../../docs/PICTURE_FRAMES.md#on-a-handheld).
- **G3** Change the volume while the app is open. Both the volume and the choice are there after a restart.
