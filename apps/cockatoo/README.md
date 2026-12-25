# Cockatoo

The menu for a child of five to seven who is just learning to read. Three big cards, each a picture and a word, and a
cockatoo that answers every button. One of five menus by age. It is our own launcher drawn another way, so it has the
whole menu, [kids lock](../../docs/MENU.md#locking-the-menu), [players](../../docs/PLAYERS.md), search and launches.

State: in the source, **on no unit**. Filmed on a computer and run in the emulated handheld. Not in build 20.

## What children of this age can do, and what follows

| Found | Source | So here |
| --- | --- | --- |
| At five to six a child is taught to decode words from letter sounds and to read a few common words by sight | [England's curriculum, year 1](https://assets.publishing.service.gov.uk/media/5a7de93840f0b62305b7f8ee/PRIMARY_national_curriculum_-_English_220714.pdf) | Every choice has a picture that says it without reading. One short word in small letters under it |
| Sight words are learned as letters and sounds are connected, and the first are short words of one syllable | [Ehri, sight word learning](https://library.ecu.edu/wp-content/pv-uploads/sites/257/2019/07/ehri.pdf) | The two hardest words on Home are swapped: STARS for Favorites, BYE for Quit |
| Fine motor skill and coordination are still limited at six to eight, and demands on them should be small | [Nielsen Norman Group](https://www.nngroup.com/articles/children-ux-physical-development/) | One press does one thing. No holding and no two buttons at once. Up and Down do what Left and Right do |
| Working memory is smaller than an adult's | [Nielsen Norman Group](https://www.nngroup.com/articles/kids-cognition/) | Three cards at most, one of them large. B and the word "back" are always in the same place |
| Six-year-olds began to understand feedback given by faces and sounds | the same | The bird's face, crest and sounds answer each press |

The letters are [Andika](https://en.wikipedia.org/wiki/Andika_(typeface)) Bold, made by SIL for literacy and beginning
readers (SIL Open Font License). These are general findings. No child has used this menu yet.

## What it shows

| Part | What |
| --- | --- |
| Middle card | The chosen row, large: picture and word. A game shows its picture, or a friend of its own made from its name, with the first letter on its front. A setting shows its value between two arrows |
| Side cards | The row before and the row after |
| Dots | Where you are. Past eleven rows, a bar and two numbers |
| Top left | B, an arrow and "back", whenever there is a way back |
| Bottom | What A, Y and X do, on the buttons' own colours |
| Sky | A colour for each part of the menu. Quit is evening, with stars |

* **The bird** looks the way you move, cheers on A, waves on B, loves a Y, spins on X and looks puzzled when a button
  does nothing. Small finds: Select makes it hide its eyes, and again makes it pop out. L2 and R2 make it sing where
  they jump no letters, L1 and R1 spin it where they turn no page. Each only where the button did nothing before.
* **No pressure:** no streaks, points, rewards or anything that counts time or visits. Screen time stays
  [Playtime's](../../docs/PLAYTIME.md).
* **A grown-up locks it** with the menu's own [kids lock](../../docs/MENU.md#locking-the-menu): Favorites and Quit.
  The theme adds no lock of its own. Unlocked, the whole tree is there.
* **Languages:** the menu's own words, so Spanish and Portuguese work, with their accents. MÍOS and MEUS stand for
  Favorites, ADIÓS and TCHAU for Quit; nobody who speaks them to children has read these. Unreleased alphabets are
  drawn from their dot letters, which no run has looked at.
* **Art and sounds** are ours, drawn from shapes and computed
  ([generate-assets.py](../../tools/cockatoo/generate-assets.py), [sounds.py](../../tools/look/sounds.py)). The bird
  and the friends copy no character of any brand.

## Motion and cost

A press is drawn at once. Cards then slide in over a few frames of 40 ms, and the bird rests again 1.4 s later.
After that nothing wakes the processor (emulated handheld: 0 wake-ups in 4 quiet seconds). Nothing moves before the
card is open. Built with `-DLOOK_ANIMATE_AFTER_APPS`, nothing moves and no game picture is read before applications
are ready: the two builds differ only in that. **Neither has been timed on a handheld.**

Host measurements of 2026-12-24, gzip -9:

| Early program | Loaded at a start | Against our menu (estimate, 4.2 ms per 100 KB) |
| --- | ---: | --- |
| Our menu | 217 KB and a 388 KB wallpaper | |
| Cockatoo | about 430 KB, no wallpaper | about 7 ms sooner |

A frame is composed whole (720×480, 1.4 MB of memory) and only the bands that changed go to the screen. That is more
work per press than our menu does, **not measured on a handheld**. A press that only the bird answers draws only the
bird's corner. Game pictures take 0.5 MB more; four are kept and one is read per step.

**Not there:** a picture of its own for an added app, the Clock app's time.

## Files

| | |
| --- | --- |
| [`launcher/cockatoo/`](../../launcher/cockatoo) | The look |
| [`tools/cockatoo/`](../../tools/cockatoo) | Pictures and letters, the film's presses and card, the extra build for the joint start trial |
| `apps/cockatoo/` | The package, and `look`, the colours of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py cockatoo /tmp/out      # film the real menu on a computer, invented titles
python3 -B tools/cockatoo/generate-assets.py         # the pictures, after a change (needs Pillow)
sh apps/cockatoo/build.sh FOLDER                     # the theme's folder
sh tools/look/build.sh cockatoo /tmp/g -DLOOK_GUEST  # then, in an emulated handheld:
tools/frontend/check.py KERNEL MODULES /tmp/g/bird-launcher-early /tmp/g/bird-launcher OUT adaaa=10 uaa=22 uaua=11
```
