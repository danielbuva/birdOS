# Updates and recovery with one build

How a handheld gets a new version of birdOS, how it goes back if something is wrong, and how it repairs itself.

**Proposed design.** The updater, the rescue tool and the one-build steps are
built; each section says where they were tested. It turns the owner's rule of
2026-12-21 into an update and recovery contract: the latest stable build is
the only build, and it is also what repairs itself. Existing behavior is
marked **Today** and keeps its evidence in the linked pages. The loader and
the BIRD size stay the owner's deferred decisions.
This page lists their options and does not choose.

This page says **Tools > Update** for the update screen. In the current menu it is
**Settings > System > Updater**.

## The design in short

1. A card holds **one** build. During an update it briefly holds two: the
   build it runs and its replacement. Accepting the new build deletes the old.
2. A build is published as **one signed bundle**. The same bytes install it,
   update to it and repair it. There is no separate recovery image.
3. Until acceptance, going back means selecting the old build again. After
   acceptance, recovery means putting the same build's bytes back. A bad build
   that was accepted is fixed by a newer one, even if that only republishes
   the earlier source.
4. Rescue starts from the build's own early archive with L2+R2, which works
   when SYSTEM or the services do not. If the kernel, archive, device tree or
   selector is broken, the card has to go into a Linux reader.
5. A normal boot gains no check, write, wait or process. All work happens
   while installing, on request, or with the rescue keys held.

"Its own recovery" does not mean a second copy on the card. A copy in the
same files' place cannot help a kernel that fails to start, and a spare
SYSTEM would cost about 330 MB. A copy of the bundle off the card, or the
release page, is the second copy.

## What exists today

| Part | Today | Gap for one build |
| --- | --- | --- |
| Install, switch back, accept, repair | [offline.py](../kernel/rocknix/provision/offline.py) stages both trees, rereads them and replaces one selector last. Passed interrupted and repeated runs in [guests](OFFLINE_UPDATE.md#replaying-guest-cache-loss-without-a-card) and two transitions on a [disposable card](OFFLINE_UPDATE.md#device-rehearsal). | It accepts only named lab kernel, DTB and SYSTEM sets. One-build bundles also admit the current source build. The only loader is `fe50103b`. |
| Identity | The manifest names the exact SYSTEM. Boot checks the boot files on BIRD and never hashes SYSTEM, KERNEL, DTB or the early archive. | C's SYSTEM was [replaced in place](SUPERVISOR.md#installed-test-build-on-c) under the old release name. The updater would refuse C as damaged. |
| Signed unit | Each update is signed for one exact old and new pair. Repair needs that same pair, and a [ledger](OFFLINE_UPDATE.md#before-copying-a-signed-channel) keeps every supported pair available. | One build should need one bundle, whatever the card ran before. |
| Rescue | L2+R2 exports the card over USB before the release is checked. | Layout A images [omit the developer BIRD writer](../kernel/rocknix/provision/payload.py) because it is unsigned. The connected computer would have to write BIRD, and [macOS must not](../DEV_WORKFLOW.md#fat-writer-requirement). |
| Same bytes on each card | The USB slot is card data (`Bird/dev/usb-slot`), so one build fits every unit. | |

## One build, one bundle

Replace the signed old-and-new pair with a signed description of one build:

- release ID and a build number that only goes up
- length and SHA-256 of every boot and runtime file
- what it can be installed over: model, layout, loader digests, STORAGE and
  pack epochs, and the lowest build number it can follow
- kernel and module ABI and the selected options, as now

The card keeps the signed description of its installed build next to its
runtime tree. An install first checks the installed files against that
description. If they differ, it stops and offers a repair, so an unknown
card is never treated as a good base. An older build number is refused
except when switching back before acceptance.

This removes the per-pair bundles and the repair ledger. Publish the current
bundle, and keep the previous one only until the new one is accepted on both
B and C. Optional packs stay separate files, bound by the same description.
The signature format, keys and rotation remain the owner's trust decision.

**Nothing in a build may belong to one card.** Move the USB slot out of the
boot tree into owner data beside the developer key, where only the developer
link reads it. B and C can then run identical bytes. Provisioning, host keys,
settings and saves already live outside the build.

**Never replace SYSTEM in place.** A SYSTEM swap is fine as a disposable
trial. Before a trial is called the build, publish it under a new release ID
with a matching manifest and install it through this path.

## Card layout

Layout A stays, with no recovery partition and no slots:

```text
0        16 MiB               BIRD (FAT32)                     DATA (exFAT)
| MBR, loader | extlinux/extlinux.conf (the switch)   | Bird/runtime/<id>/   SYSTEM, packs
| never       | bird-releases/<id>/  kernel, DTB,     | Bird/runtime/storage.ext4   settings
| written     |   early archive, hooks, rescue tool   | Bird/incoming/<id>/  bundle being installed
|             |                                       | saves, games, media
```

Slots were tested and rejected: they recovered
no extra interrupted update, and still share one selector.
Two additions are proposed. `Bird/incoming/` receives a bundle, and a computer
may write it because it is on exFAT. The [rescue tool](#rescue-tool) is one
static program that verifies a bundle and writes both volumes.

The rescue tool sits in the release folder on BIRD, outside `bird/`, because
boot hashes everything in `bird/`. Card mode reads it only after L2+R2 and
checks it against a digest in the early archive. That digest and the calls
add about 650 compressed bytes to the archive. The 24 KB tool adds none.

## Installing a build

| Step | Work | If it stops here |
| --- | --- | --- |
| 1. Receive | Copy the bundle to `Bird/incoming/`, by download or from a computer | Old build runs. Resume or delete |
| 2. Check | Signature, build number, layout, loader, epochs, installed files, space on both volumes | Nothing written |
| 3. Stage | Write SYSTEM and packs to DATA, then the boot tree to BIRD, under temporary names. Flush, reread, rename | Old build runs. A retry reuses only identical files |
| 4. Place | Part of step 3: give KERNEL, archive and DTB one piece each on BIRD when any hole fits | Old build runs |
| 5. Switch | Recheck both builds, then replace the selector last | [Old or new build runs](#power-cuts-between-two-writes). A torn FAT sector needs a reader |
| 6. Try | Restart into the new build and use it | [Switch back](#switching-back) |
| 7. Accept | Verify the new build, then delete the old trees and the incoming copy | Repeat accept |

Steps 1 to 3 and 5 to 7 are today's transaction with a new signed input.
**Placing the kernel.** The loader reads a split file more slowly, and loses more
on a zstd kernel than zstd gains. Before writing one of the three files, `place()` in
`offline.py` and in `bird-rescue.c` asks FAT for its clusters without data
(`fallocate`) and looks where they are (`FIBMAP`). If they are split, it takes all
free clusters for a moment to see the holes, picks the first place with the fewest
pieces, holds only the clusters before it, and asks again. Linux gives clusters out
in order, so the file lands there. The data is written once, afterward.

- A split kernel never fails an update or repair, because it starts all the same.
  The updater and the rescue log report `kernel pieces: N`.
- The name that holds the holes is `.bird-write-gap`. It is gone before any data is
  written. After a power cut in between, the next try deletes it first.
- The new build's updater does the installing, so an update from a build without
  this gets it too. A repair moves only a file it has to rewrite.
- Emulated only, 2026-12-22: 12 MB free in 256 KiB holes and one hole that fits gives
  one piece, for an install, a repair, and after power cuts. Not yet on a handheld.

**Placing SYSTEM.** A SYSTEM in many pieces costs time at every start
([SD_CARD](SD_CARD.md)). `place_data()` in `offline.py` does the same on BIRD-DATA, with
two differences, because a save or a download may write there meanwhile:

- It never takes all free clusters. It reads the card's own map of free clusters and
  holds only those before the chosen place, for a moment, under the same name.
- With less than 64 MB left beside SYSTEM and the held clusters, it skips the step and
  writes as before. Another program that writes at that very moment can move the
  place. SYSTEM is then split, which is only slower.

- **Known limit.** Power lost after the held clusters are given back, but before the sync
  that directly follows, costs their free space (171 MB in the check). A computer's disk
  check brings it back; copy the saves off first. Giving them back before the name is off the
  card would save the space, but a save written meanwhile could get clusters that the old
  name still claims.

The updater reports `SYSTEM pieces: N`. The rescue tool doesn't place SYSTEM.
[check-system-place.py](../tools/cloud/check-system-place.py) tries it on emulated cards.

**Accepting is always explicit.** Deleting the old build cannot be undone, and
a menu frame alone proves too little. For development, accept after cold and
warm starts, controls, one launch and return per provider, a save and reload,
shutdown, SSH and L2+R2 all pass on C. Follow the
[promotion counts](../DEV_PLAN.md#promotion-and-evidence) for boot changes.
Then install the same bundle on B.

**Data must work with both builds until acceptance.** Switching back changes
the system, never saves or settings. Both builds use the same
[save folders](DATA_V1.md#managed-core-ownership). A build that needs a new STORAGE or save
format converts a verified copy after acceptance, as in
[DATA_V1](DATA_V1.md#trial-writes-and-automatic-recovery-experiment-only).

### Over the developer link

`bird-update.py install BUNDLE PUBLIC_KEY` runs steps 1 to 5 on a running
unit, then `accept` and `revert` take only the key. It sends offline.py and
the bundle over USB. BIRD becomes writable only at a private mount for that
one command; `/flash` and the running release's binds stay read-only. The
signature check is Python, because the handheld has no `openssl` command. It
stops below 20% battery, on a loader that is not [supported](#supported-loaders), and on an `accept`
before the new build has run. It reports how many extents KERNEL has. On a loader with the
[fallback](LOADER_SAFETY.md) the new build gets one try, as on the handheld.

`install-skipping` is `install` for a card whose build is older than the one a new build follows. That number says
which updaters can check the new build, and here its own does. Everything else is asked as always.
PUBLIC_KEY may hold the keys of both builds one after the other, when they were signed with different ones.

Passed on a real read-only FAT volume in a Linux VM, including the clean
volume flag afterward, and on A, B and C (record). A build that does not start
far enough for SSH still needs L2+R2 or a reader.

A, B and C use a development key that the owner approved on 2026-12-21. It is for
these units only. The owner chooses another key before any public release.

## Updating on the handheld

*Built 2026-12-22. Works on C the same day ([results](#on-c)). Not yet done with real hands.*

A tester copies one `.birdupdate` file to the top of the games drive
(BIRD-DATA), opens **Settings > System > Software update** and confirms. Nothing looks for the file
at boot or in the menu.

| Step | What happens |
| --- | --- |
| Find | The newest file signed by a key this build trusts. Other files are passed over |
| Hand over | The running build checks only the signature and that the number is higher, then runs the installer carried inside the signed update |
| Ask | "Install this update?" with the version and commit. A installs, B cancels |
| Check | Battery 30%, or 20% while charging. Free space on BIRD-DATA for two unpacked copies |
| Install | Unpack to `Bird/incoming/update`, then [installing a build](#installing-a-build) steps 2 to 5 with `offline.py`. Remove the unpacked copy and the file. Restart |
| Keep or go back | The next **Settings > System > Software update** asks "Keep this new version?". A accepts it. B, then A, goes back and restarts. L2+R2 can also go back |

**What can never change after a build ships** is small: the menu entry, the
signature check, the version comparison and the file format (a ZIP of the
signed bundle). Everything else comes from the update being installed, so a
later build can change the kernel, the layout checks or the screens without
stranding older testers. `handheld.py pack` refuses a bundle without the
updater and a trust file, for the same reason. The whole list is in
[what a later build may change](#what-a-later-build-may-change).

The release carries [handheld.py](../kernel/rocknix/provision/handheld.py),
`offline.py`, what they import and `trust.pubs` in `update/` on BIRD, outside
`bird/`, so no boot reads or hashes them. `finalize_layout(rescue_key=...)`
writes the trust file. The updater runs only on the full system, so it uses
nothing from the early BusyBox. It never writes saves, settings or STORAGE.

A power cut leaves the old or the new build selected. Running **Tools >
Update** again resumes or finishes. A half-written build that nothing
describes is removed before the next install, so it cannot fill BIRD.

The guest's power cuts found one fault in `offline.py`, which `bird-update.py`
shared: on FAT, a cut just after a rename can leave the new name empty, and
every later attempt then stopped on an "unexpected partial file". An empty
file in a half-written build is now written again.

**Optional parts** ([choices](CHOICES.md#updates-and-the-signature-approved)). A
build signed with `--packs alpha-layout.json` lists every pack and what each
needs. An update drops only the parts a card left out
([the rule](CHOICES.md#what-an-update-keeps)) and offers the ones that are
[new](CHOICES.md#new-parts-in-an-update). After choosing more, copy the
same update file again and **Settings > System > Software update** adds them, without unpacking the rest.
[Deleting or adding one part](CHOICES.md#delete-or-add-one-part-on-the-handheld) uses the same code. Builds without packs
work as before.

Long checks show the amount read, so the screen never stands still. **Keep**
hashes the new build's files and deletes the old one by name and size, without
reading it again.

To publish, sign the bundle as before and pack it:

```sh
python3 -B kernel/rocknix/provision/offline.py build-sign BUNDLE KEY --build N --follows M
python3 -B kernel/rocknix/provision/handheld.py pack BUNDLE birdos-VERSION.birdupdate
```

The first image is assembled from the same bundle with
`image.py --signed`, which puts the
signed description on the card. An image without it cannot take updates.

[test-handheld.py](../kernel/rocknix/tests/test-handheld.py) covers keep, go
back, cancel, refusals, low battery and space, a damaged file, a replaced key
and a death at every write.
[check-update-guest.py](../tools/cloud/check-update-guest.py) runs it on an
emulated card with real buttons and power cuts, with Linux 7.0.11 (Ubuntu's 6.8 before
2026-12-23) and Ubuntu's Python rather than ours.

### What a later build may change

*Gone through on 2026-12-25 for the first public build. In no build yet.* Whatever that build's updater refuses, it refuses
for ever. An update has two halves. The **old half** runs in the installed build: it finds the file, checks the signature, unpacks
`update/` and starts the installer in there. The **new half** is that installer. It comes with the update, so its rules can change with every build.

| The old half refuses | Could a later build need it? | So |
| --- | --- | --- |
| A file without a signature by one of its keys | Yes, once a key is replaced | Stays, it protects the card. Sign with a key that every public build knows, or keep a build in between |
| A name other than `*.birdupdate`, a file that is no ZIP, `build.json` over 1 MiB, `build.sig` over 8 KiB | No | Fixed format |
| `build.json` without `release`, `build`, `follows`, `boot`, `runtime` (each file with size and SHA-256), or with a release name other than `v` and a digit first, 64 characters at most | No. More words are fine | Fixed format |
| An update without `update/handheld.py` and `update/trust.pubs` | No | Fixed format. It is started as `handheld.py apply FILE KEYS` |
| A build number that isn't higher | No | Going back is its own way |
| Two files on one block, a damaged list of used blocks | No | Stays, it protects saves |
| A card where the selector names another build than the running one | No | Stays: "restart first" |
| Over Wi-Fi: a file more than 2 MB and 1 KB for each file longer than what is signed | Yes, with new kinds of files | Every file inside is named in `build.json` or `along.tsv`. **Loosened:** it may be shorter, and the answer may say more |
| Over Wi-Fi: less room than the file and two unpacked copies | Perhaps | Stays. A copied file goes on, there the new half counts |
| ~~A loader it doesn't know, while an older build is still beside it~~ | Yes, after a loader write by hand | **Removed.** Which loaders are fit is the new half's to say |
| ~~A line in `along.tsv` that it doesn't know~~ | Yes | **Loosened:** passed over |
| ~~The newest file on the card needs a build in between, which is there too~~ | Yes | **Loosened:** that build comes first |
| ~~Another kernel number, or a word it doesn't know, in the description of a build it goes back from and deletes~~ | Yes, with the first new kernel | **Loosened:** only handheld model, chip and card layout count |

Going back also makes the old build read what the new one left. A larger STORAGE is no reason to refuse any more, and L2+R2 calls the
newer build's file another version, not a damaged one.

**The new half has to read every public build before it.** It compares an installed build only with that build's signed list. Up to now it also held it to
the new build's own rules, so a kernel other than 7.0.11 would have stopped every update for good. Its remaining rules, for whoever changes them:

- **Loaders:** `LOADERS` never loses one that a public card may hold. A replaceable part that needs a newer locked part has to refuse
  before it writes.
- **Room:** at most [56 MiB on BIRD](UPDATE_SPACE_BUDGET.md#a-builds-half-of-bird). BIRD-DATA has no limit of ours: it asks for free space in MB.
- **What it runs on** is the old build's Python, `bird-store`, `bird-scope` and kernel. Use nothing that the oldest build after `follows` lacks.
- **Card layout:** `bird-layout-v1-A`, both partitions, their formats and `Bird/runtime/storage.ext4` stay.
- **The contract** in the description may get more words, but none that sorts between `layout` and `model`, and no list. L2+R2 looks for
  those two side by side. Signing refuses the rest.
- **Settings and names on the card** stay readable for the build before, because a person can go back ([names](#names-a-card-has-written-down)).
- **Keys:** at most three for a build, six for two builds together. A build must trust the key that signs it: the next update checks
  the installed build with that build's own keys. So **the first build with new keys keeps the signing key as its third**, and the build after drops it.
  Signing refuses anything else. A build that drops a key can still delete the build before.

**A build in between.** `follows` is the lowest build number that may install directly. Raise it only when nothing else works. For
copied files the person needs both. For Wi-Fi every build carries its own address in `update/newest`: a release that some cards can't take gets
a new address, and the old one goes on naming the last build that they can.

**The check before every release.** `release.sh` runs [check-update-path.py](../tools/system/check-update-path.py) with the update file of each
public build, which lie in `public` beside the release keys. The updater inside each has to install the new build, go back, delete it, install it
again and keep it, with every loader that build was signed for. [test-update-path.py](../kernel/rocknix/tests/test-update-path.py) does the same with a
made-up later build: another kernel number, a file for the loader, a second system file, other build inputs, more words in the
description, new keys. `check-update-guest.py --later` runs that one on an emulated card with FAT32 and exFAT (passed 2026-12-25), and
with `--since 1bb4ab6a` it starts from build 20's updater (passed, 2026-12-25): with `START` and two files nobody knows beside the kernel, it installs,
goes back, installs again and stays. Small builds. No handheld has run it.

### Looks and languages that come along

*For the build after 20. Host tests and emulator, in no build.*

A menu look fits one [menu tree](FRONTENDS.md#choosing-one-and-keeping-it), and a language file one set of English texts.
The update file carries the languages, in `along/`, and **no looks**: people download only the looks they chose
(2026-12-25). It lists them all. The looks lie beside it in the same release, each under its own name, `linnet-21.birdapp`.
A card takes only what it has:

| On the card | Taken |
| --- | --- |
| A look with a smaller number | The new one. `bird-store index` then names it in the list of apps and deletes the older one |
| A look that isn't there, or has this number or a higher one | Nothing. An update never adds a look |
| A language file | The new one, if it differs |
| Any other app, a language or look of somebody else | Nothing |

| How the person updates | How the card's looks come |
| --- | --- |
| Over Wi-Fi | After the update file, those the card has, about 0.9 MB each |
| With a computer | Copy `NAME-NUMBER.birdapp` to the top of BIRD-DATA beside the update file. The copy goes once the list of apps names it |
| Later | Open Updates. It says which are missing, and fetches only them, or takes them from the top of BIRD-DATA |
| All looks onto a card of ours | [One command](#every-look-on-a-development-card) |

- **What counts is signed.** `update/along.tsv` in the signed build lists each file with its size and SHA-256. The looks also
  have the apps key's signature inside, as from the store. Their number is the build's number, so it always goes up.
- **A look never holds up an update.** One that isn't there, is damaged or doesn't come over Wi-Fi is left for later. The old
  one stays on the card and goes on working if it was made for the same menu tree. Otherwise the new build starts with our menu,
  the last screen of the update says "THE THEME IS OFF FOR NOW" and why, and Updates says how to get its new version. The look has to be chosen
  again then. A start does nothing for any of this.
- **No update waits for a look's room.** Over Wi-Fi a look is fetched only if it fits beside the update. The first lost connection
  ends the fetching of looks, and B goes on without them.
- **During an update the old build's `bird-store` runs.** Once the apps key is replaced it can't use the new looks, and passes over
  them. So a look counts as taken only when the list of apps names its number. Otherwise the file waits in `Bird/apps`, the person's copy
  stays, and Updates offers it to the new build ("NEW VERSION OF 1 THEME"). B there goes on to everything else.
- **They come last,** once the new build is the one that starts, and just before the chosen look is made part of its start.
- **If one is there but did not get into its place,** a full card for example, the screen says so and why, the others still come,
  and an update file that holds one of them (a language) stays. Updates then asks "FINISH THIS UPDATE?" until everything that is there is in its place.
  A damaged file that came over Wi-Fi is deleted, so the next try fetches a new one.
- **After a cut** in between, Updates goes on. A look whose file is there but not yet in the list of apps counts as missing. The
  menu is ours then, and the look has to be chosen again. A cut in the moment before the copy at the top of BIRD-DATA is deleted leaves that copy there.
- **Going back** to the older build starts our menu, as always. The older look is gone by then if the new one had come.
- **A look we may not pass on** (Art Book Next, whose art can't be) isn't in the list. It goes on working while the menu tree is
  the same. Otherwise the update says that the birdOS page has its new version.
- **Over Wi-Fi** the half that fetches is the *running* build's, which nobody can repair any more. So it skips what it doesn't
  know in the list, and whatever goes wrong with a look means "without this look".

#### Every look on a development card

`release.sh` leaves all of them in `OUT/along/apps`. With the unit's `bird-usb.sh` wrapper, or any SSH to it:

```sh
tar -C OUT/along/apps -cf - . | bird-usb.sh run 'tar -C /storage/bird-data/Bird/apps -xf - && bird-store index'
```

A card holds at most 64 apps and looks together. Name some files instead of `.` to put only those on.

`release.sh` makes them in its `sign` step, looks only when KEYS holds `apps.pem`. By hand: `card-themes.py --number BUILD`,
`generate-launcher-menu.py --languages`, `finalize_layout(along=...)` and the folder as the last word of `handheld.py pack`,
which refuses files other than the signed ones. The power-cut checks are the cases `along-install` (a look beside the file),
`along-wifi` and `along-later` (the look comes to a build that is already kept).

### Names a card has written down

A card keeps names of ours in its own files: roots in `Bird/state/home-tiles`, values of a setting, parts and
hidden rows in `Bird/choices.txt`, cores in `Bird/state/play-choices`. A build that no longer knows such a name ignores it, and
for tiles the whole line, so the person's choice would be silently gone. Therefore:

- **The name stays, the label changes.** What people read is a column of its own in `launcher/menu.tsv`.
- [launcher/kept-names.tsv](../launcher/kept-names.tsv) lists every name. `test-kept-names.py` fails when one is gone,
  until its line says what carries an old card over, or why nothing is lost.
- Carrying over is built with the first name that needs it. None does so far, so no start pays for a map.

### Arcade games

An arcade core asks for exact game files, and a newer one can ask for others. Then a game that worked stops after the
update. A new core ships only if the files of the released one still start, or the update names what stops.
[arcade-games.py](../tools/system/arcade-games.py) compares the lists in both pinned sources and names each game:

```sh
python3 -B tools/system/arcade-games.py RELEASED.dat NEW.dat
```

Tried on 2026-12-25 with our pinned cores against their newest sources: FBNeo would stop up to 299 of 8,213 games, After Burner
among them. MAME 2003+ would stop at least 152 of 5,290, Arkanoid among them; its newest list ends in the middle, so the
tool refuses it as it is. A few of these need only a small chip that the core may do without: start one before believing the list.

### Over Wi-Fi

*Written 2026-12-24, [wireless.py](../kernel/rocknix/provision/wireless.py). In no build and on no handheld.
Nothing is published, so there is nothing to fetch yet.*

It does what a person otherwise does with a computer: put the signed `.birdupdate` file on the card.
Everything after that is the path above, unchanged. The download runs behind the menu as a
[background job](BACKGROUND_JOBS.md), so the person can go on playing.

| Step | What happens |
| --- | --- |
| Ask | **Settings > System > Software update**, when the card holds no newer file: "Look for a new version?". Until A is pressed nothing uses the network. There is no check in the background and no setting for one |
| Look | Wi-Fi comes on through [bird-phone](TRANSFER.md#wi-fi-for-a-job). One small file, `update/newest` on the release page, holds the newest build's signed description, and where its update file is and how long. The signature is checked with the running build's keys first |
| Offer | "Download it?" with version and size. Free space for the whole update is checked before anything is downloaded |
| Download | The screen leaves a job and closes. The job (`handheld.py fetch`) looks again and puts the file into `Bird/update/` on BIRD-DATA. A game stops it at once, and it goes on later where it was. Opening Updates shows how far it is and can cancel it |
| Install | Updates finds the file, as it finds a copied one, checks all of it again and asks "Install this update?". It restarts into the new version. Then "Keep this new version?" as always |

Nothing is downloaded while an update waits to be kept or a restart is owed, and "Keep this version" leaves a
half download and a finished file alone. Once a start, before its first byte, the job looks the card over
without writing to it, and stops if the card needs checking.

- **Only a release build looks.** `finalize_layout(release_build=True)` writes the address into `update/newest` of the
  build. A development build has no such file, and its screen is the old one.
- **Start-up is untouched.** The code is read when Updates is opened. Outside `bird/`, so no start hashes it.
- **What the page can do.** Nothing that a signed file couldn't. A changed page can hide an update or make a download fail. The
  length has to fit the signed list of files, so it can't fill the card either. curl takes `https` only, and says `birdOS` to the server
  and nothing about the console.
- **Power cuts.** The whole length is marked used on the card before the first byte, as for unpacking. Every 4 MB
  the bytes are flushed and then a note of 13 bytes is overwritten in place, so a kill leaves at most that much
  to write out before a game starts. The next try goes on from the note, never from the file's length.
- **A damaged file** goes, so that the next look fetches it again. Files of older builds go the next time Updates is opened.
- **Free space:** the file and two unpacked copies, about 1 GB for today's 313 MB, as for a copied file.

**To publish one:** `release.sh` with the release keys also writes `OUT/newest`. It goes into the GitHub release beside the
`.birdupdate` file. When `offer.download` names that release, the
[page workflow](../.github/workflows/pages.yml) checks the address and puts it on the page. Until then a console finds nothing
and says that there is no newer version. Taking a bad release back means naming the one before it.

[test-wireless.py](../kernel/rocknix/tests/test-wireless.py) runs it with a real curl against a pretend page: broken and slow
connections, wrong keys and lies about length and address, B at every wait, the job ended at every step. The power-cut check is case `wifi-install` in
[check-update-writes.py](../tools/cloud/check-update-writes.py). It passed on 2026-12-24, when the screen did the download itself, with small builds in the emulated console: 65,025
cuts from the first byte of the download to the end of the install, 619 different cards, no file on blocks marked free, and pressing
A again got every card tried to the new build with all 120 saves made in between. **It has not been run since the
download moved behind the menu.**

**Owed on a handheld.** No release is needed: serve `newest` and the update file of a signed build from a computer on the same
network, lay a changed copy of `wireless.py` over the unit's own until its next start, and open Updates in the menu:

```sh
f=/flash/bird-releases/RELEASE/update/wireless.py  # Over SSH.
{ cat $f; echo 'PROTO = "=http"'; echo 'def place(card): return "http://COMPUTER:8000/newest"'; } >/run/wireless.py
mount --bind /run/wireless.py $f
```

- **UW1** A 313 MB download behind the menu, beside the same file copied by hand. Also how fast it comes, against `curl` alone.
- **UW2** A game started during the download: how long it takes to open, with and without. It goes on after the game.
- **UW3** The lid closed during the download: it goes on. Out of range and back: it goes on. The radio is off once it has ended.
- **UW4** A wrong clock and the first start of Wi-Fi after power-on: `https` works once the clock is set.

### A testers' channel

*For build 38. In the emulator only, on no handheld, and nothing is published.*

A few testers get development builds as they are made, over the same path as above.

- **The card says so.** `Bird/state/testers` is 512 bytes on BIRD-DATA, blank on every other card. The page fills it for
  a card made from a testers' link: `bird-testers 1`, the folder to look in and a key. With it the console looks there
  and nowhere else. Updates then offers `X  LEAVE TESTERS' UPDATES`, which blanks it.
- **Everything there is encrypted** (AES-256-GCM, [unlock.py](../kernel/rocknix/provision/unlock.py) through the system's
  libcrypto). A big file is in 8 MB pieces, each tied to its number and their count. Nothing of a piece is used before
  its tag is right, a broken download goes on at a whole piece, and the finished file's signature is checked as ever.
- **The key opens updates only.** It is made from the link's key and can't be turned back into it.
- **Publishing** is a step of the testers' page, which is not on main yet.
- **By hand,** and for a card whose build doesn't look yet: the page's Updates has the file to download, opens it in
  the browser and saves the `.birdupdate` for BIRD-DATA.

### Supported loaders

`LOADERS` in [offline.py](../kernel/rocknix/provision/offline.py) lists the loaders
a card may hold: `fe50103b`, which new cards get, `3b970cbb` (Loader 2, on A from
2026-12-23), `3fa22401`
(Loader 1, A's way back), and on `main` since 2026-12-23 `1c9d2aa6`
(`next-b` with [bird-boot](../kernel/bird-boot/README.md), on A since 2026-12-24), and since 2026-12-25 [`43ded73e`](../kernel/bird-boot/README.md#the-second-loader-file), on no card and dropped since. A build is signed for
all of them. An install or repair needs the exact bytes of one, and a build signed for
that one. Nothing in the updater writes a loader.

Two rules since build 15:

- Builds already on the card are not asked whether they were signed for its loader. The
  running build stays a valid base, and going back stays possible, after a loader change.
- The new build's half checks the loader, not the installed half. Builds up to 15 check it
  first and know only `fe50103b`, so on Loader 1 or 2 **Tools > Update** refuses there before the
  new build's code runs. Such a card takes its next update
  [over the developer link](#over-the-developer-link), whose tool brings its own updater.

For the build after 20 a third: Keep and going back don't ask for the loader at all. Both builds started on this card, and a build
that doesn't know a later loader could otherwise never make room for the next one.

**With `next-b` on the card**, by the build that is installed. All loaders end below 0.6 MB, and BIRD starts at 16 MB.
Before that loader is written, a build that knows it should be installed, build 18 or later:

| | 15 | 17 | 18 and later |
| --- | --- | --- | --- |
| Next build from Tools > Update | Refused | Works if no second build is on the card | Works |
| Keep or go back in Tools > Update | Refused | Refused | Works |
| The same over USB with `main`'s `bird-update.py` | Works | Works | Works |
| Installing this very build again over USB | Refused, it is not signed for `next-b` | Refused, the same | Works |
| `offline.py build-repair` in a reader, without `--loader` | Works, it can't see the loader | Works | Works |
| L2+R2: go back, or repair from its bundle | Works, it never asks for the loader | The same, but it can't replace a [damaged SYSTEM](#two-files-on-one-block) | Works |

Checked in the emulated console with `check-update-guest.py --link` for 15's and 17's updaters. The starts themselves went
through bird-boot on the emulated board (`check-update-writes.py --bird-boot`, small builds): twice each from 43 power cuts in install, going back,
keeping, and L2+R2's repair and going back, all without U-Boot's help. The real builds' files are not in that. An LZ4 kernel, as in
builds up to 13, is U-Boot's to start, which `next-b` keeps behind bird-boot.

Such a card is checked in the emulated console (2026-12-23) with
`check-update-guest.py --link 607a8df1`: two old builds that carry build 15's own updater and
are signed for the first loader only, on a card with the second. Random bytes of the real
lengths stand in for both loaders. Build 15's **Tools > Update** refuses and changes nothing.
Over the link, install refuses while an older build is there, accept removes that one, and
install puts the new build beside build 15. Going back works from **Settings > System > Software update** and over
the link, and installing again after it. Keep and the update after that work from
**Settings > System > Software update**. Ten power cuts, in accept, install and keep, each end in the kept build
after the same steps again. All of it passed again on Linux 7.0.11 with the
[power-cut fix](#power-cuts-between-two-writes).

A reader install or repair with `offline.py` can't see the loader. Name it with `--loader`
when it is not `fe50103b`.

### On C

2026-12-22, v0.1.0-alpha.1-if526a73 (build 9) to -i394ff33 (build 10), test
key, both of the same system code. Menu and answers were driven over USB with
[unit-ui.py](../tools/system/unit-ui.py), and the screens read back from the
framebuffer.

| Check | Result |
| --- | --- |
| Settings > System > Software update without a file | "No update file found". B returns to the same menu row |
| A file signed with another key | "This update can not be used, signature verification failed" |
| Install from a 313 MB file | 61 s from A to the new build answering over USB, n=1. The file and the unpacked copy are gone |
| Go back | 37 s, n=1 |
| Keep | 19 and about 29 s, mostly verifying both builds. The screen does not move meanwhile |
| Forced restart (`sysrq` b) during an install | Six points: three while unpacking, then writing SYSTEM, writing BIRD, and after the description but before the switch. The old build started each time |
| Install again on those leftovers | 74 s. Every file matches the signed bundle, nothing is left over |
| Saves, states, games, settings | 620 files identical before and after |
| Start-up and restart | Menu 140 ms [138 to 144], n=8. Restart to next kernel 2.32 s, n=8. Unchanged |

Still needs hands: the screen the right way up, the printed A and B buttons, a
real power cut, and L2+R2 on a trial build made by this path.

The full list (layout A, two test-key builds assembled with `--signed`):

1. Settings > Applications shows UPDATES (Tools > UPDATE up to build 15). With no file it says so, and A or B returns to the menu.
2. Copy the file to BIRD-DATA from a Mac, install it. The screens are readable
   and upright, A and B match the printed buttons, the console restarts into
   the new version. Time it, and note the free space used.
3. Settings > System > Software update: keep it. Repeat with another file and go back instead.
4. Pull power once during "Installing", start, run it again.
5. A file signed with another key is refused. L2+R2 on a trial build offers to
   go back.
6. Saves, settings and games are unchanged. Cold boot medians are unchanged.

## Recovery

### Switching back

Available from step 5 until step 7. Reselect the old build by replacing the
selector, after checking the old build's files. Three ways in, in this order:

1. The running new build, from the update screen or over SSH.
2. L2+R2 at power-on, if the new early archive runs. It goes back only to a build with a
   lower number that is whole, and only while the current build's description and its rescue
   tool are. Its other files may be damaged: seen in a guest with build 20's code. When two builds are
   present, the [rescue tool](#rescue-tool) offers to go back before the card
   is exported.
3. A Linux card reader, using today's `revert`.

### Repairing the installed build

Available at any time with the update file of the installed build: the `.birdupdate` at the
top of BIRD-DATA. Hold L2+R2 at power-on. With that file on the card it asks at once,
otherwise the screen says which file to copy over the USB cable, and it goes on when the
computer ejects the card. The device
verifies it and rewrites only missing or damaged files, then the selector.
Builds up to 20 have no such way: L2+R2 repaired only from a bundle that our own tools copy to
`Bird/incoming/`, and otherwise showed an empty blue screen.
Saves, settings, STORAGE and unknown files are not touched. If the computer
cannot be used, the running system can do the same when it still starts.

### What each failure needs

| Failure | What the user sees | Recovery |
| --- | --- | --- |
| Bad download, wrong signature, wrong loader or no space | Update refused, nothing changed | Get the right bundle or free space |
| Power cut while staging | Old build starts | Repeat the install |
| Power cut during the switch | Old or new build starts. Rarely, neither | Reader repair if the selector or FAT is damaged |
| New kernel fails before Linux | Up to two safe retries of the same build, then a stop | Reader, switch back. See [loader options](#loader) |
| New kernel hangs in Linux before the early archive's rescue check | Dark or frozen screen, or repeated restarts: a panic restarts the same build after 5 s, and the loader's watchdog covers only the time until Linux takes it over | Reader, switch back |
| New SYSTEM does not mount or storage never becomes ready | Boot stops with a recorded reason, then the [early watchdog](../kernel/rocknix/stock-root/bird-early.sh) shows a message, keeps a record and powers off within about 50 s (on `main`, not in build 13) | L2+R2, switch back or repair |
| Menu works, a game or service does not | A regression | Switch back before acceptance, a newer build after it |
| Boot file in `bird/` damaged later | Boot stops and writes `bird-loader-failure.txt` | L2+R2, repair |
| SYSTEM damaged later | Read errors or failed launches. Boot does not detect it | L2+R2 checks every file and repairs what is damaged |
| Kernel, archive, DTB or selector damaged later | No menu and no rescue screen | Reader, repair. [A design](#an-automatic-way-back) |
| BIRD filesystem or loader damaged, dead card | No start | Reader and the card's own backup, or a new card |
| STORAGE or DATA filesystem damaged | Settings or games missing | Data recovery. An OS repair never reseeds STORAGE |
| Accepting is interrupted | New build runs, part of the old remains | Repeat accept |

**The remaining hole** is a kernel or early archive that does not start. No
code from the new build can fix that, and the loader cannot choose the
old one ([a design for it](#an-automatic-way-back)). Until that changes, start every kernel, DTB, archive or loader-limit
change from cold on C before publishing it, with a reader at hand.

### Rescue tool

*Built 2026-12-21 and in every build since build 4. Card mode and going back worked
on A. Repairing a damaged build ran only on a host and in a guest.*
[bird-rescue.c](../launcher/bird-rescue.c) reads the same signed description
as `offline.py` with the public key and contract compiled in. It repairs the
installed build and switches back. It never installs a newer build, accepts
one or deletes a build. Those stay in `offline.py`.

- **Hold L2+R2 with an update on trial.** It shows the previous build: A goes
  back and restarts, B goes on to the next line. No answer for 60 s means B.
  The old build is checked completely before the selector changes.
- **With an [added theme](FRONTENDS.md#choosing-one-and-keeping-it) chosen it asks first "START WITH THE BUILT-IN MENU?"** (host-tested, not in build 17).
  A writes the build's own signed start file and restarts. The build's description, that file and the build's own start
  archive are checked for this. A start with a theme never reads that archive, so nothing else would notice damage to it
  before our menu needed it. Then nothing changes, and it goes on to the next line.
- **Hold L2+R2 with the update file of the running build on BIRD-DATA** (after build 20, host and guest). It asks "REPAIR
  FROM THE UPDATE FILE?". A checks every file of the build and writes only what is missing or damaged, straight
  from that file, so there is no second copy and the card needs room only for what it writes. It ends with "THE SYSTEM IS
  REPAIRED" or "NO SYSTEM FILE IS DAMAGED", and restarts. The update file stays. Another build's file, a damaged one or
  one that stopped half-way changes nothing.
- **Without such a file, or after B, the screen names the version to get, where, and to copy it to BIRD-DATA over
  the USB cable.** Above that stands why a file on the card can't be used. After the computer ejects, it looks again and asks the same
  question. Without a computer for 15 minutes the handheld turns off. In these steps the screen never turns plain
  blue or red. It does when BIRD's copy of the tool itself is damaged, and for a developer's own card mode.
- **Eject after copying the exact bundle to `Bird/incoming/<id>/`.** It checks
  the signature, that the bundle is the running and selected build with the
  same options, the space, and every replacement byte. Only then does it write
  runtime files, boot files, `.complete`, the description and the selector.
  Each file is flushed and read back before its rename. It then removes the
  bundle files it named and restarts. The result is in `Bird/log/rescue.txt`, which
  replaces the last one as a runtime file does. Up to build 19 the old log was emptied
  in place, and a cut just then could leave its name on free blocks.
- **A refusal changes nothing** and hands the card back with the red screen. A
  power cut at any point is fixed by repeating the same repair.
- If BIRD's copy of the tool is damaged, card mode uses the bundle's copy,
  under the same digest. No other program can take its place.

`image.py --rescue-key PUBLIC_KEYS` (and `payload.finalize_layout(...,
rescue_key=...)`) adds the tool to a layout A release and pins it. Without
it the release has no tool and card mode works as before. See
[signing keys](#signing-keys).

[test-bird-rescue.py](../kernel/rocknix/tests/test-bird-rescue.py) compares
its repair byte for byte with `build-repair`, stops it at every change, and
covers wrong keys, signed but malformed descriptions, other variants, layouts
and selections, low space and ambiguous names.
[check-rescue-guest.py](../tools/cloud/check-rescue-guest.py) runs the shipped
AArch64 program on an emulated SD card with FAT32 and exFAT: repair from a bundle and from an
update file that is there, comes over the cable or is damaged, both
buttons, and power cuts inside each write and after each point of no return.
The kernel there is Linux 7.0.11 without our other drivers, and USB export is not emulated.

**Rare standstills in these guests came from the emulator, not from birdOS.**
About one run in fifty stopped for good, always at another point. One was caught
on 2026-12-22 in a power cut repair. The guest slept until its next timer. QEMU
8.2.2 held that timer in its list, minutes overdue, with a finished card
transfer waiting, while its main loop slept without a limit. When a debugger
touched it, the same run went on and passed. A handheld has no such loop, and
neither tool waits without a limit for anything but a card write. Our guests now
[touch QEMU every 5 seconds](../tools/cloud/guest_diagnostics.py), so a missed
wakeup costs seconds. Another wait was the test's own: its power-cut watcher
looped on a finished tool. It is fixed too.
Host tests cover the pinning on its own. A complete release built with
`rescue_key` needs the Mac's SYSTEM build and has not been made.

### Signing keys

The alpha trusts two keys: the **release key** and an **offline spare**. A
signature from either one alone is accepted. A trust file is just their public
keys one after another (one to three; six where two builds' keys count together), and the rescue tool and `offline.py`
both take that file. A, B and C keep the development key.

To create them, on the Mac, never inside the repository:

```sh
for k in release spare; do
  openssl genrsa -aes256 -out birdos-$k.key 4096
  openssl rsa -in birdos-$k.key -pubout -out birdos-$k.pub
done
cat birdos-release.pub birdos-spare.pub > birdos-trust.pubs
```

For `tools/system/release.sh` put an empty file named `release` in the keys folder beside them. It gives the build the
settings people start with ([Auto sleep](RECENT_GAMES.md#going-on-after-power-off)), and two keys without it are refused.
The development keys never get that file.

Keep the spare somewhere the release key never goes, and back both up.

**Replacing a lost or leaked key.** The keys a console trusts are part of its
build, so a new build changes them. Sign it with the surviving key and give its
rescue tool the new pair. Until it is accepted, the trust file given to
`offline.py` also lists the old key, because the previous build is signed with it.

- *Lost* key: the transition build may keep listing it (three keys), so L2+R2
  can still go back. Drop it in the build after.
- *Leaked* key: drop it at once. That one update cannot be undone from L2+R2.
- *Both replaced* though neither is lost: the build trusts the two new ones and the old key that signs it. Signing refuses
  a build without that one, because it would install and never take another update.
- Both lost or leaked: there is no path. Testers need a new image.

**Limits to know before shipping:**

- A console gets new keys only by installing a build that carries them, with
  the [updater](#updating-on-the-handheld). It needs a build that still starts.
- **A leak cannot be called back.** A console stops trusting a key only after
  it installs the replacement. Because either key alone signs, whoever holds a
  leaked one can also publish a build that drops the other.
- Signatures protect against altered downloads. Whoever can write the card can
  replace everything on it, keys included.

**Needs C** (or a disposable card, layout A, with a test-key build):

1. L2+R2 with one build and no update file: the screen says which file to get. Copy it over the cable, eject, A: "NO SYSTEM
   FILE IS DAMAGED". Is every line inside the screen and readable? Then again with one damaged file.
2. L2+R2 with an update on trial: the question is readable and upright, A
   and B match the printed buttons, and the old build starts.
3. Damage one file in `bird/` and SYSTEM, copy the bundle over USB from the
   Mac to BIRD-DATA, eject. The build is repaired and starts. Time it.
4. Pull power during step 3's repair, then repeat it.
5. A bundle signed with another key: red screen, card returned, no change.
   One signed with the spare: repaired.
6. Cold boot medians with and without the tool agree within variation.

### Power cuts between two writes

**Fixed in source on 2026-12-23, in no build yet.** Builds up to 15 have the fault, in their
own go back too. Linux's FAT driver does not replace a file in one step on the card. A rename
over an existing file first marks the old one's blocks free, and names the new ones one to
three writes later. A power cut between the two, and then `fsck.fat -p -a`, the check at every
start, left an **empty `extlinux.conf`: no start, and no help from L2+R2, only a card reader**.
In the same way a new build's folder, or a kernel, could belong to nobody for a moment.

What [offline.py](../kernel/rocknix/provision/offline.py) (install, go back, keep, repair) and
[bird-rescue](../launcher/bird-rescue.c) (repair, go back) do now:

- **Exchange, then delete.** A file that exists on BIRD swaps its name with the new one
  (`renameat2`, `RENAME_EXCHANGE`), which frees nothing. After a sync the old file is deleted
  under the scratch name. Both selectors are in the folder `extlinux`, whose few entries share one sector,
  so the card takes the swap in one write.
- **No second way.** Before the first change to BIRD two empty files are exchanged there.
  If the system refuses, the update stops with "this system can not replace a file safely"
  and nothing has changed.
- **One sync for everything**, not the folder first. The folder alone put a name on the card
  before the blocks it names.
- **Tidy first.** Every run deletes what a cut left: the scratch files, and the `FSCK*.REC` files
  in which the check at start keeps blocks without an owner.

[check-update-writes.py](../tools/cloud/check-update-writes.py) proves it with Linux 7.0.11 and
the updater and rescue tool as they are. It logs every card write of a run, then takes the
card as a power cut after each of them would leave it, for file tables and folders after each
512-byte sector. Each time the loader's three files, and after the start-up check the whole
selected build on both volumes, must be there, and installing and keeping the update afterward
must end with exactly the right files:

| Run | Cut points | Lost blocks, at most | Really started, twice each |
| --- | --- | --- | --- |
| Install | 51,424 | 65 KiB | 15: 9 old build, 6 new |
| Install on a nearly full BIRD | 52,170 | 65 KiB | 15: 9 old, 6 new |
| Go back, from Tools > Update or over USB | 16 | 0 | 14: 6 old, 8 new |
| Install again after going back | 25,687 | 0 | 14: 8 old, 6 new |
| Keep | 151 | 4 MB, the build being deleted | 3: all new |
| Rescue tool, go back | 16 | 0 | 14: 6 old, 8 new |
| Rescue tool, repair | 21,492 | 0 | 1, the repaired build |

All of them passed on 2026-12-23. The real starts are the first and last write, every write
while both selectors exist, and the one that loses most. Each goes through
our own U-Boot proper on the emulated handheld ([README](../tools/cloud/README.md#update-writes)),
Linux 7.0.11 and the early archive's own check of BIRD, which then hashes the whole build. Not in it:
the first stage, BL31, birdOS's full kernel and the real builds' files. The Python was Ubuntu's; ours
uses glibc 2.41, which has the same call.

The code before the fix fails the same check. After a cut at one of three writes of a go back
the card starts once, the check at that start empties the file, and the next start finds
nothing. Its install could leave the whole kernel without an owner, and nothing ever deleted that.

**With an added theme**, on `main` after build 17, at every card write too (guest, small builds, 2026-12-23):

| Run | Cut points | Really started, twice each |
| --- | --- | --- |
| Choose a theme | 3,348 | 15: 9 our menu, 6 the theme |
| Change to another | 3,396 | 14: 8 old, 6 new |
| Renew an updated one | 3,394 | 14: 7 old, 7 new |
| Back to our menu, in Themes | 74 | 13: 8 the theme, 5 ours |
| Back to our menu, with L2+R2 | 16 | 14: 8 the theme, 6 ours |
| Install a build, the theme chosen | 54,939 | 29: 10 old with the theme, 12 new with our menu, 7 new with the theme |
| Keep, go back | 100, 28 | not started |
| Rescue tool, repair | 22,105 | 1, the repaired build |

Every cut leaves the old or the new choice, with its archive whole. After an install that is cut between the new
start file and the theme's, the new build starts with our menu, and the theme has to be chosen again.

[A theme the person converted](ES_THEMES.md#a-persons-own-theme-in-the-start) and a look's digits, on `main` for the build after 20 (guest, small builds, 2026-12-24):
choosing one, 82 cut points; an update with it chosen, 44,415; the digits written over the archive that the start names, 440. Every
cut leaves an old or a new start that is whole, and doing the step again ends right. The eight steps above and the repair
were run once more with this code, all whole. On a card that stores writes in another order: 87, 7,617 and 231 cards, all whole.

**More than 32 parts.** The rescue tool reads up to 128 of them from the build after 20 on, build 20's own 32. That one never needs
a later build's description: it repairs only the build that runs, with that build's own file. After going back to 20 it
looks whether an older build lies beside it, can't read the newer description, and offers nothing, which is
what it should do. The updater has no such limit.

**Optional parts**, for the build after 20, in no build yet (guest, small builds, 2026-12-24). None of these cards was started:

| Run | Cut points |
| --- | ---: |
| Delete a part | 11 |
| Delete the last emulator, RetroArch goes too | 14 |
| Add a part and what it needs | 1,196 |
| Install an update with a new part, which is taken | 49,282 |
| Install, the same over Wi-Fi, L2+R2 repair, again with this code | 44,507, 65,853, 20,626 |

Every cut leaves both volumes sound and each part whole or absent, and doing the step again ends right. The check found
one fault: a cut while `Bird/choices.txt` is written can leave its scratch file on blocks marked free, and then every later
update stopped with "two files share a place". The scratch file now counts as the updater's own and is
[moved away](#two-files-on-one-block). Builds up to 20 have that window of one write, when an update writes the list.

**A card that stores writes in another order.** Between two flushes a card with a cache of its own may store them as it likes, and a cut
then loses any of them. `--shuffle` gives the guest such a card and looks at the cards with one or two of the writes since the last flush missing, or one stored
before all others. It found that `syncfs`, which the updater used, never empties that cache on FAT and exFAT: the update as it was could publish a build with a damaged file.
Now every step ends with `fsync` too. A's and C's cards tell Linux they have no such cache, so nothing changes there, and Linux skips the flush.
On `main` for the build after 18 (guest, small builds, 2026-12-24):

| Run | Cards looked at | Really started, twice each |
| --- | ---: | ---: |
| Install, one write missing or early | 6,042 | not started |
| Install, up to two missing, a sample | 3,749 | not started |
| Install on a BIRD full of holes | 7,945 | not started |
| Install again after going back | 643 | 35 |
| Go back, over USB, with L2+R2 | 51, 60 | 29, 34 |
| Keep, delete the new build after going back | 193, 237 | 12, 12 |
| L2+R2 repair, also with a theme | 2,582, 2,634 | 4, 4 |
| Theme: choose, change, renew | 1,741, 1,677, 1,678 | 27, 29, 29 |
| Theme: leave, with L2+R2 | 81, 60 | 30, 33 |
| Theme: install, keep, go back | 7,329, 193, 72 | 56, 12, 28 |

36,967 cards, and 374 of them started. Every one holds the old or the new build whole (after a cut in a repair, a start file that can be read), and installing or repairing again ends with the right files. From the worst cards of each step that `bird-update.py` or
Themes can repeat, 120 new saves were made first, and all were kept. A file whose blocks are marked free can be left, but only
the update's own temporary ones, which the next step moves away.

Not tried: three or more writes missing, a torn sector, and a card that says it stored what it did not.

**A folder without blocks on BIRD.** When Linux removes a folder on FAT, the file table reaches the
card before the folder that named it. After a cut between the two, one pass of `fsck.fat` turns it into
a folder without a cluster. Linux 7 reports that as damaged and makes BIRD read-only, so keeping,
updating or choosing a theme stops with an error. It starts normally and no save or build is
touched. The second pass deletes the folder, the third what is left of its long name, but the start ran
one pass, so it took one or two more restarts. 73 of the 100 cuts of a small build's keep leave
one, in builds 16 and 17 too. On `main` the check at start [repeats until it finds
nothing](../tools/system/early-fatseal.c), and no cut leaves one. Only a start after a repair takes longer for it.

**A folder Linux can't delete.** The entry of a new file on exFAT can span two sectors, and the
second may follow much later. A cut between them leaves a file without a name: Linux neither
lists it nor deletes its folder. No build or save is touched, but every later update stopped
with "Directory not empty". That was 3 to 368 of about 51,400 cut points, different in every run,
all while the update was unpacked. Such a folder now goes out of the way, to `Bird/.lost-1`, where a computer's
disk check can repair it.

**A file with only its short name.** FAT keeps a long name in entries of its own, and they can lie in another sector
than the short name. A cut between the two sectors while an old build is deleted leaves `DTB.IMG` where `dtb.img` was.
Builds up to 18 then stop at every later Keep with "changed retirement candidate", and at every update, because the old build is still
there. No build that starts and no save is touched. Build 18's own check with real files found it in 8 of 337 cut points of Keep. A name can also
lose only its first part. Linux then shows the short name too, compared in the guest on every kind of card this leaves (2026-12-24). The small builds now have
70 files in `bird/`, as a real one, and every cut of Keep that leaves such a name was finished by the guest's updater, also when build 18's own Keep was cut. On `main` such a
name counts as the old build's, for the build after 18. A card that is stuck gets on with `bird-update.py accept` from `main`.

A start file that is already empty needs a card reader, or the running build writing it again
before the next restart. The Mac's older card sync (`bird-card-apply.sh`) still renames over the
selector. Card mode uses it only for builds without the rescue tool.

### Two files on one block

Seen once, on C, 2026-12-23. exFAT keeps a file's name and its blocks' "used" marks in
different places. During a series of hard resets a log's name reached the card and its
mark did not, so the next file, build 13's SYSTEM, got the same block. Days later the
routine log cleanup deleted the log, which marked the block free under SYSTEM, and an
update file took it. Build 13 was damaged. No save or game was: 2,338 files read from the
card matched earlier copies. How the mark got lost was not reproduced then (25 tries).

**How it happens** (guest, Linux 7.0.11): Linux writes changed blocks out in the order they lie
on the card. A file made while that runs can have its name written now and its mark, which lies
earlier, only the next time around. While an update was unpacked that lasted for about 19,700 of
51,442 cut points. The builds' own files were never affected, because each is synced before it
gets its name.

**What it did to an update** (guest, builds 15 and 16 as first cut): after such a cut and a
restart, a new folder of saves got the blocks of `Bird/incoming/update`, which then listed the
same files. Opening Tools > Update deleted that folder, and with it all 200 test saves. Build 15
deleted it before any check, the next one right after refusing. `bird-update.py install` began with the same deletion.

**Names first, then blocks**, on `main` after build 17. Linux flushes the free-space map before the folder that
names a deleted file, and frees the blocks only when the last user closes it. So `offline.erase`, and the rescue tool,
hold what they delete open, delete it, flush, and close it. After a cut the names are gone and at worst the space of one
old build is lost until a disk check. On BIRD, where a theme's archive is deleted, the next choice or update gives it back. Files are written the other way round: their full length is on the card before
anything fills them. Now no cut point leaves a name that leads to free blocks (guest, small builds, cut at every write),
and [check-update-writes.py](../tools/cloud/check-update-writes.py) fails if one does:

| Run | Cut points | With such a name now | Before |
| --- | --- | --- | --- |
| Remove build 13 while 15 runs, over USB, a card like A's | 113 | 0 | 4 of 151 from Tools > Update |
| Install | 42,837 | 0 | 5 with only the deletion changed |
| Rescue tool, repair | 20,668 | 0 | 1 with only the deletion changed |

Of A's case 20 cut points were played on with 120 new saves: all 120 right, also after `fsck.exfat -y`, after
removing 13 again, and after a second `fsck.exfat -y`.

One exception, found on 2026-12-24 in 65 of 21,427 cut points of installing a build again from Tools > Update: the name of the
new folder `Bird/incoming/update` can be on the card before its empty contents. It then shows what an older folder had in those blocks,
all of it free. Nothing deletes that: the next update first moves `Bird/incoming` out of the way. Tried from the first and the last of
these cuts with 120 new saves each, all kept.

**Which volume is which.** Up to build 17 (and in 18 without its own commit for this) the updater and the rescue tool ask a file whether it is on FAT with a
question that exFAT answers too since Linux 6. So replacing a file that still exists on BIRD-DATA tried an exchange,
which exFAT refuses: the L2+R2 repair of a damaged SYSTEM stopped with "could not write ROCKNIX-SYSTEM" and changed
nothing there. A missing file was repaired, which is all the check had tried. Now the volume's own number decides, and
the check damages one file and removes another. Installing, keeping and going back never replace a file there.

**The rule for what is left:** an update's own temporary files with such a fault (`Bird/incoming`,
`Bird/runtime/.*.installing` and `.*.deleting`) are never deleted. They are renamed to `Bird/.lost-1`, which frees
no block, and nothing reads or deletes them again. The updater, `bird-update.py` and the check
after every start all do this first. Then the update goes on. The space, at most one unpacked
build, comes back with a computer's disk check. Unpacking also sets each file's length and syncs
before it fills the file, on the handheld and over USB. That cut the dangerous state from 25,235
of 51,392 cut points of an install over USB to 7 of 51,452. From each of those 7, with 120 new
saves made first, the next install finished and no save was lost.

**`Bird/.lost-1` can still share blocks with saves made after the cut. Copy the saves to a computer
before any repair of that card.** A disk checker gives a shared block to one side and empties the other. With build
17's updater, a cut in "keep" and 120 new saves, `fsck.exfat` sided with `.lost-1` and emptied the whole
folder `ROMS/GBA`, 60 saves (guest, small builds). macOS's and Windows' checkers were not tried. macOS may check a
card on its own. **The way back:** copy the saves off over USB or Wi-Fi, repair the card, copy them back. At both cut
points tried all 120 were right then, the card had no fault left, and the updater worked on it again. Never delete that
folder by hand before the repair.

**Keeping the new build** had the same fault while it deleted the old one, for 4 of 151 cut points.
All 120 new saves were still right on the handheld, but build 16's updater then stops, and the repair it asks for
emptied one save at two of the four. So copy the saves to a computer before any repair. After build 16
the old build is renamed to `Bird/runtime/.NAME.deleting` first, which counts as temporary. From
every such cut point tried, "keep" then finished and no save was lost.

**Half a name.** With the full-size builds 1 of 1.2 million cut points falls inside the name of
the new build's signature, because the entry spans two sectors. In the guest main's updater, which
installs as build 16's does, was used on that card after 120 new saves: the build is complete and
no save was lost. Linux never opens or deletes such an entry and gives the places after it to the
next file. The card check in build 16 skips those places too, so it can miss a file or stop with
a fault that isn't there. It follows Linux's rule on main, for the build after 16.

**A file between two folders.** At 1 of those cut points a file of the new build has left the
staging folder's top and not reached its subfolder: 12.6 MB on BIRD without an owner. The check at
start keeps it as `FSCK*.REC` and the next update run deletes that. Tried on that card too, no save
lost. The normal update with build 16's updater was judged at all 1,224,931 card writes this way,
in the guest with stand-in builds of the real sizes.

[card_map.py](../kernel/rocknix/provision/card_map.py) reads every file's blocks and compares
them with the marks. It only reads, and believes a fault only if a second look agrees.
**Source only, in no build yet:**

- **The updater** runs it before it asks, installs, keeps or goes back, and stops with
  "copy saves off, then check on a computer". So does `bird-update.py`. The copy matters: a disk checker gives a shared
  block to one of the two files and empties the other. With build 16's updater, after a cut in "keep" and 120 new saves, all
  120 were right until the repair, then `fsck.exfat` emptied one at two of four cut points (guest, small builds).
  Builds up to 17 still say "check the card on a computer first".
- **After every start** it runs in the background after the library list, before old logs are
  deleted. A small file (up to 16 MB, so every ordinary save) whose mark is missing is
  written again on blocks of its own. Any other fault keeps the old logs and is written
  to `card-check.log`. It is not limited to starts after a power loss, so that a missing
  mark is found before many files are written.

It takes 0.3 to 0.5 s on C and A, 1.4 s the first time, at idle priority and never before the
menu. A save rewritten this way was checked on a Linux volume with the real driver, at three
places for the missing mark, and `fsck.exfat` called the card clean afterward.
What it can't do: a block that two files already share needs a person, because one of them
has lost data. A fault made and used within one session is found only at the next start.

**Owed on a handheld:** the check's log after a start, and that a game started at that moment
is not slower.

### Checking DATA after an interrupted write

Recovering the [remaining kernel blocks](KERNEL_SPLIT.md#the-boot-card-while-code-is-missing)
and recovering DATA are separate jobs. A working kernel can mount
a volume left dirty by an interruption. Even a verified update
cannot say whether every allocated cluster has an owner.

**What the warning means.** Linux keeps the dirty bit it found at
mount, even if every later shutdown succeeds. It sets the same bit
while writing a healthy volume. Read the warning at mount and check
the volume offline. A clean shutdown note alone cannot settle it.
The first partition's FAT check says nothing about DATA.

**Which remount can clear the mark.** An ordinary shutdown stops
the processes first. Linux can then refuse a read-only remount if a
deleted file still has a user. When its last user leaves, the driver
can release its clusters. A forced remount skips that protection.
Even after sync and a completed emergency remount a directory entry can
be gone with its space still in use. A remount that stays writable is
also too early to mark the volume clean.

The `exfat_remount` switch in [kernel.sh](../tools/system/kernel.sh)
is **off**. It selects only the [reviewed Linux change](../tools/system/exfat-review-remount-dirty.patch)
that lets an ordinary transition from writable to read-only clear
this session's mark. It adds no check at the initial mount. It cannot
recover a lost allocation. The separate [reset timing tool](../bird-reset-origin.py)
refuses writable storage and no longer forces a remount.

[Check the two kernels](../tools/cloud/check-exfat-remount.py) on
the emulated H700 with a whole Image, the board tree and a static
BusyBox. The test makes a fresh file for each disk. It checks both
boot regions and all allocations after the operation, then starts
again on that disk to check the warning and the result of the next
ordinary shutdown. With 128 KiB clusters the emulated results were

| Operation | Original dirty bit | With switch | Unclaimed clusters in both |
| --- | --- | --- | ---: |
| Ordinary read-only remount | Clear | Clear | 0 |
| Ordinary, busy until the last close, then retry | Clear | Clear | 0 |
| Forced after the last close | Clear | Set | 0 |
| Forced before the last close | Clear | Set | 1 |
| Stay writable, then stop the guest | Clear | Set | 0 |

Both forced cases waited for Linux to report completion. In each
case the next mount warned exactly when the bit was set. With or
without the change the next shutdown left the same bit and counts.
A clean mark alone cannot certify an older card.

**What a check can miss.** On a small damaged volume `card_map.py`
accepted 14 of 26 faults that `fsck.exfat` 1.2.2 reported. The
[read-only inspector](../kernel/rocknix/provision/card_whole.py)
checks names, both boot regions, checksums and file chains too. The
[small volume test](../kernel/rocknix/tests/test-card-whole.py) checks
these against the Linux checker. A successful `fsck.exfat -n` can
still leave allocated clusters that no file or directory reaches. After
checking for overlapping runs and free blocks in use, the inspector
counts every allocated cluster and compares that count with the files,
directories, bitmap and case table. It reports a difference. It never
frees those clusters. A bad cluster or a file unlinked while open can
also look unclaimed.

**Where to recover.** DATA backs both SYSTEM and the writable storage
image. A read-only remount, a sync or hiding one mount point does not
release them. The safe place to check is before the first mount, with
exclusive access, or in a card reader. Read first. After a repair,
close, reopen, check again and account for the space. Do not clear the
mark by hand. A checker that chooses between two claims can throw away
a save, as above. None of this adds a scan to ordinary starts.

**A possible automatic check.** The Linux driver already
examines the volume header. A dirty mark or a media failure could
make it refuse the first writable mount. Both startup paths would
then have to stop any readers, keep DATA closed and offer a trusted
checker in RAM. A reader that runs ahead of the mount can finish
too late to make that decision. It would need
exclusive access and enough power to finish. Check both boot regions,
all file chains and every allocation. Leave an ambiguous volume
untouched. In particular, a lost name, a bad cluster or two files
claiming the same space cannot be resolved from a flag. Before
enabling any automatic change, test interruption at each of its
writes and require a fresh independent check on reopening. A clean
ordinary start needs no new scan. This proposal is off.

## Cost on a normal boot

| Item | One accepted build | While a new build is on trial |
| --- | --- | --- |
| Loader reads | Same selector and three files | Same |
| Boot checks | Same file list and digests | Same, only the selected build |
| FAT check | Same | Also reads the second tree's directory entries |
| Rescue keys | Already sampled on every boot | Same |
| Rescue tool, signatures, updater | Not read. One more manifest line to parse | Not read |
| Deleting the old build | Not at boot | On accept |

An accepted card holds the same set of files as a fresh install, so the
design adds no boot work. That is reasoning from the code, not a
measurement. Prove it on C: compare cold starts and restarts of the same build
freshly installed and installed as an update, after acceptance. The medians
must agree within control variation. Measure the trial state separately. An
update check or reminder must never run on the boot or menu path.

Memory and battery cost at idle are zero, because nothing stays resident. Storage
peaks at two builds: about 10 MB more on BIRD and 330 to 355 MB more on DATA,
plus the bundle until acceptance. Details are in the
[space budget](UPDATE_SPACE_BUDGET.md).

## Decisions for the owner

BIRD's size is settled, the loader is open. Both belong to the [pre-release architecture pass](BOOT_CONTRACT.md#pre-release-architecture-pass-deferred).
The design above works with every option. No recommendation is made here.

### Loader

| Option | What it adds to recovery | Cost and open work |
| --- | --- | --- |
| Safe mode, `fe50103b`, as on every unit | Retries the **same** build slowly after a failed start | Real hang untested on a card |
| Safe mode plus the [one-use trial](../kernel/uboot-fast/jump/README.md#one-use-trial) | Starts a new build once. If it fails, the next start uses the old build with no card write | One register read per boot. Needs a new loader, a real second build, power-off tests and a Linux watchdog through early startup. Only this closes the kernel hole |
| A second entry in the selector | U-Boot [tries the next entry](https://github.com/u-boot/u-boot/blob/v2026.01/boot/pxe_utils.c#L1617-L1685) if the first cannot be loaded | Does not cover a hang or a kernel that starts and fails. Untested with our streaming reader, and today's tools require one entry. Slightly longer selector on every boot during a trial |

The one-use trial also changes step 5: the selector would switch only after
the new build has started once. An automatic return is a separate yes or no
for the owner, because it reverses the current no-automatic-rollback rule. Another
H700 system, Unslot, is reported to go back by itself when a new version never
starts (its code was not read). The one-use trial is birdOS's way to the same
result. A
loader change is never part of a build bundle and needs its own recovery plan.

### An automatic way back

**Replaced:** [the loader's one try for a new build](LOADER_SAFETY.md#a-new-build-that-hangs) does this in bird-boot. It is on from build 41. What follows is the earlier U-Boot design.

**Design only, nothing built (2026-12-25).** Today's rule is no automatic way back. The owner decides with a later loader file.

It would close the remaining hole: a kernel or start archive that never comes up. A good start pays nothing, because the
loader does it only once it knows that a start failed. It belongs in U-Boot. bird-boot already hands every bad start there.
By the boot thread's estimate it is about 30 lines.

When the normal selector can't be loaded, or the count of unfinished starts reaches 3, U-Boot reads one more file,
such as `extlinux/previous.conf`, and starts that build once, without changing the card. Switching off early counts as an unfinished start too.

It needs all of this:

- `bird.unfinished=1` in the build's selector, so that a hang inside Linux counts until the build says it is up
  ([when U-Boot starts instead](../kernel/bird-boot/README.md#when-u-boot-starts-instead)). No build has the word yet. It gets a trial of its own first.
- The updater writes `previous.conf` only after it has checked the previous build whole, and takes it away before it
  deletes the first file of that build. The power-cut check gets both as cases.
- The old build says on the screen that it came back and why. Going back for good stays the person's choice.
- The old build opens `/storage` as the new one left it. Settings have to stay readable one build back, with a test.
- Without a previous build nothing is tried. bird-boot can already blink the power light.

### BIRD size

**Decided: 128 MiB** (2026-12-25), with [56 MiB for each build](UPDATE_SPACE_BUDGET.md#a-builds-half-of-bird). What it was chosen from:

Two trees must fit. The required space includes the updater's allowance of
128 KiB per file and 4 MiB.

| Option | Largest kernel an update can replace with an equal one | FAT tables read at every boot |
| --- | --- | --- |
| 128 MiB, 1 KiB clusters (today) | About 57 MB compressed. Today's is 10 MB | 1.0 MiB |
| 192 MiB, 1 KiB clusters | The loader's 65 MB limit, 51 MB to spare | 1.5 MiB, about 22 ms more |
| 256 MiB, 1 KiB clusters | The 65 MB limit, about 118 MB to spare | 2.0 MiB, about 44 ms more |
| 256 MiB, 2 KiB clusters | The 65 MB limit, similar spare room | 1.0 MiB, no increase |

The spare room for 128 and 192 MiB comes from the
[measured fixture](UPDATE_SPACE_BUDGET.md#bird-budget). The 57 MB limit and
the 256 MiB rows are arithmetic from it. FAT sizes are arithmetic too: the
boot check [reads both tables](../kernel/uboot-fast/jump/README.md#read-ahead-during-the-fat-check),
and the times assume the loader's 23.8 MB/s. Linux may differ, and this
affects storage readiness, not necessarily the menu. No 2 KiB layout has been
tested, and 128 MiB with 2 KiB clusters has too few clusters for FAT32.
An update cannot resize BIRD, so this choice is fixed once reflashing ends.

## Ready for the next build

This passed on a host and in emulated consoles, and then went to A and C as build 15 on
2026-12-23. Run again on 2026-12-23:

| Check | Result |
| --- | --- |
| `check-update-writes.py`, a cut after every card write, with the [power-cut fix](#power-cuts-between-two-writes) | All seven runs passed |
| `check-update-guest.py`, with a nearly full BIRD and every power cut | All 17 steps passed on Linux 7.0.11 |
| `check-rescue-guest.py`, the same | 15 of 15 on Linux 7.0.11 |
| The cards as they are: build 12's and build 13's own updater, a newer trial they went back from beside them, then a build like the next one, with FOLLOWS at a floor | Installs, removes the trial, kernel in one piece. Go back and keep pass, and so do 3 power cuts each |
| The rescue tool with optional parts | 12 of 12 in both variants on 2026-12-22, before the power-cut fix |

### Installing it, one handheld at a time

Build with `release.sh` as it is, FOLLOWS 3, a build number no card has seen. It signs
without `--packs`, so every card gets everything. Its complete guest start has to pass
before any handheld gets it. `KERNEL` in the build must start with the bytes `28 b5 2f fd`
(zstd). A card that is written fresh needs none of the steps below.

1. Note the running build, the battery (at least 30%, or 20% while charging) and free
   space: twice the update file plus 64 MB, beside the file itself. List the sizes and
   sums of saves and settings.
2. Copy the `.birdupdate` file to the top folder of BIRD-DATA over SSH, never through
   macOS on BIRD.
3. Settings > System > Software update, with [unit-ui.py](../tools/system/unit-ui.py). Take a shot before
   every press, because the first question depends on the card:
   - "KEEP THIS NEW VERSION?" means an older build is still beside the running one.
     A deletes it and goes on.
   - "INSTALL THIS UPDATE?" A installs. On A this comes at once: the trial that does not
     start is newer than build 13, so it is not offered, and the install removes it.
4. The number under "INSTALLING" rises while it unpacks. The unit restarts by itself.
5. Check:
   - `/proc/cmdline` names the new release, and the menu, a game and its save work.
   - `grep 'bird update' /storage/bird-data/Bird/log/stock-root-supervisor-*.log` says
     `kernel pieces: 1` and `result=10`. More pieces is only slower, not a fault.
   - The same count, read again from the card:
     `cd /flash/bird-releases/RELEASE/update && python3 -B -c 'import offline, pathlib; print(offline.pieces(pathlib.Path("../KERNEL")))'`
   - Only the old and the new build are in `Bird/runtime` and `bird-releases`, no
     `.installing` folder, no `Bird/incoming/update`, and the update file is gone.
   - Saves and settings are the same as before, and `bird-bench.py boot` is no slower.
     Measure from the second start: the first one after an update checks all of BIRD
     ([the FAT gate](BOOT_STAGES.md#next-boot-work)).
6. On C only, once: Settings > System > Software update, B, then A goes back to build 13. Check it started,
   copy the file again and install again.
7. After all checks on a unit: Settings > System > Software update, A keeps the build and deletes the old one.
   Time it: it no longer reads the old build. L2+R2 cannot go back after this.
8. Then remove every build that nothing uses, on the Mac too: signed folder, update file, `guest`, looks, and the
   worktrees and Docker volumes made only for it (decided 2026-12-25: keep no more builds than are in use). In use
   are the build on the handhelds, the one a handheld goes back to, the one being made, and what a running test reads.
   Ask the other sessions first. Old builds come from Git again, not from an archive.

If a unit does not come up, stop there and don't touch the next one. Holding L2+R2 at
power-on and pressing A goes back, and needs a person.

**PortMaster.** Ports open only when the marker in `ROMS/Ports/PortMaster` holds the digest of
the build's `portmaster-provider.manifest.tsv`. Any other marker makes `prepare-ports.sh`
stop, keep the folder and say so on the screen, so a build that changes this file locks PortMaster and every
port on cards that have it. Build 13 and 607a8df have the same file. Before it ever
changes, accept the older digests as well.

### What waits, and why

- **Optional parts.** Installing them works, and [the launch path](CHOICES.md) that loads
  one is built, but no handheld has run it. Signing with `--packs` waits until launches
  from a part are measured on one. Until then every card gets everything.
- **Fresh against updated start-up:** no longer needed. One piece is what a fresh card has.
- **By hand:** a real power cut, the picture the right way up, the printed buttons, and
  L2+R2 on a unit (checks owed).

To run the emulated checks: a Linux 7.0.11 `Image` made
[as described](../tools/cloud/README.md#update-writes), a static arm64 BusyBox, and
for the updater an unpacked arm64 Python 3.12 with OpenSSL. The scripts that fetch these
and play the cards as they are sit in the project's files, under `update-guests`.

## Order of work

Each step is useful alone and needs neither deferred decision.

1. **Give the current build a true identity.** Build `main` as a new release
   with bird-init in its manifest and install it whole on C. Then B. This ends
   the in-place SYSTEM on C. Until step 2, use the private reader workflow.
2. **Single-build signed description** in `offline.py`, replacing pairs and
   the fixed lab sets. Keep the interruption, reversion and repair tests and
   add a skipped build, an older build and a modified base.
   *Host stage done 2026-12-21:* `offline.py build-sign|build-verify|
   build-install|build-accept|build-revert|build-repair`, with the card's
   description in `Bird/runtime/<id>.build.json` and `.build.sig`.
   [test-offline-build.py](../kernel/rocknix/tests/test-offline-build.py)
   covers install and accept, switching back before acceptance only, an
   older, equal or skipped build, a foreign key, an altered bundle, a
   modified or undescribed base, repair of only damaged files, one update
   at a time, a stop at every checkpoint, and 69 process deaths across
   install, switch back and accept, each finished by rerunning the same
   command. Not yet done: a guest replay, and removing the pair path once
   the lab sets are retired. A card enters this path only through a reader
   install or repair that writes its description.
3. **Move the USB slot** to owner data. Check that B and C manifests match.
4. **Rescue tool.** *Host and guest stages done 2026-12-21*, see
   [rescue tool](#rescue-tool). Next: L2+R2 on a disposable card.
5. **Placement**: [done in the emulated console](#installing-a-build).
6. **Physical tests** on a disposable card: power cuts around the switch and
   accept, full and fragmented volumes, a SYSTEM that will not mount and a
   kernel that will not start.

Steps 2 to 4 can be built and tested in the cloud up to the guest stage that
needs the full SYSTEM. Device steps need whoever holds C.
