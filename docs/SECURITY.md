# Security review before the first version

What a bad file, a bad update, or someone on the same Wi-Fi or in Bluetooth
range could do to a handheld, its saves and a person's passwords. Reviewed
2026-12-24 on a computer: by reading, by feeding the parsers damaged input, and
with a failing test for a fault where one fits. Nothing here was tried on a
handheld. The fixes below are in build 20 and later.

One fact shapes everything: birdOS runs its programs as root. Only the web
browser, the name resolver and the clock service have accounts of their own. A
memory fault in a program that opens a stranger's file is therefore a fault in
the whole handheld.

Found something? Until the first version is out, tell the owner directly and
don't describe a working attack in this public repository.

## Fixed

Ranked by what it could have cost.

| | Fault | Who could use it | Now |
| --- | --- | --- | --- |
| 1 | RetroArch took commands from the network, without a password, while a game ran with Wi-Fi on | Anyone on the same Wi-Fi | It listens to the handheld itself only. The changed call is tested by itself. The first patch did not fit our RetroArch source and was repaired the same day; the build has to show the port closed |
| 2 | In file sharing, recorded requests worked again once enough new pages had pushed the old page out | Someone recording the same Wi-Fi | A page is never forgotten. The 257th needs a new code |
| 3 | In file sharing, a dropped upload could still write into the file that followed it | A person with the code, or bad luck | An upload loses its file the moment it is dropped |
| 4 | Sync sent a password unencrypted to an internet address without asking | Anyone on the way | It always asks, unless the name is one of a home network |
| 5 | A damaged ZIP beside a good update hid the good one | A bad file on the card | The bad one is named, the good one is offered |
| 6 | A damaged memory card or PSX save could stop a sync or use too much memory | A bad file from a sync partner | Sizes are checked before use |
| 7 | The handheld told everyone on the Wi-Fi its name | Anyone on the same Wi-Fi | It asks for names and never answers |
| 8 | The book reader trusted its own notes, also when they came along with somebody else's book | A shared book folder | Notes, settings and reading history are read as data. A dictionary's helper can only change text. The changed files are tested, the full reader is not built yet |
| 9 | Two small ones: unset text for a damaged disc in Achievements, and a damaged ZIP in Files | A bad file | Both refuse the file |
| 10 | A strange skin could freeze Warbler's player for hours | A bad file | Read line by line, and stopped after 30 seconds |
| 11 | A damaged theme could stop the converter on a computer with an error that said nothing | A bad file | That part is skipped |

## Open

| | What | Why it is open | Next |
| --- | --- | --- | --- |
| 1 | Known fixes in others' code that we don't have yet: wlroots, FFmpeg, mpv, Buildroot's OpenSSL, OpenSSH, GnuTLS, Expat, glibc and zstd, and a Linux series that gets no more fixes | Each needs a build and its checks. The list is in [the upstream review](UPSTREAM_SECURITY_REVIEW.md) | The Buildroot, FFmpeg, wlroots, curl, libarchive and two Linux backports are on main for the build after 20, its Docker trial build passed ([what was taken](UPSTREAM_SECURITY_REVIEW.md#taken-for-the-build-after-20)). mpv, the rest of Linux and the reader's own libraries stay open |
| 2 | Emulators, players, the book reader and the guide reader open strangers' files as root | A real limit has to leave start time and game speed alone. The browser shows the way ([its box](../apps/browser/README.md)) | Start with the guide reader's page program: it needs one file in and one picture out |
| 3 | Save states and kept songs are loaded by emulators that don't expect a hostile one | Follows from 2 | Take them only from people you trust |

## Accepted

| What | Why |
| --- | --- |
| Whoever can write the card's own system folders controls the handheld | The card is the computer. Saves and games are not protected from someone holding it |
| Ports are programs and may do anything | That is what a port is. Only add ones you trust |
| Plugins, patches and hand-written settings in the book reader's own folder may be programs | That is how the reader is extended. They never come with a book. Only add ones you trust |
| An installed app is checked when it is installed, not at each start | Checking again would slow every start, and whoever can change it can change the check |
| The app list is unsigned and comes over HTTPS. Every app in it is signed | A false list can hide an app, not run one |
| Playing together rests on a four-digit code | It stops guessing, not someone who records the join, and on shared Wi-Fi the game itself has no password. Another person could take the second seat, for as long as the session is open. Use a network you trust ([who can reach it](NETPLAY.md#who-can-reach-it)) |
| Someone on the network can keep the sharing page busy | Sharing stops working, nothing is lost or read, and it is only open while its screen is |
| Pairing takes the first controller or keyboard heard while the pairing screen is open | The list then shows its name, and nothing pairs at any other time |
| The browser's pages share one box, and that box can reach the home network | One box around the whole browser, away from saves and passwords, costs far less memory than one for each page |

## What was checked

- **Our own code, read:** updates, rescue, the app store and its signatures,
  file sharing and its page, SSH, network play, all sync modules, the scraper,
  achievements, radio, guides, photos, PC streaming, Wi-Fi, Bluetooth, the
  menu's catalog, lists, settings and search, and how each game and app is
  started. No file name is run as a command.
- **Damaged input, with memory checks on:** radio lists 288,000 inputs, app
  packages 766,000, looks 8.0 million, the picture index 1.8 million, PC
  streaming 25.5 million, the menu's lists 8.2 million, languages 1.2 million,
  Wi-Fi scans 17.8 million, photos 22,000, achievements 1.8 million, PSP
  headers 80,000 and update ZIPs 65,000. No memory fault; the last found fault 5.
- **A second round, the same day:** requests to the sharing page with the code already
  accepted, 15 million; the small player's game and state files, 10 million;
  Warbler skins, 100,000; themes for the converter, 200,000. No memory fault, no
  file outside the shared folders sent or changed, and an old save always kept.
  Faults 10 and 11 came from here. Copies with a fault planted on purpose were
  run first, and the checks were sharpened until each was caught. The first
  round had no such copies.
- **Damage by the card, the C apps:** cut files, zeros, changed bytes and numbers,
  a card that can't be read, is full or loses power midway. Over 100,000 cases, with
  the memory checks on, and each also asked what was lost. The checks stay in the
  repo: `tools/damaged/apps`, a few of each in `test-damaged-*.py`. Several faults were found
  and fixed: a few ended the app, most lost lines that were still whole.
  A file whose damage would be dropped now stays beside the new one, once, as
  `NAME.damaged`. One that is there but can't be read is left alone, apart from
  lists that are fetched again.
- **Open ports:** in our own code only the sharing page, SSH, network play and
  the sync apps listen on Wi-Fi, each while it is switched on.
- **Not read to the end:** the rest of the scraper, the compositor, the power
  and standby programs, and the insides of others' programs.
