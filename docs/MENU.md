# The menu's structure

One tree of rows for every frontend: [launcher/menu.tsv](../launcher/menu.tsv). It decides
which rows exist, what they are called, where they are and what A does. How they look and
how a person moves between them stays each frontend's own.

State: in the source, host-tested, on no unit. dani set the nine roots and the trails on
2026-12-23. Checks: [M1](HANDHELD_CHECKS.md#3-on-b-speed-and-power).

## Home

| Play | Listen | Read |
| --- | --- | --- |
| **Watch** | **Create** | **Tools** |
| **Recent** | **Manage** | **Quit** |

Our menu lists them from top to bottom in that order, nine rows on one screen.

- **Nothing opens an empty page.** A page or list without rows is not shown. A root keeps
  its place so the others don't move: it is drawn quietly and A does nothing. Create and
  Tools are like that until their first app exists.
- **A list still being read says LOADING.** If it turns out empty, the menu steps back.

## The file

Tabs between columns: `id label kind target part recent`. Order in the file is order on
screen. A dot in the id puts a row on the page before it.

| Kind | A does |
| --- | --- |
| `page` | Opens the rows below it |
| `list` | Opens a list from the card: systems, ports, favorites, recent, listen, read, watch |
| `open` | Ends the menu with an [action](SUPERVISOR.md); the supervisor runs the app and comes back |
| `setting` | Changes the value in place |
| `info` | Nothing. The row shows a fact |
| `power` | Restart or shut down |
| `later` | Not built yet. Kept here as the agreed place, never shown |

`part` names the [optional part](CHOICES.md) a row needs. `recent` means opening it counts
as activity.

After a change run `./generate-launcher-menu.py`. It writes `launcher/menu.generated.h` and
refuses a label that would not fit, a tenth row on a page, an unknown action or a row
without its page. The menu parses nothing at run time.

- **A new app:** give its `later` row a kind, a target and, if it needs one, a part. Add the
  action's number in the generator and its line in
  [supervisor.sh](../kernel/rocknix/stock-root/supervisor.sh). The pages above it appear by
  themselves.
- **A new setting** that is one word in a file: a `setting` row and one line per choice in
  the second half of the file. No code.
- **A new category** under Listen, Read or Watch is a folder on the card. A new system is a
  ROM folder. Neither needs this file.

## Settings are rows, not apps

A setting that is a choice belongs in the tree. The menu draws it like every other row, so
it lines up, costs no start of a program, and A or left and right change it while the page
stays open. The line under the list says what the value does. The value shows first and
the card is written after it. If that fails the old value comes back.

An app is for what needs its own screen: typing a Wi-Fi password, pairing, testing buttons,
an update. The battery app is no longer used by this menu. Its two settings moved into the tree
and still write the same `battery-policy` record.

## Addresses

Anything that can be opened has one address, a line of text. Recent and Favorites both keep
these, so a rescan can move every index, and something missing keeps its line and returns
when the file does.

| Line | Means |
| --- | --- |
| `/storage/roms/...`, `/storage/media/...` | A game, a song, a book, a film |
| `system:GBA` | A system |
| `listen:Name`, `read:Name`, `watch:Name` | An album or category |
| `app:portmaster` | An app |
| `menu-play-ports` | A page of this tree |

Playlists will get a line of their own once the catalogue has them. It has none today.

**Recent** ([its page](RECENT_GAMES.md)): opening a game, song, book, film or app puts it
first. It is never there twice. Moving through menus and changing settings don't count.

**Favorites:** Y adds or removes the selected row, on a game, song, book, film, album,
system, app or page. Not on the roots, and under Manage and Quit only on the
input tester. Places come first in the order they were added, then games in library
order. Up to 128 places, any number of games. B from something opened there leads back to it.

## Tiles

**Manage > Appearance > Home tiles** changes any of the nine. There are ten roots: the nine
above and Favorites. A tile that takes a root another tile has swaps with it.

- **The root without a tile stays in reach.** Favorites is then the last row of Play, any
  other root the last row of Manage.
- **Manage and Quit always have a tile.** Without them nobody could change it back or switch off.
- `Bird/state/home-tiles` holds the nine ids on one line, such as
  `play listen read watch favorites tools recent manage quit`. Anything else in it is
  ignored whole, and the nine above are used.

`Bird/choices.txt` can also leave out a row or page below the roots: `-menu-` and its id with
dashes, such as `-menu-manage-system-diagnostics`. An update keeps such lines.

Both files are read once a start, behind the first picture, because the first picture doesn't
wait for the card. Changed tiles therefore appear a moment after a cold start, when the card
is there. After a game or an app they are right from the first picture.

**Open:** the release page has no controls for tiles and rows yet. It only has to write
those two files.

## For another frontend

Include the generated header, or read the `.tsv` when it isn't C. Keep these the same:

1. Labels, order and trails, the hidden rows, and the rule for the root without a tile.
2. Addresses in `favorites.txt` and `recent.txt`, and lines you don't know stay in the file.
3. The files of the settings.
4. Exit status as the action. Node numbers hold within one build only: keep them in `/run`,
   never on the card.

The slot menu ([slot-launcher.c](../launcher/slot-launcher.c)) does not use the tree yet.

## Where things went

| Before | Now |
| --- | --- |
| Play > Systems > Ports | Play > Ports > Installed |
| Play > Favorites | The same, or a tile |
| Tools > PortMaster | Play > Ports > PortMaster |
| Tools > Input tester | Manage > Hardware |
| Tools > Battery, Power | Manage > Hardware > Battery |
| Tools > Menu dimming | Manage > Hardware > Display |
| Tools > Bluetooth, Wi-Fi | Manage > Network |
| Tools > Update | Manage > Software > Updates |
| Tools > Import saves | Manage > Content > Saves |
| Tools > Recent games | Manage > Content > Recent list |
| Tools > Problem report | Manage > System > Diagnostics |
| Tools > RAM reserve | Manage > System > Information |
| Quit > Reload | Gone. It restarted the menu to pick up new lists, which now happens by itself |
| | Quit > Sleep: the same standby as the power button |

Builds up to 15 have the old places.

## What it costs

Host figures against the menu before, dc14c0e. The menu program is 3.1 KB larger compressed.
One step in a list writes the same pixels with the same two system calls. Opening Home
writes three more rows. A start reads two small files behind the first picture, and no game
start or return reads more than before.
