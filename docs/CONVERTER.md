# birdOS Installer

**2026-12-27 · Experimental · RG34XX SP, one card in TF1.** The [installer](../converter)
can replace any system with one of the seven below and put the saved card back.
Games, saves, states, box art and lists need a known layout on both sides.
All 42 directions between different systems have file tests. **No handheld has
started a card made by these changes.** Keep the backups until you have checked
your games and progress on the handheld.

## Which system to install

Open the installer on Mac, Windows or Linux. Its window runs in your browser on
this computer. At **What goes on your card?** choose the destination, then select
the card or a copy of it. Choose an image from your computer or use the offered
download. Check the release, card size, backup location and list of files before
pressing **Back up and install**. See [Going back](#going-back) for restoration.

| Destination and official release | Command-line target and input | When to bring files |
| --- | --- | --- |
| [birdOS](../site/catalog.json) | `birdos` (default), local `.img` or `.img.gz` | Choose **Keep my games and saves** during installation |
| [PaperPlane 0.2.0](https://github.com/PaperPlaneOS/paperplane/releases/tag/v0.2.0) | `paperplane`, RG34XX SP `.img.xz` | During installation, or after PaperPlane creates GAMES |
| [muOS 2612 Supernova](https://github.com/MustardOS/release/releases/tag/2612_SUPERNOVA) | `muos`, full RG34XX-SP `.img.xz` | After first start. Select the emulator named in each Pickles save path on the handheld |
| [Knulli Scarab](https://github.com/knulli-cfw/knulli-linux/releases/tag/20260511) | `knulli`, SP `.img.gz` | After Knulli sets up SHARE |
| [ROCKNIX H700](https://github.com/ROCKNIX/distribution/releases/tag/20261202) | `rocknix-ddr3` or `rocknix-ddr4`, `.img.gz` | Check the memory type and device tree before first start. Bring files after setup |
| [BaseOS 1.7.2](https://github.com/pvaibhav/BaseOS/releases/tag/v1.7.2) with [NextUI 6.15.0](https://github.com/LoveRetro/NextUI/releases/tag/v6.15.0) | `baseos`, SP `.img.zip`, then `nextui`, base ZIP | After both setup steps [below](#baseos-with-nextui) |
| [Anbernic stock](https://win.anbernic.com/download/586.html) | `stock`, unpacked English 16 GB RG34XXSP `.img` | After first start, if a supported data partition is present |

Local files work offline. For each pinned release with a published checksum,
the installer checks the archive against the maker's SHA-256. An unpacked
`.img` is also accepted. Its required SHA-256 comes from the exact verified
archive. [release.go](../converter/release.go) ties each download to the official
release page, device and version. It checks cached files too. `-sha256` adds a
check and cannot override a pin. The window checks known minimum card sizes
before downloading. No other project's image is part of birdOS.

**Anbernic gives no checksum** on that page. The installer cannot authenticate
the image and offers no automatic download. Unpack it yourself, keep RG34XXSP
in the file name and acknowledge the warning in the window or with
`-no-checksum`. The report records the local SHA-256.

**birdOS** still has no download in the page's `offer.download`. Use a local
file for now. The command line accepts its checksum with `-sha256`. The
[“Which birdOS is yours?” choices](#choosing-a-birdos-build)
also work with a test release page.

## Install and bring files

`CARD` below can be a made-up card image. Keep all backup and image files on
the computer or another drive. The command line prints the plan as JSON.
`preview` leaves the card alone. `get` is optional if you have the file.

```sh
bird-converter look CARD
bird-converter get -to paperplane FOLDER
bird-converter preview -to paperplane CARD IMAGE OLD.birdbackup
bird-converter convert -to paperplane CARD IMAGE OLD.birdbackup
```

**Start fresh** (`-fresh`) installs the system alone and still saves the old card.
Only tick **Nothing on this card is needed** if you accept losing everything
on it. The equivalent command is `bird-converter convert -erase -to paperplane CARD IMAGE`.
It warns and lists readable files in the result. It makes no backup, writes no
report and provides no way back. A cut during this operation leaves a mark saying
`backup none`. Start again. The original directory may already be gone.

### PaperPlane

The 956,301,312-byte image has partitions 2 and 4 extending past its end.
Partition bounds are checked against the card. When files can move, entry 3
must be empty and the other partitions must end by sector 4751360. The installer
prepares FAT32 **GAMES** there, with two allocation tables, an even sector count,
type `0x0C` and the folders `Roms`, `Saves`, `States`, `Bios`, `Screenshots`,
`Update` and `PaperPlane/logs`. It publishes entry 3 after read-back. With
no files to move it leaves the entry empty for first start. A later transfer
refuses an odd length or type `0xDA`. Detection works without `settings.txt`.

### ROCKNIX

Choose LPDDR3 or LPDDR4 to match the handheld. Before booting, check the
[device tree instructions](https://rocknix.org/configure/h700-installation/).
On a FAT32 first partition labeled ROCKNIX the installer can put
`device_trees/sun50i-h700-anbernic-rg34xx-sp.dtb` at the root as `dtb.img`.
It does this in a private copy after the checksums match. It leaves your
download alone. If the final screen asks you to copy the tree, do this before
starting the handheld.

### BaseOS with NextUI

1. Install BaseOS. Keep the original backup. Leave TF2 empty and
   [start BaseOS](https://github.com/pvaibhav/BaseOS/wiki/BaseOS-Install-Guide)
   so it expands BASEOS. Shut down at **ADD FRONTEND TO SD CARD**.
2. Choose **BaseOS with NextUI** again and then **Already started BaseOS? Add NextUI**.
   Choose the NextUI base ZIP or download it. The installer checks for expanded
   GPT partition 7 labeled BASEOS with `baseos.conf`. It backs up BaseOS, adds
   the outer package contents and leaves `MinUI.zip` zipped. It keeps both
   README files if their names collide.
3. Let NextUI set itself up on the handheld. If it shuts down, turn it on again.
   Shut down from the menu. Bring files from **the backup made before BaseOS**.
   The installer refuses a transfer while the root `MinUI.zip` is still
   [waiting for extraction](https://github.com/LoveRetro/NextUI/blob/v6.15.0/workspace/h700/install/boot.sh),
   even when `.system` already exists.

The second step also works from the command line.

```sh
bird-converter get -to nextui FOLDER
bird-converter preview -to nextui CARD NEXTUI_BASE.zip BASEOS.birdbackup
bird-converter convert -to nextui CARD NEXTUI_BASE.zip BASEOS.birdbackup
```

### After first start

For muOS, Knulli, ROCKNIX, NextUI and stock the first write installs the system.
Keep the original backup. When setup has finished, shut down from the handheld
menu and reconnect the card. Choose **Bring files after first start**, choose
the card, select the original backup by system and date, and review the plan.
The installer checks for a separate, clean data partition with a games folder.

```sh
bird-converter preview-carry -to muos CARD OLD.birdbackup INITIALIZED.birdbackup
bird-converter carry -to muos CARD OLD.birdbackup INITIALIZED.birdbackup
```

Use `-to rocknix` for either memory type here and `-to baseos` after NextUI
has started. The second pass verifies OLD and makes and verifies a separate
backup of the initialized card. A retry needs both. To undo just this transfer,
restore INITIALIZED. To undo the entire installation, restore OLD.

The installer adds files on FAT32 and exFAT without reformatting. For ext4
it needs `e2fsck` and `debugfs` from e2fsprogs on the computer's PATH. Both
run only on a private temporary file. The installer checks the copy with
`e2fsck -fn` before and after the additions, reads each new file and writes
the changed ranges. Allow temporary space for the used partition data and two
copies of the incoming files. A missing tool, an unsupported layout or a full
partition stops the transfer before it changes the card.

### Keep the old card and use a new one

For birdOS there is a third choice beside keeping the games and starting fresh:
**Use a new card**. The old card is only read and stays as it is, so no backup
the size of the card is made. It works with one card reader.

1. With the old card in, the plan shows what moves, the space the copy needs on
   the computer and the smallest new card that holds it all.
2. The files that move, and the lists needed to find them, are copied into one
   `.birdmove` file. It is read back and the same plan is made from it alone.
3. The old card comes out, the new one goes in. The installer refuses the old card,
   also when a computer or handheld changed it since: it goes by the numbers its
   file systems were made with and by the files that moved. A card with the same
   numbers passes only if it has no files of anyone's where those files were, so
   the old card is known also after its folders were renamed or deleted. When in
   doubt it asks for another card. It refuses a card that is too small, and lists
   what is on the new one. Nothing is written until **Erase everything on this
   card** is ticked.
4. birdOS and the files are written and checked. Only then is the copy deleted.

If writing is cut off, choose the new card again. The copy is still there, also
after the installer was closed: the first page offers it. A `.birdmove` file
can't put a card back, and the installer refuses it as a backup.

```sh
bird-converter move-off OLD_CARD IMAGE FILE.birdmove
bird-converter move-on -erase NEW_CARD FILE.birdmove
```

## Where things go

[layouts.tsv](../converter/layouts.tsv) contains the recognition and input rules.
Its `console` and `to-*` rows specify known output folders, extensions and
emulators. There are output rows for 27 consoles on PaperPlane, 33 each on
Knulli and ROCKNIX, 14 on stock and 7 each on muOS and NextUI. A known game
folder does not guarantee that a save or state can move.
[names.py](../converter/names.py) gets console IDs and the `fits`
and `only` save rules from the handheld's tables. Unknown cards can still supply
files under known folders, including a FAT or exFAT card without a partition table.
Use the folder question or `-folder NAME=SYSTEM` to identify an ambiguous folder.

| Destination | Example Game Boy game and battery save | Art and lists |
| --- | --- | --- |
| birdOS | `ROMS/GB/Game.gb`, `Saves/gambatte_p2/GB/Game.gb/Game.srm` | Pictures beside games or in `images`, favorites and collections in `Bird/state` |
| PaperPlane | `Roms/gb/Game.gb`, `Saves/gb/Game.srm` | `boxart/Game.png` beside the game. No favorites or collections |
| muOS | `ROMS/GB/Game.gb`, `MUOS/pickles/sram/gambatte/GB/Game.srm` and `.sum` | Catalog box art and `MUOS/info/collection` entries |
| Knulli | `roms/gb/Game.gb`, `saves/gb/Game.srm` | `images/Game-image.png`, EmulationStation game lists and collections |
| ROCKNIX | `roms/gb/Game.gb`, `roms/gb/Game.srm` | `images/Game-image.png`, EmulationStation game lists and collections |
| NextUI | `Roms/Game Boy (GB)/Game.gb`, `Saves/GB/Game.gb.sav` | PNG in `.media`, `Collections/Favorites.txt` and named collections |
| Stock | `Roms/GB/Game.gb`, `saves_RA/Roms/GB/Game.srm` | `Imgs/Game.png` and RetroArch favorites if the known `lists` folder exists |

- **Saves.** Match a single game. The [existing rule](../converter/plan.go)
  accepts a portable format or the destination emulator. PaperPlane uses gpSP
  for GBA and birdOS uses mGBA. The planner checks the [format rules](DATA_V1.md#when-nobody-says-which-emulator-it-was)
  before moving a save between them. A missing source emulator can prompt for
  confirmation (`-same GB`). This cannot override a known incompatibility.
  Knulli and ROCKNIX settings can specify a console default and a different
  emulator per game. On muOS the installer checks Pickles CRC and length
  sidecars and makes a new sidecar for each exported save.
- **Two saves for one game.** Equal files need one copy. If they differ,
  the destination emulator's copies must exist and agree. Otherwise all
  stay in the backup. Automatic emulator selection cannot settle a tie.
  An existing destination save stays in place. A different game at the same
  path stops the transfer so that progress cannot be attached to the wrong game.
- **States.** Leave these in the backup unless you know the exact emulator
  build and state format match. There is a separate checkbox or `-same-build GB`.
  A single matching game and a supported state path are still required.
  The installer cannot convert state formats. It reads older muOS state
  folders but has no writer for Pickles state containers or NextUI states.
- **Pictures and lists.** The planner rewrites supported paths for games that
  move. It can extend recognized EmulationStation XML, RetroArch favorites and
  plain path lists, keeping existing entries and labels. It accepts true/false
  and 1/0 favorite flags and reports unknown values by game. The preview names
  lists to be combined. Unrecognized lists stay unchanged.
- **Other files.** birdOS also takes BIOS files, screenshots, ports, music,
  books, films and photos in its [usual folders](DATA_V1.md). It adjusts
  playlist paths. Ports still need checking on the handheld. A birdOS reinstall
  keeps its existing player and [shared game paths](SECOND_CARD.md#saves).

The window groups files left behind by reason. Expand a group to see all its
names. The plan beside a backup (normally `OLD.birdbackup.txt`) names skipped
files and unsupported list entries, then gives the paths of planned copies.
A volume whose directory cannot be read is listed as a whole with the reason.
The second pass writes its report beside INITIALIZED and identifies OLD as the
source. A report is a plan. Only the final screen confirms that the write was
checked. First start and loading saves still need checking on the handheld.

## Going back

Choose **Go back** and the original backup. A birdOS card can name its backup
in `Bird/library/converted.json`. Other systems have no BIRD-DATA. Before it
changes the card, the installer records the backup ID and path in the computer's
user configuration folder under `birdOS Installer/backups`. Keep those records
and the backup files. Card size and loader bytes can suggest several files.
Check the system and date. If first start changed the loader, look under
**Other backups on this computer**. If you moved a file, choose its new path.

```sh
bird-converter verify OLD.birdbackup
bird-converter back -keep CURRENT.birdbackup -report comparison.txt CARD OLD.birdbackup
bird-converter compare CARD OLD.birdbackup
```

Restoring requires a card at least as large as the old one. `-keep` saves the
current system and recent progress separately. A restore does not merge new
saves into the old system. The window requires a backup of the current card
when ownership is uncertain. The command line refuses to discard it unless
explicitly told. `-drop` allows loss of changes on birdOS tied to that backup.
`-other` allows loss of the entire current card, even for a different backup.
Neither can override an interrupted write's backup ID.

## The order that keeps it safe

| Step with backups enabled | What survives a cut or a pulled card |
| --- | --- |
| Check inputs and capacity, save the card and read the backup back from disk | The old card is whole. An existing backup must also compare equal to this card |
| Record the verified backup on the computer | The old card is whole and the verified file is findable |
| Mark the first sector, sync it and check it | The mark names the exact backup. The installer will refuse another file |
| Write and read back the changed ranges | The mark remains. Retry the installation or restore the backup |
| Publish and check the final first sector | The installer can report a checked image. First start is a separate step |
| Start the new system, or interrupt its setup | The original backup is still on the computer |
| Bring files or go back | The initialized card gets its own verified backup. An interrupted return must continue returning |

**Stop** before the first write leaves the card alone. After that, reconnect it
and follow the recovery screen. An interrupted transfer can restore its
initialized data under the mark before trying again with different choices.
Closing the browser does not stop the job. Reopen the installer page to see
its result.

**Space.** [backup.go](../converter/backup.go) saves the loaders, tables, gaps
of unknown content and used blocks of FAT, exFAT and ext4. Each piece has its
own SHA-256. Unknown, damaged or unclean volumes can count in full. An open ext4
journal prevents importing its files until a clean shutdown. A card written
but never started can cost the whole card size because the space past the
last partition is unknown. Allow room for the backup, unpacked image and any
download. Choose another drive for the backup if needed.

**Unused space.** After writing an image the installer clears and checks only
potentially conflicting headers outside it, including filesystem signatures
and old alternate GPTs. BaseOS keeps its own GPT at the image's end. Restoration
removes conflicting GPT copies only outside the restored ranges. There is no
zero-fill and read-back pass over the free tail. Old bytes can remain there.
Neither restoration nor explicit erase is a secure wipe.

## Choosing a birdOS build

**Which birdOS is yours?** takes a local image, a [short code](../configurator/README.md#short-codes)
or a pasted configurator link. The link carries the choices, so the page does
not have to keep them. A preset takes three letters, a look takes two more and
each further choice adds two. A code can also be part of the program's name,
for example `birdOS Installer 21BN-3`. The page would need to rename the download.
The installer can open the page with `#installer=PORT` for a return link.
When a build lacks a part that games need, the window can offer to add it
to a download or explain what a local image lacks.

The release page uses `catalog.json` and `card/card.json`. `BIRD_PAGE` can
point birdOS at a test page. The other systems use their own release pages.

## Drive safeguards

If the computer offers to initialize or format a card, decline. The card
picker checks for a removable whole drive of 1 GB to 2 TB, excludes the
computer's own drives and Mac volumes, and holds the chosen drive open.
The command line needs the longer name printed by `look` to change a drive.
That name depends on the reader, drive number, size, first megabyte and
backup ID. The window checks it again before writing.

| Host | How the installer opens the selected drive |
| --- | --- |
| Mac | Unmount without force, use `authopen`, eject before closing so macOS cannot mount and damage BIRD. The window says that the card is ejected only once macOS has taken the drive away |
| Linux | Unmount and use `pkexec` to pass back an exclusively open drive |
| Windows | Ask for administrator permission, lock and dismount volumes, eject at the end |

These paths have not been exercised for the new directions. A computer can
change a card when it mounts it. Use the backup as the reference for comparisons.

## What has been checked

- Run `python3 kernel/rocknix/tests/test-converter.py` from the repository root
  for the file suite and Go tests. It builds synthetic cards, uses independent
  readers and filesystem checks, and compares used bytes after restoration.
  It needs Go, Python, the birdOS build tools and filesystem tools including
  mke2fs, mkfs.fat, mtools, FATtools and exfatprogs.
- `TestReleaseWrite` covers the image targets, interrupted writes, retries,
  an undersized card, backup mismatch and restoration. `TestSkipUnusedSpace`
  guards against reading or writing the unused gap. `TestLayoutPairs`,
  `TestDirectTransfers` and `TestCarryAfterStart` cover the 42 ordered pairs
  using Game Boy examples, with separate tests for save conflicts, incompatible
  states, full data partitions, populated lists, ext4 and interrupted transfers.
  `TestStagedRoundTrip` follows the same image file through a release write,
  simulated setup, interrupted transfer, retry and restoration from OLD.
  The [save matrix](../tools/cloud/check-converter-save-matrix.py) also passed
  for seeds 30 through 59 with new progress and a nearly full card in seed 42.
- [Blood 0.0.21](../tools/converter-model/README.md) checked all 173 reachable
  states of the install, first start and return model. With backup enabled,
  either the old card is whole or a verified backup is recorded and findable.
  In both modes a partial write cannot be reported as finished. This assumes
  atomic sectors, durable successful syncs, and that the user keeps the verified
  files and records. The model covers ordering. It leaves file copying, the
  window and the handheld's internal setup to separate checks.
- `python3 tools/converter-model/replay.py --runs 1000 --seed 1` checked 11,494
  operations from the real Go installer against that model. Cuts and card
  pulls each reached all 11 interruption points. First start was simulated.
- The published SHA-256 values were checked on the listed official archives,
  including both ROCKNIX variants and the NextUI base package. The writing,
  recovery and window tests used synthetic cards and stand-in releases.
  The browser test used a simulated card picker and release page.
- The packaged Linux x86-64 installer counted 1,061,888 bytes in use on a
  64 MiB synthetic PaperPlane card. Installing a stand-in stock image cleared
  the old GPT signature and left a marker in free space untouched. After
  restoring, mtools read the original 8 KiB save back byte for byte.
  The separate 64 GiB sparse image test counts the unclaimed tail in a
  future backup while forbidding a read or write pass over it during install.
  No real disk, mounted card image, card reader or handheld was used.

Earlier checks of the original conversion to birdOS included attached images
on Mac, Windows and Linux, and a 62 GB PaperPlane card file prepared to look
like it had started. Those checks covered the earlier path into birdOS.

On 2026-12-28 the first real stock card went through the first half: a 32 GB card
of an RG28XX with 20.6 GB in use, saved into a 14.4 GB file and checked. The boot
loader covers the end of its partition list there too, and macOS showed the card with
no partitions once. The last gigabyte, behind the last partition, holds a factory
pattern and was read at 3.6 MB a second. It is saved like all space the installer
does not know, so the page shows the speed and says when a part goes slowly.

## What is missing

- No first boot, firmware expansion, emulator loading, save compatibility,
  artwork display or favorites display has been verified on a device.
  The file tests cover examples of the documented layouts. A new release,
  a different frontend or a custom emulator may use other paths.
- Unsupported consoles and files remain in the original backup. There is no
  automatic state conversion, transfer of system settings
  or in-place conversion without a second copy. Using a new card works only for
  birdOS, and was tried with card files, never with two real cards. Leave TF2 out of the process.
  MinUI layouts can be sources. plorpOS has recognition rows only.
- No stock archive download, 7z decoder or maker checksum is available in this
  installer. No public birdOS download or signed installer has been published.
- The [drive workflow](../.github/workflows/converter.yml) and
  `check-mac.sh`, `check-linux.sh` and `check-windows.ps1` in [converter/](../converter)
  exercise attached images and native drive handling. They were left out of this run.
  Ejecting passes there on macOS. The first real cards were written on a Mac on 2026-12-27.
  Ejecting a real card on Windows still needs testing.

## Build and references

The [Go program](../converter) includes readers for FAT, exFAT and ext4,
writes its own BIRD-DATA and GAMES filesystems, and uses the BSD-licensed
[XZ](https://github.com/ulikunitz/xz) and [zstd](https://github.com/klauspost/compress)
readers for compressed releases and birdOS [packed files](BIRD_PACK.md).
The window listens locally. No card inventory is sent to a publisher.

`python3 converter/package.py OUT VERSION` builds for Windows x86-64 and
Linux x86-64 and ARM64. It needs Go and llvm-rc for the Windows icon. A Mac
can also seal the universal Mac app. `--unsealed` produces a test archive on
Linux. Distribute the license notices from OUT with the downloads. Windows
SmartScreen and Mac Gatekeeper may warn about unsigned builds. Linux needs
an executable file and `pkexec` for removable drives.

Further layout evidence includes the [migration prototype](../tools/migration/README.md#read-only-source-evidence),
[muOS folders](https://muos.dev/help/structure), [art](https://muos.dev/help/artwork)
and [collections](https://gist.github.com/wjkoh/5f6f0745468b2061a92ce35a2d76a74a),
[stock folders](https://github.com/rommapp/grout/pull/268) and
[stock partitions](https://nelsonslog.wordpress.com/2024/11/08/anbernic-default-os/).
