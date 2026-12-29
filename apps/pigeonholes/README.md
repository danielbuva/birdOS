# Pigeonholes

Pigeonholes shows the [menu](../../docs/MENU.md) twelve tiles at a time.
A hand points to the lower edge of the chosen tile. Its angle depends on where
the tile is. It leans into a move, settles and presses down when you press A.

## Buttons

| Button | On the grid | With a tile open |
| --- | --- | --- |
| D-pad | Move between tiles. Left and right continue onto the next page. | Left and right choose a button or change a setting. |
| L1, R1 | Turn a page. | Go to the game beside this one. |
| A | Enter a folder or open a tile. | Press the chosen button. |
| B | Go back. | Close the tile. |

On Home, press Down below the last row to reach the shortcuts. The gear
opens Settings, the card opens Play and the clock opens Recent. A shortcut
appears only if its row is available. Press Up to return to the grid.

Games, settings and power actions open before they take effect. When you
come back from a game, its tile is open. One press of A starts it again.
Y, X, Start, Menu and L2+R2 work as in the plain menu.

## Pictures and sound

Home has blue illustrations. Each console shows part of the machine.
Games use a crop of the box art from [Scraper](../../docs/SCRAPER.md).
If a game has a logo too, the tile shows it over colors from the cover.
The film can supply logos and screenshots. Scraper doesn't fetch logos.
A game without a picture still has its name, and opening it shows any
available details such as the maker, year and number of players.

The [menu sounds](../../tools/look/sounds.py) are short tones made for this
look. They follow the [menu sounds setting](../../docs/FRONTENDS.md#a-looks-sounds).

## What the menu loads

The early program holds the Home pictures, hand, buttons and the letters
needed to draw the first screen. The other scenes and large letters are in
`Bird/app-files/pigeonholes/art.bird`. The menu waits for applications to
be ready before reading pictures, game details or clock preferences.
The [shared wait](../../launcher/bird-look-run.h) ends after ten seconds
if the ready marker never arrives. The menu checks for input between
128 KiB reads. Names work even if the art file is missing or has the wrong tag.

On a Mac with Clang 22.1.8 the early program was 741,792 bytes, 249,988
compressed with gzip at level 9. The art file was 1,018,233 bytes.
These are build sizes. Start time, frame cost, memory and battery use
on a handheld are unmeasured.

The hand starts moving on the first frame. A move within a page redraws
the two affected tiles and the foot. The hand can move over that picture
without redrawing the grid. The chosen tile catches the light once, then
rests. The lit screen wakes once a minute for the clock. When dimmed the
look asks for no wake-ups.

| Build setting | Default |
| --- | --- |
| `PIGEON_CURSOR_MS` | 150 ms plus travel time, up to 320 ms in all |
| `PIGEON_SLIDE_MS` | 240 ms to turn a page |
| `PIGEON_ZOOM_MS` | 260 ms to open a tile |
| `PIGEON_SCENE_MS` | 1,800 ms of movement after a press |
| `PIGEON_PREVIEW` | 1 to open a game before starting it |

Zero turns off the corresponding movement or preview.

## Build and check

[art.py](../../tools/pigeonholes/art.py) draws the pictures. After editing
them, run the generator with Python, NumPy and Pillow and commit the header.
Font and image library versions can change the packed offsets. The package,
film and web preview each build the program and its art file together.

```sh
python3 -B tools/pigeonholes/generate-assets.py
python3 -B tools/pigeonholes/generate-assets.py --check
sh apps/pigeonholes/build.sh /tmp/pigeonholes
./run-host-tests.sh pigeonholes
python3 -B tools/look/demo.py pigeonholes /tmp/film
BIRD_NO_LOGOS=1 python3 -B tools/look/demo.py pigeonholes /tmp/boxes
```

For the [frontend check](../../docs/FRONTENDS.md#adding-one), build
a separate package with `BIRD_LOOK_FLAGS=-DLOOK_GUEST`. Give the check
`early/menu`, `bin/menu`, the plan `aaaaa=10` and the following card file
from the package. The fifth press starts the game.

```sh
--card card/Bird/app-files/pigeonholes/art.bird:app-files/pigeonholes/art.bird
```

## Artwork and rights

The layout takes inspiration from the Wii Menu. The rounded grid, curved
bar, corner buttons, clock, numbered hand and opening motion are recognizable
similarities. The drawings, sounds and code are our own. The theme uses
no Nintendo files or branding. The letters come from M PLUS 1p under the
[SIL Open Font License](../../tools/pigeonholes/MPLUS1p-OFL.txt).

Game covers, logos and screenshots used in demonstration footage come
from libretro-thumbnails and belong to their respective owners. The theme
package includes none of them. The design and name have no trademark or
patent clearance.
