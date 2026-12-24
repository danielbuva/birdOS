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
- **Apps are part of the alpha** (dani, 2026-12-24). Create and Tools are on Home only
  once they hold an app the person added.
- **There is no release date.** We get it ready and release when dani says so.

## What blocks each release

Checked against `main` at `0968506` on 2026-12-23, and the handoff of `17b68bc`, from documents and code. No build
or handheld was run for this list. It is the one list: change it here when a line
is proven or a new blocker turns up.

### Alpha

**Proven**

| What | By what |
| --- | --- |
| Updates on the console: install, keep, go back | [On C](ONE_BUILD_UPDATE.md#on-c), on A for build 13, and builds 13 to 15 on A and C through Tools > Update |
| A power cut during install, go back or repair | Build 16's check of every card write, on the Mac. Keep is not safe yet, see below |
| One image grows to fill a card | Card A, 2026-12-22, with a permission fix made afterwards. Other sizes pass host tests |
| L2 + R2 card mode and going back | Card A. Repair of a damaged build ran only in a guest |
| Rescue tool and updater take a release key and a spare | Host and guest ([limits](ONE_BUILD_UPDATE.md#signing-keys)) |
| The crash log tells a crash from a restart | A, B and C. Holding the power key is not tried ([trial](CRASH_LOG.md#device-trial)) |
| An image privacy sweep exists and has passed once | [check-card-image-privacy.py](../tools/cloud/check-card-image-privacy.py), on a signed test image of build 10 |

**Known open work.** Small is under a day of one thread's work, medium one to three
days, large more. Sizes are estimates and leave out waiting for a person.

| Work | Size |
| --- | --- |
| **Keep can cost saves after a power cut.** The [safer deletion](SOURCE_SYSTEM_HANDOFF.md) is on `main` and in build 18's commits. Left: build 18's own power-cut check | Small |
| **A power cut while a save is replaced can leave no save of that name**, and in build 17 and 18 still can. [Fixed on `main`](../tools/cloud/README.md#exfat-replace-check) in the exFAT driver, for the build after 18. Left: that build's kernel, and the time of a save on A | Small |
| **An update on a card with a write cache** could store its steps out of order. [Fixed on `main`](ONE_BUILD_UPDATE.md#power-cuts-between-two-writes), for the build after 18. A's and C's cards have no such cache | Small |
| Build 17 (`9d5b19a8`): signed, and its power-cut check passed. On A since 24 December, kept. On C since 24 December, not kept yet. It finishes a cut Keep on the console, but **don't run Keep with it**. Build 16 does not go on A | Small |
| Build 18 (`52d1f6ba`): signed, on A since 24 December with 17 beside it. Its power-cut check passed except Keep, so **don't run Keep with it** | Keep and repair again with `main`'s updater, then dani's keep |
| The configurator: packs from one build, start them on C, time them, the updater with a chosen set, parts on the release page, then turn the download on ([steps 3 to 7](CHOICES.md#order-to-build-it)) | Large |
| A few themes. Adding and choosing one is on `main`, not on a handheld. The themes themselves wait for dani's pick of styles | Large |
| Release build and public image: two release keys, the empty `release` file beside them, `image.py --signed` with the trust file. No image has been made with a release key | Medium |
| Source offer, license texts and a credit for Exophase. The bundle command, the texts in the image, the viewer and the page links are on `main`, not in a build. Left: a run on a real build, a port that uses Box on a handheld, and where the menu background came from ([where it stands](ALPHA_SOURCE_OFFER.md)) | Medium |
| Host tests on GitHub are green again on `8637971a` (24 December). Some are still skipped there for missing packages | Small |
| Every app and menu row testers can see has been used once on a handheld, or is hidden. The apps are part of the alpha ([below](#apps-in-the-alpha)), so each one counts. The [tester pass](TESTER_PASS.md) lists what a handheld still has to show | Large |
| [The app store and its apps](#apps-in-the-alpha) | Large |

#### Apps in the alpha

The store, the package format and the menu's side are on `main` ([APPS](APPS.md)). The store is
still switched off. In order:

| Step | Who |
| --- | --- |
| Make the apps key and its spare | dani |
| Build the alpha with `apps.pub` beside the build's key ([release.sh](../tools/system/release.sh)), so it trusts the packages | A build |
| Open the store: its `menu.tsv` row from `later` to `open app:store` | One line, once the key exists |
| Build every package with the system's own compiler, its musl compiler and Docker, and make the list (`app.py catalogue`). No one command does this yet | A thread, on a machine with the system's SDK |
| Publish the packages and `apps.tsv` as the GitHub release `apps` | dani says when |
| Store checks A1 to A7 ([APPS](APPS.md#on-a-handheld)), then each app once on a handheld, or leave it out of the list | A person with a unit |

An app left out of `apps.tsv` is not offered, so one that isn't ready does not hold the alpha.

**Built on 2026-12-24 from `main`, with a throwaway key.** 21 recipes make a package, the store's
own code adds all 21 to a folder card, and their rows show in the emulated menu. The browser was not
rebuilt (hours; a package was built on 2026-12-23). Where the system's SDK or musl compiler is named
below, Ubuntu's compiler stood in, so those packages are not ones to publish. **No app has run on a
handheld.**

| App | Built with | Before it goes on the list, beyond its handheld try |
| --- | --- | --- |
| Clock, Photos, Game picture, Shortcuts, Terminal | Its own recipe | |
| Moonlight | Its own recipe | A PC with Sunshine |
| Kerf, SunVox | Its own recipe | |
| LittleGPTracker | Its own recipe, after a fix (the container lacked Pillow) | Silent until a person adds drum samples |
| Brattoi | Its own recipe, after a fix (took the build host's libraries) | The logo's OK for birdOS |
| File sharing, Files, Playtime, Scraper | Stand-in for musl | Screen limits do not cover installed apps |
| Backup, Own cloud, RomM, Radio, Syncthing, Tailscale | Stand-in for the SDK | A real server or account |
| Achievements | Ubuntu's compiler and libcurl | An SDK build of RetroArch and PPSSPP with its patches, and RetroAchievements told about birdOS-Offline |
| Web browser | Not rebuilt | Never drawn on the real graphics chip |

**Unknown until the test is run**

| Question | Test |
| --- | --- |
| Is every save safe after a cut during Keep with the safer deletion, also after a repair on a computer? In the worst case tried with build 17, `fsck.exfat -y` emptied 60 of 120 saves | The same cut and repair runs on the new build. macOS and Windows disk checkers are not tried. Until then, copy the saves off before a computer sees the card |
| Does a stranger's path work? | Write the public image with Raspberry Pi Imager to a new card, follow [INSTALL](INSTALL.md) on a console: first start fills the card, copied games appear, saves work, an update installs |
| Does the exact build work in daily use? | [HANDHELD_CHECKS](HANDHELD_CHECKS.md#what-needs-a-person) 1 to 5 and 14 to 17 on it |
| What do Windows and macOS do with the visible BIRD drive? | macOS was checked on a card. Copying files to BIRD by hand, and Windows, were not |

**Only dani**

- Create the release key and the spare on the Mac ([commands](ONE_BUILD_UPDATE.md#signing-keys)) and keep them backed up apart.
- Pick the theme styles.
- Say when to publish, and open the Discord invite.
- Before the apps that need them ship: Habbening's OK for the Brattoi logo, RetroAchievements listing
  "birdOS-Offline".
- The [apps key](#apps-in-the-alpha), and saying when the app list is published.
- The DraStic permission request is worth sending, but the alpha does not wait for the answer.

**The alpha can wait for** two identical clean builds, power cuts during updates on
real cards, HDMI, an LPDDR3 test and the BIRD size for the public release. An
interrupted update on an alpha card can be fixed by installing again, after copying
BIRD-DATA.

### Beta

Nobody has said what a beta is. **Proposed:** the same system, shown to work on
consoles and cards we don't own.

| Open | Kind |
| --- | --- |
| Alpha reports from other 2 GB consoles and card brands | Unknown until testers have it |
| An LPDDR3 console (512 MB, and probably the newer 1 GB) starts and plays | Unknown: no unit has ever run it. [Why](BOOT_CONTRACT.md#ram-types-in-shipping-units-public-sources) |
| A console with the revised panel shows a picture. Setup that picks the panel is [designed](UNIT_SETUP.md), not built | Likely dark today (inferred), then medium to large |
| Two clean builds of one commit are identical. The first pair on GitHub failed | Medium, maybe large |
| A real power cut during an update on a card, and a full card | Needs a spare card and a person |
| The cause of C's one restart | Unknown, but it did not come back in a [stress run](C_RESTART.md#the-stress-run-on-c) |
| TV output, if beta promises it | Medium |

### Full release

From here nobody should have to reflash, so these must be final first.

| Open | Kind |
| --- | --- |
| The loader. It is never part of an update. It should carry the [restart fix](FIRST_STAGE_RESULTS.md#a-restart-that-bl31-can-miss) that `fe50103b` lacks, and be tried cold, on other cards and on both memory types. Recommended design: our first stage and `bird-boot`, with U-Boot for failed starts | Open: dani's decision, then large |
| The BIRD size. An update cannot change it. Recommended: 128 MiB or less; smaller sizes are being worked out | Open: dani's decision |
| What happens when a new build hangs before its rescue check. Today that needs a card reader. Recommended: the loader tries a new build once and falls back | Open: dani's decision, with the loader |
| The release keys and how a lost or leaked one is replaced | Set at alpha, to be confirmed |
| The save recovery messages never show in normal play ([decision 3](../DEV_PLAN.md#decisions-for-dani)) | Medium |
| A lawyer's answers on DraStic's save hook, non-commercial cores and AI-written code ([list](DISTRIBUTION_READINESS.md#licence-duties-once-images-are-published)) | Only dani |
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
