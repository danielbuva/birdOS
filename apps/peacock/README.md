# Peacock

A [look](../../docs/FRONTENDS.md#adding-a-look) for the menu: one level at a time, as a row of very large
cards. The chosen card stands in the middle, its neighbors half as large at both sides. A opens a card
and the next level rises out of it; B lets it fall back. **In the source, in no build, on no unit.** It opens
on your games, as large art; Settings > Appearance > Home can put the whole menu there instead.

The idea of a menu that is mostly large art, one level at a time, with moving changes between levels, is
that of **iiSU** for the AYN Thor. It states no license and we have only read about it: no code, picture
or layout is taken from it. The code and the drawings here are ours; the letters and icons are
[xmbird's](../xmbird/README.md) (M PLUS 1p, OFL).

## What a card shows

| For | Card |
| --- | --- |
| A game with a [picture](../../docs/SCRAPER.md) | The picture, up to 440x344 |
| A game without one | Drawn from its name: one of twelve color pairs, one of six patterns, its first letters very large, its system |
| A system | Its name, large, and how many games |
| A row of the menu | A large emblem in its root's color |
| A setting | Its value, large, between arrows |

The same name always draws the same card. With no scraper app, or Pictures set to Off, every game gets
the drawn card. The setting's other choices (Beside, Behind, In rows) all show the large card.

## Buttons

As in the plain menu. The row lies across the screen, so **Left and Right** step one card, as Up and
Down do. On a setting they change it. L1, R1, L2 and R2 jump as they always do.

## A press never waits

* The next frame answers a press. Animations start part of the way along, a new press takes over from
  wherever the row stands, and nothing is queued behind a movement.
* No picture is read on a press. A game shows its drawn card at once; after the row has rested 90 ms the
  pictures are read one for each turn of the loop (the chosen game's first, then its neighbors'), so the
  buttons are looked at between two reads. The chosen one fades in.
* Nothing is read before the card is open, and at rest nothing wakes.
* The first frame of a start carries the chosen card alone; the neighbors follow in the next turn.

One read is not split: the first picture of a system also reads that system's table, as the plain menu
does.

## What it costs

Counted on a computer: AArch64 instructions in qemu. **No handheld has run it**, so the times are
estimates.

| | Instructions |
| --- | --- |
| The first frame of a start | 8 million (estimate: 6 ms) |
| The first frame and the neighbors after it | 21 million |
| A frame of a slide | about 5 million to 8 million (estimate: 4 to 7 ms of the 16.7 between refreshes) |

| Early program, gzip -9 (host) | |
| --- | --- |
| As built | 307 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 270 KB less to load. It draws more for its
first frame than our menu does, so which starts sooner is not known. Its cards take about 4 MB of memory
more while the menu is up.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, every press cuts straight to its end and no picture is read until
applications are ready. With no press the two builds differ by 70,000 instructions (the held one looks
every 0.1 s, at most for 10 s) and by 0.2 KB of program. **With one Right pressed before apps are ready,
the first runs 40 million instructions and the second 7 million** (host). What that does to the time until
games are ready has to be measured on a handheld.

## Build and check

```sh
sh apps/peacock/build.sh /tmp/peacock                      # the theme's folder
python3 -B tools/look/demo.py peacock /tmp/out                # a film of a made-up card
./run-host-tests.sh peacock
```

The test films a tour with and without movement: every screen at rest is the same, pixel for pixel. In the
emulated handheld `tools/frontend/check.py` passes (`adaaa=10 uaa=22 uaua=11`): it is usable only once the
buttons work, holds the card for 12 ms and does not wake in quiet seconds.

**Owed on a handheld:** time to a usable menu and to ready games in the three builds of the joint trial
([`tools/look/trial.py`](../../tools/look/trial.py): as built, after apps, cuts), frame times, tearing
(a moving frame waits for the panel's blank and then writes top down), and the look on the real screen.

**Not there:** game clips, the in-game menu's colors, the clock. Russian, Japanese,
Korean and Chinese use the plain menu's letters.

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
