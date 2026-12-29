# Damaged files

What birdOS does when the card gives back something else than was written: a
file that is cut off, empty, full of zeros, has changed bytes or a wrong length,
is a folder, or can't be read; a card that is full; power that goes in the middle
of a write.

## The rules

1. A file that isn't there means the usual settings, as always.
2. One that is there but can't be read is never written over. Its copy isn't either.
3. In a damaged file, every line that is whole still counts. If writing it anew would drop
   something, the old one stays beside it as `NAME.damaged`. An older copy of that
   name is never replaced. A save of a DS or OpenBOR game then becomes `NAME.damaged2`, and so on.
4. One bad file, line or save stops none of the others.
5. Nothing is read without an end: lengths have a limit, and a pipe isn't waited for.
6. Nothing of this may cost time at the start or at a press. Checks belong where a file is loaded.

A battery save has no checksum, so a zero block inside one of the right size can't be
noticed. The copies from before are the help there.

## Run it

The tests `test-damaged-*.py` run a few cases of everything, always the same ones:

```sh
./run-host-tests.sh damaged
```

For more, give a count and a seed. A failure names its case, which can be run alone.

```sh
python3 -B tools/damaged/apps/host.py playtime 5000 42       # the menu, apps and saves (C)
python3 -B tools/damaged/apps/host.py playtime 5000 42 17    # only case 17
python3 -B tools/damaged/looks/host.py swift 300 42          # a theme in the real menu
python3 -B tools/damaged/library.py 100 --seed 42            # Python and shell; also second, backup,
                                                             # patches, files, readers and settings
```

`apps/host.py` without a name lists its programs.

## How it works

- **C:** `apps/card.h` stands between a program and its files. The program is the real source,
  built with clang's address and undefined behavior checks. A chosen call can fail, or be the moment the
  power goes: then what was never synced is lost too. Each case is a process with a time limit.
- **Menu and themes:** `apps/menu.c` runs the menu's own event loop with random buttons.
  `looks/look.c` does the same with one theme built in.
- **Python and shell:** `damage.py` damages files and gives a time and a memory limit.
- After each case the files are compared with what was there: a line that was whole must be
  in the file or in its copy.

A new reader of a card file gets a case here. Plant a fault first (leave out a check, drop a
line) and see that the case notices.

## Not covered

Emulators and other projects' programs on their own files, the loader, the updater, and a real
card: read errors, full cards and power cuts are simulated.
