# PaperPlane's features against ours

dani, 2026-12-23: "we should still support file transfer over wifi, we should take everything that
PaperPlane offers and make it better."

**1 and 5 are built and tested on a computer, on no handheld and in no build: [TRANSFER](TRANSFER.md).** **2 and
most of 6 are written too**, also in no build. The rest is a plan, unless a row says that birdOS has it today. The install and the [boot work](PAPERPLANE_BOOT.md#attack-plan) stay first. This page is about what a person
can do. Speed is in [PAPERPLANE_BOOT](PAPERPLANE_BOOT.md) and [PAPERPLANE_GAMES](PAPERPLANE_GAMES.md).

**Basis:** source read on 2026-12-23, not tried on B. PaperPlane at `4c6443b` and its menu at `180538a`
(release 0.1.0, a beta). Both unchanged when looked at again later that day.
birdOS at `8547d08c`. PaperPlane is GPL-3.0-or-later: **ideas only, no code.**

## The order

Every item costs nothing at boot, in the menu or in a game while nobody uses it.

| # | Feature | Why here |
| ---: | --- | --- |
| 1 | [**Wi-Fi transfer**](#1-wi-fi-transfer) | Decided. Games, saves, ports and BIOS without taking the card out. 3, 5 and 7 build on it |
| 2 | [**Power off in a game, go on where you were**](#2-power-off-in-a-game) | The one everyday thing PaperPlane does that we don't. **Written**, in build 17 on A, not tried |
| 3 | [**Box art**](SCRAPER.md) | Their most visible lead. Built as an app, in no build. The menu can't show it yet. Ours needs no account and no picture decoder on the handheld |
| 4 | **Update over Wi-Fi** | Manage > Software > Updates gets "Look for a new version". Our updater already checks the signed file, so only the download is new. Needs public releases first |
| 5 | **Files on the handheld** | Copy, move, rename, delete and see free space with the buttons. Same file rules as 1 |
| 6 | **Settings on the handheld** | **Written:** sleep and power-off times as menu rows (same branch), buttons as the [Shortcuts app](../apps/shortcuts/README.md), time zone in the [clock](../apps/clock/README.md) |
| 7 | **Browser on the handheld** | See [below](#the-browser-and-the-file-manager) |
| 8 | **Saves in step with a computer** | Theirs is Syncthing. dani asked for RomM, own cloud, Syncthing and Tailscale on 2026-12-23: [SYNC](SYNC.md). Also offer "Download all saves" and "Put saves back" on the transfer page |
| 9 | **Achievements, languages** | **Written:** [achievements](ACHIEVEMENTS.md) as an app, the [menu in two more languages](MENU.md#languages) |

Before any of these counts as a win, finish what is written but not proven on a handheld: Wi-Fi, Bluetooth
pads, HDMI, recent games and Import saves. PaperPlane ships its versions of the first four today.

## 1. Wi-Fi transfer

**PaperPlane's.** Settings > File transfer starts a small server that runs only while that screen is open. The
screen shows an address, a QR code, a user name and a new 10-character password. The QR code signs a browser in.
The page is a plain file list: upload files or folders, make, rename, delete. It also works as a network drive in Finder and Windows
(WebDAV). It writes to a temporary name first, protects the system folders, and stops for sleep. It is a good
base to beat, and safer than most.

**Where it leaves work to the person:**

| PaperPlane | birdOS |
| --- | --- |
| You must know the right folder | Drop anything anywhere. The page sorts it with the same table the menu's index uses, and asks when a file fits several systems |
| A ZIP stays a ZIP | Opened when it holds a port, saves, BIOS files or a disc. Arcade games stay packed, because they need to |
| "Replace 3 items?" covers games and saves alike | **A save is never replaced by that question.** It asks for each game, shows both dates, and keeps the old one |
| Files up to 4 GB, a FAT32 limit | No such limit: BIRD-DATA is exFAT |
| Type a user name and password | Scan, or type one code. No user name |
| Files only | Also box art (3), a copy of all saves, and the phone's time and time zone |

**What a person does.** Manage > Network > File sharing. It joins the saved network, or offers Manage > Network > Wi-Fi. The screen shows a QR
code, the address and an 8-character code. On the phone or computer, drop files on the page. Each shows where it will go
before anything is sent. B ends it, the radio goes off, and the new games are in the menu.

**Who can write to the card**

- Nothing listens until someone opens the screen. Leaving, sleep, a lost network and power-off end it.
- The code is new each time. Five wrong tries close the door until someone presses A on the handheld.
- The server answers only on the Wi-Fi address, only to that address as its name, and refuses requests that another web page sends.
- **Its limit:** the page is not encrypted, as PaperPlane's isn't, because browsers warn about a
  handheld's own certificate. The code keeps out everyone who can't see the screen. It does not hide files or the session
  from someone recording an open network. Say so on the screen when the network has no password.

**Where the files go**

| Dropped | Goes to | If something is there |
| --- | --- | --- |
| Game | `ROMS/<system>/`, by its extension. `.zip`, `.chd`, `.iso`, `.bin` and `.cue` are looked into, then asked | Same name and size: skipped. Otherwise ask |
| Disc in several files | One folder, kept together | Ask once for the whole game |
| Port | `ROMS/Ports/`, the script and its folder together | Ask, and keep the port's own saves |
| BIOS | `ROMS/bios/`, recognised by its known name | Ask |
| Save | The folder birdOS reads for that game, in [our layout](DATA_V1.md#managed-core-ownership) | Ask each time, keep the old one as `.bird-N` |
| Save state | Refused unless birdOS wrote it, with the reason. A state from another build can be misread | |
| Music, book, film | `MEDIA/` | Ask |

**How to build it: let the stronger computer do the work.** The phone or computer opens the ZIP, sorts the files and
checks for clashes in the page itself. The handheld gets finished files and only writes them. So birdOS unpacks no
strangers' archives and needs little processor time or memory. The handheld still checks every path itself, because a page
can be faked. Small files travel many to a request, so a port with thousands of them is not one round trip each.

- One small C program in the `wifi` part, with the page inside. No framework, nothing resident.
- Every file goes to a hidden name, is synced and then renamed. A power cut leaves no half file under a real name. Leftovers go the next time
  the screen opens.
- It starts only after pending save writes have finished, and no game can run beside it.
- The index runs after each batch, so new games are there when the screen closes. Today it runs once a start, and since `e401c41f` also after PortMaster (0.54 s on C).
- WebDAV stays out at first. Finder leaves extra files behind and skips our questions about saves. Add it, without the save folders, only if people miss it.

**Passes when**, on one handheld and in the same room as PaperPlane on B: a 700 MB file is no slower than theirs, a port of
2,000 small files is faster, a cut during every kind of write loses nothing old, and start, menu and
game times match a build without it.

**Open:** real transfer speed (never measured on either), which Wi-Fi power setting it needs, and whether
the radio can offer its own network for places without Wi-Fi. PaperPlane can't do that.

## 2. Power off in a game

**PaperPlane's.** Hold Power for a second in a game: it saves the moment, switches off, and the next start goes
straight back into the game. Its power-off timer does the same.

**Ours today.** Closing the lid freezes the game, and after 15 minutes it is saved and switched off. The next start shows
the menu, and [Recent games](RECENT_GAMES.md) (source only) gets back in with Menu, then A. A held power key is a hard cut:
only the regular background save survives.

**Written, on the branch above, tested on a computer.** What it does is in its RECENT_GAMES page. Three differences from this plan:
a tap still sleeps at once and holding one more second switches off, so nobody has to learn a new press;
**any** button during the start stays in the menu; there is no picture behind it. [MinUI](https://github.com/ProClifo/MinUI-Auto) has
used the same one-second hold and the same go-on-at-start for years, which is why we trust the gesture.

**The plan it came from:**

1. Hold Power: screen dark at once, then save, then off. The person never watches it save.
2. The next start draws the menu as always, with that game already **chosen**. This is the existing
   [pending launch](../ACTIVE_PATH.md), so it starts when storage is ready. B cancels it, and boot waits for nothing.
3. The game's last picture could stand behind it. Only if measured free.
4. A setting: go back into the game, or stay in the menu.

A failed save must still refuse the power-off, as [Shutdown does](RETURN_PATH.md#saving-behind-the-menu). First check when the power chip cuts by
itself, because that is the time we have. DS and ports have no resume point in birdOS yet. PSP has one [since 2026-12-23](RECENT_GAMES.md#psp-games-go-on-too), in the source.
[Deep sleep](DEEP_SLEEP.md) makes this rarer, not unnecessary.

## 3. Box art

**PaperPlane's.** A scraper on the handheld fetches art, clips, ratings and texts from ScreenScraper. It needs
an account there, and it has a daily limit. A helper with FFmpeg's decoders draws them.

**Built since, and simpler: [the scraper app](SCRAPER.md).** It needs no account and no phone, and stores finished
pixels for the menu. In no build yet. The plan it replaced:

**On top of the transfer page:** "Get box art" lets the phone fetch the pictures, shrink them to the
exact size and send finished pixels. The handheld needs no account, no scraper and no picture decoder, which
the launcher's rules forbid anyway. One file for each system holds all its pictures, so the menu does one
short read after the highlight rests, never while it moves.

- Source: libretro's thumbnails need no account. Their host lets a page read a file (checked with one
  request to `raw.githubusercontent.com`). 95 of 100 games on the project's own list [match](SCRAPER.md#matching).
- Pictures are fetched by the person's own device and never shipped by us.
- **How it looks is dani's decision.** The menu has no place for pictures today, and themes come later. The slot theme already
  uses label files made on a computer in the same way.
- It must not cost the menu its 3.3 ms press. No picture file, no work.

Ratings and texts can use the same file later. Clips: [leave out](#leave-out).

## The browser and the file manager

dani's idea of the same day: download a port's files on the handheld itself. **The transfer page takes over most of
that job**, since the phone's own browser already opens itch.io, signs in and pays, and the page puts the ZIP in the right
place. What is left for a browser on the handheld is the person without a phone or computer at hand.

So: transfer first, files second, browser third. The [browser](../apps/browser/README.md) is WPE WebKit with a layer of our own instead of
Cog, as an optional app that loads nothing until it is opened. It passes
if it downloads one port from itch.io with only the buttons, stays inside 1 GB and hands the ZIP to the
same sorting rules. PaperPlane has a file manager, but no browser.

## Everything they offer

**Theirs** is from source. **Ours** says where it stands: *installed*, *source* (on `main`, not on a unit), *app* (its own
package on `main`, in no build) or *none*.

| Feature | PaperPlane | birdOS | Verdict |
| --- | --- | --- | --- |
| File transfer | Web page and WebDAV | *App:* [a web page and WebDAV](TRANSFER.md), sorts what arrives. *Installed:* L2+R2 at power-on shows the card over USB | Level once in a build |
| Resume after power-off | Straight into the game | *Source:* straight into the game, RetroArch and [PSP](RECENT_GAMES.md#psp-games-go-on-too) | **Ours is better:** checked, and a newer save is never undone |
| Box art, texts, ratings | Scraper with an account | *App:* [scraper](SCRAPER.md) without an account | **Ours is better** once in a build |
| Updates | Two systems on the card, from a file or online, falls back by itself | *Installed:* signed file, go back, repair | Theirs is ahead online. **4** |
| File manager | Yes | *App:* [Files](TRANSFER.md) | Level once in a build |
| Button shortcuts | Ten, changeable in Settings | Fixed. *App:* eleven, changeable, with swap and reset | **6** |
| Timers for screen, sleep, power-off | In Settings | *Installed:* fixed 15 minutes, dimming on or off. *Source:* auto sleep (on in release builds), switch-off time, go on or not | **6** |
| Clock and time zone | Yes, set over the network | *App:* [clock, alarm, timer](../apps/clock/README.md) | Level once in a build |
| Recent games | 20, each with its last picture | *Source:* up to 36, drawn from memory, no picture | Pictures after 3 |
| Save sync | Syncthing, paused in games | *Apps:* [Syncthing, RomM, own cloud](SYNC.md), backup to a second card. *Source:* Import saves from muOS, Knulli and ROCKNIX | **Ours is better** once in a build |
| Achievements | Built into its RetroArch, no screen of its own | None offered | **9.** An app that also works [without Wi-Fi](ACHIEVEMENTS.md). Written, in no build |
| Languages | English, Spanish, Portuguese, Chinese | English. *Source:* [Spanish and Brazilian Portuguese](MENU.md#languages) for the menu | Level but for Chinese and the screens outside the menu |
| Wi-Fi | Join, forget, stays on | *Installed:* join. *Source:* forget and hidden networks | Level. Ours off in games stays |
| Bluetooth pads and headphones | Yes | *Installed*, no pad paired from the screen yet | Prove ours |
| HDMI with sound | Yes | *Source*, never on a TV | Prove ours |
| PortMaster | One press installs the newest | *Installed:* a pinned version that updates itself | Level, [see below](#checked-and-left) |
| Sleep | Real suspend | *Installed:* software standby, 262 ms to a lit screen on C | [Deep sleep](DEEP_SLEEP.md) is designed |
| Themes | Five, a theme kit, changed on the handheld | One look. Slot theme as its own build | Later, by dani's rule: chosen on the page, no switching at run time. A theme kit is worth taking |
| Search in long lists | L2/R2 jump a letter | Paging. *Source:* L2/R2, both ways | Level |
| Logs | A switch and a folder | *Installed:* Problem report, one file without private names | **Ours is better** |
| Input test | Yes | *Installed*, with sticks and rumble | Level |
| Systems | 24, and ports | 52 folders, and ports. DS, Saturn, arcade, Neo Geo, computers. *Source:* [Super Game Boy and Supervision](#two-more-systems) | **Ours is better** |
| Music, films, books | None | *Installed* | **Ours is better** |
| Favorites | None found | *Installed* | **Ours is better** |
| Choosing what is on the card | One image for each device | Configurator, download still off | **Ours, once it opens** |
| Saves after a power cut | RetroArch writes changed ones each minute | *Installed:* checked, replaced whole, older kept | **Ours goes further.** Neither was cut off mid-write side by side |
| Power modes | None found | *Installed* | **Ours is better** |

## What ROCKNIX, Knulli and muOS offer beyond both

Read on 2026-12-23 from their own pages ([Knulli](https://knulli.org/play/game-settings/),
[ROCKNIX](https://rocknix.org/), muOS [Goose](https://muos.dev/release/archive/goose) and
[Jacaranda](https://muos.dev/release/current/2601_0)), none of it tried. What they have and birdOS has no owner for, most useful first:

| # | Feature | Who | For birdOS |
| ---: | --- | --- | --- |
| 1 | **Picture for each system:** shape, whole steps, smoothing | Knulli, ROCKNIX | **Written:** the [Game picture app](../apps/picture/README.md), in no build |
| 2 | **Save and switch off at an empty battery** | Onion | Next, after [B32](HANDHELD_CHECKS.md). See [below](#still-open) |
| 3 | **Backup to a second card** | muOS | **Written:** the [Backup app](../apps/backup/README.md), saves and states, also after each game, in no build |
| | **Games on a second card** | All three | **Written:** [SECOND_CARD](SECOND_CARD.md), in no build. PaperPlane has nothing for it |
| 4 | **Warmer colours in the evening** | muOS colour filters | A row, if the display engine can do it by itself. Its colour registers need a read on a handheld first. Never a filter drawn over each frame |
| 5 | **A game by chance, own collections** | muOS, Knulli | One row in Favorites, and folders of favorites. Wait until someone asks |
| 6 | **A and B swapped for each system** | muOS control schemes | RetroArch's own menu can do it and keep it. A row in Shortcuts if people look for it there |
| 7 | **Network play** | ROCKNIX | **Written:** [Play > Together](NETPLAY.md), a direct link between two handhelds, in no build. Wi-Fi is on only during a session |
| 8 | **Screen filters, bezels** | All three | A filter starts games through the slow path and costs every frame. Leave out until our own player draws |

Level or ours already: playtime, achievements, Syncthing, Tailscale, scraping, a terminal, stick test, recent games, power modes, HDMI and Bluetooth.
All three put back the last game at the start in some form. Knulli warns that it starts games that have no
saved moment from the beginning. Ours then stays in the menu.

## Still open

- **Save and switch off before the battery is empty.** [Onion](https://onionui.github.io/docs/4.1/features) does it below 4%. We only warn, and
  a dead battery costs what came after the last background save. The held-button path does all of it already, so
  `bird-powerstate` only has to call it. It needs the real end of our gauge first ([B32](HANDHELD_CHECKS.md)): a number that is wrong by a few percent would end games too soon.
- **Chinese.** The menu now speaks [Spanish and Brazilian Portuguese](MENU.md#languages). Chinese characters need at least 12 by 12 dots, so it takes
  a second way to draw text, a font with a fitting license, and someone who reads it to check the words.
- **Languages outside the menu:** Wi-Fi, updates, messages and the apps speak English only.
- **Updates over Wi-Fi.** Ours are signed files that Manage > Software > Updates already checks. Fetching one needs a public place to
  fetch from, and nothing is published yet. It belongs to [the updater](ONE_BUILD_UPDATE.md).

### Checked and left

- **The newest PortMaster (2026-12-23).** The build brings 2026.07.28. PortMaster itself then offers the newest of its beta
  channel, today 2026.12.16, so nobody waits for a build. A new pin would [lock ports on cards that have the old one](ONE_BUILD_UPDATE.md).
  That update would have made every start of a port slower here: its new `device_info.txt` looks at the whole system.
  Our `control.txt` now knows its answers too, tried with the new PortMaster's own code on a computer. The handheld check is [B36](HANDHELD_CHECKS.md).

### Two more systems

Written on 2026-12-23, in no build. Neither costs anything until its game starts: the menu's table only holds folders with games.

- **Watara Supervision**, folder `SUPERVISION`: [Potator](https://github.com/libretro/potator), 80 KB, an optional part. A plain game could make
  the original write past its memory, and a damaged state could hang it. [Our patch](../tools/system/potator-bounds.patch) stops both, and
  [check-potator.c](../tools/system/check-potator.c) proves it with a game of our own in every core build. Its processor code is free for
  non-commercial use only, like fMSX and others here.
- **Super Game Boy borders**, folder `SGB`: put the Game Boy games there that should have them. mGBA plays that folder as a Super Game Boy.
  Everything in `GB` and `GBC` stays with Gambatte, because mGBA can't read Gambatte's states. On a computer, the real mGBA drew 256 by 224
  with the border for a cartridge of our own, also when the game is made for Game Boy Color too. mGBA alone shows no border for those, so
  the first start [writes the two settings](../tools/system/bird-session.h) for this folder, and what a person changes later stays. A bordered game is
  drawn two times its size instead of three. Games in folders inside `SGB` get mGBA's own choice.

## Leave out

| Theirs | Why | Instead |
| --- | --- | --- |
| SSH with a password printed on the screen | Off until switched on, but then `root` with the fixed password `paperplane` | Our developer access needs a key and a cable |
| Screensaver and game clips | They decode films while nobody plays. That costs battery | The menu dims |
| Button sounds | Extra work and sound on every press, for no information | A theme may bring its own |
| Always-on Wi-Fi | Costs memory and battery in every game | On for the task, then off |

"Everything" is dani's word, so each row here is a proposal. A yes to any of them makes it an optional part.

## To look at on B

Not urgent and nothing to install. Ten minutes with PaperPlane:

1. File transfer: send one large game and one folder with many small files. Note both times.
2. Hold Power in a game, switch on, and film how long until the game plays.
3. Which of the 24 systems shows art, and whether scrolling stays smooth with it.
