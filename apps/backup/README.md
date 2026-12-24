# Backup

Saves and save states on a second SD card, from **Manage > Storage > Backup** and, if you say yes, after each game. No Wi-Fi, no computer.

State: tested on a computer with a folder in place of the card. In no build, on no handheld.

| Row | |
| --- | --- |
| BACK UP NOW | Copies every save and state that is new or changed. On a new birdOS card it brings the saves back |
| AFTER EACH GAME | In the background once the menu is up, only when a card with a backup is in. A new launch ends it |
| OLDER SAVES | What a backup replaced, 20 for each game, on the birdOS card |
| BRING BACK SAVE STATES | Those that aren't on this handheld. Never replaces one |
| STOP BACKING UP | The card keeps what it has |

The card must be exFAT or FAT32. The app adds a folder and touches nothing else:

```text
birdOS/saves/GBA/Game.srm         plain files, for any emulator or computer
birdOS/states/mgba_p2_s2/GBA/...  as on the birdOS card
```

## How it stays safe

- [The rules of every sync](../../docs/SYNC.md#the-rules) decide: a save is only replaced when it is the one both sides had last. Otherwise you pick.
- A card wears out and gets pulled, so three rules are new. Each file is read back from the card before it takes its name. A file missing on the card is copied again.
  A save that is not what birdOS wrote there never comes back without asking.
- What the card had before is kept on the handheld, so one bad save can't become the only one.
- The card is looked at read-only first. It is mounted only for the job and only for this app, so however the app ends, it is free to pull out. [Games on the same card](../../docs/SECOND_CARD.md) stay in the menu meanwhile.
- Several cards can take turns, and two handhelds can share one.

Not in it: settings, favorites, games, saves of ports. A save deleted on the handheld comes back at the next full backup, as with every sync.

The idea is [muOS's backup](https://muos.dev/). That one makes one archive at a time by hand. Here only changes are written, and plain files stay readable
on any computer.

## On a handheld

- **BK1** A new exFAT card and a FAT32 one, both with a game name that has an accent: back up, pull the card, read it on a computer.
- **BK2** Seconds for the first backup, for one with nothing to do, and after a game. A game started right after another starts as fast as without the app.
- **BK3** Pull the card in the middle, ten times. The handheld's saves are untouched, and the next backup completes it.
- **BK4** A card with its lock switch on, a card of another system, no card: the words on the screen fit.
- **BK5** The same card in a handheld with a fresh birdOS card: saves come back and load, then the states.
