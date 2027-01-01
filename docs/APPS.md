# Apps and the birdOS app store

Apps are optional programs that a person adds to their handheld, such as a clock or a web browser. This page says
how one is packaged, added, started and stored. None is preinstalled. A person adds an app in the configurator, in the app store on
the handheld (**Tools > App Store**, once enabled) or by copying one file to the card
(2026-12-23).

State: **format 1 is a draft to build against. No app and no key is in any build, and nothing is published.**
The tool that makes packages works on a computer. The handheld's side is in build 17 and later: adding,
updating, removing, starting, the hooks and the store's screen. It is tested on a computer with real packages and
in an ARM guest with the real start-up, not yet tried on a handheld. What is firm and what may still move: [the list](#what-may-still-change).

**The store is switched off until the owner says so.** Its App Store row in `launcher/menu.tsv` is `later`;
Emulators is under Settings > Games and Downloads under Tools. No build holds `apps.pubs`, so it would refuse every package. Switching it on takes the apps key
beside the build's (`apps.pub`, see `tools/system/release.sh`) and `open	app:store` in that row. In the configurator it is
`offer.parts.apps`. A card without apps pays one failed open in the menu and one lookup after it.

## An app in one minute

1. Make a folder with your program and an `app.tsv`:

   ```text
   clock/
     app.tsv
     bin/clock
     lib/            only libraries the system doesn't have
     LICENSES/       required: your license and those of what you bring
   ```

2. Describe it. Tabs between columns, one fact a line:

   ```text
   birdapp	1
   id	clock
   number	1
   version	1.0
   name	Clock
   about	Clock, stopwatch, timer and alarms
   license	GPL-2.0-or-later
   source	https://github.com/danielbuva/birdOS
   start	screen	bin/clock
   row	tools	CLOCK	clock
   row	tools	TIMER	timer
   ```

3. Check and pack it with [app.py](../tools/apps/app.py). A throwaway key will do:

   ```sh
   openssl genrsa -out test.key 3072
   python3 -B tools/apps/app.py check clock/
   python3 -B tools/apps/app.py pack clock/ test.key clock-1.birdapp
   ```

Recipes live in `apps/<id>/` on main: `app.tsv` and a `build.sh OUT` that fills the folder above.
`app.py build ID KEY FOLDER` does all of it in one go. No built file goes into Git.

**The whole store in one command:** `tools/apps/release.sh KEY FOLDER` builds and signs every app that
[list.tsv](../tools/apps/list.tsv) offers and writes `apps.tsv`. It needs Docker and a connection, nothing of the
system's build, and publishes nothing. All compilers are in [one pinned container](../tools/apps/toolbox/Dockerfile).
An app that `list.tsv` holds back says why there. The browser's engine has a build of its own.

## Ours, or from upstream

Core apps are our own. The others are a pinned upstream version, a few small patches and a birdOS
wrapper, so a new version is a changed pin and not a merge (2026-12-23). `apps/<id>/upstream.tsv` says it all:

```text
upstream	1
git	moonlight	https://github.com/example/moonlight	v6.1	<40-digit commit>
patch	moonlight	0001-exit.patch	The exit chord ends the stream
file	font	https://example.org/font-2.tar.gz	2	<sha256>
```

`build.sh` runs in a folder that holds each source under its name, already fetched, checked and patched, and
installs into `$1`. Wrappers and our own files stay in `apps/<id>/`.

| | |
| --- | --- |
| A newer version | `app.py try ID NAME v6.2` says which patches still fit, and prints the line to put in. A `file` needs its new address as one more word |
| Every pin at once | `app.py pins`: app, kind, name, address, version, pin, number of patches. For the private upstream-watch kit |
| Several apps for one job | Each is an app of its own with `job browser` and `pick FAST, BUT NO VIDEO` in its `app.tsv`. The store shows apps with the same `job` side by side with those lines |
| Credit | `source` is the original project, `about` says what it is, `LICENSES/` holds its license and notices |

## app.tsv

| Line | Meaning |
| --- | --- |
| `id` | `a-z0-9-`, 2 to 24 characters, never changes. It names the data folder |
| `number` | Whole number, goes up with every release. Only this decides what is newer |
| `version`, `name`, `about` | What a person reads. Up to 12, 18 and 60 characters |
| `license`, `source` | SPDX name and where the source is |
| `start KIND PROGRAM` | One program, relative to the package. [Kinds](#starting) |
| `row PAGE LABEL [WORD]` | A menu row, up to 8. `PAGE` is the id of a page or list in [menu.tsv](../launcher/menu.tsv), such as `tools`, `listen` or `create.music`. `WORD` (`a-z0-9-`, with the id at most 39 characters) becomes the program's first argument |
| `needs sound` | Audio is up, with the saved volume, before the program starts |
| `needs wifi` | The store says so. The app turns it on [for its own job](#wi-fi), and it is off again after the app |
| `needs player` | The app uses the player (`mpv`) when the card has it, and starts either way |
| `needs part NAME` | An [optional part](CHOICES.md) of birdOS, mounted first |
| `folder PATH` | A folder of the person's under `MEDIA/` or `ROMS/`, made if missing. For example `folder CREATE/Kerf` is `MEDIA/CREATE/Kerf`. Inside `CREATE`, `LISTEN`, `READ`, `WATCH` or `ROMS`, or `PHOTOS`, which no media page lists |
| `opens PATH` | Files below this media folder, one of the app's own, open in the app instead of the plain player, from every page, Recent and Favorites. The file's full path, such as `/storage/media/LISTEN/Radio/name.m3u`, is then the first argument. If two apps claim a folder, the first in the alphabet gets it. A music player with a folder of its own in Listen may claim all of `LISTEN` ([Warbler Deck](../apps/warbler/README.md)) |
| `library` | The app can add games or media. When it did, it makes the file named by `BIRD_CHANGED` (`: >"$BIRD_CHANGED"`), and the lists are read again before the menu comes back. That costs about half a second, so don't make it when nothing changed |
| `get GROUP LABEL FILE SIZE SHA256 URL` | A big download that isn't in the package. [Extra files](#extra-files) |
| `job WORD`, `pick TEXT` | For [several apps that do the same](#ours-or-from-upstream): what they have in common, and in up to 60 characters when to take this one |
| `on ...`, `use NAME` | [Hooks](#hooks) |
| `menu 1` | This is a [theme](FRONTENDS.md#choosing-one-and-keeping-it): a whole menu for the start. It has one row, on `manage.appearance.themes`, and needs a second signature |

An unknown line refuses the app, so an old birdOS never runs half of a newer format.
Labels and names use the menu's letters: `A-Z 0-9 space ! % & ' ( ) * , . / : > ? -`.

There are **no dependencies between apps**, and no code runs when an app is added or removed. Bring what you need, or
use what every birdOS has. A piece that several apps and the store need, such as `bird-phone`, is a small idle file in birdOS itself.

### What every birdOS has

Format 1 promises the C library, libstdc++, SDL2, EGL and GLES, the audio client libraries,
Bash, BusyBox, Python 3, `mpv`, `curl` with `libcurl.so.4`, and the root certificates. `app.py pack` lists every library your programs ask for and refuses one that is
neither in `lib/` nor on that list (`tools/apps/system-1.txt`). SDL2's extras (image, mixer, ttf,
net) may become optional parts, so bring them. A static program is
the safest: it survives every birdOS update. Use musl for those. Dynamic programs must
run on glibc 2.41, which the [system](../tools/system/README.md) has, so never build them against a newer one.

If birdOS ever breaks this promise the number after `birdapp` goes up, and apps for 1 keep
working or say that they need an update. They never fail silently.

## Starting

| Kind | For | What it gets |
| --- | --- | --- |
| `screen` | Small programs of ours, and players that drive the panel themselves | The bare screen (`/dev/fb0` or DRM) and the buttons. Nothing else is started, so it is the fastest |
| `window` | SDL and Wayland programs | [bird-kiosk](FRAME_LATENCY.md), and the same SDL settings as a port |

The menu hands over and is gone while the app runs, as with a game. The package is mounted
read-only, with no unpacking and no hash at start, and stays mounted until power-off.

| The program sees | |
| --- | --- |
| Current folder, `BIRD_APP` | The package, read-only |
| `argv[1]` | The row's `WORD`, when it has one, or the full path of a file it `opens` |
| `HOME`, `BIRD_HOME` | [Its private folder](#where-data-lives) |
| `BIRD_FILES` | Its extra files |
| `BIRD_MEDIA`, `BIRD_ROMS` | The person's folders |
| `BIRD_CHANGED` | The file to make after adding games or media (`library`) |
| `LD_LIBRARY_PATH` | `lib/` of the package, when there is one |
| Standard output | `Bird/log/app-<id>.log`, the last run only. No passwords, tokens or network names |

**Ending.** Exit with 0. B on the app's first page leaves it, and the menu comes back on the same row.
Everything the app started ends with it, also what it put in the background. The usual exit chord works
in every app: it sends SIGTERM, then ends it by force after 4 seconds, so write data as it changes.

**A crash** can't take the menu along. After any other exit status the screen says "CLOCK STOPPED"
until A or B, and the menu is back. An app ended by the chord, a shutdown or standby (129, 130, 137, 143) says nothing. No restart loop: an app starts only when a person asks.
A missing or damaged package, or one whose big downloads aren't complete, says so in the same way.

**No sandbox.** Apps run with the same rights as the rest of birdOS. That is why only apps
signed by us install, and why each one is reviewed.

## Where data lives

| What | Where | When the app is removed |
| --- | --- | --- |
| Settings, sign-ins, small databases | `HOME`: `/storage/.config/bird-apps/<id>/`, mode 0700, on ext4, so a rename replaces a file in one step | Kept. The store then offers "Delete its settings too", with No first |
| Big files that can be fetched again | `BIRD_FILES`: `Bird/app-files/<id>/` on the games drive | Deleted with the app |
| The person's own work and media | The `folder` lines, visible on a computer | Never touched, not even offered |

Keep `HOME` to a few MB: all apps and emulators share 256 MB there on a new card. Never write
into another app's folder. Sign-ins stay in `HOME`, never in a log or a problem report.

On the games drive (exFAT) a power cut while one file replaces another is not safe. Write a new
name, sync, then remove the old one.

### Extra files

For models and other things too big for a package. The store fetches them, so the app needs no
network code. Lines with the same `GROUP` are alternatives and the person picks one; the
size stands beside it. A group of one is simply fetched. The bytes must match the signed SHA-256. A broken
download goes on where it stopped. For adding without Wi-Fi, the same file can lie beside the package on the card.

### Wi-Fi

An app never talks to NetworkManager itself. It runs [`bird-phone`](TRANSFER.md#wi-fi-for-a-job), an idle
file of birdOS (host-tested, in build 17):

- `bird-phone online` joins the saved network, prints `ready ADDRESS open|locked` and keeps Wi-Fi on until its input closes or
  its parent dies. Exit 69: no Wi-Fi on this card. 75: couldn't connect. 78: no saved network yet.
- `bird-phone ask FORM` shows a QR code, and the answers typed on the phone come out of it.

Whatever an app leaves on, its end turns off.

### Hooks

Nothing of an app runs unless a person opened it. The exceptions are these, and each costs nothing without the app:

| Hook | State |
| --- | --- |
| `on start FLAG PROGRAM` | Once per start, in the background well after the menu is up, and only if the file `HOME/FLAG` exists. 10 seconds at most, no screen. For an alarm that must be set again |
| `on online FLAG PROGRAM` | Once per Wi-Fi connection that something else made, only if `HOME/FLAG` exists. 60 seconds at most, and Wi-Fi stays on until it ends |
| `on wifi FLAG PROGRAM` | As long as Wi-Fi is on, whoever turned it on, and only if `HOME/FLAG` exists. For a private network such as Tailscale. No time limit, one per app, at normal priority. It doesn't keep Wi-Fi on. It is started by the app that brought Wi-Fi up (its keeper) or, for Wi-Fi that is switched on, by the network script. SIGTERM ends it before the network goes down, and SIGKILL two seconds later |
| `on after-game FLAG PROGRAM` | After a game, five seconds after the next menu came up, and only if the file `HOME/FLAG` exists: the app makes it when it is set up and removes it when that is undone. Without it nothing of the package is opened. It gets the game's address as its argument. 60 seconds at most. SIGTERM ends it before the next launch, standby or shutdown, and SIGKILL a second later. A game whose turn didn't come, or was cut short by a launch, gets it after the next menu, also when the handheld was switched off in between |
| `on fetch - PROGRAM` | Beside the `online` programs on a new connection, in a group of its own that a game start kills without waiting. Idle priority, 75 seconds at most, its mounts go with it. Today only the [scraper](SCRAPER.md#by-itself) |
| `on ask - PROGRAM` | A question the app has for the person, on its own screen, between an app's screen and the menu. The supervisor runs it when the app left `/run/bird/art-ask`; today only the [scraper](SCRAPER.md#by-itself) does. 90 seconds at most |
| `on job - PROGRAM` | A long [job](BACKGROUND_JOBS.md) the app left for the background: it writes `/storage/.config/bird-jobs/app-ID` and leaves |
| `on waiting FILE PROGRAM` | While `HOME/FILE` exists and the app itself can't run: after the start, after the app was left, and while standby holds the app. No time limit, one per app. It should sleep on a kernel timer. SIGTERM ends it before the app opens or goes on. Games, the lid and standby neither freeze nor end it |
| Stay awake | Not lines but locks (`flock`) that end with the app. Shared on `/run/bird/stay-on`: standby works, but the handheld doesn't switch itself off after 15 minutes. On `/run/bird/stay-awake`: closing the lid only darkens the screen. It sleeps 30 s after the last one is let go. |
| `use play-log` | While an app with this line is installed, birdOS writes one short line for each session, and apps read those lines when they are opened. No app runs beside a game. The recorder and its file are part of birdOS, so the file stays when the app goes |
| `use battery-log` | While an app with this line is installed, birdOS writes one short line when the battery percent or charging changes, and at sleep and wake. The [battery app](../apps/battery/README.md) reads them when it is opened. Nothing wakes for it |
| `use vulkan` | Only for the app with the id `vulkan`, whose `lib/` holds the driver, the loader and SDL and nothing else. Ports find them before the system's, also after PortMaster's `get_controls`, and keep Vulkan's compiled shaders in `HOME/shaders` (32 MB at most). Read when a port opens and at no other time, whether bird-scope starts it or leaves it to run-content.sh. A start script that later sets `LD_LIBRARY_PATH` without the old value loses it. A package of the wrong size leaves the port as it was. One that is damaged inside can stop every port that uses SDL; removing the add-on repairs that |

For `fetch` and `ask` alone, a flag written `-` needs no file: the program looks for itself.

All but `on wifi` and `on ask` run at idle priority for CPU and card. They start with the same variables as the app and no output kept.
What a `start`, `online` or `after-game` program had mounted, its own package too, is gone when it ends.
They work through `bird-scope hook start|online|after-game ADDRESS|ask|fetch|waiting|wifi`, which returns when all of them have ended (at once for
`waiting` and `wifi`), and `bird-scope hook stop after-game|online|wifi`, which returns when nothing of them is left.

Need another hook? Ask before building it.

## In the menu

`Bird/apps/installed.tsv` says what is installed. Only the store, and the configurator for a new card, writes it.
The menu reads it once a start, behind the first picture, and again when it comes back from the store.

```text
bird-apps 1
app	clock	1	1.0	204800	CLOCK
row	clock/clock	tools	CLOCK
row	clock/timer	tools	TIMER
on	clock	start	alarm-set	bin/clock-arm
end	4
```

- `app`: id, number, version, bytes of the package, name in capitals. `row`: address, page, label.
  `on`, `use` and `opens`: id, then the rest of the app's own line. A base hook looks here, so without the app it finds nothing.
- `end` counts the lines between the first and itself. Without a right `end` the file is half written: the
  menu shows no app rows, and opening the store writes it again from the packages.
- If the card cannot read an installed app during that check, the store keeps its entry,
  the previous version and any partial download. It can clean up after a successful read.
- **An address** is the id, or the id, a slash and the row's word. Recent and Favorites keep `app:clock/timer`. If the
  app is removed, that line waits, as for a missing game. Apps under Settings are in neither, like settings.
- App rows stand after the page's own rows, in file order. On Listen, Read and Watch they come first, before the albums. A page birdOS doesn't have becomes the
  nearest one above it, or Tools. Never Quit or the home tiles. A page may have more than nine rows.
- At most 8 KB, 64 rows and 64 apps. Themes count too, one row each. Each package that fits is listed, and a line
  `left	N` counts those that did not; the menu then says so on or inside Settings > Appearance > Layout. When not all fit, `bird-store index` takes the chosen theme first, then apps that do something by
  themselves (an `on`, `use` or `opens` line), then what the list had already, then the rest, each by the alphabet.
- A on a row writes the address and a newline to `/run/bird/bird-launch-request` and leaves with action 23. The supervisor
  runs `bird-scope app REQUEST`. The store is a fixed row with the address `store`, so no app may have that id.

The menu's half: [Rows of installed apps](MENU.md#rows-of-installed-apps).

### Launch work (AB1–AB7)

**Host/guest and source analysis, 2027-01-01.** A normal installed app has
two program boundaries (supervisor → bird-scope → app). The scope reads
the installed list, package metadata, chosen row, start path and
requirements before acquiring the existing mount. Native kit screens use
the framebuffer directly; windowed apps need kiosk graphics. After
first interaction the app's process leaves on Back and the menu returns;
the normal package mount persists, not the process. Hooks have a
different lifetime. This is the source path, not a complete measured
filesystem/process trace on a handheld. The ordinary
`test-app-timing.py Timing.test_button` marked/unmarked Calculator
first and moved pictures still match and Back exits normally.

An existence query for the selected row now stops at the first match in
[the launch owner](../tools/system/bird-app-run.h); an unused address
format also disappeared. The shared manifest parser and all subsequent
start/requirements/mount checks are unchanged. The
[ordinary row gate](../kernel/rocknix/tests/test-app-launch-row.py)
calls that actual static helper in the decoded source owner, without
running a scope, mounting a package or invoking the store. Across 33
declared positive row selections in 31 non-theme manifest shapes (the
two packed suffix lines are ordinary placeholders), native and matched
ARM64 output agree:

| Work summed across selections | Before | After |
| --- | ---: | ---: |
| Lines visited by the row query | 485 | 332 |
| Copied bytes including terminators | 12236 | 7164 |
| Matching rows examined | 37 | 35 |
| Unused address formats per selection | 1 | 0 |

An original eight-row fixture also verifies first, middle and last
selection. All are work counts, not physical launch milliseconds.

**Proposed, needs-owner-review.** Across the same manifest shapes, a
separate source model of id/number/name/row/start/needs/get/folder/menu
queries plus ordinary completed alternative-group checks visits 2,899
lines and matches 201. Filtering before copying/splitting projects
68,466 to 5,143 logical copied+terminated bytes, but that shared parser
also serves the store. Do not change its verification or accepted
formats for a launch optimization. Consider a small typed view owned
by the launch path, from the already-read metadata; measure complete
process, file and config work before and after, including first picture
and first input. The normal mount is already retained; keeping an
entire process warm would add idle memory and possible background work
without demonstrated benefit. HARD-2's concurrent resource preparation
and precomputed shaders apply to graphics-dependent providers, not
every direct-framebuffer app. The active launch/press owners must
integrate and measure return-path changes after consolidation. No
changes to saved progress, trust, graphics/audio/control lifecycle, or
startup ownership follow from this row predicate.

**AB1/AB5, ordinary host/ARM64 work.** The light-player route predicate
runs at up to four places in the game owner. It previously inspected
all six names even for a standalone app, song or non-native route.
Reject those routes first and classify the exact supported core names
by initial, then full comparison. Keep the two live marker checks
and their order; do not cache a user setting or change provider/save
identity. The [isolated actual helper check](../kernel/rocknix/tests/test-small-player-policy.py)
uses every locked core name plus the native Flycast/N64 names, both
extras selections, and ordinary app/song/native alternatives.
All 148 comparisons match native and matched ARM64 reference
eligibility and marker-query count/order. The matched isolated
predicate dispatch reduction is 55–250 (19,595 total across fixture
cases), not a full-program elapsed-time result. Two simpler
short-circuit alternatives were rejected when one or more eligible
routes grew by 8 or 15 dispatches. The existing 15 integrated policy
fixtures still pass. A larger architectural alternative would pass
build-known provider eligibility with the selected typed route, but
that requires agreement with the owner of verified provider identities;
do not introduce a second route authority. No live launch or save was
exercised.


### What an installed app costs

For File sharing and Scraper, which a person can add on the page. Measured on a computer on 2026-12-25, not on a
handheld (M3 and A4 are owed):

| When | Without apps | With both |
| --- | --- | --- |
| Before the first picture of a start | Nothing | Nothing |
| The menu reads the list, behind the first picture, and before the picture when a game ends | One failed open, 4,000 instructions | 18,000 instructions. 202,000 with the list as the page writes it, padded to 8 KB |
| A game is started | One failed open | One read of the list: 12 us on the computer, 138 with the padded one |
| Once a start, well after the menu | One lookup | `bird-scope hook start` looks for hooks. These two have none |
| Memory while closed | 0 | 8 KB in the menu |
| Memory while open | | File sharing 2.6 MB. Scraper up to 52 MB with 5,700 pictures ([test](SCRAPER.md)) |
| Card | 0 | File sharing 0.13 MB, Scraper 7 MB, and the box art it fetches |

The first change in the store, or an update that carries looks, writes the list anew without the padding.

Do apps that nobody set up slow the way back to the menu? Measured on A on 2026-12-25, plain build 20, with and without
Backup, Cloud, RomM and Syncthing: 12 blocks in the order A B B A, a restart before each, 48 returns from a Game Boy game with
`tools/apps/after-game-trial.py` (raw files: `after-game/A` in commit 2c939c74b).

| Game to menu | With, median (mean) | Without, median (mean) | Difference of the means, 95% range |
| --- | --- | --- | --- |
| First return after a restart, 6 each | 104.5 (103.1) ms | 98.8 (99.8) ms | 3.3 ms longer, -1.4 to 8.0: open. None of the apps was mounted yet |
| Later returns, 18 each, by block | 96.9 (95.3) ms | 95.7 (97.3) ms | 2.0 ms shorter, -4.3 to 0.3: not slower |

So the 5 ms or so seen earlier on B did not show on A. What build 20 did leave behind from the first return on: 4 mounts, 4 loop
devices and about 10 MB less free memory (7 MB less available), and no process. The build after it opens no app that is not
set up, so this should be gone. That is tested on a computer and in the emulated handheld, and on no handheld yet.

## On the card

```text
Bird/apps/installed.tsv
Bird/apps/clock-1.birdapp
Bird/apps/.get-clock-2.birdapp     being downloaded or copied
```

One app is one file. Adding, updating and removing never touch thousands of small files, and one
name decides whether it is there.

| Step of an update | If the power goes |
| --- | --- |
| Free space is shown and checked, then the file arrives under its hidden name | The old version works. The download goes on later |
| Signature, hash and format are checked, the file is synced | The same |
| It gets its real name beside the old version, and the card is synced | The old version works, since the list still names it |
| The list is written again | A torn list is made again from the packages. The newest whole one wins |
| The old package is removed | Both are there until the store is opened again |

**Removing** goes the other way: its programs end, its extra files and (if asked) settings go, then the package, then the list. After a cut
the app is still there, and removing it again finishes. Nothing stays behind without a row that can delete it.

**When birdOS itself updates**, apps stay. They are outside the build's folder, so installing, going
back and repairing never touch them. Only a menu look is replaced by the one
[made for the new build](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along). Looks that aren't on the card are never added.

## The file

A `.birdapp` is a squashfs image with four things behind it, so it mounts as it is:

| Part | Bytes |
| --- | --- |
| squashfs, LZ4 HC (or zstd), padded to 4096 | as given |
| `app.tsv` with two more lines, `size` and `sha256` of the squashfs | up to 16 KiB |
| Signature of those lines: RSA, SHA-256, PKCS#1 v1.5, as for a build | 256 to 512 |
| `birdapp1`, then little-endian: text length (4), signature length (4), squashfs size (8), zeros (8) | 32 |

The signature is checked when the app is added, never at start. A start checks the size and the
id, like [SYSTEM and the parts](CHOICES.md#the-launch-path).

## Who may sign

The owner decided on one build with one signature that covers all its parts. That stays as it is: no app is in a build's
list, and no app can replace a file of birdOS. Apps need a signature of their own, because they change on other days
than birdOS.

**Decided (2026-12-23):** a separate **apps key**, with a spare, whose public halves are carried in the signed
build. A stolen apps key could sign a bad app but never a birdOS, and the next build drops it.

**Made on 2026-12-25 (the owner's OK):** the real key and its spare, RSA 3072. [apps.pub](../tools/apps/apps.pub) holds both
public halves, release first. A build for other people gets that file in its keys folder. The private halves are kept off the
repository, and nothing is signed with them until the owner says so.

**Decided (2026-12-24):** builds for our own units, from build 20 on, trust one **test apps key**. It lies beside the test
signing key (`apps.pem`, `apps.pub`), its private half outside the repository. `release.sh` refuses it in a build for other people.

## The store

The catalog is one static file, `apps.tsv`, next to our releases. There is no server, account or counter.
It only helps to find things: each package proves itself with its own signature, and an older number
than the installed one is refused. The worst a changed catalog can do is hide an app.

Rules for the screen: free space and size before A, what is kept before removing, progress on every wait, B
leaves every wait, nothing runs after it closes. It opens at once with what is installed, also without Wi-Fi.

Downloads, updates and new lists come behind the first picture. Without Wi-Fi the installed apps and the last
list are there. After adding, A opens the app at once. If a download stops,
the store says when part of the file is on the card. Try again to continue
the download. The store checks the whole file before installing it.

The store leaves 16 MiB (about 17 MB) free for saves when it adds or updates
an app. If space is short, the app page shows how much to free up, rounded
up to the next MB. You can still open an installed app on a full card.

**Without Wi-Fi:** copy a `.birdapp` to the top of the games drive, as with an update, and open the store. It
stands first in the list as "ADD FROM CARD", and the copy is removed once the app is in. Big downloads can lie beside it.

**On a new card:** the configurator puts the chosen apps and their list into the image
([how](CHOICES.md#in-the-browser), switched off).

## On a handheld
Nothing here ran on a unit yet. In this order, with a test key and test packages:

| | Check | Rejects it |
| --- | --- | --- |
| A1 | Start-up time to the menu with no app and with ten, against the same build without this | Any difference |
| A2 | A on an app's row to its first picture, ten times, and back to the menu | Slower than a game of the same size, or the menu loses its row |
| A3 | The store: first picture, letters, buttons, the free space it names | A press without an answer |
| A4 | Add a small and a 100 MB app: from the drive, then over Wi-Fi. Time and what the check of the file costs | Wi-Fi stays on after closing |
| A5 | Walk out of Wi-Fi range during a download, come back. Close the lid during another | It starts over, or never ends |
| A6 | Hold the power button during an update. Switch on, open the store | No app, two versions, or a file system repair with loss |
| A7 | Idle power at the menu with `on waiting` and without | A measurable difference |

## What may still change

| Firm, build on it | May move, ask first |
| --- | --- |
| The folder, `app.tsv` up to `folder`, both start kinds | `get`, `on start`, `library` (the names stay, details may not) |
| `HOME`, `BIRD_FILES`, `BIRD_APP`, the word as `argv[1]` | How rows look on pages that are lists today (Listen, Watch) |
| Exit status, B, the crash screen | The library list of format 1, until it is checked against a real SYSTEM |
| Data stays when an app goes | |
