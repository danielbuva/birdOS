# Hummingbird

A theme for the menu in which the Home tiles are glossy charms on a bracelet. The chosen one is larger, swings on its
thread as a small weight does, and comes to rest. Its neighbours get the push a moment later. Inside a root the list
lies on a pale card with that root's charm hanging beside it.

The look is after the sparkle of the early 2000s as it came back around 2026: polished metal, candy enamel, cut
stones and a little glitter, on pearl paper. Every charm is drawn by
[`generate-assets.py`](../../tools/hummingbird/generate-assets.py) from plain shapes, so the art is ours. The letters
are Fredoka (SIL OFL 1.1). Nothing is taken from any brand.

State: in the source, **on no unit**. Host runs and the emulated handheld only: the
[menu check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24, in both animation variants.

## Buttons

| At the top | |
| --- | --- |
| Left or Up, Right or Down | The charm before or after, round at the ends |
| A | Into it |

Inside a root the buttons do what they do in the plain menu.

## The charms

Play a heart, Listen headphones, Read a book, Watch a clapperboard, Create a paint palette, Tools a key, Recent a
pocket watch, Manage a daisy, Quit a moon and star. Favorites is a gold star, Collections a butterfly, any other
tile a cut stone. A game without a picture leaves the root's charm and name beside the list.

## What moves

A press changes the screen in its first frame: the new charm is already large, named and leaning. The swing comes
after and nothing waits for it. A charm set swinging rests after about two and a half seconds (film, host), and then
nothing wakes the processor. A row moved in a list nudges the charm beside it.

Nothing moves before the card is open, nor while the screen is dimmed. Built with `-DLOOK_ANIMATE_AFTER_APPS` nothing
swings before applications are ready either. A press in between changes the screen without the swing. **What differs
between the two, on a computer:** only when swinging can begin. The early program grows by 157 bytes packed. Start
times are not measured. `-DHB_SWING=0` builds one that never moves.

Its menu sounds are small charms touching, from [`tools/look/sounds.py`](../../tools/look/sounds.py), heard only
with menu sounds on.

## Cost

Counted with qemu (instructions of one frame, host). Times on an A53 are estimates from them, **none measured**.

| | |
| --- | --- |
| Early program, gzip -9 | 350 KB; xmbird's is 302 KB. No wallpaper is read |
| A whole frame (at the top) | 7.3 million instructions, about 5 to 7 ms |
| A frame of the swinging bracelet | 5.9 million, about 4 to 6 ms, 60 a second while it swings |
| Memory | One buffer of the screen (1.4 MB), up to 1.1 MB of unpacked charms, and the program |

A charm is kept as 128x128 indexed colour and unpacked the first time it is shown. A swing redraws only the
rectangle the moving charms cover. `-DHB_WHOLE` draws every frame whole, and
[the test](../../kernel/rocknix/tests/test-hummingbird.sh) checks that both give the same film.

**Not there yet:** the clock, game clips, pictures in rows or behind, the colours of the in-game menu, smooth
accented letters (words that need them use the menu's square letters, and **no other language has been looked at**).

## Files

```sh
python3 -B tools/hummingbird/generate-assets.py          # the charms and letters (--sheet OUT.png to see them)
python3 -B tools/look/demo.py hummingbird /tmp/out       # film the real menu on a computer, invented titles
sh apps/hummingbird/build.sh FOLDER                      # the theme's folder
sh tools/look/build.sh hummingbird /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
