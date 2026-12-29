# Nightjar

Nightjar is a menu theme inspired by the PS2 browser. On Home, a point of light follows the selected row.
On the next page, one of twelve glass rods lights up. In the browser, the selected console or game turns
toward you. The menu uses original artwork, sounds and code.

This version has run on a computer. It has not been installed or timed on a handheld.

## Buttons and pictures

| Screen | Controls |
| --- | --- |
| Home and pages | Up and Down move. A opens a row and B goes back. Left and Right change a setting. |
| Grids | Left and Right move one place. Up and Down move five. L1 and R1 turn pages. |
| Games | A plays the game. Y opens Add to, with a larger view of the game. |

The [menu](../../docs/MENU.md) supplies the rows, actions, favorites and collections.
A small light marks a favorite. The top of each grid shows the name and position of the selection.
Game details appear below the grid when available.

There are 33 machine models for 62 system folders. Arcade systems share a cabinet, and computers and
game engines share two designs. Twelve more models represent games. The menu crops the small picture
from the [scraper](../../docs/SCRAPER.md) to fit the label on a cartridge, case, disc, floppy or cabinet.
With pictures off or a cover missing, the game gets a painted label based on its name. The theme includes
no game covers.

## Drawing and loading

The [model generator](../../tools/nightjar/generate-models.py) builds the silhouettes and paints the
controls, ports and screens on a 128 by 192 texture per model. The NJM3 file stores a complete first pose.
For a moving part, it stores only the changing vertices in the other eleven poses. The software renderer
interpolates between them. A disc lid opens, a controller swings or a handheld screen changes while the
selected object turns. The light behind it leaves the printed face visible.

The early menu contains no model file. Once applications are ready, the theme reads the clock settings.
The first grid then opens the model index. The menu reads models as their rows come into view and reuses
one copy for folders with the same model. It draws the selected item first. A press can use the previous
picture while the service loop reads a cover or draws one object. If the application marker is late, the
animation hold can expire, but file reads still wait for the marker.

The grid keeps a picture of the other rows. After the page settles, only the selection and its glow
need a redraw. The opening towers last up to 1.8 seconds. Any press ends them. Motion stops after a
minute without input and sets no further animation timer.

## Build and check

The build needs clang, lld, Python, Pillow and NumPy. The film and the host test use Linux and FFmpeg.

```sh
sh apps/nightjar/build.sh OUT
python3 -B tools/apps/app.py check OUT
sh kernel/rocknix/tests/test-nightjar.sh
python3 -B tools/look/demo.py nightjar /tmp/nightjar-film
```

The package contains both menu programs, the [menu sounds](../../tools/look/sounds.py), licenses and
`card/Bird/app-files/nightjar/models.nj`. For a cold start, copy the contents of `OUT/card/` over
BIRD-DATA as well. The app installer does not copy this overlay. After a game or app, the regular menu
looks in the mounted package at `/run/bird/apps/nightjar-<number>/card/` first. It can also use the
card copy. Without either file, the menu draws simpler shapes. The film and showcase tools put the file
on their own cards.

The [test](../../kernel/rocknix/tests/test-nightjar.sh) checks both file locations, a short file,
a late readiness marker and every model at several angles. It also runs a tour through the real menu
on the host. See [Frontends](../../docs/FRONTENDS.md) for the menu contract.

## Cost

These are host measurements and buffer sizes. They give no handheld times for the first picture,
loading a model or drawing a frame.

| Item | Size or work |
| --- | --- |
| Early menu, AArch64 build | About 400 KB, about 202 KB with gzip at level 9 |
| Model file | 1.83 MB, about 548 KB with gzip at level 9 |
| Models loaded for the 13 systems on the showcase card | 583 KB of a 2 MiB buffer |
| Kept grid | 1.38 MB for 720 by 480 pixels |
| Twenty cached objects | 2.10 MB for sprites and textures |
| Color and depth buffers | 1.61 MB at the largest drawing size |
| Settled grid with Dreamcast selected | About 3.02 million AArch64 instructions per frame |

The frame count comes from two runs of the AArch64 film program under QEMU on fresh copies of the
same 13-system card. The second run drew 15 more frames of the same selection. The difference in
instruction counts divided by 15 gives the average above.

## Credits and limits

The letters use Inter under the [SIL Open Font License](../../tools/wheelbird/Inter-OFL.txt).
The [theme](../../launcher/nightjar) shares the time zone table with xmbird. Menu sounds follow the
system setting. They have not been checked on a handheld.

The layout, circling lights and opening towers are recognizable references to Sony's menu.
The trade dress, copyright in the arrangement, patents and the name Nightjar have not been reviewed.
The theme uses no Sony code, fonts, sounds, logos or save icons.
