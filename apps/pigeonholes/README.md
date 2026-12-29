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

Each Home tile has its own illustration and colors. The blue outline and
the hand show which tile a press will open. The machine rises from the
bottom of each console tile. Inside a list the right button shows your
place on the page and, for longer lists, the page number.

Games use a crop of the box art from [Scraper](../../docs/SCRAPER.md).
Open the tile to see the whole cover, title and available details such
as maker, year, genre and number of players. A game without a cover gets
a colored title card. A favorite star leaves room for the title.

The demo card can also supply logos and screenshots. A logo appears
over colors from the cover, with the screenshot faintly visible behind
it. The demo prepares separate sizes for the tile and the open game.
When a logo is missing it can set the name in two colors. Scraper
doesn't fetch logos.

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

On a Mac with Clang 22.1.8 the early program was 642,984 bytes, 257,693
compressed with gzip at level 9. The art file was 1,292,380 bytes.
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
| `PIGEON_SCENE_MS` | Up to 1,800 ms after a press. The light on a fixed picture ends after 1,120 ms. |
| `PIGEON_PREVIEW` | 1 to open a game before starting it |

Zero turns off the corresponding movement or preview.

## Build and check

[art.py](../../tools/pigeonholes/art.py) draws the pictures. After editing
them, run the generator with Python, NumPy and Pillow and commit the header.
Font and image library versions can change the packed offsets. The package,
film and web preview each build the program and its art file together.
Rebuild the whole Pigeonholes package after changing the pictures, fonts
or generator. Keep both menu programs and `art.bird` from the same run.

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
no Nintendo files or branding. [M PLUS 1p](../../tools/pigeonholes/MPLUS1p-OFL.txt)
and [Nunito](../../tools/pigeonholes/Nunito-OFL.txt) are distributed under
the SIL Open Font License. Both licenses travel with the package.

Game covers, logos and screenshots used in demonstration footage come
from libretro-thumbnails and belong to their respective owners. The theme
package includes none of them. The design and name have no trademark or
patent clearance.
