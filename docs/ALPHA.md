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
  most often newer Low Energy ones such as the 8BitDo Ultimate 2.
- **The console may restart by itself.** We saw it once and do not know why.
- **TV output has not been tested.**
- **Resume points can fail** in some Atari 2600, ZX Spectrum and Amiga games.
  Save inside the game as well.
- **A later version may need a fresh install.** Back up BIRD-DATA first.

## Report a problem

Tell us in the Discord, or open a
[problem report](https://github.com/danielbuva/birdOS/issues/new?template=bug.yml):

1. What you did, what you expected and what happened.
2. How much memory your console has, and your card's brand and size.
3. A photo or video, if it helps.

If the console restarted or froze, turn it on again, wait a minute, shut it
down and put the card in your computer. Then send `Bird/log/last-restart.txt`
from the BIRD-DATA drive.

**Do not post the whole `Bird/log` folder in public.** It can contain the names
of your games and of nearby Wi-Fi networks. If we need more, we will ask for a
specific file.

---

The rest of this page is for the people building birdOS.

## Decisions (dani, 2026-12-22)

- **Loader:** `fe50103b`, the one loader for LPDDR3 and LPDDR4, on A, B, C and
  the image. The older loaders are no longer supported.
- **BIRD size:** 128 MiB, as today. The alpha may need a reflash later, so this
  binds nothing for the public release.
- **DraStic is included**, although its author has not given permission yet.
  Credit Exophase in the notices. If they object, withdraw the image and
  publish one without it.
- **Update key:** testers' consoles trust the final release key from the
  first alpha. The plan adds a spare key kept offline, so losing one does not
  lock testers out. No private key ever enters this repository.

## The alpha must have

| Item | State | Owner |
| --- | --- | --- |
| One image for every card size | `bird-grow` and `image.py --growable` pass host tests, not run on a device | Alpha thread |
| Image assembled from one clean `main` commit | Not started | Mac thread, board task 36 |
| Check that the image has no key, log, game, Wi-Fi name or developer login | Board task 36 | Dot |
| License list and source offer | Board task 42 | Dot |
| Rescue tool and updater accept the release key and the spare | Done, host and guest. The image adds the tool with `image.py --rescue-key`; no image has been built with it. [Limits](ONE_BUILD_UPDATE.md#signing-keys) | Update thread |
| Release keys created | Waits for the two-key change. dani creates both on their Mac | dani |
| First start on a real spare card, bigger than the image | Not started | Mac thread |
| L2 + R2 card mode and rescue checked on a console | Not started | Mac thread |
| Copied games appear in the menu on this build | Not checked on a device | Mac thread |
| Crash log in the build and seen working | In source, needs its [device trial](CRASH_LOG.md#device-trial) | Mac thread |
| What Windows and macOS do with the visible BIRD drive | Not checked. macOS can damage names on it | Mac thread |

## The alpha can wait for

Two identical clean builds, power cuts during updates on real cards, the
configurator, themes, HDMI, an LPDDR3 test and the BIRD size for the public
release. An interrupted update on an alpha card can be fixed by installing
again, after copying BIRD-DATA.

## The first start

The image holds a 2 GiB BIRD-DATA whose exFAT table already has room for a 1 TB
card ([growable.py](../kernel/rocknix/provision/growable.py)). The tool sits on
BIRD as `bird-grow`. Early start-up runs it before anything mounts BIRD-DATA and
deletes it after success ([bird-grow.c](../launcher/bird-grow.c)). No file
moves. The partition length is written last, so a power cut at any write is
finished by the next start. After that an ordinary start only checks that the
file is absent.
