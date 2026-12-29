# Saves and games in step with a server

One set of rules, several ways to connect. Each way is an app of its own, added in the configurator or
the store, with a row under **Settings > Games > Saves**. Nothing runs unless a person opens it, or asked
for a sync after each game.

State, 2026-12-23: **RomM is written, for no build and on no handheld.** It ran against a real RomM 5.5.2 with
made-up games. **Own cloud is written too**, and ran against a real Nextcloud 35 and Apache 2.4. Older versions, NAS boxes and
https with a real certificate were not tried.
**Syncthing** and **Tailscale** ran as upstream's real programs on a PC, on no handheld either.
All of them need base pieces (app rows, `bird-phone` and the hooks) that build 17 has and no unit has run.

With several [players](PLAYERS.md) the ways to a server hold the first player's saves only, whoever plays: they use `/run/bird-data`,
which another player's folders never cover. The [backup on a second card](../apps/backup/README.md#several-players) holds everybody's.
`Card(person=...)` is one person's part of the card, so a server can follow once it has a place for each.

| Way | For | State |
| --- | --- | --- |
| [RomM](#romm) | Saves and the game library on your own RomM server | Written |
| [Own cloud](#own-cloud) | Saves on your own Nextcloud, NAS or other WebDAV server | Written |
| [Tailscale](#tailscale) | Reaching a home server from outside | Written. Upstream 1.106.8 without a patch, and our screens |
| [Second SD card](../apps/backup/README.md) | A backup without Wi-Fi | Written |
| [Syncthing](#syncthing) | Your own devices, without a server | Written. Upstream 2.2.0 without a patch, and our screens |

Google Drive, Dropbox and OneDrive would need the owner to register birdOS with each of them. Not planned.

## The rules

[sync_engine.py](../tools/apps/sync/sync_engine.py) is the only place that decides. A way to connect lists,
fetches and sends.

- **Three facts decide**: the save here, the save there, and the one both last agreed on, each as an MD5.
  Never a clock, because a handheld's clock can be wrong. Dates are only shown.
- Only one side changed: the other side gets it. Both changed: the person picks, with date and device. Nothing
  is replaced until then.
- **An older save never comes back unasked** (since 2026-12-25). A server, a folder or a backup card can be put back to an older copy, and then only
  that side seems to have changed. The common saves of the past, 100 for each game, are remembered, and one of them that turns up again leads to
  the question. So does an older save that the person chose on another handheld. A backup card does better: it names the saves its own went on from, so it asks
  exactly when the one here isn't among them, also after somebody played on from the old copy. A server can't tell that, nor an old save that never was here.
  Such a save still comes in unasked, and the one it replaces goes to "Older saves".
- **Nothing is deleted, on either side.** A save removed on one side stays on the other.
- If the card cannot read the record of the last agreement, the sync stops before changing it.
  If the bytes are readable but the record is damaged, the first bad copy stays beside it as
  `agreed.json.damaged`. A record that would fail on the next write, such as a name with half
  a Unicode pair, counts as damaged.
- **A replaced save is kept** in `Bird/sync/kept/`, the 20 replaced last for each game, and comes back with "Older saves".
- An empty save (all 00 or FF) counts as none, so a game opened once can't wipe real progress.
- A save written by another emulator is always asked about first.
- A power cut at any step leaves the old save or the new one. The new file is complete under another name
  and a note on ext4 says what goes where, before the first rename. The next run ends what was begun, whichever of these apps it is:
  they share the note, `/storage/.config/bird-sync/replacing.json`, and the copies in `Bird/sync/stage`. `bird-carry` looks for the copy named `0` there.
  A note that an app from before 2026-12-25 left in its own folder is ended first. If a note can't be read, all copies move whole to
  `Bird/sync/kept/unfinished/DATE`; if it is gone, only the old folder of a PSP save does. We never delete those, and nothing puts them back by itself.
  The next of these apps that is opened says so once and names the folder.
- Never beside a running game, and not before its save is on the card. A game started while a save is being put in place
  waits for that one save, a moment. Checked over every order with a [model](../tools/save-model/README.md).
- A game goes on from the save that was brought in. A resume point that belongs to another save moves to a slot.

What syncs: the battery save of every RetroArch system (`.srm`, `.flash`, `.eep`, `.eeprom`), with its clock, and
[DS, PSP and Dreamcast saves](#ds-psp-and-dreamcast).
**Not yet:** save states (another build or emulator may not read them) and ports.

## Several emulators

Some systems have [more than one emulator](MENU.md#emulator-and-power), and each keeps a save of its own. **Every one is an item of its own**, with
its own last agreed save, its own question and its own 20 older saves. The rules above don't change, and nothing is ever mixed or translated here.

| | The usual emulator | One the person chose, such as mGBA for GB |
| --- | --- | --- |
| Here | `Saves/gambatte_p2/GB/Game.gb/Game.srm` | `Saves/mgba_p2/GB/Game.gb/Game.srm` |
| Own cloud, Syncthing, second card | `GB/Game.srm`, `Game.rtc` | `GB/Game.mgba.srm`, `Game.mgba.rtc` |
| RomM, slot | `autosave`, clock in `birdos-clock` | `birdos-save-mgba`, clock in `birdos-clock-mgba` |
| `agreed.json` | `GB/Game.gb\|.srm` | `GB/Game.gb\|.mgba.srm` |
| On the screen | `Game` | `Game (mGBA)` |

- **The usual one's names are as before**, so older backups and servers go on without a question, and other programs find `Game.srm`. RomM's
  clients take the newest save of the slot `autosave`, whoever wrote it, so the others must not lie there.
- The list of emulators is `other_cores()` in [run-content.sh](../kernel/rocknix/stock-root/run-content.sh). Any other folder in `Saves` is left alone, and
  so is `Saves/.cores`, the note which emulator ran last. It and the chosen emulator stay on their card.
- **Which save the game opens.** The chosen emulator doesn't travel, so on a new card a game opens the usual one's save even if mGBA's is newer. Then
  a run leaves the note `?`: nobody knows who ran last. The next start asks, whichever emulator it is, as after any [change of the emulator](MENU.md#emulator-and-power). Only
  without a note, or over one whose emulator has no save here, and not if the usual one's save is over an hour newer. Dates decide here only whether to ask. No other start gets slower.
- An emulator that birdOS knows but this card lacks: its save is brought here too and waits. One that this birdOS doesn't know: its file stays where it is, unread.
- If a game is really called `Game.mgba.gb`, `Game.mgba.srm` is that game's. mGBA's save of `Game.gb` then stays here and is listed, as with two games of one name.
- After a game all its emulators' saves are looked at, so it doesn't matter which one ran.
- The other way round, a handheld with `Game.gb` that shares a store with one that has `Game.mgba.gb` takes that save for mGBA's. The replaced one is kept.
- After going back to a birdOS from before this, "Older saves" there also lists mGBA's and would put one in the usual emulator's place. The one it replaces is kept.
- **If a build ever makes another emulator the usual one**, `Game.srm` in every store and record would change its meaning. That build needs
  a step that renames first. A test holds the usual ones and fails until then.

## Sega CD

Genesis GX, the usual emulator, keeps a game's memory in a file for each region of the console (`scd_U`, `scd_E` and `scd_J.brm`). **The three are one save**,
`Game.brm` in a store. A backup cartridge is another, `Game.4Mbit_cart.brm` and RomM's slot `birdos-save-4Mbit_cart`. PicoDrive's save is `Game.picodrive.srm`.

- The one played last is sent. What comes in is written to all three with one date, because the region is only known once the game runs. So one that differs from two
  equal ones was played since, whatever its date. Otherwise the newest counts. [`bird-carry`](SAVE_CARRY.md) has the same rule.
- Otherwise it is a guess, for example when the file played last is empty or gone and the two others hold an older save. **A guess never goes over
  another save unasked**: the person picks, and what they keep is written to all three. Only a store without any save of the game gets it as it is.
- Every file that loses and differs is kept first. A cut can leave files of two saves until the next run ends the replacement, with all of them kept.
- A memory that is only formatted counts as empty, for both emulators.
- **A resume point holds this memory too, and RetroArch doesn't know these files**, so it would put the old memory back. Before a save is put in
  place the resume point is copied to a free slot and removed.
- Files with the game's name, from Genesis GX's own setting "Per-Game", stay here.

## DS, PSP and Dreamcast

[sync_cards.py](../tools/apps/sync/sync_cards.py) turns each of these into the bytes of one file. The rules above stay the same.

| | Here | One save is | In a store | Ways |
| --- | --- | --- | --- | --- |
| DS | `ROMS/NDS/Game.dsv` | That file | `NDS/Game.dsv` | All |
| PSP | Folders such as `ROMS/PSP/PSP/SAVEDATA/ULUS10064DATA00/` | All save folders with one disc code | `PSP/ULUS10064.zip` | All |
| Dreamcast | `ROMS/bios/dc/vmu_save_A1.bin`, shared by all games | One save on that card | `DREAMCAST/SONICADV_SYS.dci` | Own cloud, Syncthing |

What others do, read in their sources on 2026-12-23: [Grout](https://github.com/rommapp/grout) (RomM on muOS, Knulli and
others) and [Argosy](https://github.com/rommapp/argosy-launcher) (RomM on Android) pack all PSP folders of a disc code into one zip.
We send and read the same zip, so they see our PSP saves. Neither syncs a shared Dreamcast card. Grout asks people to switch
Flycast to one card a game, which Knulli forces. muOS leaves saves to Syncthing, file by file.

- **DS:** a `.dsv` is DraStic's and DeSmuME's format. A `.sav` from melonDS is left alone. If DraStic keeps its saves outside
  `ROMS/NDS` on an old card, the app says so and touches nothing.
- **PSP, where:** a game writes to `ms0:/PSP/SAVEDATA`, and PPSSPP's memory stick here is `ROMS/PSP`, so `PSP` is there twice.
  ROCKNIX's path patch names another folder, but PPSSPP doesn't write there. Seen with our PPSSPP on a PC
  ([check](../tools/cloud/check-psp-resume.py)) and in its source. Not yet confirmed on a handheld.
- **PSP:** the disc code is read from the game's ISO, CSO or PBP, once per file. Two saves are the same when names and contents are,
  so dates and packing don't matter. A folder is swapped whole: a cut leaves the old one, the new one or, until the app next runs, none.
  Never a mixture. A slot only one side has is never removed, so **a slot deleted inside a game can come back.** Data that a game
  installed, and homebrew without a disc code, stay out.
  After a cut in the middle of a game's own save, no PSP save syncs until PPSSPP has finished it, at the next start of any PSP game:
  half of it is new, and PPSSPP would write it over whatever had come from elsewhere.
- **Dreamcast:** sending the whole card would make two different games on two handhelds a conflict, and one of them would lose. So each
  save travels alone and is put on the card beside the others. The card is checked before and after: if it isn't
  exactly as expected, or is full, nothing is written and the app says why. The old save and the old card are both kept.
  Only the first card (A1) counts. Putting a save on it moves the resume point of other Dreamcast games to a slot, as
  playing one does.
- **Dreamcast with RomM is left out.** RomM keeps every save with one game, and nothing on the card says which game a save
  belongs to. A guess could hand one game's save to another. One card a game would solve it, but it changes how every card
  stores Dreamcast progress, needs a move of existing saves, and splits games on several discs. That is a decision of its own.

Checked on a PC: PSP and DS against a real RomM 5.5.2, also with a zip as Grout makes it. The Dreamcast code took turns with
[KallistiOS](https://github.com/KallistiOS/KallistiOS)'s own memory card code on the same cards, 480 random changes, and both always read the same.
No real game's save and no emulator was part of that.

## When it runs

By hand, and after a game if the person said yes. The hook first compares the save with the last agreed one, so a game
without new progress never turns Wi-Fi on. If both sides changed, the row says "1 TO CHOOSE" and nothing interrupts.

With the same yes, all saves are compared when Wi-Fi comes on for something else, such as the store or the radio.
Before going on with a game from another device, sync by hand. Forgetting it loses nothing, it only leads to the question.

## RomM

- **Signing in:** type the address, scan a QR code, say yes on the phone (RomM 5). No password on the handheld. Older
  servers use a pairing code made on their website. The token lies in the app's private folder, mode 0600.
- A redirect is never followed, so the token only reaches the address the person typed. An address on the internet
  without https is asked about. A certificate must be valid. One made at home is refused for now.
- **Saves** go to the slot `autosave`, as in [Grout](https://github.com/rommapp/grout) (MIT), so other
  handhelds with it see the same ones. Slots a person named are left alone. The clock goes to a slot of its own, `birdos-clock`.
- **Games** match by file name. A game that RomM doesn't have is listed, because its save stays only here.
- **Get games** shows the library by system. A download that stops goes on later. Size and hash are checked, then it
  gets its name. Several discs get one `.m3u`. The game's save comes along.
- RomM is AGPL. We speak its web interface and copied nothing.

## Own cloud

- Saves are plain files there, `birdOS/saves/GBA/Game.srm`, so a person can look at them, back them up or put one in by hand.
- **Nextcloud:** type the address, scan, allow. The handheld gets a password of its own, which "Sign out" ends and the
  person can take back on the website. **Others:** address, name and password, typed on the phone or here. On a home network without
  https the password travels readable, as with every such server.
- An unchanged file isn't read again: its ETag says so. A server without ETags is read each time.
- A new save is uploaded under another name and moved into place, so a cut upload never becomes somebody's save. If the file there changed
  meanwhile, the person is asked.
- Two games with one name in different folders stay on the handheld, because there both would be one file. One that has a place of its own (`Zelda.sfc@04552b55`, [SECOND_CARD](SECOND_CARD.md#saves)) goes along as `Zelda@04552b55.srm`, but not to RomM, which has one game of the name. `@was` copies stay.
- Between two devices that write in the same instant, plain WebDAV has no lock that all servers honor. The save that loses is still on its own
  handheld, and in "Older saves" there after the next sync.

## Tailscale

A row of its own under **Settings > Network**. Not a way to sync, but a road: with it on, the address of a server at home works
anywhere, in every app that uses Wi-Fi.

- **Connect**, scan, sign in on the phone. A person's own Headscale server works too. "Devices" lists who is there, and A tries the way to it.
- The daemon runs only while Wi-Fi is on (`on wifi`), so never in the menu or a game that doesn't use it. Off, it costs nothing.
- Nobody can reach into the handheld (`--shields-up`). Upstream's logs to its makers are not compiled in.
- "Whole home network" also reaches devices without Tailscale, through one that shares its network. It is off at first, because at home it is a detour.
- Upstream's own switches for small devices cut the program from 23 MB to 17.6 MB, 6.7 MB to download. In a container on a PC
  it held 30 MB of memory, and the first page came 1 to 6 s after the start. Its server there was Headscale 0.29. **Tailscale's own service was not
  tried**, because this build machine can't reach it.
- It needs the kernel module `tun`, which birdOS has today and must keep with Wi-Fi.
- Right after Wi-Fi comes on, our sync apps wait up to 10 s for their server, so a road that is still opening isn't an error.

## Syncthing

Two handhelds, or a handheld and a PC or phone, with no server between them. The other device must be on and running Syncthing at
that moment.

- **Add a device:** the handheld shows its code as a QR code, the other device adds it, and the handheld asks whether that
  one is yours. Devices on the same Wi-Fi are listed. Then it asks what the device is, unless it is a birdOS. One that only keeps a copy accepts the
  folder "birdOS saves". A second birdOS takes that by itself. One that games are played on shares its own folder of saves: [other systems](#other-systems).
- **Syncthing never touches birdOS's saves.** On its own it would replace them by date, also beside a game. It keeps a copy
  in step, `GBA/Game.srm`, in the app's private folder, and [the rules](#the-rules) stand between that copy and the real saves.
- When two devices changed one save, Syncthing picks one by date and puts the other aside as `sync-conflict`. The app shows that
  second version and asks. The file goes away only after the answer, and the save that lost is in "Older saves".
- The daemon runs for the job only and ends with it. It is not a background service as on other handhelds.
- Devices find each other through the Syncthing project's public servers, and may pass data through its relays, encrypted. These servers
  see a device code and an address, never saves. Crash and usage reports are off, and so are its own updates.
- The program is 31 MB, 13.5 MB to download. On a PC it held 29 MB of memory and answered 0.1 s after its start. A sync with
  nothing to do took about 1.6 s, nearly all of it waiting for news, because Syncthing has no word for "that was all".
- Tried between two and against a plain Syncthing on one machine. Its public servers and relays were not, because this build machine
  can't reach them.

### Two birdOS handhelds

The names of the folders with games don't matter. A save goes by the console and the game's file name, so `gba/Game.gba` on one and `Game Boy Advance/Game.gba` on the
other are one game, and so is one of two folders of a console (`snesna`, `sfc`). What has to be the same is **the game's file name**. Not covered: the same *zipped* Game Boy Color
game in the Game Boy folder on one and in the Color folder on the other. Each keeps its own save, and neither replaces the other. A loose `.gbc` file is always a Color game.

### Other systems

A device with another system reads its saves where its own emulators look, so it shares **that** folder, and birdOS finds its way in it
([sync_layouts.py](../tools/apps/sync/sync_layouts.py)). birdOS's own names stay as they are. Each such folder has its own copy here, its own record of what was last agreed and its own
questions. What comes from one device goes on to the others in the same run.

| Layout | A save there | Who, and where that is written down |
| --- | --- | --- |
| By emulator | `mGBA/Game.srm` | muOS `MUOS/save/file` ([its RetroArch settings](https://github.com/MustardOS/internal)), Onion `Saves/CurrentProfile/saves` ([settings](https://github.com/OnionUI/Onion)), [RetroArch's default](https://github.com/libretro/RetroArch/blob/master/config.def.h) on Android and PC |
| By console | `gba/Game.srm` | Knulli and Batocera `/userdata/saves` ([Knulli](https://knulli.org/configure/syncthing/), [Batocera](https://wiki.batocera.org/syncthing)) |
| Beside the game | `gba/Game.srm` next to `Game.gba` | ROCKNIX (`savefiles_in_content_dir` in its settings), [ArkOS](https://github.com/christianhaitian/arkos/wiki). Share the folder with the games |
| By console and emulator | `gba/mGBA/Game.srm` | RetroArch with both of its sort settings on |
| MinUI | `GBA/Game.gba.sav` | [MinUI](https://github.com/shauninman/MinUI) `Saves` |
| One folder | `Game.srm` | RetroArch with both off |

Read in these sources on 2026-12-27. A folder one level too high (`MUOS/save`) works too.

- **Only save files come here**, whatever else is in that folder: a list of what to leave out is in place before Syncthing first looks. So a shared folder of games costs nothing. The
  device may show the files left out as missing on this handheld.
- **The layout shows in the saves**, or in the folders and games when there is no save yet. If they show nothing, or two ways at once, the handheld asks once. "Devices" shows the answer and
  changes it, which starts the comparison over, so nothing is replaced without a question.
- **A new save goes where that device looks**: beside its other saves of the console, in the folder names it already has. Beside the game only if the game is there. If two games
  could be meant, it stays here.
- **A save travels only if the emulator on the other side can read it.** From the same emulator it always can. Between two emulators only a whole memory of the console's usual size counts, and only for the
  consoles where all of them write the same: Game Boy, Color, Advance, Super Nintendo, NES, PlayStation, Nintendo 64, PC Engine, Neo Geo Pocket, WonderSwan, Virtual Boy, Pokémon Mini, 32X.
  **A Mega Drive, Master System or Game Gear save needs the same emulator on both sides and a folder that names it**, so none goes to Knulli, ROCKNIX, ArkOS or MinUI.
  A save that doesn't fit is listed under "Not in step" with the reason, and is copied neither way. DS saves travel between DraStic and DraStic. PSP, Dreamcast, Sega CD and save states don't go to other systems.
- **A clock** goes only to the same emulator, as everywhere in birdOS.
- **Another emulator there:** if a game gets a second save from another emulator, the handheld asks and names it. The answer's place is the one used from then on. The first file is never deleted. If two
  differ from the start, one is offered, our own emulator's first, and the other stays as it is until it changes.
- **mGBA there, Gambatte here:** the save goes to the emulator that plays the game here. Once this card has a save of mGBA's for the game, it goes to that one.
- MinUI names a save after the game's whole file name. If the game is `Game.zip` here and `Game.gb` there, the first save sent from here isn't found there. After it was played there once, the handheld asks and uses the right place.
- Not covered: NextUI, whose names we couldn't settle from its source, and emulators outside RetroArch except DraStic.

Tried on one machine with the real Syncthing 2.2.0 on both sides, a folder like muOS's and one like ROCKNIX's: added, both ways, both changed, after a game, two folders at once, removed. No handheld with
another system was part of it, and no real save.

**The same gap elsewhere:** *Own cloud* reads and writes only its own folder `birdOS/saves` on the server, by our names. Another system that puts its saves on the same server isn't seen, and nothing of it is touched.
The *second card* is a backup that only birdOS reads, so nothing is missing there. Saves of an old system on a second card come in [another way](SECOND_CARD.md). *RomM* goes by the server's games, not by folders.

## For another way to connect

A store has `identity`, `attach`, `refresh`, `describe`, `get`, `get_clock`, `have` and `put`;
[sync_romm.py](../tools/apps/sync/sync_romm.py) is the example. The screens are in
[sync_screen.py](../tools/apps/sync/sync_screen.py). Work runs in a child process, so B answers at once,
and ending the child is as safe as a power cut. Each package carries its own copy of these files.

Several emulators ran against a real RomM 5.5.2 too, on a PC with made-up saves (2026-12-24).
A line cut while sending and while fetching a save, and during a game download, lost nothing against the same
server (2026-12-25): the next run finished the job. It found that a cut answer could pass for a whole, shorter one; fixed.

Tests: `./run-host-tests.sh sync`. One recipe, [build.sh](../tools/apps/sync/build.sh), makes every package.

## On a handheld

For Tailscale: a sign-in with Tailscale's own service, a sync over a phone's hotspot, its memory and the speed of a big download, and that
Wi-Fi off ends it.

For Syncthing: a sync with a phone on the same Wi-Fi and with one elsewhere, the seconds and memory of it, and that no `syncthing`
process is left after the app, after a game and after Wi-Fi off.

For Syncthing with [another system](#other-systems), best a real handheld with muOS, else a computer with a folder laid out like it (`file/mGBA/`, `file/Gambatte/`), with copies of saves:

1. Add it, pick "Games are played on it", share `MUOS/save` there, say yes here. No question about the layout, and "Devices" says "By emulator".
2. A Game Boy Advance game with a save on both sides asks once. Play it here, sync, load it there. Play it there, sync, load it here.
3. Nothing but save files is in the app's folder `with/`, and the first sync takes no longer because states lie beside the saves.
4. A Mega Drive game whose save lies in `file/PicoDrive/` comes as PicoDrive's here. One that doesn't fit is under "Not in step" with a reason, unchanged on both sides.
5. Play a game after which only the other device differs: its save arrives within the after-game run, Wi-Fi is off afterward, no `syncthing` process is left.
6. Stop syncing with it. Both sides keep their saves.

1. Time from A on the row to the first screen, and the memory of Python with it. Both are unmeasured.
2. First sync, sync with nothing to do, and one after a game: seconds, and that Wi-Fi is off afterward.
3. Start a game while the after-game sync runs: the game must not start later than without it.
4. Pull the power during a sync, ten times. Every save is the old or the new one, and "Older saves" has the old one.
5. Get a disc game of 500 MB or more, stop it with B, go on.
6. A DS, a PSP and a Dreamcast game: save, sync, change it on a second handheld, sync back, load. For Dreamcast also with a second
   game's save on the card, which must still load.
7. Play a game with a synced-in save and go on from its resume point.
8. A Game Boy game with a save in gambatte and another in mGBA: back up, bring both to a second handheld, load each with its emulator. Then
   with an mGBA save that is newer: the second handheld asks at the game's first start.
9. A Sega CD game with a resume point: bring in a newer save. The game starts from it, and the old point is in a slot.
