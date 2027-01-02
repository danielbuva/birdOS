# Can a save be lost, or an older one come back?

A model of one game's progress from a session to the card and back, checked over every order of
events with [Blood](https://github.com/anomalyco/blood)'s `pkg/verify`, and a power-cut test of the
file replacement under it. **A side check: no birdOS build or test depends on it, and nothing in
Blood ships.** It checks the design and the Linux driver, not a handheld.

## Result, 2026-12-24 (host)

**The order of saving holds; three things did not.**

1. **A full card rolled a game back (fixed).** A state whose background write failed stayed in RAM,
   but the next start read the older file, silently. PPSSPP did read the RAM copy, and then kept
   reading it after a later session had saved. A start now reads it until a later state of the same
   game reaches the card. Reproduced on the real code by [check-claims.c](../system/check-claims.c)
   and [check-claims-psp.cpp](../system/check-claims-psp.cpp).
2. **Power lost while a file is replaced on exFAT can remove its name (fixed on main, in no build yet).**
   See below. A rename to a new name can still lose it: fixed where the background writer keeps a
   state in a slot, open elsewhere.
3. **A second card can take over a deleted game's saves (saves now kept).** Play a game from the first card,
   delete its file, then start another game of the same file name from the second card: it gets the
   first one's saves and writes over them. Run against the real `bird-scope`. It is the same steps
   as moving a game to the other card, which has to keep the saves, and nothing was written down
   about the first game. It still goes on with them, and `bird-scope` now copies them to
   `<name>@was` first, without the start waiting
   ([test-second-card-saves.py](../../kernel/rocknix/tests/test-second-card-saves.py)).

With the fix, every reachable state of one game with up to 4 steps of progress and 2 states waiting
in RAM holds, also with a card too full for states or for everything, a crash and a battery that
dies: nobody goes on from less than the newest state that fits the battery save, no older battery
save is put over a newer one, power off drops nothing, and a battery that dies takes no in-game
save that had been written when its game was left.

Controls: each of these, taken out, is found: the RAM copy at a start, the battery save before the
state, the check of the pair, oldest-first writing, and the refusal to switch off.

## Compared with the real code

[replay.py](replay.py) runs the real save code (`bird-pair.h`, `bird-close.h`, `bird-handover.h`, `bird-resume.h`,
`bird-save-queue.h`) through random orders of starts, saves, closings, writers, kills and a full card
([record.c](record.c)). Each start is, at random, RetroArch or the [small player](../../apps/player/README.md) with its own `play-saves.h`,
also going over to RetroArch in the middle of a game. The model has to allow every step and end with the same files. It does for 1,200 runs with
131,000 steps. With any one of nine rules left out it refuses some: a state's copy in RAM while
an older one waits is the rarest, in about 1 of 100 runs, so use 400 runs or more.

The first tries showed what the model lacked, now in it: periodic saves, a game with no battery file yet, a game killed
halfway through a save, and that a state which does not fit leaves its name free. Three gaps it left, all unlikely, are fixed, each shown failing without its fix by
[check-commit.c](../system/check-commit.c): a kill right after "save before leaving" reached the card let an
older state in RAM win; a wait of over 15 s for an earlier state dropped the closing one; and "keep" with no
state on the card yet left the new one only in RAM. The model holds with the first two fixes, killed at any step, and finds
both faults without them. The third is checked by check-commit.c alone.

**A refused copy in RAM blocked every later state (fixed).** The card does not take a state, the game then saves by itself and is killed,
and the next start can't use the copy in RAM, which is older than that save. Nothing was on the card to move to a slot, and that counted as
"must not be written over": from then until power off the game saved no state when it was left, only its own save. The recorder had this wrong
too, so the runs hid it until the small player ran without that line. The copy now goes to a slot, and the next state is saved
(`bird_state_refused()`). It is in RetroArch and in the small player.

**Each further start copied it to one more slot (fixed).** The search began above the newest slot, and exFAT
rounds a file's date down to 10 ms, so a copy from RAM never looked like the one on the card. That cost space, not a save. The test's card
rounds dates now too. The model does not count slots.

The small player's own faults, found by reading it beside RetroArch's code, each with a test in `test-app-player.py`: ten seconds after an older
slot was loaded it wrote that slot's battery save over the newer one; a restart in the game lifted the protection of a state that could not be moved;
ALL SETTINGS lost the moment while a state was protected that way. A request to end while it waits to become RetroArch was lost; that one has no test.

## An older slot is loaded

**A save put back by a person was undone** (fixed 2026-12-24, in RetroArch and the small player). Save in a game, leave within ten seconds, then
bring back the save from before that session, from a backup, another handheld or a computer. The state left at the exit named that very file as the one
it was replacing, so the start took it for a write that had stopped halfway, went on with the newer save and wrote it over the older one. A state
now names the file on the card only if its own battery save could not be written. A resume point left by an older build still does it once.

[sync.blood](sync.blood): one save here and on a server or a second card, another handheld that saves there too, a game that may start at any
moment, and a sync that may end at any step. No save vanishes unless somebody played on from it. **One order did lose one** (fixed 2026-12-24): a sync
looks whether a game is open and then puts the save in place, and a game that started in between read the old one. Its next save took the place of the
one brought in, here and then on the server. It needs a start within the moment of a replacement, such as when a sync runs after leaving
the store. A start now waits for that lock. Found by reading, then in the model, not seen happen.

**A server or card put back to an older copy** did replace newer progress unasked, though the old bytes were kept (found by reading, 2026-12-25, repaired the
same day). The model has it now, with a new rule for all runs: the save here gives way unasked only to one that was played on from it. For a backup card this holds in every
order, also when another handheld plays on from the old copy (223,848 states). For a server it holds for every save that was here before
(105,074 states). An old one that never was here still comes in, and the test shows how.

[slots.blood](slots.blood): the game goes back, but the battery file on the card is the last save made in the game and stays until the game saves
again. It holds in every order of saving, loading, undoing, leaving, a kill and a full card, for games whose states hold the battery save and for those
that don't. Each rule left out is found, the small player's fault among them (`writes_first`). `replay.py` also runs both players through random
slots: 1,000 runs with 136,000 steps agree (2026-12-28). Left out: a slot loaded while another state waits in RAM, and starting at the title screen.

`Period` represents a completed writer cycle. A menu can suspend a core indefinitely, so completion cannot depend on more frames.
[test-autosave.py](../../kernel/rocknix/tests/test-autosave.py) drives the actual RetroArch writer through the frame threshold,
eight checks without progress, short pauses, slow sectors, a refused write and loss of power without an exit flush.
[check-commit.c](../system/check-commit.c) covers separate load, pause and ordinary places, repeated pauses across sessions, insufficient space for two files
and failure between rename and directory sync. A later retry must find the earlier copy with its original date.
[check-pairs.py](../system/check-pairs.py) checks the date and contents with the actual raw and compressed writers.
The two pause places can rotate independently of the six places used by a load.
The slot model treats the battery change as one step. Only these implementation tests distinguish the sector and sync boundaries.

If the card refuses a save before a slot load, the game stays where it is.
The writer starts again with the current bytes in its buffer. It must try
them again even if the game makes no further change. The same applies to
the save that Undo load tried to put back. A part still held from an older
slot must stay off the card. The model checks the first interval with room
again and catches a writer that forgets the refusal (`retry_load`).

Copies and Undo load (2026-12-28). The first save that a load stands over in a game has a copy before anything is written over it, and the copy
stays until the game ends. Later ones share one other place, so only the latest of those stays. Undo load writes the save from before the load,
also from the card after a restart, unless that one had never been written itself. Each real run now also notes what the battery file held before
a step when no file has it any more, and the model refuses the run if that is the save it says has a copy.

## A card that doesn't answer for a moment

The models take every lookup as true. Read beside the code (2026-12-26), nine places took a failed one for "there is nothing": a battery file
that couldn't be looked up at the start was a first run, and the end of the game wrote an empty one over it. Likewise for the resume point, for the state
a start had refused and the next exit replaces, and for the note of who plays. A folder read half showed free slots that weren't, and an older
slot chosen for loading sent the next new state over the one after it. An older state that waits in RAM came back if it couldn't be marked as overtaken, or if
the game was killed right after a state saved at an interval. Such a state now waits in RAM too, as a closing one does, until the older one is marked:
`check-commit.c` kills a session at every step of its saves and goes on from the last one. The model has the same rule (`mid_copy`): without it a killed session goes back to the older state, with it none does. A battery file set aside for one that then had no room left no save under its name.
All are repaired, for a build after 22, with `bird_absent` as the one question and `test-state-slots.py` and `test-app-player.py` for a card that says EIO. Still open: a
power cut between setting aside a battery file that can't be read and its successor leaves only that file, as `.bird-1`. One that can be read is copied.

## A full card with room held back

A full card keeps [64 MB for saves](../../docs/DATA_V1.md#room-for-saves). The random runs above have it too: when a save takes that room, everything from there on
has to be as on a card that was free all along, for battery saves, states on their way out and in the background, slots, kills and both players. 800 runs agree
(2026-12-27, on a PC). When the save doesn't try again after taking the room, 152 of 200 runs with slots and 15 of 200 without disagree, and a packed state
that doesn't look for room before it begins is found at once.

[room.blood](room.blood): two saves at once, somebody who fills the card, and the look behind the menu, in every order (1,047 states). As long as nobody else fills the card
after the room was given, neither save is refused. It needs four rules, each found when left out: try again, take a missing file for room that another save has
just made, wait until its blocks are free, and hold the room again only with plenty free. Assumed: 10 ms are enough for that wait. Linux frees the blocks in the same call that
removes the name, and [exfat-deleted-name.patch](../system/exfat-deleted-name.patch) puts them on the card for whoever needs them, however long the card takes.

## Two games of one name on two cards

[names.blood](names.blood) follows [bird-owner.h](../system/bird-owner.h) with a card that comes and goes, a game that leaves the first card and
returns, and a power cut at every step (27,639 states, eight planted faults found). No game writes over the other's only save. **One order did**
(fixed 2026-12-24, before any build with a second card was on a handheld): the name was given to the new game before the note that the old saves are to be
copied. A cut between the two left saves that nobody copied. `test-second-card-saves.py` stops the real code at every change and shows it with
the old one. It also shows two faults without a model: a card that failed between the list of a disc and its first track gave the game another
mark, and with it another place, and a game on the first card that couldn't be read counted as gone.
The model takes it that the copy is done before the new game's first save is on the card. Since 2026-12-26 that is so for the battery save: it is copied
before the game runs, and without the copy it doesn't. A long copy of the states cut short, or a full card, can still miss one, but what the new game
wrote is no longer taken for it (the note's time tells). Not in the model, and tested instead: several emulators, a returning game that starts from the
kept copy or from the place of the game its file replaced, and two DS games of one name on one card. They only add copies.
A save that can't be read any more is in the model. The person may start without it. Then the name goes to nobody and each game gets a place of its
own, or, where the name is this game's already and the save is another emulator's, that one file is renamed to `.bird-1`. Without either rule the game
would write over it.
**The new order lost one** (found with the model and repaired the same day): the start that takes the name was cut after the copy, the older game came back
and was played, and the next start kept the older copy and gave the name away. Whoever takes the name now copies what lies there, and sets the older copy aside.
Only a start with a copy of its own to make waits for the one before it. Were that wait in the background, the game would run before
its copy begins and could write over the old state (planted, found, with the copy beside the game). A sync puts nothing in place during a copy. After a copy that a
power cut ended it does, and the copy finished later holds the synced save: the one it replaced is among the sync's own older saves.

## Power off with a save the card refused

Since 1be0e771 a power off copies it to `Bird/unsaved` on the card, or says that it can't and goes on when asked again. The model
holds with that: no order of kills, a full card and a battery that dies switches off without a save unless the person was told.
It did not hold with that first version (acc80a67 fixed it), which named the copy after the game's ID alone. That number comes back after a start, so a
copy from an earlier evening was taken for the new one, and the save was gone without a word. The name has the start in it now.

## Several players

[players.py](players.py), in Python and without Blood, asks whether a save can reach the wrong [player](../../docs/PLAYERS.md).
It can't, and each of the three rules it needs is found when left out. `test-players.py` runs it.

## Two players

[players.blood](players.blood) puts two people under the same game, with the folders changing a step at a time
([PLAYERS](../../docs/PLAYERS.md)). Every state here takes part: states on their way, refused by a full card, cut short by a kill,
a writer killed halfway, a screen or a supervisor that dies inside any step of the change, a mount that fails, a cut. No game starts in
or goes on from another person's save, and no save is written into another's folder. The change has to wait for everything in RAM: with
only the states still on their way waited for, a killed game's copy reaches the next person. Leaving out any of the other rules is
found too. The six folders are one step that is half done or done. Ports, lists and DraStic's links are not in it.

**A state still in RAM while nobody's folders are in place.** The supervisor starts again and can't put them back, so the usual paths show the
first person's. A writer then put another person's state there; this model missed it at first, as it had no "enter" that fails. It fails on the
code before 8af34d3c and holds since, with a writer that looks at `/run/bird/player` and an "enter" that takes the queue's lock and,
since 2ee2d1d6, the writer's own, which outlives a killed queue: either
one alone is not enough. `finish_saves` also skips the writer, a second guard that the model does not need.
Since d88849f6 "enter" gives up after 100 s on a stuck writer and leaves the folders to it, so "-" can also mean that
someone's are still in place. That holds too. Had it uncovered them, the writer could wake up and write into the other person's.

**A refused state that is tried again.** The Players screen puts a refused state back into the queue, but only the newest copy of a path.
The first version (eaf3b5be) took every one, and one can be older than what is on the card: a state is refused, the next closing saves
before leaving, and its game is killed after that state is on the card and before the older one is marked. The older one then replaced it, and once
RAM was gone too, a start put its older battery save over the newer one. The real code did the first part in 1 of 2,500 random runs, and in none of
4,000 since fafc4b65. `superseded` copies holding nobody up is safe.

[players.py](players.py) is the smaller check without Blood that the host tests run.

## A game changes its emulator

[carry.blood](carry.blood) follows `bird-carry` (349f17e2; a0ec3ccdb lacked rules 1 to 5): two or three emulators, a save each on the card, in
the resume point and in RAM, a full card, a power cut at every step. No save is lost, as long as the one that loses is kept
first. **But a game must also never start with another save than the last one unless the person was asked.** That needs these rules
(365,000 states with three saves, 35 million with three emulators). Each one left out is found:

1. Without a note, RAM is looked at for every emulator, and nothing is noted while a state waits there.
2. Without a note, two saves that differ are a question. "No note" also means "always the usual one", or a cut just before the note.
3. If the noted emulator has no save, look at the others as if there were no note.
4. While the card refuses the state of the emulator that starts, back to the menu. If the game runs, the note stays wrong, and the
   next switch asks nothing.
5. **No game starts with another emulator if the note can't be written**, for the same reason.
6. The note is written last. A resume point that is newer than its save counts.

Found with it: an older build that knows no note leaves the same hole. Accepted, the person went back.

**A sync that brings another emulator's save** has to leave a note, or the usual one starts on its older save and nobody says so. Two more rules
(839,526 states, two emulators), both on main since 92d61266:

7. That note names nobody, so that whichever emulator is chosen asks. With the name of the save's emulator, choosing that one starts it
   unasked, although the usual one's save may be the newer.
8. A note whose emulator has no save here counts as none.

Not in it: Sega CD's three files, clocks, a sync with three emulators, which formats fit each other.

## Power cuts

[exfat-cut](exfat-cut) renames with the real exFAT driver in User-mode Linux, records every write to
the card, and tries each set of the writes since the last flush. Run with Ubuntu's 6.8 driver and
again with the 7.0.11 one birdOS builds, with the same result.

- **Replacing a save** could leave no file of the name when other files sat before it in its folder:
  4 of 16 cuts, 1 of 5 with the card writing in order. Fixed by
  [exfat-replace.patch](../system/exfat-replace.patch), checked by the
  [exFAT replace check](../cloud/README.md#exfat-replace-check). A flush alone, first proposed here,
  left two files of one name.
- **Renaming to a new name** still can, and the patch does not change it: a state kept in a slot and
  a file set aside. A long name with 2 files before it was lost in 8 of 16 cuts made shorter
  (`.state.auto` to `.state3`) and 4 of 16 made longer (`.srm` to `.srm.bird-1`), each also in 1 of
  5 with writes in order. Short names, and the other folder layouts tried, held.

  The background writer now copies a state to its slot instead. Still renaming, because something
  waits for them: a state that did not fit at a start, the save before leaving when there is no
  writer, and the save that two emulators' files disagree about (`bird_set_aside`). The other way, in `bird-adopt.h`, copies since 2026-12-26.
- **A file or folder that gets its second piece** could lose what it already held. Fixed by
  [exfat-chain-first.patch](../system/exfat-chain-first.patch), checked by the [exFAT append check](../cloud/README.md#exfat-append-check).

## Files deleted while open, on `/storage`

[list.blood](list.blood): ext4's list of them, in a file and in the superblock, with [ext4-closed-list.patch](../system/ext4-closed-list.patch) and without in any order, cuts, a freeze,
errors and repairs. No space is lost and no error appears that nothing brought in (3,057 states). Never reading the list, never writing the mark
and taking it away early are each found. The same holds when the mark comes later, with [ext4-late-super.patch](../system/ext4-late-super.patch) (3,682 states): it is on the card
before the first commit, also after a card that refused it. Without the wait of whoever changes something first, the model finds a commit that the next start would throw away.
The real code: [STORAGE.md](../../docs/STORAGE.md#storage-without-orphan_file).

## Run it

Blood 0.0.30 (tag `v0.0.30`), in a container or throwaway directory:

```sh
blood pkg lock
blood test --show-output --timeout=500
python3 replay.py --runs 1000     # also needs cc and zlib. With 300, one left-out rule goes unnoticed
python3 ../model-marks.py         # has the code it describes changed?
```

A test that expects a violation prints the order of events that leads to it.

The cut test needs a User-mode Linux with `EXFAT_FS`, `BLK_DEV_UBD` and `HOSTFS`, `exfatprogs` and
`strace`. In `exfat-cut`: `cc -static -O1 init.c -o root/init`, with `root/dev`, `root/proc` and
`root/mnt` empty, then `LINUX=/path/to/linux python3 cut.py` for replacements, or with
`RENAME='name:new name:files before'` for one rename to a new name. It keeps every card in memory,
so a step with many writes needs more than 16 GB.

## Assumed or left out

- The copy in `Bird/unsaved` is one step that happens or fails, and nothing reads it back. Power lost before it is whole loses
  what only RAM had, as it did before. The recorder does not run a power off's shell code: its tests do.
- A game that hangs through two requests: the second goes on without that game's own save. Others are copied or named (29e062a3).
- A kill right after a periodic save, before an older refused state is marked, is not in it: that copy is still read first.
- arqGBA's copies of mGBA's saved positions (`bring_positions()`), read by hand: they go to names that are free, or that still hold what was copied
  before, by size and date. mGBA's own files are only read.
- One game, one automatic state, one battery file. In model.blood slots are only remembered, slots.blood loads one, without anything left in RAM.
- A file write is one step that happens or fails. Partial files are the cut test's subject.
- Two DS games of one file name on the first card share a save.
- A card that says a battery save is written when it is not, and then loses power: the state after it now goes to a slot, not on. Until
  2026-12-24 it was taken as newer, but it can't be told from a save that a person put back.
- sync.blood takes a replacement as one step. Its cuts at every write are in `test-sync-engine.py`. [sync-cuts.py](sync-cuts.py) goes
  further: several cuts in a row, also while an earlier one is being repaired, play in between, older saves taken back, and a card that
  forgets what was not flushed. 18,000 random runs with GBA, GB, Sega CD, DS and PSP saves lose nothing (2026-12-26, on a PC). Without
  the flush of a file, the copy of the old save or the look for newer play, it finds a loss. Not in it: Dreamcast, a card that writes out of order.

## Games that write their own saves

Read from the pinned sources, not tested.

- **PPSSPP's in-game saves were written in place**: each file was opened with truncate and written without `fsync`,
  `PARAM.SFO` before the data. Fixed in source with 2.0.2: all files of a save are written and synced beside the old
  ones, then take their places, `PARAM.SFO` last. A synced note keeps the whole save while they move, and what was cut is
  written again from it, so files of two saves don't stay together. Up to build 22 the note had only the names: a refused
  rename threw it away, and a power cut inside the last move left the new data beside the old `PARAM.SFO` for good.
  `check-psp-files.cpp` kills, cuts or refuses at every step of the save and of the repair, and tears the note. The
  exFAT order is imitated there, not tried on a card.
- **Arcade cores, DOSBox, ScummVM, ports** write files without `fsync`, and nothing synced when a game was left.
  Linux wrote them back after about 30 s. Fixed in source: [behind the menu](../../docs/RETURN_PATH.md#saving-behind-the-menu),
  a second after the game. While a game runs its last 30 s are still exposed.

**Which ones empty a file and write it again** (2026-12-25, read in the pinned sources with our patches). A power cut in between leaves the
file empty or [on blocks marked free](../cloud/README.md#exfat-replace-check), and no driver can cure that:

| Emulator | What | How and when |
| --- | --- | --- |
| RetroArch's `.srm` and states, PPSSPP, DraStic | every save | beside, `fsync`, rename: safe |
| PlayStation, second memory card; Dreamcast VMU; Saturn's internal memory | the changed pieces, in place | while playing, no `fsync`. The file is never empty, one save in it can be half new |
| Sega CD (Genesis Plus GX) `scd_*.brm`, the backup cartridge | emptied, 8 to 512 KB | once, when the game is left, and only if it changed |
| Neo Geo CD, Neo Geo Pocket, Famicom Disk System | emptied | once, when the game is left |
| Arcade: FinalBurn Neo, MAME 2003-Plus | scores and settings, emptied | when the game is left |
| Cave Story, Doom, Quake | the save slot, emptied | when the player saves |
| DOSBox Pure, ScummVM, EasyRPG | every save | beside, `fsync`, rename, in a thread: [below](#dos-scummvm-and-rpg-maker) |
| OpenBOR | a level and its script | beside, `fsync`, rename. Both or neither: a start puts the old pair back when the game ended between the two |
| Ports | not looked at one by one | |

After a game the writer behind the menu syncs all of it about a second later, and an ordinary power off waits for that. What stays open is that second, and for
the last group and the ones in place the up to 30 s before Linux writes by itself. The states of these systems are safe either way.
A cure in one place exists for the ones that open files through RetroArch: Genesis Plus GX, both Neo Geo cores, FinalBurn Neo, Cave Story,
Doom and Quake (not MAME and the Famicom disks) hand their opens to its file interface, which could write beside and rename at close. Proposed, not built.

### DOS, ScummVM and RPG Maker

Up to build 22 DOSBox Pure wrote over a game's one ZIP of saves in place, with the table of contents last. On a full card, or killed in
the middle, the file had no table, the next start saw no saves and wrote over what was left (seen with the real core, 2026-12-26).
ScummVM and EasyRPG emptied the slot and wrote it again. Repaired in source, tried on a PC with the real save code of all three, on no handheld:

- [bird-beside.h](../system/bird-beside.h), for ScummVM and EasyRPG: the save is written to a new file as fast as before, a thread syncs it and
  renames it. Lists and reads wait for that, and so does the end of the game. A second save of the same slot waits for the first.
- [dos-save.h](../system/dos-save.h), for DOS: the same up to 8 MB. A larger ZIP, or one on a card with no room for a second, gets the changed files
  and a new table behind its old end, with a synced note of where that was. A cut goes back to it. The note goes only when the file is surely gone,
  has another end, or was cut back and synced. After any other error it stays, and that session writes nothing. For a file that grows
  in place the exFAT driver needed a [repair](../cloud/README.md#exfat-append-check).
  DOSBox reads the ZIP separately. The writer compares the number of files the game saw with the number in the table.
  It checks each file's header before the first change. If either read missed a file, the writer keeps the old ZIP
  as `.bird-N`. The same goes for a ZIP packed elsewhere. When adding to a ZIP over 32 MiB or with little room left,
  the writer keeps the old bytes at the front instead. A 16-byte record before the new table gives their length.
  Even after another start, a copy that removes unused space keeps those bytes (`test-dos-save.py`, `test-damaged-dos.py`).
- `test-dos-save.py` and `test-beside.py` kill it, fill the card and fail one call, at every change to the card. The file always held the older
  saves or the new ones, whole, and the player was told ("Not saved. The card may be full.").

What remains:

- Until the rename, a kill or a power cut loses the newest save (not the older ones). In DOS that is the core's own wait of a second or more, and the write.
- Leaving a game right after saving waits for the card: 20 KB is one `fsync` and one rename, 8 MB about 2 seconds on a card of 10 MB a second (guest). Not measured on a handheld.
- A failure while the game closes can't be shown: no picture is left. The older saves stay.
- A very first save that is cut before its rename: DOS uses the new file if it is whole. ScummVM and EasyRPG can't tell, so it stays hidden until the next save of that slot replaces it.
- DOS changes of more than 32 MB at once are written while the game stands still, as before.

## The same question on a handheld

`tools/a53/gaming-trial/save-night.py` plays for hours without a person: start, play a few seconds,
leave, start again, with quick re-entries, two hard stops in a row, and a player that is killed while
it plays or in the middle of its save. Five small games of our own,
`tools/system/save-count/rom.py`, count their pictures and power-ons into their battery memory, so
the files on the card say by themselves whether anything is old, torn or begun again. Copies of large
games show that the position is new and whole. The first wrong save ends the run and is kept. It
cuts no power, so what a sudden power loss does stays the exFAT test's question.

The model takes a periodic write as a complete snapshot. The core decides when to change RAM and does not signal a complete game save. The player waits 60 emulated pictures between observations of an active write. RetroArch requires at least 45 game ticks and a timed check. Neither treats an open menu as progress. Continuous counters can keep changing an observed area, so each writer tracks new areas separately from repeated ones. `test-autosave.py` and `test-app-player.py` exercise that choice, slow sector changes and pauses. The replay checks which snapshot survives, without predicting when a particular game's write finishes.
