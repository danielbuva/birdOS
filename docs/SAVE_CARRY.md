# Carrying a save to another emulator

**State, 2026-12-25: on `main`, written and tested on a computer, in no build, on no handheld.** For the build after 20.
Code: [bird-carry.c](../tools/system/bird-carry.c), its [screen](../tools/system/bird-carry-screen.h) and the [check before it](../tools/system/bird-carry.h).

Each emulator keeps its own saves (`Saves/CORE_p2/TITLE/`). After a switch under **Emulator and power** ([MENU](MENU.md#emulator-and-power))
a game looks as if it starts over. birdOS offers to bring the in-game save along where both emulators can read it, and say so
where they can't. Saved positions don't come along, and the screen says that too. The one exception is GBA from mGBA to arqGBA,
[below](#gba-saved-positions).

## What can be carried

Tried on a PC (x86-64) with our pinned and patched cores. Self-made cartridges fill their whole save memory with a numbered pattern
and check it at the next start. Each case ran A, A, B, B, A and the other way round, saved and loaded as RetroArch does it. No real game
and no handheld was part of it.

| System | Pair | Same file? | Result |
| --- | --- | --- | --- |
| GB, GBC | gambatte, mgba | Yes, plain cartridges | MBC1, MBC3, MBC5 (with rumble) and HuC1, 2 KB to 128 KB: both ways |
| | | No, MBC2 | Both ways once translated: gambatte has a nibble a byte, mGBA two. Needs our mGBA fix, see below |
| | | No, the clock | Both ways once translated. Copied as it is, gambatte freezes |
| | | Not tried | MBC6, MBC7, HuC3, TAMA5, MMM01, camera: can't |
| GBA | mgba, arq_gba | Yes | Copied as it is, for the sizes a cartridge has (512 B, 8, 32, 64 and 128 KB). Tried: two games (EEPROM 512 B, SRAM 32 KB), byte for byte, not through `bird-carry` |
| MD | genesis_plus_gx, picodrive | No | genesis_plus_gx cuts FF off the end and picodrive starts from 00. Filled up with FF: both ways, 512 bytes to 64 KB, with and without a save header, ROMs over 2 MB, Sonic 3 & Knuckles |
| | | Save chips (I2C) | Filled up: both ways for the EA, Sega and NBA Jam wiring. Can't: NBA Jam TE, NFL Quarterback Club, Big Hurt, College Slam, all Codemasters games with a chip (each core stores or finds the chip differently) |
| MS | gearsystem, genesis_plus_gx, picodrive | No | All three pairs, all directions, 8, 16 and 32 KB, filled up with FF |
| GG | gearsystem, genesis_plus_gx | No | The same. The five baseball games with a 93C46 chip too |
| SEGACD | genesis_plus_gx, picodrive | Same bytes, other name | `scd_U.brm`, `scd_E.brm` or `scd_J.brm` against `.srm`: both ways in all three regions, internal memory only. A save on the backup cartridge (`*_cart.brm`, genesis_plus_gx only) can't |
| MAME, FBNEO, CPS1, CPS2, NEOGEO | fbneo, mame2003_plus | No | Can't. Other files and other ROM sets, judged by reading the code, not tried |

**Only what is listed as working is offered.** The ROM's own header decides (GB `0x147`; MD `0x1B0` and the product code; MS and GG `TMR SEGA`
and no Codemasters header). A ROM that can't be read, such as one in a `.7z`, an unknown cartridge or a file of an unexpected size counts as "can't".

## When it asks

At the **start** of a game whose emulator is another one than last time, not on the Start page:

- It is the moment the save would seem gone. One place covers a choice for a game, for a whole system, and going back to the usual emulator.
- No game runs, the player's folders are in place, a second card's game has its final title, and older builds' saves were brought over.
- A power cut between choosing and playing loses no question. The menu's program, 8 bytes under its limit, stays as it is.

`Saves/.cores/TITLE` names the core that ran the game last. It is written when a game is about to run with another than the usual one.
**Everyone else pays one failed lookup a start.** It lies in `Saves`, so every player has their own.
Without that note, or if the core it names has no save, nobody knows who ran last. Then every other emulator of the folder that has a save counts, on the card, in a
resume point or in RAM, and of two the one with the newest. The note may also hold `?`: a sync brought another emulator's newer save, so whichever
emulator starts next, look at all of them as if there were no note. **No game starts with another emulator than the usual one unless the card took the note**: otherwise the way back would ask nothing.

Order in `bird-scope`, after `adopted()` and `owned_saves()`, before the game's folders are made:

1. Usual core and no note, or the note names this core: start.
2. Two handhelds playing together: start. The note stays as it is.
3. Otherwise `bird-carry` decides and draws. It ends with "start" or "back to the menu". If it crashes, the game does not start either, and the screen says COULDN'T CHECK YOUR SAVES.
4. "Start": write the note (staged, `fsync`, rename), then start.

`run-content.sh` starts games the native owner declines. It calls the same check through `bird-scope carry`.

## What the person sees

Nothing, if the old emulator has no save (all 00, all FF, or an empty Sega CD memory counts as none) or both already hold the same.

- **Only the old emulator has a save:** BRING YOUR SAVE ALONG? The rows are BRING IT ALONG with the save's date, and START WITHOUT IT.
- **Both have one, and they differ:** WHICH SAVE DO YOU WANT? Two rows with emulator and date, the one played last is lit.
  "The one you don't pick is kept."
- **The same, but nobody knows who ran last:** "Gambatte has another save of it." The newer date is lit, nothing more. Who chose an emulator
  before this build and has two saves sees it once.
- **Can't:** THE SAVE STAYS BEHIND. "Your save was made with Gambatte, and mGBA can't use it. It stays there, and comes back when you
  switch back." Rows: START THE GAME, BACK TO THE MENU. Also for a file that can't be unpacked or is over 1 MB. If it is the new
  emulator's own file, the game starts and nothing is asked.
- **The newest save is only in a saved position:** ONE STEP FIRST, see [below](#safety).

Each says that saved positions stay with the emulator that made them, and names the backup cartridge if there is one. The words are in
[LANGUAGES](LANGUAGES.md)' files for Spanish and Portuguese.

- **GBA, saved positions of arqGBA only, on the way to mGBA:** SAVED POSITIONS STAY BEHIND. "Saved positions made with arqGBA don't
  work in mGBA. They stay there, and come back when you switch back." Shown before the game first runs on mGBA whenever no other screen
  was. arqGBA's positions are its own memory laid out as it is in the program, which mGBA can't read.

B always returns to the menu and changes nothing, so the question comes again. Dates are shown and never decide.

## GBA saved positions

arqGBA opens mGBA's positions: our patch `arqgba-states.patch` converts one in memory as it loads. So before arqGBA first starts a game
after a switch, bird-carry copies mGBA's numbered positions and their pictures into arqGBA's folder for that game. The originals and the
automatic resume point stay where they are. Conversion happens in memory when you load a position. Loading writes nothing to the card,
including the in-game save.

Two positions can have the same size and time, especially on a card that rounds the time to two seconds. The file `.carried` in the
destination folder records each copy's SHA-256, size, time and name. Before replacing a copy with a newer one or deciding that there
are no arqGBA positions to leave behind, bird-carry checks the file's contents. It keeps a position you saved in arqGBA. An older
list without hashes can identify a copy only while the two files still match.

The list goes on the card before the copies. When a position is about to change, the list describes both versions so either one
can be recognized after a power cut. If bird-carry cannot read the list or finish a copy, you can go back or start without it.

arqGBA refuses a state with a plain message when it is from another game or another mGBA state version, was made with a GBA BIOS file,
stopped inside a BIOS routine, or is a cartridge kind it lacks (the few with their own memory chips). What can't be exact: the two
emulators time the machine differently, and arqGBA makes its sound at 32768 Hz. Tried on a computer with our own test programs only:
no real game and no handheld yet.

## Safety

- **The old emulator's save is only read.** It is never moved, renamed or changed.
- **A save that loses is copied first**, beside itself as `NAME.bird-N`, as [adopted saves](DATA_V1.md) are. The copy is on the card (file and
  folder `fsync`) before the first replacement. The same bytes are kept once. No rename of the save itself, so its name is never missing.
- Each new file is complete under a staging name, `fsync`ed, and takes its name by a rename that replaces.
- **Battery first, then the clock, then the note.** Without the note the next start looks again. If the battery already
  matches, it only finishes what is missing and does not ask.
- **A save that only RAM has:** a waiting `/run/bird/unsaved-*` whose `.path` names this game and one of the two emulators is written
  first (`bird-scope save-again`, "SAVING THE LAST GAME"). One marked `superseded` and other games' don't count. If the card refuses the old
  emulator's, the screen says ONE STEP FIRST. If it refuses the new one's, it is back to the menu: the card is full.
- **The newest save only in the old emulator's resume point:** the card took the point and refused the battery, so the point names the battery
  file on the card as older than its own (`bird-pair.h`). The next start with that emulator puts it right. Until then nothing is
  carried: "switch back, start the game once, leave it, and switch again."
- **Sync and backup:** `save-adopt.lock` is held from the last look to the last rename, not while asking. Both saves are
  read again under it. If either changed, it asks again. Sync already refuses beside a session.
- **Full card:** nothing is replaced, staging is removed, the screen says so and goes back to the menu, also after START WITHOUT IT.
- **Resume points:** RetroArch moves one that does not belong to the battery file to a slot, so the carried save counts
  ([bird-pair.h](../tools/system/bird-pair.h)). genesis_plus_gx's `.brm` files are unknown to it, and an old resume point would
  put the old memory back. So for Sega CD `bird-carry` copies it to a free slot, `fsync`s file and folder, removes it, and only then replaces the memory.
- **Sega CD's region** is only known once the game runs, so all three `.brm` are written. On the way back the one that differs
  from two equal ones was played since, whatever its date says. Anything else is a guess:
  two with a save beside an empty, only formatted or missing one, three that all differ, or a [sync](SYNC.md) cut in the middle. Then nothing is
  carried ("it is not clear which is the last"), and toward genesis_plus_gx it always asks. The sync has the same rule. If both emulators hold the
  same, only missing files are written and the resume point stays.
- **Resume points for an older form of a core's states** (`_sN`) are nobody's: only the folder this build uses counts, from `content-tuples.sh`.
- **A clock** that would lie in the future is left out. Then the new emulator's own clock file, which belongs to another save, is kept as
  `.bird-N` and removed, and the game sets a new one.
- **What travels:** sync, backup and RomM go through the folders of known cores, so `Saves/.cores` stays on its card. The converter
  copies `Saves` whole to another birdOS card, with it.
- Not touched: ports, PSP, DS and all systems with one emulator.

## Known limits

- After going back to an older build, which knows no note, the note goes stale. If the game changes its emulator there, a later switch
  may not ask. Both saves are still in their folders.
- The way back to the usual emulator, chosen before this build and first started after it, asks nothing: there is no note, and looking would cost
  every start.
- A game whose file name is over 251 bytes without its ending has no room for a save's name and doesn't start with another emulator. The menu's list takes 235.
- With three emulators and no note, two others with a save: only the newest is offered.
- If `bird-carry` can't run, or fails, the game doesn't start and the menu returns, with a line in the log. An older save would run otherwise, and nobody would know (before 2026-12-26 it did).
- What can't be read is not missing: a note, a resume point, a save only RAM has or a folder. Only "no such file" means that there is none.

## What was checked, all on a computer

- [test-save-carry.py](../kernel/rocknix/tests/test-save-carry.py), a host test: every decision above, and a cut before every write, rename,
  removal, folder and `fsync`, then the same with a card full from there on, 300 in all, each followed by a second start. Always
  true: the old emulator's files have their old bytes, the new one's name holds its old save or the carried one, what lost is on the card,
  and the second start finishes. A cut here stops the program. Writes that reach the card in another order are not part of it.
- [tools/cloud/save-carry](../tools/cloud/README.md#carrying-a-save-to-another-emulator): the real cores with `bird-carry` between them. 104 of 104 went there and back.
- A [model](../tools/save-model/README.md#a-game-changes-its-emulator) of the rules, without Sega CD's files and clocks: every order of cuts, full cards and waiting saves.
- A normal start does one failed lookup more. Its time was not measured.
- On a handheld: SC1 to SC3.

## Two faults found on the way

Both are fixed on `main`, for the build after 20.

- **mGBA crashes with our MBC2 test cartridge** (header `0x05` or `0x06`), upstream's code at our revision too. By its code every such game is affected.
  `GBMBCSwitchSramBank` returns early because the save is smaller than one bank, and `sramBank` stays NULL.
  [mgba-small-save.patch](../tools/system/mgba-small-save.patch) fixes it, and the round trips pass with it.
- **gambatte freezes in a game with a clock if the saved time lies in the future**, as after a handheld's own clock went back.
  Seen with a file one hour ahead: still frozen after ten seconds. It needs no emulator switch.
  [gambatte-clock.patch](../tools/system/gambatte-clock.patch) fixes it.
