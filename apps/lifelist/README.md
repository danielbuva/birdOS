# Lifelist

A theme for the menu: a bird book. Each root is a plate, its bird on the left page and its contents on
the right, and Left and Right turn the page. A game is a species to be sighted: it is ticked once
played, and its page is a field record. A birder's life list is the list of every species they have seen.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 (game, row away and back, no wake-ups at rest). It is a
[look](../../docs/FRONTENDS.md#adding-a-look): our launcher built with another way of drawing and moving.

## Buttons

| | |
| --- | --- |
| Left, Right on a plate | Turn the page to the next root. Each remembers its row |
| Left, Right in a list of games or songs | The previous or next first letter, shown on the thumb tab |
| Up, Down, L1, R1 | The row, and a page of nine |
| A | Open |
| B | Back |

Inside other folders Left also goes back. On a setting Left and Right change the value. Y, X, Start,
Menu and L2, R2 do what they do in the plain menu. The pages are the person's [Home tiles](../../docs/MENU.md#tiles).

## The plates

| Root | Bird | Why it is there |
| --- | --- | --- |
| Play | European Goldfinch | A flock of them is called a charm |
| Listen | Common Nightingale | Sings through the night |
| Read | Barn Owl | |
| Watch | Common Kingfisher | Waits and watches |
| Create | Long-tailed Tit | Weaves its nest |
| Tools | Great Spotted Woodpecker | Uses a crack in a tree as a vice |
| Recent | Barn Swallow | Comes back |
| Manage | Eurasian Jay | Keeps stores and finds them |
| Quit | European Nightjar | Sleeps by day |
| Favorites (a tile) | Atlantic Puffin | |
| Any other tile | Mute Swan | |

## Sightings

First seen, last seen, how often and how long come from the [Playtime app](../../docs/PLAYTIME.md): its
totals and its journal. They are read once, after applications are ready, when nothing else is
drawing. **Without Playtime there are no dates**: only the games in Recent are ticked, as seen "lately".
The habitat is the system. A scraped game's picture is pasted into its record.

## Two things to compare on a handheld

| Build | What differs |
| --- | --- |
| Default | Pages turn (200 ms) once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Pages turn only once applications are ready |
| `-DLL_TURN_MS=0U` | Pages never turn: they change at once |

The first frame of a turn is drawn on the press itself. Nothing moves and nothing wakes up at rest.

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 683 KB (host). Our menu is 217 KB plus its 388 KB wallpaper, which a theme start leaves out: about 80 KB more to load, about 3 ms later (**estimate, never measured**) |
| Unpacked | 1.9 MB against our 0.6 MB and the wallpaper |
| Memory | About 2.7 MB more for two screens' worth of buffer, besides the program |
| A turn | 12 full frames of copying (estimate, not measured). Battery not measured |

## Legal

Not legal advice; what was checked on 2026-12-24.

* **Plates.** John Gould, *The Birds of Great Britain*, London, 1862–1873. Gould died in 1881, the
  artists who drew with him, H. C. Richter and Joseph Wolf, in 1902 and 1899. The scans are the
  Smithsonian Libraries' copy, which the Biodiversity Heritage Library marks "Public domain" and serves
  from its [open data store](https://registry.opendata.aws/bhl-open-data/). Credit is good manners:
  *Biodiversity Heritage Library, contributed by Smithsonian Libraries and Archives*.
* **Letters.** EB Garamond and IM Fell English, SIL Open Font License, texts in
  [`tools/lifelist/fonts`](../../tools/lifelist/fonts).
* **Name.** "Life list" is birding's own word. Trademarks have **not** been searched.
* **Layout.** Lines pointing at a bird's marks are common to field guides. No guide's art, text or
  layout is copied.

## Files

| | |
| --- | --- |
| [`launcher/lifelist/lifelist.h`](../../launcher/lifelist/lifelist.h) | The look and what Left, Right and B mean |
| [`tools/lifelist/prepare-plates.py`](../../tools/lifelist/prepare-plates.py) | Page scans to the pictures in `plates/`: crop, turn, the scan's paper made the page's, 63 colours |
| [`tools/lifelist/generate-assets.py`](../../tools/lifelist/generate-assets.py) | Plates and letters to the header the program is built with |

```sh
python3 -B tools/look/demo.py lifelist /tmp/out     # film the real menu on a computer, invented titles
sh tools/look/build.sh lifelist /tmp/ll             # both programs
sh apps/lifelist/build.sh FOLDER                    # then pack it, as apps/xmbird/README.md shows
```

**Not there yet:** the colours of the in-game menu (a `look` file), the time of
day (the date only, so nothing has to tick), accented letters in the menu's own translations (those
words use the plain menu's letters).

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
