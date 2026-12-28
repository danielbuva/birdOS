# Collections

Lists a person makes and names, with games from any system, and songs, books, films, systems, albums and apps beside them.
Host-tested, on no unit (M9).

## In the menu

- **Y is "Add to"** on everything Y could make a favorite. The page holds Favorites first, then each collection, then
  New collection. `*` marks the ones that hold the row. A adds or takes out and goes back. Y then A is a favorite, as
  quick as before. Y or B leaves without a change.
- **Play > Collections** lists them by name; A opens one. Rows are in the order they were added, up to 512; Y, **Move** changes it ([Moving things](MENU.md#moving-things)).
  Reading stops when all 512 rows are filled. **Add to** stops as soon as it finds the address.
  Editing still keeps the rest of the file, including lines beyond the last row the menu can show.
  B from a game started there comes back to it.
- **Y on a collection's name** renames or deletes it. Deleting removes the list, never a game.
  A new name has to be free when the collection takes it. A second list with that name stays put,
  even if the card can't read it.
- **Taking out the last row** removes the collection.
- **X is a random game:** any game from Play > Systems, one from the row lit (a system, a collection, Favorites, Recent,
  a folder of songs), or one from the list on the screen. Not on Home. In Kids mode only from the list on the screen.
- **A song** started from a collection plays on through the songs after it and around to the ones before. That is the
  playlist: there is no second kind of list. The bumper controls of the player skip.
- **Locked** ([kid and kiosk mode](MENU.md#locking-the-menu)): Y is off and Collections is out of reach in Kids.
- **Home tile:** Collections is a root, so any tile can hold it. Without a tile it is the last row of Play.

The keyboard is Wi-Fi's. It runs in `bird-input-tester --collection`, started by the supervisor when the menu leaves
with status 26, with `new` and an address or `edit` and a name in `/run/bird/bird-launch-request`.

Home is the last row of the page ([Tiles](MENU.md#tiles)).

## In Read and Watch

Both open on what is in them, without a level ALL in between (2026-12-28). Host-tested, on no unit.

- **Without a collection:** each book or film, with the folders a person made on the card above them.
- **With one that holds a book** (or a film on Watch): those collections first, then folders, then whatever is in neither. A collection
  that holds only games stays under Play.
- **An "All" of one's own:** Y on a book or film offers ALL. It makes a collection "All" that holds the page itself, so it lists everything, also
  what is copied to the card later. Taking it out there removes it. The line in the file is the page's address, `menu-read` or `menu-watch`.
- **Listen** keeps its albums and ALL, since songs play on through a list.
- **When it is read:** behind the menu, once the card is there and it waits for a press, or as the page opens before that. Without a collection
  that is one open that finds nothing.

## Finished

A game's "Add to" page offers **Finished** right under Favorites, before any such collection exists (Y, down, A).
It is an ordinary collection, so Play > Collections > Finished is the list of finished games, and X picks one
at random. In every list of games a finished one carries a tick. The file is `Finished.txt` in every language and
the menu shows the word in its own; a collection a person had already named Finished is the same one, whatever its
capitals. Taking the last game out removes the file. Songs, films and books are not offered it.

The tick is drawn by the plain menu only: the other looks list the collection but don't mark the games yet.

The file is read once, while the menu waits for a press, after favorites and recent games. Drawing a list never
reads the card: a list opened before that read shows its ticks as soon as it is done. Without a file the read is
a single open that finds nothing.

## The files

`Bird/state/collections/NAME.txt` (another [player](PLAYERS.md)'s under `Bird/players/ID/collections/`), one [address](MENU.md#addresses) a line, as in `favorites.txt`. The file's name is the
collection's: up to 63 bytes, none of `" * / : < > ? \ |`, no leading dot. The menu shows it in capitals, and `?` for a
letter its font lacks. Up to 32 are read. The [converter](CONVERTER.md) writes the same files, and a
[second card's old system](SECOND_CARD.md#favorites-collections-and-box-art-from-another-system) adds to them.

A line the card can't resolve stays in the file and comes back with its game. Every change writes a new file beside the
old one, flushes it and renames it over.

## Renamed files

The [library index](LIBRARY_INDEX.md) notes the size and a digest of every game or media file a list names
(`Bird/library/address-marks.json`). When such a file is gone and exactly one file matches, its lines in favorites,
Recent and every collection take the new path, and `moves.tsv` says so. Files up to 64 MiB are compared whole, larger
ones by 32 blocks spread over them.

Not followed:

- A file added to a list since the last start, and renamed before the next one: it has no mark yet.
- A file whose contents changed, or two identical copies. A guess could open another game's save.
- Games on a second card.
- Saves. They are named after the game's file, and the index doesn't rename them.

## Cost

Nothing is read before the first picture unless it is a collection page. The names are read when Collections or "Add to"
opens. The player reads its list from `/run`.
