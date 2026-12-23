# birdOS alpha

The alpha is a small public test, shared in a Discord. **It is not out yet.**
Nothing is published until dani says so. To install it, see
[INSTALL.md](INSTALL.md).

## Known problems

- **Only 2 GB consoles have been tested.** The 512 MB model and the newer 1 GB
  model use a different kind of memory (LPDDR3). birdOS is built to start on
  them, but nobody has tried. If yours stays black, put your original card back
  and tell us. Nothing on the console has changed.
- **Few memory cards have been tested.** If yours does not start, tell us the
  brand and size.
- **Bluetooth controllers can connect late or not at all** right after pairing,
  most often newer Low Energy ones such as the 8BitDo Ultimate 2. Pairing is in
  Manage > Network > Bluetooth, where nobody has paired a controller on a console yet.
- **Joining Wi-Fi is barely tested.** With the fixes for the next build, one
  console joined one network from Manage > Network > Wi-Fi. PortMaster needs it to download
  games.
- **The console may restart by itself.** We saw it once and do not know why.
- **There is no TV output yet.**
- **Many game systems were never tried on a console with this version.** Tell us
  which ones work.
- **Resume points can fail** in some Atari 2600, ZX Spectrum and Amiga games.
  Save inside the game as well.
- **A later version may need a fresh install.** Back up BIRD-DATA first.

## Report a problem

Tell us in the Discord, or open a
[problem report](https://github.com/danielbuva/birdOS/issues/new?template=bug.yml):

1. Which birdOS version you use, for example 0.1.0-alpha.1. It is in the name of
   the file you downloaded.
2. What you did, what you expected and what happened.
3. How much memory your console has, and your card's brand and size.
4. A photo or video, if it helps.

Then open **Manage > System > Diagnostics > Problem report** on the console. It saves one file,
`Bird/reports/report-01.txt` on the BIRD-DATA drive, with your birdOS version,
settings and recent logs. Put the card in your computer and attach that file.
It leaves out the names of your games and files, Wi-Fi networks, addresses and
serial numbers. If the console restarted or froze, turn it on again first.

**Do not post the whole `Bird/log` folder in public.** It can contain the names
of your games and of nearby Wi-Fi networks. If we need more, we will ask for a
specific file.

---

The rest of this page is for the people building birdOS.

## Decisions (dani, 2026-12-22)

- **Version:** the first alpha is **0.1.0-alpha.1**, then 0.1.0-alpha.2 and so
  on. It replaces the v6.23 numbers. See [version and build name](#version-and-build-name).
- **Loader:** `fe50103b`, the one loader for LPDDR3 and LPDDR4, on A, B, C and
  the image. The older loaders are no longer supported.
- **BIRD size:** 128 MiB, as today. The alpha may need a reflash later, so this
  binds nothing for the public release.
- **DraStic is included**, although its author has not given permission yet.
  Credit Exophase in the notices. If they object, withdraw the image and
  publish one without it.
- **Update key:** testers' consoles trust the final release key from the
  first alpha, plus a spare key kept offline. The spare only saves testers from
  a reinstall if their build [can update itself](#updating-an-alpha). No private
  key ever enters this repository.
- **The alpha waits for the updater on the console**, checked on C first.
- **It also waits for the configurator:** a person picks a preset, adjusts options
  and gets a birdOS made from them. A few themes come before the first alpha too, but
  later: nobody starts on them yet.
- **One signature covers every optional part of a build.** What a person chose is not
  signed. Changing it can only add or drop parts we signed ([design](CHOICES.md)).
- **There is no release date.** We get it ready and release when dani says so.

## The alpha must have

| Item | State | Owner |
| --- | --- | --- |
| One image for every card size | `bird-grow` filled card A. Other card sizes pass host tests | Alpha thread |
| Image assembled from one clean `main` commit | A test image with the development key was written to card A and started. A signed test image of build 10 is assembled, verified and passes the privacy check, and waits for a try with Raspberry Pi Imager. The alpha image waits for the split into packs and the release keys | Mac thread |
| Check that the image has no key, log, game, Wi-Fi name or developer login | Board task 36 | Dot |
| License list and source offer | Board task 42 | Dot |
| Rescue tool and updater accept the release key and the spare | Done, host and guest. The image adds the tool with `image.py --rescue-key`; no image has been built with it. [Limits](ONE_BUILD_UPDATE.md#signing-keys) | Update thread |
| Updater on the console, checked on C | [Works on C](ONE_BUILD_UPDATE.md#on-c), and on A for build 13 (2026-12-22): install, keep, go back, a wrong key and six interrupted installs. Left: a short check by hand, and a first image with the trust file | Mac thread |
| Configurator that makes a card from your choices | [Design and order](CHOICES.md). The public page offers the real choices with its download off, and joining an image works with a made-up build. Open: launching from packs, their timings on C, and the updater | Alpha thread, with Dot and the Mac thread |
| A few themes | Not started, on purpose. dani: later | dani says when |
| Release keys created | Ready to do: [commands](ONE_BUILD_UPDATE.md#signing-keys). dani creates both on their Mac before the image is signed | dani |
| First start on a real card, bigger than the image | Done on card A (2026-12-22): BIRD-DATA grew from 2 GB to 29 GB, and two games, a test save and settings survived. It cost about 160 ms, once, after the menu. It needed a fix to the tool's permissions, so repeat it from a fresh image | Mac thread |
| L2 + R2 card mode and rescue checked on a console | Card mode works on A (2026-12-22): blue screen, card on the Mac, eject, back to the menu. The question to go back appeared on the screen, and A started the previous build with its saves and settings. Repairing a damaged build is not checked on a console | Mac thread |
| Copied games appear in the menu on this build | Not checked on a device | Mac thread |
| **Must fix:** the crash log tells a crash from a normal restart | It depends on the console: RAM keeps the log on A and B and loses it on C. A [note on the card](CRASH_LOG.md#the-note-on-the-card) covers those that lose it. Installed on all three, and right for a restart, a power-off and forced crashes. Left: holding the power key ([trial](CRASH_LOG.md#device-trial)) | Mac thread |
| What Windows and macOS do with the visible BIRD drive | macOS opens the card by itself after writing it and adds its Spotlight index to both drives. Checked on a real card (2026-12-21): both file systems stay clean, no birdOS file or short name changes, and the grow step still works on a copy. A writing tool that reads the card back may report a mismatch. Raspberry Pi Imager should not: it checks the card before it writes the partition table, so macOS cannot open it yet ([source](https://github.com/raspberrypi/rpi-imager/blob/main/src/downloadthread.cpp), not tried with our image). Copying files to BIRD by hand and Windows are not checked | Mac thread |

## Updating an alpha

Testers copy one file to BIRD-DATA and choose **Manage > Software > Updates**
([how it works](ONE_BUILD_UPDATE.md#updating-on-the-handheld)). It works on C
and A. dani decided on 2026-12-22 that
the alpha waits for it. This is why:

| | Without the updater | With the updater |
| --- | --- | --- |
| New build | Copy BIRD-DATA to a computer, write the new image, copy it back | Copy one file to the card, then confirm on the console. Games, saves and settings stay |
| Bad build | Write the older image again | Go back with L2 + R2, unless the new build stops too early for that |
| Lost or leaked key | New image and a reinstall for everyone | A lost key is replaced by an update signed with the other. A leaked key can sign builds until each console has updated |
| Fits | A few testers and a few builds | Frequent builds |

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
uses it from now on. Raise VERSION before each published build. The signed build
number, not the name, decides which build is newer, so a console on v6.23 can
update to 0.1.0-alpha.1. `v0.0.0-unbuilt` in a source file is a placeholder that
the build replaces.

The release page never looks at GitHub releases. It shows a download only when
`offer.download` is set in [options.json](../configurator/options.json).

## The alpha can wait for

Two identical clean builds, power cuts during updates on real cards, HDMI, an
LPDDR3 test and the BIRD size for the public release. An interrupted update on an alpha card can be fixed by installing
again, after copying BIRD-DATA.

## The first start

The image holds a 2 GiB BIRD-DATA whose exFAT table already has room for a 1 TB
card ([growable.py](../kernel/rocknix/provision/growable.py)). The tool sits on
BIRD as `bird-grow`. Early start-up runs it before anything mounts BIRD-DATA and
deletes it after success ([bird-grow.c](../launcher/bird-grow.c)). No file
moves. The partition length is written last, so a power cut at any write is
finished by the next start. After that an ordinary start only checks that the
file is absent.
