# Home tiles

This follows the launcher's Home page from the order on the card through
adding, removing and moving tiles. `read` starts with the decoded contents of
`Bird/state/home-tiles`. The usual order comes from the first nine roots in
[menu.tsv](../../launcher/menu.tsv).

In `Browse`, Y opens `AddTo`. Choosing Home there adds or removes a tile.
Move goes straight to `Holding`. Home tiles under Appearance starts in
`Arranging`, where A picks a tile up. While holding it, A drops it and B
puts it back. `live` is the order now, `kept` the order at pickup and
`saved` the order a new start would show. `Go` takes a visible row across
all pages, starting at zero. A tile whose game has gone is a tile like any
other: Y can move it and take it off.

[Rules and source functions](rules.md) · [Blood model](model.blood) · [Examples](model_tests.blood)

## Result, 2026-12-26 (host, on no handheld)

`python3 -B replay.py --runs 300 --seed 1` presses random buttons in the
real menu, `launcher/bird-launcher.c`, with random tile files, a card that
now and then refuses a write, tiles whose game has gone, and a third of the time a Home made from the
card's games or systems. After each press it
asks the model for the same order, the same file, the same page and the same
lit row. 900 of 900 runs of 14 presses agree. With the made Home left in place after a change, a fifth are refused.
Since 2026-12-29 a tile file with something wrong in it has to go beside the
new one before a change is saved. The replay's card can refuse that too, and
no run lost such a file.

It found one fault, now repaired: Y did nothing on a tile whose game or
system had gone, so nobody could take it off. The page behind Y knew such a
tile, but the button first asked whether the row could be a favorite. The
test in `kernel/rocknix/tests/launcher-runtime-host.c` had opened that page
without the button.

## Left out

The model takes the destination from the look and an item's address from
the catalog. It skips drawing, file parsing, label changes, early startup
caches, the other choices on Add to and edits to Favorites or collections.
What a made Home holds, and the note for the first picture, are left out too.
`can_save` includes the space for the text and the result of writing the file.
The replay card supports moving a broken tile file aside without replacing
an earlier copy and moving it back if the write fails. The model checks
the resulting Home. It does not count the copies.

## Run it

With Blood 0.0.21, in a copy of this folder: `blood test --show-output`.
