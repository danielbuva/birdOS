# What a tester can see, and what has been tried

A pass over every menu row and app on main, on 2026-12-24, for the alpha blocker "used once on
a handheld, or hidden" ([ALPHA](ALPHA.md#what-blocks-each-release)). **Nothing here ran on a
handheld.** It does not say what a build installed on a unit does.

## How it was tried

| Mark | Meaning |
| --- | --- |
| **Emulated** | The menu (later-start program) in a QEMU handheld: buttons, a made-up card, pictures looked at |
| **As a package** | Built and signed by `tools/apps/release.sh`, added in the store on an emulated handheld, opened from there, used with buttons, pictures looked at ([how](../tools/cloud/README.md#app-store-guests)). No sound, no real network or graphics chip |
| **Computer** | The app built for a PC, with a file as its panel: buttons, pictures, no Wi-Fi, a card that takes no writes, and random presses with AddressSanitizer |
| **Tests** | Only its host tests, which pass |
| **Not tried** | Needs the real system or a handheld |

Not tried anywhere in this pass: a power cut, closing the lid, sleep, sound, heat, a real Wi-Fi
network, a real account or server, a real PC for Moonlight.

## Menu rows a tester sees

The app store is still off on `main`, so no app row shows there yet. The alpha ships with apps
(dani, 2026-12-24), so every row under [Apps](#apps) is one a tester can get
([what that takes](ALPHA.md#apps-in-the-alpha)).

| Row | Seen how | Only a handheld or a person can show |
| --- | --- | --- |
| Play > Systems, game lists, favorites | Emulated | That each system's games run. A missing BIOS shows the file's name, and a game that fails or crashes within 10 s says GAME DID NOT START (after build 20, not tried on a handheld) |
| Play > Ports > Installed, PortMaster | Rows emulated, what PortMaster does: tests | PortMaster with and without Wi-Fi (checks 12, B36) |
| Play > Together | Screen driven on a computer | Everything over the air: [N1 to N11](NETPLAY.md#on-a-handheld), needs two units |
| Listen, Read, Watch | Listen emulated. Read and Watch: that they light up with files | Music, a book and a film each open (check 16) |
| Create, Tools | Emulated: not on Home without an app, both there with one | Their apps, below |
| Recent | Tests | B21 |
| Menu button: the quick panel (Search, Random game, Brightness, Wi-Fi, Sleep) | Drawn on a computer, tests | M10 |
| Play > Collections, "Add to" on Y, a random game on X | Tests | M9 |
| Content > Import saves | Tests | B11: never run against a real old card |
| Content > Recent list | Emulated | |
| Storage > Card 2 | Emulated without a second card | A second card at all ([SECOND_CARD](SECOND_CARD.md)) |
| Software > Updates | Tests. Used on A and C before this pass | The wrapped messages on the panel |
| Software > Emulators | Tests only, after build 20 | The screen itself; deleting, adding and switching one |
| Appearance > Home tiles | Emulated | M1 step 5 |
| Display > Menu dimming | Emulated | |
| Hardware > Input tester | Opened emulated (it rightly refuses the made-up pad), tests | Every button on the panel |
| Battery > Charge limit, Passthrough, Power | Emulated without the battery service: no values | Values and effect (M1 step 3, B3) |
| Sleep > Auto sleep, Off after, Resume game | Emulated | B37 |
| Network > Wi-Fi | Emulated without a radio: says it could not look, B goes back | Joining (check 7). One join on one unit so far |
| Network > Bluetooth | Tests | Nobody has paired a controller on a handheld |
| System > Language | Row emulated. The guest had no translation files; its screen (A) is host-tested only | M5. No native speaker has read Spanish or Portuguese |
| System > RAM reserve | Emulated | |
| System > Problem report | Emulated screen, tests. Saved once on C | |
| Quit > Sleep, Restart, Shutdown | Rows emulated | Each does it (checks 14 to 17) |

## Apps

All 26 on [the first list](../tools/apps/list.tsv) ran **as a package** on 2026-12-24/25: each opens from the store,
takes its buttons and gives the menu back. "Computer" and "Tests" add what those cover.

| App | Also tried | Found, and what it needs before a tester gets it |
| --- | --- | --- |
| Clock, Stopwatch, Timer | Computer | Says when the card took nothing. Ringing: clock checks K |
| Calculator | Tests | Its recipe could not be built before 2026-12-24 |
| Photos | Computer (empty card, broken and odd files) | HEIC and large pictures on the A53 |
| Game picture | Computer | The picture in a game |
| Screen colours | Tests | Whether the panel takes the colours |
| Battery | Tests | Its history from a real battery. On its first page the word NOW touches the title |
| Shortcuts | Computer | Needs build 17 or later. In games |
| Playtime, Screen limits | Computer | A real journal from games, the limit in a game |
| Files | Computer | Big copies, a second card |
| Terminal | Computer | |
| Patches | Tests | A real library of games |
| File sharing | Computer without Wi-Fi, tests | A phone on real Wi-Fi |
| Remote access | Tests | A computer on real Wi-Fi |
| Radio | Computer without Wi-Fi, tests | Sound, stations. Offline it says "Couldn't load", not that Wi-Fi is missing |
| Warbler Deck | Tests | Music. The emulated system had no music service, and it says so |
| Free Games | Tests | A download over real Wi-Fi |
| Scraper | Computer (its picture index not built), tests | A real run over Wi-Fi |
| Moonlight | Computer without a PC, tests | A PC, sound, delay |
| Backup | Computer (no second card) | A second card |
| Own cloud, RomM | Computer: first screens, no server | They ask for the address before they look for Wi-Fi. A real server |
| Syncthing | Computer: first screens | As a package its program starts. Everything after "Add a device" |
| Tailscale | Tests | A real account |
| Kerf, LittleGPTracker, SunVox | Not before | First run anywhere: Kerf loads its demo beat and cuts it up, LittleGPTracker starts a new song, SunVox takes the pointer and the buttons. A handheld has to show sound, the graphics chip, and whether Kerf's picture is whole: the stand-in's drawing cut 40 dots off its right side |
| Achievements (held back) | Tests | An account, offline rules |
| Web browser, Brattoi (held back) | Tests only for their own parts, the engines not run | A handheld |

## Fixed by this pass

- Update and save-import screens cut every line at 40 letters, so a message could lose its
  instruction ("...repair the build first"). Long lines now wrap.
- File sharing on a birdOS without `bird-phone` said "Connecting to Wi-Fi..." for ever. It now
  says there is no Wi-Fi.
- The install guide sent a tester to **Quit > Reload**, which is gone.

## Left as it is

- Game names longer than 18 letters are cut off with no mark ("Banana Kingdom - T"). Not changed.
