# Interchangeable frontends

A frontend is the menu you see and use. This page says how birdOS lets one be swapped for another, and what a theme
has to do.

The owner asked on 2026-12-23 how frontends could be made
interchangeable, the early menu included, and whether that needs `switch_root`.

**Decided by the owner on 2026-12-23:** the menu stays in the early start, and themes are downloaded or added from the
configurator. There is no separate build for a theme.

**State: in the source, on no unit.** Themes can be added, [chosen](#choosing-one-and-keeping-it), updated and removed. The
[check for any menu](#adding-one) and a test menu exist, and one real second menu, [xmbird](../apps/xmbird/README.md). No build holds the
[app store](APPS.md) yet. The start times on A are [still to be measured](#on-a-handheld).
Labels: **device**, **guest** (emulated, order and function only), **host** and **estimate**.

## Answer

**It works from the early start.** The early menu is already a separate program that keeps
running across `switch_root`. Any frontend that is one static program drawing on the framebuffer
can take its place, and the start does not get slower for that. A frontend that
needs the GPU or a toolkit (EmulationStation, Pegasus) can only follow once SYSTEM and storage are
there. For those a small early menu comes first and hands over.

**Recommendation:** one frontend contract with two kinds.

1. **Native frontends start early.** Ours is in the build. Any other is an added package, a theme, and choosing it
   makes a start archive with its menu in place of ours. The start itself never looks for a choice.
2. **Big frontends start later**, from our menu. Ours stays the first screen, the rescue
   and the fallback.

Kind 1 is built. Kind 2 only if someone wants such a frontend, because it can never match our start or return.

## What a frontend must do

The interface exists. It is spread over the launcher, `bird-early.sh` and `supervisor.sh`.

| Moment | Contract today | Early kind | Later kind |
| --- | --- | --- | --- |
| Start | No arguments ([after a switch between games](GAME_SWITCH.md) ours alone gets the last one's path). `/dev/fb0` (720x480 XRGB8888) and the pad's event node exist | Static, no libraries, GPU, sound, network or card | Runs from SYSTEM or a part |
| Usable | Create `/run/bird/bird-first-frame-ready` after input is open and the first frame is complete. A menu that isn't ours writes its name into it, one line of `a-z`, `0-9` and `-` | yes | yes, within 20 s |
| Card ready | Wait on the pipe `bird-storage-ready`, open the folders under `/storage`, write `bird-storage-anchor-ready` within 0.5 s. **From that answer on `/storage` moves, soon after the root does, and every path stops working for this process.** Only folders it holds open stay good, `/run/bird` too | yes | already mounted |
| Library | Read `library.catalog` ([format](LIBRARY_INDEX.md)) | yes | yes, or an export of it. No scan of its own |
| Menu structure | One tree that almost all frontends inherit (2026-12-23): [`menu.tsv`](../launcher/menu.tsv) and the C tables generated from it. Our menu uses it, the slot menu does not yet. What another frontend must keep: [MENU](MENU.md#for-another-frontend) | the generated C tables | the same tables, or the `.tsv` when it isn't C |
| Open something | Write `bird-launch-request`, then exit with 10. Tools and power are 11 to 21. The early kind also writes `bird-launch-action` | yes | through a small helper |
| Pages with a program behind them | Optional. Ours draws [Wi-Fi, Bluetooth, Profiles and Multiplayer](MENU.md#pages-with-a-program-behind-them) as rows. Leave with the row's action instead and each is a screen of its own | yes | yes |
| Come back | Started again, restores its own page from a file of its own in `/run/bird` | yes | the same, or stays in RAM |
| Always | Give up screen and pad on exit, no periodic wakeups, dim when idle, show the battery | yes | yes |

## The three ways compared

| | A. Another frontend in the early archive | B. Ours holds the screen, another replaces it later | C. A small early menu that looks like the big frontend, then hands over |
| --- | --- | --- | --- |
| Usable menu | As today, plus or minus its size ([table](#size-is-the-start-time)) | Ours, unchanged | Ours, unchanged or a little sooner |
| The other one is usable | The same moment | Native: after storage, 550 ms of kernel time (device, C, build 13). GPU: later, its own start on top | The same as B |
| What a person sees | One menu | The screen changes once, under their hands | Little, if the first screen matches |
| Memory at the menu | About 1.5 MB (guest, ours) | The big one's. Ours is gone after the hand-over | The same as B |
| Work | Small | Medium: the hand-over | Large: two frontends that must look and act alike, for each theme and list |
| Fails to | Our menu, about 0.5 s after storage | Our menu, which is still there | Our menu |
| Fits | Ours, the shelf theme, every native theme | GPU frontends | One big frontend that we would make ourselves |

**A wins wherever it is possible.** C is B with a costly disguise. It only makes sense
if one big frontend becomes the main one.

### Size is the start time

Every 100 KB in the early archive costs about 4.2 ms ([measured rate](BOOT_STAGES.md#the-initramfs), C's card).
Program and pictures of each frontend, gzip -9, built from `3e409c9b` (host). Times are estimates against ours.

| Frontend | Program | Pictures | Together | Start |
| --- | ---: | ---: | ---: | ---: |
| Our menu | 190 KB | 388 KB | 577 KB | 690 ms on A today (device) |
| Shelf, `cart-bird` | 197 KB | 72 KB | 268 KB | 13 ms sooner |
| Shelf, `cart-3d` in the `gb` shape | 197 KB | 400 KB | 597 KB | 1 ms later |
| Shelf, `cart-original` in the `gb` shape | 197 KB | 828 KB | 1,025 KB | 19 ms later |
| Shelf, `cart-3d` | 197 KB | 1,353 KB | 1,549 KB | 41 ms later |

* The shelf build of 2026-12-14 was 1 ms slower than ours on A (device, 205 against 204, 5 starts, kernel time). It
  still carried our wallpaper, which it does not need. The 13 ms come from leaving that out.
* A theme with big pictures should put only its first screen in the archive and [read the rest from the card](#without-an-early-archive).
* 153 KB of each program is read-only data, nearly all of it the compiled game list. As one shared file in the
  archive, in the format the card already uses, every frontend gets smaller and none is built around a list.

### Which frontends can run early

| Frontend | Early? | Why |
| --- | --- | --- |
| Our menu | Yes | It does |
| Shelf theme | Yes | `slot-launcher.c` keeps the same contract, and has started this way on A |
| Another small native menu from other firmware | In principle | It draws on `/dev/fb0` too, but expects its own system around it. That is a port, not a swap |
| SDL programs | No | Libraries, a video backend and usually the GPU, none of which are in the archive |
| EmulationStation (ROCKNIX's) | No | [Its recipe](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/ui/emulationstation/package.mk) needs SDL2, OpenGL ES, FreeType, FreeImage, curl, VLC and ALSA. Its settings folder alone is [13.2 MB](STORAGE.md) |
| Pegasus | No | Qt and OpenGL |

A GPU frontend would also be slower where it counts most. The supervisor starts the menu again after every
game: 111 ms today (device, C). EmulationStation would either start from nothing each time, or stay in RAM during
games and rebuild its pictures. **Its start time and memory on this handheld are not measured.**

## Without an early archive

The owner asked on 2026-12-23 whether to drop the archive, wait for the card and show a richer menu. Nothing here
is built. **Estimate** from C's build 13 log ([marks](../kernel/boot-logs/README.md#linux-from-its-own-time-0)), with everything counted in favour of that way.
The start on A is 690 ms on the counter, 140 of them in Linux, so Linux starts near 550.

| | With the archive | Menu from the card |
| --- | ---: | ---: |
| Loader reads the archive | 34 ms | 0, so Linux starts near 516 |
| Partitions known, kernel time | not needed | 157 ms (measured, C) |
| Mount BIRD, read the program, start it | not needed | about 3 + 6 + 2.5 ms |
| Usable menu, kernel time | 140 ms (measured) | about 169 ms |
| **Usable menu, counter** | **690 ms** (measured, A) | **about 685 ms**, about 700 with today's wallpaper |
| The same with the [small archive](BOOT_STAGES.md#next-boot-work), 15 to 28 ms less | 662 to 675 ms | 685 ms |

* **It is about level, not slower.** The 431 ms at which storage is ready on A is the wrong comparison: that includes the checks and all mounts, and a menu needs neither.
* **If Linux found the card sooner,** the card's way would gain up to about 20 ms more. Its controller is ready at 97 ms and the card at 155. Nobody has looked into those 58 ms. Below 135 it stops helping, because the buttons come then.
* **Pictures cost 42 ms per MB either way.** The archive has a second limit: unpacking takes about 36 ms per MB beside the drivers, so more than about 1.3 MB extra would also hold up `/init`.
* **Storage can be sooner with either.** Without any check and with native mounts it could be ready near 200 to 215 ms. A native `/init` in the archive can do that too.

**Best of both, and the recommendation:** the menu starts from the archive, and **reads its big pictures from BIRD itself as soon as the card is there**,
from about 160 ms. 1 MB is then complete near 205 ms and the usable menu has not moved. The panel lights
near 370 ms today (estimate, never filmed), so about 5 MB fit in before anyone can see the screen. Once the
panel wakes early that cover is gone, and the menu fills in its pictures in view. This needs BIRD mounted read-only before
the FAT gate, and unmounted again when the gate wants a repair.

| Only with the archive | Better without it |
| --- | --- |
| A menu and a message when the card can't be read | A frontend is a file on the card, so choosing one needs no archive written |
| L2+R2 rescue when BIRD is damaged | One boot file less |
| BIRD can be repaired before anything runs from it | |

## What the emulator showed

Our real launchers, changed only to accept the emulator's screen size, on Ubuntu's 6.8 kernel with an
emulated 720x480 screen and pad. The start signals came from a test program, not from
`bird-early.sh` or `supervisor.sh`.

| Question | Result |
| --- | --- |
| Can the choice be a separate piece of the archive? | **Yes.** Our archive is already two archives in one file. A second one appended with only `/opt/bird/bird-launcher` replaced the first one's program, byte for byte |
| Does the screen survive a hand-over? | **Yes.** Right after the old program had ended its picture was still there, every pixel, 10 of 10. The next one draws over it. The screen was not watched between the two |
| Is it invisible when both look alike? | **Yes.** From our early menu to our later one, same row selected, all 345,600 pixels equal, 4 of 4 |
| Is a press lost? | **Yes, if nobody plans for it.** Of 5 presses in the first 16 ms after the old one was told to stop, 4 were lost. Starting the new one first and stopping the old one after its first frame still lost 1 of 5: the new one had read the selected row before the old one moved it |

So the hand-over needs one rule: **exactly one program owns the buttons.** The new one gets fully ready
without listening, the old one waits for 0.5 s without a press, saves its place and leaves, and only then does
the new one read that place and draw. On a handheld, our supervisor needs about 13 ms from a game's end to the first menu
frame (device, C). That gap is what a native hand-over would cost.

**For a big frontend the hand-over should not be automatic by default.** If a person has already pressed something,
keep our menu and offer the other as a row. Hand over by itself only if they chose that and nothing was pressed.

## Choosing one, and keeping it

A theme is an [app package](APPS.md) with the line `menu 1`. The store, a file on the card or the configurator add it like
any app. Its one row is on Settings > Appearance > Layout, a page that shows only when a theme is installed. Opening the row asks
"USE PLAIN?", or for the one in use "GO BACK TO THE BUILT-IN MENU?". After A the chosen menu is up at once, on the
same page and row, [without a restart](#switching-without-a-restart).

| On BIRD | What it is |
| --- | --- |
| `bird-releases/RELEASE/` | The build. Never written for a theme |
| `bird-menu/RELEASE/ID-NUMBER.cpio.gz` | The build's own start archive with the theme's menu in it. Only the chosen theme has one |
| `extlinux/extlinux.conf` | The signed start file. With a theme the `INITRD` line names the file above, and nothing else differs |

[`themes.py`](../kernel/rocknix/provision/themes.py) in the build's `update/` folder does this, in the order that a power cut can't
hurt: check the build's archive against its signed description, make the new one, write it, read it back, then exchange
the start file. **With our menu every byte that starts is the same as without this feature.**

### Switching without a restart

The person waits only for what decides whether the menu is accepted. Writing the start comes after.

| Step | Where | What |
| --- | --- | --- |
| 1. Refusals | `themes.py ID`, in the foreground | Battery, the build's signed start, the package's signed list and menu tree, a converted theme's trial. It leaves `menu pick back` in `/run/bird/theme-switch` and exits 11 |
| 2. The new menu | `supervisor.sh` | It starts that package's `bin/menu`, or ours, as it does after any app. Menus keep their place in the same format, so it opens where the old one was |
| 3. The next start | `themes.py write pick`, beside the menu | Only once the new menu has drawn: the card is looked at, then the start archive and selector are written in the same order as before. A game starts at once, with the writing going on beside it; anything else chosen next waits for it. If the card check finds something after a game has started, nothing is written and it is checked again behind the menu (or before switching off) |

* **A new menu that stops** (crashes, or never draws) gives way to the one before, with a message, and the start is
  given the old choice again. This holds until the next start.
* **A start that can't be written** (too big, no room, the card needs checking) brings the menu before it back, with
  the reason, the next time something is chosen. At power off nothing is shown, and the next start has the old menu.
* **A power cut** before the write has finished starts the menu before it.
* **A [menu background](START_PICTURE.md)** goes the same way. The kept picture is mounted over the menu's
  background file, and only that mount is ever taken off: the build's own picture can be a mount under it. A picture
  behind our menu is taken off when ours is chosen from a theme, as the start no longer has it. A menu that stops
  is not put down to its picture.
* **A theme made in the maker** reads its program from a tried start file alone. Its start is not in the running
  system yet, so `themes.py` leaves the tried bytes in `/run/bird/theme-start-wren.bird` for the menu that starts now
  ([THEME_EDITOR](THEME_EDITOR.md)).
* **Sounds** follow the menu that is up, and come back with the menu before if the new one never draws.
* **Not proven by the switch:** the menu's program for the early start. It runs first at the next start, with the
  rules below for one that crashes or hangs there.

* **A look chosen with the card** ([CHOICES](CHOICES.md)) is put in place by `themes.py start` at the first power off
  or restart: the same steps as from the row, with nothing asked and nothing shown, once. A choice made on the
  handheld before that wins, and a waiting update or a low battery leaves it for the next power off. How long that
  one power off takes is not measured. Holding Power in a game and the switch-off after a closed lid skip the
  step, so the page names Quit > Shutdown or Restart.
* **A theme can't weaken the start.** From the package come only `/opt/bird/bird-launcher` and plain files in
  `/opt/bird/theme`. `/init`, the card checks, the rescue buttons, the keys and all tools are the build's, copied
  from its signed archive.
* **The apps key is not enough.** What starts early is listed in `early.tsv` with its SHA-256, and that list needs the signature
  of a key of the build. So the first program of a start is still in the hands of the build's key only. The program itself runs as root,
  like ours: a theme needs the same review as birdOS.
* **An update** installs as always, with its own menu selected. Then the new build's `themes.py` makes the archive for the same theme.
  If the theme asks for a contract the build doesn't have, or anything fails, the new build starts with our menu and says why.
  The theme stays installed. The number after `menu` goes up whenever [the contract](#what-a-frontend-must-do) changes for a menu.
  A theme is a whole launcher, so it also has to be made from the build's [menu tree](../launcher/menu.tsv)
  (`MENU_TREE` in `themes.py`, kept by `generate-launcher-menu.py`). So with an update
  [come the card's own looks](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along) made for its tree, over Wi-Fi or copied beside the file. One that
  didn't come goes on if the tree is the same. Otherwise it gives our menu, and Updates says how to get its new version.
* **Going back to the older build and repairing** always end in our menu. So does **L2+R2** at the start, which asks "START WITH THE BUILT-IN MENU?"
  first. That is the way out of a theme that hangs.
* **A theme the person converted** is data without a signature. The start takes it only under
  [four rules](ES_THEMES.md#a-persons-own-theme-in-the-start). Its archive is `own-theme-NUMBER`, a number made from the file and the package.
* **A look's own digits** (layout, color) can be in the first picture. The look keeps up to 8 digits and a newline in
  `Bird/state/theme-choice-ID`; `themes.py` puts them into the start as `/opt/bird/theme/choice` when the theme is chosen and when an update
  makes the start anew. When the card's digits differ later, the theme's row first asks "START WITH YOUR CHOICES IN PLAIN?", writes them
  and needs no restart. A look may offer the same from its own settings: write its id as an app's address and leave with 23 (`look_press`
  returns `ACTION_OPEN_APP`).
  Nothing writes them to BIRD unasked. The program has to check them, as it checks the card's.
* **A theme that was updated or removed** in the store, or deleted on a computer: the next time a menu starts, the supervisor sees that its program is
  gone and `themes.py renew` puts the start right.
* **Room and size:** at most 8 MB unpacked and 2 MB packed more than our archive. BIRD must keep room for a whole second build.

### What it costs

| | Start |
| --- | --- |
| No theme on the card | Nothing: the same files are read, the same programs run |
| Installed, not chosen | Three short lines more in the list of apps, read when the menu is already up |
| Chosen | By its [size](#size-is-the-start-time), 4.2 ms per 100 KB packed. A theme smaller than our menu starts sooner |

All three are estimates until [A has run them](#on-a-handheld).

## When one crashes or is missing

| Case | Today (source) | Needed |
| --- | --- | --- |
| Early one missing or crashes before storage | The start waits its 0.5 s for it, then the supervisor starts the final launcher | Same, and that is always **our** menu |
| It hangs without a frame | Stopped after 20 s, then the same | Shorter for a frontend that isn't ours |
| One chosen just now crashes or never draws | The one before comes back, on the screen and in the start (guest, in no build) | Nothing |
| Later one crashes | Ours starts again; the third crash in a row says so and switches off. **Another menu gets one crash**: a message, then ours until the next start (guest) | Nothing |
| The menu that draws a [converted theme](ES_THEMES.md#a-persons-own-theme-in-the-start) crashes, early or late, or never draws | The start gets our menu for good, a message says so (guest, in no build) | Nothing |
| Broken so badly that the start stops, or it hangs after its first frame | L2+R2, read by the early archive itself, goes back to our menu | Nothing |
| Its part of the start archive is damaged on the card | The tools before it still start, the menu is missing, so ours comes after storage. Its row leads back to a whole start (guest) | Nothing |

## Adding one

1. **Write it** as one static program, compiled twice: for the early start and for later. Include
   [`menu.generated.h`](../launcher/menu.tsv) and [`bird-menu-tree.h`](../launcher/bird-menu-tree.h). The header knows which rows a page has
   on this card: left out parts, installed apps, home tiles. It draws nothing and needs seven small functions from the program.
   [`plain.c`](../tools/frontend/plain.c) is the smallest one that keeps the contract, 200 lines, for tests only.
2. **Make a package** of it, as for [an app](APPS.md#an-app-in-one-minute):

   ```text
   app.tsv                 id NAME, start screen bin/menu, row manage.appearance.themes LABEL, menu 1
   bin/menu                the program for later
   early/menu              the program for the early start. It writes NAME into the first-frame marker
   early/first.xrgb        its files. The early program finds them in /opt/bird/theme
   ```

   A file `look` beside them gives our own screens, the in-game menu among them, the theme's colors
   ([its lines](GAME_MENU.md#a-frontends-own-look)). `tools/apps/app.py pack FOLDER APPS_KEY OUT BUILD_KEY` checks and signs it. The supervisor starts `bin/menu` when the early program
   wrote `NAME` and left with an action, otherwise ours. It mounts the package beside the first thing that was opened, so nothing waits for it.
3. **Leave the card alone between storage ready and `application-contract-ready`.** The shelf read its pictures there, and
   games and apps were ready 65 to 300 ms later (device, A). `check.py` does not test this.
4. **Run the check.** It starts both programs in an emulated handheld with a late pad, a late card and a moving root, and plays key presses:

```sh
tools/frontend/check.py KERNEL MODULES EARLY LATER OUT aaaa=10 uaa=22 mua=22
```

A look with files of its own takes `--theme FILE` (into `/opt/bird/theme`) and `--card FILE:PLACE` (under `bird-data/Bird`).
It fails if the menu says ready before the buttons work, holds the card too late, wakes up while nothing happens, asks for
the wrong thing, loses its place after a game or does not end when told to. Times in it mean nothing for a handheld.

| Checked 2026-12-23 (guest, one run) | Result |
| --- | --- |
| Our menu: a game, Sleep, an installed app, Shut down | passes |
| `plain.c`: the same without the game | passes. Its first version used paths after the root had moved, and the check caught it |
| Shelf theme (`slot-launcher.c`): a game | Fails one thing: 26 wake-ups in 4 s while it waits for the card, none after. Its menu is still the old one, not the tree |

Our own menu now uses the header too. Its programs grew by 64 and 102 bytes compressed, before the rows for pictures came in (host).

## Adding a look

A **look** is our own launcher with another way of drawing itself and of moving. It has the whole tree, the lists,
search, favorites, pictures and starting things, because it is the same program. [xmbird](../apps/xmbird/README.md) is
the first one and the worked example. Without `-DBIRD_LOOK` the programs are byte for byte what they are without
any look.

**Your files, and no one else's:**

| File | What |
| --- | --- |
| `launcher/NAME/look.h` | Macros only: `LOOK_NAME "NAME"`, `LOOK_CODE "NAME/NAME.h"`, and where wanted `LOOK_OWNS_LEFT_RIGHT 1`, `LOOK_OWNS_UP_DOWN 1`, `LOOK_PICTURES 1`, `LOOK_MOVES 1` (a grid: `look_move` says where the D-pad goes), `LOOK_STICK 1` (`look_stick` reads the left stick), `LOOK_HOME_CAP 9U` (Home draws that many tiles at once; the launcher turns the page. Read Home with `home_page_rows`), `LOOK_FILM_COST(wave)` |
| `launcher/NAME/NAME.h` | The look. It is included near the end of `bird-launcher.c`, so it sees the launcher's state and functions |
| `tools/NAME/` | `tour.txt` for the film, your generators (fonts, icons), and nothing shared |
| `apps/NAME/` | `app.tsv`, `build.sh` and `README.md`, as [xmbird's](../apps/xmbird/build.sh) |
| `kernel/rocknix/tests/test-NAME.sh` | As [xmbird's](../kernel/rocknix/tests/test-xmbird.sh) |

A look should not need a line in a shared file. If it does, keep it inside `#ifdef BIRD_LOOK` or `LOOK(...)` with a
name every look can use, run [`check-default.sh`](../tools/look/check-default.sh), and push it as a small commit of its own.

**The six functions** ([declared here](../launcher/bird-look.h)), all `static`:

| Function | Called | Returns |
| --- | --- | --- |
| `look_frame()` | After anything changed: draw the whole screen (compose it in a buffer of your own) | 1, or 0 on a screen that is not the handheld's (`!look_screen()`) |
| `look_startup()` | Once, before the buttons work | The same. It may draw nothing when `input_fd >= 0`, as the whole frame follows at once |
| `look_press(code, &redraw)` | A button, before the menu's own handling. Not in search or on the Start page | 0 not yours, 1 done (`redraw`: the menu's place changed), 2 do what B does, `ACTION_OPEN_APP` open the app whose request you wrote |
| `look_input()` | Any key down or up | |
| `look_poll_timeout(ms)` | Before the loop sleeps | How long it may sleep, at most `ms` |
| `look_service()` | Each turn of the loop | Draws the frame that is due |

A tick while something moves is a shorter time from `look_poll_timeout` and a frame in `look_service`. At rest,
return `ms` unchanged: no periodic wake-ups. A reason to wake in the one must be a reason to work in the other. Under a
game's page or the panel (`saver`) most looks do neither.

**What a look remembers on the card** is read once and saved with [`kit/kept.h`](../launcher/kit/kept.h). It never
writes over a file that is there but could not be read, and sets a damaged one aside as `NAME.damaged`. Check what a file
holds when you read it, not while you draw, and don't ask for one that was refused again with every picture.
[`tools/damaged/looks/host.py NAME`](../tools/damaged/looks/host.py) runs a look's tour with its files damaged and on a
card that fails.

**Small messages** ("Opening Lizard", "Update available") come by themselves, in the quick panel's colors and letters.
A look with a panel of its own names `LOOK_TOAST_COLOURS` and its letters. Rows that go down to y 395 call
`look_chosen(y0, y1)` where the chosen one is drawn, so that a message never covers it ([MENU](MENU.md#the-toast)).

**Shared helpers:** `look_screen()`, and for anything that moves by itself `look_may_animate()`,
`look_hold_timeout(now, ms)` and `look_hold_over(now)` ([bird-look-run.h](../launcher/bird-look-run.h)).
`look_may_animate()` is true once the card is open. Built with `-DLOOK_ANIMATE_AFTER_APPS` it waits until
applications are ready, so that both can be measured on a handheld (2026-12-24: build both, decide
afterward). With `LOOK_PICTURES` the launcher reads the selected game's picture (`picture_item`, `picture_width`,
`picture_blocks`, drawn with `art_draw`). `look_read_picture(item, small, blocks, &w, &h)` reads any game's. With
`LOOK_PICTURES 2` the launcher reads none itself, for a look that asks for each one it shows.

**A game's details** (year, maker, genre, players, from the [scraper](SCRAPER.md#details)) have a place in a look's own
style. Every look shows them except duckling, which is for children who don't read. `look_facts(&facts)` gives the
chosen game's as short texts and returns 0 when there is nothing to show; `look_lines(&told, cased)` makes two lines of
them, "maker, year" and "genre, players". Pass `in_small` for a font with small letters and 0 for one with capitals
only, where small letters draw as other glyphs. With `LOOK_PICTURES 1` the details are already read with the picture,
so they cost no further read. A `LOOK_PICTURES 2` look calls `look_read_about()` from `look_service` while
`look_about_due()`, at rest and never on a press, and its `look_poll_timeout` must let that call run, or the loop
spins. A look that keeps what it has drawn has to draw again when the details arrive. The place has to work for a game
without a picture, without details, and without both. The details also have a page of their own on Select
([MENU](MENU.md#a-games-page)); a look sets its colors with `LOOK_PAGE` and, if it uses Select itself, another button
with `LOOK_PAGE_BUTTON`.
The clock with time zones, the smooth letters and the icons are in xmbird's files for now: copy what you need.

**Keep:** read nothing from the card between storage ready and applications ready (step 3 under
[Adding one](#adding-one)), no libraries, no thread, no timer at rest, the default programs unchanged.

[Nightjar](../apps/nightjar/README.md#build-and-check) shows how a look can supply large artwork
outside the early program. Its card overlay and mounted package carry the same model file. A
card maker must place the overlay on BIRD-DATA for use before the package mounts. The look
remains usable without the file. Even after the animation hold expires, wait for the
applications marker before reading artwork.

```sh
sh tools/look/build.sh NAME /tmp/out                 # both programs; add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py NAME /tmp/out          # film it on a computer with tools/NAME/tour.txt
sh tools/look/check-default.sh origin/main           # the default programs are unchanged
# tools/NAME/trial-variants: lines "LABEL FLAG..." for more builds in the joint start-time trial
sh tools/look/build.sh NAME /tmp/g -DLOOK_GUEST      # then tools/frontend/check.py, as under Adding one
```

### Pictures made at build time

A look with packed pictures can write the matching offsets and file tag to a header in the same run.
The film and web preview pass `BIRD_LOOK_HEADER` to `tools/NAME/card.py`. When the script writes that
file, the compiler includes it before the look. The package build must likewise compile both menu
programs with the header that goes with its card file. [Pigeonholes](../apps/pigeonholes/README.md)
keeps Home in the program and can show names even when the card file is missing or stale.

For a separate demo picture store, [`library.dress`](../tools/look/library.py) accepts an optional
encoder and a one-byte format identifier. Ordinary box art keeps its existing encoding. This changes
neither the Scraper's downloads nor the pictures installed with a look.

### A look's sounds

A look can bring its own menu sounds as **data only**. The two programs that play ours play them
([MENU](MENU.md#sounds-screensaver-and-clips)), only while the person has menu sounds on and only while that look's
menu is the one on the screen. Put any of these in the package folder:

| File in `sounds/` | Plays | The look sends it |
| --- | --- | --- |
| `move.wav`, `open.wav`, `back.wav`, `value.wav` | a move, A, B, a setting changed | nothing to do: the launcher's own presses. A look that handles a press itself calls `chime(CHIME_MOVE)` and so on |
| `error.wav` | what the look calls an error | `chime('e')` |
| `extra1.wav` to `extra4.wav` | the look's own | `chime('1')` to `chime('4')` |

* **Format:** WAV, 48 kHz, 16-bit, mono PCM. `move` at most 150 ms, the others 400 ms, all together 128 KB of samples.
  `app.py pack` refuses anything else. A sound louder than 8,192 (of 32,767) is turned down to it.
* **A missing one is ours:** `value` falls back to our move, `error` to our back, an extra to our move.
* **How it gets there:** choosing the look writes `Bird/state/menu-sounds`
  ([`themes.py`](../kernel/rocknix/provision/themes.py), layout in
  [`bird-look-sounds.h`](../tools/system/bird-look-sounds.h)); going back to our menu removes it. The players use it only
  when the menu's first-frame marker has the look's name, so our menu after a crash or L2+R2 sounds like ours.
* **Cost:** none with sounds off, nothing in the start archive. With sounds on and a look chosen, `bird-click` reads up
  to 128 KB more while the codec opens (not measured).

### A look's tune

A look can also bring the background music of its menu, as **notes, not a recording**: `sounds/music.tune`, 524 bytes
([`bird-look-tune.h`](../tools/system/bird-look-tune.h)): the speed, up to 128 half-beat steps for three parts and a
row of soft taps, and which of our instruments plays each part. `bird-chime` computes it as it computes ours, so a
look with a tune needs no player, no decoding and no more memory than a few hundred bytes (processor time on a
handheld not measured).

* It plays while the person has menu music on and that look's menu is on the screen. **The person's own files in
  `Bird/music` still come first**, and sound kept from Listen or the radio still silences it.
* It travels with the look's sounds: the same file on the card, chosen and removed with them.
* **Writing one:** a function in [`tools/look/tunes.py`](../tools/look/tunes.py), bars of eight steps as note names.
  `sounds.py` then writes it beside the sounds, and [`listen.c`](../tools/look/listen.c) plays it on a computer with
  the handheld's code.
* Twelve looks have one: birdcube, wheelbird, bladebird, egret, jotter, nightjar, pigeonholes, pipit, tern,
  treecreeper, xmbird and bowerbird. The others play ours.

## What must stay open in the boot work

For [roadmap](BOOT_STAGES.md#next-boot-work) steps 7 and 8. The branch `dot/early-init` (at `7b045290`) keeps all of this
possible: it starts `/opt/bird/bird-launcher` as its own process and falls back when that fails.

1. **The menu stays its own program at that path.** Do not make it `/init` itself. That saves 2 to 3 ms (estimate), but then a frontend's crash is a kernel panic. A native `/init` that starts it gets nearly all of it.
2. **The archive stays a file beside the kernel**, not inside it, and may consist of several archives in a row.
3. **The frontend and its pictures come last**, in a piece of their own. Common tools go in the first.
4. **The size limit counts per piece.** One total of 786,432 bytes would refuse a theme that is allowed to cost time.
5. **Rescue keys, FAT gate, release check and failure screens stay outside the menu.**
6. **The loader's background (step 8) belongs to the frontend.** Its file name comes from the chosen build and choice, and a missing one means no picture, never another theme's.

`bird-boot` reads one archive of up to 32 MB, which is enough.

## On a handheld

For A, from memory where [`trial.py`](../kernel/uboot-fast/jump/README.md) can load the archive. Same build in all arms, eight starts each, mixed order.
Read "usable menu" and "games ready" for each. Nobody has run them.

| | Card | Expect |
| --- | --- | --- |
| TH1 | No theme | The build's own numbers |
| TH2 | One theme installed, ours chosen | The same as TH1 |
| TH3 | Four themes installed, ours chosen | The same as TH1 |
| TH4 | The test menu chosen | Sooner than TH1 by its smaller size, games ready the same |
| TH5 | A theme with 1 MB of random bytes as a picture | About 42 ms later for each MB, games ready later by the same at most |
| TH6 | Choose, open and close a game, go back, restart, by hand | Each works, with no restart and no black screen. Time from A to the new menu |
| TH7 | L2+R2 with the test menu chosen | Asks, and starts ours |
| TH8 | The test menu chosen, and the first thing opened is a quick setting | The return to the menu, against ours. It waits here until the theme's package is mounted |
| TH9 | A converted theme on the card, chosen from its row | How long the row takes until the new menu, then "usable menu" against TH1 |
| TH10 | A look's color changed, then its row | Asks, no restart, and the next start has the color in its first picture |

TH1, TH4 and TH5 need no installed theme and no key, only an archive. From `ARCHIVE`, the build's own
`bird-initramfs.cpio.gz`:

```sh
aarch64-linux-gnu-gcc -O2 -s -static -DEARLY -o menu tools/frontend/plain.c
PYTHONPATH=kernel/rocknix/provision python3 -B -c '
import os, sys, themes
whole, menu = (open(p, "rb").read() for p in sys.argv[1:])
open("th4.cpio.gz", "wb").write(themes.with_theme(whole, {"menu": menu}))
open("th5.cpio.gz", "wb").write(themes.with_theme(whole, {"menu": menu, "noise": os.urandom(1 << 20)}))' ARCHIVE menu
```

[`check-themes-guest.py`](../tools/cloud/check-themes-guest.py) runs TH2, TH4 and TH6 without their times in an emulated machine, [`check-rescue-guest.py`](../tools/cloud/check-rescue-guest.py) TH7.

## What is left

| What | Proof |
| --- | --- |
| The runs above | A |
| [xmbird](../apps/xmbird/README.md) is the first real second menu (2026-12-24): a [look](#adding-a-look), so it has the whole tree. The shelf lacks the [menu's work since then](../launcher/README.md#after-a-move) | TH runs with xmbird on A. It is in no build |
| [Converted ES-DE and Batocera themes](ES_THEMES.md): thirteen tried on a computer | A signed package, then A |
| Only if wanted: the hand-over and one GPU frontend | Its start, memory and return on A, beside ours |
