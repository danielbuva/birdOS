# Benchmark against the other RG34XX-SP systems

**State, 2026-12-24: a plan, two tools and a [desk comparison](#where-birdos-stands-before-the-run). Nothing has been run or published,
and no card has been written.** The run waits for the release build of birdOS.
A card is written only after dani names that exact card and says go.

dani, 2026-12-24: one card and one handheld, reflashed for each system, each
filmed in slow motion, the [converter](CONVERTER.md) tested along the way, and
the four priorities covered: latency, memory, battery, storage. ROCKNIX is the
release current at the run. Outputs: the raw logs and films, a
[start graphic](#graphic) and a [Reddit write-up](CFW_BENCHMARK_POST.md).

## Where birdOS stands before the run

Desk work, 2026-12-24: web pages and our own documents, no handheld. None of it
is the benchmark. A release note or a project's own page is that project's claim.

### What the others released lately

| System | Latest found | What is new that a player would see | Source |
| --- | --- | --- | --- |
| PaperPlane | 0.1.0 (2026-12-21) is the only tagged release. Source at `574cab4` has offline achievements, a quick switcher and a fix for a flash on leaving a game. Its site shows an update screen offering 0.2.0, which is not released in the source | 0.1.0: themes, scraper with video previews, game switcher, suspend to RAM, HDMI, Bluetooth, Syncthing, Tailscale, four menu languages. RG34XX-SP is now listed as supported | [repository](https://github.com/PaperPlaneOS/paperplane), [site](https://paperplane.gg/) |
| muOS | 2606.0 Andromeda. 2612 is in development, no date | Achievements, network play, open-folder themes, Bluetooth (they call it preliminary). In 2612: achievements cached for offline play, lower clocks while asleep on the charger | [2606.0](https://muos.dev/release/current/2606_0), [2612](https://muos.dev/release/progress/2612) |
| Knulli | Scarab 20260511 | Full support for Anbernic's revised H700 models, Syncthing, RetroArch 1.22.2 | [article](https://retrohandhelds.gg/knulli-scarab-makes-one-of-the-best-handheld-firmwares-even-better/) |
| ROCKNIX | 20261202. A news site reports a 20261208 build with Linux 7.3.5 for H700, not confirmed as stable | Newer kernel, DSperate 4.3.0 for DS | [article](https://androidpctv.com/rocknix-20261208/) |
| StockOS Modification | 4.1.0 (20261129) | Offline achievements, Bluetooth headphone fix, "speeds up boot and game loading" (no numbers) | [changelog](https://newreleases.io/project/github/cbepx-me/Anbernic-H700-RG-xx-StockOS-Modification/release/20261129) |
| Anbernic stock | The update announced 2026-06-05 (the plan's image is V1.0.6, 260526) | Stability and low-battery fixes, new themes | [article](https://retrohandhelds.gg/anbernic-releases-an-update-for-its-entire-rg-xx-h700-lineup/) |
| spruceOS (an extra) | 4.7.0 (article of 2026-12-06) | Cheat downloads, ScreenScraper art, netplay app, ten more languages, experimental 3DS | [article](https://retrohandhelds.gg/spruceos-4-7-is-here-with-more-device-support-more-features-and-more-quality-updates/) |

A search also turned up [RGOS 20261216](https://github.com/RGOS-CFW/RGOS/releases/tag/20261216).
Its page could not be read, so whether it runs on this handheld is open. Check
on the day.

### Where birdOS is ahead, measured

| What | birdOS | The other | How sure |
| --- | --- | --- | --- |
| Start to a usable menu, from the chip's counter | about 500 ms on A with its trial loader (369 to Linux, n=8, plus 131, n=1). 970 on C, build 15 | PaperPlane says 1.5 to 1.6 s on RG SP and RG34XX to its menu's first frame | **Ours is a menu in screen memory, not yet light.** Only the film can compare |
| Press to picture, light systems | 22.9 ms Mega Drive, 23.1 SNES (B, build 12, n=20 and 11) | PaperPlane 60.8 and 63.5 | Both measured on B, [same kind of scene](PAPERPLANE_GAMES.md#press-to-picture) |
| Press to picture, Crazy Taxi | 44.0 ms | PaperPlane 119.9 | the same |
| Second start of a Game Boy game | 185 ms to sound, 242 to picture (A, build 15, n=3, [study](GAME_LAUNCH.md)) | PaperPlane says 0.2 s | About level. Their end point is not defined |
| What it plays and holds | 52 system folders, DS, Saturn, arcade, music, films, books | PaperPlane 24, no media | From source. Many of ours never tried on a handheld |

BaseOS states 1.7 s from power-on to starting its frontend, with no menu yet on
screen ([compared](BASEOS_BOOT.md)).

### Where someone else is still better

| What | Theirs | birdOS |
| --- | --- | --- |
| Can be downloaded | All of them | No public image yet ([alpha list](ALPHA.md#what-blocks-each-release)) |
| N64 speed, press to picture in N64 | PaperPlane: F-Zero X 99.7 to 99.9% speed, 55 ms | 56 to 57% on `main`, 140 ms (build 12). Owner: the gaming thread |
| First game right after power-on | PaperPlane 758 to 841 ms from A to picture (B, n=4) | Game Boy 1087 ms with nothing read ahead (A, build 15, n=3; another unit, so only a pointer). Owners: first game and boot threads |
| Memory in use at the menu | PaperPlane 56 MB | 120 MB, much of it a choice of 2 MB pages ([why](PAPERPLANE_BOOT.md)). A player doesn't see it |

### The gaps nobody is working on

Ranked by how much a player would notice. "Nobody" means no thread that was
working or waiting for review on 2026-12-24 had it as its subject.

| # | Gap | What the player sees | What would move it |
| ---: | --- | --- | --- |
| 1 | **The revised screen, and 512 MB or 1 GB models** | Probably a black screen on the revised panel, and LPDDR3 has never been run. Knulli says it supports the revised models | Panel choice at setup is [written and tested without the hardware](UNIT_SETUP.md), off until a unit has shown it. 1 GB and 512 MB start in the emulator. Proof needs such a unit |
| 2 | **A closed lid after 15 minutes** | birdOS switches off, so opening it is a full start and a game load. PaperPlane says it suspends to RAM. (Latest source goes back into the game; installed builds show the menu) | [Deep sleep](DEEP_SLEEP.md) is written, host-tested only, and waits for dani at B |
| 3 | **Battery life** | No number in hours, ours or measured for anyone else. A player asks this first | The plan's [battery runs](#extras), which need a handheld unplugged for hours |
| 4 | **TV output** | None in any build. The others offer HDMI | Written: the picture and sound move to the TV and back, also in a game. Run only in an emulated handheld, off in every build. Needs a TV for the [checks](HDMI.md#on-a-handheld) |
| 5 | **Joining Wi-Fi** | Barely tested, on very few networks, and box art, ports and updates all need it | [Checks](WIFI.md) on a handheld with a few routers, hidden and open ones too |

Smaller, also with no owner: cheat downloads (spruceOS), a picture in the
switcher between games (PaperPlane; ours shows a name and is [off](GAME_SWITCH.md)),
and Chinese.

## Systems

Full systems, each a fresh flash of its official image. A converted card could
be slower or faster than what people download. The versions are what was current
on 2026-12-24. **Pin again on the day**, and write down file name and SHA-256.

| Order | System | Version found | Where |
| ---: | --- | --- | --- |
| 1 | birdOS | the release build | ours |
| 2 | Anbernic stock | V1.0.6 (260526), 16 GB English image | [anbernic.com](https://anbernic.com/pages/system-update) |
| 3 | StockOS Modification | 20261129 (v4.1.0), RG34XXSP base image | [releases](https://github.com/cbepx-me/Anbernic-H700-RG-xx-StockOS-Modification/releases) |
| 4 | muOS | 2606.0 Andromeda, RG34XX-SP image name not confirmed | [muos.dev](https://muos.dev/release/current/2606_0) |
| 5 | Knulli | Scarab 20260511, `knulli-h700-rg34xx-sp-scarab-20260511.img.gz` | [knulli-linux](https://github.com/knulli-cfw/knulli-linux/releases) |
| 6 | ROCKNIX | 20261202, H700 DDR4 image | [releases](https://github.com/ROCKNIX/distribution/releases) |
| 7 | BaseOS + NextUI | BaseOS 1.7.2, `baseos-rg34xxsp-…img.zip`; NextUI as current on the day | [releases](https://github.com/pvaibhav/BaseOS/releases/latest) |
| 8 | PaperPlane | latest release on the day (0.1.0 [measured on B](PAPERPLANE_BOOT.md#measured-on-b-2026-12-22)) | [releases](https://github.com/PaperPlaneOS/paperplane/releases) |

MinUI and NextUI on top of stock are extras. birdOS goes first, so the filming
sheet is rehearsed on the system we know.

### BaseOS is filmed with NextUI

[BaseOS](https://github.com/pvaibhav/BaseOS) lists the RG34XX-SP and has no menu
of its own, so it needs a frontend. **Film it with NextUI**, the current official
release, on the one card: it runs there without workarounds and covers the
consoles in our tests. Slot covers only the Game Boy family, so it can't be
compared. plorpOS and spruceOS also support the handheld and are extras. Label
it "BaseOS + NextUI" everywhere, with both versions.

- Its 1.7 s (v1.7.2, the README) runs from power-on to **starting** the
  frontend. Our `start` ends at the complete menu, so the two don't compare.
- It uses Anbernic's kernel with its own bootloader. Read 26H as on stock.
- It offers SSH and USB adb, so it can give [its own marks](#marks-each-run-collects).
- The converter has no rows for it or for NextUI. The converter leg may not
  recognize the card, which is a result.

## The unit and the card

- **Handheld A, with a benchmark card.** B runs birdOS for the optimizer since
  2026-12-24. C is an ordinary test unit again and starts about 80 ms slower. A's own
  card is set aside. No other work may use A during the run.
- **One card for every system**, its brand and size written down. A card reader
  other than the Mac's built-in slot, or eject "blue" first.
- Before each system: the same charge (50 to 70%), unplugged for films, room
  temperature, HDMI and headphones out.

### The power button's hold time is kept in the chip

The power chip switches on only after the button has been held for the time in
its register 26H, and [birdOS sets 128 ms](POWER_KEY.md). The value stays in the
chip when another system runs. The factory default is 1 s, and Anbernic's Linux
once wrote 512 ms at every start. Left alone, the order of the flashes would
decide the result by up to 872 ms.

1. After flashing a system, hold power for 16 s with the unit off. The datasheet
   says this resets the chip. **Not tried yet:** check it once with the reader.
2. Let the system start and shut down once, so it writes what it writes.
3. Read 26H with [pmic-read](../tools/bench/pmic-read.c), which only reads. It
   needs a shell on that system. Without one, record "not read".
4. Publish both numbers: **from the press**, which is what the person gets, and
   **less the hold**, which is what the system itself does.

## What is measured

### Core, from one film per try

Every system on its own defaults. Wi-Fi off. Volume 0, so the only sounds are
the buttons. Brightness at each system's middle step, and written down. One take
gives all of these:

| Name in the log | From | To |
| --- | --- | --- |
| `start_light` | power button pressed | the power light on |
| `start_first_picture` | power button pressed | first picture that isn't one flat color |
| `start` | power button pressed | the menu complete on the panel |
| `start_usable` | power button pressed | the menu reacts: tap down on the D-pad as soon as it shows |
| `game_first` | A on the game | the game's own first picture, not black or a loading screen |
| `back` | exit keys | the menu complete |
| `game_again` | A on the same game | as `game_first` |
| `off` | the confirming press | screen dark |

**10 takes per system**, each from fully off for at least 30 s. Publish median,
lowest, highest and n. A failed take is listed with its reason, not dropped.

The launch test game must be freely licensed, so that films of it can be shown
and anyone can repeat it. Tobu Tobu Girl (Game Boy) is a candidate. Check its
license when pinning.

### Extras

| Part | What | Needs |
| --- | --- | --- |
| Button delay | 20 presses of a jump in one scene: click to first changed picture | a film |
| Memory | `MemTotal` less `MemAvailable`, and PSS of all processes, at the menu 90 s after start and in each game | a shell |
| Storage | size of the download, bytes in use on the card after first start (the converter's backup reports it), free space left | the Mac |
| Emulators | speed, pictures a second, sound breaks, start time, memory in the four scenes below | a shell, the recorder |
| Battery | runs of 3 h from 70%, unplugged, same measured brightness, volume 0: menu idle, and one game's demo loop | about 7 h of handheld time per system |
| birdOS against its earlier builds | from [our logs](#birdos-against-its-own-past) | nothing new |

Battery is only ever a real run, never derived from processor use. Read the
charge left with one reader for all systems: after each run, start the benchmark
card's birdOS reference, rest 5 minutes and read the gauge. Or keep a USB power
meter on the recharge and compare the energy put back.

### Emulators

The same games on every system, default emulator and settings, all started from
power-on with presses timed by the game's own clock, because saved positions
don't load in another emulator. Three runs each, below 45 °C at the start, the
first run after an install left out (empty shader caches).

| Kind | Scene |
| --- | --- |
| Light | V-Rally 3 (GBA) and one scrolling SNES game. Everyone holds full speed, so compare delay, battery and memory |
| N64 | F-Zero X, start with 30 cars, 15 s. Super Mario 64 castle grounds as the easy one |
| PSP | WipEout Pulse, first race, accelerator held, 30 s |
| Dreamcast | Soulcalibur, first fight, 60 s, and its intro for sound while loading |

- **Pictures a second is not game speed.** RetroArch: sound samples the core
  made per second against its rate (not Mario Kart 64, which changes it). Others:
  the race clock against real time.
- Write down frame skip, resolution and CPU and GPU clocks beside each result.
  Defaults differ: PaperPlane runs 1512 MHz, birdOS 1416.
- A sound break is 2 ms or more of one unchanging value with audible sound beside
  it, counted from a recording by cable from the headphone jack.
- **Recorder.** For RetroArch, [run.c](../tools/a53/gaming-trial) preloaded
  (build 32-bit too; it sees ALSA only). For standalone emulators only pictures
  and presses (an EGL hook). A small static program presses the pad and samples
  PSS, CPU, clocks and temperature. No Python on a foreign card. Where no shell
  or no recorder works, use the film and say so. Check each emulator with and
  without the recorder by the game's clock in a film. **The static program is not
  written yet.**

## The run

### Per system

| Step | Where | dani | Waiting |
| --- | --- | ---: | ---: |
| 1. Flash the official image | Mac | 3 min | 5 min |
| 2. Reset the chip, first start, setup, shut down | handheld | 5 min | 3 min |
| 3. Copy the test games | Mac | 2 min | 2 min |
| 4. Second start, check settings, read 26H, [collect its own marks](#marks-each-run-collects), shut down | handheld | 5 min | |
| 5. **Film 10 takes** | handheld | 15 min | |
| **Core** | | **about 30 to 35 min** | 10 min |
| 6. [Converter leg](#converter-leg) (not birdOS) | both | 10 min | 7 to 13 min |
| 7. Button delay and memory | handheld | 10 min | |
| 8. Emulators | handheld | 10 min | about 45 min |
| 9. Battery | handheld | 5 min | about 7 h |

All minutes are estimates, none timed. **Core for all eight: about 4.5 hours of
dani's time**, one long evening. Flash the next system while the last film is
being copied off the phone. Battery runs go last, on days of their own.

### Marks each run collects

At step 4, over the system's shell, saved as raw files beside the films:

- The kernel log and `/proc/uptime`.
- The chip's counter against the kernel's clock, with the probe
  `bird-bench.py --clock` uses. That gives the time before Linux.
- The loader's own stage marks, where it leaves any in the device tree.
- When the menu says it is up, in the system's own log.

birdOS gives all of them through `bird-bench.py boot --clock`. PaperPlane gave
the loader's list and its menu's marks on B. For the others, take what is there.
No shell means no thin bar.

### Converter leg

Agreed with the converter's thread. After the films, on the same card:

1. Add the seed: three GB, GBA or SNES games, one in a subfolder; an in-game save
   in each (not only a save state); one favorite; one collection where the system
   has them; one song; one screenshot; one file in an unknown folder.
2. Write down the release, its SHA-256, the core that ran each game, and the
   names of favorite and collection. Shut down from the system's own menu: an
   open ext4 journal is backed up but not converted.
3. `look`, `convert`, start birdOS, shut down, `look`,
   `back -report`, as in [the commands](CONVERTER.md#a-real-card-on-a-mac).
   Compare before the card returns to the handheld.
4. Start the old system and load its save.

**Pass:** every seeded file is on birdOS or named in `BACKUP.txt` with a reason;
the game opens on birdOS with its save where the core matches; favorite and song
are there; the compare after going back shows no difference; the old system
starts and loads. StockOS Modification has no rows of its own and PaperPlane's
come from documentation, so either may fail to be recognized. That is a result.

## Filming sheet

Set once, then don't touch until that system is done:

- [ ] Phone on a tripod. Handheld taped to the table. Neither moves.
- [ ] 240 frames a second, 1080p. Exposure and focus locked. One steady lamp,
      no daylight. Quiet room: the click marks the press.
- [ ] Frame the screen, the power light and the buttons.
- [ ] A card in the picture for a second: system, version, unit, date.
- [ ] Press firmly with the pad of one finger, and lift.

Each take, from off for 30 s:

1. Power button (the hold time you read, then let go).
2. When the menu shows, D-pad down once, then up.
3. A on the test game. Wait for its picture, then 2 s.
4. Exit keys. Wait for the menu, 2 s.
5. A on the same game. Picture, 2 s. Exit.
6. Power off from the menu. Wait until the light is out, 2 s.

Send the **original** files (AirDrop with "All Photos Data"). The edited export
that plays slowly is 60 frames a second and needs `--slow 4`.

## Reading a film

[tools/bench/film.py](../tools/bench/film.py) finds the events. A spec names the
patch of the picture to watch and what must happen there:

```sh
python3 tools/bench/film.py sheet film.mov --from 2 --to 5 -o sheet.jpg
python3 tools/bench/film.py clicks film.mov
python3 tools/bench/film.py read film.mov spec.json --log runs.jsonl
```

Event kinds: `click` (button sound), `red` and `green` (the light), `picture`
(not one flat color), `lit`, `dark`, `match` (looks like the frame at `ref`) and
`change`. `"at": seconds` sets a time by hand. `"anchor"` is a patch of the
handheld's body: a result is marked `moved` when it shifted.
[Example](../tools/bench/specs/paperplane-img0006.json).

### Checked on the PaperPlane film

`IMG_0006.MOV`, 240 frames a second, PaperPlane 0.1.0 on B, held by hand:

| What | Script | Before, [by eye](PAPERPLANE_BOOT.md#measured-on-b-2026-12-22) |
| --- | ---: | --- |
| Red light to first picture | 1001 ms | 0.95 and 1.0 s |
| Red light to the full menu | 1377 ms, **about 0.09 s late** (1.29 s by stepping frames) | 1.25 and 1.3 s |
| A on a game to its picture | 840 ms | 758 to 841 ms, n=4 |
| Confirm to dark | 951 ms | 0.90 and 0.95 s |

- The late menu comes from matching a picture while the handheld was being
  lifted. Hence the tripod and the tape.
- The clicks of A were found. A soft press (the exit keys) made no usable click,
  so `back` needs its press set by hand, or a harder press.
- One film, one system. A click is when the sound arrives, not when the contact
  closes. Treat differences under 20 ms as none.

## Raw log

One JSON object per line, one line per measure and try:

```json
{"system": "muOS", "version": "2606.0", "image_sha256": "…", "unit": "A",
 "game": "tobu", "settings": "defaults, Wi-Fi off", "metric": "game_first",
 "value": 812, "of": "ms", "method": "film IMG_0101.MOV", "date": "2027-01-05"}
```

No personal data: no Wi-Fi names, serial numbers, account names or paths under a
home folder. Check films for faces, rooms and notifications before publishing.

## Graphic

**One picture, made after every system has been run**, with all of them next to
each other: same handheld, same method, one time scale. dani, 2026-12-24. No
graphic is made from older logs.

[tools/bench/chart.py](../tools/bench/chart.py) draws it from the run log,
shortest first, light or `--dark`:

```sh
python3 tools/bench/chart.py runs.jsonl --dark --png -o start.svg
```

It refuses a second handheld, and a system with no filmed start.

### The stages each run collects

| Part of the bar | From the run | Systems |
| --- | --- | --- |
| Button hold | `hold`, register 26H [as read](#the-power-buttons-hold-time-is-kept-in-the-chip) | those with a shell. Else it stays inside the next part |
| To the power light | `start_light` | all |
| Light to first picture | `start_first_picture` | all |
| First picture to menu | `start` | all |

Each system's software switches the light on at its own moment, so the line
between the first two parts is not the same event everywhere. The totals are.

**A finer split, where a system allows it.** A second thin bar under its film
bar, on the same scale, holds its own marks from the chip's reset to the menu in
memory (`start.stage.*`: `first_stage`, `uboot`, `kernel_read`, `initramfs`,
`dtb_early`, `before_linux`, `linux`, `menu`). Only what was measured there:
time that can't be split is `before_linux`. It starts at a different moment from
the film bar, so it is never added to it or ranked.

## birdOS against its own past

Measured, warm restarts, medians. Units differ, so compare within a unit.

| | Build 10 | Build 12, C | Build 13, C | Build 15, C |
| --- | ---: | ---: | ---: | ---: |
| Counter to menu in memory, ms | 1071 | 1056 | 1067 | 970 |
| Kernel time to storage ready, ms | | 555 | 550 | 421 |
| Kernel time to applications ready, ms | 1560 | about 1564 | 1530 | 815 |

From [BASELINE](BASELINE.md), [boot logs](../kernel/boot-logs/README.md) and
[BOOT_STAGES](BOOT_STAGES.md#what-build-15-brought). Add the release build.

## What makes it unfair, and what we do

| Problem | What we do |
| --- | --- |
| We test our own system | Publish raw films, specs, logs, the scripts, versions and settings, so anyone can read them again. Show every place birdOS loses |
| We know our system and not theirs | Defaults only. Send each team its numbers and settings before publishing, and give them a week to point out a mistake |
| birdOS was built for this unit and tested on it | Say so |
| The power button's hold | [Both numbers](#the-power-buttons-hold-time-is-kept-in-the-chip) |
| Menus differ in how much they load | "Complete" and "reacts to a press" are both measured |
| Defaults differ (clocks, frame skip, scaling) | Written beside each result |
| One unit, one card | Say so. Other units differ by up to about 80 ms at the start |
| A system updates the next day | Versions and date on every graphic |

## Names, logos and films

Not legal advice. Pages read on 2026-12-24:

| Project | What it says | So |
| --- | --- | --- |
| [MustardOS terms](https://muos.dev/docs/tou) | Names and logos must not suggest a build or product is official. Accurate statements are allowed | Use the name in text |
| [Knulli](https://knulli.org/faq/knulli/) | The KNULLI brand is CC BY-NC-SA 4.0, non-commercial | No logo. Nothing sold |
| [ROCKNIX](https://github.com/ROCKNIX/distribution) | Project is CC BY-NC-SA, sources GPLv2 and others; attribution without implying endorsement | Name in text, non-commercial |
| [Batocera](https://wiki.batocera.org/license) | Cannot be tied to commercial activity | Same |
| Anbernic | Its site's [terms](https://anbernic.com/policies/terms-of-service) say nothing on names or benchmarks. Its separate IP page was not read. ANBERNIC is a registered trademark | Name in text |
| PaperPlane | Code GPL-3.0-or-later. No terms for the name were found; its repository page was not read | Name in text; ask them |

No logos in our graphics. Films show each system's own screens of our handheld
for the purpose of comparing them. No page read forbids publishing measurements.
Nothing about ROMs is published.

## Still to do

- Write the static recorder for foreign cards, and check which systems give a
  shell (PaperPlane does; muOS, Knulli and ROCKNIX are expected to; stock is
  unknown).
- Try the 16 s chip reset once with `pmic-read`.
- The converter on a real card: its speed and password prompt are untested.
- Pin the test game and check its license.
