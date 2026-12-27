# wheelbird

A theme for the menu: plain white lists that slide left and right, a split screen with drifting
game pictures beside the short menus, and a shelf of tilted covers for games. In the manner of the
menu of the last click-wheel iPods. It is our own work and takes nothing from Apple: no icons,
sounds, fonts, pictures, code or names of theirs.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only.
The name is a suggestion.

## Buttons

| | |
| --- | --- |
| Up, Down | The row. L1, R1 turn pages; L2, R2 jump by letter, and the letter shows large |
| A, B | Open, back |
| Left | Back |
| Right in a list of games | The shelf of covers. Left and Right move, A plays, B returns to the list |
| Start on the shelf | The middle cover turns over: emulator and power |
| Select in a list of games | Names or the shelf of covers, and every list of games opens that way from then on, also after a game or a restart |

X, Y, Start, Menu and the chords do what they do in the plain menu.

Unlike the classic: the shelf opens with Right (it has no row of its own), and A plays at once
instead of turning the cover over, so a game is never one press further away.

## What it shows

Title bar with the battery, and a mark when something is queued. Short menus take the left half;
at the right is an icon, or a picture drifting slowly: of the lit system's first game, or beside
Play and Recent of the game played last. Settings and lists of games take the whole width. Pictures
are the scraper's ([SCRAPER](../../docs/SCRAPER.md)); a game without one gets a plain card with its
name. The Pictures setting Off turns them off here too; its other choices mean nothing here.

**Not there yet:** game clips, the colors of the in-game menu, a smooth
font for Chinese, Japanese, Korean and Russian (those words use the plain menu's letters).

## Cost

| | |
| --- | --- |
| Early program, gzip -9 | 279 KB (host). Ours is 217 KB plus a 388 KB wallpaper that a theme start leaves out, so about 325 KB less to load: about 14 ms sooner (**estimate, never measured**) |
| A press in a list of games | Two rows are drawn and copied: 276 KB, against 1,382 KB for a whole screen (from the code). In a split menu the right half changes too |
| A change of page | A slide of 220 ms; the first frame already shows the press. `-DWB_SLIDE_MS=0` has none |
| Drifting picture | 15 frames a second of the right half for a minute after the last press, then still. **Battery not measured**. `-DWB_PAN_MS=0` builds a still one (in the joint trial as `wheelbird-still`) |
| Memory | About 3 MB more than the plain menu (two screens and one picture), and about 4 MB while the shelf is open, given back after (from the code, not measured) |

Start times, apps ready, smoothness and tearing have never been measured on a handheld. The joint
trial for all looks (`tools/look/trial.py`) builds it as it is, with
`-DLOOK_ANIMATE_AFTER_APPS` (no card read or drift before applications are ready) and still.
As it is, it reads one picture's table and picture once the card is open and the highlight rests,
which [step 3 of the frontend contract](../../docs/FRONTENDS.md#adding-one) asks a look not to do
before applications are ready; which of the two to keep is open.

## Legal

Not legal advice. Searched on the web on 2026-12-24, from secondary pages where the patent site
refused to load; nothing here was checked by a lawyer.

* **Look and layout.** The arrangement is recognizably Apple's. Apple's trade dress claims in it
  were not searched.
* **The shelf of covers.** Apple bought the idea as "Cover Flow" in 2006
  ([history](https://en.wikipedia.org/wiki/Cover_Flow)) and holds design patent D613,300 on it
  (April 2010; a design patent of that date runs 14 years, so it should have ended in 2024).
  [US 8,230,360](https://insight.rpxcorp.com/pat/US8230360B2), granted 2012, is a utility patent on
  choosing from a media collection; its first claim is about items that can and cannot be chosen and
  items shared between devices, which the shelf does not have. Its end date was not checked, and
  other Apple patents on the shelf were not searched. Mirror Worlds sued over Cover Flow with other
  patents and Apple settled with their new owner in 2016
  ([account](https://www.macrumors.com/2016/07/08/apple-mirror-worlds-cover-flow-patent-settlement/)).
* **Names.** "iPod" and "Cover Flow" are Apple's marks. Neither is used on screen or as a name;
  text on the release page should not use them either.

## Files

| | |
| --- | --- |
| [`launcher/wheelbird/wheelbird.h`](../../launcher/wheelbird/wheelbird.h) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| [`tools/wheelbird/`](../../tools/wheelbird) | Icons and letters (generator; Inter, SIL OFL), the film with made-up box pictures |

```sh
python3 -B tools/wheelbird/demo.py /tmp/out     # film the real menu on a computer, invented games
sh tools/look/build.sh wheelbird /tmp/wb        # both programs
sh apps/wheelbird/build.sh FOLDER               # the theme's folder, then sign as xmbird's
# the frontend check, in an emulated handheld (passed 2026-12-24):
sh tools/look/build.sh wheelbird /tmp/wg -DLOOK_GUEST
tools/frontend/check.py KERNEL MODULES /tmp/wg/bird-launcher-early /tmp/wg/bird-launcher OUT adaarra=10 uadda=11
```

## Sounds

Its own menu sounds, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)); they play only with menu sounds on, and none has been heard on a unit.
