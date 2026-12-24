# What the page says that isn't true yet

The page is made to be public before the release. Until `offer.download` in the catalog is set, everything can be tried,
nothing is made or saved but the picture of a build, and what isn't there yet says "coming" where it is claimed.
Checked against the documents on 2026-12-24. "On no unit" means only tests on a computer or an emulated handheld.

**The day `offer.download` is set, every mark with `data-soon` goes away** and the text with `data-out` shows. Before that,
go through the tables below. For what still isn't true, take `data-soon` off its mark in `index.html` and it stays.
The list `COMING` in `menu.js` does the same for the menu on the page.

## Still to come on the page

| Where | Until then | What is missing |
| --- | --- | --- |
| Banner | "Coming soon". Closing it is remembered | A release. Take it out of `index.html` then |
| Make my card | The button says coming soon. No file is made | A published release: `offer.download` and `card/card.json`. The real path runs by itself then |
| Home, film | A box that says it is coming | The [benchmark](../docs/CFW_BENCHMARK.md) film. Set `FILM_URL` in `app.js` |
| Get the converter | The button says coming soon | A signed program for each system. Set `CONVERTER_URL`. Its marks (`data-soon="converter"`) follow that, not the release |
| Sizes | "about" | Real sizes come with `card.json`. Looks and apps show none |
| News | "On the way" | A release, and its real list of changes |
| Update page, credits | No link | A release. `credits.txt` has to be complete ([M12](../docs/ALPHA.md#what-blocks-each-release)) |

## The card

| Claim | Missing |
| --- | --- |
| A card file with exactly your parts | Never run on a handheld ([M15](../docs/ALPHA.md#what-blocks-each-release)) |
| 63 looks and 28 apps to put on it | No package is published, no app has run on a handheld, no look is measured |
| Experimental: "It works in our tests" | True for host tests and emulation only. Untried parts need a first run |
| Four steps with Raspberry Pi Imager | A stranger's first install was never done (M10) |
| Works on 2 GB | Tried on our three units, few cards |
| Add and remove apps and looks on the handheld | App store is written and off |
| Add and remove **parts** there too | Not designed: parts only come with an update file ([CHOICES](../docs/CHOICES.md)) |
| Languages fetched on the handheld | Needs a published release. No native reader has read Spanish or Portuguese |
| Update over Wi-Fi | On no unit |
| L2 + R2 leaves a look that hangs | Host-tested |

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
| About 1 second, restart to menu | 1056 ms, C, build 12, n=6, [BASELINE](../docs/BASELINE.md) | Measure the release. It is a menu in memory, not light on the panel |
| About 0.1 seconds, leaving a Game Boy game | 111 ms, C, build 12, n=6 | The same |
| 23 ms, button to picture | 22.9 (Mega Drive, n=20) and 23.1 (SNES, n=11), B, build 12, [PAPERPLANE_GAMES](../docs/PAPERPLANE_GAMES.md) | The same. Read inside the handheld, not filmed |
| 8 GB card, room for games | Calculated from estimated sizes | Check with a real card |

## In the menu on the page

- Drawn by the launcher's rules. Home is equal to `site/menu.png` in every pixel. Inner pages were not compared with a real screen.
- App store is shown, but the launcher still hides it (`OPENED` in `publish.py`). Opening it says it is coming.
- Systems lists every one the build has. A real card lists only those with games. Lists of games, music and books are not acted out.
- RAM reserve says 61 MB, as read on a 2 GB unit. Charge limit 80 percent is the default.
- A look is a clip in its usual order and in English. It doesn't follow the choices.

## Publishing

- `python3 site-next/publish.py OUT` writes the whole site as plain files. The invite is `DISCORD_URL` in `app.js`.
- `pages.yml` uploads `site/`. Either OUT's files take the place of the page's files there, or the workflow runs `publish.py`
  after its other steps and uploads OUT. Then it also has to start on changes to `site-next/`, `apps/` and `launcher/`.
- `configurator/test_configurator.py`, which the workflow runs, reads the script of the old `site/index.html`. It has to
  change before the new page takes that place.
- A look with `"off": true` keeps its entry in `catalog.json`. The page doesn't show it and its files are not published.
- The name shown for the file is `offer.version`, now `0.1.0-alpha.1`.
- After a change to the menu run `python3 site-next/publish.py --menu`.
- In a closed frame the link that is shared is the frame's own address.
