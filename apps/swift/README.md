# Swift

The menu as a wall of stickers and comic panels, made for ages 11 to 13. Home is the roots as die-cut stickers,
lists are bold slanted rows, and the chosen thing has its cover beside it. **Nothing on screen says who it is for.**
The swift is the bird that is fastest in level flight and rarely sits still.

State: in the source, **on no unit, in no build**. Host runs and the emulated handheld only. All art, letters and
sounds are our own, drawn or computed by code here; nothing is taken from a game, brand or font.

## Who it is for, and what that changed

| What was found | So |
| --- | --- |
| Teens call childish content a repellent and the word "kid" too; they leave slow or cluttered things and prefer neutral graphics to childish ones ([NN/g, teenagers](https://www.nngroup.com/articles/usability-of-websites-for-teenagers/), ages 13 to 17, so a little older) | Strong colour and slanted capitals, no mascot, no talk. One thing per row, a press answered at once |
| Tweens decorate bottles, bags and phone cases with stickers, want to curate, and reject babyish or forced things; the market is one step down from young adult, not up from children ([Gifts & Decorative Accessories](https://www.giftsanddec.com/trending-gifts/what-do-tough-market-tweens-want-personality-comfort-and-licensed-products/), trade interviews, not a study) | Stickers as the look, and a wall that is theirs to arrange |
| From about 10 to 12 children are "particularly susceptible to reward based systems" and self-esteem may fall as they compare themselves ([ICO, age and developmental stages](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/age-appropriate-design-a-code-of-practice-for-online-services/annex-b-age-and-developmental-stages/)) | No streaks, points or unlocks, no time played, no comparing. Every sticker is there from the start |

No child has tried it. That is the research still owed.

## Buttons

It is the plain menu drawn another way: tree, lists, settings, search, "Add to", a game's emulator and power,
pictures, players and Kid mode are all the launcher's. It adds no lock of its own.

| Button | Here |
| --- | --- |
| D-pad on Home | Left and right go round the stickers, up and down go round a column |
| Start on Home | Takes a sticker in the hand: the wall |
| On the wall: D-pad, A, Start, Select, B | Move it; stick it on, or peel off the one there; the next sticker; the wall's colours; done |
| The rest | As in the plain menu |

Twelve stickers, five colour schemes, up to 24 on the wall. Each [player](../../docs/PLAYERS.md) has their own,
in `Bird/state/swift` or `Bird/players/ID/swift`, written after B is answered. A copy in `/run/bird` lets the menu
after a game start in the same colours. **Kiosk** mode has no wall; **Kids** mode keeps it, as it opens nothing.
Start on a Home tile that is a game or a system still opens its emulator and power.

**Games without artwork** get a cover made from the name: its first letters on one of eight colours and four
patterns, the same every time. A game with a [picture](../../docs/SCRAPER.md) shows that. "Behind" and "In rows"
(Manage > Appearance > Pictures) are not drawn their own way. Names in a language with letters of its own are in
the launcher's 5x7.

## Movement

After a press that moved: strokes off a sticker or a row, or a page's title sliding in, five steps of 24 ms. The
first frame already shows the whole result, so no press waits. To compare on a handheld (dani, 2026-12-24: build
both, decide afterwards):

| Build | Things move |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready |
| `-DSW_STEP_MS=0` | Never |

The first two differ only for someone who presses between the card opening and applications ready.

## Cost

Host measurements of 2026-12-24. **No time was measured on a handheld**, so the difference between the builds
above is not known.

| Early program, gzip -9 | Loaded at a start |
| --- | ---: |
| Our menu | 217 KB and a 388 KB wallpaper |
| Bowerbird | 258 KB, no wallpaper |
| **Swift** | **325 KB**, no wallpaper (the animate-after-apps build: 1.4 KB less) |

By the 4.2 ms per 100 KB in [Frontends](../../docs/FRONTENDS.md#size-is-the-start-time) that is about 12 ms
sooner than our menu (estimate).

The screen is composed 32 lines at a time in a 92 KB buffer and only strips that changed are written. Of 15
strips, the first frame after a press writes: left or right on Home 6, up or down 10, the next row of a list 5, a
new page all 15. With movement the same press writes 25, 33, 15 and 50 over its six frames. At rest nothing
wakes up. After a start the look reads its wall and the clock's zone once applications are ready, looking every
100 ms until then (at most 10 s).

## Checks and files

| | |
| --- | --- |
| [`launcher/swift/`](../../launcher/swift) | The look and its generated art. The clock's time zones are xmbird's |
| `tools/swift/` | `generate-assets.py` (letters, stickers, icons), the film's tour and card, the joint trial's variant |
| [`test-swift.sh`](../../kernel/rocknix/tests/test-swift.sh) | Builds, the in-game colours, the film's tour |

```sh
python3 -B tools/swift/generate-assets.py --sheet /tmp/sheet.png   # look at the art (needs Pillow)
python3 -B tools/swift/generate-assets.py                          # after changing it
python3 -B tools/look/demo.py swift /tmp/out                       # film the real menu, invented titles
sh apps/swift/build.sh FOLDER                                      # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY swift-1.birdapp BUILD_KEY
```

Emulated handheld, 2026-12-24: `check.py ... adaaa=10 uaa=22 uaua=11` passes, with no wake-ups while still.

## Sounds

Its own, computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) ([how](../../docs/FRONTENDS.md#a-looks-sounds)): a
marker's flick, a sticker slapped on, a peel. They play only with menu sounds on, and none has been heard on a unit.
