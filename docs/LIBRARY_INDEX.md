# Library index: any card, any files

Why it changed: the launcher's catalogue used to be generated from one card on
a Mac and compiled into the launcher, so the menu only ever showed that card's
files. That kept boot fast (no scan, browse before storage mounts), but a
different card showed the wrong library until someone rebuilt the launcher.

Now the library belongs to the card. The compiled catalogue stays as the
zero-cost fast path; the card carries its own catalogue that the launcher adopts
when it differs.

## Pieces

| Piece | Where | Runs |
|---|---|---|
| Catalogue model, display names, binary format | `generate-launcher-catalog.py` (`render_binary`, `build_tables`) | build time and on device |
| Indexer: sort files into birdOS folders, incremental scan, write catalogue | `bird-library-index.py` | on device in the background, or on a Mac against a mounted card |
| Loader: read, bounds-check, swap tables | `launcher/bird-launcher.c` (`catalog_load_runtime_once`, `adopt_card_catalog_after_storage`) | launcher |
| Background start | `kernel/rocknix/stock-root/supervisor.sh` (`start_library_index`) | once per boot |

Files on the card (`BIRD-DATA`, seen as `/storage/bird-data` on device):

- `Bird/state/library.catalog`: the runtime catalogue (binary, written atomically).
- `Bird/library/index-state.json` stores per-folder mtimes, matching names and
  the identity of the catalogue produced from them.
- `Bird/library/inventory.tsv`: same format as `launcher/library.inventory.tsv`.
- `Bird/library/report.txt`: last summary, files it could not place, conflicts.
- `Bird/library/moves.tsv`: every rename the indexer made (from, to), for undo.
- `Bird/library/keep-layout`: create it to stop the indexer moving anything.
- `Bird/dev/no-library-index`: create it to stop the background run entirely.

## Converting other layouts

Before scanning, the indexer renames folders other firmware uses into the
canonical ones the content dispatcher understands (`sfc` to `SNES`,
`megadrive`/`genesis` to `MD`, `nes` to `FC`, `Music` to `MEDIA/LISTEN`,
`Movies` to `MEDIA/WATCH`, and so on; full table in `ROM_ALIASES` and
`MEDIA_ALIASES`). Loose files directly in `ROMS/` or `MEDIA/` move into the one
folder their extension belongs to (`.gba` to `GBA`). Ambiguous extensions
(`.zip`, `.bin`, `.iso`, `.chd`, `.cue`) and ambiguous folder names (`arcade`,
`atari`, `pc`) are left alone and listed in `report.txt`. Renames stay inside
one filesystem, never overwrite and never delete files; an emptied alias folder
is removed.

Case differences need no rename on exFAT (case-insensitive), so `roms/snes`
already works as `ROMS/SNES`.

## Incremental updates

Adding or removing a file changes its folder's mtime. The indexer checks each
content folder and re-lists only new or changed folders. It rechecks a folder
modified within 2 s of the scan on the next run to account for filesystem
timestamp granularity. Layout conversion still checks the two top-level folders.

The old cache saved directory reads but still sorted and encoded every title
on each boot. Now the indexer compares the complete folder set, including
deleted folders, with the cache and checks the catalogue header and file size.
When the folder data and catalogue identity match, it skips building paths,
sorting titles and rendering the binary. A changed generator, a missing or
truncated catalogue, a missing inventory, `--force` or `--header-output`
triggers a rebuild. Use `--force` to check every catalogue byte and repair
a damaged body even if its header looks intact. The indexer publishes the
catalogue and inventory before updating the cache.

## Catalogue file (v1)

Little-endian. 128-byte header: magic `BIRDCAT\0`, version, header size, file
size, counts (systems, games, media categories, media entries, string pool
bytes), Listen/Read/Watch category ranges, and a 16-byte identity (SHA-256 of
the file with the identity zeroed). Then the same fixed-width tables the C
header has, in order, each padded to 4 bytes, then the NUL-terminated string
pool. Table offsets follow from the counts; there is nothing to parse. The C
header carries the identity of its equivalent file as `CATALOG_CONTENT_ID_A/B`.

Limits: 65,536 games (u16 path order), 256 systems, 256 media categories,
16 MiB file.

## Latency

- First frame: unchanged. The early launcher still draws from the compiled
  catalogue before storage exists.
- Storage ready (cold boot, asynchronous): one open and one 128-byte read. If
  the identity matches the compiled catalogue, that is all. Otherwise the file
  is read (about 0.5 MB for 6,000 games), bounds-checked in one pass and
  swapped in; the visible list is redrawn only if it showed catalogue rows, and
  the visible game or media row and queued launch follow their paths
  independently. A missing file or changed provider cannot inherit a
  pending launch or replacement confirmation. Parent rows follow their
  names within the same section.
- Return from content: the final-root launcher reads the same header (page
  cache) before restoring the saved page, so saved indexes always refer to the
  right catalogue. The saved UI carries the catalogue tag. The [return
  record](../launcher/README.md#return-from-content) also checks both full
  identity words and stores only the used bytes of the Favorites bitmap.
- Binary: about 8 KB larger (loader and view); budgets raised by 10 KB.
- Indexer: starts 8 s after the supervisor, waits while any content runs,
  runs at `nice 19` and idle I/O class, and pauses between folders if content
  starts. New files show up at the next launcher start (after a game,
  Quit → Reload, or the next boot). B on the main page resets the selection.

## Mac use

```sh
./bird-library-index.py /Volumes/BIRD-DATA            # convert + index the card
./bird-library-index.py --dry-run /Volumes/BIRD-DATA  # show planned moves only
./generate-launcher-catalog.py --from-inventory launcher/library.inventory.tsv  # rebuild the header
```

## Unavailable favorites

Favorites v1 remains a newline-separated list of exact absolute catalog
paths. Previously a save serialized only the visible bitmap, dropping
paths when a folder was absent. The loader now marks unresolved paths in
the existing retained snapshot space. A toggle with unresolved paths
streams the previous file into the same save transaction, appending
well-formed missing paths after the visible entries. A read error cancels
the rename. The normal complete-library save still iterates only indexed
favorites. Both launchers draw the edit before touching storage. The
writer batches visible lines into a page on the stack and checks close
before rename. Failure before rename restores membership and selection.
If directory sync fails after rename, keep the visible edit and report
uncertain durability. The host three-path fixture uses one write instead
of six with identical bytes. Reappearance at the same path restores membership. Never match
by basename when a title is renamed or moved between systems.

On the spare running v6.23-packs1, a second title was marked as a
Favorite, removed from the card and reindexed. Toggling the remaining
title off and on preserved the absent path. Restoring the second title
and reloading let us clear its star with one press. After removing the
temporary copy and reloading, the catalog had one game again. Favorites
and recent files matched their initial SHA-256 digests.
