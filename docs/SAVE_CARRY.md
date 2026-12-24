# Carrying a save to another emulator

**State, 2026-12-24: a design, for review. No code yet, nothing installed.** For the build after 20.

Each emulator keeps its own saves (`Saves/CORE_p2/TITLE/`). After a switch under **Emulator and power** ([MENU](MENU.md#emulator-and-power))
a game looks as if it starts over. birdOS will offer to bring the in-game save along where both emulators can read it, and say so
where they can't. Saved positions never come along, and the screen says that too.

## What can be carried

Tried on a PC (x86-64) with our pinned and patched cores. Self-made cartridges fill their whole save memory with a numbered pattern
and check it at the next start. Each case ran A, A, B, B, A and the other way round, saved and loaded as RetroArch does it. No real game
and no handheld was part of it.

| System | Pair | Same file? | Result |
| --- | --- | --- | --- |
| GB, GBC | gambatte, mgba | Yes, plain cartridges | MBC1, MBC3, MBC5 (with rumble) and HuC1, 2 KB to 128 KB: both ways |
| | | No, MBC2 | Both ways once translated: gambatte has a nibble a byte, mGBA two. **mGBA crashes with our MBC2 cartridge**, see below |
| | | No, the clock | Both ways once translated. Copied as it is, gambatte freezes |
| | | Not tried | MBC6, MBC7, HuC3, TAMA5, MMM01, camera: can't |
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

`Saves/.cores/TITLE` names the core that last ran the game. It is written only once a game has run with another than the usual one.
**Everyone else pays one failed lookup a start.** It lies in `Saves`, so every player has their own.
Without that note (choices made before this build) the question comes only if the new emulator has no save.

Order in `bird-scope`, after `adopted()` and `owned_saves()`, before the game's folders are made:

1. Usual core and no note, or the note names this core: start.
2. Two handhelds playing together: start. The note stays as it is.
3. Otherwise `bird-carry` decides and draws. It ends with "start" or "back to the menu".
4. "Start": write the note (staged, `fsync`, rename), then start.

`run-content.sh` starts games the native owner declines. It calls the same check through `bird-scope carry`.

## What the person sees

Nothing, if the old emulator has no save (all 00, all FF, or an empty Sega CD memory counts as none) or both already hold the same.

- **Only the old emulator has a save:** "THIS GAME NOW USES MGBA", the save's date, "Saved positions stay with Gambatte."
  Rows: BRING THE SAVE ALONG, START WITHOUT IT.
- **Both have one, and they differ:** "WHICH SAVE DO YOU WANT?" Two rows with emulator and date, the one played last is lit.
  "The other one is kept."
- **Can't:** "MGBA CAN'T READ THIS SAVE. It stays with Gambatte and is there when you switch back." A starts, B goes back.

B always returns to the menu and changes nothing, so the question comes again. Dates are shown and never decide.

## Safety

- **The old emulator's save is only read.** It is never moved, renamed or changed.
- **A save that loses is copied first**, beside itself as `NAME.bird-N`, as [adopted saves](DATA_V1.md) are. The copy is on the card (file and
  folder `fsync`) before the first replacement. The same bytes are kept once. No rename of the save itself, so its name is never missing.
- Each new file is complete under a staging name, `fsync`ed, and takes its name by a rename that replaces.
- **Battery first, then the clock, then the note.** Without the note the next start looks again. If the battery already
  matches, it only finishes what is missing and does not ask.
- **A save still on its way:** any waiting `/run/bird/unsaved-*` is written first (`bird-scope save-again`, "SAVING THE LAST GAME").
  If the card refuses it, the game does not start and the screen says why. Otherwise an older save could be carried.
- **Sync and backup:** `save-adopt.lock` is held from the last look to the last rename, not while asking. Both saves are
  read again under it. If either changed, it asks again. Sync already refuses beside a session.
- **Full card:** nothing is replaced, staging is removed, the screen says so and offers to start without the save or go back.
- **Resume points:** RetroArch moves one that does not belong to the battery file to a slot, so the carried save counts
  ([bird-pair.h](../tools/system/bird-pair.h)). genesis_plus_gx's `.brm` files are unknown to it, and an old resume point would
  put the old memory back. So for Sega CD `bird-carry` moves it to a free slot first.
- **Sega CD's region:** if the game already has a `.brm`, the newest is the one in use. Without one all three are
  written, because the region is only known once the game runs. On the way back the newest counts.
- **A clock** that would lie in the future is left out, and the game sets a new one.
- Not touched: ports, PSP, DS and all systems with one emulator.

## Checks before it goes on main

- The round trips again, with `bird-carry` doing the work instead of the test's own code. They become a repeatable check in `tools/cloud`.
- A stop after every write, rename and `fsync`, then a second run. Always true: the old emulator's file has its old bytes, and the new
  one's name holds the old save or the new one, never nothing. What lost is on the card.
- Host tests for the note, B, players, a second card's title, netplay, a full card, a save still in RAM, and the script's path.
- A model in [tools/save-model](../tools/save-model/README.md), with its owner.
- On a handheld: one Game Boy game there and back, time of a normal start before and after.

## Two faults found on the way

- **mGBA crashes with our MBC2 test cartridge** (header `0x05` or `0x06`), upstream's code at our revision too. By its code every such game is affected.
  `GBMBCSwitchSramBank` returns early because the save is smaller than one bank, and `sramBank` stays NULL.
  A two-line fix passed the round trip. Until a build has it, MBC2 counts as "can't" towards mGBA.
- **gambatte freezes in a game with a clock if the saved time lies in the future**, as after a handheld's own clock went back.
  Seen with a file one hour ahead: still frozen after ten seconds. Not fixed. It needs no emulator switch.
