# Game picture

Shape, size and sharpness of the picture, for each system or for all at once.
**Manage > Hardware > Display > Game picture** once the app is added.

State: tested on a computer. In no build, on no unit. It needs only the app format: every build already reads these settings when a
game starts, and until now nothing on the handheld could change them.

| Row | Choices |
| --- | --- |
| SHAPE | ORIGINAL, FILL the whole 3:2 screen, or SQUARE pixels |
| WHOLE STEPS | Every pixel the same size, often with a border. Off: as large as fits |
| SOFT EDGES | Smoothed or sharp pixels |

A or left and right change a row, Y brings the usual picture back. It holds from the next game on. The list
shows only systems that have games and, beside each, what differs from the usual picture.
PSP, DS and ports draw their own picture and are not in it.

## How it works

It edits lines such as `snes.ratio` in `system.cfg`, the file that `bird-session.h` reads at every start, so a game starts exactly
as fast as before. The volume keys edit the same file, so the app takes the same lock
(`bird_edit_settings` in `retroarch-settings.sh`), writes a new file beside it, syncs and renames. Other lines stay as they are. A value set by hand that the app
doesn't know shows as OTHER until it is changed.

An override for one core or game, saved in RetroArch's own menu, still wins.

Settings for each system come from Batocera and its relatives, [Knulli](https://knulli.org/play/game-settings/) and ROCKNIX. Theirs reach through
a large settings menu with "auto" at three levels. Here each system simply has its own three rows. Screen filters are left out: a filter
sends the game's start through the slow script path, and costs GPU time in every frame.

## On a handheld

- **G1** SNES: each shape, whole steps on and off, soft edges on and off. The picture matches the words, and a game starts as fast as before.
- **G2** ALL SYSTEMS to FILL, one game each on GB, PlayStation and Nintendo 64, then Y. Frame times in the N64 game are the same in both.
- **G3** Change the volume while the app is open. Both the volume and the choice are there after a restart.
