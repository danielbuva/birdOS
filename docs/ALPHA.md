# birdOS alpha

The alpha is a small public test, shared in a Discord. **It is not out yet.**
Nothing is published until dani says so. To install it, see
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
  Manage > Network > Bluetooth, where nobody has paired a controller on a console yet.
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
- Install the next version with Manage > Software > Updates.

Tell us what felt slow, too. Speed is what birdOS is for.

## Report a problem

Tell us in the Discord, or open a
[problem report](https://github.com/danielbuva/birdOS/issues/new?template=bug.yml):

1. Which birdOS version you use, for example 0.1.0-alpha.1. It is in the name of
   the file you downloaded.
2. What you did, what you expected and what happened, and whether it happens every time.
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
- **Loader:** a later one than today's `fe50103b`, for LPDDR3 and LPDDR4 alike. It is finished and
  [locked before the alpha](LOADER_LOCK.md) (dani, 2026-12-25), so that no tester ever has to write it again. What is
  likely to change becomes a file of each build. It is locked only when dani says so.
- **A build that hangs before its own check:** the loader tries a new build once, and the old one stays selected until the
  new one has started ([design](LOADER_SAFETY.md)). Part of that loader.
- **A newer RG34XX-SP comes first:** dani buys one before the lock (2026-12-25). It is the first unit with LPDDR3 and probably the
  revised screen.
- **BIRD size:** 128 MiB for good (dani, 2026-12-25), also in the public release. No update can change it, so
  [no build may take more than its half](UPDATE_SPACE_BUDGET.md#a-builds-half-of-bird), and signing refuses one that does.
- **DraStic is not included** (dani, 2026-12-25, replacing 2026-12-22). Its author
  did not answer dani's request. A person can add their own copy, in the folder
  `DraStic` on BIRD-DATA ([what birdOS needs](DSPERATE.md#adding-your-own-drastic)),
  and the card page, the install guide and the handheld say so. No link and no hint
  where to get one, unless its author offers it officially.
- **Update key:** testers' consoles trust the final release key from the
  first alpha, plus a spare key kept offline. The spare only saves testers from
  a reinstall if their build [can update itself](#updating-an-alpha). No private
  key ever enters this repository.
- **The alpha waits for the updater on the console**, checked on C first.
- **It also waits for the configurator:** a person picks a preset, adjusts options
  and gets a birdOS made from them.
- **People choose their own themes** (dani, 2026-12-25). A card holds only those its owner added, and an update brings
  [new versions of those alone](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along). A handpicked set would belong to a preset. That isn't decided.
- **One signature covers every optional part of a build.** What a person chose is not
  signed. Changing it can only add or drop parts we signed ([design](CHOICES.md)).
- **Apps are part of the alpha** (dani, 2026-12-24). Create and Tools are on Home only
  once they hold an app the person added.
- **There is no release date.** We get it ready and release when dani says so.

## What blocks each release

This is the one list: change it here when a line is proven or a new blocker turns up.
The alpha part was checked against `main` at `361fcf1` on 2026-12-24, from documents, code and
the release and configurator host tests. No system build or handheld was run for it. Beta and full
release were last checked on 2026-12-23.

### Alpha

**Where the builds stand** (2026-12-25). C runs build 17, A and B run build 18. Build 19 was built and checked and
is on no unit. Build 20, which holds most of the newest features, is being finished: it built and passed its tests, and waits for
its last N64 repairs. `main` after it has built as a whole once, with a development key, and started in the emulator.
The alpha is none of these: it is one later build, signed with the release keys.

**Proven already:** install, keep and go back through the updater (on C, and builds 13 to 15 on A and
C); a card image that grows to fill its card (card A, with a permission fix made afterwards); L2 + R2
going back (card A); the crash log; the image privacy sweep, once, on a test image of build 10.

"Threads" below are the project's work threads, by title.

#### Must be done before anyone else installs it

| # | What | State | Owner | Proven by | Only dani? |
| --- | --- | --- | --- | --- | --- |
| M1 | **Say what the alpha holds**, and freeze it. Each new menu row or feature also has to be tried or hidden (M5) | Not frozen: dani chose to keep adding for now (2026-12-24) | dani | A commit named as the alpha | Yes |
| M2 | That commit builds as a whole and passes the complete start in the emulator | Build 19 does, 20 did and is built once more for N64. `main` with the big emulators as parts did on 2026-12-25 | Replace startup with a birdOS supervisor | Every stage and guest start passes | No |
| M3 | **No save lost to a power cut during an update or Keep**, also after a disk repair on a computer | Fixed on `main`. Builds 17 and 18 still have faults in Keep. With `main`'s updater Keep of build 18 passes, and repair fails at [one cut, on its own log](SOURCE_SYSTEM_HANDOFF.md). That log is changed on `main`, in no build yet | Design updates and recovery for one build | The power-cut check of the alpha build itself, with no `FAIL`, keep included | No |
| M4 | **No save lost to a power cut in play or on leaving a game** (exFAT rename, late writes) | Fixed on `main` and in build 19. On no unit | Replace startup with a birdOS supervisor | The alpha's kernel on A: save and return to the menu, timed | No |
| M5 | **Everything a tester can see was used once on a handheld, or is hidden** | Since the [tester pass](TESTER_PASS.md): new systems, collections, search, players, kid mode, the in-game menu, sounds, filters, network play, remote access and more, none seen by a person | Try every app like a tester, then each feature's thread | [TESTER_PASS](TESTER_PASS.md) and [HANDHELD_CHECKS](HANDHELD_CHECKS.md) | Partly: looking, listening, buttons |
| M6 | No open security fault that lets someone on the network or a download reach a tester's console | [Reviewed](SECURITY.md), fixes in build 20 | Check birdOS's security before release | Open row 1 of the review closed | No |
| M7 | **Release key and offline spare** | Not made | dani | `release.sh` accepts the keys folder | Yes |
| M8 | The public image, made with the release keys, holds nothing private | No image was ever made with a release key | Replace startup with a birdOS supervisor | [check-card-image-privacy.py](../tools/cloud/check-card-image-privacy.py) on exactly that image | No |
| M9 | **That image can update itself**: install, keep, go back, a power cut on a real card, and one update over Wi-Fi | The updater works with development keys. Over Wi-Fi ran on no unit, and the first image must carry it. **That image must be newer than build 20:** 20 takes a file over Wi-Fi only up to about 2 MB more than the build's own files and calls anything larger a damaged answer. The looks are published beside the file, [every `OUT/along/apps/*.birdapp`](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along) in the same release | Design updates and recovery for one build | [On C](ONE_BUILD_UPDATE.md#on-c) and [over Wi-Fi](ONE_BUILD_UPDATE.md#over-wi-fi), with the release build | For the power cut and buttons |
| M10 | **A stranger's path works on a new card**: Raspberry Pi Imager, first start, copy games, saves, an update | Never done. There is no spare card or card reader | A thread prepares, dani does it | [INSTALL](INSTALL.md) followed word for word | Yes |
| M11 | **A way back**: L2 + R2 to the previous build, and the original card for a black screen | Going back worked on A. Repair of a damaged build ran only in the emulator | Design updates and recovery for one build | Steps 3 of [what needs a person](HANDHELD_CHECKS.md#what-needs-a-person) | Yes, holds the buttons |
| M12 | **Source and license texts** go with the download | On `main`. 24 December: the [bundle command](ALPHA_SOURCE_OFFER.md) ran on `main` in the cloud; it lacks what only a build has, plus two archives whose hosts the cloud cannot reach. It has not run on a real build. Looks, fonts and art added up to then carry their licenses and credits. Names and looks that imitate other products wait for a lawyer | Prepare licenses and source download | `MISSING.txt` absent, no `01 MISSING.txt` on the console | No |
| M13 | The default menu background's origin is known, or it is replaced | Replaced on `main` by our own drawing, the quail (dani, 2026-12-24), for the build after 20. Build 20 and older still carry the old one | Design a cute birdOS quail character | Seen on a handheld ([SP6](START_PICTURE.md)) | No |
| M14 | Testers are told what was never run: the newer screen and the LPDDR3 consoles (512 MB, 1 GB) | Done, in [known problems](#known-problems). No such unit exists here | | Only the hardware can prove they work | No |
| M15 | The configurator makes the download a person chose (dani, 2026-12-22) | Works in host tests. No build with parts ran on a handheld; the download is off | Make the birdOS page easy to use | [Steps 3 to 7](CHOICES.md#order-to-build-it) | No |
| M16 | Themes (dani, 2026-12-22): people choose their own | Adding and choosing one is on `main`, on no unit. New versions of a card's own looks beside an update are on a branch | Each theme's thread. For updates: Test the next build as a whole | Looks added, used and updated on a handheld | No |
| M17 | [Apps and the app store](#apps-in-the-alpha) (dani, 2026-12-24) | Store off, nothing signed with the apps key, no app ran on a handheld | Try every app like a tester | Checks A1 to A7, then each listed app once | The key and publishing |
| M18 | Our quail, his name Tangi and the name birdOS are not someone else's | The name Tangi (dani, 25 December) is not checked anywhere yet. 24 December, web search: no quail like ours turned up. The US register has no BIRDOS and no live BIRD OS; Bird Rides holds BIRD there for software (class 9, serial 88120346), as do others. The name is used by others: Bird, the scooter company, calls its own operating system [Bird OS](https://techcrunch.com/2021/05/27/next-gen-bird-three-scooter-comes-with-bigger-battery-and-better-software/) (2021); there are small projects called [BirdOS](https://sourceforge.net/projects/birdos/), [Bird OS](https://sourceforge.net/projects/birdoperatingsystem/) and [birdos](https://github.com/fospesoftware-eng/birdos) (not looked into). EU and WIPO registers and a search by picture not done: the sites block automated visits | Prepare licenses and source download | By hand: a reverse-image search of `brand/svg/mark.svg`, and birdos in [TMview](https://www.tmdn.org/tmview/) and the [WIPO database](https://branddb.wipo.int/). A lawyer on the name before the public release | Yes, decides about the name and anything close |
| M19 | **What the first public build leaves on a card stays usable after its first update** | Not written. That build makes the first positions (resume points, save states) that others have. Names and [arcade game lists](ONE_BUILD_UPDATE.md#arcade-games) have their checks | Design updates and recovery for one build, with the gaming thread | A few positions of every emulator, made by the release build with free test games, kept with their picture and save; the next build opens them all. Our own lists and playtime are read by the build before | No |

| M20 | **The loader is final and locked** (dani, 2026-12-25) | Its parts are written, off. [LOADER_LOCK](LOADER_LOCK.md) says what has to be true first, its last file is written to A, then B and C | Loader threads: boot, boot audit, safety | Clean starts of exactly that file on A, B, C and the newer unit. Then every card image carries it | Yes: the unit, starts from off, the word to lock |
| M21 | **A new build that hangs falls back by itself** | The loader's part is on `main`, off, emulator only. The updater's and Linux's parts are being written | Finish the loader's safety part | A hanging build on A goes back to the old one without help | No |
| M22 | **The first public build takes every later one** | On a branch: [what it may no longer refuse](ONE_BUILD_UPDATE.md#what-a-later-build-may-change). Host tests and emulator | Design updates and recovery for one build | `release.sh` tries each release with the updater of every public build before it | No |

M15 to M17 are there because dani asked for them, not because a tester could be harmed without them.

#### Should be done

| What | State |
| --- | --- |
| Host tests green on GitHub | The last two hourly runs failed. The latest one failed on a stale release page catalogue, whose test passes at `361fcf1` |
| A second brand of card | Only the cards in A, B and C |
| Join Wi-Fi and pair a controller on a handheld | One Wi-Fi join, no pad ([checks 8 and 9](HANDHELD_CHECKS.md#what-needs-a-person)) |
| macOS and Windows with the card: the BIRD drive, their disk checkers | Not tried |
| HDMI stays hidden until tried | [Device checks](HDMI.md#on-a-handheld) not run |
| Box64 and Box86 with the replaced x86 files | Checked as files only |

#### Can wait

Support for the newer screen ([written, off](UNIT_SETUP.md)), a lawyer's answers, identical clean builds, another
download host and the cause of C's one restart.

#### dani's part, shortest first

**From anywhere, a few minutes**

1. Later, when the features are enough: say what the alpha holds (M1).
2. Look through the [mascot check](../brand/README.md) results, once they are in (M18).
3. Only if those apps are listed: Habbening's OK for the Brattoi
   logo, and RetroAchievements listing "birdOS-Offline".

**At the Mac, about ten minutes**

4. Make the release key and the spare ([commands](ONE_BUILD_UPDATE.md#signing-keys)). The apps key and its spare
   are made. Back all four up apart. Never in the repository.

**To buy**

5. An RG34XX-SP sold new now, best one listed with 1 GB, before the loader is locked. Leave its own card as it is: its
   memory settings are read from it first, and it is the way back. A spare microSD card of another brand, and one for that unit, and a USB card reader.

**One sitting beside the handhelds**, once the alpha build and its image are on the Mac. About 50
minutes by the guesses in [HANDHELD_CHECKS](HANDHELD_CHECKS.md#what-needs-a-person), plus the new card
and the apps.

6. New card: write the image with Raspberry Pi Imager and follow [INSTALL](INSTALL.md) (M10).
7. On it: install an update, cut its power once while it says "INSTALLING", go back with L2 + R2
   (checks 1 to 3, M9 and M11).
8. Everyday use (checks 4, 5 and 14 to 17), then headphones, a controller and Wi-Fi (checks 7 to 9).
9. Open each new menu row and each listed app once (M5 and M17).

**Last:** say that the loader is locked (M20), then when to publish and open the
invite. Nothing is published before that.

#### Apps in the alpha

The store, the package format and the menu's side are on `main` ([APPS](APPS.md)). The store is
still switched off. In order:

| Step | Who |
| --- | --- |
| ~~Make the apps key and its spare~~ Done 2026-12-25. Copy the spare to a place that is not the Mac | dani |
| Build the alpha with `apps.pub` beside the build's key ([release.sh](../tools/system/release.sh)), so it trusts the packages | A build |
| Open the store: its `menu.tsv` row from `later` to `open app:store` | One line, once the key exists |
| Build every package and the list: `tools/apps/release.sh KEY FOLDER` (Docker, about 20 minutes on four cores) | Whoever holds the apps key, so the Mac |
| Publish the packages and `apps.tsv` as the GitHub release `apps` | dani says when |
| Store checks A1 to A7 ([APPS](APPS.md#on-a-handheld)), then each app once on a handheld, or leave it out of the list | A person with a unit |

An app left out of `apps.tsv` is not offered, so one that isn't ready does not hold the alpha.

**Built on 2026-12-25 from `main`, with a throwaway key.** [One command](APPS.md#an-app-in-one-minute) makes all 26
packages of [the first list](../tools/apps/list.tsv), 41 MB together, and `apps.tsv`. Each was added, opened, used and
left in the emulated handheld ([what was seen](TESTER_PASS.md#apps)). **No app has run on a handheld.** That run's
scraper had a small picture index. The real one takes about a minute to make: 297,821 pictures of 63 collections, on
the Mac on 2026-12-25, a package of 7 MB.

| App | Before it goes on the list, beyond its handheld try |
| --- | --- |
| Moonlight | A PC with Sunshine |
| Own cloud, RomM, Tailscale, Syncthing | A real server, account or second device |
| LittleGPTracker | Silent until a person adds drum samples |
| Playtime | Screen limits do not cover installed apps |
| Held back: Achievements | RetroAchievements told about birdOS-Offline, and a build of RetroArch and PPSSPP with its patches |
| Held back: Brattoi | The logo's OK for birdOS |
| Held back: Web browser | Hours to build, never drawn on the real graphics chip |

**What the store looks like is dani's to go through.** What a new owner stumbles over, nothing changed yet:

| Seen | Idea |
| --- | --- |
| 26 apps in one list from A to Z. Battery stands beside Backup, music apps are spread out | Groups named like the menu: Play, Listen, Create, Tools, Manage |
| Nearly every size is 0.1 MB | Show a size from 5 MB on |
| No pictures, only names and one line | The picture that the page has, or a small icon in the package |
| A full card: "11 MB FREE ON THE CARD, NOT ENOUGH" for an app of 0.1 MB | Say that some room is kept free for saves, and how much to delete |
| Version and license stand above what matters | Below, or behind a button |
| "THE CONNECTION WAS LOST" also when there never was one | "The store can't be reached" |
| Some apps write in capitals, others in small letters | One way for all |

### Beta

Nobody has said what a beta is. **Proposed:** the same system, shown to work on
consoles and cards we don't own.

| Open | Kind |
| --- | --- |
| Alpha reports from other 2 GB consoles and card brands | Unknown until testers have it |
| An LPDDR3 console (512 MB, and probably the newer 1 GB) starts and plays | Unknown: no unit has ever run it. [Why](BOOT_CONTRACT.md#ram-types-in-shipping-units-public-sources) |
| A console with the revised panel shows a picture. Setup that picks the panel is [written, off](UNIT_SETUP.md) | Likely dark today (inferred), then needs such a unit |
| Two clean builds of one commit are identical. The first pair on GitHub failed | Medium, maybe large |
| A real power cut during an update on a card, and a full card | Needs a spare card and a person |
| The cause of C's one restart | Unknown, but it did not come back in a [stress run](C_RESTART.md#the-stress-run-on-c) |
| TV output, if beta promises it | Medium |

### Full release

From here nobody should have to reflash, so these must be final first.

| Open | Kind |
| --- | --- |
| The loader and the fallback for a hanging build. Neither is ever part of an update | **Decided: before the alpha** (dani, 2026-12-25), M20 and M21 |
| The BIRD size. An update cannot change it | **Decided: 128 MiB** (dani, 2026-12-25) |
| The updater. What the first public build refuses, it refuses for ever | [What a later build may change](ONE_BUILD_UPDATE.md#what-a-later-build-may-change). Each release is tried with the updater of every public build before it |
| The release keys and how a lost or leaked one is replaced | Set at alpha, to be confirmed |
| The save recovery messages never show in normal play ([decision 3](../DEV_PLAN.md#decisions-for-dani)) | Medium |
| A lawyer's answers on our save hook inside a person's DraStic, non-commercial cores and AI-written code ([list](DISTRIBUTION_READINESS.md#licence-duties-once-images-are-published)) | Only dani |
| Another download host: GitHub Pages allows about 100 GB a month ([CHOICES](CHOICES.md#where-the-parts-live)) | Small |
| The [pre-release architecture pass](BOOT_CONTRACT.md#pre-release-architecture-pass-deferred) and the [first-image gates](BOOT_CONTRACT.md#first-image-proposed-owner-review) | Large |

### When these lists are complete

- **Alpha:** after one run of the exact public image through the stranger's path above,
  the everyday checks on the same build, and the source offer run over that
  build's own file list. Anything new that blocks should show up there.
- **Beta and full release:** not before alpha reports. Other hardware is where the
  unknown blockers are.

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
uses it from now on. Raise VERSION before each published build. The signed build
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
finished by the next start. After that an ordinary start only checks that the
file is absent.
