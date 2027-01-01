# Scraper

The goal, set on 2026-12-23: a scraper that is very simple and complete, as easy, responsive and quick for the person as we can make it. An app of our own, [added like any other](APPS.md), in no build and on no unit yet.

**What a person does:** opens Tools > Scraper. That is all. Nothing has to be chosen and no account is
needed; who wants to choose presses START ([Settings](#settings)). Pictures appear on the screen as they arrive. B leaves at any moment and the run
goes on behind the menu, and opening it again goes on there. A card that is already done says so at once,
without Wi-Fi.

State: tested on a computer and as the finished ARM program in an emulator. **Nothing here was measured on a
handheld.** The menu part is being built: how pictures show becomes a setting of the menu, and by default the list slides left and
a larger picture with details appears on the right (2026-12-23).

## Why not like the others

| Scraper | How it finds a game | What it costs a person |
| --- | --- | --- |
| Skyscraper, Skraper | Asks ScreenScraper with checksum and file name, one question for each game | Account, daily limits, a settings file or a computer |
| Artie, Scrappy (muOS) | The same, on the handheld | Account first, then choosing. Scrappy's users report 6 hours for 400 games, and runs that hang |
| EmulationStation, Knulli | ScreenScraper or TheGamesDB | Account or key, and a long list of options |
| PaperPlane (ideas only, GPL-3) | ScreenScraper | Account, and an FFmpeg helper to draw |
| libretrofuzz | Similar names in libretro's collections | A computer |

The slow and fragile step is the same everywhere: asking a service "what is this game?" thousands of times. We
answer it **before** the app is shipped. The names of all 266,205 pictures in libretro's collections, and the
checksums and arcade names that lead to them, are one 11 MB file in the package. The handheld matches the whole card
offline, then only downloads finished picture files, eight at a time. No service learns what is on the card except
through the pictures it is asked for.

This replaces the plan in PAPERPLANE_FEATURES, where a phone did the work.
The phone is no longer needed, and the menu still gets finished pixels and never meets a PNG.

## Matching

`match.h`, in this order. A wrong picture is worse than none, so every step can refuse.

1. **Arcade short name.** `sfa3.zip` is looked up in the FBNeo, MAME, Atomiswave and Naomi lists. A clone without
   a picture shows its parent's.
2. **Title.** Case, accents, "The" at the end, brackets and separators don't count. Among pictures of the same
   title a box beats a screenshot, and the exact release beats another region, disc or revision.
3. **Checksum**, for files with a useless name: from the ZIP's own directory, or by reading a game of up to 64 MB.
4. **Likeness**, for a spelling slip. Rare words weigh more, every number has to agree, and the best answer must be
   clearly ahead of the next.

For repeated searches by likeness in a set of at least 512 titles, the scraper lists
which titles contain each word. It starts with the rarest number in the name. For
a name without numbers it takes enough of the rare words to rule out titles that
have none of them. It scores the remaining titles in their original order.
The lists live in memory. If they do not fit, the scraper checks every title.

Measured offline on the project's own list of 5,986 games: 4,735 by title, 900 by arcade name, 52 by likeness, 299
without a picture. That is 95 of 100. Most of the rest belong to systems without a collection, such as ports and PICO-8,
where the next section helps. Matching all of it took 0.17 s on a computer. With titles from another system, which
should all fail, 1 to 4 of 100 matched, nearly always the same series.

## Pictures on the card come first

A person's own picture always wins and needs no network: `NAME.png`, `NAME-image.png`, `NAME-boxart.png` or
`NAME-thumb.png` in `images`, `media/images`, `media/box2dfront`, `media/covers`, `boxart`, `downloaded_images`, `.media` or
`imgs` of a system's folder. The [second card](SECOND_CARD.md#favorites-collections-and-box-art-from-another-system)'s
pictures are for the games on that card. So a card scraped elsewhere just works. PICO-8 cartridges are their own
picture, and ports bring one through `gameinfo.xml`. Favorites and recent games are fetched before the rest.
The scraper looks up each full path in the menu's catalog, even when you choose just one system. Games with the
same name on other systems keep their places.

The scraper processes pictures in the order they become available. Taking the next picture leaves the others in
place, even when a whole folder is waiting. It frees the memory for each local request as it finishes.
After the run, X lists the games without pictures. It checks each game's entry, including pictures added during this run.

If the scraper runs out of memory while listing a system's local pictures, it skips that system for this run.
It tries again next time. A request it couldn't queue or a local file it couldn't read also gets another try.

To use another picture for a game, put a PNG there and open the scraper again. JPEG isn't read there.

ES-DE's `downloaded_media` is read too, PNG and JPEG ([what comes over](LIBRARY_INDEX.md#folders-keep-their-own-names)).

## Details

Year, maker, publisher, genre and number of players come from the index too, so they appear without any network, also for a
game without a picture. They are found by the file's name, or by the name of the picture the game got.

- Of the 5,986 games on the project's list, 5,655 got details.
- libretro's lists say most of it. For arcade, DOS, computers, PSP, DS and the disc systems they lack a lot, and Wikidata
  fills those gaps, only where a single game has that title on that system. The USA and world release wins over the
  European and Japanese one. The same title may have other years elsewhere.
- They are what volunteers wrote down, so single facts can be wrong. libretro's list says 2007 for Mario Kart DS.
- **No descriptions.** The record has room for one, but the menu has not, and Wikipedia is the only source we found with a
  license that lets us ship texts. Those of ScreenScraper, TheGamesDB, MobyGames and OpenVGDB have no clear one.

## The index

`picture-index.py` makes `picture-index.bin` on a computer. It fetches file **names** from Git,
no pictures, keeps each collection's commit, and asks Wikidata once for each system. New pictures and corrected details
reach people with a new version of the app.

## Fetching

An empty library needs only the screen. The foreground and background
share one store lock. B cancels a wait for the background worker, and
a busy store reports an error after two seconds. Startup joins only the
workers that actually started. A partial start leaves the pending job
intact. The writer wakes every two seconds during work and once more at
exit if needed. A finished screen can stay open without writer wakeups.

- `thumbnails.libretro.com` first, because it exists for this. The same files at GitHub second, pinned to the
  index's commit. "Not found" tries the other one, and after two such pictures the other one is asked first.
  That matters today: on December 23, 2026 libretro's server answers but holds no files, and
  [its maintainers are restoring it](https://forums.libretro.com/t/thumbnail-server-down/51676). Everything
  works through GitHub meanwhile. How many pictures GitHub gives one address in an hour isn't known; when it asks for a
  pause, the app waits and goes on. A host that fails or asks for a pause is left alone for as
  long as it says, or 60 seconds, and the other one goes on alone.
- When the scraper asks libretro first, games with the same picture in the same system share a download.
  It looks up that request by system and picture. Screenshots have their own list. If another source goes first,
  the scraper still asks about each game separately.
- Wi-Fi is asked for through `bird-phone online` only once a picture is missing, and let go with the last one.
  Without a saved network the app offers the Wi-Fi screen. If the network goes, it tries again by itself.
- The client says `picture-scraper/1`. No account, name or list is ever sent.
- The box art files are 290 to 530 KB each on average, so a first run over 5,700 games moves about 2 GB (an
  estimate). How long it takes is the network's speed. Leaving halfway costs nothing.

## By itself

New games get their pictures without the app being opened, **only while Wi-Fi is on anyway** (dani, 2026-12-26). It
never switches Wi-Fi on. So games copied in on a computer, and games sent by File sharing (which ends Wi-Fi as it is
left), get theirs the next time something else brings Wi-Fi up.

- **The words**, all of them, are in [auto-words.h](../apps/scraper/auto-words.h). They are placeholders until the owner
  writes them.
- **The setting** is `HOME/auto`, "on" or "off": **GET ART AUTOMATICALLY** on the settings page, standing on ON. No file
  means nobody was asked, and then nothing is fetched by itself.
- **Asked once:** the welcome of a new card asks, with Yes chosen (not wired yet: nothing opens the welcome). Who was
  not asked there is asked the first time Wi-Fi comes on with new games on the card: the question shows between the
  screen that had Wi-Fi and the menu. No answer in a minute counts as No. Never a third time. It comes only after an
  app's screen, not after Settings > Network > Wi-Fi, which doesn't go through `bird-phone`.
- **How:** `on fetch - bin/auto` in [app.tsv](../apps/scraper/app.tsv) runs `scraper --auto` when `bird-phone` brings
  Wi-Fi up. It compares the size and time of `library.catalog` with `HOME/seen`, and nearly always ends there.
  Otherwise it runs at idle priority, without a screen and without clips, holds Wi-Fi for up to 60 s of fetching, and
  goes on the next time if that wasn't enough.
- **Stays out of the way:** a game start kills it without waiting (the supervisor's `art_stop`). Should it come up just behind that,
  it sees the game's `content-runner-*.state` within 250 ms and ends; what a killed run had added to a `.pix` file
  without naming it is written over by the next one. It also ends by itself while Moonlight,
  Radio, TV, the browser, this app or two-handheld play needs the air.
- **Cost:** nothing at start or in the menu. Without the app, a game start is one failed open more. While it fetches,
  the radio stays on up to 60 s longer. On a computer (x86, not the handheld), killing it in the middle of a download held
  the game start for 0.19 ms (median; worst 3.0 ms, n=15). None of it is measured on a handheld.

## Settings

START on the app's screen, also in the middle of a run: the run stops, and starts over when the page is left.
[settings.h](../apps/scraper/settings.h) holds the choices, one a line in `HOME/settings`.

| Row | Values | |
| --- | --- | --- |
| SOURCES | a page of its own | [Sources](#sources) |
| BOX ART | ON, OFF | |
| SCREENSHOTS | OFF, ON | [Screenshots](#screenshots) |
| DESCRIPTIONS | OFF, ON | From Arcade Database and IGDB, into `art_about.text`, plain ASCII, up to 399 letters. Looks that show details show it |
| REGION | USA, EUROPE, JAPAN | Which release's picture a file that names no region gets (libretro) |
| REPLACE OLD ART | NO, YES | YES fetches downloaded pictures again in the next whole run, then returns to NO. A person's own pictures always stay |
| SYSTEMS | ALL, or one | |
| GET ART AUTOMATICALLY | ON, OFF | [By itself](#by-itself) |

When you choose one system, the scraper reads the catalog once. It finds the names of all systems for the settings
page but only prepares the games you chose. If that system is gone, it goes back to all systems.

The language of descriptions is English: neither source that gives them takes a language we use yet.

## Sources

Asked from the top down until one has the game. A moves a source (X for one that A signs in to), up and down carry it,
A puts it down, Y turns it on or off.

| Source | Needs | Gives | State |
| --- | --- | --- | --- |
| libretro | nothing | box, screenshot | the index in the package, [Matching](#matching) |
| ScreenScraper | a developer login for this program, asked for on [their forum](https://www.screenscraper.fr/), only for free programs | | NOT YET: the owner has to ask |
| TheGamesDB | an API key for this program, asked for on [their forum](https://forums.thegamesdb.net/) | | NOT YET: the owner has to ask |
| [Arcade Database](https://adb.arcadeitalia.net/service_scraper.php) | nothing | flyer, else title screen; history | arcade systems, by the file's short name. One request at a time, credited on the page |
| [IGDB](https://api-docs.igdb.com/) | the person's own Twitch Client ID and Secret | cover (JPEG), summary | free for non-commercial use |
| SteamGridDB | the person's own API key | cover made by its users | |

**The last three have never been asked for real.** They are written from the services' public descriptions and tested
against stand-ins of our own; this computer can't reach them. The IGDB platform numbers in
[online.h](../apps/scraper/online.h) are from memory and need checking against the real service.

- An answer counts only when its title is the game's, word for word as matching compares them. No likeness, no
  checksum.
- One thread asks, one game at a time, 260 ms apart. A source that fails three times, or turns a sign-in down, is left
  alone for the rest of the run; its games are tried next time. A refused sign-in shows SIGN IN AGAIN.
- A game that no source had is noted in `HOME/asked` and not asked about again until a setting or sign-in changes.
- **Sign-ins** are typed with the handheld's keyboard or sent from a phone ([bird-phone form](TRANSFER.md#wi-fi-for-a-job),
  encrypted with the code on screen). They are kept in `HOME/accounts`, readable by the owner of the files only, and are
  never printed. They are not encrypted on the card.
- These services learn the titles of the games asked about. libretro learns only which pictures are fetched.

## Leaving a run

B leaves the app and the run goes on behind the menu; X stops it and keeps what is done. The app writes
`bird-jobs/app-scraper` and the base runs `scraper --job` ([background jobs](BACKGROUND_JOBS.md), `on job - bin/job`): no
screen, idle priority, Wi-Fi held, ended by a game or any app and started again at a later menu. Opening the Scraper takes
the run back. When it is done, the menu says BOX ART FINISHED once. Video clips are only made with the app open. With
REPLACE OLD ART on, a run that was cut short fetches the same pictures again.

If the card fills up, the scraper stops making pictures. It keeps the last complete table and tries the same list
of games again after you make room. A run that could not open a store or finish its last table does not count as done.

## Screenshots

A second picture for each game, of the game in play. **Off unless somebody turns it on**: it takes card space.
**SCREENSHOTS** on the settings page (`HOME/shots`). Switching starts the run over, which fetches only what is
missing, and by itself runs fetch them too.

They are libretro's `Named_Snaps` picture of the same name as the box, fetched the same way, so no account and nothing
more is told to anyone. A game whose servers have none is asked for once. They go into a store of their own beside
the boxes', `SYSTEM.snap.a`, `.b` and `.pix`, in the same form ([The files](#the-files)), so nothing that reads box
art changes. The menu shows one on [the game's page](MENU.md#a-games-page), beside the box. Turning it off stops
fetching and keeps what is there.

About 20 to 35 KB a game, so **about 30 MB for 1,000 games** (worked out from the picture form and the consoles'
screen sizes, not measured on a full card).

## Clips

With **Settings > Appearance > Box art** set to Video ([MENU](MENU.md#sounds-screensaver-and-clips)), opening the scraper also takes the
videos already on the card apart (`clips.h`): `ROMS/<system>/videos` or `media/videos`, named like the game, with or
without `-video`, as other systems' scrapers leave them. mpv writes the first 15 seconds as 12 pictures a second, at
most 256x192 (208x192 on a 640-pixel screen), and they are stored as BC1 frames in `clips/<hash of the game's path>.clp`. That is about **4.4 MB a
game**. A newer video is taken apart again; a broken one is tried again at each run.

Nothing is downloaded: the picture server we use has no videos. ScreenScraper has them, but needs a developer key
([Left out on purpose](#left-out-on-purpose)).

## The files

In the app's own folder, `Bird/app-files/scraper/`, for each system folder:

| File | |
| --- | --- |
| `SYSTEM.a`, `SYSTEM.b` | The same table in turns, with a serial number and a sum. The newest whole one counts, so a power cut can't lose the older one. Nothing is renamed, because exFAT can't do that safely |
| `SYSTEM.pix` | All its pictures and details, only ever added to, each on a sector boundary |

Each table holds up to 65,536 entries. If a new list of games would take it over that limit, the scraper
makes room for the current games by dropping just enough entries for absent games. It uses at most 8 KB
to mark the entries to keep. The other copy of the table stays intact. No original picture is deleted.
If the second card was out, some of its pictures may need to be scraped again when it returns.

A picture fits beside the list, up to 288x272 on a 720-pixel screen or 208x272 on a 640-pixel screen.
The menu draws these at their stored size. On a narrower screen it can also fit wider pictures and video frames
from an existing library without changing the files. A picture is stored in BC1 blocks (half a
byte for each pixel), with the same one at a quarter of the size right behind it. Details are one sector, `struct art_about`:
year, players, genre, developer, publisher, all short plain text.

**For a frontend, `bird-art.h` is all there is.** It needs no libc, allocates nothing and knows no picture format:

1. When a system is opened: read the newer table into memory, `art_check`. 32 bytes for each game.
2. When the highlight rests: `art_find`, one read of up to 42 KB (or 2.7 KB for the small one), `art_draw`. For the
   details, one read of 512 bytes at `about * 512`, if `about` isn't 0. A game can have either without the other.

The key is the path in [library.catalog](LIBRARY_INDEX.md), so a moved or renamed game loses its picture until the next run.
No files, no work: a menu without the app only finds nothing to open.

## What it costs

On a computer, against a stand-in server: 5,687 pictures in 28 s with 52 MB of memory at most and 175 MB on the card, and a second run over
the finished card in 0.15 s with no request at all. One picture takes 12 ms to make and 0.08 ms to draw there. The
handheld will be several times slower, but with three makers the network should stay the limit.
Nothing runs once the app is closed.

The package is 7 MB: a static program, the index and a list of certificates (measured before JPEG was added).

## Left out on purpose

- **MobyGames** (its API is paid for) and **LaunchBox** (one file of everything, too large to carry).
- **Clips and logos.** Large, and nothing here would show them.
- **An image service that shrinks pictures first.** It would cut the download by about nine tenths, but a third party would
  see every request and could stop at any time.
- **Taking out replaced pictures.** The old one stays in `.pix` as unused bytes. Deleting the app's data starts clean.

## Building and testing

`app.py build scraper KEY OUT` with an AArch64 musl compiler in `CC`, and `AR`, `RANLIB` and `CPU` to match.
`kernel/rocknix/tests/test-scraper.py` runs the app against its own server, with power cuts, torn files, wrong
certificates, a full card and a lost network. `BIRD_SCRAPER="qemu-aarch64-static OUT/bin/scraper"` runs the same tests on
the finished program.

## On a handheld

Not in any build. Once the app format and `bird-phone` are on a unit:

1. **S1** Open it on a card with a few hundred games. Note pictures each minute, the peak memory and whether the
   buttons answer at once while it works.
2. **S2** Leave with B in the middle, open it again. The count goes on and nothing is fetched twice.
3. **S3** Pull the battery's power in the middle (hold the power button). Open it again. No picture is wrong or torn.
4. **S4** Walk out of Wi-Fi range and back. It goes on by itself.
5. **S5** Open it with nothing new: finished at once, and Wi-Fi stays off.
6. **S6** Time `art_draw` and the read of one large picture with the menu's own timer.

7. **S7** With Pictures set to Video, a few real videos in `ROMS/SNES/videos`: note the seconds each takes, and that B
   leaves at once in the middle of one.

8. **S8** By itself, including the time from A to a game's first picture while it downloads: add a game, open File sharing and leave, then open Radio or Updates. The question comes once.
   Answer Yes, add another, bring Wi-Fi up again: its picture appears. Start a game while it fetches: it starts as fast
   as ever and `bird-scope` shows nothing of the scraper left.

9. **S9** Settings and sources: sign in to IGDB and SteamGridDB by phone and by keyboard, move IGDB to the top, turn
   DESCRIPTIONS on, run on one system. Note which games get a picture and a description, and whether any is wrong.

Rejected if: a button press waits for a download, Wi-Fi stays on afterward, or a game shows another game's picture.

## Credits

Pictures: the volunteers of [libretro-thumbnails](https://github.com/libretro-thumbnails). They are fetched by the
person's own handheld and never shipped by us. Names, checksums and details: [libretro-database](https://github.com/libretro/libretro-database),
CC BY-SA 4.0, and the index made from it carries the same license. More details: [Wikidata](https://www.wikidata.org), CC0. Inside the program: curl, Mbed TLS, libpng, zlib. Their
licenses are in the package.
