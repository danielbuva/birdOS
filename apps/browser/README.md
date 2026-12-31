# Web browser

The web with buttons: read, search, sign in where you want to, and download a game or a port straight
to the card. An optional app: nothing of it is in a build, and nothing of it runs until it is opened.

**State:** built for the handheld and used from start to end on a computer, as the real arm64 programs in their closed box on
a virtual 720 x 480 panel. Not yet run [on a handheld](#on-a-handheld), and in no build.
The [store build list](../../tools/apps/list.tsv) holds Browser for real graphics-chip
validation and its long build; it is not an available store download.

The engine is [WPE WebKit](https://wpewebkit.org) 2.54.5 with one small patch of ours, for a
[freeze](patches/0001-wayland-read-deadlock.patch). Ours is the layer around it: the buttons, the screens and the closed box it runs in.

## Buttons

| | |
| --- | --- |
| D-pad | Jumps to the next link, button or field. Nothing near that way: it scrolls |
| Left stick | A pointer, for maps, menus and whatever the jumps don't reach. At the edge the page scrolls on |
| Right stick | Scrolls |
| A | Presses what has the ring. On a field the birdOS keyboard opens |
| B | Stops loading, or goes back. From the first page to your pages, and from there out |
| X | Address or search |
| Y | Your pages |
| L1, R1 | Text smaller and bigger. Lines are laid out again, so there is no sideways scrolling |
| L2, R2 | A screenful up and down |
| START, SELECT | Menu, and this list |

Other handheld browsers move a mouse pointer with the stick and put a toolbar on the screen. Here the ring
does most of the work, the whole panel is page, and typing happens on our own keyboard with the
name of the field above it. A page starts at 150% on the 720 x 480 panel, so a site sees a wide phone.

## Files

A download goes to `Downloads` at the top of the games drive, where a computer sees it too. It has a hidden
name until it is whole and synced, so a power cut leaves no half file that looks finished. Then
**Tools > Files** offers "Put in its place", which unpacks and sorts it by the same rules as Wi-Fi
transfer. The browser has no sorting rules of its own.

The lid may be closed during a download: the screen goes dark and the download goes on.

## Private by default

- Leaving forgets everything: cookies, history, cache. Only your own list of pages stays.
- **Menu > Stay signed in** keeps sign-ins, in the app's private folder on the card, until it is switched off.
- Requests to about 110 ad and tracking companies are blocked. Cookies from third parties are refused.
- Location, camera and notifications are refused without asking.
- Searches go to DuckDuckGo's page without scripts, because it is quick.

## The closed box

Apps in birdOS run as root. A web page is somebody else's program, so this app gives that up before
the first page loads. [starter.c](starter.c) builds a private file tree and an ordinary user. In it: the system read-only, the
graphics chip, the network, the browser's own settings and `Downloads`. Not in it: games, saves, Wi-Fi passwords, other
apps' data, the panel, the card's devices. System calls that a browser doesn't need are refused. When the browser ends, the kernel
ends everything it started.

WebKit's own sandbox (bubblewrap) is off. It would put each page in a second box inside ours, and needs a program
and a message bus that birdOS doesn't have.

## What it can't do

- **No video and no sound.** YouTube and the like show their pages but play nothing. Streaming services need copy protection
  that no open handheld has.
- **No browser games that need 3D** (WebGL). WebAssembly works.
- **It can't send a file from the card** to a site, on purpose: it can't see the card.
- **Letters**: Latin, Greek and Cyrillic. Others show as boxes, because their fonts are larger than the engine.
- A link that opens a new window opens in the same one, and B comes back.
- Heavy sites stay heavy. A page that needs more memory than there is gets stopped with a message, and the browser goes on.
  **Menu > Scripts** off makes most reading sites light and quick.

## Size, memory, speed

| | |
| --- | --- |
| Package | About 65 MB (LZ4), 134 MB unpacked: the engine is 86, letters and dates of the world 15, fonts 5 |
| Memory | About 400 MB for a small page and 430 MB for a GitHub page, in three processes. Measured under emulation, which adds a good part of its own, so take it as an upper bound |
| Start | Not known. 7 seconds to a drawn page under emulation says nothing about the handheld |

Nothing runs, and nothing stays in memory, after leaving.

## Local interface tests

[Display helper tests](../../kernel/rocknix/tests/test-browser-display-ordinary.py)
exercise the actual local overlay helpers, not WebKit or transport.
[Controls layout](../../kernel/rocknix/tests/test-browser-controls-size.py) covers
all ten languages at 720x480, 640x480 and 720x720, with an existing Portuguese
overlap noted on the default panel. The [overlay picture budget](../../kernel/rocknix/tests/test-browser-overlay-first-picture-budgets.py)
is for these isolated draw calls, not opening a real web page.

## On a handheld

What a computer can't answer, in this order:

1. It starts, and the graphics chip draws from inside the closed box. On the virtual handheld that way only ran on a
   software driver, seconds per picture, so most tests drew with the processor through a test-only library. If it fails or is slow, compare `WEBKIT_SKIA_ENABLE_CPU_RENDERING=1`.
2. A port from itch.io with only the buttons, up to "Put in its place". The cloud can't reach itch.io; a made-up shop with the
   same steps works, and so does github.com.
3. The time from A in the menu to the first page, and from a press to the ring moving.
4. Memory of the three processes on itch.io, against the 1 GB there is, and what a too heavy page does.
5. `Downloads` on the exFAT games drive: written, and owned as other files there are.
6. X and Y the right way round. Closing the lid during a download. Wi-Fi off before the start, and lost in the middle.
7. Certificates and the clock: a unit with a wrong date can open no https page.

## Why this engine

| Engine | On this handheld |
| --- | --- |
| **WPE WebKit 2.54.5** | Made for devices without a desktop. Draws straight to our kiosk with the graphics chip. Fixes come between its two yearly releases, the last ones [on December 18](https://www.openwall.com/lists/oss-security/2026/12/18/3). Taken |
| Chromium, Qt WebEngine | The most compatible. Qt's is 187 MB before Qt itself, [Avnet measured](https://embedded.avnet.com/simple/latest/sources/simplecore-distro/docs/simplecore-distro/appnotes/browser-comparison.html) 272 MB for Chromium against 75 MB for WPE with its Cog window, and it wants 1 GB of memory for itself |
| WebKitGTK | The same engine with a desktop toolkit around it: 97 MB and GTK besides. The [browser for muOS](https://github.com/jaysonragasa/muos-rg35xxh-apps) on this same chip uses it, with an X server and a window manager in a second system. It draws without the graphics chip and runs as root |
| Firefox | No version without a desktop window |
| Servo 0.9 | Promising and in Rust, but [over 1 GB of memory in a test](https://hwbusters.com/news/servo-0-9-renders-google-docs-and-cuts-peak-memory-by-three-quarters-since-september/), and it fails common "are you human" checks. Look again in a year |
| NetSurf, Dillo, Links | 3 to 6 MB and instant, but no modern scripts: signing in and downloading on itch.io doesn't work |

**One browser, not two.** A small quick one beside this one would be NetSurf. "Scripts off" gives the
same lightness with an engine that gets security fixes, so there is no second app to choose and maintain.

## Files here

| | |
| --- | --- |
| `starter.c` | The closed box, Wi-Fi through `bird-phone`, starting again |
| `browse.c` | The browser: WebKit, the buttons, the screens on the [app kit](../kit/README.md) |
| `kept.h` | Its two small files, settings and bookmarks, on their own for a host test |
| `page.js` | Answers "what is there to press" inside a page, in a world the page can't reach |
| `block.py` | The list of ad and tracking companies |
| `upstream.tsv`, `build.sh`, `arm64.cmake` | The engine: version, what is left out, how to build |
| `sysroot.sh`, `icu.sh`, `package.sh` | The libraries it brings, from Ubuntu 24.04 as of one day, and the app folder |

Build with `python3 -B tools/apps/app.py build browser KEY FOLDER`: two to four hours on four cores the first time.

**A security release** of WebKit: `app.py try browser webkit VERSION URL`, take the line it prints, raise
`number`, build. It says whether our patch still fits. For the libraries, set a later `DAY` in `sysroot.sh`.
