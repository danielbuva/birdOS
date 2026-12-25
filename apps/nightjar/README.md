# nightjar

A theme for the menu in the manner of the PS2's system menu and browser: lights circling each other in the dark, pages
beside twelve rods of glass, a grid of small turning things for games, saves and music, and towers of light at the start.
It is our own work and takes nothing from Sony: no icons, shapes, sounds, font, code, pictures or names of theirs. The
name is a suggestion (the owner has not picked it); a nightjar is a bird of the dark.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## Buttons

| Screen | |
| --- | --- |
| Home and pages | Up and Down move, A opens, B goes back, Left and Right change a setting |
| Grids (systems, games, media, Recent, Favorites, collections) | The D-pad moves in both directions, L1 and R1 nine at a time |

Everything else does what it does in the plain menu.

## What it shows

One light for each row of Home, the chosen one bright. Each system is a memory card and each game a cartridge in a
colour of its own; songs, books, films, folders and collections have their own shapes. A game's picture stands at the
right of the grid. The hour and the battery, top right.

**Not there yet:** towers that grow with what has been played (birdOS has
a [play history](../../docs/PLAYTIME.md) that could drive them), game clips, the colours of the in-game menu, accented
letters in Spanish and Portuguese (those words use the plain menu's letters).

## Moving, and when

Nothing moves before the card is open. After that the lights and shapes move for a minute after the last press, then the
screen is still and nothing wakes up. The towers rise for 1.8 s once the card is open, on a start only, and any press
ends them. Buttons work the whole time. Nothing is decided about holding any of it back; [`trial.py`](../../tools/look/trial.py)
measures the variants on a handheld: as built, `-DLOOK_ANIMATE_AFTER_APPS`, no towers, and still
([`trial-variants`](../../tools/nightjar/trial-variants)). `look_may_animate()` covers the towers too.

## Cost

Nothing here is measured on a handheld.

| | |
| --- | --- |
| Early program, gzip -9 | 272 KB, 55 KB more than ours. A theme start leaves out our 388 KB wallpaper, so about 333 KB less to load: about 14 ms sooner (estimate) |
| One whole frame | 6.3 million A64 instructions (grid), 8.0 (Home), 9.1 (page), counted with qemu on a computer. About 4 to 7 ms on an A53 at full clock, plus the copy (estimate) |
| While moving | 30 frames a second, each a whole frame: about a fifth of one core (estimate). The towers ask for 60 a second at 14.8 million a frame: more than half a core for 1.8 s (estimate). **Battery cost not measured** |
| Memory | About 1.5 MB more than the plain menu (one screen's buffer and the letters) |

The wave-only redraw of [xmbird](../xmbird/README.md) has no like here: the whole ground moves. If the trial shows the
cost matters, the first thing to try is redrawing only the lights and the chosen shape over a kept ground.

### Drawn live, not from pictures

| | Live | Pre-made |
| --- | --- | --- |
| Size | Part of the 55 KB | 318 KB gzip for the icons alone (10 shapes, 32 turns, 84 px, coverage and shade), about 13 ms of every start (estimate) |
| 15 icons in a frame | 2.1 million instructions (qemu) | About 0.9 million to copy them (estimate) |

So pictures would save about a millisecond a frame and cost six times the program's growth. It draws live.

## Legal

A clone of a look is the owner's decision to carry, and this is not legal advice. What remains:

* **Look and layout.** The towers, the circling lights and the browser's grid are recognisably Sony's menu. Trade dress
  and copyright in the arrangement have not been assessed.
* **Patents.** None has been searched for this menu.
* **Name.** "nightjar" has not been checked against trademarks. Nothing calls itself PlayStation or PS2, and the public
  page should not either.
* **Letters.** Jura, SIL Open Font License ([`Jura-OFL.txt`](../../tools/nightjar/Jura-OFL.txt)).

## Files

| | |
| --- | --- |
| [`launcher/nightjar/`](../../launcher/nightjar) | The look ([how a look plugs in](../../docs/FRONTENDS.md#adding-a-look)). It reads xmbird's table of time zones |
| [`tools/nightjar/`](../../tools/nightjar) | Letters (generator), the film's tour, trial variants |

```sh
python3 -B tools/look/demo.py nightjar /tmp/out     # film the real menu on a computer, invented titles
sh tools/look/build.sh nightjar /tmp/nj             # both programs
sh apps/nightjar/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY nightjar-1.birdapp BUILD_KEY
# the frontend check, in an emulated handheld:
sh tools/look/build.sh nightjar /tmp/njg -DLOOK_GUEST -DNJ_ALIVE_MS=1000U -DNJ_OPENING_MS=1000U
tools/frontend/check.py KERNEL MODULES /tmp/njg/bird-launcher-early /tmp/njg/bird-launcher OUT adaaa=10 ddddddaa=22
```

That check passed on 2026-12-24 (Ubuntu 24.04's 6.8 kernel).

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
