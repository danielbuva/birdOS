# Card reference: library lists, player identities and playtime

**Source-verified** on integrated main `3fbd0da5`, 2027-01-02 (BA1).
Paths below are relative to the DATA volume unless explicitly prefixed
with STORAGE or `/run`. The current ownership summary is
[DATA_V1](../DATA_V1.md); this reference describes the files themselves
rather than a particular menu implementation. This is a source audit,
not a device, filesystem-recovery or cross-release execution result.

## Address records shared by Favorites, Recent and Collections

An address is a UTF-8 line, matched by full bytes, not the display title,
catalog number, filename stem or current sort order. Ordinary examples
invented for this reference:

| Address | Meaning |
| --- | --- |
| `/storage/roms/gb/Example 1.gb` | Game |
| `/storage/media/LISTEN/Example album/Track 1.ogg` | Music |
| `system:GBA` | System |
| `listen:Example album` | Media category (also `read:`, `watch:`) |
| `app:clock/timer` | Installed app or installed app row (also `app:clock`) |
| `menu-play-ports` | Menu page |

The actual file or row must be resolved by the library/catalog; an
address is not itself proof of availability. The plain launcher accepts
up to 4,095 bytes per address; the line delimiter is LF. CRLF and an
unterminated final ordinary record are also read, and empty lines do not
name an item. Non-ASCII names are bytes of the actual address (not font
substitutions). A reader should keep unavailable names distinct from
invalid records, retain unrecognized entries during deliberate list
edits, and not infer a different game from a similar name.

Source: [menu addresses](../MENU.md#addresses),
[launcher reader and writer](../../launcher/bird-launcher.c),
[collection reader and writer](../../launcher/bird-collections.h).

## Favorites

| Fact | Contract |
| --- | --- |
| Path | First player: `Bird/state/favorites.txt`; other player: `Bird/players/ID/favorites.txt`. |
| Format | One address per line, no header, canonical writer LF. Missing or empty is an empty set. |
| Writer | Menu on an explicit Add to/Favorites selection; [converter](../CONVERTER.md) and [second-card import](../SECOND_CARD.md) may create or augment it. [Library index](../LIBRARY_INDEX.md) can follow a uniquely recognized renamed file. |
| Reader | Full catalog matches; duplicate game entries show once. Non-game places precede games in their added order; games appear in library order. A plain menu supports 128 places, plus catalog games. |
| Compatibility | A missing/uninstalled target need not disappear from the file; preserve unavailable entries during edits. The current whole-list read limit is 8 MiB; that is an implementation bound, not permission to truncate a longer file. A copied list should preserve exact address bytes. |

Example records:

```text
app:clock/timer
/storage/roms/gb/Example 1.gb
/storage/roms/gb/Example 2.gb
```

## Recent

| Fact | Contract |
| --- | --- |
| Path | First player: `Bird/state/recent.txt`; other player: `Bird/players/ID/recent.txt`. |
| Format | Append journal, oldest first and newest last. One address per launch, possibly blank lines between entries. Repeating an address is allowed in the journal; a presentation lists it at most once, latest launch first. |
| Writer | Launcher when opening an item, including compatible alternate launcher; the library relocation operation can follow a verified rename. |
| Reader | Show actual opened games, media and app rows, not navigation or settings. The plain menu's read window is the last 8,192 bytes, considers up to 64 distinct addresses, and displays up to 36 available eligible entries. Missing targets remain eligible to return if still retained in the history. |
| Compatibility | Before the launch journal, this file contained one last-opened address: a single old address remains readable. A normal writer appends newline + address + newline. Idle compaction retains up to 64 newest distinct address lines within 6,000 bytes, preserving order on disk. This is bounded history, not a permanent activity archive. |

`Bird/state/recent-games` is a **shared** display preference, not history:
one or two decimal digits, normally LF-terminated. No file defaults to 9.
0 hides the list and does not turn off logging; 1–36 sets the display
limit; ordinary two-digit values above 36 are clamped. The menu writes
this preference. Source: [Recent](../RECENT_GAMES.md#the-log),
[current launcher](../../launcher/bird-launcher.c).

## Collections

| Fact | Contract |
| --- | --- |
| Path | First player: `Bird/state/collections/NAME.txt`; other player: `Bird/players/ID/collections/NAME.txt`. |
| Format | One address per line, ordered with first-added first; explicit Move changes that order. One file per name; no header. |
| Name | Up to 63 bytes in the menu, no leading dot; ordinary names exclude `" * / : < > ? \ |` and control characters. Preserve filename case and UTF-8 bytes, regardless of how the display font shows them. |
| Writer | Menu Add to, Move, and collection naming screen; converter, second-card import and library relocation as noted above. The collection file does not contain a game or its save. |
| Reader | Up to 32 collection names and 512 resolvable distinct rows per collection are visible; the file may contain more rows, including unavailable addresses. Preserve lines that are beyond the visible limit when editing. |
| Special names | `Finished.txt` (case-insensitive name match) is an ordinary collection with the additional finished-game indicator. `All.txt` can contain `menu-read` or `menu-watch` to select the entire corresponding changing shelf. A collection of songs is a playlist; the list is the owner data, not the transient playback request. |

An empty list contains no addresses. The menu convention is to remove a
collection after its last explicit removal. This does not remove a game.
For an imported ordinary file, preserve the name, ordering and stored
addresses. Source: [Collections](../COLLECTIONS.md#the-files),
[collection paths](../../launcher/bird-collections.h),
[collection screen](../../launcher/bird-collection-screen.h).

## Metadata used to retain list choices

| Path | Format and ownership |
| --- | --- |
| `Bird/state/other-lists.json` | JSON object containing `cards` (map from second-card ID to observed-list SHA-256), `added` (array of pairs of strings `[folded collection name, address]`; empty name means Favorites), optional `art` (last associated card ID or null). Written by the second-card importer. Keep the ledger with the first player's list preferences: it records additions that should not be repeated and is not just an index. Current reader accepts the additional art field and the older object without it. |
| `Bird/library/address-marks.json` | JSON object keyed by address, values `[size_bytes, mtime_ns, sha256_hex]`. The library indexer records whole-file hashes up to 64 MiB and 32 evenly spaced 1 MiB block hashes combined for bigger content; these are matching hints, not substitutes for the content. Preserve when copying lists, but it is generated metadata. A confirmed rename requires exactly one matching file. |
| `Bird/library/moves.tsv` | UTF-8 TSV, header `utc<TAB>from<TAB>to<LF>`. Each subsequent line has UTC time `YYYY-MM-DDTHH:MM:SSZ` followed by source and target names. Appended by the indexer, a history of names it followed or moved. Retain for later inspection/undo. |

Sources: [second-card list owner](../../kernel/rocknix/provision/other_lists.py),
[marker and move writer](../../bird-library-index.py),
[DATA_V1](../DATA_V1.md), [library index](../LIBRARY_INDEX.md).
The separate generated report `Bird/library/other-lists.txt` describes
the last import; it is not the ledger itself.

## Player profiles

First player is local ID `1`. They retain the original file locations
above. Additional players use their own `Bird/players/ID/` directory for
lists and progress. An ID is one to 16 lower-case ASCII letters or digits;
the normal UI chooses numeric IDs and the reserved name `guest`. An ID
is local to a card, not a portable identity.

| Path | Exact ordinary format and meaning | Writer / compatibility |
| --- | --- | --- |
| `Bird/state/player` | One ID with LF. Missing or `1\n` means first player. | Profiles program. Preserve choice separately from profile names. A legacy build predating profile support opens the first player's files, so other players' directories remain on the card. |
| `Bird/players/names` | One UTF-8 tab-separated `ID<TAB>NAME<TAB>KIND<LF>` per player. Kinds: `player`, `kid`, `guest`, `removed`. A removed child can also have fourth field `kid`. | Profiles program; backup/profile import can restore records. No file means PLAYER 1 by default; numeric directories may be displayed by fallback name. The normal keyboard limits names to 16 characters; current reader has a 64-byte UTF-8 name field and up to 64 retained entries. Seven active players plus a guest is the UI limit, not a deletion policy for old records. |
| `Bird/players/ID/key` | 16 lower-case hexadecimal digits followed by LF, identifying this person's separate portable backup. | Backup's people helper; generated if needed. Preserve it together with the directory and never substitute another player's key. |
| `Bird/players/ID/` | Per-person files, not a text manifest. | Profiles, menu, progress owners and backup. Removal of a named profile normally marks it removed; retain its directory and identity for restore. |

Example names file (with actual tab separators):

```text
1	PLAYER 1	player
2	Example Player	kid
3	Example Removed	removed	kid
```

`/run/bird/player` is an ephemeral mounted-owner indicator, not portable
profile data. The persistent selection and active mounted owner are
separate. Do not export a runtime marker as profile selection.
[PLAYERS](../PLAYERS.md#how-it-works) describes ownership of each save
folder, the shared media/app preferences, and why the first player keeps
legacy locations. Sources: [profiles program](../../tools/system/bird-players.c),
[player ID reader](../../tools/system/bird-player.h),
[menu path adapter](../../launcher/bird-person.h),
[backup identity format](../../tools/apps/sync/sync_people.py).

## Playtime journal

`Bird/state/play-log` is shared by the handheld, with attribution per
game start; it is not a separate log per profile. The explicit installed
Playtime feature requests logging. The normal append record is ASCII
fields followed by an optional UTF-8 address:

```text
TYPE BOOT UPTIME EPOCH[ REST]
```

BOOT is eight lower-case hexadecimal digits (boot identifier); UPTIME
is whole seconds since boot, EPOCH is Unix seconds. The historical
builds 25–26 also wrote an uptime fraction for a direct boot-to-game
start, which the reader accepts. The complete-record delimiter is LF;
blank lines between records are normal. Writers and types:

| Type | REST and event | Owner |
| --- | --- | --- |
| `g` | Address; launched item | Supervisor |
| `e` | Decimal exit status; item ended | Supervisor |
| `q` | None; shutdown/restart boundary | Supervisor |
| `u` | Player ID; applies only to the immediately associated next launch, first player normally omitted | Supervisor |
| `s`, `w` | None; sleep, wake | Standby |
| `a` | None; battery percentage changed | Powerstate |

Invented complete single-boot record example:

```text
g 0123abcd 10 1798761610 /storage/roms/gb/Example.gb
e 0123abcd 40 1798761640 0
q 0123abcd 50 1798761650
```

Duration is counted against boot time, so a change to the wall clock
does not change elapsed time. Plausible wall time supplies a local date;
unknown date does not invalidate lifetime game seconds. Asleep time is
excluded; only games and ports count as playtime, other ordinary apps
contribute to screen time. Completed records are interpreted independently
of trailing partial records, which must not count as complete events.
Profile IDs distinguish play duration; total screen time and screen
limits are shared.

Sources: [Playtime journal](../PLAYTIME.md#the-journal),
[supervisor writer](../../kernel/rocknix/stock-root/supervisor.sh),
[standby and powerstate journal helper](../../launcher/bird-playlog.h),
[accounting reader](../../apps/playtime/playtime.c).

## Playtime totals and daily preferences

`STORAGE .config/bird-apps/playtime/playtime-totals` is the compact
history written by the Playtime app when folded boots are moved out of
the journal. It is not disposable cache. Canonical header is
`bird-playtime 1\n`, followed by LF records:

| Record | Field interpretation |
| --- | --- |
| `b BOOT` | Already-counted boot ID; prevents double accounting |
| `d DATE SCREEN PLAY` | Day YYYYMMDD (0 if unknown), seconds screen/play |
| `t SECONDS STARTS LAST PATH` | Lifetime seconds, launch count, last launch Unix second (0 if unknown), address |
| `f FIRST PATH` | First known launch Unix second, address |
| `p DATE SECONDS PATH` | Per-game seconds on a known local date YYYYMMDD |

PATH may include spaces and is the remainder of the line, not a
single whitespace-delimited token. For profiles other than first,
PATH is prefixed with `@ID ` (ASCII ID, trailing space), even in the
per-day record. The writer uses space separators and decimal counts.
An old record without `@ID ` refers to the first person. An ordinary
older totals file need not contain the optional first-known or
per-day records; a reader should not manufacture dates. Unknown version
headers are left alone. Preserve both totals and journal, including
retained historical records; neither alone is necessarily the full
history. `STORAGE .config/bird-apps/playtime/playtime.lock` is the app's
coordination lock, not historic data. Source:
[format and folding](../PLAYTIME.md#counting),
[playtime actual reader/writer](../../apps/playtime/playtime.c).
See the same source for the date/count bounds and 32 MiB current
reader allowance.

Screen time preferences are shared. `Bird/state/play-limit` is a text
key/value file written by the Playtime settings screen: `daily=MINUTES`,
`bedtime=HHMM`, `morning=HHMM`, `sleep=0|1`, and `code=` (private
parental preference). The writer omits `bedtime` when that limit is off. No file means no limits. Preserve this file and
its private field rather than interpreting it as program output.
`Bird/state/play-extra` is a separate one-day time allowance record
`YYYYMMDD SECONDS UNTIL\n`, with UNTIL as Unix seconds; not cumulative
play history. Written by the limit program and interpreted in the
current day's context. These preferences are not portable credentials
and should not be exported in sample data. Sources:
[limit format](../PLAYTIME.md#limits),
[settings screen](../../apps/playtime/screen.c),
[limit program](../../tools/system/bird-playlimit.c).

## Comparison with DATA_V1

- The Favorites/Recent row says absolute application paths. Actual
  records include the symbolic app, system, category and menu addresses
  above. Recent is a bounded journal, not a permanent set.
- The Collections row agrees on the record family; current source adds
  ordering, visible row/name limits and special Finished/All semantics.
- The profiles row agrees on separate paths and first-player fallback.
  The portable backup key and optional removed-child field are additional
  compatibility details documented here (the profiles page describes
  the basic three-column names form).
- DATA_V1 calls out library/index-derived data and preserving moves.tsv.
  The [library index](../LIBRARY_INDEX.md) and
  [collection rename policy](../COLLECTIONS.md#renamed-files) describe
  its relation to persistent list addresses. Do not clone generated
  catalog indexes as if they were the person's list.
- The DATA_V1 table does not spell out the journal/totals record formats
  or daily allowance. The [Playtime contract](../PLAYTIME.md) and
  current source fill those gaps; the totals are persistent app data,
  not derived data that can always be regenerated from the remaining
  journal.

No runtime test was performed by this source-only reference. Future
conformance should use named synthetic ordinary files with actual
program readers and compare visible list/order/ownership and totals
rather than private structures, layouts or instruction counts.
