# Interchangeable frontends

dani asked on 2026-12-23 how frontends could be made
interchangeable, the early menu included, and whether that needs `switch_root`.

**State: the shared part is in the source**, on no unit: the [tree's rules in one header](#adding-one), the
supervisor's side and a [check for any menu](#adding-one). Choosing a frontend, the archive in two pieces and a second real
frontend are **not built**. Keeping the menu in the early start is the coordinator's choice of 2026-12-23
after the shelf experiment (usable 5 ms later on A, device); dani has not decided it.
**Open for dani: one build with several menus, or a build per theme**, the [standing rule](../themes/README.md). Until then
nobody builds the choice or a second menu. No code for either exists on any branch.
Labels: **device**, **guest** (emulated, order and function only), **host** and **estimate**.

## Answer

**It works from the early start.** The early menu is already a separate program that keeps
running across `switch_root`. Any frontend that is one static program drawing on the framebuffer
can take its place, and the start does not get slower for that. A frontend that
needs the GPU or a toolkit (EmulationStation, Pegasus) can only follow once SYSTEM and storage are
there. For those a small early menu comes first and hands over.

**Recommendation:** one frontend contract with two kinds.

1. **Native frontends start early.** Each is a signed part of the one build. The updater puts the
   chosen one into the early archive, so the start never looks for a choice.
2. **Big frontends start later**, from our menu. Ours stays the first screen, the rescue
   and the fallback.

Build kind 1 first, with the shelf theme as its second user. Kind 2 only if someone wants
such a frontend, because it can never match our start or return.

## What a frontend must do

The interface exists. It is spread over the launcher, `bird-early.sh` and `supervisor.sh`.

| Moment | Contract today | Early kind | Later kind |
| --- | --- | --- | --- |
| Start | No arguments. `/dev/fb0` (720x480 XRGB8888) and the pad's event node exist | Static, no libraries, GPU, sound, network or card | Runs from SYSTEM or a part |
| Usable | Create `/run/bird/bird-first-frame-ready` after input is open and the first frame is complete. A menu that isn't ours writes its name into it, one line of `a-z`, `0-9` and `-` | yes | yes, within 20 s |
| Card ready | Wait on the pipe `bird-storage-ready`, open the folders under `/storage`, write `bird-storage-anchor-ready` within 0.5 s. **From that answer on `/storage` moves, soon after the root does, and every path stops working for this process.** Only folders it holds open stay good, `/run/bird` too | yes | already mounted |
| Library | Read `library.catalog` ([format](LIBRARY_INDEX.md)) | yes | yes, or an export of it. No scan of its own |
| Menu structure | One tree that almost all frontends inherit (dani, 2026-12-23): [`menu.tsv`](../launcher/menu.tsv) and the C tables generated from it. Our menu uses it, the slot menu does not yet. What another frontend must keep: [MENU](MENU.md#for-another-frontend) | the generated C tables | the same tables, or the `.tsv` when it isn't C |
| Open something | Write `bird-launch-request`, then exit with 10. Tools and power are 11 to 21. The early kind also writes `bird-launch-action` | yes | through a small helper |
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
* A theme with big pictures should put only its first screen in the archive and [read the rest from the card](#without-an-early-archive-as-paperplane-does-it).
* 153 KB of each program is read-only data, nearly all of it the compiled game list. As one shared file in the
  archive, in the format the card already uses, every frontend gets smaller and none is built around a list.

### Which frontends can run early

| Frontend | Early? | Why |
| --- | --- | --- |
| Our menu | Yes | It does |
| Shelf theme | Yes | `slot-launcher.c` keeps the same contract, and has started this way on A |
| Another small native menu, such as PaperPlane's | In principle | It draws on `/dev/fb0` too, but expects its own system around it. That is a port, not a swap |
| SDL programs | No | Libraries, a video backend and usually the GPU, none of which are in the archive |
| EmulationStation (ROCKNIX's) | No | [Its recipe](https://github.com/ROCKNIX/distribution/blob/3e4ee5852e6ca5ea73a38369d2639fad2262648b/projects/ROCKNIX/packages/ui/emulationstation/package.mk) needs SDL2, OpenGL ES, FreeType, FreeImage, curl, VLC and ALSA. Its settings folder alone is [13.2 MB](STORAGE.md) |
| Pegasus | No | Qt and OpenGL |

A GPU frontend would also be slower where it counts most. The supervisor starts the menu again after every
game: 111 ms today (device, C). EmulationStation would either start from nothing each time, or stay in RAM during
games and rebuild its pictures. **Its start time and memory on this handheld are not measured.**

## Without an early archive, as PaperPlane does it

dani asked on 2026-12-23 whether to drop the archive, wait for the card and show a richer menu. Nothing here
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

* **One build, one signature.** Every native frontend is a part of the build, like the
  [other parts](CHOICES.md#updates-and-the-signature-approved). The signed description lists the finished archive for each.
* **The choice is a line in an unsigned file** on BIRD-DATA. It can only name a signed part. Missing or damaged means ours.
* **The updater, the rescue tool and the image maker write the archive**: the common part, padding, then the
  chosen frontend. About 1 MB, replaced in the build's folder like any boot file. The start reads one file as today and decides nothing.
* **A simpler way, found 2026-12-23 by reading the code (proposal, not built):** the build carries a finished, signed archive for
  each menu, and beside it a signed `extlinux.conf` that names it. Choosing puts that file in place of the start file, with the exchange the
  updater already uses. Nothing is assembled on the handheld and our archive keeps its exact bytes. It costs BIRD one
  whole archive a menu. `offline.py` and `bird-rescue.c` accept only one archive name today, so both would change.
* **An update** builds the new archive with the same choice. If the new build no longer has that frontend, it takes ours
  and says so. Frontend and system always come from the same build, so the contract can change between builds.
* **Changing it on the handheld** means writing that file and restarting. This is not switching while running, so it keeps
  [the theme rule](../themes/README.md). It replaces "each theme is its own build", which would need one signature a theme.
* **The version used after a game** lives in SYSTEM or a part, not in `bird/` on BIRD: everything there is hashed at each
  start and would delay storage for all. The early program writes its name into the first-frame marker, so
  the supervisor knows which one to start.
* Someone else's program would run with full rights over the card. Not before the alpha, and never unsigned by accident.

## When one crashes or is missing

| Case | Today (source) | Needed |
| --- | --- | --- |
| Early one missing or crashes before storage | The start waits its 0.5 s for it, then the supervisor starts the final launcher | Same, and that is always **our** menu |
| It hangs without a frame | Stopped after 20 s, then the same | Shorter for a frontend that isn't ours |
| Later one crashes | Ours starts again; the third crash in a row says so and switches off. **Another menu gets one crash**: a message, then ours until the next start (guest) | Nothing |
| Broken so badly that the start stops | L2+R2, read by the early archive itself | Keep that reading outside every frontend |

## Adding one

1. **Write it** as one static program, compiled twice: for the early start and for later. Include
   [`menu.generated.h`](../launcher/menu.tsv) and [`bird-menu-tree.h`](../launcher/bird-menu-tree.h). The header knows which rows a page has
   on this card: left out parts, installed apps, home tiles. It draws nothing and needs seven small functions from the program.
   [`plain.c`](../tools/frontend/plain.c) is the smallest one that keeps the contract, 200 lines, for tests only.
2. **Put the later program** at `/usr/lib/bird-frontends/NAME` in SYSTEM. The supervisor starts it if the early one wrote `NAME` and left with an action.
   Otherwise it starts ours. With our menu this costs one look at the size of a file, once a start.
3. **Leave the card alone between storage ready and `application-contract-ready`.** The shelf read its pictures there, and
   games and apps were ready 65 to 300 ms later (device, A). `check.py` does not test this.
4. **Run the check.** It starts both programs in an emulated handheld with a late pad, a late card and a moving root, and plays key presses:

```sh
tools/frontend/check.py KERNEL MODULES EARLY LATER OUT aaaa=10 uaa=22 uaua=11
```

It fails if the menu says ready before the buttons work, holds the card too late, wakes up while nothing happens, asks for
the wrong thing, loses its place after a game or does not end when told to. Times in it mean nothing for a handheld.

| Checked 2026-12-23 (guest, one run) | Result |
| --- | --- |
| Our menu: a game, Sleep, an installed app, Shut down | passes |
| `plain.c`: the same without the game | passes. Its first version used paths after the root had moved, and the check caught it |
| Shelf theme (`slot-launcher.c`): a game | Fails one thing: 26 wake-ups in 4 s while it waits for the card, none after. Its menu is still the old one, not the tree |

Our own menu now uses the header too. Its programs grew by 64 and 102 bytes compressed, before the rows for pictures came in (host).

## What must stay open in the boot work

For [roadmap](BOOT_STAGES.md#next-boot-work) steps 7 and 8. `dot/early-init` at `7b045290` closes nothing: it starts
`/opt/bird/bird-launcher` as its own process and falls back when that fails.

1. **The menu stays its own program at that path.** Do not make it `/init` itself. That saves 2 to 3 ms (estimate), but then a frontend's crash is a kernel panic. A native `/init` that starts it gets nearly all of it.
2. **The archive stays a file beside the kernel**, not inside it, and may consist of several archives in a row.
3. **The frontend and its pictures come last**, in a piece of their own. Common tools go in the first.
4. **The size limit counts per piece.** One total of 786,432 bytes would refuse a theme that is allowed to cost time.
5. **Rescue keys, FAT gate, release check and failure screens stay outside the menu.**
6. **The loader's background (step 8) belongs to the frontend.** Its file name comes from the chosen build and choice, and a missing one means no picture, never another theme's.

`bird-boot` reads one archive of up to 32 MB, which is enough.

## Order to build it

| Step | What | Proof |
| ---: | --- | --- |
| 1 | **In the source.** Our menu as the fallback after any crash, the tree's rules shared, the check | [Guest](../tools/cloud/check-menu-crash-guest.sh): another menu that crashes or never draws once, then ours |
| 2 | The archive in two pieces, frontend last, same bytes in memory as today | Guest start, then A from memory: 690 ms may not move |
| 3 | The shelf as the second frontend. It lacks the [menu's work since then](../launcher/README.md#after-a-move): quick moves, wallpaper memory, recent games, new tools | Same contract test for both, then A |
| 4 | Choice in the signed description, updater, rescue and page | Update, go back and repair with each choice |
| 5 | Only if wanted: the hand-over and one GPU frontend as a part | Its start, memory and return on A, beside ours |

Steps 1 and 2 are useful without a second frontend.
