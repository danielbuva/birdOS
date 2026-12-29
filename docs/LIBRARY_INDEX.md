# Library index: any card, any files

How the menu finds the games, music, videos and books on any card without slowing down the start.

The [large library tests](../tools/large-library/README.md) check the index,
menu and scraper on a computer with 100 to 30,000 generated games.

Why it changed: the launcher's catalog used to be generated from one card on
a Mac and compiled into the launcher, so the menu only ever showed that card's
files. That kept boot fast (no scan, browse before storage mounts), but a
different card showed the wrong library until someone rebuilt the launcher.

Now the library belongs to the card. The compiled catalog stays as the
zero-cost fast path; the card carries its own catalog that the launcher adopts
when it differs.

## Pieces

| Piece | Where | Runs |
|---|---|---|
| Catalog model, display names, binary format | `generate-launcher-catalog.py` (`render_binary`, `build_tables`) | build time and on device |
| Indexer: sort loose files, incremental scan, write catalog | `bird-library-index.py` | on device in the background, or on a Mac against a mounted card |
| Loader: read, bounds-check, swap tables | `launcher/bird-launcher.c` (`catalog_load_runtime_once`, `adopt_card_catalog_after_storage`, `refresh_card_catalog`) | launcher |
| Background start | `kernel/rocknix/stock-root/supervisor.sh` (`start_library_index`) | once per boot |
| After PortMaster | `supervisor.sh` (`run_portmaster`) | before the menu returns, only if the names in `ROMS/Ports` changed |

Files on the card (`BIRD-DATA`, seen as `/storage/bird-data` on device):

- `Bird/state/library.catalog`: the runtime catalog (binary, written atomically).
- `Bird/library/index-state.json` stores per-folder mtimes, matching names and
  the identity of the catalog produced from them.
- `Bird/library/inventory.tsv`: the card's list as text.
- `Bird/library/report.txt`: last summary, files it could not place, conflicts.
- `Bird/library/moves.tsv`: every file the indexer moved or followed (from, to), for undo.
- `Bird/library/same-name/NDS/`: a file for each save name that several different DS games would share, with a line for where each of them lies ([SECOND_CARD](SECOND_CARD.md#saves)).
  The indexer records conflicts before publishing the games even if a folder could not be read.
  A failed comparison keeps the saves separate. Only a complete scan retires older entries.
- `Bird/dev/no-library-index`: create it to stop the background run entirely.

A patch dropped beside a game is made into a game of its own in the same run ([PATCHES](PATCHES.md)).

## Folders keep their own names

No folder is ever renamed, so a card filled by copying ES-DE's `ROMs` over, or
synced with other devices, stays as its owner made it. A folder whose name we
know (`megadrive`, `psx`, `Nintendo - Game Boy`, `Game Boy (GB)`, `Music`,
`Movies`; the full table is in `ROM_ALIASES` and `MEDIA_ALIASES`) is listed
under birdOS's name for it (`arcade` under FinalBurn Neo), its files at
`ROMS/<SYSTEM>/.as/<folder>/...` or `MEDIA/<CATEGORY>/.as/<folder>/...`.
Names that differ only in capitals (`snes`) need none of this, because exFAT
already reads them as `SNES`. Loose files directly in `ROMS/` or `MEDIA/` still
move into the one folder their extension belongs to (`.gba` to `GBA`): they are
in no folder of anybody's. Ambiguous ones (`.zip`, `.bin`, `.iso`, `.chd`,
`.cue`) stay where they are and are listed in `report.txt`. Cards that earlier
builds renamed stay as they are.

A folder whose name says nothing (`atari`, `Favorites`) goes by its files, in
the background. A file whose ending only one system has names that system. With
one system named, all of that system's files in the folder are listed, a `.zip`
beside them too. With several, the folder is listed under each, with the files
only it can be. A folder that one system was given **keeps it for the shared endings** (`.zip`, `.7z`, `.bin`,
`.iso`, `.chd`) as long as a file that system plays is in it (`Bird/state/folder-systems`, which a new build and
`--force` leave alone): another console's game added later, or the telling file removed, moves no game away from its
saves. Without the note the files are read afresh, which gives the same for an unchanged folder. A folder with no such file is listed in `report.txt`. Folders
such as `screenshots`, `saves` or `backup` are never read as games (`NOT_GAMES`).

**Where neither the name nor the files tell** (a folder of `.zip` files called `Favorites`), the player says, in
**Settings > Games > Unknown folders**. The row is there only when there is such a folder. The screen
(`bird-store folders`) offers the consoles that can play a file in it, and **Not games**. The indexer writes the
list (`Bird/library/unknown-folders`), the screen writes the choices (`Bird/state/folder-consoles`), and a choice goes
before anything the files say. A change rebuilds the list before the menu is back. The menu names each new folder
once in a short note (`Bird/state/folders-told`), which follows the Notifications switch.

A card in the second slot is listed as it is. Nothing on it is renamed or
moved ([SECOND_CARD](SECOND_CARD.md)). Just before the list is published, games on it that have no save here get a
copy of the one [another system left there](SECOND_CARD.md#saves-from-another-system). The 4,095-byte path limit includes
the entire address the menu uses. The report names files whose addresses
are too long. The other files still show up in the menu. An empty game
folder on the second card counts as no games. Only a card with actual
matches can show “Same games.” If the result is unchanged, the indexer
checks the status file in `/run` and writes it only if it is missing or
different.

A file can change on either card without changing the folder time. For
names that overlap, the indexer keeps the original spelling on both cards
and checks the file sizes and times again. This includes the first track
named in a cue sheet or playlist. If that track was missing, the indexer
checks for it again, even if it found another file to use in its place.
It reads samples again when a pair changes, an earlier read failed or
an older cache lacks those details. For a file of 4,096 bytes or less,
one read supplies all eight samples. The first scan with an older cache
checks even a pair that failed to read and left no record.
A track path that goes up a folder with `..` is checked again each time.
Shortening the path could hide a missing folder.

Replacing a file while keeping its size and modification time can leave
the old comparison in the cache. Use `--force` to take new samples.
For large files the samples cover only part of the file.

If two folders on the second card have the same game, the first folder
checked supplies the menu entry. The indexer compares their order as
well as their contents before reusing that choice.
For DS and OpenBOR, several folders on the first card can have games
with the same file name. A match with any of them counts when the
indexer reports whether the first card already has the game. It needs
to check every copy only to say that none matches. If one is unreadable
and no other copy matches, the indexer reports the read error and tries
again on the next scan.

**What ES-DE kept comes with its games** when `ES-DE/downloaded_media` and `ES-DE/gamelists` (or the two folders
alone) are copied to the games drive.

- **Box art:** the [scraper](SCRAPER.md) app uses `covers`, and `miximages` where there is no cover, in place and
  without downloading. The indexer notes where they are (`Bird/library/es-media`). A picture of the person's own
  still wins. Like all pictures, they show once the scraper is installed and has run.
- **Favorites:** games marked favorite in a `gamelist.xml` are added to the first player's favorites, each once
  (`Bird/state/es-de-imported.json`). Each favorite uses the copy listed in the menu. Removing a favorite on
  the handheld keeps it off the list, even if a copy in another folder takes its place. A list the card
  could not read is tried again on the next scan. The ES-DE files stay as they are.

- The folder is mounted at that address **read-only**, and under `/storage/roms` and `/storage/media` only: by
  `bird-scope` just before a game starts, a few system calls once a start, and by the indexer after each run
  (folders with listed files only) for whoever reads them before that. Nothing runs before the menu, and birdOS's
  own folders are not touched. Power off unmounts them with the second card's folders.
- A computer's game saves onto its own disk image (Amiga, MSX, X68000 and the others in `writes_beside_itself`,
  [bird-owner.h](../tools/system/bird-owner.h)), so the process that becomes that game gets a view of its own
  (`unshare`, then a remount) in which its folder is writable. Nobody else sees that view, and consoles and media
  stay read-only everywhere.
- Deleting a system's folder (`MD`) by file sharing, SFTP or the terminal takes nothing out of `megadrive`: file
  sharing works beside the mount, where the folder is empty and refuses removal while shown, and a shell meets the
  read-only mount. A game is deleted in the folder it lies in.
- Saves and states go by the system's name (`MD/Sonic.md`), so they stay when a folder is renamed to another
  known name or to birdOS's own. They are not in the synced folder.
- With both `ROMS/MD` and `ROMS/megadrive`, both are listed. A file whose path under them is the same is listed
  once, from birdOS's own folder (else the first folder by name), and `report.txt` names the other: the two would
  share their saves. Deleting the listed one lists the other next time, with the same saves.
  The comparison uses the same spelling as the catalog, so an accent stored
  separately from its letter still counts as the same name.
  The folder cache keeps the names left out of the catalog so the warning
  stays in the report until the conflict is gone.
- RetroArch's settings by folder go by the folder's own name. Box art a person keeps in `ROMS/<folder>/images`
  is found by the box art app. It takes priority over pictures in `ES-DE/downloaded_media`.
- Save import looks in these folders too and files a save under the system's name. Sync and backup were not
  checked with such folders, and RomM downloads into birdOS's own folder, beside the other one.

State: host-tested; on no unit. To check there: start one game from `ROMS/megadrive`, leave it, start it again
after a power off, and see that the card is clean; save to disk from one game in `ROMS/amiga1200`.

A card in the second slot is listed as it is. Nothing on it is renamed or
moved ([SECOND_CARD](SECOND_CARD.md)).

## Incremental updates

Adding or removing a file changes its folder's mtime. The indexer checks each
content folder and re-lists only new or changed folders. It rechecks a folder
modified within 2 s of the scan on the next run to account for filesystem
timestamp granularity. The two top-level folders are listed each time, for loose files and new folders.

A folder time can change without changing the list. For example, someone
may have added a text file beside the games. With standard folders and
no DS folder, the indexer can update the folder time and keep the catalog
when the names and any matches between cards still agree. With two cards,
a folder change still prompts a check for changed Game Boy and Game Boy
Color cartridges. The indexer can do that without rebuilding the catalog.
A file that changed can still help identify a renamed favorite.

When the catalog needs rebuilding, the indexer works out each folder's
relative path once. It reuses the names it already read if it needs to
look for a renamed game or try again with one card. It keeps names for
comparison only for systems and media that have a second source. When
the second card has fewer files for a system, its names tell the indexer
which paths to keep from the first card.

The old cache saved directory reads but still sorted and encoded every title
on each boot. Now the indexer compares the complete folder set, including
deleted folders, with the cache and checks the catalog header and file size.
When the folder data and catalog identity match, it skips building paths,
sorting titles and rendering the binary. A changed generator, a missing or
truncated catalog, a missing inventory, `--force` or `--header-output`
triggers a rebuild. Use `--force` to check every catalog byte and repair
a damaged body even if its header looks intact. The indexer publishes the
catalog and inventory before updating the cache. If the card fills up during
a write or rename, the indexer removes its unfinished copy and leaves the
previous file in place. The next run finishes any updates still needed.

## Catalog file (v1)

Little-endian. 128-byte header: magic `BIRDCAT\0`, version, header size, file
size, counts (systems, games, media categories, media entries, string pool
bytes), Listen/Read/Watch category ranges, and a 16-byte identity (SHA-256 of
the file with the identity zeroed). Then the same fixed-width tables the C
header has, in order, each padded to 4 bytes, then the NUL-terminated string
pool. Table offsets follow from the counts; there is nothing to parse. The C
header carries the identity of its equivalent file as `CATALOG_CONTENT_ID_A/B`.

For letter jumps, byte 80 is 1 when the indexer has checked that the first
bytes of the titles are in order within every list, with no lowercase
initials. It skips the check if every list has fewer than 32 rows. The
launcher checks short runs directly and uses a binary search on longer
ones. Older launchers ignore this byte. An older file or a list in a custom
order still works by checking each row in turn.

Limits: 65,536 games (u16 path order), 256 systems, 256 media categories,
16 MiB file.

## Latency

- First frame: unchanged. The early launcher still draws from the compiled
  catalog before storage exists.
- Storage ready (cold boot, asynchronous): one open and one 128-byte read. If
  the identity matches the compiled catalog, that is all. Otherwise the file
  is read (about 0.5 MB for 6,000 games), bounds-checked in one pass and
  swapped in; the visible list is redrawn only if it showed catalog rows, and
  the visible game or media row and queued launch follow their paths
  independently. A missing file or changed provider cannot inherit a
  pending launch or replacement confirmation. Parent rows follow their
  names within the same section.
- Return from content: the final-root launcher loads the catalog the same way
  (from the page cache) before it restores the saved page and draws it, so
  saved indexes always refer to the right catalog. It reads the header alone
  only when the identity matches the compiled catalog. Otherwise, as on a card
  with its own games, the whole list is read and checked on every return. The saved UI carries the catalog tag. The [return
  record](../launcher/README.md#return-from-content) also checks both full
  identity words and stores only the used bytes of the Favorites bitmap.
- Binary: about 8 KB larger (loader and view); budgets raised by 10 KB.
- Indexer: starts 8 s after the supervisor, waits while any content runs,
  runs at `nice 19` and idle I/O class, and pauses between folders if content
  starts. An open menu takes the new list 0.5 s after the last press
  ([below](#a-new-list-behind-an-open-menu)). Until build 13 new files showed up
  only at the next launcher start. On 2026-12-23 that hid a port on A through a
  restart and a power-off, because each time the menu had read the old list
  before the run, or the handheld went off first. After PortMaster the menu
  waits for one run when Ports changed (0.54 s on C, n=3, dry run). B on the main page resets the selection.

## A new list behind an open menu

Host tested, not yet run on a handheld. The launcher watches `Bird/state`
(inotify, one descriptor in the existing wait, no timer while nothing changes)
from the moment the card is ready. When `library.catalog` is replaced it waits
for 0.5 s without a button press, then reads the file into a second buffer. The
list on the screen stays in use until the new one passed every check, so a torn
or damaged file changes nothing.

The selected game, song or book stays selected by its path, even when rows
come in above it. This includes Favorites, Recent, collections and Search.
Search runs the same query again and looks for the game in each of the three
groups of results. A queued launch and the list under Recent or Search follow
the same way. If Recent was opened over Search, B returns to the search
result and a second B returns to the list under Search. If the selected
file is gone, the highlight stays at that row number or the last row. In
Search it goes back to the keyboard if the row is gone. The old buffer's
memory is given back. Pages without library rows are not redrawn.

A game's page stays open if the same game is still selected. Otherwise it
closes so A can't start a different game from that page. The emulator and
power choices close only after the new list passes its checks.
In Kids, B from Search leads Home even if the system behind it disappeared.
An open favorite system closes if it loses its star.

The cost is two system calls when the card becomes ready, a short wake when
another file in that folder is renamed (saving a favorite) and 2.5 KB of launcher.
The watch starts before the early menu loses the path at `switch_root`; if it
can't start, the next menu shows the new list, as before.

PortMaster ends by restarting the menu service when it added or removed ports.
That stopped the supervisor in the middle of its cleanup, so the run after
PortMaster would have been skipped. `start_portmaster.sh` leaves that one call out.

## Mac use

```sh
./bird-library-index.py /Volumes/BIRD-DATA            # sort loose files + index the card
./bird-library-index.py --dry-run /Volumes/BIRD-DATA  # show planned moves only
mkdir -p /tmp/none && ./generate-launcher-catalog.py --allow-empty --media-root /tmp/none \
  --output launcher/catalog.generated.h /tmp/none       # the committed header: empty
```

## Unavailable favorites

If several [files were renamed](COLLECTIONS.md#renamed-files), the indexer
looks for all of them in one pass over the games and one over the media.
It reads a file only if its size matches a missing file it is still
looking for. Two matches leave the old address in the list. So does
a match hidden by a file of the same name in another folder. If a file
cannot be checked, it might be another match. The indexer leaves the
lists alone and tries again on the next scan.

The menu reads the lists again when the catalog changes. The indexer
updates every player's lists before replacing the catalog. A run the menu
waits for (after an app, with a time limit) replaces the catalog first. If the menu
changes a list in the meantime, the indexer reads it again and retries.
After three conflicts or a read or write error on a list, it publishes the
catalog all the same, so new games never wait for a list, and notes
`lists_pending` in its state. The next scan tries the lists again even if
no folder changed.

Favorites v1 remains a newline-separated list of exact absolute catalog
paths, and since 2026-12-23 also of the [other addresses](MENU.md#addresses). Previously a save serialized only the visible bitmap, dropping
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

## Tester-card regression (host, board task 46)

The indexer ignores Windows `System Volume Information` and `$RECYCLE.BIN`
throughout the scan, as well as dot-prefixed macOS metadata and artwork. It
leaves unknown system folders and ambiguous loose archives untouched and reports
both, even when the rest of the catalog is unchanged. If case-distinct system
folders coexist on a case-sensitive source, the noncanonical folder is reported
rather than silently dropped or merged. Same-folder distinct filenames remain
separate entries. Disc images and their playlist remain separate selectable
paths; no content is removed or automatically regrouped. The cache schema is
bumped so existing cards cannot reuse old metadata-folder entries.

**Host verified**, Linux x86-64, Python 3.12.16, based on `ec612a1`: three
fresh index runs with 10,000 empty GBA files in ten directories took
429–483 ms (23,576–23,624 KiB peak process RSS); three unchanged runs took
3–5 ms (15,696–15,704 KiB), listed zero folders and reused eleven. The
590,182-byte catalog was identical on every run. This is a synthetic Linux
filesystem tree with warm OS caches, not FAT/exFAT or handheld timing.
The regression also covers non-ASCII/long names, ZIPs, multi-disc entries,
empty folders, layout conversion order and preserving unplaced files.
**Needs Mac/guest:** actual FAT/exFAT mount semantics, menu display/navigation
with the resulting catalog, device memory and scan measurements.

**Host C reader replay, Clang 19.1.7:** a disposable wrapper around the
existing `launcher-runtime-host.c` reader adopted a 590,522-byte catalog
with 10,006 entries (the 10,000-file set plus the six Unicode, ZIP and
multi-disc paths). All 10,006 path-to-index lookups matched; the excluded
metadata and unplaced archive were absent. No launcher source changed.

**Host filesystem image readback:** mtools 4.0.48 on a disposable FAT32 image
preserved every fixture filename and byte, `fsck.fat -n` passed, and the extracted
host tree indexed seven games. On exFAT a 128 MiB FATtools image passed
`fsck.exfat -n`; it listed the long, Unicode and metadata names, but FATtools
1.1.23 could not open the 244-character filename it listed. Short Unicode
names opened correctly. This is a FATtools readback problem, not a measured
Linux exFAT mount/indexer result. Both images were disposable.

### Mounted guest replay (task 46, host-validated harness)

The host cases above can also run on a real, disposable FAT/exFAT mount.
The runner reuses the SD image, initramfs, boot, and fsck helpers from
`tools/cloud/check-rescue-guest.py`, stages the existing indexer tests and
an AArch64 Python interpreter, and creates the fixtures **inside** each
Linux guest mount. It uses an exclusive create to verify that a
case-distinct filename cannot overwrite the existing bytes on a
case-insensitive filesystem. The earlier case-sensitive test remains in
the default host suite.

```sh
python3 tools/cloud/check-library-guest.py IMAGE PYTHON_ROOT BUSYBOX [MODULE.ko ...]
```

Use the pinned 7.0.11 guest kernel with SDHCI, VFAT with UTF-8 support,
exFAT and initramfs (or supply the matching modules). PYTHON_ROOT is an
unpacked AArch64 Python sysroot (e.g. Debian python3.13-minimal,
libpython3.13-minimal and libpython3.13-stdlib, their shared-library
dependencies and the ARM64 loader). The host needs mtools, dosfstools,
exfatprogs, cpio, a C compiler and QEMU. The host tool creates only a
temporary, regular sparse image; never supply a real card.

The guest records the mount-specific scan elapsed time, Linux process
`VmHWM` in KiB in a fresh process for each invocation, and verifies the
second scan reuses every folder. It exports the actual metadata and
10,000-file catalog bytes to a temporary FAT results directory for
the production C loader replay; the host C check compares every
path-to-index lookup against the fixture's independent expected path
set, checks the entry count, and confirms both filesystem checks are
clean. The guest wall clock is set solely to give FAT a valid date,
not to measure performance. This exercises the real mount and decoder,
not the RG34XX-SP menu timing or physical SD behavior.

**Host verified, Python 3.12.16, Clang 19.1.7:** the default indexer
suite ran 20 tests (one expected skip for case-insensitive-only
behavior on a case-sensitive host); two selected export cases passed
on a temporary ordinary Linux filesystem, and the C reader adopted
all 7 and 10,000 exact paths respectively. Example measured fresh
scan 776.587 ms / 23,776 KiB peak process RSS; unchanged scan
9.808 ms / 15,788 KiB (scan elapsed excludes Python imports).
**Guest still required:** run the command above on a pinned kernel
and record output; the host replay does not establish mounted
semantics. **Needs Mac:** real handheld navigation and timings.

### Verified mounted-filesystem guest (task 46, 2026-12-22)

The pinned Linux 7.0.11 AArch64 guest kernel used for task 47, including
birdOS's exFAT directory plug patch, mounted VFAT and exFAT through the
emulated SD controller in QEMU 10.0.13 TCG. Clang 19.1.7 kernel and
Debian arm64 Python 3.13.5, with static BusyBox 1.37.0. See
`tools/cloud/README.md` for the guest config and Image identities.

Nine selected indexer tests passed on **each** mount with no skips,
including occupied case-insensitive names, metadata entries, Unicode,
long entries, missing/unknown folders, conversion, ZIP/multidisc,
10,000 games and unchanged reuse. Independent filesystem checks passed
after unmount; actual native launcher catalog C reader on the host
accepted the exact exported guest catalogs (7 and 10,000 entries for
each filesystem) and matched every path.

| Mounted guest filesystem | Fresh 10,000 (ms) | Fresh peak RSS (KiB) | Unchanged (ms) | Unchanged peak RSS (KiB) |
| --- | ---: | ---: | ---: | ---: |
| VFAT | 11,749.920 | 31,500 | 275.883 | 24,596 |
| exFAT | 7,866.987 | 31,524 | 213.746 | 24,592 |

The guest stopwatch and peak RSS belong to the indexer processes under
TCG; the actual handheld card speed, RAM footprint and menu latency
still need matched hardware measurement. The launcher parse is a host
read of the guest-produced catalog, not a physical game launch.
