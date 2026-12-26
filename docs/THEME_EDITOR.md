# Theme maker

A page, `create.html`, where a person makes a theme: from an empty screen, or from a theme made of the same
parts. The preview is the menu itself built for the browser ([look-web](../tools/look-web/README.md)).

**State:** the page is built. The part of the menu that draws such a theme is **in no handheld build**: it is
compiled only with `PL_PROGRAMS=1`, which the page's preview and the tests use.

## How it fits together

| Piece | Where |
| --- | --- |
| Parts, settings and the three remakes | `site/create/model.js`, `templates.js`, `create.js` |
| The parts written out as a small program, compiled to bytes | `tools/theme-script/compile.js` |
| Pictures, letters and the program in one checked file | `tools/theme-script/build.js`, a converted theme's format ([ES_THEMES](ES_THEMES.md)) |
| The machine that runs the program inside the menu | `launcher/plumage/script.h` |

A theme is data, never the person's own machine code. The program sees the menu (rows, the chosen one, where
you are, the clock, the battery) and can only draw: boxes, fades, circles, lines, triangles and four-sided
shapes, words, pictures and a game's picture. It cannot open, write or start anything. It can set which way the
D-pad moves through the rows. The screens for search, adding to a list and choices stay the menu's own.

The editor's parts are those shapes, plus: one for each row (list, row, grid, or a set number placed by
formula), a turning cube, a stroke of characters and a cloud of characters. Every number takes a formula, and
most can glide to a new value. The same program can be edited as code.

## What it costs

Measured on a computer. Nothing is measured on a handheld.

* The menu program, packed: 0.4 KB more without programs (paint.h grew), about 10 KB more with them.
* Three remakes against the looks they copy, over one walk of the menu:

| | Instructions to draw, original / remake | Start files packed, original / remake |
| --- | --- | --- |
| Halcyon | 16 M / 38 M | 139 / 197 KB |
| birdcube | 85 M / 62 M | 145 / 166 KB |
| Treecreeper | 10 M / 45 M | 80 / 159 KB |

So a made theme starts 20 to 80 KB heavier than a look written in C, mostly its letters, and two of the three
take two to four times the work to draw. Memory is that of a converted theme, not yet compared.

The remakes are close, not identical. The bonsai does not grow with the hours played, and the cube shows
words on its face in place of each row's picture.

## What it cannot make

* Pictures or words turned, tilted or bent: cover shelves and wheels in perspective, page turns.
* Effects worked out pixel by pixel, such as liquid, wax, water or ripples.
* Zooming or sliding the whole screen as it was.
* Anything from data the program is not given: hours played, sightings, several games' pictures of different systems.
* Sound and video.
* New buttons, pages or places in the menu.

Only the three looks above are remade. Each other look is more work, and one that needs something in this list
needs a new shape or a new fact in the machine first.

## Safety

The menu runs as root and a theme can come from a stranger. The machine checks each step's kind when loading,
every index when running, and stops a frame that takes too many steps. A program that fails is replaced by a
plain list. The start's safeguards for a person's own file apply ([ES_THEMES](ES_THEMES.md#a-persons-own-theme-in-the-start)).
Tried with 300,000 random programs under the address and behaviour checkers on 2026-12-26 with no fault;
`test-plumage.sh` tries 3,000 each run. That is not a review: one is owed before a build carries it.

## Owed

* The owner's and the coordinator's word on the price before a handheld build carries it.
* The `plumage` package on a card: no download installs it.
* A review of `script.h`, a fuzzer that follows coverage, and a run on a handheld.
