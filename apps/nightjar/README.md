# Nightjar

Nightjar is a menu theme inspired by the PS2 browser. Eight lights move around the selected
object on Home. Pages show five glass cubes and a dial that marks the local hour. The browser
shows a grid of machines, games or media. Only the selected object moves.

This version has run on a computer. It has not been installed or timed on a handheld.

## Buttons and pictures

| Screen | Controls |
| --- | --- |
| Home and pages | Up and Down move. A opens a row and B goes back. Left and Right change a setting. |
| Grids | Left and Right move one place. Up and Down move five. L1 and R1 turn pages. |
| Games | A plays the game. Y opens Add to, with a larger view of the game. |
| Search | Up from the top letter row or Down from the bottom row moves to the results. B returns to the keyboard. |
| Menu | Opens the quick panel. B closes it. |

The [menu](../../docs/MENU.md) supplies the rows, actions, favorites and collections.
A small light marks a favorite. Home shows the selected tile and its neighbors, including games
and systems pinned by the player. A missing game keeps its place and can still be edited.
A grid of five items or fewer puts the selection's name underneath. Longer lists put it above
the grid. Game details appear below when available.

The 62 system folders share 33 machine models. Arcade systems share a cabinet. Computers and
game engines use two designs. Twelve models represent games and another eighteen cover Home,
apps and media. A cartridge carries the game picture, a case opens to show the printed disc
and a small disc slides out beside its sleeve. With pictures off or a cover missing, the game
gets a painted label based on its name. The theme includes no game covers.

## Drawing and loading

The [generator](../../tools/nightjar/generate-models.py) builds the silhouettes and paints the
controls, ports and screens. Each texture is 128 pixels wide and takes only the rows it needs,
up to 192. The NJM4 file stores a complete first pose. For a moving part, it stores the changing
vertices in eleven more poses. The software renderer interpolates between them.

The early program contains no model file. The theme waits for the applications marker before
reading the clock settings, models or pictures, even if the animation hold expires. Home and
the browser share a model index. The service loop loads each model when needed, reads it once
for all the folders that share it and gives the selection priority. A press can use an existing
picture immediately. Any press ends the opening, which lasts up to 1.8 seconds.

The [scraper](../../docs/SCRAPER.md) supplies thumbnails first. After 480 ms on the same game
in a grid, or 320 ms without input in a close view, the selected game can use a larger picture.
The menu reads at most 4,096 bytes of it between input checks. Input cancels a partial read.

Once a grid settles, the menu keeps its still rows and repaints only the selection and its glow.
Home updates the area around the object and lights. Pages reuse the dial while the cubes turn.
Motion stops after a minute without input and sets no further animation timer.

## Build and check

The build needs clang, lld, Python, Pillow and NumPy. The film and the host test use Linux and FFmpeg.

```sh
python3 -B tools/nightjar/generate-assets.py --check
sh apps/nightjar/build.sh OUT
python3 -B tools/apps/app.py check OUT
sh kernel/rocknix/tests/test-nightjar.sh
python3 -B tools/look/demo.py nightjar /tmp/nightjar-film
```

Use a fresh output directory. Rebuild both programs and `models.nj` together when changing
formats. The package includes [menu sounds](../../tools/look/sounds.py), licenses and
`card/Bird/app-files/nightjar/models.nj`. The installer does not copy that overlay. For a cold
start, include the contents of `OUT/card/` on BIRD-DATA when preparing the card. The regular
menu looks in `/run/bird/apps/nightjar-<number>/card/` first, then on BIRD-DATA. Without a
compatible model file the menu draws simpler shapes. The film and showcase tools put the
file on their own cards.

The [test](../../kernel/rocknix/tests/test-nightjar.sh) checks both file locations, short and
invalid files, late readiness, picture selection, drawing bounds and a tour of the real menu.
See [Frontends](../../docs/FRONTENDS.md#adding-a-look) for the menu contract.

## Cost

These sizes come from a host build with Apple clang 21 targeting AArch64. The buffers are
capacities. The number of resident pages depends on the library and which pages have opened.

| Item | Bytes |
| --- | ---: |
| Early menu | 407,072 (226,115 with `gzip -n9`) |
| Regular menu | 410,736 |
| NJM4 file | 2,032,800 (790,228 with `gzip -n9`) |
| Models for the 13 showcase systems alone | 539,656 of 2,097,152 available |
| Back buffer and shared still picture | 1,382,400 each |
| Twenty cached objects, including sprites and textures | 1,772,320 |
| Selected sprite | 123,904 |
| Color and depth buffers together | 991,232 |

On the 720-by-480 screen, a settled Home presents 85,248 pixels per moving frame, or 112,896
with pins, out of 345,600. These counts do not measure handheld latency or power.

## Credits and limits

The letters use Inter under the [SIL Open Font License](../../tools/wheelbird/Inter-OFL.txt).
The [theme](../../launcher/nightjar) shares the time zone table with xmbird. Menu sounds follow the
system setting. They have not been checked on a handheld.

The layout, circling lights and opening towers are recognizable references to Sony's menu.
The trade dress, copyright in the arrangement, patents and the name Nightjar have not been reviewed.
The theme uses no Sony code, fonts, sounds, logos or save icons.
