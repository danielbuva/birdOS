# Achievements without Wi-Fi

RetroAchievements that are earned with Wi-Fi off, kept on the card, and handed in by
themselves the next time the handheld is online. An [app](APPS.md), not preinstalled, with a row under **Play**.

State, 2026-12-23: **in no build and on no handheld.** The [emulator patches](#what-the-emulators-need)
are in the build recipe, for the build after 16. The whole RetroArch and the whole PPSSPP earned achievements in a
small game of our own on a computer, and the app handed them in to a made-up site. The real site was never asked.

rcheevos, RetroAchievements' own library, decides what an achievement is and which game a file is. We don't touch
its rules. The card, the handing in and the screens are ours.

With several [players](PLAYERS.md) the account is the first player's, and nobody else earns anything.

## What counts, and what can't

| | |
| --- | --- |
| Casual (softcore) unlocks | Count, with the time they were earned, if handed in **within 14 days**. Later ones count from the day they were handed in. That limit is the site's |
| Hardcore | Never. The site takes it only from approved emulators, live |
| Leaderboards, time played, "now playing" | Never. They need a connection while playing |
| An unlock whose time is unknown, because the clock was lost | Counts, from the day it was handed in. We send no time rather than a guess |
| Achievements the site withdrew meanwhile | Gone. The app says so |

**We say who we are.** Unlocks go in under the name of the emulator that earned them with `birdOS-Offline/0.1` behind
it. The site knows a list of offline clients and birdOS is not on it, so until it is, the account may show the
site's notice about an unknown client. Asking to be listed is the owner's to do before any release.

## Who does this already

Sources read on 2026-12-23.

| | How | What we took |
| --- | --- | --- |
| [RAOfflineProxy](https://github.com/misantronic/RAOfflineProxy) (GPL-3.0; muOS, Knulli, ROCKNIX, Onion, Allium) | A program beside the emulator that pretends to be the site | The idea and its rules: casual only, 14 days, one request at a time, its own name in the client name. No code |
| muOS Pickles, melonDS on Android | In the emulator, casual only | The set must be on the card first |
| RetroArch itself | Tries again only while the game stays open. Leaving loses it | Why this is needed. Its authors want the newest list and see local files as a cheating risk, so hardcore stays out |
| The site ([RAWeb](https://github.com/RetroAchievements/RAWeb) `82569f3`) | `o`, seconds since the unlock, at most 14 days, covered by the checksum | The rules above |

**Why no proxy:** it is one more program and one more network round trip for each start, it stays in memory beside the
game, and it dies with the game at the exit chord. A few hundred lines inside the emulator do the same.

## How it works

```text
online    app      signs in, hashes games, fetches lists       -> card
playing   emulator rcheevos asks, the card answers             -> queue
online    app      hands the queue in                          -> site
```

- **The emulator never touches the network**, and never sees the account's token. rcheevos asks its four questions
  (who, which list, what is unlocked, this was unlocked) and [bird-cheevos.h](../apps/achievements/emulator/bird-cheevos.h)
  answers from files, on a thread that lives only for the answer. The game's own thread reads nothing.
- **No game is hashed at its start.** RetroArch would read a whole ROM there, PPSSPP up to 64 MB with the game waiting. The
  app does it once per file, when online.
- **A game needs its list first.** A game without one says so once and goes on a wish list. The app fetches lists for the wish list,
  Recent and Favorites by itself, and for all games when asked. A list is renewed after a day, if the game was played.
- **Handing in needs no visit to the app**: it is an [`on online` hook](APPS.md#hooks) that runs only while the file `queue` exists.
- **Time.** Within one start of the handheld its running time is exact, whatever the clock did. After a restart the clock is used
  only if it lies between the last visit to the site and the site's own time now.

### On the card

In the app's `HOME`, on ext4. Only the app replaces files, each as a new one, synced, then renamed.

| File | Holds |
| --- | --- |
| `account` | Name and token, mode 0600. The password is sent once and never kept |
| `on` | Name and points. Without it the emulators behave as if there were no app |
| `games` | Path, size, date, hash, game number, achievements, day of the list |
| `sets/HASH.json`, `done/GAME` | The site's list as it came, and what is unlocked there |
| `queue` | One line for each unlock, with its own checksum. Appended and synced, never rewritten by an emulator |
| `wanted`, `visited`, `lock` | Wish list, last visit, one sync at a time |

**A power cut** can only tear the last line of `queue`. The checksum shows it, and the next line starts fresh. An unlock leaves the
queue only after the site took it and `done` is on the card. Handed in twice is fine: the site says it has it.
**Damage** costs only the lines it hit. The first `queue` with a damaged or torn line stays as `queue.damaged` when it's written anew.
**A full card**: rcheevos reports the problem and tries again while the game runs. If the game is left first, that one can be earned again.
**Another account**: unlocks stay under the name that earned them until that person signs in again.

## Which games

| | |
| --- | --- |
| Yes | Everything RetroArch plays with the memory layout the lists were made for, FBNeo's arcade folders, and PSP. CUE, GDI, CHD, ISO, CSO, ZIP |
| No | DS (DraStic is closed), the MAME folder, NAOMI and Atomiswave (lists are made with FBNeo), `.7z`, PlayStation `.pbp`, computers and PICO-8 |

Which of our cores show rcheevos all of a console's memory is [a check on a handheld](#on-a-handheld), not a promise.

## What it costs

Counted for ARM with RetroArch's rcheevos (12.3.0) and made-up lists. **Times are estimates until measured.**

| | |
| --- | --- |
| Without the app, or signed out | One failed `open()` at a game's start and 21,000 instructions of 52.6 million (RetroArch). Nothing per frame: [compared](#what-the-emulators-need) |
| Start, with it | Two small files and one thread on the game's side. The list (27 KB for 80 achievements) is read and parsed beside the running game |
| Each frame, 30 achievements of 5 conditions | 39,000 instructions |
| Each frame, 80 of 10 | 197,000 instructions, estimated at 0.15 to 0.2 ms of 16.7 |
| Each frame, 300 of 25, an extreme | About 1.5 million, estimated at 1 to 1.6 ms (counted on x86, which matched ARM within 3% on the two above) |
| Memory | 0.1 MB for 80, 0.7 MB for 300 |
| An unlock | One synced line, on the other thread |
| The app | 334 KB, nothing resident |

The cost per frame is rcheevos' own and the same online, in any emulator. A game that already misses frames gets slower with a very large
list, so N64, Dreamcast and PSP are measured first.

## Why games freeze at the start elsewhere

Players report games that stand still for up to 15 seconds at the start with achievements on, such as Final Fantasy VI and
Pokemon Unbound. Read in the sources and measured with made-up lists on a PC on 2027-01-02. We haven't seen those two
games' own lists, so that they are of this kind is a guess.

- RetroArch downloads the list on another thread but reads it on the game's own. The game stands still that long.
- An achievement that counts a collection adds up hundreds of values. rcheevos 12.0 and 12.1 compared each part with every
  earlier one, and each time walked back through the whole sum. RetroArch 1.22.0 to 1.22.2 have 12.1. Version 12.2 ended the
  walk, not the comparing.
- Turning badges off changes neither.

| Time to read a list, on a PC | rcheevos 12.1 | 12.2 to 12.5 | With our index |
| --- | --- | --- | --- |
| 80 ordinary achievements | 1 ms | 1 ms | 1 ms |
| 150, of which 30 count 250 things each | 27 s | 0.25 s | 0.012 s |
| 200, of which 60 count 500 things each | over 55 s | 3.8 s | 0.07 s |

In birdOS the list is read beside the game. With the largest list the longest wait in a frame was under 2 ms, with and without the
index. But **leaving** waits until the list is read: 3.7 s on a PC when left at once, 0.02 s with the index. So both
emulator patches add one to rcheevos: a table that finds an earlier part without looking at all of them, used from 64 parts on.

Checked: rcheevos' own tests pass with it (12.3.0, 12.5.0 and the version in PPSSPP), and 502 random lists gave
exactly the same parts in the same order as without it.

## What the emulators need

Both patches come last in the recipe's order. Compared on 2026-12-23 as whole programs, each built with and without its
patch and run under qemu. Same sources, patches and configure flags as the recipe, but Ubuntu 25.04's GCC 14 and
libraries, not our SDK, so this says nothing about our build's bytes or about time on a handheld.

| Without the app | RetroArch, gambatte | PPSSPP |
| --- | --- | --- |
| Each frame | 1,520,444 instructions, the same with and without the patch | 428,111 and 428,493 without, 428,195 and 428,059 with |
| To the first frame | 52,569,318 without, 52,590,661 with | 26.45 to 26.46 million, both |
| Files, log and saved settings | One failed `open()` more, else the same | The same saved settings |

With the app and four easy achievements a RetroArch frame costs 950 instructions more. PPSSPP's saved settings stay
untouched. The first build with our SDK still has to repeat its own checks.

- **RetroArch**: [the patch](../apps/achievements/emulator/) answers from the card, skips hashing and pictures. `bird-session.h`
  switches achievements on only when `bird_cheevos_on()`, always casual, without leaderboards, sound or account message.
  The old `retroachievements=1` setting is untouched.
- **PPSSPP**: the same. Its own setting stays off, so nothing is written into `ppsspp.ini`.

## On a handheld

| | Do | Must |
| --- | --- | --- |
| R1 | One game each of GB, SNES, PS and PSP, 10 starts without the app and 10 with it, ABBA | The same start time |
| R2 | `play-trace` in Mario Kart 64, Soulcalibur, WipEout Pulse and one SNES game, off and on, ABBA, five minutes each | No more late pictures. Note the CPU time |
| R3 | Sign in on the phone with a test account of the owner's, play with Wi-Fi off, earn one, exit chord at once | `queue` has the line. The menu is back as fast as before |
| R4 | Earn one and pull the power | The line is there after the restart |
| R5 | Turn Wi-Fi on for something else | It is handed in, with the right time on the site |
| R6 | One game for each console with a list | The first easy achievement comes. Otherwise the folder leaves the table |
| R7 | Rewind, resume points and fast-forward with it on | As before |
| R8 | A game with a very long list, such as Final Fantasy VI: start it, and leave it within two seconds | No standstill at the start, and the menu is back as fast as without the app |

## Building and testing

```sh
python3 -B tools/apps/app.py build achievements KEY OUT
./run-host-tests.sh achievements
```

The [test](../kernel/rocknix/tests/test-achievements.py) plays with the real rcheevos against a site that checks what the real one checks:
the whole way, clocks, the queue cut at every byte, kills during a hand-in, a full card, trouble with the site, two players, disc images, the screens.

## Next

1. The site lists birdOS as an offline client.
2. The checks above, then the package in the store.
3. Names and badges of what was earned, on the app's page. Pictures only while online.

Sources: [rcheevos](https://github.com/RetroAchievements/rcheevos) 12.5.0 (MIT), [libchdr](https://github.com/rtissera/libchdr) 0.3.0 (BSD).
