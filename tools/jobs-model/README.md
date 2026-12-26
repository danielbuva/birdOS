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

Behind a shut lid: [lid.blood](../music-model/README.md#behind-the-shut-lid).

Not described: Wi-Fi (the [Wi-Fi model](../wifi-model/README.md)), the battery, failed tries, two jobs in turn.

Run it in a copy of this folder: `blood test --show-output`.
