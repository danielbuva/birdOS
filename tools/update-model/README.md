# Do updates always leave a build that starts?

A model of [updates and recovery](../../docs/ONE_BUILD_UPDATE.md) (install, Keep, go back, L2+R2,
themes, next-b), checked over every order of steps and power losses with
[Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test
depends on it, and nothing in Blood ships.** The model is written by hand and
[compared with the updater itself](#compared-with-the-real-updater).
[check-update-writes.py](../cloud/check-update-writes.py) runs the real code, one operation and one
cut at a time. This looks for what that can't reach: long histories.

Writes between two flushes of a volume reach the card in any order, or not at all. Three builds, each
with its own version of the code (15, 17, today's `main`), so a card can go through mixed steps.

## Result, 2026-12-24 (host)

**On today's `main` every rule holds**: after any power loss a whole build starts,
the previous one stays whole until Keep, no save's blocks are freed or shared, a damaged SYSTEM can be
repaired from L2+R2, and the newest build can still be reached. Covered completely within the model for
up to 2 power losses, and 3 for the largest run (themes, next-b and damage together: 8.8 million
states). All runs take under a minute.

**Two screens** ([UNIT_SETUP](../../docs/UNIT_SETUP.md), off). The start file on BIRD is the only record of which screen a handheld has.
With any mix of builds that know the revised one and builds that don't, a handheld that starts with the right screen never ends up with
the other one's tree, which would leave it black. A card made for the other screen is put right by holding L2+R2, or after an
update over USB if its build doesn't know the screen. Left out and found: a build without that start file is not refused, a new build starts with its
usual file, nobody asks the screen.

**The memory card's speed** ([CARD_1V8](../../docs/CARD_1V8.md#two-start-files), from build 45 on). The word in the same start file is the only
record of what the owner chose. Between builds that have both speeds the choice survives everything here: updates, going back, themes,
L2+R2 and any power loss (2026-12-30, 806,935 states). A build with one speed decides it. So a card that goes back from the usual speed to build 38 or 44, which
always ask for the fast mode, is still fast after the next update. Left out and found: a new build that forgets the choice.

### Found

1. **Half a description locks the updater** (fixed on main in cb8c4bc6, open in the builds before it). Power lost between
   `build.json` and `build.sig` of a new build, then a newer update: install says "accept or switch back
   the previous update first", accept says "undescribed build trees", go back says "repair it with a
   reader first". The old build still starts and nothing is damaged. The only way out is to install the
   very same update again. Replayed with `offline.py` and through the handheld's menu (`handheld.py`).
   The same with only `build.sig`: go back, install a newer build and lose power while it drops the old
   description, install the old one again and lose power before its `build.json`.
   Accept now also removes a build that has only half its description.
2. **Build 17's menu, after an interrupted install.** `Bird/incoming/update` is left behind. 17 deletes
   it with its own code, which frees blocks before the name is off the card, when Settings > Applications >
   Updates is opened, also just to install the next build. After a second power loss a new save can
   share those blocks. The handheld moves the folder aside, a disk check on a computer may empty the save.
   Installing over USB with `main`'s `bird-update.py` is safe in the model.
3. **A card that does not flush its cache** can be left with no build that starts: the selector reaches
   the card before the new build does.
4. **The same update refused after a cut deletion** (fixed on main in `handheld.py`, found by the comparison
   below). Go back, answer yes to deleting the newer build, lose power halfway, then choose that newer update again:
   its half deleted folder is not the signed one, so the menu said the update did not happen, every time.
   Nothing was damaged, and a later update still went in. Now the half is deleted first. `bird-update.py` over USB
   still refuses it: `accept` there clears it.

Controls, each found: the selector renamed over, temporaries unmarked and deleted, blocks freed before
names, a damaged SYSTEM that can't be replaced, a lost flush.

## Compared with the real updater

`replay.py` runs `handheld.py` and `offline.py` on disposable folders: random orders of install, Keep and go back, from
the menu and over USB, half of them ended before one of their writes, on handhelds with either screen, with the card's speed changed in between. The folders after each step have to be ones the
model allows, and six variants of the model with one rule taken out have to be refused. A folder has no
blocks or flushes, so their order is not compared (`check-update-writes.py` has them). Besides fault 4 it
corrected the model in three places: the menu clears an interrupted update before it asks, drops a
lone signature without asking, and a boot folder can stay half deleted under its own name.

## Run it

Blood 0.0.28 (tag `v0.0.28`, early pre-alpha), in a container or throwaway directory:

```sh
blood pkg lock
python3 ../model-marks.py         # has the code it describes changed?
blood test --show-output --timeout='up.main, everything, 3 cuts=1500'
python3 replay.py --runs 500      # Linux
```

A failing run prints every step and write that leads to it.

## Assumed or left out

- Each file or folder is one name and one "blocks used" mark. No torn sectors, no directory entries
  in two halves (a cut deletion that left short names is handled since 255e1f6b, tested there), no rename that leaves both names or neither, no FAT folder without blocks.
- Where a file lies on the card. The updater's `.bird-write-gap`, which holds places for KERNEL or SYSTEM for a
  moment, is tested in `check-update-writes.py` and `check-system-place.py`.
- One write of each thing between flushes. The order within a build's own files is not modeled.
- Damage is a SYSTEM only. Boot files, the loader's own bytes and STORAGE are not damaged.
- A card that runs full stops the updater like a power cut, but the menu then clears what it had
  unpacked. `replay.py` does this to the real code, by refusing new files; no half-written file.
- Optional parts and `choices.txt` are in [parts-model](../parts-model/README.md), a converted theme's
  start in [start-model](../start-model/README.md).
- Not modeled: key changes, low battery, a theme being renewed after an install (`test-themes.py` stops the real code at each write, and on a full card), repair's file by
  file writes, the old signed pair commands, and getting the update file over Wi-Fi. That ends where
  the model begins: with a signed file on the card.
- The screen always gives the right answer, and `bird-rescue screen` is not in the comparison: `test-bird-rescue.py` runs it.
- A save is made only while no update is running.
- Versions 15 and 17 are main's steps with the safeguards they lacked taken out, not their sources.
