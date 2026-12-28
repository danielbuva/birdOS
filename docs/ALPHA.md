# birdOS alpha

The alpha is a small public test, shared in a Discord. **It is not out yet**, and there is nothing
to download. When there is, install it with
[INSTALL.md](INSTALL.md).

## Known problems

- **A console with the newer screen may stay black.** birdOS has only run on the first
  screen type. If yours stays black, put your original card back and tell us.
- **Only 2 GB consoles have been tested.** The 512 MB model and the newer 1 GB
  model use a different kind of memory (LPDDR3). birdOS is built to start on
  them, but nobody has tried. If yours stays black, put your original card back
  and tell us. Nothing on the console has changed.
- **Few memory cards have been tested.** If yours does not start, tell us the
  brand and size.
- **Bluetooth controllers can connect late or not at all** right after pairing,
  most often newer Low Energy ones such as the 8BitDo Ultimate 2. Pairing is in
  Settings > Network > Bluetooth, where nobody has paired a controller on a console yet.
- **Joining Wi-Fi is barely tested**, on very few networks. PortMaster needs it to
  download games.
- **The console may restart by itself.** We saw it once and do not know why.
- **Nintendo DS games need your own DraStic.** It is not included. [How to add it](INSTALL.md#add-your-games).
- **There is no TV output yet.**
- **Many game systems were never tried on a console with this version.** Tell us
  which ones work.
- **Resume points can fail** in some Atari 2600, ZX Spectrum and Amiga games.
  Save inside the game as well.
- **An older save that you put back may be undone** (up to build 20). If you had saved and left the game within
  about ten seconds, the next start brings the newer save back and writes over the older one. To be sure of the older
  one: start the game, leave it without saving, and only then put the older save back. If the newer one is back
  already, do the same again. This is about games in RetroArch: PSP and DS were not looked at. Keep a copy of the save elsewhere.
- **The first PSP game on a card doesn't go on where you left it** (up to build 20). It starts from its beginning once.
  Saves made in the game are safe, and from the second time on every PSP game goes on.
- **START PICTURE does nothing the first time** (up to build 20), when it is the first thing you open after a start.
  The menu only comes up again. Choose it a second time. It is the same with every theme.
- **A few N64 games run too slow** (build 20): Star Wars: Rogue Squadron, Battle for Naboo, World Driver Championship and Stunt Racer 64.
  Their sound breaks up. Yoshi's Story shows bands of dots for its texts (repaired in build 21). Donkey Kong 64 loses letters and parts of the floor. Other N64 games may draw something wrong too: tell us which.
- **The free Master System game Bacachase ends at once** (`bacachase.sms`, build 20). It leaves a picture setting as it is after
  switching on, and Gearsystem then reads outside its picture memory. Other homebrew in the old SG-1000 picture modes could do the same.
  Repaired on `main` ([check](../tools/cloud/check-gearsystem-modes.py), on a computer), in the first build made after December 25.
- **A later version may need a fresh install.** Back up BIRD-DATA first.
- **If a computer says the card needs repair, copy your saves off it first.** A repair
  can empty files.

## What to try

Play the way you normally would. These help us most:

- Turn it on and off, and close and open the lid in a game.
- Save in a game, turn the console off, and check the save is there.
- Play at least one game on every system you care about.
- Use your own headphones, controller, Wi-Fi and memory card.
- Install the next version with Settings > System > Software update.

Tell us what felt slow, too. Speed is what birdOS is for.

## The loader in the alpha

The loader is the first program that runs from the card, before birdOS itself. Decided 2026-12-26: the alpha carries the final candidate, and
[the loader is locked](LOADER_LOCK.md#what-the-lock-then-means) after the alpha. So testers try it with cards and consoles we don't have.

- **Software update does not change it.** If the alpha finds a fault in it, a new version reaches testers as a new image, written to the card with a card reader. Back up BIRD-DATA first.
- **Most useful to us:** starts with different brands and sizes of card, after a cold night, with a nearly empty battery, and on 1 GB or 512 MB consoles.

## Report a problem

Tell us in the Discord, or open a
[problem report](https://github.com/danielbuva/birdOS/issues/new?template=bug.yml):

1. Which birdOS version you use, for example 0.1.0-alpha.1. It is in the name of
   the file you downloaded.
2. What you did, what you expected and what happened, and whether it happens every time.
3. How much memory your console has, and your card's brand and size.
4. If the screen stayed dark: what the light beside it did (on, off, or blinking).
5. A photo or video, if it helps.

Then open **Settings > System > Report a problem** on the console. It saves one file,
`Bird/reports/report-01.txt` on the BIRD-DATA drive, with your birdOS version,
settings and recent logs, and shows you the lines it begins with: version, loader, card, memory, and how often and how fast the console started.
**A photo of that screen already helps us**, also when nothing is wrong: once after your first day and once at the end of the test.
For a problem put the card in your computer and attach the file.
It leaves out the names of your games and files, Wi-Fi networks, addresses and
serial numbers. If the console restarted or froze, turn it on again first.

**Do not post the whole `Bird/log` folder in public.** It can contain the names
of your games and of nearby Wi-Fi networks. If we need more, we will ask for a
specific file.

---

## Updating an alpha

Testers copy one file to BIRD-DATA and choose **Settings > System > Software update**
([how it works](ONE_BUILD_UPDATE.md#updating-on-the-handheld)). It works on C
and A. The alpha waits for it (decided 2026-12-22). This is why:

| | Without the updater | With the updater |
| --- | --- | --- |
| New build | Copy BIRD-DATA to a computer, write the new image, copy it back | Copy one file to the card, then confirm on the console. Games, saves and settings stay |
| Bad build | Write the older image again | Go back with L2 + R2, unless the new build stops too early for that |
| Lost or leaked key | New image and a reinstall for everyone | A lost key is replaced by an update signed with the other. A leaked key can sign builds until each console has updated |
| Fits | A few testers and a few builds | Frequent builds |

A release build can also [fetch the file over Wi-Fi](ONE_BUILD_UPDATE.md#over-wi-fi) when the person asks
for it. The first alpha's image has to carry that for the second to arrive this way. It has not run on a handheld.

The updater must be in the image testers flash. The first image test on card A
does not need it, because that tests the first start and filling the card.

The updater needs its own test before it counts: install, go back and a power
cut on a real card, signed with the key pair the image trusts.

## Version and build name

| What | Example | Where |
| --- | --- | --- |
| Version | `0.1.0-alpha.1` | What people read. Kept only in [VERSION](../tools/system/VERSION) |
| Build name | `v0.1.0-alpha.1-iabd7fa4` | Folders on the card, the signed description and logs. Ends with the commit |
| Release tag | the build name | GitHub, because packs only fit the build they name. Title it "birdOS 0.1.0-alpha.1" |
| Image file | `birdOS-0.1.0-alpha.1.img.gz` | The download |

On a clean commit, `tools/system/version.py` prints the build name. Every build
uses it from now on. Raise VERSION before each published build. It says `0.1.0-dev.1` until
the alpha: a development build for a few people. The signed build
number, not the name, decides which build is newer, so a console on v6.23 can
update to 0.1.0-alpha.1. `v0.0.0-unbuilt` in a source file is a placeholder that
the build replaces.

The release page never looks at GitHub releases. It shows a download only when
`offer.download` is set in [options.json](../configurator/options.json).

## The first start

The image holds a 2 GiB BIRD-DATA whose exFAT table already has room for a 1 TB
card ([growable.py](../kernel/rocknix/provision/growable.py)). The tool sits on
BIRD as `bird-grow`. Early start-up runs it before anything mounts BIRD-DATA and
deletes it after success ([bird-grow.c](../launcher/bird-grow.c)). No file
moves. The partition length is written last, so a power cut at any write is
finished by the next start, also when one of the two boot regions was damaged
([its model](../tools/grow-model/README.md)). A card that gives a read error in
either region never grows, and loses nothing. After growing, an ordinary start
only checks that the file is absent.
