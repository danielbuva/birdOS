# Converter

dani, 2026-12-23: "you download the ultra lightweight app, insert your card that already has any OS on it, back ups
all data, flashes birdOS, then automatically and smartly places your data in the appropriate location ... basically
remove as much friction as possible when coming from other oses and even make it reversible. and eventual vision as a
universal tool from any os to another."

**State, 2026-12-24:** [converter/](../converter) does the whole path, there and back. On Linux it was tested with made-up cards of
muOS, Knulli, ROCKNIX, Anbernic's own system, a plain computer card and birdOS. On dani's Mac (macOS 27.2) four of them passed as **images
attached as drives**. The code for real cards on a Mac is there, from the command line only. **No real card of any system was read or
written**, and no handheld has started a converted card. Linux and Windows refuse real cards. MinUI, PaperPlane and plorpOS have
rows in the table and no test.

## What a person does

1. Opens the program. Its window is a page in their own browser. Nothing is installed.
2. Picks the card and sees what is on it: which system, how many games, saves, songs and lists come along, and what
   stays only in the backup and why.
3. Answers a question only where the card can't: which console an unknown folder is for, and whether a console's saves
   came from the emulator birdOS uses.
4. Presses **Back up and convert**. Later, **Go back to my old system** does the opposite, and first saves the birdOS card too.

## The order that keeps it safe

| Step | If it stops here |
| --- | --- |
| Look, plan, check that both the backup and the new card have room | Nothing happened |
| Back up into one file, then read the whole file again | The card was only read. The unfinished file is removed |
| Replace the card's first sector by a note naming the backup | The card is known as half converted. No computer takes it for a whole one |
| Write the loader, BIRD, and a new BIRD-DATA with everything in it, from the image and the backup | The same: running it again finishes, going back restores |
| Read the card back and compare | The same |
| Write the partition table | Done |

After the backup nothing is read from the card any more, so no cut can lose anything. Going back uses the same steps.
The test tears a write in half at the start, in the middle and at the end of both ways, then finishes or goes back.

**The backup** holds every byte in use: loaders, partition tables, whole volumes the app can't read, and the used
blocks of FAT, exFAT and ext4. Free space is left out, so a deleted file can't be recovered from it. A damaged volume, or one that
was not shut down, is kept whole. An ext4 volume with an open journal is backed up, but its files aren't used until the
handheld has shut down properly once. Each piece has its own SHA-256. Program and format: `backup.go`.

**BIRD-DATA is made by the app itself**, never by the computer's exFAT or FAT driver, so macOS never writes BIRD. Every file lies in one piece.

## A real card on a Mac

No real card is read or written until dani names that exact card.

```sh
bird-converter cards                                  # every drive, and why it can't be the card
bird-converter look disk8                             # only reads, prints a name such as disk8-2f5d170a
bird-converter convert disk8-2f5d170a birdos.img.gz muos.birdbackup
bird-converter look disk8                             # after the card was taken out and put in again
bird-converter back -report muos.txt disk8-d6998c4f muos.birdbackup
bird-converter compare disk8 muos.birdbackup          # the same comparison, any time later
```

- **The right drive.** It has to be a whole physical drive with a removable medium, 1 GB to 2 TB, without a Mac volume, and not part of
  the computer. dani's 2 TB drive "blue" sits in the built-in card slot, so "removable" alone is not enough: its Mac volume rules it out.
- **The right card.** Writing takes the longer name from the look. It changes with the drive number, the reader, the size, the first
  megabyte and the backup the card belongs to. A swapped card, or one written since, needs another look.
- **Access.** macOS asks for an administrator password and hands over this one open drive (`authopen`), probably at each command. Not tried yet.
- **macOS keeps out.** All volumes are unmounted first, never by force. After writing the card is ejected before the drive
  is closed, because macOS would mount BIRD and damage it. Before a conversion macOS has already mounted the card
  and may have added hidden files, so the backup is the reference, not the image it was flashed from. To compare without that, use `-report`.
- If macOS offers to initialize a half converted card, choose **Ignore**.

**Time and space.** Both follow the space in use on the old card (U), not its size. Converting reads U and writes birdOS and what moves.
Going back writes U and reads it three times: check, file by file, and every byte. With 80 MB/s reading and 40 MB/s writing, **assumed, not
measured**, that is about 7 minutes for 5 GB and 13 for 10 GB, there and back together. The program prints the real speeds.
The backup needs at most U. A volume in a format we can't read counts whole.

## Where things go

[layouts.tsv](../converter/layouts.tsv) says how to recognise a system and where it keeps things. A new system
is a few rows there. Folder names come from `bird-library-index.py`, the list the handheld uses, through `names.py`;
a test fails when they differ. The rules for longer names (`Nintendo - Game Boy`) are those of its `system_for`, compared name by name.
A card formatted without a partition table is read as well.

| On the old card | On birdOS |
| --- | --- |
| Games, with folders, pictures, manuals and `gamelist.xml` beside them | `ROMS/SYSTEM/`, same names. An unknown folder is placed by its files when only one console uses their ending, else asked. `RetroPie`, `batocera` and `Games` folders, and console folders at the top of any card, count too |
| Box art kept elsewhere (muOS) | `ROMS/SYSTEM/images/`, where the [scraper](SCRAPER.md) finds it, next to the game of that name |
| BIOS, screenshots, port files | `ROMS/bios`, `ROMS/screenshots`, `ROMS/Ports`. Ports are copied, not checked |
| Battery saves | `Saves/<core>_p2/`, by the rules of [import_os_saves.py](DATA_V1.md#saves-from-muos-knulli-or-rocknix): one game of that name, same emulator |
| Favorites (Knulli, ROCKNIX, RetroArch, muOS items outside a collection) | `Bird/state/favorites.txt` |
| Collections (muOS, Knulli, ROCKNIX, MinUI) | `Bird/state/collections/NAME.txt`, the same form as favorites. **The menu doesn't show them yet** |
| Music, audiobooks, books, films, photos | `MEDIA/`, albums stay folders. Playlists are corrected where their songs moved |
| Another birdOS card | Same places. Saves of games that [share a name](SECOND_CARD.md#saves) (`@...`, `Saves/.games`) go over unchanged |
| Save states, settings, themes, apps of the old system | Only in the backup. States need the exact same emulator build, and the rest is made for that system |

Nothing disappears silently: `BACKUP.txt` beside the backup lists every file that stayed behind and why, then where
each one went. Files that computers leave on cards (`.DS_Store`, `Thumbs.db`) are counted, not listed. Two different files for one
place: the first stays, the other is listed.

## When there is no room for the backup

The app says so before anything happens. The answers, best first:

1. **A second card.** The old card stays as it is and is the backup itself. Not built: it is the same path with two cards.
2. **Another drive** for the backup file. Works today.
3. **In place** (proposal). The games never leave the card: only what gets overwritten is saved, and the new volume points
   at the games where they already lie. That would turn hours into minutes on a full 256 GB card. But then most of the old card
   exists only once while it is changed, so it needs dani's decision and its own power-cut tests.

## What it is made of

One Go program of 7 to 8 MB that needs nothing else, built for all three systems from one computer with the standard library only. It has
its own small readers for FAT, exFAT and ext4, because macOS and Windows can't open ext4. The window answers only
on this computer and only to the link it opened. It sends nothing anywhere.

The Python prototype in [tools/migration](../tools/migration/README.md) came first. It needs Linux tools and unpacks
cards to folders, so it can't be this app. It still knows things this one doesn't, such as recent games and muOS's checksums for saves.
Move those over, then remove it.

## Order from here

1. **Real cards of other systems, as images.** The layouts come from documentation and other projects' code. One image of each system will show what is wrong. Deferred by dani on 2026-12-23.
2. **Start a converted card** on A, with games, a save and favorites.
3. **Collections in the menu.** The files are there.
4. **Real cards.** First dani's spare card on the Mac, during the firmware benchmark. Then in the window too, with UDisks on Linux and
   an administrator prompt on Windows.
5. **The download.** The app fetches the signed birdOS image, or takes one made in the [configurator](CHOICES.md). Today only a SHA-256
   given by hand is checked.
6. **Second card**, then two-card handhelds: both cards in, one out.
7. **Any system to any other.** The plan is already neutral about where things come from. A target needs its own rows and a way to
   write its lists, its save names and its file system. First candidate: taking new birdOS saves along when going back.

Questions only dani can answer, when it gets there: whether **in place** may exist, and whether to pay for signing. Without
Apple's (99 US dollars a year) and a Windows certificate, both systems warn people before the first start.

## Test

`python3 kernel/rocknix/tests/test-converter.py` makes the cards with mke2fs, mkfs.fat, mtools and FATtools, converts them
and compares every file with an independent reader, `fsck.exfat`, `bird-fat-check` and `bird-grow`. Then it goes back
and compares every used byte. About two minutes; it needs Go.

`converter/check-mac.sh PROGRAM FOLDER` does the same on a Mac with images attached as drives. It never names a drive it did not attach.

Sources for the layouts: [muOS folders](https://muos.dev/help/structure) and [artwork](https://muos.dev/help/artwork),
[muOS collections](https://gist.github.com/wjkoh/5f6f0745468b2061a92ce35a2d76a74a),
[Anbernic's system](https://github.com/rommapp/grout/pull/268) and [its partitions](https://nelsonslog.wordpress.com/2024/11/08/anbernic-default-os/),
and the pinned references in the [prototype's table](../tools/migration/README.md#read-only-source-evidence).
