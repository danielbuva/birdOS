# The menu's structure

One tree of rows for every frontend: [launcher/menu.tsv](../launcher/menu.tsv). It decides
which rows exist, what they are called, where they are and what A does. How they look and
how a person moves between them stays each frontend's own.

State: host-tested, and in build 20 and later. The owner set the nine roots and the trails on
2026-12-23. Checks: M1.

## Home

| Play | Listen | Read |
| --- | --- | --- |
| **Watch** | **Create** | **Tools** |
| **Recent** | **Settings** | **Quit** |

The tile reads SETTINGS; its row id stays `manage`, which cards and looks have written down. Its pages (2026-12-26):
Profiles, Network, Notifications, Screen & sound, Appearance, Controls, Battery, Games, System. A group is named for
what a person wants to change. Rows that are agreed but not built yet are `later` rows there.

Our menu lists them from top to bottom in that order, on one screen. Create is there only once it holds an
app the person added (2026-12-24). Tools holds PortMaster and the Scraper since 2026-12-28, so a card with
PortMaster always shows it: eight rows, and Create comes in between Watch and Tools.

- **Nothing opens an empty page.** A page or list without rows is not shown. Create and Tools
  are left off Home too. Any other root keeps its place so the rows don't move as the card
  changes: it is drawn quietly and A does nothing. On a cold start the app rows are read behind
  the first picture. Which roots lead nowhere is in the [start's own note](#home-in-the-first-picture), so Create
  is there from the first picture on. Without that note it appears a moment after it; the selection stays on its root.
- **Values stand in one column at the right** (2026-12-28): `< ON >`, what a row only tells, such as TIME LEFT, and the values
  in the [quick panel](#the-quick-panel). A value too long for the room beside its name is cut there, and runs through
  while its row is lit. Left and right show their chevrons on every row they change, dim until the row is lit.
  Row names keep their normal letter size and end in two dots when cut. Values use smaller label letters and a quieter shade.
- **Settings change where they stand.** Brightness and Volume in Settings > Screen & sound too: Brightness goes in the steps of
  Menu + volume. Volume asks `bird-fixed-controls`, which owns the level, over the abstract socket `bird-controls-volume`
  ("+", "-" or "?") when its page opens and at each press; the answer comes back on the level bar's socket.
- **A list still being read says LOADING.** If it turns out empty, the menu steps back.

## The file

Tabs between columns: `id label kind target part recent page`. Order in the file is order on
screen. A dot in the id puts a row on the page before it. `page` puts it on another one: a row that moves keeps its id,
which is what Recent, Favorites and installed apps have written down.

| Kind | A does |
| --- | --- |
| `page` | Opens the rows below it |
| `list` | Opens a list from the card: systems, ports, favorites, recent, search, listen, read, watch, collections |
| `open` | Ends the menu with an [action](SUPERVISOR.md); the supervisor runs the app and comes back |
| `setting` | Changes the value in place |
| `info` | Nothing. The row shows a fact. A `keys-*` target shows fixed buttons (Settings > Controls > Game shortcuts) |
| `power` | Restart or shut down |
| `apps` | A page that has no rows of its own and shows once an [installed app](#rows-of-installed-apps) is on it |
| `later` | Not built yet. Kept here as the agreed place, never shown |

`part` names the [optional part](CHOICES.md) a row needs. `own:NAME` instead: the row is there only with the folder NAME in `bird-data`, for something a person adds themselves. `recent` means opening it counts
as activity.

After a change run `./generate-launcher-menu.py`. It writes `launcher/menu.generated.h` and
refuses a label that would not fit, a tenth row on a page, more than 64 fixed rows behind the roots, an unknown action or a row
without its page. The menu parses nothing at run time.

- **An app a person installs** needs no line here: [it brings its own](#rows-of-installed-apps).
- **A new app in the base system:** give its `later` row a kind, a target and, if it needs one, a part. Add the
  action's number in the generator and its line in
  [supervisor.sh](../kernel/rocknix/stock-root/supervisor.sh). The pages above it appear by
  themselves.
- **A new setting** that is one word in a file: a `setting` row and one line per choice in
  the second half of the file. No code.
- **A new category** under Listen, Read or Watch is a folder on the card. A new system is a
  ROM folder. Neither needs this file.

## Rows of installed apps

State: in build 17 and later, host-tested, not yet tried on a handheld. The store's own row stays `later` until the owner opens it.

The rows come from `Bird/apps/installed.tsv`, so an app needs no rebuild and no action number.
`launcher/menu.tsv` stays the only place for fixed rows. A `later` row such as `tools.clock`
stays there as a plan; the app that fills it brings the real row.

- **Where:** any page, and Listen, Read and Watch. Not Quit, Home or Home tiles. A page name this
  build doesn't have leads to the nearest page above it, otherwise to Tools. Create has the pages
  Art, Music and Writing for this, hidden while empty.
- **Order:** after a page's fixed rows, in the order of the file. On Listen, Read and Watch apps
  come first, before the albums, because there can be many of those. Past nine rows L1 and R1 turn pages.
- **When it is read:** once a start, behind the first picture, together with the other card files.
  Coming back from a game or an app the card is there already, so the file is read before the picture and the
  row is right at once. Without apps that is one failed open. It is never read while the menu is on the
  screen, so only something that runs in place of the menu may change it.
- **A** writes the app's address and a newline to `/run/bird/bird-launch-request` and leaves with
  action 23, the same for every app. A fixed row does that too with the kind `open` and a target such as `app:store`.
- **Recent and Favorites** hold `app:` and the address. Under Settings neither does, as for settings.
- **A removed app** takes its row, its Recent and Favorites entries and a page it leaves empty with it.
  The lines stay in the person's files and count again after a reinstall.
- **A damaged list** shows no app rows at all. A line that doesn't fit is skipped alone. At most 64 rows and 8 KB.

## The quick panel

Host-tested and drawn on a computer, and in build 21 and later. The check on a handheld is still owed (M10). **Menu** opens a small box over the
screen; Menu or B closes it (2026-12-24).
**Menu acts when you let go, after a tap** (2026-12-26): held more than half a second, or used with another button or
a volume key, it does nothing. The panel is drawn out of sight at the press, so it shows as soon as you let go. Only what the panel
covers is copied to the screen then: with the plain panel 17 to 29% of a 720 × 480 screen. Code: `launcher/bird-quick.h`. It looks like the
[menu in a game](GAME_MENU.md), so the button means one thing everywhere.

A second tap, pressed within 400 ms of the first, opens [Recent](RECENT_GAMES.md) in its place ([a double tap](GAME_SWITCH.md#a-double-tap), off).

| Row | A does |
| --- | --- |
| Search | Opens [Search](#search). B there comes back to where the panel was opened |
| Random game | A game from the system or the games on the screen, otherwise any game |
| Brightness | Left and right (or A) change it in the steps of Menu + volume |
| Wi-Fi | The [Wi-Fi page](#pages-with-a-program-behind-them). Only on a card with Wi-Fi |
| Settings | The Settings page. Not under a menu lock |
| Sleep | The same standby as Quit > Sleep |
| Pause or play music | Only while something [plays on](MUSIC.md). Left and right go to the file before or after, and the name is the title |

- **Locked:** Kiosk leaves out Wi-Fi, as it is under Settings. Kids have Search, Random game and Brightness only. Both
  find what a kid's menu shows ([the lock](#locking-the-menu)), Random game moves to the game's row in Favorites or in
  its favorite system, and B from that Search leads home. Duckling (ages 2 to 4) shows one thing under any lock, a present: A moves to a random favorite.
- **Volume** has its own keys, so the panel has no row for it: six rows are what every look has room for.
  Menu held with a volume key changes the brightness, and opens and closes nothing.
- **Before the card is there** the panel opens with the buttons. Wi-Fi waits for the card, like its own row.
- **Every look has it** without any code of its own: the box is drawn over the look's screen, and while it is open all
  other drawing goes to a copy, which is put back when it closes (the screensaver's way).
- **A look's own colors, letters and corners:** `#define LOOK_PANEL 1` and two functions
  ([bird-quick-style.h](../launcher/bird-quick-style.h)). Robin, Lyrebird, Condor and Waxbill have them.
- **A panel a look draws itself:** `#define LOOK_PANEL_DRAWS 1` and `look_panel_draw`, which returns the rectangle
  to show (`LOOK_PANEL_WHEN` names when the plain one is drawn instead). Every look has its own panel except Robin,
  Lyrebird, Condor and Waxbill, which keep the in-game menu's shape in their own colors and letters, Plumage and
  the looks made with its machine, which keep the plain one (below), and Phoebe,
  which is on hold. Artbook without its art pack shows the plain one. Cockatoo has big
  cards with a picture and a word each. Only the panel's rectangle goes to the screen. A language with letters of
  its own uses the menu's letters.
- **A way out of a theme.** While Plumage draws a theme from a file (converted or made in the theme maker), the
  panel is the menu's own, with nothing from that file, and has a row **Built-in menu**. It opens the theme's own
  question, "go back to the built-in menu?" ([themes.py](../kernel/rocknix/provision/themes.py)). The row is there
  once the card is, and not under a lock (`LOOK_WAY_BACK`).
- **Cost:** nothing while closed. Opening copies the screen once (720 x 480 read from the framebuffer; not timed on a
  unit). The menu program is 3.7 KB larger in both copies, about 1.6 KB compressed: an estimated 0.07 ms of each start.

## After a game

The menu comes back to the row it was left on: the same page, list or search, from the first picture. It keeps that
place as numbers, and those only fit the list of games they were made with. When games are added, removed, renamed or
moved, the library index writes a new list, sometimes while a game is open. Then the menu finds the row again by the
file it stands for (`launcher/bird-return-row.h`):

- The game, song or app is still there: its row, wherever that is now.
- It is gone: the row that now stands in its place, or the last one. If its console has no game left, the consoles. If
  its collection is empty, the collections. If a song's folder is gone, Home.

Up to build 23 the menu went Home in all of these cases. Tested on a computer (`test-return-row.py`), on no handheld yet.
It costs two small writes to memory when a game is opened, and one search through the list on the way back, only when the list changed.

## A game that still closes

For PSP games and ports ([tried on C](RETURN_PATH.md#the-menu-first-on-c)) from build 24, for DS games and those in RetroArch ([tried](RETURN_PATH.md#retroarch-the-menu-first)) from build 27.
When one closes [behind the menu](RETURN_PATH.md#the-menu-first), the file `/run/bird/content-runner-closing.state` says which one, and the
menu ([bird-closing.h](../launcher/bird-closing.h)) works as always:

- **A [toast](#the-toast)** says "Closing Celeste Classic" once it has taken a second, for three seconds. A game that
  closes in less is never spoken of.
- **What would leave the menu waits:** a game, also the same one, an app, a restart. The toast says after 0.3 s
  what is wanted, "Opening Alter Ego", "Restarting" or "Shutting down", and stays. It starts within 20 ms of the other
  game's end. Sleep never waits.
- **Taking it back:** B, or moving on. Another choice replaces it. A restart or power off is taken back by B only.
- **The exit buttons pressed twice:** for the first two seconds Select and Start do nothing in the menu. Without that a
  second Select + Start opens the game's page (seen on C, 2026-12-26).
- **A game that never goes:** after 28 s the menu is left all the same, and the supervisor asks once more and says no.
- **Cost:** one failed `open` when the menu starts, and nothing after that. While a game closes, one `open` every
  100 ms, or 20 ms while something waits.

## The toast

One line of text in a small box that slides up just above the button hints, stays about three seconds and goes. It takes no
button and delays none. Written and run on a computer, **on no unit** ([bird-toast.h](../launcher/bird-toast.h)).

- **In the menu:** `toast_say(TOAST_NOTICE, 3000, text)`. A stay of 0 is until `toast_end()`.
- **From another program:** `bird_notice("notice", 3000, "box-art-finished")`
  ([bird-notice.h](../launcher/bird-notice.h)). The names it knows are `update-available`, `download-finished`,
  `wifi-disconnected`, `box-art-finished`, `save-not-on-card`, `saves-may-be-lost`, `old-save-kept`, `almost-full`, `battery-low` (from `bird-powerstate`) and, with a name after it, `unknown-folder` and
  `saves-copied`; a new one is a word in
  [menu.tsv](../launcher/menu.tsv) and a line in `toast_receive`. Each is said once until the handheld is switched off, a
  save each time.
- **A card that did not store what it was given:** "Card problem: saves may be lost" for ten seconds, once a start. It can't be turned off
  either. Before the next game a screen says more ([SD_CARD](SD_CARD.md#a-card-that-refuses-writes)).
- **A save that did not reach the card:** when the write behind the menu has failed twice, or a RetroArch or DS game that closed behind the menu
  could not write its own save, most likely because the card is full, the menu says "A save is not on the card" for eight seconds. It can't be turned off. One that still waits when
  every save has reached the card is taken back. The save stays in memory. After the next game, or at a
  power off, a screen names the game and says to make room ([RETURN_PATH](RETURN_PATH.md)).
- **A card that is almost full:** "Card almost full. Make room" for eight seconds, when less than 32 MB are left. The room
  held back for saves is free by then ([DATA_V1](DATA_V1.md#room-for-saves)). It can't be turned off either.
- **When:** never during a game, never before applications are ready, never while the handheld sleeps: the message waits
  in its file. Not while a game still closes, and not in the kids' menu.
- **One at a time,** and the newest wins, but a notice waits behind a warning. The volume bar and the quick panel take its
  place at once; a message that could not be read yet comes back.
- **Every look has it** in its quick panel's colors and letters, or in its own (`LOOK_TOAST_...` in its `look.h`). It never
  covers the chosen row or the hints: a look whose rows go down that far says where the chosen one is (`look_chosen`),
  and the toast stands above it. Egret's doesn't slide, Duckling shows none.
- **Cost:** a menu frame without a toast does nothing more, counted in the plain menu and Shrike; when the menu starts,
  about 4,000 instructions once. While it slides, only its own strip is drawn, 34 rows and as wide as the text, every
  16 ms for 0.15 s. While it stands still nothing runs, and a press costs one copy of the screen from memory more, about
  450,000 instructions. Before it comes the screen is read into that copy, in 12 pieces of about 0.8 ms (the whole
  screen takes 9 ms on C), so that a press waits for one piece at most. The menu grows by 3.4 KB at the start and 6.0 KB afterward, 2.4 and 4.0 KB packed.

## Messages over a game

What RetroArch has to say over a game (a saved state, a slot, fast forward, a controller, an achievement, a core's
own words) and what we say through it (battery low, a time limit, an alarm, a kept clip) is drawn as ours, not as
RetroArch's small widget. Written, run on a computer in the real RetroArch with both of its GL drivers,
**on no unit** ([bird-osd.h](../tools/system/bird-osd.h), `bird-message.patch`).

- **Look:** the [level bar](#the-level-bar)'s box and colors with the in-game menu's letters, three screen pixels to
  one. It slides up from the bottom edge in 0.15 s, stands 20 pixels above it and slides away. Up to three lines of 34
  letters; a longer one ends in three dots.
- **One at a time.** RetroArch's own message queue decides which, and for how long: the most important first, the
  others wait. A message meant for a second or more stays at least two.
- **Our words for the common ones**, in the menu's language: a state saved or loaded (with its slot above 0), a state
  that couldn't be saved or loaded, an achievement (its own name on the second line), a low battery, and a save that
  couldn't be read ([bird-osd-words.h](../tools/system/bird-osd-words.h), translated in `launcher/screen-text`). No
  "Saving state" on the way. Every other message keeps RetroArch's words, or the core's.
- **Letters:** the menu's own, with accents, and its drawings of Russian, Chinese, Japanese and Korean where the
  chosen language brings them. A message with a letter we can't draw keeps RetroArch's own font.
- **As before:** the fast-forward and pause signs, achievement trackers and RetroArch's menu. The achievement popup
  became a message.
- **Cost:** without a message one comparison a picture. A new text is painted in memory once; then each picture copies
  it into the screen's buffer once, with no shader and no blending, and draws the round corners at its two ends with
  scissored clears, so the graphics driver adds one drawing pass rather than four. The language's file is read once,
  at a game's first message. Not timed on a unit.

## The top bar

Settings > Appearance > Top bar chooses what the top bar shows: the battery as icon and percent, one of the two, or hidden, and a
mark for Wi-Fi (while joined) and for Bluetooth (while on). A hidden battery comes back from 15% down. The choices are
one word each in `Bird/state/bar-battery`, `bar-wifi`, `bar-bluetooth` and `bar-clock`, read behind the menu once the card is there
and with every battery reading, so they cost the first picture nothing.

The marks are one list with two drawings ([bird-marks.h](../launcher/bird-marks.h)). A look keeps its own battery,
asks `bar_battery_icon()` and `bar_battery_percent()` what to draw of it, and calls one of them. A look with smooth text
calls `draw_bar_smooth`, with antialiased icons in three weights, drawn ahead of time by
[tools/mark-icons.py](../tools/mark-icons.py). A look whose text is pixels, and the plain menu, call `draw_bar_marks`.
Every look that shows a battery has them. Avocet, Cormorant, Egret, Heron, Merlin, Oriole, Plover, Puffin, Sandpiper,
Siskin and Toucan show no status. Looks with a clock also have a row for it. A download has one more mark, with no choice to hide it
([background jobs](BACKGROUND_JOBS.md#in-the-menu)). Not built: a music mark, and the order of the marks.

## Notifications

Settings > Notifications, on by default. Off hides the notes that appear by themselves and only inform.
It does not hide a warning that progress could be lost, or the answer to something you just pressed.

| Note | Who draws it | Off |
| --- | --- | --- |
| Update available, download finished, Wi-Fi disconnected, box art finished, saves copied from another system's card | [The toast](#the-toast), in the menu | Hidden |
| Achievement unlocked, mastery, progress, the line at a game's start | RetroArch | Hidden; the achievements app still lists them |
| A save is not on the card, save questions, who is playing, second card out | A screen of its own | Shows |
| Battery empty, a menu or theme that stopped | A screen of its own | Shows |
| The screen-time limit coming up, an alarm | RetroArch or the clock | Shows: someone set it |
| Closing, Opening, game switched, D-pad as stick, clip saved, volume and brightness | The menu or the game | Shows: it answers a press |
| The box art question | The scraper, once | Shows: it asks, it does not tell |

- **A new note** goes through `bird_notice` ([The toast](#the-toast)); one that warns of lost progress is
  marked `always` in its line of `toast_receive`. A note over a game that only informs reads
  `Bird/state/notifications` where the game is set up. `toast_say` inside the menu is for answers and warnings.
- **Apps' own notes** use `bird_notice`, so they follow it.
- **Cost:** nothing before the menu and nothing while a game runs. The file is read when a note arrives, and at
  the launch of a game with achievements on.

## The level bar

Volume and brightness, our own, everywhere. Written and run on a computer, **on no unit**.

| Where | Who draws it |
| --- | --- |
| The menu, every look | [bird-level.h](../launcher/bird-level.h), over the look's screen |
| RetroArch games, in place of its message | [bird-level.h](../tools/system/bird-level.h), as cleared boxes into the GL picture |
| PSP, DS and ports | `bird-kiosk` |

- **One drawing:** [bird-level-draw.h](../launcher/bird-level-draw.h) is a list of rectangles. A sign, twenty marks of five
  percent each and the number.
- **How far one press goes** is a setting for each: 5 percent, or 10 or 2 (`Bird/state/volume-step` and
  `brightness-step`; no file means 5, and below 5 percent brightness always goes 3, then 1). `bird-fixed-controls` reads
  the two files when the card's folder can first be watched and again when one changes, never for a press.
  `bird-volume.sh` reads the volume one as it saves, and the menu the brightness one for its quick panel.
- **With the press.** `bird-fixed-controls` says the new level before the slow volume worker has saved it, as a datagram:
  to the game's host, else to the menu. It reads the saved level from the card once and steps its own copy from then
  on, so a stuck card holds up no later button. A change that fails is followed by the level that holds. Known: very
  fast up and down right at 0 or 100 can show a wrong end level.
- **It leaves by itself** after 1.2 s. In the menu any button takes it away at once and then does what it does.
- **A look's colors:** `LOOK_LEVEL_COLOURS` in its `look.h` (back, edge, filled, empty, sign and number), or else its
  quick panel's. A look that draws its own panel should name them; one that doesn't gets a neutral dark bar.
- **Where it sits in the menu:** at the top center, or `LOOK_LEVEL_Y` lines down, for a look with a title or a header
  there. Most of those put it at 388, just above the hints.
- **A look's own drawing**, a knob that turns: `#define LOOK_LEVEL 1` and `look_level()`
  ([bird-quick-style.h](../launcher/bird-quick-style.h)).
- **Cost:** hidden, one idle socket in the menu and one comparison a picture in RetroArch. Shown, the menu copies the
  screen once when the bar comes and after each thing it does; RetroArch clears some 70 small boxes a picture; the
  kiosk composes with the GPU, as its bar did before. None of it timed on a unit.
- Not there: the apps that draw the screen themselves (app kit, DSperate).
- **On a handheld (LB1):** press volume in the menu under three looks, in a GBA, a PlayStation and an N64 game with and
  without a bezel, and in a PSP game. The bar comes with the press, RetroArch shows no box of its own, the late-picture
  count does not rise, and Menu + volume shows brightness.

## Search

Host-tested, and in build 20 and later. The check on a handheld is still owed (M8). **Menu > Search**, in the [quick panel](#the-quick-panel), finds games by name. The Play page does not show it. The screen holds what was typed, four results and a keyboard of letters and
digits, so the list changes with every letter. Code: `launcher/bird-search.h`.

- **Matching:** every word typed must be somewhere in the name. Signs are left out, so PACMAN finds PAC-MAN. Names that begin with the first
  word come first, then names with a word that does, then the rest, each in library order. 18 letters at most.
- **Keyboard:** the D-pad moves, A types, B erases, and leaves once nothing is typed. Up from the top row and Down from the bottom row go to the results.
- **Results:** Up and Down move, L1 and R1 turn pages, A plays, Y opens Add to (Favorites or a collection), B goes back to the letters. The system of the lit game stands above the help line.
- **After a game** the same search and the same row are there again. B from the empty keyboard returns to where Search was opened (Home in Kids).
- **Cost** starts with the first letter. Search checks the whole name, including text past the first 96 letters and digits.
  The next letter checks only games that still match. Erasing a letter or replacing the catalog checks all names again.
  In Kids, the list also fills in when Favorites arrives. Results and the bits used to put them in order take up to
  153 KiB in memory. Search reads no file.
- The slot menu and `tools/frontend/plain.c` have no Search row.

## Emulator and power

Host-tested, and in build 20 and later. The check on a handheld is still owed (M9). **Start** on a system in Play > Systems, or on a game in any list (also
Favorites, Recent and a search result), opens two rows: the emulator and the power mode. Left, Right or A change the lit
one, which is saved at once. B goes back. The line under the systems list says so.

While our [small player](../apps/player/README.md) is on (it is off today), its systems have a third row, **Opens**:
**Fastest**, as it comes, or **With all extras**, which starts the game in RetroArch for rewind, shaders and cheats. No
program is named, and nothing has to be chosen: a game that asks for an extra gets it by itself. A game shows what its
system does until it is told otherwise. The words are the owner's (2026-12-26).

| Folder | Usual core | Also offered |
| --- | --- | --- |
| GB, GBC | gambatte | mgba |
| GBA | mgba | arq_gba (arqGBA: much less processor time, opens mGBA's saved positions) |
| MD, SEGACD | genesis_plus_gx | picodrive |
| MS | gearsystem | genesis_plus_gx, picodrive |
| GG | gearsystem | genesis_plus_gx |
| MAME | mame2003_plus | fbneo |
| FBNEO, CPS1, CPS2, NEOGEO | fbneo | mame2003_plus |
| NDS | DraStic, where a person added it | DSperate, an optional part (DSPERATE). Both play on one save |

The GBA page also says what each emulator trades, under the one shown: two short lines for mGBA (one while the small player adds OPENS) and
four for arqGBA, which the small player cannot run, only things that were measured. It drops the note about kept saves there, and nothing
is shown under a game's AS SYSTEM.

The pairs are `other_cores()` in `run-content.sh`; `generate-launcher-emulators.py` gives them their names and holds the one for DS. A core that
isn't on the card is not shown, and a system with one core says **Only one**.

- **Saves.** Each core has its own `Saves/` and `States/` folders, so it never reads what another wrote. The next
  start with the other core offers to [bring the save along](SAVE_CARRY.md), or says that it can't. The first one's saves stay where they are. Without managed saves
  (`bird-saves-v1`) the choice of core is ignored, and so it is while two handhelds [play together](NETPLAY.md), which need the same one. Arcade cores expect different ROM sets, so a game may not start on the other.
- **Order.** The game's own line, then its system's, then the usual core and [the power mode in settings](GAMING_STACK.md),
  field by field. A game whose emulator says **As system** follows the system.
- **The file** is `Bird/state/play-choices`: address, tab, core or `-`, tab, `balanced`, `performance`, `saver` or `-`,
  and where it was chosen a tab and `extras` or `fastest`. Where a game's start was chosen a tab and `title` or `resume` follow, with `-` before
  them if nothing was said about the extras.
  The address is the game's path or `system:` and its folder. A line that chooses nothing is removed.
- **Cost.** Nothing at start. The menu reads the file when the page opens, a launch reads it once.
- A locked menu (Kiosk, Kids) has no such page.

### Where a game starts

Written 2026-12-28, in no build yet, and hidden: the row and the setting show only while `Bird/dev/title-start` exists. **Starts at** on the same page
says **Last position**, as ever, or **Title screen**. A game does what its system does until it is told otherwise, and a system what
**Settings > Games > Start** says for all games (`Bird/state/game-start`, `title` or no file). It is there for every system that RetroArch plays.

RetroArch and the small player read it themselves (`bird_title_wanted()` in [bird-kept.h](../tools/system/bird-kept.h)), and with it a game that
opens by itself after a power off starts at its title screen as well. The last position isn't gone: it is
**Last position** in the [in-game menu](GAME_MENU.md#going-back), also after this session has saved a new one.

## Multiplayer

Host-tested, on no unit. **Play > Multiplayer** (id `play.together`, action 25) lists the person's own games that two handhelds can
play together, by system. A on one opens Host or Join, a [page with a program behind it](#pages-with-a-program-behind-them), and the game starts from there:
[playing together](NETPLAY.md). It is not there in Kids.

- **The list** is the menu's own Systems page with only those systems on it, then their games. It comes from the list of games the
  menu has already, so nothing more is read. Which folders count is `TOGETHER_FOLDERS` in [bird-page.h](../launcher/bird-page.h), the same as in
  `bird-together.c` (`test-menu-pages.py` compares them): no GBA, DS, N64 or PlayStation.
- **Without such a game** it says NO GAMES FOR THIS and which consoles would do.

## Pages with a program behind them

Host-tested, on no unit. Settings > Network > Wi-Fi and Bluetooth, Settings > Profiles and Multiplayer's Host or Join are pages of the menu, though a program of
their own knows what is on them ([bird-page.h](../launcher/bird-page.h)). The menu neither leaves nor starts
again, so each look draws them in its own way, and Up and Down never wait for the program.

1. **Opening the row** shows LOADING and asks `bird-init` to start the program's service (`bird-page-wifi`, `-bluetooth`,
   `-players`, `-together`). Nothing of this runs, and nothing is read, before that press. Without an answer the menu asks again every 8 s and goes back after the third time.
2. **The program writes the page** to `/run/bird/page` ([bird-page-out.h](../launcher/bird-page-out.h)) and says "Page" on
   the level bar's socket. A row has an id, a name, a value, a note, what A and X do on it, and flags: a heading, a quiet row, one that
   left and right change, small letters, the row to light. The highlight stays with its id when the page changes, once the person moved it.
3. **A press on a row** goes to the program's abstract socket, `bird-page-` and the page's name, as one letter and the id:
   A, X, `<` or `>`, B where the page asked for it (a join it can stop), and Q when the page is left. Each program has a
   name of its own, so one still ending never holds up the next page. A program that hears Q writes nothing more. Q is one
   datagram and is lost on a program that has not bound yet, so whatever still says "Page" for a page that isn't open is
   told Q again.
4. **A step that needs the whole screen**, such as typing a password, a name or a code, is told as a flag: the menu leaves with the
   row's action and the supervisor runs the program full screen, as before. Any other frontend still gets every one of them that way.

- **Select + Start** goes back from such a page like B, and leaves the full-screen programs: Wi-Fi, Bluetooth, the button test (hold both for a second there, as it shows
  presses), every app made with the [app kit](../apps/kit/README.md#what-to-know) and the Python screens.
- **Words** are translated by the program ([LANGUAGES](LANGUAGES.md#adding-a-text)). A name in letters the menu lacks is drawn small, or with `?`.
- **Leaving** ends the program. Only the program itself is told to stop, so a join or a stop of Wi-Fi it began goes on.
- **One radio.** Wi-Fi's and Multiplayer's program hold the lock of `/run/bird/page-radio` ([bird-page-radio.h](../launcher/bird-page-radio.h))
  until they have stopped the radio, which is after the menu has moved on. The next of them says "Getting ready..." until then, and the supervisor
  waits before a screen that uses Wi-Fi, before Multiplayer's game and before PortMaster. No other game waits. The kernel lets go of the lock when a program is
  killed, and one that hangs is waited for 20 seconds at most. With nothing stopping it is one look at a file.
- **Not in a locked menu**, as before. Files and Playtime stay full-screen programs.

## Time left

In build 20 and later, not yet checked on a handheld. **Settings > Battery** starts with TIME LEFT, and the title bar of the
[menu in a game](GAME_MENU.md) shows the same number beside the percent. `bird-powerstate` times each percent that goes
by while awake and off the cable ([bird-timeleft.h](../launcher/bird-timeleft.h)) and writes whole minutes, to the
nearest ten, to `/run/bird/battery-left`. It shows nothing until it has timed five percent, nothing on the cable, and
from one hour on only whole hours: the chip can't measure what is drawn. The learned rate is kept over a restart
(`Bird/state/battery-rate`), so a much heavier game than usual is followed only percent by percent.

## Version

Settings > System > About shows the version, from [tools/system/VERSION](../tools/system/VERSION). It is
fixed when the menu is built, so no start reads anything for it.

## Start picture

In build 20 and later, not yet checked on a handheld. **Settings > Appearance > Menu background** (action 28) chooses the picture behind the menu:
[a picture of your own](START_PICTURE.md).

## Players

In build 20 and later, not yet checked on a handheld. **Settings > Profiles** (action 27) runs `bird-players` in place of the menu: [several people on one handheld](PLAYERS.md).
Favorites and Recent are the chosen player's. The row is not there in a locked menu, like the rest of Settings.

## Game pictures

Host-tested, and in build 20 and later. The check on a handheld is still owed (M4). Settings > Appearance > Box art has five choices: beside, behind, in rows, off and video.

**Beside** is the default. Once the highlight has rested for 120 ms on a game that has a picture,
the list slides to the left in 180 ms and a panel opens at its right with the picture, the name and what the
[scraper](SCRAPER.md) knows: year, maker, genre, players.

- **It stays left** for a game without a picture, which shows its name and system instead. It goes back when the
  person leaves the game lists. After a game the first picture already has the list at the left, and the game's picture follows.
- **Where:** in a system's games, Favorites and Recent. A song, an app or a system there leaves the panel empty.
- **Any press ends the slide at once** and counts as always. A picture that belongs to the last game stays
  until the highlight rests again, with its own name under it.

**Behind:** the picture fills the screen behind the menu, dark enough for the help line to stand out. A game without
one brings the wallpaper back, and so does leaving the lists.

**In rows:** each name has a small picture at its left and two letters less room. The names stand there before the
pictures do, so nothing jumps. Each picture is a read of up to 2.5 KB, one for each turn of the event loop, so a press never
waits for a page of them.

For all of them:

- **The row of the setting** is there only with the scraper installed.
  Its `part` is `app:scraper`: such a row needs that installed app. The menu reads the setting with the rows of installed apps.
- **The files** are the scraper's, read with [bird-art.h](../apps/scraper/bird-art.h) and drawn as they are
  beside the list, at most 288 by 272. A larger picture counts as none. A system can have up to 65,536 entries
  in its picture table. The menu reads the newest complete copy and checks its sum before using it.
- **Mixed lists** can keep a table for each of the nine visible rows and one more for screenshots.
  Together the tables use up to 4 MiB plus one page. A missing table also gets a spot so a step to the
  next game can skip a failed lookup. Leaving the lists or replacing the catalog clears them.
  The scraper's completion notice clears them too, even when the menu hides the notice.
- **Code:** `launcher/bird-pictures.h`. The open menu is composed out of sight and copied, so the slide draws no text twice.

## Sounds, screensaver and clips

Three rows under **Settings > Screen & sound** (Menu sound and Vibration) and **Settings > Battery** (Screensaver), all off on a new card. Host-tested; the first three are in build 20 and later. The checks on a handheld are still owed (MS1 to MS12).

| Row | Choices | File in `Bird/state` |
| --- | --- | --- |
| Menu sound | Off, Clicks, Music, Both | `menu-sound` |
| Vibration | Off, 1 to 10. Left and Right step and stop at the ends; A goes round | `haptics` |
| Screensaver | Off, On | `screensaver` |

**Sounds** are a separate program, `bird-chime` (`tools/system/bird-chime.c`). The menu sends it one byte in a
datagram after the picture is drawn, and never waits. With the setting off the menu sends nothing and the supervisor
skips the service. It starts after applications are ready ([the first press](#the-first-press) covers the time before), and lets go of the sound device when a game starts, in
standby, and after 8 seconds without a click when there is no music. Music is the files in `Bird/music`, shuffled, or
when there are none the tune of the look on the screen ([FRONTENDS](FRONTENDS.md#a-looks-tune)), or our own. It is silent while sound from Listen or the radio is kept, also a paused one. With the
volume at 0 or muted, the music stops after 8 seconds and the sound device closes. It begins again when the volume goes
up, or when sound goes to headphones or a headset that has a volume. The tune and the clicks are made by the program from numbers
(`tools/system/bird-tune.h`), so nothing recorded or borrowed ships.

### The first press

With Clicks or Both, the first press after the picture is heard (2026-12-24). Host-tested with a stand-in sound
chip, on no unit (MS8 to MS10). The sound service only comes once applications are ready, so until then a second
program plays: `bird-click` (`kernel/rocknix/stock-root/bird-click.c`, 4 KB, no libraries).

| Step | When | |
| --- | --- | --- |
| `post-flash.sh` starts it | Release check passed and BIRD-DATA mounted, about 225 ms after Linux starts (estimate) | Only if `Bird/state/click-level` is there. It writes the pid file at once |
| It takes the menu's socket | At once | Presses wait there |
| It opens the codec without waiting, sets the mixer as last heard | [2 to 45 ms](AUDIO_SESSION.md#start-up) more (A, build 18) | A press that waited sounds now |
| `bird-chime` asks for the socket | When the sound service is up | It lets go at the next half second without a press, 3 s at the latest |
| PipeWire opens the card | Once `bird-click` is gone (`BIRD_CODEC_JOB`) | It stays powered, so nothing should pop |

The speaker has one holder at the start. `post-flash.sh` writes `/run/bird-click.pid` before the program is even
copied, so the sound service never starts its own wake beside it. `bird-click` never waits for a speaker that is
taken: it leaves the mixer alone and goes. It removes the file however it ends, and a number left by one that died
no longer runs, so the speaker is then woken as usual.

A press can be made at about 380 ms. With A's build 18 figures the codec takes samples from about 270 to 280
(estimate), so the first press should be on time. When the speaker is really audible after power-up has not been
measured (MS8). It also lets go at once for a game or an app, and after 8 seconds whatever happens.

`click-level` is the codec's mixer as it was when `bird-chime` last saw it, so volume and route are the person's. It
is removed when clicks are turned off, and when sound goes to a TV or a headset. With no file, nothing is started:
the start with sounds off tests for it once.

**Haptics** (2026-12-25; in build 21 and later) is a tick of the vibration motor for each press, in the plain
menu and in every look. The menu drives the motor itself, without the sound service: the pad's driver offers it to
Linux as a force feedback device, so choosing a step uploads one effect and each press after that writes one
event, after the picture. The driver starts the motor from a worker and the kernel stops it, so nothing waits. Off,
nothing is opened or uploaded, and a press makes the same tests as before. The effect belongs to the menu's
descriptor: leaving for a game or power off drops it and stops the motor. So the press that starts a game may barely
be felt. It starts once the card is read; presses before that are still. With the system's `rumble.enabled=0` the
driver ignores it. Step 1 is 16 ms at 63% power (what was Light), step 4 is
22 ms at full power (Medium) and step 10 is 40 ms (Strong). From step 4 the motor has full power, so higher steps only
run longer. The lengths are guesses, because a motor's start-up time can only be felt (MS12). A card that says
`light`, `medium` or `strong` reads as 1, 4 or 10.

**Screensaver:** after a minute without a press, a random game's box art and name (with the scraper's pictures) at a
new place every 10 seconds, or a small gray square without one. The first press only ends it. The screen still dims, 5 minutes after the
last press instead of 1, and auto sleep counts from the same moment as before. A locked Kids menu shows the square only.

**Clips:** when the highlight has rested a second on a game with its picture beside the list, the clip takes the
picture's place and repeats. Any press stops it, so nothing is read or drawn while a person scrolls. The menu decodes
no video: it draws frames the [scraper](SCRAPER.md#clips) made earlier.

## Settings are rows, not apps

A setting that is a choice belongs in the tree. The menu draws it like every other row, so
it lines up, costs no start of a program, and A or left and right change it while the page
stays open. The value stands between chevrons, `< 9 >`, on every setting whose value is known. Both are
always there, because every setting goes round from its last value to its first. The note under the list says what the value does, in one or two lines. The value shows first and
the card is written after it. If that fails the old value comes back.

On a card that was read and holds no game, the line under the list on Play, on Home and on Play's own rows, says
PUT GAMES IN ROMS ON A PC (BIRD-DATA/ROMS, in the computer). A card with games shows no line there.

L2 and R2 go to the first game of the last or next letter in a list of games, songs, books or films.
L1 and R1 turn a page.

A name too long for its row ends in two dots, as a long side label does. The selected name scrolls.
The dots return each time the name pauses at the beginning. The line of button
hints stays inside its strip: when it is full it first drops the word beside L1 and R1, then closes up, then drops L1
and R1, and only then shortens the random game's word to "?".

An app is for what needs its own screen: typing a Wi-Fi password, pairing, testing buttons,
an update. The battery app is no longer used by this menu. Its two settings moved into the tree
and still write the same `battery-policy` record.

Two app rows also say how things stand, as on a phone: on their own page, "Wi-Fi" is followed by Off, On or the name of
the network the handheld is on, and "Bluetooth" by Off or On (`launcher/bird-link-rows.h`). Both are read when the page
opens, from files alone: no program is asked, and nothing is read on the way to the menu. The name is in capitals, the
menu's face, and cut at 15 letters.

## Addresses

Anything that can be opened has one address, a line of text. Recent and Favorites both keep
these, so a rescan can move every index, and something missing keeps its line and returns
when the file does.

| Line | Means |
| --- | --- |
| `/storage/roms/...`, `/storage/media/...` | A game, a song, a book, a film |
| `system:GBA` | A system |
| `listen:Name`, `read:Name`, `watch:Name` | An album or category |
| `app:portmaster`, `app:clock/timer` | An app, or one of several rows of an installed one |
| `menu-play-ports` | A page of this tree |

A playlist is a [collection](COLLECTIONS.md) of songs.

**Recent** ([its page](RECENT_GAMES.md)): opening a game, song, book, film or app puts it
first. It is never there twice. Moving through menus and changing settings don't count.

**Favorites:** Y opens "Add to", where New Collection comes first, then Favorites and existing [collections](COLLECTIONS.md). It takes a game, song, book, film, album,
system, app or page. Not on the roots, and under Settings and Quit only on the
input tester. Places come first in the order they were added, then games in library
order. Up to 128 places, any number of games. B from something opened there leads back to it.

## Themes

**Settings > Appearance > Layout** holds one row for each added [theme](FRONTENDS.md#choosing-one-and-keeping-it) and is absent without one.
A row asks, then puts that menu up [without a restart](FRONTENDS.md#switching-without-a-restart), and in the theme that is in use it leads back to ours. So a theme must
show this page like any other. The separate **Theme** row under Appearance changes the colors.

## Home style

State: in the source, on a branch, host runs only, on no unit. Asked for on 2026-12-26: a person who only plays
games should not have to go through Play.

**Settings > Appearance > Home** is Everything, Games or Systems. A new and an existing card have Everything.

| Value | Home holds |
| --- | --- |
| Everything | The person's own [tiles](#tiles), the nine roots as a card comes |
| Games | Games played last, then favorite games, then games from each system in turn, then the dock |
| Systems | Each system with games, then the dock |

The dock is Play, Listen, Read, Watch and Tools where they hold something, then Settings and Quit. A theme may draw
it small ([Bunting](../apps/bunting/README.md), Wagtail, Sparrow); any other draws it as the last tiles.

- Egret, Waxbill, Kingfisher and Roller show a game's cover on its Home tile
  ([bird-covers.h](../launcher/bird-covers.h)). A press never waits for one: the tile is drawn as before, and covers
  are read one at a time once no button waits. On a handheld: not timed.
- It is made in [bird-home-style.h](../launcher/bird-home-style.h) as the same lines as a tiles file, so every look
  draws it with no code of its own, and a game on Home is that game, with its picture and facts.
- `Bird/state/home-style` holds `games` or `systems`; without the file it is Everything. The tiles file is not touched.
- A layout may have a Home of its own (games or systems), taken until a person chooses. One chosen without a restart
  shows it at once: the place the menu keeps for the next one says which Home its program had.
- Changing a tile with Y writes what is on screen as the person's tiles and goes back to Everything.
- At most 18 tiles. What doesn't fit is under Play.
- **The first picture of a cold start** is already that Home, or the person's own tiles, as
  [below](#home-in-the-first-picture).
- A look built as a strip of categories (bladebird, chorus, jotter, lifelist, linnet, tern and xmbird) sets
  `LOOK_GROUPED_HOME`: a made Home is then one category, **Games** or **Systems**, before the other roots, not a
  category each. The person's own tiles are as before.
- On a handheld: not tried. To check there: how long the first Home takes to change, and recent order after a game.

A look with a Home of its own names `LOOK_HOME_DEFAULT`
([harrier](../apps/harrier/README.md) and [courser](../apps/courser/README.md): the consoles;
[siskin](../apps/siskin/README.md) and [nuthatch](../apps/nuthatch/README.md): the games). It has that Home while the card holds no word under
Home and no moved tiles, and writes `everything` when a person chooses Everything.

### Home in the first picture

The start archive carries one note, `/opt/bird/theme/home`: the word `games` or `systems`, or else the person's
tiles file as it was. The start's menu reads it before its first picture, without the card.

Its last line names the roots that lead nowhere, `-create recent`, or is `-` alone. Home is drawn from it, tiles and
tones, until everything Home shows has been read. Then it changes once, or not at all.

- With Games or Systems it draws the dock and empty frames, then fills them when the card is read. Own tiles show
  their names at once; their pictures come with the card.
- A on a frame or a tile that has nothing behind it yet is kept and done when the card is read. It is dropped if
  something else stands there by then (the note can be older than the card), and by any other button. The same for A
  on Create or Tools before their apps are read.
- When all is read and the roots were not as the note said, the menu leaves the right line in `/run/bird/home-quiet`.
  The supervisor compares it with `Bird/state/home-quiet`, and if the card doesn't have it either, `themes.py home
  again` keeps it there and writes the note. The supervisor looks once a start, 10 seconds after a menu is up, the first
  one included. If that menu is left earlier, nothing waits, and the next menu gets the look. The menu itself writes
  nothing, a locked one says nothing, and a trial from memory never writes.
- `themes.py home` writes it, with the same checks and the same order of writes as choosing a theme. The menu asks
  for it once the person leaves the Appearance page or the "Add to" page after a change. Nothing is written at
  switch-off. A theme's archive carries the note too, and an update renews it.
- The rewrite runs beside the menu, at idle priority, and shows nothing. **Before the supervisor does anything the
  menu asks next, a power off or restart included, it waits for it.** With nothing running that costs one test.
- If it can't be done (battery low, a card fault, killed or cut off), the start keeps what it had, and `Bird/state/home-retry` has
  the supervisor try again at the next three starts, beside the menu too. After that only a change of Home, or of the
  roots that lead nowhere, asks. The file is written before each try and erased once the start is written.
- An update, over USB too, gives the new build's start that Home, also when the old build's start never had it.
- If the start's menu stops, `themes.py failed` goes back to the signed start file (or the theme without the
  note) and keeps the release and that note in `Bird/state/home-refused`. A new build tries it again, and so does
  a change of Home.
- What keeps running it beside the menu safe, and would not if it changed:
  - Nothing locks the start files. Whatever writes them must be asked through the supervisor, after the wait.
    A second writer would share the selector and could turn BIRD read-only under this one.
  - `bird-update.py` (over USB) does not go through the supervisor: it refuses while `/run/bird-home`, this
    run's own work folder, exists. A run that was killed leaves the folder until a restart.
  - The archive is whole on the card before the selector names it, so a power cut or a forced off keeps the old
    start. A supervisor started by hand beside the first does not wait.
  - The card check reads the data partition while the menu, and no program the menu asked for, is writing.
    It believes a fault only if two looks agree, and a fault only means no rewrite.
- With our own menu the note is one small part after the signed archive, under the name `home-style`. The note is
  at most 4,094 bytes; a longer tiles file is left out. A tiles file that is blank or holds the usual nine in
  their order says nothing of its own. A new card gets its note, with the line about the roots, after its first game or tool.
- Cost (estimates): one open and read before the first picture, and one 512-byte block in the archive for the
  style word. One rewrite of the archive per change; its time is not measured. An action chosen during it waits
  for the rest of it (about a second at most, a guess).
- Not covered yet: a freshly made card has no note until its first game or tool was left, and one with a new app
  has the old line until then. Until the note is written, each start still moves the tiles once.
- On a handheld: the order of one's own tiles works on C (build 30). The line about the roots is not tried.

## Tiles

Home holds 2 to 18 tiles. A tile is a root, a system or a game. It starts as the nine roots above.

- **Add:** Y on a root, a system or a game, then **Home** on the "Add to" page. It is the last row, so
  Y, Up, A does it. A new tile goes just before Settings.
- **Move or remove:** Y on a tile. The page starts with **Move**, which picks the tile up, and **Home**
  (ticked; choosing it takes the tile off).
- **Settings and Quit always have a tile.** Without them nobody could change it back or switch off.
- **A root without a tile stays in reach.** Favorites and Collections are then the last rows of Play, any
  other root the last row of Settings.
- **Settings > Appearance > Edit home tiles** goes to Home to arrange it ([Moving things](#moving-things)).
- `Bird/state/home-tiles`: root ids separated by spaces, as
  `play listen read watch favorites tools recent manage quit`. A system or game tile is a line of its own,
  its address, a tab and the name shown, as `system:SNES<tab>SNES`. A file that is damaged in any way,
  has fewer than 2 or more than 18 tiles, or lacks Settings or Quit is ignored whole, and the nine are used.
  The first change to them keeps that file as `home-tiles.damaged`. While the card can't give the file, no change is saved.
  A file is never saved past 4,094 bytes: a tile that would pass that is not added, and the menu says so.
  An older build ignores a file with a system or game tile and shows the nine; changing a tile there loses the others.
- **A tile whose game or system is gone** keeps its name. A does nothing on it; Y takes it off.

### Moving things

**A** picks a thing up, the **D-pad** carries it (the others close up behind it), **A** puts it down and **B**
puts it back where it was. A strip over the bottom says so while it lasts, the held tile's name reads
`> NAME <`, and no other button does anything.

- **Home:** from Settings > Appearance > Edit home tiles (A picks up, B leaves), or Y on a tile and **Move**,
  which picks it up at once and ends when it is put down.
- **Favorites and a collection:** Y on a row and **Move**. Favorite games stay in library order, so only the
  places above them move.

The new order is written when the thing is put down. If the card can't be written, it goes back and the menu
says so.

A look draws every tile, or says how many it holds at once (`LOOK_HOME_CAP`, [FRONTENDS](FRONTENDS.md)).
In such a look the others are a page on: a press that goes round the end of the page turns it.

`Bird/choices.txt` can also leave out a row or page below the roots: `-menu-` and its id with
dashes, such as `-menu-manage-system-report`. An update keeps such lines.

Both files are read once a start, behind the first picture, because the first picture doesn't
wait for the card.

So changed tiles appear a moment after a cold start, when the card is there. After a game or an
app they are right from the first picture.

The [release page](../configurator/README.md#home-tiles-and-menu-rows) sets both files for a new card.

### The first picture

Built and host-tested, **in no build** (`BIRD_TILE_WORD` in the launcher): keep the order a second
time in the clock block of the chip, whose registers keep their content while it has power, and
read it before the first picture. It costs one small kernel file read and no card write. It is
left out because nobody has shown that the boot ROM ignores that register, and a clash there could
stop a start before any code of ours runs.

The register is **0x07000100**, the first of the clock's 16 general-purpose words (Linux `nvmem0`,
offset 0, which reaches the first eight). On our Linux its file is under the clock's own folder,
`/sys/devices/platform/soc/7000000.rtc/nvmem0/nvmem`, and not under `/sys/bus/nvmem` (read on A, 2026-12-25). Who else uses that block, read in the sources on 2026-12-23:

| Who | What it uses there |
| --- | --- |
| Boot ROM | Not touched in the public H616 ROM ([BOOT_ROM](BOOT_ROM.md#what-depends-on-us)); that A has that ROM is unchecked. Its CPU wake-up flag and address are outside the block, at 0x070005c0 and 0x070005c4 (U-Boot 2026.01, `fel_utils.S`, H616). |
| Allwinner's own first stage (stock firmware) | 0x108 on an older chip, the A23: 0x5aa5a55a there starts USB recovery ([Chen-Yu Tsai](https://www.mail-archive.com/linux-sunxi@googlegroups.com/msg34500.html)). Not read for the H700, so other words are open |
| Other firmware | Not checked. A card of theirs in the same handheld could read or change the word |
| BL31 (upstream, H616 port) | None. CPU entry and power are at 0x07000400 and up, 0x08100000 and 0x09010000 |
| Our U-Boot | 0x118 counts unfinished starts, 0x11c is the one-use trial. Upstream U-Boot has no other use on H616 |
| bird-boot | 0x118 and 0x11c. Its `START` also 0x120 and 0x124 with the [card at 1.8 V](CARD_1V8.md), and 0x10c with [both kernels in one build](../kernel/bird-boot/README.md#the-word). Both are off |
| birdjump, `bird-fel.sh`, sunxi-fel | None. Returning to USB recovery uses 0x070005c0 |
| Deep sleep stub | 0x10c to 0x114 and 0x120 to 0x13c, and the RAM pad hold at 0x1f4. It needs other words before it comes into a build with either of those |
| Crash log and restart cause | None. Reserved RAM and the power chip |
| Linux clock driver | Offers the words as `nvmem0` and uses none itself. The kernel has the reboot-mode driver built in, but no device tree of ours has a node for it |

**0x07000100 is now "next start goes into a game"** (2026-12-25, for starting straight into the last game): one whole magic
value, written by Linux at switch-off, cleared by the menu program, never read or written by the loader. Any
other value means the menu. Only a `-DBIRD_STRAIGHT` build reads it, and no build is one
([RECENT_GAMES](RECENT_GAMES.md#a-start-without-the-menu)). The home tiles above planned the same word, are in no build, and need another one if they come.

A wrong value can't lose Settings or Quit: anything but nine different roots with both among them
is ignored and Home starts with the usual order. A valid but old order, from another card for example,
shows for one start until the card's file corrects it.

**Before it may go into a build:** copy the boot ROM out of a handheld, which only reads, search it
for uses of 0x07000100 to 0x0700013c, and look at what the stock firmware's first stage does there
(M2).

Rejected: a line for the kernel in `extlinux.conf` or a last piece of the early archive (each
change on the handheld would rewrite a start-up file), and reading the card before the picture
(it is first there about 20 ms after the menu, its files much later).

## Languages

**Settings > System > Language**. English is built in. Every other language is one file the card may or may not hold,
and left and right pass over the ones it doesn't. A on the row opens the Language screen (`bird-store languages`, the
address `languages` of an `open-app` request), where one is also downloaded or removed; a frontend can open it the same
way and reads the choice again afterward. The design, the file and how to add texts are in [LANGUAGES](LANGUAGES.md).

## A game's page

Host-tested, on no unit. **Select** on a game in any list (also Favorites, Recent, a collection and a search result) opens a
page about it: its picture, year, maker, genre, players, the time played and whether it is finished. Left and right (or up and
down) go to the games beside it, A plays it, B or Select goes back to the list, on the game last shown. A detail that
isn't known has no line.

**X on the game's Start page** opens the same page, and the footer there says X Details. So the page stays reachable in a
look that gives Select to something else. On a system's Start page X does nothing and has no hint.

- **Every look has it** without knowing about it: like the quick panel it takes the screen while the list is drawn to a copy.
  A look gives its colors with `LOOK_PAGE`, else they are the plain ones. Magpie uses Select to find things, so there the
  page is on a click of the right stick (`LOOK_PAGE_BUTTON`).
- **Not in Kids.** With L1, L2, R1 and R2 held, Select still locks.
- **Time played** is the [Playtime](PLAYTIME.md) app's totals and the journal since, for the person playing. Without the app
  there is no journal and no line.
- The words are drawn first, then the picture, then the time, so a step never waits for a picture. The setting for pictures
  beside the list doesn't apply here.
- **Screenshot.** If the [Scraper](SCRAPER.md#screenshots) was told to fetch them, the box and the game in play stand side
  by side and the facts go under them. The page reads each picture and the facts once.
  If the list has pictures off, closing the page releases the picture files and their tables.
- **Cost:** nothing until Select. Its labels are English only so far.

## Locking the menu

Kid and kiosk mode (2026-12-24). Host-tested, and in build 20 and later. The check on a handheld is still owed (M7).

**Hold L1, L2, R1 and R2 and press Select**, anywhere in the menu, to lock it. The same buttons unlock it.
**Settings > System > Menu lock > Lock mode** says which of the two the buttons turn on:

| | Kiosk (the usual one) | Kids |
| --- | --- | --- |
| Home | Play, Listen, Read, Watch, Recent, Quit | Favorites, Quit |
| Can play | Everything | What a grown-up made a favorite, and what is inside it |
| Recent | Yes | No |
| The quick panel on Menu | Yes, without Wi-Fi | Search, Random game and Brightness, among what is shown here |
| Settings, Tools, PortMaster | Never opens, also from Recent or Favorites | The same |
| Y (Add to) | Off | Off |

So for a child: unlocked, press Y on the games, systems or albums they may have, set the mode to Kids, then lock. In Kids, [Search](#search) and Random game are in [the quick panel](#the-quick-panel): they find only the favorite games and the games of a favorite system (not those that are only in a collection), and B from there leads home. A favorite of the Search row does nothing. In Duckling the panel is a single present, with no words: it goes to a random favorite.

- **The mode in force** is one word, `kids` or `kiosk`, in `Bird/state/lock`. If the file is missing, the menu is unlocked.
  An empty, unreadable or unrecognized file keeps the menu in kiosk mode.
  So does an error looking up the file or its folder. If the card cannot say
  whether the lock exists, [changing players](PLAYERS.md) waits and RetroArch
  keeps its own settings closed. The lock survives a restart.
  Deleting the file on a computer unlocks the menu too.
- **Other programs** that must not run while locked (a switcher, SSH) look for that file.
- **Cost:** a cold start reads that file once, when the card is there, before anything queued can start. A return from a game reads
  nothing: the mode travels in the return record. Nothing is added before the first picture, so for the moment until the card is
  there (about 0.3 s on A, estimate) a locked cold start still shows the usual Home. Nothing under Settings can be changed in that time.
  If the card calls for a lock, a game page or quick panel opened before the card was ready closes.
- **Inside a game** the menus are locked too: RetroArch's (its hold-button shortcuts to save, load and quit stay), the
  PSP pause menu and the DS menu button. The [game switcher](GAME_SWITCH.md) is off in Kids.
- **Unlock code** (Settings > System > Menu lock > Unlock code, off by default): turning it on asks for four presses of A, B, X, Y,
  the D-pad, L1 or R1. Unlocking then asks for the same four after the chord. A wrong one stays locked, Select or Menu gives up.
  It is kept in `Bird/state/lock-code`. It stops a child who has seen the buttons, not someone with a computer.
- **A forgotten code:** hold L2+R2 as it starts (the card shows up on a computer) and delete `Bird/state/lock` and
  `Bird/state/lock-code`.
- **Not locked yet:** the menus of ports. A theme that isn't our menu doesn't know the chord. The themes are under
  Settings, so a locked menu can't switch to one.

## For another frontend

Include the generated header and [bird-menu-tree.h](../launcher/bird-menu-tree.h), which works out the rows of
a page on this card and holds the rules of point 1. Read the `.tsv` when it isn't C. How to add a frontend and check it:
[FRONTENDS](FRONTENDS.md#adding-one). Keep these the same:

1. Labels, order and trails, the hidden rows, and the rule for the root without a tile.
2. Addresses in `favorites.txt`, `recent.txt` and `collections/NAME.txt`, and lines you don't know stay in the file.
3. The files of the settings.
4. The rows of installed apps, with their rules.
5. The language, with `read_menu_language()` in the tree's header. The letters with a mark are small letters in the texts.
6. [The lock](#locking-the-menu): `menu_lock = read_menu_lock()` once the card is there, before anything can start.
   Just before it `read_person()` from `launcher/bird-person.h`, and Favorites and Recent through `person_path()`: [whose lists](PLAYERS.md).
7. Exit status as the action. Node numbers hold within one build only: keep them in `/run`,
   never on the card.

The slot menu ([slot-launcher.c](../launcher/slot-launcher.c)) does not use the tree yet.

## Where things went

| Before | Now |
| --- | --- |
| Play > Systems > Ports | Play > Ports > Installed |
| Play > Favorites | The same, or a tile |
| Play > Ports > PortMaster | Tools > PortMaster again (2026-12-28) |
| Settings > Games > Scraper | Tools > Scraper (2026-12-28) |
| Play > Together | Play > Multiplayer (2026-12-28) |
| Tools > Input tester | Settings > Controls > Input tester |
| Tools > Battery, Power | Settings > Battery and Settings > Games > Performance mode |
| Tools > Menu dimming | Settings > Screen & sound > Dim the menu |
| Tools > Bluetooth, Wi-Fi | Settings > Network |
| Tools > Update | Settings > System > Updater |
| Tools > Import saves | Settings > Games > Saves > Import saves |
| Tools > Recent games | Settings > Appearance > Recent list |
| Tools > Problem report | Settings > System > Report a problem |
| Tools > RAM reserve | Settings > System > About |
| Quit > Reload | Gone. It restarted the menu to pick up new lists, which now happens by itself |
| | Quit > Sleep: the same standby as the power button |

Builds up to 15 have the old places.

## The menu's own size

Every byte of the early menu is read and unpacked before the first picture, 100 KB in about 4.2 ms, so it is built for size
([build-bird-local-binary.sh](../kernel/rocknix/build-bird-local-binary.sh)): `-Os`, no frame pointer, no outlined
pieces (they cost instructions on the way to the picture) and no automatic vectors. **What draws is written for speed in the source instead:** the
loops over pixels carry `UNROLLED`, a fill writes 32 pixels a turn and a copy four. A new loop over pixels needs the same,
or it gets slower than it was at `-O2`. `-Oz` is smaller still, but its first picture took 8% more instructions.

The pages above, the right-hand column, Read and Watch by collection, and Multiplayer, against main eae94e6ff (host counts, clang 18, 2026-12-28; not timed on a unit):

| | Before | After |
| --- | --- | --- |
| Early menu, packed | 103,902 | 101,552 |
| Later menu, packed | 103,914 | 101,957 |
| Instructions to the first picture | 336,097 | 323,475 |
| Until it waits for a press | 370,279 | 353,677 |
| Down | 28,644 | 26,962 |
| A on Play | 203,751 | 187,598 |
| Files opened and read before the first picture | 15 and 0 | 15 and 0 |

One more row, Tools, is on that first picture. `bird-page.h` holds 48 rows and two copies of a page of 12 KB in memory, and an "All" as long as the longest library reserves 3 MB. Nothing touches either before it opens.

## What it costs

What any number of home tiles costs, compared with `main` on 2026-12-26: the early menu program is 4.4 KB larger, 2.5 KB
compressed, about 0.1 ms of a start by the same rate (estimate). It reaches the first picture in fewer
instructions than before in all 79 looks, because the same change stops searching pages for a root without
a tile where none can be (counted on a computer, not timed on a handheld). No file is added.

Host figures against the menu before, dc14c0e. The menu program is 3.1 KB larger compressed.
One step in a list writes the same pixels with the same two system calls. Opening Home
writes three more rows. A start reads two small files behind the first picture, and no game
start or return reads more than before.

Game pictures with all four choices, against 5ac01f29: the early menu grows by 8.4 KB compressed (13 KB uncompressed) and the
other by 8.3 KB. At the [measured 42 ms for each MB](BOOT_STAGES.md#the-initramfs) of early archive that is about 0.35 ms
of every start, an estimate until M4 measures it. Without the scraper no file is opened, nothing wakes the menu and a
step in a list writes the same pixels as before. With it, one more small file is read with the rows of installed apps, for the
setting. A game costs one read of up to 39 KB and, beside, one of 512 bytes, after the highlight rests. A system's first game
costs its table. Memory touched while pictures show: up to 2 MB beside, 1.8 MB behind, 0.6 MB in rows. Most of
it is given back when the lists are left. These are host counts.

Languages, against 8704acf2: the early menu grows by 1.6 KB compressed, about 0.07 ms of a start by the same rate (estimate), and the
other by 1.8 KB. In English a cold start tries to open one more file behind the first picture and a return reads nothing more. Each letter drawn costs one more comparison.

Rows of installed apps, against 9e6d9a00: the early menu grows by 0.9 KB compressed and the other by
1.3 KB, 3 KB of each uncompressed, and 8 KB of memory is touched only by a card with a list of apps. A cold start
does nothing more before its first picture. A return from a game does one more file open before it.
