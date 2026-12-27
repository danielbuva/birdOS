# Magpie

A theme for the menu for children of about **8 to 10**: an island map to explore, and twelve small things to find
that a magpie keeps in its nest. One of a set of looks for different ages.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 with the plans `adaaa=10 laa=22 laua=11`
(no wake-ups at rest).

## Who it is for

| What is written about this age | What the look does with it |
| --- | --- |
| At 8 and 9 a child "reads more and enjoys reading", "enjoys collecting objects" and likes games and clubs ([CHOP](https://chop.edu/conditions-diseases/growing-child-school-age-6-12-years)) | Every place and row says its name in words. There is a small collection, with a riddle for each thing |
| Between 8 and 10 children reason back from an outcome to its cause and take part in elaborate make-believe play ([Scholastic](https://www.scholastic.com/parents/resources/article/developmental-checklist-8-10-year-olds)) | The riddles say where to look and not what to press there. The menu is a place, not a form |
| From 7 to 11 children learn to draw conclusions by logic, and children up to 11 lean on forgiving search because they mistype ([Nielsen Norman Group](https://www.nngroup.com/articles/kids-cognition/)) | The map is a plain grid under the drawing. Search stays the menu's own |
| About 6 to 9, reading ability varies widely; about 10 to 12, children respond strongly to reward systems ([ICO, ages and stages](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/age-appropriate-design-a-code-of-practice-for-online-services/annex-b-age-and-developmental-stages/)) | Big pictures beside the words. **No streaks, no daily anything, nothing earned by time played** |
| Design for this age should nudge toward breaks, not toward staying ([ICO, nudge techniques](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/age-appropriate-design-a-code-of-practice-for-online-services/13-nudge-techniques/)) | Nothing counts, times or calls back. The twelve things are found by looking round the menu, once |

These are general sources about children, not tests of this look. No child has used it.

## What it shows

| Screen | Shows |
| --- | --- |
| Home | An island with a place for each root: a castle (Play), a bandstand (Listen), a book house (Read), an observatory (Watch), a windmill (Create), a workshop (Tools), a camp fire (Recent), a lighthouse (Settings), a boat (Quit). A game is its cover as a small print (a colored one with its first letter if it has no picture), and any other tile that is no root a chest. Home opens on the games; Settings > Appearance > Home brings the places back. The magpie flies to the chosen one |
| Any list | A journal page, nine rows. Beside it the game's picture; without one, **a postage stamp of its own**, its color and emblem made from its name, with the whole name under it |
| Search, a game's emulator and power | The same things as the plain menu |
| The nest | Twelve cups. A found thing lies in its cup; an empty one gives a riddle |

## Buttons

Every button does what it does in the plain menu, so a game is as many presses away as there. Two differences:

| Button | Does |
| --- | --- |
| Up, Down on the map | The place above or below. Left and Right go along the path in the menu's order, round and round |
| Select | Looks around. A thing that is here is found; otherwise the nest opens. B closes it |

L1 L2 R1 R2 with Select is still the [menu lock](../../docs/MENU.md#locking-the-menu). **This look has no lock of its
own**: in Kids mode the island holds Favorites and Quit. It works with [players](../../docs/PLAYERS.md): each has their
own nest, `magpie.txt` beside their favorites. The second-card backup does not copy it yet.

## The things to find

Seven lie at the places on the map (a sparkle marks them), one among a system's games, one among songs, books or
films, one on the last row of a list, one in Favorites, Recent or a collection, and one in the nest itself. **Nothing
useful is hidden**: they are only things to find, and a card with no music or books simply has one that stays unfound.

## Moving

A press is answered at once: the new place or row is lit in the same frame, with the magpie's first step in it. It
flies for a quarter of a second between places and hops between rows. At rest nothing wakes. A dimmed screen and the
screensaver stop it.

Three things to compare on a handheld (2026-12-24: build both, decide afterward):

| Build | The magpie |
| --- | --- |
| As built | Flies once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Flies once applications are ready; before that it is simply there |
| `-DMAGPIE_MOTION=0` | Never flies |

## Cost

Host measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 368 KB, no wallpaper. Ours is 217 KB and a 388 KB wallpaper, so about 10 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| With `-DLOOK_ANIMATE_AFTER_APPS` | The same size to a byte, so no difference in loading is expected. What differs is only whether the magpie flies in the first moments |
| Memory | 1.4 MB for the screen it composes in, beside the program |
| A selection moving | Composes the rows or places that changed and the magpie, waits once for the screen, copies them |
| A flight | About 16 frames, each two boxes of 64x56 pixels |
| Reading the nest | One small file after applications are ready. Until then it looks for them every 100 ms, for at most 10 s. A find writes it, after the picture |

The test films the tour twice, drawing only what changed and drawing every screen whole, and wants the two films
equal pixel for pixel.

## Files

| | |
| --- | --- |
| [`launcher/magpie/`](../../launcher/magpie) | The look. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| [`tools/magpie/`](../../tools/magpie) | All the art, drawn by `generate-assets.py`; the film's tour and made-up card; the variants for the joint handheld trial |
| `apps/magpie/` | The package, and `look`, the colors of the in-game menu and our app screens |

Art and sounds are our own, drawn and computed by code; they copy no game or children's brand. The letters are Nunito
(SIL Open Font License).

```sh
python3 -B tools/look/demo.py magpie /tmp/out     # film it on a computer
sh apps/magpie/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY magpie-1.birdapp BUILD_KEY
```

**Not there yet:** its own words ("Look", "Nest", the things and riddles) are in English in every language; a clock;
the nest in the backup.
