# Where a unit's hardware answers live

**Proposal, 2026-12-22. Not built, except that `unit.txt` now holds the
[CPU boost step](PROVISIONING.md#cpu-boost-step-source-only) (source only).** The rule itself, the list of
checks that break it and the program that tells the two panels apart are in
[PROVISIONING](PROVISIONING.md#per-unit-initialization). This is the missing
half: where the answer is kept, how updates, going back and repair keep it, and
what happens when a card moves to another handheld.

## The answer is the selector

The loader reads one file before Linux, `extlinux/extlinux.conf` on BIRD (the
selector). Its FDT line names the display tree. So the selector is the only
place where the panel answer costs a start nothing.

- A build signs one ready selector per display tree. Tools only ever copy one of
  them, byte for byte, and never write a selector of their own.
- The file name says what it is for and means the same in every build:

| Signed selector in the release folder | Panel | TV out |
| --- | --- | --- |
| `extlinux/extlinux.conf` (today's, still the default) | original | off |
| `extlinux/hdmi.conf` | original | on |
| `extlinux/panel2.conf` | revised | off |
| `extlinux/panel2-hdmi.conf` | revised | on |

This is what dani decided for [HDMI](OPTIONAL_HARDWARE.md) (the selector may name
any display tree signed in the same build), with the panel added. A build is not
signed unless all four are in it.

`Bird/state/unit.txt` on BIRD-DATA holds the same answer in words, for the one
case where the selector is lost, and any answer the loader has no use for:

```
bird-unit 1
panel original
tv off
```

It is unsigned, because it can only pick between signed files. An unknown word or
a missing last newline makes the whole file count as missing. No normal start
reads it. When the two disagree, the selector wins.

## Who does what

| Step | Today | With this |
| --- | --- | --- |
| First start of a fresh card | `bird-card-mode.sh grow`, then its marker is removed | Then `bird-panel`. Revised: write `unit.txt`, copy the `panel2` selector, restart once. The marker goes only when both steps have an answer |
| Update | Copies the new build's `extlinux.conf` | Copies the new build's file with the same name as the card's current one |
| Go back (updater or L2+R2) | Copies the old build's `extlinux.conf` | The same name from the old build. If it has no tree for this panel, refuse and say so. If only its TV tree is missing, use the one with TV off |
| Repair | Rewrites `extlinux.conf` if it differs | Keeps the card's choice: from the selector if it equals one of the signed ones, else from `unit.txt`, else the default with the setup marker put back, so the next start asks again |
| Settings > TV out | Not built | Copies the other signed file of the same panel ([H3](OPTIONAL_HARDWARE.md)) |

A power cut is safe in each of them: `unit.txt` is written first, the selector
last, each by rename, as the selector is today.

## A card moved to another handheld

Same panel: nothing to do. Other panel: Linux starts normally but the screen
probably stays dark. The buttons work.

**Way out: power off, hold L2 and R2, power on.** The early start already samples
those buttons, so a normal start pays nothing for this. Before card mode draws
anything it runs `bird-panel`:

1. The answer matches the selector: go on into card mode as today.
2. It differs: copy the right selector, update `unit.txt` and restart. The menu
   then has a picture. This is also how card mode itself gets a picture on either
   panel: it never tries to draw before the tree is right.
3. It can't tell: change nothing and go on.

The line for the install guide: "Dark screen after moving the card to another
RG34XX SP? Turn it off, then hold L2 and R2 while turning it on."

The other per-unit answers need no way out:

- **RAM** is not stored. The loader detects it at every start, as dani decided.
  Moving it to setup would be a different risk: a wrong RAM answer stops the
  handheld before any button is read, so no L2+R2 start could mend it.
- **CPU speed bin** only caps the clock in saver mode. The kernel limits a cap to
  the steps it has, so an answer from another unit costs some battery, not a
  start. Setup and the L2+R2 start both write it to `unit.txt` as `cpu-cap`. The
  owner of [bird-perf.h](../tools/system/bird-perf.h) decides when to read it.

## What to change when it is built

- `offline.py`: `selected()` and `validate()` accept the four FDT names.
  `installed_build()` compares with any signed selector of that release.
  `select_build()`, `revert_build()` and `repair_build()` take the card's name.
- `bird-rescue.c`: the same in `selected()`, `select_build()` and
  `check_previous()`, plus one new command, `bird-rescue unit original|revised`,
  that checks a selector against the signed list and publishes it.
- `bird-card-mode.sh`: `bird-panel` after `grow` and at the top of `enter()`.
- `tools/system`: build and sign the four trees and selectors.
- `release_verify.py`, `bird-bench.py` and `post-flash.sh` name `dtb.img` too.

A build from before this has only `extlinux.conf`, so it reads as "original, TV
off" and updates from it need no special step.

**Kept on purpose:** the updater's check that the card holds the supported loader.
It reads the card, not the handheld, and guards a write.

## Rejected

- **Ask the panel at each start**, in the loader or the driver: breaks the rule
  and costs every start.
- **One tree that drives both panels:** the driver would have to ask which it is.
- **Only a file on BIRD-DATA:** the loader can't read it before the tree loads.
- **Only the selector:** a repair of a damaged selector would guess the panel.

## To prove before it ships

- Host: every row of the table above for all four names, old builds in both
  directions, damaged `unit.txt`, damaged selector, a cut between the two writes.
- Emulated console: the same cuts on real FAT and exFAT.
- A, B and C, which all have the original panel: boot times unchanged, L2+R2
  still reaches card mode, and one start with the wrong tree chosen by hand, to
  see that `bird-panel` can still read the panel's ID there. **If it can't, the
  way out fails**, so try this first.
- A revised unit: nobody has one yet. Its ID and pin are assumptions.
