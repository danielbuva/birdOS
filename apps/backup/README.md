# Backup

Saves and save states on a second SD card, from **Settings > System > Storage > Backup** and, if you say yes, after each game. No Wi-Fi, no computer.

State: tested on a computer with a folder in place of the card. In no build, on no handheld.

| Row | |
| --- | --- |
| BACK UP NOW | Copies every save and state that is new or changed. On a new birdOS card it brings the saves back |
| AFTER EACH GAME | In the background once the menu is up, only when a card with a backup is in. A new launch ends it |
| OLDER SAVES | What a backup replaced, 20 for each game, on the birdOS card |
| RESTORE SAVE STATES | Those that aren't on this handheld. Never replaces one |
| RESTORE PROFILE | Someone whose saves are on this card but who isn't on this handheld |
| STOP BACKING UP | The card keeps what it has |

The card must be exFAT or FAT32. The app adds a folder and touches nothing else:

```text
birdOS/saves/GBA/Game.srm         plain files, for any emulator or computer
birdOS/saves/GB/Game.mgba.srm     the save of an emulator you chose instead of the usual one
birdOS/states/mgba_p2_s2/GBA/...  as on the birdOS card
birdOS/players/KEY/saves, states  the same for every other player, with the name in player.json
```

## Several players

Every [player](../../docs/PLAYERS.md) is backed up, also the guest and those taken off the list. Nobody has to be chosen for it.

- **By key, not by number.** Player 2 of one handheld is somebody else on another, and every guest is "guest". So each
  has a random key beside their saves, and saves only ever go between the two folders with one key.
- **After a game** its save is looked for with everyone: someone else may be playing by the time the backup runs.
- **A new guest never gets the last one's saves.** Start fresh deletes the key with them. The old copy stays on the second card.
- **On a new birdOS card** RESTORE PROFILE gives them a new number there, their name, their saves and their states. The
  first backup says who can come back. The first player's saves return by themselves, as before.
- With several players every save is shown with its name, as in `SARA: Game`, and OLDER SAVES asks whose.
- Every player's saves are copied before the first save state, so a full card costs states, not saves.
- When two save states have the same size and date, Backup checks their contents before skipping the copy.
- If a card cannot list its save states, copying stops. Try again after the card can be read.
  Bringing a state back also checks that its name is still free before writing it.

## Several emulators

A game played with [two emulators](../../docs/MENU.md#emulator-and-power) has two saves, and [each is a save of its own](../../docs/SYNC.md#several-emulators):
copied, compared, asked about and brought back apart, as in `Game (mGBA)`. On a card without that emulator its save comes back too and waits.
Which emulator you chose is a setting and doesn't come back. If the newer save is another emulator's, the game's next start
[asks which one to use](../../docs/SYNC.md#several-emulators).

## How it stays safe

- [The rules of every sync](../../docs/SYNC.md#the-rules) decide: a save is only replaced when it is the one both sides had last. Otherwise you pick.
- A card wears out and gets pulled, so three rules are new. Each file is read back from the card before it takes its name. A file missing on the card is copied again.
  A save that is not what birdOS wrote there never comes back without asking.
- **An old copy of the card can't undo progress.** `sums.json` lists what each save went on from. If the save here isn't in that list, the card was put back or
  copied and played on elsewhere, and you are asked. Before 2026-12-25 such a card replaced the newer save, which was kept in OLDER SAVES.
- What the card had before is kept on the handheld, so one bad save can't become the only one.
- The card is looked at read-only first. It is mounted only for the job and only for this app, so however the app ends, it is free to pull out. [Games on the same card](../../docs/SECOND_CARD.md) stay in the menu meanwhile.
- Several cards can take turns, and two handhelds can share one.

Not in it: settings, favorites and collections, games, saves of ports and OpenBOR, PPSSPP's and DraStic's save states. A save deleted on the handheld comes back at the next full backup, as with every sync.

The idea is [muOS's backup](https://muos.dev/). That one makes one archive at a time by hand. Here only changes are written, and plain files stay readable
on any computer.

## On a handheld

- **BK1** A new exFAT card and a FAT32 one, both with a game name that has an accent: back up, pull the card, read it on a computer.
- **BK2** Seconds for the first backup, for one with nothing to do, and after a game. A game started right after another starts as fast as without the app.
- **BK3** Pull the card in the middle, ten times. The handheld's saves are untouched, and the next backup completes it.
- **BK4** A card with its lock switch on, a card of another system, no card: the words on the screen fit.
- **BK5** The same card in a handheld with a fresh birdOS card: saves come back and load, then the states.
