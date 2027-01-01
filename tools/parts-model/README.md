# Can emulators come and go as parts without anything going wrong?

Every emulator becomes a part that a person can delete and add on the handheld, in the build after 20
([CHOICES](../../docs/CHOICES.md)). These two models came before that code, so that it can follow their rules. Checked over every order of
steps and power losses with [Blood](https://github.com/anomalyco/blood)'s `pkg/verify`. **A side check: no birdOS build or test depends on
it, and nothing in Blood ships.**

## Attaching a part ([attach.blood](attach.blood))

A background service attaches RetroArch and two emulators one after the other. Two presses come at any moment, also before it
has begun: a game of either emulator, or Settings deleting one, RetroArch too. One of them may be killed. A port takes and gives back a loop device in between, twice. Power goes off at any step.

**With these rules it holds (214,000 states): a pressed game waits for at most one attach, and only for a part it needs itself. No sound part
is called damaged. Power off lets the one call into the kernel end that is under way. Every part is attached in the end.**

1. A start says that it is there before it asks for any part. The background looks before each part.
2. It keeps saying so until the game has ended.
3. It says it with a lock that goes with its holder, not with a file.
4. The background only looks at that lock and gives it back at once. It does not keep it while it attaches.
5. Each part has a lock of its own.
6. A free loop device that is gone is asked for again (on main since 6f4b20991).
7. Delete detaches and erases with the part's lock held.
8. The background ends at the first TERM. It neither catches it nor finishes its list.
9. Delete lets waiting saves be written first (`bird-scope save`). A state that a game left in RAM is written by RetroArch's or PPSSPP's own program.

One part can still be under way when a game begins to run, never a second.

## Deleting and adding ([card.blood](card.blood))

Two builds, RetroArch and two emulators, and a third one that only the newer build has. Delete, add, update, Keep and going back in any order, with
up to two power losses at any write, each unflushed write reaching the card or not. A cut may also leave `choices.txt` unreadable.

**With these rules it holds, from a card with two, one or no emulator and from a build without parts (up to 95,000 states).** The card never claims an
emulator that isn't there. None comes back that was deleted, none goes that wasn't. RetroArch is there exactly as long as an emulator needs it. The space comes back in
every build on the card. No save gets blocks of a part's file.

1. Delete: the line `-name` first, then the file. `-retroarch` with the last emulator.
2. Delete the emulator, then RetroArch. Add RetroArch, then the emulator.
3. Add: the file first, then its line.
4. `offline.erase`, never a plain delete.
5. Nothing is deleted or added while the old build waits for Keep, with one exception: the newer build may add what the old
   one has no part for, when it needs nothing that the old one has a part for and lacks. Going back, the old build knows
   neither the file nor the line, and the way back stays. Proved with up to two power losses; adding any part then is found.
   Walked too: add, go back, install again (it is there), and power lost at each of the 14 places of such an add.
6. **After going back, the newer build goes first.** Two builds are then on the card for as long as no update comes, and Keep is not offered.
   With rule 5 alone nothing could be deleted or added any more.
7. Delete and add write a line for every part of the build (`note_choices`), not only for their own.
8. With `choices.txt` unreadable, an update takes the parts that the running build has on the card, not all of them.
9. A new emulator is marked `extra`.
10. An interrupted install may have unpacked a part that was deleted since. It goes before the install goes on.
11. A part that only the newer build had, and that the list no longer names (gone back, list lost in a cut), is asked
    about by the next install, never taken as a No. The first run of the exception above found this case.

Each rule left out is found. Rules 1 to 5 and 9 are in the design or its review, 6 to 8 are new. Rule 10 is what `install_build` does today.

## As built (on `main` since 1eb750239, read 2026-12-25)

- Only the big ones became parts: PSP, DS, arcade and ScummVM. RetroArch and the small emulators stay in SYSTEM, so the order of rule 2 has no use yet.
- **The background (`bird-scope parts`) attaches only the part of the game played last.** A press then waits for at most that one, and rules 1 to 4
  of attaching have nothing left to do. Rules 5 to 9 and the card's rules are followed.
- **One fault, found by reading and shown with the real programs:** `show_parts()` leaves empty files where a part is mounted, so a delete could not
  remove the folder and said that arcade or ScummVM was in use, always. Repaired in aadf9d84. The model has no such files.
- **A second one, in that repair:** after clearing those files `let_go()` asked whether `usr` was still attached, not the part. So a file that a
  service still held could have been deleted under it. Repaired with a test in the commit that adds this line.

## Read, not modeled

- **A deleted part can stay held by a copy of the mounts.** `handheld.py`'s `Writable`, and services with mounts of their own, copy all mounts there are when they begin. Detaching in the main
  view leaves the copy, and the file's blocks stay taken until that process ends. So detach before `Writable` is entered, and look whether the loop device is really free
  before the screen says that the space is back.
- The parts have to be attached in PID 1's view. A service with private mounts would attach them for itself alone.

## Run it

Blood 0.0.30 (tag `v0.0.30`, early pre-alpha), in a container or throwaway directory:

```sh
blood pkg lock
python3 ../model-marks.py         # has the code it describes changed?
blood test --show-output --timeout=480
```

## Assumed or left out

- Each step is one call. Times are not in it, and neither is a card that stops answering.
- A step of the background can always end: no part is so large that its mount takes long.
- The bytes for adding are there and signed. Free space, the battery and the card check before a deletion are not in it.
- Detaching parts during a heavy game, and which systems the background picks.
- Compared with no real run. `test-bird-parts-ahead.py` and `test-emulators-screen.py` run the real programs.
