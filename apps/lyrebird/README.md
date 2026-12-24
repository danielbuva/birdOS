# Lyrebird

A theme for the menu that is the player's own: a picture behind it, an accent colour, one of three layouts and a dark or
light page, all changed on the handheld. The favorites stand in a row on the top screen, games beside music and films,
and what has no artwork gets a sleeve of its own. Named after the bird that makes every sound it hears its own.

One of five looks made for different ages (dani, 2026-12-24); this one is meant for about 14 to 17. Nothing on the screen
says so.

State: in the source, **on no unit**. Host runs only; the emulated handheld's
[menu check](../../docs/FRONTENDS.md#adding-one) has not been run.

## Buttons

| On the top screen | |
| --- | --- |
| Up, Down | The next root |
| Right, Left | Into the row of favorites, from its first or last one |
| In the row: Left, Right, A, then Up, Down or B | Along it; open it; back to the roots |
| **Start** | **Make it yours**: Up, Down picks Layout, Colour, Picture or Page; Left, Right changes it, shown at once; A, B or Start closes and keeps it |

In the Wall layout all four arrows move among the tiles, and Down from the last line goes to the favorites. Inside a
root the buttons do what they do in the plain menu.

| Choice | Values |
| --- | --- |
| Layout | **Deck** (the roots, and beside them what the chosen one holds), **Wall** (tiles), **Poster** (one name as large as fits) |
| Colour | Coral, Tangerine, Lemon, Mint, Aqua, Sky, Violet, Pink |
| Picture | Dusk, Tide, Plume, Grid, Dots, Plain (ours, drawn in the accent colour), **My photo**, then the art of each favorite game that has any |
| Page | Night, Paper |

**My photo** is the one [Photos keeps as a start picture](../../docs/START_PICTURE.md): open a picture, SELECT, Start
picture, Yes. It does not have to be chosen under Manage as well. It is one for the whole handheld.

## What it works with

* **Favorites** are the menu's own (Y on anything). What was opened lately fills the places that are left, marked with a
  clock.
* **[Players](../../docs/PLAYERS.md):** each has their own choices, in `Bird/state/lyrebird` or their folder.
* **[Kid and kiosk lock](../../docs/MENU.md#locking-the-menu):** no second lock. While the menu is locked the panel does
  not open, and in Kids the row shows no Recent.
* **[Playtime](../../docs/PLAYTIME.md):** untouched. The look shows no streaks, no time played, no rewards and nothing
  about other people.

## Who it is for

| What was found | What the look does with it |
| --- | --- |
| Teens dislike anything childish and the word "kid", and want neutral, uncluttered pages with readable type ([Nielsen Norman Group](https://nngroup.com/articles/usability-of-websites-for-teenagers)) | Lower-case titles, flat panels, no mascot, no age anywhere |
| They like to make and change things themselves (the same source), and Instagram gave only teen accounts a choice of app icon because teens like to customise ([TechCrunch, 2025](https://techcrunch.com/2025/10/22/instagram-rolls-out-custom-icons-but-only-for-teens)) | Four choices, two or three presses each, seen at once |
| 85% of US teens aged 13 to 17 play video games, 98% of those for fun and 72% partly to be with others ([Pew, 2024](https://www.pewresearch.org/wp-content/uploads/sites/20/2024/05/PI_2024.05.09_Video-Games_REPORT.pdf)) | Games in front; music and films in the same row |
| Home screens treated as mood boards (a widget maker's [blog post](https://24qw.app/articles/why-gen-z-treats-home-screen-like-mood-board/), not a study) | An own photo or a game's art behind everything |
| Designs for children should not push them to share more or weaken their protections; nudges towards their wellbeing are fine ([UK ICO](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/age-appropriate-design-a-code-of-practice-for-online-services/13-nudge-techniques/)) | Nothing is sent anywhere. Leaving out streaks and time rewards is our own rule, not from this page |

None of these sources studied a game handheld's menu, and nobody of that age has tried this one.

## What moves, and when

The highlight glides to the new place in 140 ms (`-DLYREBIRD_MS=0U` for none). The first frame after a press already
shows it, and a new press starts from where the highlight is. Nothing moves by itself, so a still menu has no wake-ups.

Nothing glides before the card is open; built with `-DLOOK_ANIMATE_AFTER_APPS`, not before applications are ready. With
nobody pressing, the two draw the same frames (estimate: no difference in start times; neither has been measured).

A menu after a game has the choices from its first frame, from a copy in `/run/bird`. **On a cold start the default look
shows until the card is there**, then turns into the player's: the choices are one file of a few bytes, read at once.
Game art and the photo are read only once applications are ready, so that games and apps are not held up.

They can also be in the very first picture (from the build after 20, tried in an emulated machine). Closing the panel also writes `Bird/state/theme-choice-lyrebird` on the
card: up to 8 digits and a newline (here layout, colour, picture, night or paper), the same form for every look. A cold
start reads `/opt/bird/theme/choice` from the theme's start archive, if there is one. The theme updater puts it there when the
theme is chosen and when an update makes the start anew. After a later change the panel has one more row, **Show from the
start**: it leaves for the theme's own question, "START WITH YOUR CHOICES IN LYREBIRD?", which writes them, never behind
the menu ([how](../../docs/FRONTENDS.md#choosing-one-and-keeping-it)). The row is there only while the choices differ from
what the start holds, and goes once used; after a "no" there it returns with the next change. The start's digits can only
be read by the menu of the start, which keeps them in `/run/bird/lyrebird-built` for the menus after it. Without the digits
a cold start shows the default look first.

Its menu sounds are a synth pluck, two bird notes and a camera shutter, computed by
[`tools/look/sounds.py`](../../tools/look/sounds.py) and heard only with menu sounds on.

## Cost

| | |
| --- | --- |
| A whole frame (AArch64 instructions in qemu) | 5.3 million, about 4 ms on an A53 (estimate) |
| One frame of a glide between rows | 0.5 million |
| Early program, gzip -9 | 326 KB. Against our menu with its pictures that is about 10 ms sooner to start (estimate, not measured) |
| Memory | Two buffers of the screen (2.8 MB) and about 0.5 MB of art |
| Changing the picture | Drawn once. My photo reads 1 MB from the card (not measured) |
| Closing the panel | One small file written and synced, after the screen shows the result |

**Not there yet:** the clock, game clips, pictures behind the list or in rows, the colours of the in-game menu, smooth
accented letters (words that need them use the menu's square letters, and no other language has been looked at), and a
colour taken from the picture.

## Files

```sh
python3 -B tools/look/demo.py lyrebird /tmp/out    # film the real menu on a computer, invented titles
sh tools/look/build.sh lyrebird /tmp/lyrebird      # both programs
sh apps/lyrebird/build.sh FOLDER                   # the theme's folder
```

`launcher/lyrebird/` is the look, `tools/lyrebird/` its large letters' generator, the film's card and presses, and the
extra build for the joint start trial. [The test](../../kernel/rocknix/tests/test-lyrebird.sh) builds the variants,
films the tour, checks the partial drawing against whole frames and opens a favorite.
