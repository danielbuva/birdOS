# Bellbird

A theme for the menu: a night at an arena. Pages are a huge light-bulb scoreboard, lists of games
and media are broadcast lineup cards beside the lit one's player card, striped graphics sweep across
a new page and the floodlights come on at the start. The bellbird is the loudest bird there is. No
league, team, network or sponsor, real or invented. Art, bulb letters and sounds are our own.

State: in the source, **on no unit**. Host runs and the emulated handheld only.

## What it does

The menu moves as ours does: the same buttons, tree, lists, search, settings and Start page.

| Screen | How it looks |
| --- | --- |
| Pages, settings, search, "Add to" | The scoreboard: amber bulb letters, the chosen line a field of lit bulbs |
| Games, favorites, recent, collections, media | Seven lineup cards, numbered, and a player card with the lit one's picture and whole name |
| A game without a picture | A shirt with its number, in its system's colour. A card without any pictures looks finished |
| A new page | Three stripes sweep over it, left to right going in and back again coming out |
| The start | The two floodlight banks strike, falter and catch, once; later menus of the same start find them lit |

**A press is on the screen in its first frame.** The new page is drawn whole before the stripes
cross it, and the lamps light beside a board that already reads and works. A moved row redraws the
two rows, the player card, the title and the bottom strip, not the screen.

**Sounds** of its own, played as any [look's sounds](../../docs/FRONTENDS.md#a-looks-sounds) while menu
sounds are on: a relay for a move, a small crowd and two horn notes for A, two low drum taps for B,
a buzzer for an error, all under 0.4 s ([`sounds.py`](../../tools/look/sounds.py)). **Never heard on a
handheld.**

## Ways to build it, for measuring

| Build | What moves |
| --- | --- |
| as is | Sweeps from the first press. Lamps once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Nothing until applications are ready (10 s at most), then the lamps light |
| `-DBB_STILL` | Nothing, ever. The lamps are lit from the first frame |

[`trial-variants`](../../tools/bellbird/trial-variants) adds the last one to the shared trial on A.
The start-time difference between the first two is **not measured**: it needs a handheld. On a computer
they differ in when things move and by about 300 bytes of program.

## Cost

Counted on a computer (qemu, instructions); times are estimates, **nothing is measured on a
handheld**, and neither is battery use.

| Frame | Instructions | On an A53, estimate |
| --- | --- | --- |
| A whole scoreboard | 4.4 million | about 3 ms |
| One frame of a sweep, a new one every 16 ms for 220 ms | 1.8 million | about 1.3 ms |

The lamps redraw only the top 66 rows, for 0.76 s. At rest there is no timer (0 wake-ups in 4 quiet
seconds in the emulated handheld). It needs no wallpaper. Early program, gzip -9: about 257 KB,
against our menu's 577 KB with its pictures, so about 13 ms sooner by the
[size rate](../../docs/FRONTENDS.md#size-is-the-start-time) (estimate).

## Files

| | |
| --- | --- |
| [`launcher/bellbird/`](../../launcher/bellbird) | The look |
| [`tools/bellbird/`](../../tools/bellbird) | Letters, the film's button script and card |
| Font of the broadcast graphics | [Barlow Condensed](../../tools/bellbird/Barlow-OFL.txt), SIL Open Font License, leaned over by the generator. The bulb letters are ours, drawn in the same script. The time zones are xmbird's table |

```sh
python3 -B tools/look/demo.py bellbird /tmp/out     # film the real menu on a computer
sh tools/look/build.sh bellbird /tmp/bb             # both programs
sh apps/bellbird/build.sh FOLDER                    # then pack it, as for xmbird
```
