# All start-up work of build 25 together, on B, against build 24

A test kit for one of our own handhelds, 2026-12-27. Every start is from memory over 24: the release, SYSTEM and the selector stay as they are, and a restart leads
back to 24. No hands.

## What a start has

| Set | Kernel | Laid over 24's files in memory |
| --- | --- | --- |
| `now` | 24's | 24's own files, read off the unit by `take`, laid the same way, so that no arm wins by reading from memory |
| `all` | `KERNEL.zst`: folder_links, late_super, write_errors | both menus, bird-init, bird-scope, bird-ready (own files first, two readers), bird-crashlog, bird-powerstate, the list of a first game's files, supervisor.sh, run-content.sh, first-frame-prep.sh; bird-tables in the early archive |
| `more` | `KERNEL-more.zst`: also retry_early, graphics_beside, power_chip_blocks, files_later, map_later | as `all`, and the reader ahead without the map of free space |
| `one` | as `more` | as `more`, but one process reads a first game's files ahead, as the build has it (`readers=1`) |
| `main` | as `more` | as `more`, but bird-ready as main has it. **This is build 25**: `more` and `one` read a chosen game's own files first, which made an early opened PSP game 40 to 90 ms slower on B (2 starts each) |
| `seen` | as `more` | as `main`, and [seen.c](seen.c) writes the card's bytes every 5 ms and then every file of SYSTEM that is in memory, by block, into lab.txt (`blocks.txt`). Once each: `seen` (0.9 s), `gb-straight-seen` (1.48 s), `psp-soon-seen` (2.08 s). Not for times |
| `owner` | as `more` | as `main`, but the developer's USB link and its SSH server start 6 s later. On a card without our key they never start, so this is what an owner's handheld does |
| `held` | as `all` | as `more`, but the starter waits 30 s before the sound server, so the game never comes. Only `gb-straight-held`, once: the starter's limit has to end it after 10 s and the menu has to come |

`more` is what 25 would be. It has `/init`'s hand-over in one program also when the menu has already ended: a start straight into a game took the old way until now, about 0.16 s more.
In `all` and `more` a start straight into a game starts it beside the shell (bird-first-game), without a file in Bird/dev: PID 1 looks whether the menu has already asked for one.

Two switches of 25 can't be laid over 24: unused_parts_off, because its kernel needs its own modules, and late_archive, because it needs 25's START and a loader that jumps to
Linux before the archive is there. Their first numbers come from 25 itself.

Arms without a game: `now all more`. With one: `gb-HOW-SET` and `psp-HOW-SET`, HOW is `straight` (switched off in the game, `now` is 24's Resume Game with its menu), `soon` (Recent and the game
opened by presses 0.25 to 0.39 s after Linux begins) or `press` (0.60 to 0.76 s).

## Before the first start

1. B's usual checks: 24 selected, at the menu, no game open, stable power, over 30 %, `/run/lab` free, `extras.sh off`. **Register 0x030090b8 has to read 0 before any restart** (B's loader is fe50103b), and trial.py
   has to be 68095c6b1 or later.
2. `sha256sum -c SHA256SUMS` in this folder.
3. Both kernels keep every checksum that 24's kernel gives its modules (vmlinux.symvers, vmlinux-more.symvers: compared, 1626 names, 0 differ), so 24's own modules fit.
4. `kit.py take` only reads. It stops when 24's list of a first game's files does not come out as the build's own, or a new program does not find its libraries.
5. A Game Boy game with a state or a save and no space in its name. Never MarioKartDS. `/storage/a53s` stays as it is.

## Run

    python3 -B kit.py take REPO OUT
    python3 -B kit.py make REPO BOOT24 OUT
    python3 -B kit.py run REPO PAYLOAD BOOT24 OUT now all more --rounds 1             then stop and read all three
    python3 -B kit.py run REPO PAYLOAD BOOT24 OUT now all more --rounds 8
    python3 -B kit.py game-on REPO OUT GB/NAME.gb
    python3 -B kit.py run REPO PAYLOAD BOOT24 OUT gb-straight-now gb-straight-more --rounds 4
    python3 -B kit.py game-off REPO OUT ; ordinary restart ; python3 -B kit.py compare REPO OUT
    python3 -B kit.py game-on REPO OUT PSP/BIRD-TEST.ISO ; ordinary restart ; half a minute at the menu
    python3 -B kit.py run REPO PAYLOAD BOOT24 OUT psp-straight-now psp-straight-more psp-soon-now psp-soon-more --rounds 4
    python3 -B kit.py game-off REPO OUT ; ordinary restart ; python3 -B kit.py compare REPO OUT
    python3 -B kit.py report OUT

A stopped run goes on where it was with the same command. A start that fails ends the run, and nothing is tried twice. **If anything stops partway while a game-on is in force: `game-off` at 24's menu
before anything else**, because Recent and the note are changed until then. OUT holds a copy of the saves (saves.tar): keep it until the last `compare` is read.

## What it should show

| Question | Passes when |
| --- | --- |
| The start straight into the last game | `gb-straight-more` shows the game's first picture sooner than `gb-straight-now` (B, an earlier kit: 1445 against 1542 ms), and `starter begins` lies soon after `game asked for` |
| Nothing gets lost | every line PASS: the menu afterward, the files the game wrote, one `g` and one `e` in the play log where an app keeps one, `started beside the shell` with a 0 at its end |
| Everything against 24 | `usable` of `all` and `more` no later than `now` (with the tables it was 1 to 3 ms on A, probably spread), storage and applications sooner, no line about exFAT, ext4 or an I/O error |
| The PSP disc | first picture sooner, no failed start |

`LOOK` lines are for reading, they stop nothing.

## Tried so far

Host tests of all parts. In the emulated handheld with SYSTEM 18 and 24's /init: a plain start with each kernel, a start straight into a Game Boy game beside the shell, also with the quick hand-over, one opened by
presses, one whose game never comes. (SYSTEM 18's modules don't fit these kernels, "section size must match" there; on 24 that line is a fault.) On B an earlier kit with the same parts: four starts each way straight and by
press, all clean, first picture 1542 ms with 24's files, 1509 beside the shell, 1445 with the quick hand-over (1 start).

## If something is wrong

One restart and it is 24 again. Keep OUT.
