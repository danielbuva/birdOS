# What the page says that isn't true yet

The page is made to be public before the release. Until `offer.download` in the catalog is set, everything can be tried,
nothing is made or saved but the picture of a build. The notice at the top says so. With it closed, the line under the build does,
and so does the first line of each text about something unfinished. No button leads nowhere: where one is still missing, its
place has one that works (share, or our Discord). There is no mark on each item.
Checked against the documents on 2026-12-25. "On no unit" means only tests on a computer or an emulated handheld.

**The day `offer.download` is set, everything with `data-soon` goes away** and the text with `data-out` shows. Before that,
go through the tables below. A feature that still isn't true has to leave the page, or `data-soon` comes off its text's line.
The list `COMING` in `menu.js` does the same for the menu on the page.

## Still to come on the page

| Where | Until then | What is missing |
| --- | --- | --- |
| Notice at the top | "Coming soon". Closing it is remembered | A release. It goes by itself. Take it out of `index.html` then |
| Make my card | In its place Share it and Save the picture (on a phone Send to my computer), and "Not out yet" with a link to the Discord. No file is made | A published release: `offer.download` and `card/card.json`. The real path runs by itself then |
| How we measured (`#q-speed`), film | A line that says it is still to come | The [benchmark](../docs/CFW_BENCHMARK.md) film. Set `FILM_URL` in `app.js` |
| No release date | "Tell me when" under the build opens the Discord. There is no server, so no email form | A release. It goes by itself then. Somebody has to announce it there |
| Hear about releases (Good to know) | The release feed. It is empty until then | Check once that it works without being signed in to our account |
| Get the converter (`#moving`) | In its place "Tell me when it's out", to the Discord | A signed program for each system. Set `CONVERTER_URL`. Its marks (`data-soon="converter"`) follow that, not the release |
| Sizes (What's in it) | "About", and "a little for looks and apps" | Real sizes come with `card.json`. Check then that it is only a little |
| A picture of a game | Only menu and app screens. The repository has no picture of a game or of the handheld | A capture of a free game on birdOS, and a photo of our own |
| News and roadmap | One dated entry, patched games, and "In development". Three of these are "What's next" on the long page | [PATCHES](../docs/PATCHES.md) is tested on a computer only, and the entry says so. A release, and its real list of changes. |
| Update page, credits | No link | A release. `credits.txt` has to be complete ([M12](../docs/ALPHA.md#what-blocks-each-release)) |

## The card

| Claim | Missing |
| --- | --- |
| A card file with exactly your parts | Never run on a handheld ([M15](../docs/ALPHA.md#what-blocks-each-release)) |
| 63 looks and 29 apps to put on it | No package is published, no app has run on a handheld, no look is measured |
| The dot beside a system and the counts in `#q-experimental` | `offer.tried` in the catalog. No other system, part, look or app was tried. Said once, on that page with every name, and linked under the build as "What we've tried". No badge on a look, part or app |
| Experimental: "at most tried on a computer" | Untried parts need a first run |
| Four steps with Raspberry Pi Imager | A stranger's first install was never done (M10) |
| Works on 2 GB | Tried on our three units, few cards |
| Updates take the themes on a card along, over Wi-Fi or by copying their files | For builds after 20. Host and emulator tests, in no build ([ONE_BUILD_UPDATE](../docs/ONE_BUILD_UPDATE.md)). The page also needs `download.build` to link each file |
| Add your own DraStic (`#q-drastic`) | For builds after 20, on the DraStic thread's branch |
| "32-bit ports: some need it, like Shovel Knight, Super Meat Boy, Iconoclasts" | True from build 23, when the 32-bit ARM libraries move into that part. Until then they are on every card. The three are armhf only in PortMaster's port list on 2026-12-25; none has run on birdOS |
| Add and remove apps and looks on the handheld | App store is written and off |
| Add and remove **parts** there too | Not designed: parts only come with an update file ([CHOICES](../docs/CHOICES.md)) |
| Languages fetched on the handheld | Needs a published release. No native reader has read Spanish or Portuguese |
| Update over Wi-Fi | On no unit |
| Updates: 30 percent battery (20 charging), A keeps, B then A goes back | `handheld.py`. Worked on C with build 10, by remote presses |
| Free space for updates, "roughly 1 GB" and the figure in What's in it | Not measured. The updater's rule: the update file with every extra, and two copies of what the card has, from estimated sizes |
| L2 + R2 goes back while the previous version is kept | Worked on A. With a menu that hangs, host-tested |
| Plain blue screen: the console is a card reader over USB | Card mode worked on A. On no other computer than ours |
| "THE SYSTEM COULD NOT OPEN ITS FILES", or "BIRDOS ..." up to build 20 | The text of `launcher/bird-card-keys.c`. If it changes, change `#q-files` |
| A build begins with Minimal | It has none of the extras, so nothing untried among them. Its systems still hold untried ones. `BEST` in `build.js` |
| Systems that are not supported, by name | `NOT_PLAYED` in `app.js`. Take a name out when birdOS plays it |

## The converter

| Claim | Missing |
| --- | --- |
| Takes the card you use now, any of five kinds | No real card was read or written. Tested with made-up cards |
| Windows, Mac and Linux | Real cards only from the Mac's command line. Windows and Linux refuse them |
| Installs the birdOS you built | Takes an image. Choosing it in the window is not there |
| Go back to my old system | Works on images. No real card |
| Collections come along | Files are written. The menu that reads them is on no unit |
| "Any system to any other" (roadmap) | An idea with a neutral plan |

## What birdOS does

| Claim | Missing |
| --- | --- |
| Goes on where you were | On installed builds the next start may show the menu instead. Newer source is on no unit |
| Saves survive a power cut, "even if the battery dies" | Fix for leaving a game is in build 19, on no unit. Low battery: only a [design](../docs/LOW_BATTERY.md) |
| Players, guest, child lock | On no unit |
| Play together | The radio link ran on A and C. The menu and games on no unit |
| One menu inside every game, guides and notes | On no unit |
| Search, collections, random game, emulator for each game | On no unit |
| Time left, own picture and its colors, sounds, screensaver, second card | On no unit |
| Wi-Fi for any of this | One or two networks tried. PortMaster depends on it |
| Radio, browser, music making | Never run on a handheld |
| The systems marked experimental | Never tried with our build |

## Numbers

| Shown | Source | To do |
| --- | --- | --- |
| The clock of Restart it, and 1.06 seconds, restart to menu. "With the original menu" | 1056 ms, C, build 12, n=6, [BASELINE](../docs/BASELINE.md) | Measure the release, then set `RESTART` in `app.js`. It is a menu in memory, not light on the panel. No look was timed |
| 0.11 seconds, leaving a Game Boy game | 111 ms, C, build 12, n=6 | The same |
| 23 ms, button to picture | 22.9 (Mega Drive, n=20) and 23.1 (SNES, n=11), B, build 12, [PAPERPLANE_GAMES](../docs/PAPERPLANE_GAMES.md) | The same. Read inside the handheld, not filmed |
| 8 GB card, room for games | Calculated from estimated sizes | Check with a real card |

## In the menu on the page

- Drawn by the launcher's rules. Home is equal to `site/menu.png` in every pixel. Inner pages were not compared with a real screen.
- App store is shown, but the launcher still hides it (`OPENED` in `publish.py`). Opening it says it is coming.
- Systems lists every one the build has. A real card lists only those with games. Lists of games, music and books are not acted out.
- RAM reserve says 61 MB, as read on a 2 GB unit. Charge limit 80 percent is the default.
- A look is its own program, the one of the handheld, [built for the page](../tools/look-web/README.md). Only the original has run
  on a console. It shows made-up games, no sound, English and the usual order, and "About this look" says so.
  Where it can't run, a recording takes its place and says that it is one.
- App pictures come from `configurator/held/apps/`, taken on the emulated handheld. An app without one is listed without.

## Publishing

- `python3 -B site/publish.py OUT --looks DIR` writes the whole site as plain files. The invite is `DISCORD_URL` in `app.js`.
- `pages.yml` runs it after its other steps and uploads only OUT ([how](../configurator/README.md#the-page-as-one-visit)).
- An addition such as 32-bit ports or the ScummVM ones brings what it belongs to (`UNDER` in `build.js`). The catalog says so only for 32-bit ports.
- A link greets whoever opens it as somebody else's build until Make it mine. `to=me`, from Send to my computer, skips that.
- A build begun with Custom carries `own=1` in its link and keeps that name.
- A look with `"off": true` keeps its entry in `catalog.json`. The page doesn't show it and its files are not published.
- The name shown for the file is `offer.version`, now `0.1.0-alpha.1`.
- In a closed frame the link that is shared is the frame's own address.
