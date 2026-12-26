# A birdOS made from your choices

This page is about choosing what goes on your card: which systems and features, picked on the website.

> **Read before changing the page.** The thread "Release a small birdOS alpha" owns it.
> It is connected to the packs since 2026-12-22, with the download still off.
>
> - the owner decided on **one build with one signature**. A person's card is a set of its
>   packs. The page never makes separately built or separately signed versions.
> - Wi-Fi, HDMI and Bluetooth may land in the build when they are ready. They stay in the
>   `hidden` list of [options.json](../configurator/options.json) until they have been
>   tried on a handheld. [What each needs](#before-an-option-appears-on-the-page).

State: **the page is ready with its download off.** Since build 21 the big emulators are
separate parts that the handheld can delete and add.
The owner set the goal on 2026-12-22: a person picks a preset, adjusts options and gets
a birdOS made from those choices. The first alpha [waits for it](ALPHA.md).

The owner approved one signature that covers every optional part on 2026-12-22, with the
card's choice left unsigned.

## What works today

Judged by what ends up on the card, not by what the page can export.

| Choice | In the image | What is missing |
| --- | --- | --- |
| GB, GBA, SNES, Mega Drive, PC Engine, PlayStation, N64, Dreamcast, DS, PSP, music, video, books | Yes, tried on a console with our own build | Choosing them on the website: its download is off |
| Every other game system and OpenBOR | Yes, never tried on a console with our own build | A try on a console, and choosing them |
| Wi-Fi | Drivers, NetworkManager and [Settings > Network > Wi-Fi](WIFI.md), host-tested only | A try on a handheld |
| PortMaster, 32-bit ports | Yes | Wi-Fi |
| Bluetooth | Yes, with a Settings > Network > Bluetooth screen | A try on a console |
| TV output | No. The TV module is in no build | The [checks on a TV](HDMI.md#on-a-handheld), then a part |
| USB pads, drives and sound | Drivers | A try on a console |
| Books unpacked ahead, homebrew games | No | Building them |
| Presets and packs | Not connected to the image | This design |
| Menu backgrounds, cartridge menu | Need a launcher built for them | Themes, later |
| Hardware | The loader detects memory at every start. Nothing is asked | Nothing |

The public page lets anyone try the choices and makes no card yet
([how](../configurator/README.md#what-the-public-page-shows)).

## The design

**One build, one signed list, any set of its packs.** The base holds the system and
the menu.

### Every emulator is a choice

Decided 2026-12-24, for builds after 20. In build 21 and later.

The owner chose (2026-12-25): **the small emulators are always on the card**, with no switch and no
choice. They are RetroArch and its single cores, OpenBOR and the player, all inside SYSTEM, so no
start, launch or byte of memory is spent on leaving them out. **The big ones are parts** that the
card page leaves out and the handheld deletes and adds: PSP, DS, arcade and ScummVM. A part is
attached after apps ready only for the game played last, and any other at its first game.

`LAYOUT = "in-system"` in [alpha-parts.py](../tools/system/alpha-parts.py) holds this. The other two
layouts there (`parts`, `retroarch-in-system`) are not chosen and wait to be removed; so do the
core parts' rows. A `-core-NAME` or `-openbor` line that a card may hold in `choices.txt` is read by
no start and no launch, and an update keeps it without effect.

The exception is the cores added after that (Apple II, laserdisc, PC-88, PC-98, Sharp X1, VIC-20, Plus/4, C128, PET, 3DO,
Java, Wolfenstein 3D, Out Run and ONScripter; `CHOSEN` in alpha-parts.py): the owner asked for each to be a choice on the card page, unless one proves
to cost nothing switched on (2026-12-25). Each is a part,
so its first game mounts it, and a mounted part holds memory (below). The handheld adds and deletes each one.

- The music and video player (`mpv`) is in SYSTEM too, so it is on every card.
- Where they are mounted (host tests only, never on a handheld):
  - `bird-parts`, after `rocknix-autostart`, beside the read-ahead: the part of the game played
    last (`bird-scope parts`, from `recent.txt`), so that `bird-last-game` finds its files and
    starting it pays no mount. Only a build split into parts (`BIRD_ALPHA_PARTS=1`,
    `-DBIRD_PARTS`) has the service.
  - Every other part, and a game pressed before this ran, mounts at the launch.
  - `bird-ahead`, off: the part of a console somebody rests on in the menu
    ([how](APPS_READY_PATH.md#an-emulator-before-its-game-is-chosen)).
  - Power off leaves parts attached. A read-only mount does not hold the card back: the
    remount read-only went through and cleared exFAT's dirty flag with a part attached
    (our kernel in an emulator, 2026-12-24).
  - What it costs: about 0.65 MB of kernel memory for each part mounted since the start, at
    SYSTEM's 128 KB blocks (C, 2026-12-25). 32 KB blocks take 0.27 MB and load the largest core
    27 ms slower.

### Changing it on the handheld

Settings > Applications > Emulators emulators ([emulators.py](../tools/system/emulators.py), host tests only, on
no handheld) lists the big things only, each ON CARD or NOT ADDED: PSP, DS, arcade, ScummVM and its
two data parts, PortMaster, 32-bit ports, Books, and the systems chosen one by one. The other small emulators have no row. Deleting asks
first and says what stays; deleting PortMaster takes the 32-bit ports with it. It frees the part
alone: the copy of PortMaster in the ports folder stays for the person's ports. For arcade and
ScummVM, which have save folders of their own, it then asks "Delete game save files too?" with No
first, and counts the games, every player's. Only that emulator's folders go, never games. X or Y
there cancels like B, and a B pressed while it deletes keeps the save files. Backup and sync never
delete, so their copies stay and deleted saves can come back with the next sync. To add, A marks
the ones wanted and X adds them all. Each comes from the file an install kept for it, or from an
update file of the running build on the card. A guest changes nothing. The screen's texts
are English only so far.

### What became a pack before that

A pack saves download and storage, the lowest priority. It costs a mount before
its first launch, the highest one:

| Part | Pack, bytes | Codec | Notes |
| --- | ---: | --- | --- |
| Books (KOReader) | 37,998,592 | zstd 19 | 47,534,080 with LZ4 HC |
| PortMaster | 29,880,320 | zstd 19 | 37,978,112 with LZ4 HC. 111 MB more on first use |
| Arcade: FBNeo, MAME 2003-Plus | 19,329,024 | zstd 19 | 34,963,456 with LZ4 HC. About 2 MB less again with [packed relocations](../tools/system/README.md#second-pass-measured-on-build-15) |
| PSP | 19,279,872 | zstd 19 | 27,684,864 with LZ4 HC |
| 32-bit ports (Box86, Box64 and the 32-bit libraries) | 39,841,792 | zstd 19 | 11,591,680 before the libraries joined it, after build 22. Needs PortMaster |
| DS (`ds`, settings and touch library) | under 131,072 (not measured) | zstd 19 | Holds no DraStic: a person [adds their own](DSPERATE.md#adding-your-own-drastic). Named for the console, so a card keeps its choice if the emulator changes |
| Import saves (`save-import`) | 20,480 | LZ4 HC | Too small to matter for size. The owner made it a choice. Packed on a host, not in a Mac build yet |
| ScummVM's Japanese, Chinese and Korean fonts (`scummvm-cjk`) | 38,264,832 | zstd 19 | `fonts-cjk.dat`, after build 20. Without it a few games in those languages show no text or stop. So does ScummVM's own menu set to one of them |
| ScummVM's Ultima data (`scummvm-ultima`) | 15,810,560 | zstd 19 | `ultima.dat`, after build 20. Ultima I, IV and VI, Martian Dreams and Savage Empire need it; without it ScummVM says it could not find it. Ultima IV is free and most of the file |

ScummVM itself is 74,027,008 bytes, zstd 19. Sizes are those of the Mac's trial build of 2026-12-25; the zstd
sizes of DS and 32-bit ports are from build 20's files, packed on a computer. Both had LZ4 HC until then, though in
build 20's SYSTEM the same files are zstd. On C zstd parts load faster than LZ4 ones, a large core 865 against
1036 ms and a small one 42 against 45, for about 0.6 MB more memory while the part is attached. DS and Box themselves
were not timed.

The two ScummVM data packs are two more mounts before the first ScummVM game after power-on, also on a card that
has them (not timed). A card without ScummVM needs neither. Neither names ScummVM as a prerequisite, so that an
update can't bring ScummVM back to a card that left it out; such a card gets the two files, unused.

**What leaving the first four out saves** (host, build 15's SYSTEM without the x86-64
PortMaster files): SYSTEM goes from 294,731,776 to 183,242,752 bytes, 111 MB less to
download and to keep on a card. All four packs together are 115,118,080 bytes, so a card
with everything holds 3.6 MB more than today.

**A start from a part must not be slower than from SYSTEM.** Two things make the reads
the same: every part but the tiny Import saves uses SYSTEM's codec (zstd 19, 128 KiB blocks), and the mount
turns read-ahead off on its loop device, as bird-init does for SYSTEM
([bird-part.h](../tools/system/bird-part.h)). With LZ4 HC the arcade pack alone was
12 MB more to read from the card. What is left is the one mount before the first
launch, not yet timed on a handheld.

**Built on the Mac from `5b2f174`, installed nowhere.** The full SYSTEM is
302,567,424 bytes and the base without the first six parts is 171,024,384. The split
matched the full tree (11,792 entries, 2,307 of them packed), and the only
dangling links in the base were the 15 declared mount links (`save-import` adds one). Base and those six
together are 348,499,968 bytes, 46 MB more than the full SYSTEM. SYSTEM uses
zstd level 19 and the packs then used LZ4 HC, which is the likely cause.

To compare a part on C, change only its compression word in
`tools/system/alpha-parts.py` and rebuild with
`BIRD_ALPHA_PARTS=1 tools/system/build.sh system-multilib`.
Compare archive bytes and first and repeat launch for the same content against the
whole SYSTEM. The codec does not change the part ID, dependencies or base link paths.

`usr/lib32` is in the `compat32` part since after build 22
([below](#the-32-bit-libraries-moved-into-their-part)). 32-bit RetroArch, gpSP, DeSmuME and the 32-bit PCSX are no longer
built. In the build 12 SYSTEM they and their filters were 21.5 MB unpacked,
7.0 MB compressed (read from the image on 2026-12-22).

Of the libraries that stay, some were reached by static links only from the
removed programs, not from Box86 or the graphics, sound and PipeWire
plugins. A downloaded port may still load any of them, so they stay. SDL2,
EGL, GLES, GBM, Wayland, FreeType and the like are ordinary port needs. The
ones most likely there just for the removed programs, in build 12:

| Library in `usr/lib32` | Unpacked | Compressed |
| --- | ---: | ---: |
| libavfilter | 3.44 MB | 1.37 MB |
| libavformat | 2.34 MB | 1.12 MB |
| libswscale | 0.38 MB | 0.14 MB |
| libpcap (DeSmuME) | 0.26 MB | 0.11 MB |
| libass | 0.19 MB | 0.09 MB |
| libavdevice | 0.09 MB | 0.04 MB |

Every other core is under 5 MB. Python stays, because the game index uses it.
Turning off a small core would save almost nothing, so its option only hides
the system from the menu, or goes away.

Presets therefore differ in size, not in speed. The page must not say otherwise.

### On the console

- Packs stay as files in the build's own folder, `Bird/runtime/<build>/packs/`.
- Nothing at boot or in the menu looks at them.
- The first launch that needs one mounts it, and it stays mounted until power-off.
  Links in SYSTEM point into the mount, as in the
  split experiment. No overlay.
- Launch does not hash the pack. The experiment does, and that is most of its
  extra first-launch time (2608 ms, then 1537 ms on reuse, n=1). SYSTEM is not
  hashed at start either. Packs are hashed when installed and on repair.
- If the mount alone costs a measurable time on C, mount the chosen packs in the
  background after the menu is up, and wait only if a launch comes first.
  Check the memory each mount holds before choosing that.
- Selecting a game whose pack is missing says so in the menu.
- **Menu rows follow the card.** [menu.tsv](../launcher/menu.tsv) names the part a row needs.
  On a card whose `Bird/choices.txt` leaves it out, the row is not there, and a page
  without rows goes with it. The menu reads that file once a start, behind the first
  picture, and the answer travels in `/run`. A line such as `-menu-manage-system-benchmarks`
  leaves out one row or page ([addresses](MENU.md#tiles)).
  A missing or damaged file shows every row, since such a card has every part.
  If a part was chosen but Settings > System > Software update has not added it yet, its row shows
  and returns to the menu. Import saves attaches its part at the press
  (`bird-scope part save-import`).
- **Wi-Fi and Bluetooth** are in the same table (`tool_part` in
  [the launcher](../launcher/bird-launcher.c)), ready for when they become the
  parts `wifi` and `bluetooth`. No card can leave them out today, so their rows show.
- **A feature can become a part after cards exist.** An update keeps every part
  the card did not leave out ([the rule](#what-an-update-keeps)), so if Wi-Fi
  becomes a part, an older card gets it and keeps its row.

- Build readback also checks the pack ID and common release header.
  Use `python3 -B tools/system/alpha-parts.py full-tree --verify base-tree parts --release BUILD`
  with the exact build label after extracting all generated pack archives.
  This is a host-only identity check, not proof of an authenticated
  runtime mount or a substitute for signed payload verification.

### What an update keeps

`Bird/choices.txt` lists every part the card knows as `name` (on the card) or
`-name` (left out). The updater and rescue tool read it like this:

| A part of the new build that is | Gets |
| --- | --- |
| listed by name, or needed by one that is kept | installed |
| listed as `-name` | left out |
| in neither list | installed, since the card's build had that function |
| in neither list, and marked `extra` in the signed description | left out, unless the person says yes when the update [offers it](#new-parts-in-an-update) |
| `retroarch` | whatever the list says: installed with the first part that needs it, gone with the last |

A missing or damaged file brings nothing back: the card keeps the parts its running build
has, and gets those the running build didn't know. A part whose own file is lost as well looks the same as one that was
deleted, so nothing guesses: a repair lists in `Bird/log/rescue.txt` what it left out, and the next update names what is
"NOT ON THIS CARD" and asks before it writes any `-name`. Before selecting a new build the
updater writes down every one of its parts, so the menu, which hides a row only
for a `-name` line, matches what is on the card. A part that is brand new, not split off
from the base, needs `"extra": true` in its `alpha-layout.json` row.

### New parts in an update

*Checked on a computer. Not yet on a handheld.*

When an update has `extra` parts the card never heard of, the question whether to install names them: "NEW IN THIS
VERSION", their names, "A INSTALL WITH THEM, X INSTALL WITHOUT THEM, B CANCEL". One press answers both, so nothing waits
in the middle of an install. No answer for two minutes installs nothing and remembers nothing. Only X writes `-name`, so
no later update asks again. Without room for them the screen says so and A installs. The card notes their names in
`Bird/state/parts-not-asked`, and the next update asks. Settings > Applications > Emulators lists an emulator left out
and adds it from the file the install kept.

The screen is the new build's, run from the update file, so it holds from the install of the first build that has it. The
builds before it asked a second question after Install and took two minutes of silence as No.

The names come from [parts.tsv](../tools/system/parts.tsv), which travels in the signed update. A
[test](../kernel/rocknix/tests/test-alpha-parts.py) wants a line there for every part.

### The 32-bit libraries, moved into their part

*For the build after 22. On no unit yet. On a computer the updaters of builds 20, 21 and 22 took a build with its parts
list: every card with PortMaster got the part, and one without it did not.* `usr/lib32` (72 MB unpacked) left SYSTEM for `compat32`, "32-bit
ports". Measured on build 21 (zstd 19, 128 KiB blocks, packed on a computer): SYSTEM is 28,246,016 bytes smaller, the part
28,250,112 larger (39,841,792). The update file stays the same size; a card without the part is 28 MB smaller.
Only 32-bit and x86 ports used the libraries. DraStic, PortMaster itself and the 64-bit ports are 64-bit.

- **A card with PortMaster gets the part with the update,** also one that left it out while the libraries cost nothing. The
  build says so with a file in its boot list (`update/lib32-in-part`), which older updaters and the rescue tool read as
  any other file. The new build's updater chooses the parts, also when the older one downloaded the update. After that the card's choice holds
  again: deleting the part stays deleted through later updates.
- **Going back stays whole.** Each build has its own parts: an older build finds its libraries in its own SYSTEM.
- **A 32-bit port on a card without the part** ends at once, and then the screen says "32-BIT PORTS, NOT ON THIS CARD"
  and where to add it. No port waits for this before it starts. It is asked when a port ran under 15 seconds, and
  known by PortMaster's own description beside the port's files (`port.json`, an `arch` list without `aarch64`).
  A port copied by hand with no description, or with no `arch` list, ends as it would without its libraries.
- PortMaster shows no 32-bit ports without the part: `/usr/lib/ld-linux-armhf.so.3` then leads nowhere.

### Delete or add one part on the handheld

*In build 21 and later. Checked on a computer and in the emulator, not yet on a handheld.* The menu's screen calls the running build's `handheld.py`:

| Call | What it does |
| --- | --- |
| `part delete NAME` | Deletes the part, whatever can't run without it, and RetroArch with the last part that needs it. Never a save |
| `part add NAME` | Copies the part, and what it needs, out of an update file of this same build on the card. No other file is unpacked |
| `part forget` | After going back to the older build: deletes the newer one, which is the way out of status 4 |

| Exit status | Meaning |
| --- | --- |
| 0 | Done |
| 1 | Refused. The reason is printed |
| 3 | An update still waits for Keep, and the older build has this part too. Its answer comes first, so such a part never differs between two builds |
| 4 | The older build runs beside a newer one: `part forget` first |
| 5 | No update file of this build on the card |

**Adding before Keep.** What the older build has no part for, such as an emulator that is new in the update, can be added
at once, and going back stays possible ([model](../tools/parts-model/README.md), rule 5).

**Left-out emulators keep their file.** An install puts the file of every `extra` emulator that it left out under
`Bird/parts-kept`, so adding one later needs neither the update file nor Wi-Fi. The next install renews the folder.

The order is what a power cut can't hurt:

- **Delete:** write what games left in memory (`bird-scope save`), take the part's lock `/run/bird/packs/.NAME.lock`, unmount it,
  remove its empty folder (which ends the copies in services with mounts of their own), wait until no loop device holds the
  file, write the list, erase the file. Unmounting is tried for two seconds, because something may just be reading ahead. A file deleted while still held would keep BIRD-DATA from going read-only at power off.
- **Add:** the file, checked against the signed description, then the list. What it needs comes first.
- **A save that waits in memory** is written by RetroArch or PPSSPP, so those two stay until it is on the card. Any other part
  can go: on a full card its room is just what the save waits for, and it is tried again right after.

### In the browser

A full image is built once, with every pack in one piece on BIRD-DATA.
[card_parts.py](../kernel/rocknix/provision/card_parts.py) cuts it into
gzip parts. [compose.js](../site/compose.js) checks and joins them:

- A chosen pack is copied as it is. An omitted one becomes zeros.
- Only the clusters that list the packs, mark used space or hold the choices and
  home tiles are edited. Omitted packs become ordinary free space. No file system code runs in
  the browser and nothing is recompressed.
- The choices go into `Bird/choices.txt` on BIRD-DATA: a first line `bird-choices 1`,
  then one line for every part in the image, sorted by part name: its name when
  chosen, `-name` when left out. A chosen part's needs are chosen too. An update
  installs a part with no line
  ([the rule](#what-an-update-keeps)). Spaces fill the rest of the reserved 4 KiB, so
  ignore trailing space. Lines for [hidden menu rows](MENU.md#tiles) follow the parts.
- The nine home tiles go into `Bird/state/home-tiles`, in a reserved 128 bytes. The full
  image must hold both files as spaces and a newline before it is cut.
- Apps ([APPS](APPS.md)) work the same way: every app the page may offer lies in the full image as
  `Bird/apps/ID-NUMBER.birdapp`, beside an `installed.tsv` of 8192 bytes, spaces and a newline. `card_parts.py`
  reads name, sizes and list lines from each package into `card.json`, so the page needs no other
  source. The page writes the list for the chosen ones. Switch: `offer.parts.apps`, off.
- A [menu look](FRONTENDS.md#choosing-one-and-keeping-it) is such an app, so only the picked ones are on the card. The
  person may name one of them to start with. The page writes its id into `Bird/state/start-look` (32 bytes), and
  blank means the birdOS menu. The handheld puts it in place at the first Quit > Shutdown or Restart, so no start
  waits for it. Holding Power in a game and the switch-off after a closed lid skip the step. Host-tested, on no unit.

- Three words for the menu go into 16 bytes each: `Bird/state/home-style` (link key `home`: `games` or `systems`),
  `button-layout` (`buttons`: `xbox`, `playstation`, `dreamcast`, `gamecube` or `neogeo`) and `button-style` (`letters`: `colour`,
  `purple` or `no-letters`). Spaces and a newline follow the word. Blank means what a card without the file shows: Nintendo's
  buttons, plain. The allowed pairs and the usual style of each controller are `CONTROLLERS` in
  [build-catalog.py](../configurator/build-catalog.py). A link names only what isn't usual.
- The page offers Home as Everything, Games or Systems; the tiles can be arranged only for Everything. A new card
  also carries `Bird/state/home-retry` holding `0`, so the first start writes the start's note of Home
  ([MENU.md](MENU.md)) and the second start shows the chosen Home in its first picture.

**Works on a host** ([test](../kernel/rocknix/tests/test-card-parts.py)): on a real
layout from `image.py` with made-up contents, choosing everything gives the
original image back byte for byte, and other sets pass `fsck.exfat` with exactly the
right files. In Chromium on a cloud machine, joining 215 MB took 1.2 s and 493 MB took
1.8 s, not counting the download. Not checked: a phone, Safari itself, or a
real card.

The offline test of the page can run with `PLAYWRIGHT_BROWSER=chromium|firefox|webkit` (choose one value) and an
installed engine, for example:

```sh
PLAYWRIGHT_BROWSER=webkit python3 -B configurator/test_chooser.py \
  Chooser.test_choice_matrix_uses_exact_parts_and_sizes \
  Chooser.test_no_card_when_the_build_list_is_wrong
```

**Host, board task 48 (67c327c), with the page before 2026-12-25:** Chromium 156.0.8078.79 (Debian headless shell) and WebKit 26.5 under
Playwright 1.62 made a card. Each produced a 370-byte joined gzip; all
25,208 decompressed fixture bytes matched (SHA-256
`6089c1367f51c0f2ce7a6a1811e3992e72a5e95f5f95dd71d99ef9887a42184a`).
The libarchive 3.7.4 reader with every filter/format plus raw enabled returned
the same bytes and EOF. Firefox 153 was installed, but timed out launching
headless twice, including with a writable font cache; its SWGL framebuffer
mapping failed before the page opened. Browser coverage is not physical Safari
or Firefox compatibility proof.

Raspberry Pi Imager [source at 5970238](https://github.com/raspberrypi/rpi-imager/blob/59702384339f6096b9b84c98935384564a705fd1/src/imagesizeparser.cpp#L84-L141)
reads the last gzip member's ISIZE, with a bounded wrap heuristic. On the
fixture it predicts 3,000 bytes rather than 25,208; it treats gzip size as
unreliable for percentage progress. Extraction is byte-correct, but the
capacity estimate is not the complete image size. Use `card.json`'s total
raw size for the card-capacity decision. **Needs Mac:** test Imager's actual
capacity preflight and complete write to a disposable target; no physical
write or full Imager executable ran in the VM.

### Where the parts live

GitHub release files can't be read by a page on another address, so the
[release page workflow](../.github/workflows/pages.yml) copies them onto the site.
GitHub Pages allows [1 GB per site and about 100 GB of traffic a month](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).
With the sizes above a card is roughly 200 to 400 MB to download. That is one
version online and about 250 to 500 downloads a month. Enough for a Discord alpha. A public release needs
another host, such as Cloudflare R2.

### Updates and the signature (approved)

Checked against the code by the update thread on 2026-12-22. The updater and
rescue tool do this now, host tested only. The launch routes are step 3.

- One signed description per build lists the base files and **every** pack with its
  hash, size and what it needs.
- The card's choice is a small unsigned file. It can only leave out or add packs that
  are signed anyway, so the worst it can do is hide a feature.
- The rescue tool and the updater accept a build when the base is right and every
  pack present matches the list. The updater writes the chosen packs with what they
  need, and a repair restores those and the ones already there. A newly chosen pack
  that is missing does not stop an update or going back.
- The launch routes (`run-content.sh`, `core-routes.tsv`) are the same for every
  choice and look for the pack when a game starts. Today they are generated from the
  choice and belong to the signed boot files, so each choice would change the base.
- A missing or damaged choice file means the packs in the running build's folder,
  never a half-written one. A new build's folder appears with one rename.
- One update file for everyone holds all packs. The updater copies the chosen ones.
  Adding a pack later uses the same file.
- Unchanged packs are copied again with each build. Sharing them would need
  reference counts and saves only storage.
- The updater's signed format needs no room for this in advance. The new build's own
  installer reads the pack list, and must still read older descriptions.
- Check the size of the one update file, since it holds every pack.

Without this change, each combination would need its own signature, and the
browser can't hold the key.

## ScummVM

Off unless someone adds it (2026-12-24): no preset but Full has it, and it is offered as untested, with its
two data parts listed under it, off, each with a line on who needs it. One free game, Beneath a Steel Sky, has
been played on C (builds 20 and 21). A card that has ScummVM keeps it through an update, and its data files with it. This is for builds after
20: the page's download is off, and the data parts exist in no build of 20.

## Before an option appears on the page

How Wi-Fi, Bluetooth and HDMI become parts of the build is planned in
[OPTIONAL_HARDWARE](OPTIONAL_HARDWARE.md).

Remove it from `hidden` in [options.json](../configurator/options.json) only when
every point is done. Being in the build or passing a guest test is not enough.

| Option | Must work on a handheld, from the menu, on a fresh card |
| --- | --- |
| Wi-Fi | Join a network, reconnect after a restart, a clear message for a wrong password, and nothing extra at start for people who don't use it. No password in a log, link or saved plan |
| PortMaster, 32-bit ports | Wi-Fi first. Then install and play one port, with the pack chosen and with it left out |
| TV output | A picture and sound on a real TV, plugging in and out, and the panel still starts as fast with no TV. Both display trees belong to the same signed build |
| Bluetooth | Pair, reconnect and forget a controller without a command, and off costs nothing |
| Power down idle cores | The loader for it is approved and on the card, B22 shows less draw at the menu, and games and the menu answer as fast as without it. Never on C |

If it is part of the base, everyone has it and it is listed under "On every card". Only
a part that can be left out becomes a choice.

## Order to build it

| Step | What | Who | Needs |
| --- | --- | --- | --- |
| 1 | Cut and join the image | Alpha thread | Done on a host |
| 2 | Change the updater and rescue tool to accept any signed set | Update thread | Done in the emulated console, not on a unit |
| 3 | Build SYSTEM without the packs, the packs from the same build, and launch routes that are the same for every choice | Dot writes and checks the recipe, the Mac builds | - |
| 4 | Launch path: mount without hashing, a message for a missing pack | Written and host-tested, then Mac on C | Step 3 |
| 5 | Measure on C: first and second launch of PSP, books and arcade against today's build, plus memory | Mac | Step 4 |
| 6 | Full image with every pack, cut into parts, written to card A with a few sets | Mac | Steps 2 to 4. The chain works on a host with made-up builds |
| 7 | Connect the page to the parts | Alpha thread | Done with a made-up build, in Chromium. Turned on with one entry in `options.json` once step 6 exists |
| 8 | Join Wi-Fi: a name and password typed on the page go into the card and are read once at first start. They never leave the browser. Unlocks PortMaster | Alpha thread, then Mac | - |
| 9 | TV output as a second display tree in the same build | Dot, then Mac with a TV | - |
| 10 | Bluetooth screen in the menu: written and host-tested ([BLUETOOTH](BLUETOOTH.md#the-screen)) | Mac on C | - |
| 11 | Themes | Later | **The owner** |

The image of step 6 must be able to update itself: run
`finalize_layout(rescue_key=TRUST_FILE)` first, sign with
`offline.py build-sign --packs alpha-layout.json`, then `image.py --signed` and
`handheld.py pack` ([steps](ONE_BUILD_UPDATE.md#updating-on-the-handheld)). The
`packs/` folder may hold only `*.birdpack` files. Cut the image into parts only after
that.

`image.py --signed` reserves the two files the page fills in, the choices and the
home tiles. A host test takes a made-up signed build through the whole chain: image,
cut, the page's join, the updater's check, and an update that keeps the chosen parts
([test-card-parts.py](../kernel/rocknix/tests/test-card-parts.py)).

### What is left for the Mac and C

`release.sh` signs without parts on purpose, until step 5. The commands below are
written from the code and have **not been run**.

1. **Mac.** Run `release.sh` as usual, so the full build is built and tested. Then, at
   the same commit and with the same volume pair, build the parts SYSTEM and put its
   files into a new guest folder `$G`:

   ```sh
   BIRD_ALPHA_PARTS=1 tools/system/build.sh system-multilib
   BIRD_PROFILE=console-multilib BIRD_GUEST_DIR=$G tools/system/build.sh boot-test
   docker run --rm --network none -v "$BIRD_SOURCE_VOLUME:/work:ro" bird-source:2025.02.21 \
       tar cf - -C /work console-multilib-alpha-parts/{SYSTEM,packs} | tar xf - -C "$G"
   ```

2. **Mac.** Sign it with its parts. `$OUT` is a new, empty folder, `$KEYS` the keys
   folder, `$N` and `$F` the build number and the lowest one it may replace:

   ```sh
   PYTHONPATH=tools/system python3 -B - "$G" "$OUT" "$KEYS" <<'PY'
   import shutil, sys, updates, version
   from pathlib import Path
   g, out, keys = map(Path, sys.argv[1:])
   updates.specialize(g, out/"scratch", version.build_name(), out/"b/boot", out/"b/runtime",
                      image="console-multilib-alpha-parts", rescue_key=keys/"key.pub",
                      apps_key=apps if (apps := keys/"apps.pub").is_file() else None,
                      release_build=(keys/"release").is_file(), pack=bool(updates.payload.PACK_BIRD))
   (out/"b/runtime/packs").mkdir()
   for pack in (g/"console-multilib-alpha-parts/packs").glob("*.birdpack"):
       shutil.copy2(pack, out/"b/runtime/packs")
   PY
   python3 -B kernel/rocknix/provision/offline.py build-sign --build $N --follows $F \
       --packs "$G/console-multilib-alpha-parts/packs/alpha-layout.json" "$OUT/b" "$KEYS/key.pem"
   python3 -B kernel/rocknix/provision/handheld.py pack "$OUT/b" "$OUT/parts-build$N.birdupdate"
   ```

   The guest test boots the full SYSTEM, not the parts one. Nothing has started the
   parts SYSTEM yet, so C is its first start.
3. **C, step 5.** Install that update on C. Time the first and second launch of a PSP
   game, a book and an arcade game, and the memory held, against the full build.
4. **Mac, step 6.** For the menu looks, first build and sign the themes, with the private apps key of the
   build's `apps.pub` and the build's key:
   `python3 -B tools/apps/card-themes.py "$OUT/themes" APPS_KEY "$KEYS/key.pem"`. Make the image from the same
   bundle with `image.py --signed` `--apps "$OUT/themes"`, cut it with
   [card_parts.py](../kernel/rocknix/provision/card_parts.py) (its APPS_DIRECTORY is `Bird/apps`), join it on the page
   with a few sets and write those to card A.
5. **The owner.** Turn the download on: `download` in
   [options.json](../configurator/options.json).

Step 5 decides whether a part may be a pack: if its launch gets slower in a way that
can be measured, it stays in the base. Steps 8 to 10 don't hold up 1 to 7.

### The launch path

[`bird-part.h`](../tools/system/bird-part.h) mounts a part in `bird-scope`, at
the first launch that needs it, before anything looks for its files. It stays
mounted until power-off. A build that isn't split pays one `lstat` when such a
game or tool starts, and nothing at boot or in the menu. Writing a save left over from
before a restart mounts `retroarch` first.

| Start | Parts |
| --- | --- |
| A book | `koreader` |
| A RetroArch game | `retroarch`, then the core's part |
| OpenBOR | `openbor` |
| Films and music | `mpv` |
| PSP, DS | `ppsspp`, `ds` |
| FBNeo, MAME 2003-Plus | `arcade` |
| A port, or Play > Ports > PortMaster | `portmaster-runtime`, then `compat32` if the card has it. A 32-bit port that ends at once without it says so |
| Settings > Games > Saves | `save-import` |

A part gets the same guarantee as SYSTEM: install, repair and Keep verify it,
and launch checks only that it is a regular file of the signed size whose
`pack.tsv` names this part and build. A change to its bytes that keeps the size
and header is not caught at launch. A missing or damaged part says so on the
screen until A or B, and the game doesn't start. Import saves only returns to
the menu and logs why.

The host test (`test-bird-part.py`) replaces the loop mount, so a real mount
and each part's first launch are still owed on a Mac build and C.

### Browser choice checks (task 80, host)

The normal local fixture now checks 15 deterministic valid
composition cases (empty, all, seven singleton closures and six
mixed sets), exact fetched part bytes and size accounting,
allocation metadata, padded choices, and included versus omitted
payloads. A separate public-mask test confirms All doesn't include
held parts. Keyboard Tab/Space/Enter and accessible names/checked
states, All/None and dependency propagation are exercised on the
same local fixture.

Verified on rootless Chromium at `f32b283` plus the test-only
change: three browser tests passed in 7.101 s. Firefox executable
is unavailable in this environment and explicitly skipped. Role/
name queries exercise accessibility-tree semantics, not a real
screen-reader session. The synthetic published-release fixture does
not publish, authorize installation or replace signed-build checks.
Production choices and held options unchanged.

**Expanded host browser coverage, `9625435`:** in a clean x86-64 cloud
VM, Playwright 1.62 WebKit 26.5 and signed Debian Chromium
156.0.8078.149 ran the full 17-test offline chooser suite. WebKit's
first run was 16/17: unlike Chromium, it routes the user-selected
local PNG's `blob:http://localhost/…` image request through the test
fixture. The fixture returned HTTP 404, before its real decoder could
read the file. A focused re-run captured the local image-route event
and selected 434,155-byte PNG. Corrected only the fixture routing for
same-origin browser-local image blobs, keeping all HTTP/other resource
requests fixture-fulfilled or refused. Existing color/shelf round-trip
then passed with the expected background-kind marker and static-base
length. Full reruns both
17/17 (WebKit 28.030 s, Chromium 13.627 s), including choice matrix,
keyboard and accessibility snapshot, source-plan/pack composition,
and joined download. Current synthetic joined gzip 426 compressed /
25,208 raw bytes; bsdcat byte comparison passed (last member ISIZE
3000). No site production code, download policy or deployment changed.
Firefox's prior SWGL launch limitation remains, and real Safari/card
writing and assistive-device trials remain separate.

**Source-plan matrix (task 80, host, `3b6fe97`):** independent from
the seven card-part choices above, all 25 currently supported source
checkboxes are selected individually, plus none, all and three seeded
mixed sets. Every real browser download is compared with the canonical
Python `tools/system/build.sh check-selection` output, exact sorted
options, shared pack union, unchanged language/profile/schema, and
reference compressed-size/count display. All 25 share 17 distinct
providers; no claim of 65 general catalog options being configurable in
this route. The three fixed profiles export empty option/pack lists with
all languages; returning to the selectable profile preserves the last
selection. This is 30 valid matrix cases plus four profile/return
exports, not constructed source SYSTEM images or release inputs.

The first WebKit aggregate exceeded its History API rate limit when all
30 independent cases were rapidly replayed in one document. Each case
now starts with a fresh normal page and tests actual user selection,
leaving the browser's limit and production history behavior intact.
Full current chooser runs: WebKit 26.5 **18/18 in 39.442 s**; Chromium
156.0.8078.149 **18/18 in 24.429 s**. Both also pass joined gzip and
libarchive byte checks. No production website or default changed;
Firefox and real assistive-technology/device interaction remain open.
