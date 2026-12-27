# Theme maker

A page, `create.html`, where a person makes a theme: from an empty screen, or from a theme made of the same
parts. The preview is the menu itself built for the browser ([look-web](../tools/look-web/README.md)).

**State:** the page is built. The part of the menu that draws such a theme is **in no handheld build**: it is
compiled only with `PL_PROGRAMS=1`, which the page's preview, the tests and the [wren package](../apps/wren/README.md) use.

## How it fits together

| Piece | Where |
| --- | --- |
| Parts, settings and the three remakes | `site/create/model.js`, `templates.js`, `create.js` |
| The parts written out as a small program, compiled to bytes | `tools/theme-script/compile.js` |
| Pictures, letters and the program in one checked file | `tools/theme-script/build.js`, a converted theme's format ([ES_THEMES](ES_THEMES.md)) |
| The machine that runs the program inside the menu | `launcher/plumage/script.h` |

A program can also ask what [Playtime](PLAYTIME.md) has added up (`played(row)`, `playedAll()`, in minutes). It
is read once, after applications are ready, so a game of the same boot may not be in it yet.

A theme is data, never the person's own machine code. The program sees the menu (rows, the chosen one, where
you are, the clock, the battery) and can only draw: boxes, fades, circles, lines, triangles and four-sided
shapes, words, pictures and a game's picture. It cannot open, write or start anything. It can set which way the
D-pad moves through the rows. The screens for search, adding to a list and choices stay the menu's own.

The editor's parts are those shapes, plus: one for each row (list, row, grid, or a set number placed by
formula), a turning cube, a stroke of characters and a cloud of characters. Every number takes a formula, and
most can glide to a new value. The same program can be edited as code.

## What it costs

Measured on a computer. Nothing is measured on a handheld.

* The machine is in its own package, so `plumage`, which draws converted themes, pays nothing for it. Packed,
  the early menu program is 110 KB for `plumage` and 128 KB for `wren`: 18 KB more, about 1 ms of card read at
  [42 ms a MB](BOOT_STAGES.md#the-initramfs), calculated and not timed.
* Three remakes against the looks they copy, over one walk of the menu:

| | Instructions to draw, original / remake | Per drawn frame, remake | Start files packed, original / remake |
| --- | --- | --- | --- |
| Halcyon | 16 M / 23 M | 0.11 M | 143 / 172 KB |
| birdcube | 85 M / 54 M | 0.17 M | 148 / 154 KB |
| Treecreeper | 10 M / 25 M | 0.04 M | 83 / 150 KB |

The counts are x86. A frame at 60 a second has some 25 million cycles of one core, so the step counts leave
room; what memory traffic costs on the handheld is unmeasured. The start file carries letters without accents,
which the card's file brings moments later. What is left of the difference is mostly the menu that draws
converted themes and programs, which is larger than a small look's own program.

The remakes are close, not identical. The bonsai grows more leaves with the hours played, not more branches, and the cube shows
words on its face in place of each row's picture.

## What it cannot make

* Curved or bent surfaces, such as a page turning. (Words and pictures can be turned and stretched, and a
  picture or a game's picture laid into any four corners. This is flat mapping, not true perspective, and
  glide of an angle is in whole steps. Letters in the menu's own lettering for other scripts stay straight.)
* Effects worked out pixel by pixel, such as liquid or wax. There are two that change what is under them: a
  ripple and a mirror below a line ("Water below a line" in the editor). With either on the screen, all of it
  is drawn again for each frame, which is the most a theme can cost; its power on a handheld is unmeasured.
* Zooming or sliding the whole screen as it was.
* Anything from data the program is not given: sightings, several games' pictures of different systems.
* Video, and music. A theme can have short sounds of its own for moving, opening, going back and two other
  presses: the editor makes them the handheld's kind of WAV and puts them in `Bird/app-files/wren/sounds/`,
  where `themes.py` takes them as it takes a look's ([FRONTENDS](FRONTENDS.md)).
* New buttons, pages or places in the menu.

Only the three looks above are remade. Each other look is more work, and one that needs something in this list
needs a new shape or a new fact in the machine first.

## Safety

The menu runs as root and a theme can come from a stranger. When a program is loaded, every step, jump and call
of the menu's functions is checked, and a version number refuses one made for a newer menu. When it runs,
every index is checked, and a frame ends after a set number of steps or 100 ms. A frame that is only late is
left out; five in a row, too many steps or a failed check stop the program, and a plain list takes its place, as
it does for a theme that draws nothing, with a program or without one, and while the first picture is late. A program is read from the start's copy alone, the one that was tried;
the card's file brings pictures and letters. The panel on the Menu button is the menu's own and has **Built-in
menu** ([MENU](MENU.md#the-quick-panel)), so a theme that shows nothing one can use has a way out besides L2+R2.
The menu's messages have room a theme cannot fill. Nothing a theme moves goes on 60 seconds after the last press. The start's safeguards for a
person's own file apply ([ES_THEMES](ES_THEMES.md#a-persons-own-theme-in-the-start)).

A separate review on 2026-12-26 found no way to read or write memory or files. It found that a frame's time was
not bounded and that the trial before a theme is chosen is easy to pass: both limits above answer the first.
The trial is only a filter. Random programs go through the address and behavior checkers
(`test-plumage.sh`). A second review, the supervisor's, read `script.h` twice on 2026-12-26; its repairs are in.
[fuzz.c](../tools/plumage/fuzz.c) follows coverage over programs, a pack's tables and whole files, with the same
checkers. On 2026-12-26 (commit 9d81accc) it ran 1.4 million inputs in 29 minutes on four cores of a computer and
found no fault. That is a sample, not a proof.

A theme can still be ugly or unreadable. Holding L2 and R2 at a start leads back to our menu.

## Owed

* The owner's and the coordinator's word on the price before a handheld build carries it.
* The `wren` package on a card: no download installs it, and its files go to
  `Bird/app-files/wren/`. `themes.py` takes them as it takes a converted theme, under the name `own-theme-made`,
  with the same size limit, trial and way back ([ES_THEMES](ES_THEMES.md#a-persons-own-theme-in-the-start)).
* A run on a handheld: the time a frame takes, a start with a made theme, a crash on purpose, and L2+R2.
