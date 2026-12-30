# birdOS release configurator

The [site](../site/index.html) is where a person puts their own birdOS together. Nothing they choose there writes
to a handheld. A checksum served by the same site does **not** make a download a signed installer. The
[public page](https://danielbuva.github.io/birdOS/) can differ from the copy in your checkout. Builds are made
separately and privately, and installed as the [offline update contract](../docs/OFFLINE_UPDATE.md) describes.

For switching from another CFW, the experimental [desktop migration utility](../tools/migration/README.md) separately inventories and verifies user data before a simulated restore. It does not write real media or authenticate production releases.

The RG34XX-SP panel, controls and boot slot are fixed build inputs. Keep
per-unit variation out of the picker. The [loader](../kernel/uboot-fast/README.md)
detects RAM at every start. SD card power-up and identity checks
remain live even with the [SD-only slot candidate](../kernel/rocknix/trim/README.md#sd-only-boot-slot-experiment).

## The page, step by step

One HTML file with a few views; the address after `#` says which. A landing page (what it is, the card
conversion, a drawn walk through the four phases, the roadmap), a setup welcome (`#setup`), a wizard (`#make-start`,
`-look`, `-games`, `-apps`, `-prefs`, `-review`, `-ready`), an installation guide (`#install`, `#install-keep-N`,
`#install-fresh-N`) and short texts (systems, moving, licenses, roadmap, help and its questions). The one handheld
moves to whichever view shows it. All of it comes from `catalog.json`, `apps.json`, `menu-data.json` and `codes.json`.
The four phases keep their colors everywhere: configure, prepare, install, play. The page never imitates footage of
birdOS starting: speed is shown only with real clips and measured numbers.

It describes the first release as it should be. What isn't true yet is in the private note, not on the page.
The last wizard step shows the short code that birdOS Installer takes (`code.js`), and opened with `#installer=PORT`
its last button hands the build to the installer on the same computer. `CONVERTER_URL` in `app.js` is the installer's
address once it is published.

How do I update? lists what somebody who copies files needs: the update file and a file for each theme on the card.
With the optional `build` number beside `download.release`, each one is a link.

| File in `site/` | What it does |
| --- | --- |
| `app.js` | The page: draws every part, makes the card, knows the addresses |
| `build.js` | What a person chose, as a text and a link |
| `code.js`, `codes.json` | That choice as a short code, and back |
| `screen.js` | The handheld's screen: the menu, a look that runs, or its clip |
| `menu.js` | Draws the original menu by the launcher's rules |
| `live.js` | Which looks run here, their licenses and source |
| `launcher.woff` | The handheld's letters as a font, made by `make-font.py` |

    python3 -B tools/look-web/build.py LOOKS        # the looks that run on the page: clang, wasm-ld, Pillow, a minute
    python3 -B site/publish.py OUT --looks LOOKS    # OUT must be new or empty
    python3 -m http.server -d OUT                   # look at it

Without `--looks`, or for a look that isn't in it, the page plays its clip. The page links the checked out commit as the
source of the running looks, so what goes online has to be committed and pushed.

Nothing in `site/` is served as it lies there: [pages.yml](../.github/workflows/pages.yml) checks the catalog, fetches a
release's files if there is one, builds the looks, runs `publish.py` and puts only its folder online. A new page file goes
into its `PAGE` list. It also runs when `launcher/`, `apps/` or `tools/look*` change on `main`, since a look's screen may
have changed with them. A look that can't be built stops it, and the page that is online stays.

- **Choices** live in one short text, `#p=standard&add=...`, in the browser and in every shared link.
- **Every choice works at once** and moves nothing. No message lies over the page, and there is no Undo.
- **Somebody's link** opens the summary with their build and leaves one's own alone until "Change this setup" or the first change.
- **Old addresses** still work: `OLD` in `app.js`.
- **Addresses other tools read** keep their place and form: `catalog.json`, `codes.json` and `card/` (the
  [converter](../docs/CONVERTER.md)), `update/newest` and `update/languages` (the handheld).

`test_configurator.py` checks the published files and `test_chooser.py` uses them in the chosen browser. See
[the test commands below](#files) for choosing the browser and an executable.

## What the public page shows

The `offer` block in `options.json` decides it. The rest of the catalog
stays complete, so switching something on is one line there.

| Field | Meaning |
| --- | --- |
| `cleared` | The themes a release may offer: their ids, and `original` for the built-in menu. The owner adds each one after going through it. Empty today. While `download` is `null` the page shows every theme; with a download, only these, the catalog build refuses a release without `original`, and `check-card.py` refuses a card with any other theme |
| `download` | `null` until the owner says go: the page says it is coming soon and offers no files. Then `release`, the build name, and `sha256` of that release's `card.json` |
| `choices` | The parts a card can leave out, one per packed row of [alpha-parts.py](../tools/system/alpha-parts.py), with the older options each covers |
| `parts` | `menu`, the [tiles and languages](#home-tiles-and-menu-rows), is on. `background` publishes the files of the [menu background](#menu-background-theme-schema-1). The page has no place for it, nor for `zip`, `add` and `source`, which are off, and it doesn't read `apps`: it shows every app and look |
| `hidden` | Option and the reason. It leaves the list, the presets and old links |
| `looks` | For each other menu look (a package with `menu`): `picture` and `clip` (360x240, a few seconds, no sound; `clip` may be empty) in `site/looks/`, `about` in the words of someone using it, `like` (what it reminds of, or empty), `moves` (does it move with no button pressed, `null` until known) `kind` (its group on the page: lists, tiles, cards, tech, places or friends), `layout` (how it organizes the menu, which the page asks first: shelf, row, carousel, wall, tabs, pages, tiles, sections, cards, list, cross, strip, wheel, or special for a world of its own), `tags` (the page's filters: games for a look whose first screen is games or consoles, dark, light, calm, colorful, big for large words or pictures, old for one like an old console or computer), `words` (more words search should find it by), `off` (true takes the look out of the gallery, for art that may change; move its files from `site/looks/` to `configurator/held/`, which is not published; to put it back, move them again and drop `off`), `easy` (true for a look made for poor eyes), `ages` (such as `"5 to 7"`) and `measured`, which is `null` until A has timed it, then `menu`, `ready`, `battery` and `memory` as words (the page doesn't show them now). One entry adds a look to the gallery; `python3 configurator/build-catalog.py` after |
| `tried` | Options tried on a console with birdOS's own build. The page names the rest as waiting for their first player |
| `later` | Rows (`apps`, `themes`, `tongues`, `menu-layout`) the handheld can really change after the card is written. The page doesn't use it now |

The page offers only what a card can really leave out. Small emulators are on every card (`emulators` in the catalog):
under Custom they are quiet ticked names with nothing to press, up to eight of the best known in sight and the
rest behind "Show N more" (the count follows the catalog), and a screen reader hears "included". No sentence says it. Every other working system is in every build and listed under Systems. Presets that come out the same show
once. Old links still work: a system inside a part selects that part.

**Make my card** fetches `card/card.json`, checks it against `download.sha256`, then
joins the parts with [compose.js](../site/compose.js) and saves one `.img.gz`. To put a
version online, cut the finished image with
[card_parts.py](../kernel/rocknix/provision/card_parts.py), attach the files to the
release named after the build, and set `download`. The workflow copies them to the
site and `check-card.py` refuses a missing, changed or oversized file.

### A build for testers

A few people can get a development build while `download` stays `null`. Its card
files are encrypted and lie on the public page. The key is in the link each tester
is sent (`#testers=KEY`), after the `#`, which a browser never sends to a server.
With it the page says "Development build", offers only what that card holds
(themes that aren't cleared included) and shows how to write the card with
Raspberry Pi Imager. Without it the page is as it was.

1. Cut the image with [card_parts.py](../kernel/rocknix/provision/card_parts.py).
2. `python3 configurator/testers.py PARTS OUT --key KEYFILE --source ARCHIVE` checks the parts like a
   release's, encrypts them into `OUT` and prints the link. Keep `KEYFILE` out of
   the repository. The same key keeps the same link for a later build.
3. Attach everything in `OUT` to a pre-release, set `testers` to its tag and push.

Everyone can download the encrypted files and see that they are there. Anyone who
has the link can read them, also when it was passed on. A new key and a new upload
stop an old link, but a card file already downloaded stays with whoever has it.
`ARCHIVE` is the changed bootloader source, which its license gives everyone who
gets the card. It is encrypted like the rest, and the page offers it at the top and
beside the card file. With `--source-apart` it is left out of `OUT`: whoever sends a
tester the link sends the file with it, and the page names it beside the card file.
The other source is in this repository.

The installation guide follows birdOS Installer ([CONVERTER](../docs/CONVERTER.md)). Change both together. On a phone
the last wizard step sends the build to the computer. Making the card shows its progress, asks before the page is
closed, and tries a part again after a dropped connection or a server error.

Apps come from `apps/*/app.tsv` ([APPS](../docs/APPS.md)), and from the card's own list once there is one. A
package with a `menu` line is a look and shows under Looks. One the card hasn't got yet is said and left out of the file.

App pictures, where available, show the real screen at 720x480 and live in
`configurator/held/apps/ID.png`. `publish.py` puts these files online as `apps/ID.png`; the app tile uses its name
when no picture is available. See [the store's first list](../tools/apps/list.tsv).

Unhide an option only when it changes what ends up on the card. The
publisher leaves out the files of parts that are off. The
page never reads GitHub's latest release, so publishing one announces nothing.

### Later builds

[publish-update.py](publish-update.py) puts a newer signed update on the testers' channel
([how a handheld gets it](../docs/ONE_BUILD_UPDATE.md#a-testers-channel)). Its files are encrypted release files of
`update-files`; the page copies only the list of builds and of sources. It refuses unless all of this holds:

| It needs | As |
| --- | --- |
| A test record of exactly that update file | `{"record": "tests", "sha256", "commit", "what_changed", "release_sh", "github_run", "starts_and_first_press", "update_from_testers_build", "changed": {"updater_filesystem_or_start", "kernel_fast_start_or_late_code"}}`. A true under `changed` also needs `power_cut_cases` or `failure_cases` |
| A handheld record of the same file | `{"record": "handheld", "sha256", "unit", "from_build", "five_starts", "power_off", "game_save", "sound", "wifi", "lid", "changed": {"kernel_or_card_speed"}}`. A true under `changed` also needs `restarts_50` and `compare_1gb`. `from_build` is the build testers have |
| The complete sources of that commit | [source-bundle.py](../tools/system/source-bundle.py)'s folder, without `MISSING.txt`. Only files testers don't have yet go up |
| The themes and languages the update lists | `--looks`, the folder they were built in |

The first build testers get, and one that names other bootloaders, need the owner's own yes (`--owner-said-yes`).
A release build never goes this way. `--upload` sends the files and builds the page again; it never makes the
release itself. [check-channel.py](check-channel.py) asks the real release address what a handheld will ask it,
with a probe file that it removes again.

## Home tiles and menu rows

`build-catalog.py` copies the roots and rows of [menu.tsv](../launcher/menu.tsv) into the
catalog, so a new row appears here by itself. The page offers Home as Everything, Games or Systems (the `home` key). For Everything it sets the tiles of Home: their order, and any from 2 to 18, Settings and Quit among them. It also sets the button layout, then its style, from `controllers` in the catalog (a new card writes `Bird/state/button-layout` and `button-style` only for what isn't the default). It has no list to leave out
rows, but a link with `hide` still does, and "What's in it" can bring them back. Both end up in `Bird/state/home-tiles` and `Bird/choices.txt` of the card image
([what they mean](../docs/MENU.md#tiles)). The link carries them (`tiles`, `hide`).

- Settings and Quit keep a tile. Updates and Shutdown, and the pages above them, can't be hidden.
- A row of a part in `hidden`, such as Wi-Fi, isn't listed.
- Tested on a host only, like the menu itself. `"menu": false` in `parts` takes it off the page.

## Which choices belong here

Follow the [feature policy](../DEV_PLAN.md#feature-policy). Use presets
and a few recognizable capabilities. HDMI is an existing untested option.
A core or settings profile that changes compatibility or behavior is a
candidate for a grouped choice. Keep individual tuning flags and routine
in-game preferences out of the picker. A maintainer's personal preset
must never define what other RG34XX-SP owners can install.

Before offering an option, test inclusion, omission, dependency resolution,
upgrade and re-enabling with existing settings and saves. Removing software
must leave user data intact. Label unverified support accurately.

## Files

| File | Role |
| --- | --- |
| `options.json` | Hand-authored options, groups, packs (SYSTEM path prefixes), presets |
| `../kernel/rocknix/system-prune.tsv` | Never-shipped list: what release SYSTEMs leave out |
| `build-catalog.py` | Derives game systems from `run-content.sh`'s `rocknix_tuple` table, validates, writes `site/catalog.json` |
| `pack-sizes.tsv` | Measured uncompressed sizes; regenerate with `--measure <SYSTEM output-inventory.tsv>` |
| `pack-downloads.tsv` | Measured pack downloads and additional first-use storage |
| `build-packs.py` | Builds `*.birdpack` files and `packs-manifest.json` from an unpacked SYSTEM tree |
| `../site/publish.py` | Writes the public site to a folder |
| `../site/plans.js` | What of the catalog is offered, and the rules for old card settings and source recipes |
| `selection-vectors.json` | Shared `plans.js` and source-checker acceptance cases |
| `test_configurator.py` | Catalog, route parity, parser, published files and pack build checks |
| `test_chooser.py` | The published site in an offline browser (Chromium by default): every place, old links, a look that runs, and the bytes of a card made from choices |
| `test_selection.py` | Source plans through the real checker, pack builder and assembly |

Regenerate after changing options, the dispatcher or the language recipe:

    python3 configurator/build-catalog.py
    python3 configurator/test_configurator.py
    python3 configurator/test_chooser.py
    python3 configurator/test_selection.py

`test_chooser.py` uses Python Playwright. Chromium is the default; set `PLAYWRIGHT_BROWSER=firefox` or
`PLAYWRIGHT_BROWSER=webkit` for the other supported test engines. To use an existing executable, set
`PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`, `PLAYWRIGHT_FIREFOX_EXECUTABLE_PATH` or
`PLAYWRIGHT_WEBKIT_EXECUTABLE_PATH` for the chosen engine; Chromium also looks for `chromium-headless-shell`.
It intercepts all requests, serves the published files and a made-up release, and needs no server. Firefox skips
the mobile touch-only checks. It builds one running look and skips that part without clang and `wasm-ld`. The
SquashFS round trip needs `mksquashfs` and `unsquashfs`. Missing browser coverage is a skip, not a pass.

## Source plans

`bird-selection.json` is written by hand. The page before 2026-12-25 could save one. The present page can't.

    tools/system/build.sh check-selection bird-selection.json

The four fields are `schema` (`bird-selection-v1`), `profile`, `options` and
`languages`. Reject unknown fields, duplicate keys, unsorted or repeated
choices and incompatible profiles. The browser, builder and update verifier
must use the same catalog revision. The JSON is an untrusted request.
It can narrow eligible signed updates, never authorize a payload.

* **Pick systems** (`packs`): sorted supported RetroArch and media IDs.
  Empty means no optional routes. The 25 routes share providers, including
  Gambatte and MPV. A shared download does not authorize both routes.
  No selectable app catalogs here: `languages` must be `"all"`. The estimates
  use the reference pack table, not source-build measurements.
* **Native apps**, **Compatibility** and **Extra 32-bit support** map to
  `native`, `full` and `multilib`. Each has a fixed app set (`options: []`).
  The latter two need private compatibility inputs. Their historical
  compressed SYSTEM sizes are not a new measurement or a guarantee.
  These profiles are composition requests, not aliases for the old signed
  full SYSTEM. See the [source profiles](../tools/system/README.md#native-applications-without-compatibility-imports).
* Keep all resources, including extra legacy catalogs, or supply a sorted
  comma-separated UI language list with `en`. The catalog derives provider
  coverage and saved-only reader support from
  [the language recipe](../tools/system/languages.py). The 54 choices
  control availability in KOReader and PPSSPP, not preferred language,
  game locale, launcher labels, keyboards, fonts or user content. Re-enable
  resources by recomposing the read-only system, not by replacing profiles.

## Options and dependencies

An option is what a person ticks. It names the packs it needs and the options
it `requires`. The page keeps the selection closed: ticking 32-bit ports adds
PortMaster, unticking PortMaster removes 32-bit ports, and it says so. Two options can share
a pack (music and movies both use `mpv`; Game Boy and Game Boy Color both use
`core-gambatte`), so sizes are counted per pack, once.

Status: `supported` (device-tested in birdOS), `untested` (ships in ROCKNIX but
birdOS has not tested it; planning only), `planned` (shown, not selectable),
`included` (always on, shown ticked and locked).

USB host (OTG gamepads, drives, USB audio) is a pack of 16 kernel modules
(EHCI/OHCI, usb-storage/UAS, SCSI disk, usbhid, USB audio, usbmon; list in the
trim kernel work). udev autoloads them from the DTB's ehci0/ohci0 nodes, so the
pack must be the only place they exist. USB core and MUSB dual-role stay built
in for the USB-C gadget. The Tier 1 SYSTEM inventory measures this pack at
1,565,624 bytes uncompressed. The built LZ4 squashfs is 573,440 bytes.

HDMI is a DTB choice, hidden on the page. Only Full selects it by default. Builds use `BIRD_HDMI=on` to include
the HDMI tree and boot audio routing. Panel builds omit the HDMI route and disable those DTB nodes.
The future installer must pair the tree with the matching verified runtime.
To switch an installed card, pin both trees in the release and let the device
rewrite the one FDT line in `extlinux.conf` after startup, for the next boot.
Never probe HDMI on a panel boot. Not implemented.
Copying a DTB pack alone cannot change an immutable release.

## Sizes (ROCKNIX 20260701 SYSTEM)

| | Uncompressed | On the card (zstd squashfs) |
| --- | --- | --- |
| Whole SYSTEM before pruning | 3.83 GB | 1.21 GB |
| Never run by any birdOS build (`kernel/rocknix/system-prune.tsv`) | 2.61 GB | |
| Release SYSTEM after pruning (base plus every pack still inside) | 1.23 GB | 378 MB |
| Base left once packs move out too | 717 MB | |
| All packs together (KOReader counted unpacked) | 617 MB | |

The never-shipped list is the release prune policy,
`kernel/rocknix/system-prune.tsv`. The retired stock release built its
SYSTEM without it, and `build-catalog.py --measure` reads the same file. Packs are still inside the release SYSTEM until the device
side of the pack contract below exists.

The next base trim needs an ELF dependency walk. Candidates include
`usr/lib/compat` (41 MB), RetroArch assets (34 MB), ICU data (31 MB),
apitrace, glmark2 and GTK. Keep gdb and perf for debugging.
The page uses an LZ4 ratio of 0.42 only where no published or measured
download size is available. A file budget combines the unpacked base,
selected packs and known first-use expansion. It is neither a measured
installed image nor a free-space check. Themes, personal files and update
staging space are separate.

## Systems added from ROCKNIX's H700 build (2026-12-11)

ROCKNIX's own RG34XX-SP SYSTEM already ships about 120 libretro cores; birdOS
only dispatched 16. These 24 folders are now wired through the same fast
RetroArch path (`run-content.sh --retroarch`, no runemu.sh) as every other
RetroArch system, using the core ROCKNIX picks for this chip. They show an
"untested" pill until a device run confirms launch, controls, audio, saving
and exit to menu.

| Folder | System | Core | BIOS needed |
| --- | --- | --- | --- |
| PS | PlayStation | pcsx_rearmed (64-bit, ARM64 dynarec) | none (scph1001.bin optional) |
| MS, SG1000 | Master System, SG-1000 | gearsystem (already in base for Game Gear) | none |
| SEGACD, 32X | Sega CD, 32X | genesis_plus_gx (already in base), picodrive | bios_CD_U.bin for Sega CD |
| PCECD | PC Engine CD | beetle_pce_fast (already in base) | syscard3.pce |
| NEOGEO | Neo Geo (arcade group) | fbneo (already in base) | neogeo.zip |
| NEOCD | Neo Geo CD | neocd | bios/neocd/ |
| NGP, WS, LYNX, VB, POKEMINI | Neo Geo Pocket, WonderSwan, Lynx, Virtual Boy, Pokémon Mini | beetle_ngp, beetle_wswan, handy, beetle_vb, pokemini | lynxboot.img for Lynx |
| SGB | Super Game Boy: the Game Boy games a person puts in this folder, with their border | mgba (already in base for GBA) | none |
| SUPERVISION | Watara Supervision | potator | none |
| A5200, A7800, COLECO, INTV, VECTREX | Atari 5200/7800, ColecoVision, Intellivision, Vectrex | a5200, prosystem, gearcoleco, freeintv, vecx | 5200.rom, colecovision.rom, exec.bin + grom.bin |
| SATURN | Saturn | yabasanshiro (libretro) | optional; most games too slow on the H700 |
| AMIGA, C64, ZXS, CPC, TIC80 | Amiga, C64, ZX Spectrum, Amstrad CPC, TIC-80 (computers group) | puae2021, vice_x64, fuse, cap32, tic80 | kick34005.A500 for most Amiga games |
| ARDUBOY, CHIP8, WASM4, UZEBOX, VIRCON32 | Arduboy, CHIP-8, WASM-4, Uzebox, Vircon32 | arduous, jaxe, wasm4, uzem, vircon32 | none |
| MEGADUCK, SUPERGRAFX, SEGAPICO, ATARI800, ZX81 | Mega Duck, SuperGrafx, Sega Pico, Atari 8-bit, ZX81 | sameduck, beetle_supergrafx, genesis_plus_gx, atari800, 81 | none |
| DOOM, QUAKE, CAVESTORY | the three games' own engines, with the game's files | prboom, tyrquake, nxengine | none |
| EASYRPG | RPG Maker 2000 and 2003 games | easyrpg | none |
| SCUMMVM | point-and-click adventures (computers group), its own part that a card can leave out | scummvm | none |
| ATARIST, X68000, ODYSSEY2, CHANNELF | Atari ST, Sharp X68000, Odyssey 2, Channel F | hatari, px68k, o2em, freechaf | tos.img, keropi/iplrom.dat and cgrom.dat, o2rom.bin, sl31253.bin and sl31254.bin |
| DAPHNE | Laserdisc | hypseushw | each game's own files in `roms/`, `vldp/` and `framefile/` |
| APPLE2 | Apple II | applewin | three ROM files in `bios/apple2/`: `Apple2e_Enhanced.rom`, `Apple2e_Enhanced_Video.rom`, `DISK2.rom` |
| PC88, PC98, X1 | PC-8800, PC-9800, Sharp X1 | quasi88, np2kai, x1 | quasi88/n88.rom for PC-8800; np2kai/bios.rom and np2kai/font.bmp for PC-9800 |
| VIC20, PLUS4, C128, PET | the other Commodore computers | vice_xvic, vice_xplus4, vice_x128, vice_xpet | none |
| 3DO | 3DO; only some games run well | opera | panafz10.bin or another 3DO BIOS |
| J2ME | Java phone games, one .jar each | nano_j2me | none, and no Java |

Cost: the new cores add 29.5 MB uncompressed to the release SYSTEM until the
lazy pack mount exists. They cost no boot or menu time: the launcher's
generated catalog only holds folders that have games, so it is byte-identical
on a card without them, and `rocknix_tuple` is one more line per folder in a
`case` that runs once per launch.

The 16 cores added on 2026-12-24 (ARDUBOY down to CHANNELF above, without
Sega Pico, which Genesis Plus GX already plays) add about 18.5 MB uncompressed,
about 5.7 MB packed. All 16 cross-compile for the Cortex-A53; CHIP-8, WASM-4
and Doom also ran frames under emulation. None is built into a SYSTEM or tried
on a handheld, and their pack sizes are from the cloud's compiler.

ScummVM needs one folder per game in `ROMS/SCUMMVM`. A folder with no `.scummvm` file gets an empty one
from the card's index, after boot, and the core then finds out which game it is (`scummvm-hook.patch`); a
file that holds a game ID still works. Folders on a second card are not touched. The core also
takes its themes, fonts and engine files from the system (`scummvm-data.patch`), so a card needs none; a
`scummvm/theme` or `scummvm/extra` folder in the bios folder still wins.

A game whose core refuses to start without a BIOS file the card lacks now shows the file's name
instead of dropping back to the menu (`missing_bios` in `run-content.sh`).

ScummVM is much the largest core: 136 MB, and 89 MB of engine data, about 130 MB packed (cross-compiled in
the cloud, gzip). That is why it is a part of its own, off in every preset. It cross-compiles and loads under
emulation; no game was started with it.

EasyRPG is one `.zip` or `.easyrpg` per game, about 5 MB packed with the libraries built into it. A game
that needs the RPG Maker runtime files looks for them in `bios/rtp/2000` and `bios/rtp/2003`; nothing is
downloaded. Its saves go to the save folder, one folder per game (`easyrpg-saves.patch`). It is built
without ICU, so text in Japanese or another non-Latin encoding shows wrong. It ran EasyRPG's own test game
on a computer, not on a handheld.

The eleven cores added on 2026-12-25 (quasi88 to nano_j2me above) add about 25 MB uncompressed, 8 MB packed.
All cross-compile for the Cortex-A53 with the cloud's gcc and drew something on a PC
(`tools/cloud/core-try.py`); Opera only loaded, for want of a BIOS. None is built with birdOS's own toolchain
or tried on a handheld. Neo Geo's home-console (AES) mode needs no core of its own: in a game, Menu + X,
Core Options, Neo-Geo mode.

Three more are games more than machines, each one folder of its own files, for which the library index leaves
the empty file the menu lists: Wolfenstein 3D (`ROMS/WOLF/<game>/`, ecwolf), Out Run (`ROMS/OUTRUN/` with the
arcade ROM files, cannonball) and NScripter visual novels (`ROMS/ONSCRIPTER/<game>/` with a `default.ttf`,
onscripter).

Not added: SAM Coupé (the only libretro core for it loads no game file, has no sound and saves nothing), Thomson (the theodore core carries Thomson's ROMs, and no permission
for them was found).

PlayStation uses the 64-bit `pcsx_rearmed`, not ROCKNIX's default
`pcsx_rearmed32`, so it doesn't need the 32-bit `compat32` libraries.

## Researched and not offered

* **Dolphin (GameCube/Wii).** ROCKNIX doesn't build it for the H700. The
  community H700 build now has published source:
  [dolphin-rt-core](https://github.com/SilverCrow2323/dolphin-rt-core)
  (GPL-3.0) builds a pinned upstream Dolphin revision with H700 patches and
  ships the matching source archive. Its muOS and Knulli builds open their
  window through fbdev EGL on the Mali blob, so they can't run on birdOS's
  Mesa Panfrost stack. An experimental ROCKNIX build adds Wayland on Panfrost,
  but its own notes say it isn't yet working on a device (read 2026-12-22 at
  e718324). Reported results on the RG34XX-SP: a handful of light games at
  35 to 60 fps, most at 10 to 25 fps, some at 0 to 5 fps in busy scenes. Not
  shippable, and not a good experience on this chip.
* **Jaguar, PC-FX, BBC Micro.** Probably slow on the H700 (Jaguar) or niche. Easy to add the same way if wanted.

## Candidate packs (pruned, not offered yet)

Real emulators ROCKNIX ships that birdOS doesn't dispatch from
`run-content.sh`. They are out of the base for everyone. Each can come back as
an optional pack once birdOS wires a folder to it and it's device-tested; that's
the owner's call. Sizes are uncompressed.

| Candidate | What it runs | Size |
| --- | --- | --- |
| ScummVM (standalone and its data; the core is offered above) | point-and-click adventures | 350 MB |
| DuckStation (standalone) | PlayStation | 82 MB |
| Wine | Windows games | 558 MB |
| MAME (current, libretro) | arcade (birdOS uses mame2003_plus and fbneo) | 382 MB |
| Flycast (standalone) | Dreamcast (birdOS uses the flycast2021 core) | 28 MB |
| GZDoom | Doom engine games | 26 MB |
| Amiberry, Hatari | Amiga, Atari ST | 22 MB, 15 MB |
| VICE | Commodore 64/128/VIC-20/PET | 31 MB |
| Mednafen, Yaba Sanshiro, Hypseus | multi-system, Saturn, laserdisc | 8, 3, 7 MB |
| Other libretro cores (about 200) | PS1, Saturn, Amiga, computers, … | see `pack-sizes.tsv` after `--measure` |

Shaders (120 MB), the RetroArch content database (162 MB), the
EmulationStation theme and assets, Syncthing, Tailscale and rclone are pruned
as well; they aren't packs because birdOS has nothing that would use them.

## Pack format (`*.birdpack`, schema 1)

* A read-only SquashFS, LZ4 (`-Xhc`), root ownership and zero timestamps.
  Keep SYSTEM file modes, not host extended attributes. Generated directories
  use 0755 and headers, bootstrap and extra data files use 0644 regardless of
  the build umask. Use matching SquashFS tooling for byte comparisons.
* Its root mirrors SYSTEM paths (`usr/lib/libretro/snes9x_libretro.so`, ...).
* `pack.tsv` at the root: `birdpack 1`, `id`, `release`, then one row per file:
  `path  bytes  sha256` (or `path  link  target`).
* A pack only works with the release it was built for (`release` must match).

`packs-manifest.json` (a release asset) lists every pack's file, bytes and
SHA-256, and optionally the base image. A same-origin manifest is not an
independent authentication channel. Only the trusted installer can
check a signed transition and real card contents.

In two clean cloud roots, the locked Gambatte source (`6924c76ba0`),
birdOS option generator and Debian AArch64 GCC 14.2 produced the same
793,256-byte stripped core (`b712479c7052`). QEMU user mode loaded its
metadata. Previously umask 077 made the pack root 0700 and changed the
hash versus 022. Both now give the same 323,584-byte `v6.23-source` pack
(`e12c60864403`, squashfs-tools 4.6.1), including a replay with
`SOURCE_DATE_EPOCH`. This checks one GPLv2 provider and the pack path, not
the pinned Buildroot SDK, full images, gameplay or redistribution approval.
Keep corresponding source and notices with release evidence.

Build into a new or empty `--out`. The CLI stages the whole set beside it
and renames only after writing the manifest. Rebuild into another folder;
never replace a pack beneath an existing manifest. `--only` requires every
requested ID and its external inputs. Metadata alone cannot supply a core.
Keep the input tree immutable during assembly.

The 47-pack catalog needed 45 SYSTEM walks; it now needs one. In a warm
cloud-host fixture (10,002 files, 5,002 selected), inventory alone took
3,300 → 19 ms median across six runs each. Ordered matches, the two
generated packs and their manifest matched byte for byte. This excludes
compression, installation and any device timing.

### PortMaster on fresh cards

The embedded ROCKNIX archive is from May. It cannot satisfy birdOS's
[July provider manifest](../kernel/rocknix/stock-root/portmaster-provider.manifest.tsv).
Pass the exact [2026.12.16-1557 archive](https://github.com/PortsMaster/PortMaster-GUI/releases/download/2026.12.16-1557/PortMaster.zip)
to the pack builder. The local example below assumes an unpacked Tier 1 SYSTEM.
Add `--koreader-archive` and `--hdmi-dtb` when building those packs.

```sh
python3 configurator/build-packs.py --system-root /path/to/system \
  --release "$RELEASE" --out /path/to/packs --portmaster-archive /path/to/PortMaster.zip
python3 configurator/build-catalog.py --measure-packs /path/to/packs/packs-manifest.json
```

The pack builder checks the archive length and SHA-256, expands the nested
Python dependencies and fonts, compares the managed files to the release
manifest, then replaces only the pack's bootstrap zip. Existing cards keep
their installed provider and completion checkpoint. A build without that
input omits `portmaster-runtime`, which is required by both Ports and Books.
Explicitly requesting the pack without the pinned archive fails.

The Tier 1 test build produced 46 packs totaling 262,668,288 bytes without
KOReader. PortMaster's pack uses 58,093,568 bytes plus 110,896,734 bytes
of extracted files at first use. Its two font locations are already populated,
so it does not need the upstream first-use copy. The installer still requires
the provider verifier to succeed before publishing the checkpoint.

`pack-downloads.tsv` records local measurements for estimates. Regenerate
it from a complete candidate build, since a partial build replaces those
measurements with just the packs it built. A published manifest takes
precedence. Local measurements never make a pack available for download.

## Gone from the page (2026-12-25)

The page that took this one's place has no ZIP of packs, no **Add to my card**, no opening or saving of `bird-config.json`,
no source plans and no menu background. All were hidden from the public. Git has them (`site/index.html` before that day), and
[apps and looks](../docs/APPS.md) can be added on the handheld instead. Cards that hold a `bird-config.json` keep it through updates.
`birdPlans.card` and `birdPlans.source` in `plans.js` still say what a valid file is.

## Menu background (theme schema 1)

A build can replace the launcher's menu background. The launcher already
reads its wallpaper as a headerless file that it mmaps and copies: only the
nine screen regions left visible around the opaque menu chrome, B,G,R,X rows
padded to an even width, 852,848 bytes (`fixed-visible-regions-v1`, see
`launcher/README.md`). Pixels behind the menu are never stored or drawn, and
navigation redraws only dirty rows, so the renderer needed no change.

The page before 2026-12-25 cropped and scaled a picture to 720x480 and wrote `BIRD/bird-theme/`:

    theme.tsv            schema bird-theme-v1, file names, both SHA-256s
    background.png       720x480 8-bit RGB PNG, the build's exact input contract
    launcher-base.xrgb   the packed static base, byte-identical to the build's

Byte identity was checked: feeding the default backdrop through that page gave
the pinned `017dfa6a…` static base, and a custom photo's `background.png` run
through `generate-launcher-bootlogo.py` reproduces the page's
`launcher-base.xrgb` exactly.

Pass it to the early launcher builder:

    BIRD_BACKDROP=/path/bird-theme/background.png \
    BIRD_BACKDROP_STATIC_SHA256=<static-base-sha256 from theme.tsv> \
    sh kernel/rocknix/build-stock-root-early-initramfs.sh ...

Both copies (early overlay `/opt/bird/launcher-base.xrgb` and final-root
`/flash/bird/launcher-base.xrgb`) come from it, and the build fails unless it
reproduces the pinned static base. It refuses `BIRD_REUSE_UBOOT_FRAME`, whose
verified identity is the default frame's.

Latency: the first frame copies the same 852,848 bytes either way. The only
difference is how well the edges compress in the gzip early overlay that U-Boot
reads at about 21.8 MB/s: a flat color is
about as fast as the default (a simple drawing), a photo up to about 16 ms slower, pure noise about 33 ms. Device
timing of a custom-background release is still to be done.

Themes: the visible regions are no longer hard-coded. Each theme in
`themes/<id>/theme.json` declares its opaque chrome, and the build derives the
regions, the launcher's copy table from it (see
`themes/README.md`). `theme.tsv` names the theme the picture was packed for.

## Original device contract (partial implementation)

The [split experiment](../docs/COMPONENTS.md#local-split-experiment)
implements the core and MPV subset. The full contract below is not a claim
that all listed providers or public card workflows are available.

Latency first: a pack must cost nothing at boot whether present or absent.

1. Packs live at `/storage/bird-data/Bird/packs/<id>.birdpack` (BIRD-DATA; BIRD is only 128 MiB). Nothing scans that folder
   at boot.
2. `run-content.sh` maps a launch to its pack (it already maps the folder to
   the core) and, on that pack's first use since boot, loop-mounts it
   read-only at `/run/bird/packs/<id>` (one `mount`, a few ms, inside the game
   load path), then passes RetroArch `-L /run/bird/packs/<id>/usr/lib/libretro/<core>_libretro.so`.
   Standalone emulators run from the mounted tree the same way.
3. A missing pack shows a "not on this card" message instead of launching.
4. Wi-Fi and Bluetooth packs are mounted by the code that starts those radios
   (today only PortMaster brings Wi-Fi up), which then `modprobe`s the modules
   from the pack, so a card without them never loads the drivers. In the trim
   kernel, Wi-Fi (cfg80211, mac80211, rtw88 8821cs) and Bluetooth are modules
   and their firmware is outside the Image. The modules and firmware must live
   **only** in the pack (`rtw88/rtw8821c_fw.bin`; `rtl_bt/rtl8821cs_fw.bin` and
   `rtl8821cs_config.bin`): if they stay in SYSTEM's `/lib/modules`, udev
   autoloads rtw88 after boot. The pack prefixes already claim those paths;
   re-run `build-catalog.py --measure` against the trim kernel's SYSTEM
   inventory once it exists, since today's SYSTEM has these drivers built in.
5. The base image's SYSTEM is built without every pack's files. (Releases
   already leave out the never-shipped list.)

## Still needed before a real release

* **Public fresh-card image.** Private layout fixtures are distinct from a
  supported distribution. The updated Tier 1 pack build produced 262,668,288 bytes of LZ4
  squashfs packs before KOReader. A fresh Full image needs room for those
  packs plus the boot files and staging space. The installed 128 MiB BIRD
  partition cannot hold them. The fresh image also needs a SYSTEM with the
  optional payloads moved into packs.
* **Complete device contract** beyond the private split experiment. Validate
  missing-pack messages and game-load latency with and without packs.
* **Kernel**: done in the trim profile (Wi-Fi and Bluetooth modules, firmware
  out of the Image, loop/squashfs/LZ4 built in). The image builder must keep
  those modules and firmware out of the base SYSTEM.
* **SYSTEM strip**: the "Strip unused parts from the birdOS system" work removes
  the never-shipped list; pack prefixes here are the contract for what moves
  into packs rather than being deleted.
* **Release tooling**: run `build-packs.py` against the release's SYSTEM and
  upload the packs, `packs-manifest.json` and base image as release assets in
  the public repo.

### Solid-color backgrounds

`BIRD_BACKGROUND_COLOR=rrggbb` makes a build that fills the menu background directly in
the launcher instead of reading `launcher-base.xrgb` (device timing not measured
yet). It can't be combined with `BIRD_REUSE_UBOOT_FRAME=1`.

## Feedback and theme requests

The page links to GitHub issue forms in `.github/ISSUE_TEMPLATE/` (theme
request, feature, problem, general feedback). Links prefill the `config` field
with the page's share link, once there is a build, and `release` with the offered version (GitHub
issue forms prefill a field from a query parameter named after its `id`).
Filing an issue needs a GitHub account.

## Short codes

`site/code.js` writes a build as a code to type into the installer: 3 letters for a preset, 5 with a look, 2 more for each further choice.
The code holds the choices, so nothing is stored on a server. `site/codes.json` numbers every choice and only grows: run
`configurator/build-codes.py` after adding an app, a look, a part, a menu row, a controller or a language. `test-installer-build.py` compares the cards
that the page, the link and the code make, byte for byte.
A new kind of choice (a new key in the link) also needs its key in `site/code.js` and its rules in `converter/build.go`. Until then a
build with it has no code, so nobody gets a code that forgets a choice.
