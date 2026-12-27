# Can the converter lose what is on a card?

[Blood](../save-model/README.md#run-it) model of [the converter](../../docs/CONVERTER.md): two cards, three backup files, two cuts (power, a card
pulled out, Stop) at any step, and one backup that is bad from the start or later. Host only, nothing ships.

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

The model found the last four on 3cf876a64. They were read again on 1d95a5e78, the program itself is not run against the model.

Read again on 2026-12-27, when the installer learned to write other systems: `writeImage` keeps the same order, and the backup's place is
written down on the computer before the card is marked. A going back that was cut off can only be gone on with, not turned into a
conversion. Both allow less than the model does, so it holds as it is.

Assumed: a card keeps one sector whole or not at all, a backup isn't damaged while a card is half written, and the person keeps the file.
Left out: starting fresh without a backup (`runUnsaved`), where the person said that nothing on the card is needed; which files go where ([test-converter.py](../../kernel/rocknix/tests/test-converter.py) compares them all), reading the file systems, bad sectors.

Run: `cd tools/converter-model && blood pkg lock && blood test`, about 40 s.
