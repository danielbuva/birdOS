# Does a download stop for a game, and is it still whole afterward?

A long job runs behind the menu, ends at once when a game starts, and goes on with the next menu. `model.blood`
describes the supervisor, the runner, what is on the card, a canceled download and a power cut at any moment. 170 states.

| Rule left out | What happens |
| --- | --- |
| Whoever stops the runner says so first, and the runner looks once it is in its group | A game started right behind the menu, and the download goes on through it |
| The note of how much is there is written after the bytes are on the card | After a power cut it counts bytes that never arrived |
| It goes on from the note, as the file has its full size from the start | A file with a hole in it gets its final name |
| The job goes when the whole file has its name | The download is forgotten |
| A canceled job is taken from the list | The menu shows a download that isn't there |

The first and the last rule were missing in the code on 2026-12-26, before it came to `main`. The real runner is stopped
at 40 different moments in `kernel/rocknix/tests/test-app-start.py`, and the real download is cut in
`tools/cloud/check-update-writes.py`.

## A page of the menu takes the radio

The Wi-Fi and Multiplayer [pages of the menu](../../docs/MENU.md#pages-with-a-program-behind-them) let the download rest and
have it go on when they are left. `rest.blood` goes through both, one file at a time, beside a game that is chosen at any
moment and the next menu (298 states). It takes for granted that no game is so short that a page's program is still between
two writes when the next menu comes.

| Rule left out | What happens |
| --- | --- |
| The stop before a game empties `jobs-rest`, and before `jobs-may` | The page's program puts the word back, and the download goes on in the game |
| `again` looks whether `jobs-rest` has something in it | The same |
| `again` does nothing without a menu | The same, when the game's stop comes while `rest` is between its two files |
| `jobs-may` is written before the menu starts | A page that comes back with the menu finds nothing to rest, and shares the radio with the download |

The third was missing until 2026-12-28. The moment is some microseconds long, so only the model has seen it.

Behind a shut lid: [lid.blood](../music-model/README.md#behind-the-shut-lid).

Not described: Wi-Fi (the [Wi-Fi model](../wifi-model/README.md)), the battery, failed tries, two jobs in turn.

Run it in a copy of this folder: `blood test --show-output`.
