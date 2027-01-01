# When Playtime counts

Playtime adds up intervals from `Bird/state/play-log` when asked. The
supervisor records launches and exits, standby records sleep and wake, and
the power service adds battery timestamps. A game starts counting before
its first picture and finishes after the runner's cleanup.

Follow `record` from an event to its journal letter, then `read` for one
boot. `ScreenOnly` becomes `Playing` for a game or port. Standby takes those
states to `Asleep` or `Paused`. Waking continues whatever is still open.
With no current uptime the boot is `Finished`. The result has totals for
the whole handheld and for one person's chosen game on one day and overall.

[Rules and source functions](rules.md) · [Blood model](model.blood) · [Examples](model_tests.blood)

## Left out

The examples use whole seconds and complete records in uptime order.
Numbers stand for addresses and people. The local calendar supplies two
midnights. The model leaves out the text parser, file writes, history
screens, the launcher's separate game details reader and how a screen
limit is chosen. `fold` follows a single boot's entry in the saved totals.
[shorten.blood](shorten.blood) tries every order of one line written while the
journal is shortened, without power cuts.
An unreadable journal or a failed copy of a damaged one can stop shortening
before this step. The [journal rules](../../docs/PLAYTIME.md) cover those cases.

## Questions

None for the behavior described here.

## Run the examples

From this folder with Blood 0.0.29, run `blood test --show-output`.
The examples run the model on the host. They do not run birdOS.

`python3 -B replay.py --runs 300 --seed 1` makes random journals and gives
each to the real reader, `apps/playtime/playtime.c`, and to `read`. It
compares time, starts and the last start of one game, and the screen and play
time of one day. 900 of 900 agreed on 2026-12-26.

## What it found

All are repaired, each with a test in `kernel/rocknix/tests/test-playtime.py`.

- Playtime remembered only the last 128 starts it had added to its totals.
  Older starts still in the journal were added again each time it was opened.
- A line written while Playtime shortened its journal was lost. The first repair
  still lost one whose writer had opened the old journal and wrote after the
  copy. Playtime now waits until nobody has the old one open for writing.
