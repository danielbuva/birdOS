# Converter

Set on 2026-12-23: a very light app takes a card with any system on it, backs up all its data, flashes birdOS and
puts the data where it belongs by itself. It should make coming from another system as easy as possible, and
reversible. Later it should go from any system to any other.

**State, 2026-12-25:** [converter/](../converter) is an app for Mac, Windows and Linux that goes there and back, in its window or
from the command line. Tested with made-up cards of muOS, Knulli, ROCKNIX, Anbernic's own system, a plain computer card and birdOS:
as files on Linux, and as **images attached as drives** on macOS 15 and 27, Windows Server and Linux. **No real card was read or written**,
no password window was seen, and no handheld has started a converted card. MinUI and plorpOS have rows in the table and no
test. PaperPlane's own 0.2.0 image, given games as after its first start, went to birdOS and back on a 62 GB card file (2026-12-27). The page offers no birdOS to download yet (`offer.download` is empty), so the window says "coming soon" there and takes a file.
Nothing is published.

## Installing a published image (experimental, file tests only)

The window begins with **What goes on your card?** Choose a system or **Go back**, then choose
the card or a copy of it. Local image files work offline. The release link and required first-start
steps appear before installing. For ROCKNIX choose the memory type explicitly. The final screen
says that the write was checked. Starting the new system is still up to the handheld.

The command line also takes the original RG34XX SP archive from the publisher.
For [PaperPlane 0.2.0](https://github.com/PaperPlaneOS/paperplane/releases/tag/v0.2.0)
use the `rg34xx-sp` file. For all the releases with checksums below, you can choose a local archive
or a local unpacked `.img`. The installer checks the archive against the maker's SHA-256 and the
image against the SHA-256 derived from that exact verified archive. `-sha256` can add a check,
never replace one. The pins are in [release.go](../converter/release.go).
Before downloading, the window checks the card against the known unpacked size or the larger setup requirement.
The optional `get` command uses that same release and checks a cached file again.
With `-erase`, the command line warns before writing and lists the readable files
in the result. It saves neither a backup nor a report. An interrupted erase can
only start over. Its original directory may already be gone.

```sh
bird-converter get -to paperplane FOLDER
bird-converter preview -to paperplane CARD IMAGE OLD.birdbackup
bird-converter convert -to paperplane CARD IMAGE OLD.birdbackup
bird-converter back -keep CURRENT.birdbackup CARD OLD.birdbackup
bird-converter convert -erase -to paperplane CARD IMAGE     # nothing on the card is needed: no backup, no way back
```

Use `-to muos` for [muOS 2612 Supernova](https://github.com/MustardOS/release/releases/tag/2612_SUPERNOVA). Choose the RG34XX-SP `.img.xz` from the full release. Let it finish setting up on the handheld.

Use `-to knulli` for [Knulli Scarab](https://github.com/knulli-cfw/knulli-linux/releases/tag/20260511). The RG34XX SP image is a gzip archive. Knulli sets up SHARE at first start.

Use `-to rocknix-ddr3` for [ROCKNIX H700 DDR3](https://github.com/ROCKNIX/distribution/releases/tag/20261202). Use this only for a unit with LPDDR3.

Use `-to rocknix-ddr4` for [ROCKNIX H700 DDR4](https://github.com/ROCKNIX/distribution/releases/tag/20261202). Use this only for a unit with LPDDR4. Both variants need the [RG34XX SP device tree](https://rocknix.org/configure/h700-installation/) copied to `dtb.img` on ROCKNIX before the first start. The installer does that in
a private copy **after** checking both checksums when the first partition is FAT32
ROCKNIX and contains the documented SP device tree. The original file stays unchanged.
If the installer cannot locate it, the final screen gives the manual step. Follow that
instruction before trying to boot.

Use `-to baseos` for [BaseOS 1.7.2](https://github.com/pvaibhav/BaseOS/releases/tag/v1.7.2). Use the SP `.img.zip` and `get -to nextui FOLDER` for the separate [NextUI 6.15.0 package](https://github.com/LoveRetro/NextUI/releases/tag/v6.15.0). [First start expands BASEOS](https://github.com/pvaibhav/BaseOS/wiki/BaseOS-Install-Guide). Leave TF2 empty. Shut down at **ADD FRONTEND TO SD CARD**. Choose **BaseOS** again and
then **Already started BaseOS? Add NextUI**. Select the base ZIP or download it from NextUI.
The equivalent local commands are

```sh
bird-converter preview -to nextui CARD NEXTUI_BASE.zip BASEOS.birdbackup
bird-converter convert -to nextui CARD NEXTUI_BASE.zip BASEOS.birdbackup
```

The installer requires an expanded GPT partition 7 labeled BASEOS with `baseos.conf`.
It makes a separate backup, checks the official package, copies the outer archive,
leaves `MinUI.zip` zipped and keeps both README files. Let the handheld finish setting up
NextUI, shut down, and use the backup from **before BaseOS** for your games.
The installer refuses to add games while the root `MinUI.zip` update is still pending,
even if setup has already created `.system`.

For [Anbernic stock](https://win.anbernic.com/download/586.html), unpack the RG34XXSP English 16 GB release yourself.
Anbernic lists no checksum there. The installer cannot authenticate it or fetch it for you.
Keep RG34XXSP in the image name. Use `-to stock -no-checksum` only after checking where it came from.
An optional `-sha256` checks a local copy. The report records its SHA-256.

The image writer checks partitions against the card. PaperPlane's system partitions extend beyond the archive.
Beyond the image it clears only stale headers, including the old backup GPT. It checks those writes
and leaves the rest alone. Going back also clears conflicting GPT copies in gaps outside
the backed-up ranges, including an alternate left at the end of a shorter image.
Free space may still contain old bytes.

For PaperPlane, **Keep my games and saves** prepares FAT32 GAMES when there are files to
bring. The third entry must be unused and the other partitions must end by sector 4751360.
The installer writes both allocation tables, long names and the required directories, then
publishes type `0x0C` and an even number of sectors after read-back. With no files or `-fresh`,
PaperPlane makes GAMES itself on first start. `-fresh` still keeps a backup.

The [destination rows](../converter/layouts.tsv) follow the PaperPlane 0.2.0 games guide.
For example, GBA games go under `Roms/gba/`, art under `boxart/` beside the games and
battery saves under `Saves/gba/`. gpSP and mGBA are different. The existing `fits` and `only`
rules decide what can cross emulators. PaperPlane has no favorites or collections, so the
report lists their entries. `-same-build GB` (also a separate checkbox) applies only to a
known state layout with a single matching game. Use it only if the exact emulator build
and state format match. Known different cores remain excluded.

The planner also knows selected paths on initialized muOS, Knulli, ROCKNIX, NextUI and stock data
volumes. `TestLayoutPairs` compares all 42 ordered pairs on made-up cards. This tests file choices,
not first start or an emulator. New muOS Pickles saves have a CRC and length sidecar.
A missing or mismatched source checksum keeps that save in the backup. NextUI uses a named
Favorites collection. EmulationStation lists use relative game and image paths.
The installer accepts true/false and 1/0 favorite flags and reports an unknown flag by game.
The installer reads explicit console and game emulator choices on Knulli and ROCKNIX.
The original save rule in [plan.go](../converter/plan.go) uses the destination emulator.
Equal saves need one copy. If saves differ, the matching emulator's copies must agree.
Otherwise they stay in the backup. An automatic setting cannot settle a tie.

For these five systems, install the published image first. Keep the original backup.
After first start, shut down from the handheld menu and reconnect the card. For BaseOS
finish installing NextUI first. The second pass checks for a matching, initialized
games partition. In the window choose **Bring files after first start**, select the card,
choose the original backup by date and system, and review the file list. This operation
always saves the initialized card. It can add files on FAT32 and exFAT. For ext4, install
`e2fsck` and `debugfs` from e2fsprogs on the computer's PATH. The installer checks a
temporary copy of the used space with `e2fsck -fn`, adds the files to the copy, checks
it again, reads every new file and writes the changed ranges. Neither tool is given the
card. Allow temporary space for the used partition data and two copies of the incoming
files. An unsupported layout or a missing tool stops the transfer before the card changes.

```sh
bird-converter preview-carry -to muos CARD OLD.birdbackup INITIALIZED.birdbackup
bird-converter carry -to muos CARD OLD.birdbackup INITIALIZED.birdbackup
```

Use the same targets as above. The second pass verifies the original backup and makes
and verifies another backup of the initialized card. A retry needs both. Go back with
INITIALIZED to undo the transfer alone or OLD to undo the installation. The transfer
keeps existing games and saves. A different game using the same path stops the transfer.
The preview names the lists that can gain entries. Recognized EmulationStation game lists,
RetroArch favorites and plain path lists keep the existing entries and labels. The installer
leaves unrecognized lists alone and reports the incoming entries it cannot add.
The report beside INITIALIZED lists what remains in OLD and why.

Before the first card write the installer records the verified backup's ID and path in the computer's user
configuration folder under `birdOS Installer/backups`. A half-written card names the exact backup.
A finished foreign image has no birdOS note. `look` suggests backups by loader bytes and card size.
Identical cards can match, so check the system and date and choose the file yourself.
If first start changed the loader, look under **Other backups on this computer**.
Those entries are never selected automatically. Keep both the backup and this computer's records. Moving a file needs manual selection.

## One installer (2026-12-26, tried with made-up cards)

Choosing **birdOS** in the installer opens "Which birdOS is yours?".
Choosing stays on the website, so it works on a phone. The link holds every choice, so no server keeps anything.

| From the website to the installer | State |
| --- | --- |
| A code to type: 3 letters for a preset, 5 with a look, 2 more for each further choice ([rules](../configurator/README.md#short-codes)) | Works. The same card as the page makes, byte for byte |
| The link, pasted | Works |
| The installer opens the website, whose last button leads back to it (`#installer=PORT`) | Works with a stand-in for the page |
| The code in the program's own name, `birdOS Installer 21BN-3` | Works on Mac (the seal stays valid), Windows and Linux. The page would have to rename the download |

A shorter code of one length for every build would need a server that stores builds. That means upkeep, an expiry and a page that knows what people chose.

- **Start fresh** brings nothing. The card is saved first, unless the person ticks **Nothing on this card is needed** (dani, 2026-12-26). Then nothing is read or kept, no free space is needed beyond unpacking, and there is no way back. If that run is cut off, the first sector says `backup none`: the window offers to start again. Keeping games and saves always makes the backup. New cards and blank ones without a file system work the same way. A blank one that is saved is read whole, because the program can't know that nothing is on it.
- When the build lacks a part that the card's games need, the window offers to add it.
- **Two cards**, the old one kept and a new one written, isn't built. With one reader: save the old card into the file, change cards, write the new one. Games on a card in slot TF2 stay where they are.

## What a person does

1. Opens the app. Its window is a page in their own browser. Nothing is installed. The card shows up by itself.
2. Chooses the card and gives the computer's password once. Sees which system it has, how many games, saves, songs and lists come
   along, which saves don't, and why.
3. Answers a question only where the card can't: which console an unknown folder is for, and whether a console's saves
   came from the emulator birdOS uses.
4. Presses **Back up and convert**. The app fetches birdOS from the release page with the emulators the games need, or takes a birdOS file
   the person already has. If that file lacks an emulator, the window says which, and how many games it is for.
5. Later puts the card in again and presses **Go back**. The birdOS card is saved first.

**Stop** works at every step. Until the writing starts it leaves the card as it was. After that the card is half done, and choosing it again
offers both ways. The page can be closed: the work goes on, and the result waits for the next look. The app ends five minutes
after its page was closed, or half a day when nobody has seen the result.

## The order that keeps it safe

| Step | If it stops here |
| --- | --- |
| Look, plan, check that both the backup and the new card have room | Nothing happened |
| Back up into one file, then read the whole file again | The card was only read. The unfinished file is removed |
| Replace the card's first sector by a note naming the backup | The card is known as half converted. No computer takes it for a whole one |
| Write the loader, BIRD, and a new BIRD-DATA with everything in it, from the image and the backup | The same: running it again finishes, going back restores |
| Read the card back and compare | The same |
| Write the partition table | Done |

Going back when the backup is not the card's own, or without saving what is on a birdOS card, has to be asked for (`-other`, `-drop`).
The window never does the first without saving, and remembers which file holds what a half-done card held before.
A half-written card needs exactly the backup it names.

After the backup nothing is read from the card any more, so no cut can lose anything. Going back uses the same steps.
The test tears a write in half at the start, in the middle and at the end of both ways, then finishes or goes back.

**The backup** holds every byte in use: loaders, partition tables, whole volumes the app can't read, and the used
blocks of FAT, exFAT and ext4. Free space is left out, so a deleted file can't be recovered from it. A damaged volume, or one that
was not shut down, is kept whole. An ext4 volume with an open journal is backed up, but its files aren't used until the
handheld has shut down properly once. Each piece has its own SHA-256. Program and format: `backup.go`.

**BIRD-DATA is made by the app itself**, never by the computer's exFAT or FAT driver, so macOS never writes BIRD. Every file lies in one piece.

## A real card

No real card is read or written until the owner names that exact card.

```sh
bird-converter cards                                  # every drive, and why it can't be the card
bird-converter look disk8                             # only reads, prints a name such as disk8-2f5d170a
bird-converter get [-part koreader] FOLDER            # birdOS from its page
bird-converter convert disk8-2f5d170a birdos.img.gz muos.birdbackup
bird-converter look disk8                             # after the card was taken out and put in again
bird-converter back [-report muos.txt] disk8-d6998c4f muos.birdbackup [birdos.birdbackup]   # -drop: without the last file
bird-converter compare disk8 muos.birdbackup          # the same comparison, any time later
```

- **The right drive.** It has to be a whole physical drive with a removable medium, 1 GB to 2 TB, without a Mac volume, and not part of
  the computer. a 2 TB drive "blue" sits in the built-in card slot, so "removable" alone is not enough: its Mac volume rules it out.
- **The right card.** Writing takes the longer name from the look. It changes with the drive number, the reader, the size, the first
  megabyte and the backup the card belongs to. A swapped card, or one written since, needs another look. The window keeps the card open
  from the look to the end, and compares that name again before it writes.

| | Password | Keeping the system out |
| --- | --- | --- |
| Mac | `authopen` hands over this one open drive | All volumes unmounted, never by force. Ejected before the drive is closed, because macOS would mount BIRD and damage it |
| Linux | `pkexec` starts a second copy that opens this one drive and passes it on | Unmounted, then opened so that nothing else can mount it |
| Windows | The administrator prompt starts a second copy that locks and opens this one drive and passes it on | Volumes locked and dismounted, ejected at the end |

- Before a conversion the computer has already mounted the card and may have added hidden files, so the backup is the
  reference, not the image it was flashed from. To compare without that, use `-report`.
- A card that got a system's image but was never started counts as full: nothing says that the space behind the last
  partition is empty, so all of it is saved. Start the system once first.
- If the computer offers to initialize or format a card, the answer is **no**. The window says so.

**Time and space.** Both follow the space in use on the old card (U), not its size. Converting reads U and writes birdOS and what moves.
Going back writes U and reads it three times: check, file by file, and every byte. With 80 MB/s reading and 40 MB/s writing, **assumed, not
measured**, that is about 7 minutes for 5 GB and 13 for 10 GB, there and back together. The program prints the real speeds.
The backup needs at most U. A volume in a format we can't read counts whole. An image is unpacked first and needs its own size.

## Where things go

[layouts.tsv](../converter/layouts.tsv) says how to recognize a system and where it keeps things. A new system
is a few rows there. Folder names come from `bird-library-index.py`, the list the handheld uses, through `names.py`;
a test fails when they differ. The rules for longer names (`Nintendo - Game Boy`) are those of its `system_for`, compared name by name.
A card formatted without a partition table is read as well.

| On the old card | On birdOS |
| --- | --- |
| Games, with folders, pictures, manuals and `gamelist.xml` beside them | `ROMS/SYSTEM/`, same names. An unknown folder is placed by its files when only one console uses their ending, else asked. `RetroPie`, `batocera` and `Games` folders, and console folders at the top of any card, count too |
| Box art kept elsewhere (muOS) | `ROMS/SYSTEM/images/`, where the [scraper](SCRAPER.md) finds it, next to the game of that name |
| BIOS, screenshots, port files | `ROMS/bios`, `ROMS/screenshots`, `ROMS/Ports`. Ports are copied, not checked |
| Battery saves | `Saves/<core>_p2/`, by the rules of [import_os_saves.py](DATA_V1.md#saves-from-muos-knulli-or-rocknix): one game of that name, same emulator or [a file that any emulator reads](DATA_V1.md#when-nobody-says-which-emulator-it-was). Only for the rest does the app ask |
| Favorites (Knulli, ROCKNIX, RetroArch, muOS items outside a collection) | `Bird/state/favorites.txt` |
| Collections (muOS, Knulli, ROCKNIX, MinUI) | `Bird/state/collections/NAME.txt`, the same form as favorites ([collections](COLLECTIONS.md)) |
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
   exists only once while it is changed, so it needs the owner's decision and its own power-cut tests.

## What it is made of

One Go program of about 9 MB that needs nothing else, built for all three systems from one computer with Go and the BSD-licensed readers for [XZ](https://github.com/ulikunitz/xz), for compressed releases, and [zstd](https://github.com/klauspost/compress), for birdOS's own [packed small files](BIRD_PACK.md). It has
its own small readers for FAT, exFAT and ext4, because macOS and Windows can't open ext4. The window answers only
on this computer and only to the link it opened. It fetches images from the respective release pages and sends nothing about the card or the person.
The FAT32 data writer shares its file tree with exFAT. `TestMakeFAT32` also checks a made-up volume
using `fsck.fat` and mtools when installed.
The page's side of that is `catalog.json` and `card/card.json`; `BIRD_PAGE` points to another address for a test.

`converter/package.py OUT VERSION` makes the four files people would download: a Mac app for both kinds of Mac, a Windows program, and Linux for
Intel and ARM, 3 to 9 MB each. The Mac app has to be made on a Mac, which can seal it. None is signed with a paid certificate, so at the first start:

- **Mac:** "Apple could not verify ...". System Settings > Privacy & Security > Open Anyway.
- **Windows:** "Windows protected your PC". More info > Run anyway.
- **Linux:** none, but the file has to stay executable. The window needs `pkexec`, which desktops have.

The Python prototype in [tools/migration](../tools/migration/README.md) came first. It needs Linux tools and unpacks
cards to folders, so it can't be this app. It still knows things this one doesn't, such as recent games and muOS's checksums for saves.
Move those over, then remove it.

## Order from here

1. **One real card**, there and back, that the owner names: Mac first, then Windows and Linux. It shows the password window, the eject and the speed.
2. **Start a converted card** on a handheld, with games, a save and favorites.
3. **The download**: goes live with the release, by `offer.download` on the page.
4. **Images of real cards of other systems.** The layouts come from documentation and other projects' code. Deferred by the owner on 2026-12-23.
5. **Second card**, then two-card handhelds: both cards in, one out.
6. **Any system to any other.** The plan is already neutral about where things come from. A target needs its own rows and a way to
   write its lists, its save names and its file system. First candidate: taking new birdOS saves along when going back.

Questions only the owner can answer: whether **in place** may exist, and whether to pay for signing (Apple 99 US dollars a year, and a Windows
certificate). Without it the first start needs the steps above.

## Test

`python3 kernel/rocknix/tests/test-converter.py` makes the cards with mke2fs, mkfs.fat, mtools and FATtools, converts them
and compares every file with an independent reader, `fsck.exfat`, `bird-fat-check` and `bird-grow`. Then it goes back
and compares every used byte. About four minutes; it needs Go.

`check-mac.sh`, `check-linux.sh` and `check-windows.ps1` in `converter/` do the same with images attached as drives and never name a drive they did not attach.
The [workflow](../.github/workflows/converter.yml), started by hand, runs all three on rented computers. `BIRD_TEST_IMAGES=1` lets attached
images count as cards.

Sources for the layouts: [muOS folders](https://muos.dev/help/structure) and [artwork](https://muos.dev/help/artwork),
[muOS collections](https://gist.github.com/wjkoh/5f6f0745468b2061a92ce35a2d76a74a),
[Anbernic's system](https://github.com/rommapp/grout/pull/268) and [its partitions](https://nelsonslog.wordpress.com/2024/11/08/anbernic-default-os/),
and the pinned references in the [prototype's table](../tools/migration/README.md#read-only-source-evidence).
