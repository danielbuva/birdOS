# Can the installer recover after an interruption?

[Blood](../save-model/README.md#run-it) checks the [installer](../../docs/CONVERTER.md) on the
computer. Nothing here goes on a handheld.

## Install, first start and return

[order.blood](order.blood) follows one old card, its backup, a backup of the initialized
system and a good file belonging to another card. Interruptions can repeat indefinitely.
At every step a cut drops the current operation. A pull does the same and takes the card out
until it is put back. A retry starts from the durable state. First start has an intermediate
step where the loader has changed and setup is still pending.

Blood 0.0.21 explored **173 reachable states** on 2026-12-27. With backups enabled, either
the original card is whole or a verified backup is registered on the computer. Before the
first destructive write the installer must save, verify and record the file. A partial
write is hidden by a mark naming its backup. After writing and read-back the final sector
write makes the card visible. First start is separate. The return journey protects the
initialized card before replacing it. An interrupted return must go on returning.

The person can explicitly give up recovery with the fresh-install erase checkbox or
`-erase`. That path still requires a mark, read-back and a whole final write. The mark
says there is no backup. A retry must start over. Seven negative tests each remove one
rule and require Blood to find a counterexample.

The Go writer stops on an unreadable first sector, conflicting recovery IDs or a backup of an unfinished card. The model treats a read failure as a stop.

The model assumes successful syncs survive, sector writes are atomic and the person
keeps the verified files and the installer's records. It checks reachability of a retry,
not that power eventually stays on. The loader is only a hint. After it changes the
installer still lists the registered paths and asks which file to use. The model covers
the order of operations. Reading filesystems, copying individual files, the window,
device firmware and the internals of a first boot are outside it.

## Earlier two-card check

[convert.blood](convert.blood) also exercises two cards, three backup files, two cuts and
one file that is bad from the start or damaged later. It models the original backup and
return policy. The separate order model above covers explicit erase and first start.

**The order is right** (2026-12-24, 16,919,652 states, with the rules below): back up, check, note in the first sector, write, first sector.
Always true then: what a person had on a card is on it or in a good backup, a half written card names a good backup, and it is
never finished with another card's files.

It needs these rules. Without any one of them the model finds a way to break it:

| Rule | On main at 1d95a5e78 |
| --- | --- |
| The half written card names its backup, and only that one finishes it | yes |
| An existing backup file is compared with the card first | yes |
| Going back without saving the birdOS card has to be said | yes, `-drop` or the window's tick. It was missing |
| The check reads the backup from the drive | asked for (`forget`) before the check. It was missing |
| A card that is saved first may take any backup | yes. It needed `-other` |
| After a cut the same command works again | yes: a saved file that is there is compared with the card. `back -keep FILE` refused |

The model found the last four on 3cf876a64. They were read again on 1d95a5e78, this earlier check stands on its own.

Read again on 2026-12-27, when the installer learned to write other systems: `writeImage` keeps the same order, and the backup's place is
written down on the computer before the card is marked. A going back that was cut off can only be gone on with, not turned into a
conversion. Both allow less than the model does, so it holds as it is.

Read again on 2026-12-28, with the way to a second card (`move.go`): it only reads the old card, and removes the copy on the computer when the new card is whole. The steps on one card are as before.
That way itself is not in the model. `TestMoveCuts` stops it at several writes, and `TestMoveOldCard` puts the old card back in after something else changed it.

Assumed: a card keeps one sector whole or not at all, a backup isn't damaged while a card is half written, and the person keeps the file.
Left out: starting fresh without a backup (`runUnsaved`), where the person said that nothing on the card is needed; which files go where ([test-converter.py](../../kernel/rocknix/tests/test-converter.py) compares them all), reading the file systems, bad sectors.

## Run both

```sh
cd tools/converter-model
blood pkg lock
blood test --show-output --timeout=400
```

## Replay the Go installer

```sh
python3 replay.py --runs 1000 --seed 1
```

[order_test.go](../../converter/order_test.go) calls the real installer and restore code
on disposable image files. Its card wrapper can tear a write, simulate a pull or fail after
publication. It checks verification and the host record at the mark and checks for
read-back before publication. A stand-in for first start changes the loader, then writes
a setup flag. No release downloads, devices, mounts, window or handheld are involved.

Each operation logs eight letters, starting at `a` for zero. They describe the command,
result, interruption point, whole-card byte comparison, sector mark, old backup, host
receipt and backup of the initialized card. Go reopens and verifies the files before
logging. [replay.blood](replay.blood) uses the same `verify.Model.step` as the proof.
It advances to the observed interruption point, cuts or pulls and reinserts, then
compares the durable state before accepting the next operation. The Python driver
generates the tests in a temporary directory. It also requires rejection of a log
with a missing mark, a lost receipt or a false success.

On 2026-12-27 all **11,494 operations** from the 1,000 seeds above matched. There
were 2,129 cuts, 2,035 pulls and 5,914 refused commands. Both cuts and pulls hit
every one of the eleven interruption points. This checks the implementation on
those runs. The exhaustive result is about the model.
