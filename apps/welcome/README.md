# Welcome: the first start of a new card

A short talk with Tangi, the quail (said tan-jee). It says one thought at a time, its words typed straight on the
background. It flies in from the top on beating wings, lands on a perch nobody sees near the top of the screen, and
flies to another when the talk moves on. A while it is in the air puts it on its perch at once and shows all of
the line; the next A goes on. Menu opens the menu's quick
box over the talk (B or Menu closes it; its rows only move until the talk is over), and on "Press (M)" closing it
goes on to what Tangi says about it. It asks whether to connect to
Wi-Fi, only on a card set up with it, and on one that also has the Scraper app, whether pictures for new games should be
fetched by themselves (Yes chosen; written to the scraper's own `auto` file, never to PICTURES, which shows or
hides box art). The first line is the one place on the handheld that
says birdOS. It takes the colors of the look in use.

The menu opens Welcome once on a new card. Select + Start skips the
introduction. Settings > System > Replay intro opens it again.

The game count comes from the catalog when the talk reaches that point.
With no games, Welcome explains how to copy them. If the catalog is not
ready yet, the talk ends without waiting for the scan. The
[installation guide](../../docs/INSTALL.md#add-your-games) has the steps.

## What opens it

- A new card's image carries `Bird/state/welcome` (`image.py`, a signed build). A card that had a system
  before never gets one, so an update shows nothing.
- The menu of a start, once the card is ready and after its own first picture, takes that file and asks for the
  welcome as it asks for any app. With someone at the buttons, or the menu locked, the file stays for a later start.
- `run_welcome` in the supervisor runs it and brings the menu back. Exit 1 puts the file back. Around it, on a card
  with Wi-Fi, it does what `run_wifi` does: background jobs are stopped and the last network stop waited for, and
  the network is stopped behind the menu only if the Wi-Fi screen was opened (it stays on if it was joined).
- **Again:** Settings > System > Replay intro plays the talk once more, without the language list (Language has its own
  row) and without a mark left behind.
- **Cost on every other card:** one `openat` that finds nothing, once a start, after the menu takes buttons
  (`launcher-runtime-host.c` counts it). No later menu looks.

### He flies in as the first picture (a card made on the page)

The page can start a new card with a program of its own in the chosen theme's place, the way
it starts it with a theme (`first_start.py`). It is the menu with its picture held back
(`launcher/bird-welcome-first.h`, one compile switch): it takes the card over as the menu
does, and meanwhile draws him flying in with `quail3d.h`. The screen is one plain color in
the welcome's, buttons do nothing, and the menu reaches the panel only if the card is not
ready after 20 seconds. None of this is part of the ordinary menu program. A build without
the package on the card shows its menu, then the welcome.

- **With the mark:** once he has landed it opens the welcome, which starts with him sitting
  (`--landed`; `/run/bird/welcome-landed` tells the supervisor).
- **Without it** (a later start on which the theme was not written yet): it goes straight on,
  with no greeting. He is seen flying for the moment the card takes.
- **Then the theme**, never our menu: `Bird/state/start-look` names it, and it is started from
  the card.
- **The theme takes its place** in the start the first time a menu stays up (`themes.py home`),
  or at a power off or restart (`themes.py start`). `start-look` stays until that worked. The
  archive is the one choosing the theme writes. Where no theme was chosen, our menu takes its
  place. After 3 tries that failed, our menu is written and the theme stays choosable. If
  that fails too, the start is left as it is and the log says so. A low battery is not a try.
- **The package** is `apps/welcome/start`. `card-themes.py` packs it with the themes and
  `release.sh` stops without it. It goes into the image with `image.py --apps`. No card made
  on the page gets the file, and it is offered neither as a theme nor as an app. A card
  without the mark, or an image without the package, starts as before.

Check: `test-welcome-start.py` (the program), `test-themes.py` (the theme takes its place,
with a power cut at every write), `test-card-parts.py` (what the page writes). On an emulated
ARM64 board: `tools/cloud/check-welcome-guest.py` (welcome, then the theme, through the real
supervisor) and `tools/cloud/check-update-writes.py --only theme-welcome` (a power cut after
every write of the card). Not run on a handheld.

```sh
welcome [--language] [--language-file FILE] [--child] [--has PART,PART] [--wifi-screen COMMAND]
        [--pictures-file FILE] [--again] [--flat]
```

| Flag | Meaning |
| --- | --- |
| `--language` | For a card with no language chosen: before Tangi flies in, a list of the card's languages in their own names, when it holds one besides English. A takes the marked one (English at first), B takes English. Prints `language CODE` |
| `--language-file`, `--pictures-file` | Where each answer is written the moment it is given (a new file, then renamed), so a power cut later in the talk loses nothing |
| `--child` | Adds how to lock the menu |
| `--has` | What was chosen for this card: `wifi`, `bluetooth`, `books`, `store`, `sharing`, `wifi-update`, `scraper`. A part not named is never mentioned, and without `wifi` nothing that goes over it. `store` only while the store's row is live in the menu |
| `--wifi-screen` | A shell command that opens the Wi-Fi screen and exits 0 when connected. With `--has wifi`, Tangi asks, and Yes runs it |
| `--again` | No talk: the full lists of what it can do and what is being tested |
| `--flat` | The flat quail in place of the 3D one, for a look that draws it so |

Exit 0: finished or skipped (SELECT + START). Exit 1: the handheld took it away first, so it should come again.
Exit 3: the screen or the buttons would not open, so it should not, or a welcome that can never open would be tried at
every start. Nothing is half set, and Wi-Fi is its own screen.

- **The words** Tangi says are in [talk.tsv](talk.tsv) (the question about pictures in [auto-words.h](../scraper/auto-words.h)); change them there and run `cards.py`, which makes `cards.h`
  (with the two full lists from `cards.tsv` and the places Tangi names from the menu's tree). The voice needs nothing
  else: it chirps whatever stands on the screen. The Spanish and Portuguese are filed under the English words, so a
  changed line shows in English there until filed again. They are unread by a native speaker. What it admits to is
  tied to [ALPHA](../../docs/ALPHA.md): the test fails when the words there are gone.
- **Other languages**: Tangi's lines are filed in Spanish and Portuguese. In a language where they are not, he flies in,
  says one word of welcome in it, and A goes on; nothing is asked and no English is spoken. Lines break between
  Chinese and Japanese letters, which have no spaces.
- **The words type in** as Tangi speaks. A press shows them all, the next one goes on. B goes back a line, quiet.
- **The perches** are a table in `welcome.c` (`spots`, `stands`), which also places the words, beside or below it and
  never over its head.
- **The games**: Tangi reads the count in the header of the menu's own list (`Bird/state/library.catalog`) when the talk
  gets there, so nothing is scanned. None: the steps to add some, all on one screen. Some: one glad line. No list
  yet: nothing about games.
- **The voice** (`voice.c`) is a chirp a letter, worked out from numbers: no recording, nothing from a game. It is as
  low as a coo, with overtones for the small speaker. A thread plays it through the sound server, so it follows volume
  and mute, and the text never waits for it.
- **The flight** follows the northern bobwhite loosely: a burst of beats, a glide on bowed wings, then it rears up,
  slows the beat and reaches out its feet, and the wings are shut as they touch. A real one beats about 20 times a
  second ([Tobalske & Dial 2000](https://cob.silverchair.com/jeb/article-pdf/2608202/jexbio_203_21_3319.pdf)), which
  would only flicker here, so it is eight. On a perch the wings stay shut.
  Once it has landed and done what the line asks, it turns to face the person and stares: body and eyes still,
  blinking, the tuft flopping now and then.
- **The quail** is `quail3d.h`, big blocks. `quail.h` is the flat one, made by `quail.py`.
- **Cost:** only while the welcome is on screen. An ordinary start reads none of it.

Still to do on a handheld: a start timed, the voice heard on the
speaker so soon after a start, the Wi-Fi hand-off, and one frame of the moving quail under 16 ms (none measured).

Check: `python3 kernel/rocknix/tests/test-app-welcome.py`, and the first start on a computer:
`python3 kernel/rocknix/tests/test-welcome-start.py`
