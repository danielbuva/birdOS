# Violetear

The menu as tiles of thin boxes on near-black, soft violet with cyan and magenta. The list is on the left, what it
points at is on the right, and small tiles hold the clock and the battery. Every level deeper divides the screen
another way. The violetear is a violet hummingbird with a coloured ear patch.

The mood and the split of the screen come from [diinki-retrofuture](https://github.com/diinki/diinki-retrofuture)
(MIT). **No code, picture, font, wallpaper or other artwork of theirs is used**; its author says some of that artwork
may be traced, so none of it was a model either. The bird, the glints and the dot-matrix headlines are our own; the
letters are the launcher's.

State: in the source, **on no unit, in no build, not for build 20**. Computer and emulated handheld only.

## What it does

It is the plain menu drawn another way: tree, lists, settings, search, "Add to", a game's emulator and power,
pictures and languages with accents are all the launcher's, and every button does what it does there.

| On the right | When the chosen row is |
| --- | --- |
| Its name and the rows inside | A page |
| Its name and how many there are | A list or a system |
| Its value, large | A setting or a fact |
| Its picture | A game that has one |

"Behind" and "In rows" (Manage > Appearance > Pictures) are not drawn their own way.

## The motion

The new page is there at once. Then only the tile edges that travel run from their old places to their new ones over
it, cyan with a magenta trail: six steps of 22 ms. Any press takes them off at once. To compare on a handheld (dani,
2026-12-24: build both, decide afterwards):

| Build | The edges move |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DVT_STEP_MS=0` | Never |

The first two differ only for someone who goes in or back between the card opening and applications ready. Neither
moves anything at rest. **What the difference costs is not measured**: it needs a handheld.

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld.**

| Early program | gzip -9 |
| --- | ---: |
| As built | 243,353 bytes, no wallpaper |
| `-DLOOK_ANIMATE_AFTER_APPS` | 243,452 bytes |
| `-DVT_STEP_MS=0` | 243,221 bytes |

The screen is composed 16 lines at a time in a 46 KB buffer, and only bands whose contents changed are written. Of
30 bands (filmed on a computer): the next row on the first page writes 11 to 12, the next game with its picture 24,
a new page all 30, and entering a system with pictures 48, because the page is drawn and then drawn again for the
picture.

One change of layout inverts 62,000 to 79,000 pixels in the framebuffer over its six steps, drawing and taking off
together. Each is a read and a write of screen memory, so this is the part to time on a handheld.

In the emulated handheld it passes `tools/frontend/check.py`: ready only once the buttons work, the card held in
13 ms, **no wake-ups** in any quiet 4 seconds.

## Files

| | |
| --- | --- |
| [`launcher/violetear/`](../../launcher/violetear) | The look. The clock's time zones are xmbird's, the band drawing started as Bowerbird's |
| `tools/violetear/` | The film's tour and card, and the variant for the joint handheld trial |
| `apps/violetear/` | The package, and `look`, the same colours for the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py violetear /tmp/out       # film the real menu on a computer, invented titles (needs Pillow)
sh apps/violetear/build.sh FOLDER                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY violetear-1.birdapp BUILD_KEY
sh tools/look/build.sh violetear /tmp/g -DLOOK_GUEST   # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
