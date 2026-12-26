# Converted ES-DE and Batocera themes

A theme for ES-DE or for Batocera's EmulationStation (Knulli and ROCKNIX use the same kind) is turned
into two files ahead of time. One small program of ours, the look `plumage`, draws them. The
start never reads a theme's XML, opens a picture file or shapes a font.

State: in the source, **in no build and on no unit**. Everything below was counted or filmed on a computer.
The emulated-handheld check (`tools/frontend/check.py`) passes with Art Book Next, TechDweeb, Canvas and Cathode. Not for build 20.

```sh
git clone https://github.com/anthonycaccese/art-book-next-es-de THEME
node tools/es-theme/convert.mjs THEME /tmp/pack [variant=NAME] [scheme=NAME] [view=NAME] [subset.NAME=CHOICE]
python3 -B tools/plumage/demo.py /tmp/pack /tmp/film      # the real menu on a made-up card
python3 -B tools/plumage/cost.py /tmp/pack ...            # the table below
sh apps/plumage/build.sh OUT /tmp/pack CREDITS.txt        # a theme folder, as for any app
```

To use it: copy both files of the pack, `start.bird` and `theme.bird`, to `Bird/app-files/plumage/` on the BIRD-DATA
partition, then open Settings > Appearance > Themes > PLUMAGE. The `plumage` package has to be installed. Which checks the file goes
through, and what happens when it fails, is [below](#a-persons-own-theme-in-the-start).

`report.json` beside the pack lists the theme's choices and what it lost. Converting takes 1 to 20
seconds. It needs Node and Playwright's Chromium, which paints; `convert.js` itself is made to run in a page
too, but there is no such page yet, and nothing converts on the handheld.

## What themes use

Counted on 80 ES-DE themes with 565 variants, and 14 Batocera ones (2026-12-24). Share of the 80:

| Part | Themes | Here |
| --- | ---: | --- |
| Pictures; help; texts; battery | 79; 77; 74; 73 | yes |
| Game video | 73 | its place shows the game's one picture |
| Row of systems; row of games; grid of games; list | 62; 51; 36; 43 | yes |
| Badges | 57 | the favorite one only |
| Description; clock; year | 54; 53; 47 | yes |
| Star rating | 44 | no: birdOS has none |
| System video | 20 | no |
| Turned pictures; turned text that changes | 14; 8 | yes; no |
| Wheels | 8 | become a straight row |
| Reflections; animations | 7; 4 | no |

The set covers pictures, texts, help, battery, clock, rows, columns, grids, lists, one picture for each game, the
favorite mark and a game's details from the scraper. Last played, play time, marquees and a second
picture for one game are left out.

## birdOS's own pages

The nine roots take a theme's art for something that means the same (Recent takes "last played") or that suits (Read takes the
Z-machine). A logo that would say something else is replaced by our own word in the theme's
letters. Settings and folders use the theme's plain list, or one of ours where it has none. Search, "Add
to" and the Start page are ours, in the theme's letters on its background. Letters in lists are at least 16 pixels
high, descriptions 13: some themes are made for a television.

## The themes tried

Start is the packed program and first pack; **our own menu is 605 KB** with its wallpaper. "Next system" is what is
read from the card for it, usually before it is asked for. A frame is x86 instructions
(callgrind, `cost.py`); one xmbird frame is 12 million by the same count, ours 0.3 million for a page and
0.05 million for a move. Only frames that change something are counted. "-": the walk met no list there.

| Theme | Start | On the card | A frame, usual / most | A move in a list | Next system, usual / most | Lost, besides ratings |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [Cathode](https://github.com/hplant6/cathode-es-de), `scheme=classic-red-novid` | 598 KB | 30.8 MB | 1.3 / 8.0 M | 1.6 M | 254 / 265 KB | videos, animated frame, reflections, marquees, play time. "Played" and "Completed" are painted on its list and stay empty |
| [Iconic](https://github.com/Siddy212/iconic-es-de) | 576 KB | 30.7 MB | 0.4 / 7.4 M | 0.6 M | 215 / 278 KB | last played, play time |
| [Canvas](https://github.com/Siddy212/canvas-es-de) | 590 KB | 14.6 MB | 3.1 / 11.6 M | 0.6 M | 29 / 179 KB | an animation, last played, play time |
| [TechDweeb](https://github.com/anthonycaccese/techdweeb-es-de) | 388 KB | 1.1 MB | 0.2 / 4.6 M | 0.9 M | 5 / 53 KB | marquees, its sounds |
| [MinUI Menu](https://github.com/anthonycaccese/minui-menu-es-de) | 298 KB | 0.1 MB | 0.3 / 2.6 M | 0.3 M | 0 | nothing |
| [Analogue OS Menu](https://github.com/anthonycaccese/analogue-os-menu-es-de) | 278 KB | 0 | 0.4 / 2.6 M | 0.4 M | 0 | nothing |
| [Art Book Next](https://github.com/anthonycaccese/art-book-next-es-de) | 602 KB | 4.7 MB | 8.6 / 8.9 M | 0.6 M | 50 / 92 KB | nothing |
| [Carbon](https://github.com/fabricecaruso/es-theme-carbon), `view=detailed` | 489 KB | 2.2 MB | 2.1 / 5.9 M | 0.7 M | 17 / 24 KB | boxes of parts, text that is turned |
| [Knulli](https://github.com/symbuzzer/es-theme-knulli) | 435 KB | 1.7 MB | 0.3 / 3.0 M | 0.9 M | 5 / 12 KB | nothing. Systems are written, not drawn as logos |
| [NSO Menu](https://github.com/anthonycaccese/nso-menu-interpreted-es-de) | 532 KB | 4.2 MB | 1.6 / 5.4 M | - | 48 / 104 KB | the last game's screenshot on the systems page |
| [Alekfull NX](https://github.com/anthonycaccese/alekfull-nx-es-de) | 570 KB | 21.8 MB | 3.9 / 7.1 M | 0.5 M | 174 / 237 KB | last played, how often |
| [Epic Noir Next](https://github.com/anthonycaccese/epic-noir-next-es-de) | 433 KB | 2.1 MB | 0.1 / 2.9 M | - | 22 / 31 KB | the last game's screenshot on the systems page |
| [Diamond](https://github.com/Weestuarty-es-de/diamond-es-de) | 598 KB | 26.4 MB | 2.1 / 8.9 M | 0.5 M | 208 / 278 KB | text that is turned |

**Estimates, never measured on a handheld.** At [42 ms per MB](BOOT_STAGES.md#the-initramfs) all of them load no later than our
menu. 278 KB take about 12 ms from the card, besides unpacking. If xmbird's
frame is 5 ms, the heaviest here is 5 ms and the copy to the screen. Memory: 12.5 MB more than our menu when its
picture store is full (9 MB, taken as pictures come).

**Against a theme made by hand.** [Art Book Next by hand](../apps/artbook/README.md) needs 8.2 million for its
root page and 1.0 for a game list, and starts from 369 KB. Converted it needs 8.6, 0.6 and 602 KB: its drawing is
no longer dearer, its start is.

## Only what changed is drawn

A page is first written down as a list of things (a picture here, a text there), each with a number made from
all that shows and the box it fills. The list is compared with the last frame's. What is new or gone gives up to ten
rectangles, and only those are drawn and copied. Above three quarters of the screen all of it is. `hostile.py` and a film with
`BIRD_LOOK_FLAGS="-DPL_MEASURE -DPL_COMPARE"` draw every frame both ways and compare: no pixel differed in the 13
themes. In code: [paint.h](../launcher/plumage/paint.h).

**A frame has an end.** A file could ask for 64 grids of full-screen pictures. The list counts the pixels it will draw and
the pictures it unpacks, and takes nothing more after 16 screens (`PL_WORK`). The real themes need 5.2 at most.

## What a press does

The next frame is drawn at once with the pictures that are in memory. One that is missing leaves the last background
standing and never holds up the frame. Pictures are read one at a time between frames: first those on the
screen, then the neighbors on the side one is moving to. A row slides for 180 ms, one step in on the first frame. Nothing
wakes up while nobody presses. Until applications are ready only the start's file is used.

## The files

`theme.bird` is on the card (`Bird/app-files/plumage/`), `start.bird` in the early archive (`/opt/bird/theme/`). It holds
the roots only: Play's page first, then as much as fits. It is at most 355 KB packed, so that program and file stay under
our own menu's size. Where Home's picture is too big for that (Cathode, Diamond), first the large letters go
without accents, then the picture gets fewer colors. The card brings all of it once applications are ready. Both are the
same format, "BLK1": [pack.js](../tools/es-theme/pack.js) writes it,
[pack.h](../launcher/plumage/pack.h) reads it. **Change them together.** Pictures are at their size on
the 720x480 screen, 256 colors for every 32 lines, packed with LZ4 one by one.

Without a pack, or with a broken one, the plain menu is drawn.

## A theme is a stranger's file

| Where | What holds |
| --- | --- |
| XML | A reader of our own without DOCTYPE, entities or outside files. 2 MB and 200,000 elements a file, 64 deep, a limit on includes |
| Conditions in Batocera themes | A small evaluator of ours. Nothing is run as JavaScript |
| Paths | Never outside the theme; links are left out |
| Pictures | Size read before opening, with a limit. SVG is opened as a picture, where scripts and outside files don't work. The browser is offline and gets the theme's files only |
| The finished pack | Every number is checked before use. `test-plumage.sh` draws damaged and hostile packs under the compiler's checks, five of them made to be as slow as they can. `tools/plumage/reader.c` gives the reader random files: 426,000 tried on 2026-12-24, none crashed or hung |

## Whose art it is

We convert what a person adds to their own card. No theme or converted pack is in this repository, and none is shared.
A pack could be offered only if its license allows it, with the author's credits in the package (`build.sh` refuses
to go without). As read on 2026-12-24:

| Theme | License |
| --- | --- |
| Art Book Next, Alekfull NX, NSO Menu, TechDweeb | CC BY-NC-SA, by their README |
| Carbon, Diamond | CC BY-NC-SA, by their license text |
| Canvas, Iconic | Conflicting: the LICENSE file is CC0, the README says CC BY-NC-SA |
| Knulli | GPL-3.0, some logos CC BY-NC-SA 4.0 |
| Cathode, MinUI Menu, Analogue OS Menu, Epic Noir Next | None found |

A license on a theme does not cover what others own in it: Iconic, Alekfull, Canvas and Art Book Next show
characters from commercial games, and nearly all show console makers' logos.

## A person's own theme in the start

Early files need a build key's signature, and a converted theme has none. The owner allowed it on 2026-12-24, after build 20.
Tested on a computer and in an ARM guest, in no build. Both files of the pack go to `Bird/app-files/plumage/`, and the
installed package's row on Settings > Appearance > Themes takes them. With no `start.bird` there it starts what the package brings:
the one we give out brings no theme and shows the plain menu.

1. **Size.** `start.bird` is at most 512 KB, and the finished start grows by no more than a [start picture](START_PICTURE.md#what-it-costs-a-start) may. The card checks both.
2. **Work.** A frame has an end to what it may draw.
3. **Tried first.** Before it is chosen, and when an update or a new version of the package makes the start anew, the signed
   program draws every page of the file once: `menu --try FILE` (`look_try` in
   [plumage.h](../launcher/plumage/plumage.h)). It draws into memory, touches no screen, button or card, gives up root and
   stops after five seconds by itself; [`themes.py`](../kernel/rocknix/provision/themes.py) stops it after eight. 0 means it may be chosen, 1 no
   file for us, 2 more on a page than a frame may draw, 3 it could not give up root; a signal means it would have done that to
   the start. The bytes that were tried are the ones that are taken. All 13 themes give 0 (the program for the handheld, under qemu).
4. **One failure is enough.** When the menu that draws it crashes, or shows nothing for 20 seconds, the supervisor gives the start
   our menu for good (`themes.py failed`) and says so. The file stays, so it can be chosen again. A signed theme keeps its start and
   gets ours only until the next one. After a hang with a picture L2+R2 does it.

Two limits. Only `start.bird` is tried first, not `theme.bird`, which the same menu reads once storage is there: a bad one ends in
point 4. And with only `theme.bird` on the card the start is the signed package's, so a bad file stops the menu at every start,
with ours after it each time, until the row leads back or the file is gone.

Another file on the card does not change the start by itself, but the menu after a game already draws the new one. The row then first
asks "START WITH THE NEW THEME FILE?", which needs no restart.

## Open

* `start.bird` by the person's own converter, in a start on a handheld (TH9 and TH10 in [FRONTENDS](FRONTENDS.md#on-a-handheld)).
* A page that converts in the browser, and choosing among several converted themes.
* Times, memory and battery on a handheld.
