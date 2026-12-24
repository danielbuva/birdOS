# What a tester can see, and what has been tried

A pass over every menu row and app on main, on 2026-12-24, for the alpha blocker "used once on
a handheld, or hidden" ([ALPHA](ALPHA.md#what-blocks-each-release)). **Nothing here ran on a
handheld.** It does not say what a build installed on a unit does.

## How it was tried

| Mark | Meaning |
| --- | --- |
| **Emulated** | The menu (later-start program) in a QEMU handheld: buttons, a made-up card, pictures looked at |
| **Computer** | The app built for a PC, with a file as its panel: buttons, pictures, no Wi-Fi, a card that takes no writes, and random presses with AddressSanitizer |
| **Tests** | Only its host tests, which pass |
| **Not tried** | Needs the real system or a handheld |

Not tried anywhere in this pass: a power cut, closing the lid, sleep, sound, heat, a real Wi-Fi
network, a real account or server, a real PC for Moonlight.

## Menu rows a tester sees

The app store is off, so **a tester sees no app**: every row under [Apps](#apps) is absent.

| Row | Seen how | Only a handheld or a person can show |
| --- | --- | --- |
| Play > Systems, game lists, favorites | Emulated | That each system's games run. A game that fails, for example for a missing BIOS, goes back to the menu and no message for it was found in the code |
| Play > Ports > Installed, PortMaster | Rows emulated, what PortMaster does: tests | PortMaster with and without Wi-Fi (checks 12, B36) |
| Play > Together | Screen driven on a computer | Everything over the air: [N1 to N10](NETPLAY.md#on-a-handheld), needs two units |
| Listen, Read, Watch | Listen emulated. Read and Watch: that they light up with files | Music, a book and a film each open (check 16) |
| Create, Tools | Emulated: dim, A does nothing | Nothing: there is nothing behind them without apps |
| Recent | Tests | B21 |
| Play > Collections, "Add to" on Y, a random game on X | Tests | M9 |
| Content > Import saves | Tests | B11: never run against a real old card |
| Content > Recent list | Emulated | |
| Storage > Card 2 | Emulated without a second card | A second card at all ([SECOND_CARD](SECOND_CARD.md)) |
| Software > Updates | Tests. Used on A and C before this pass | The wrapped messages on the panel |
| Appearance > Home tiles | Emulated | M1 step 5 |
| Display > Menu dimming | Emulated | |
| Hardware > Input tester | Opened emulated (it rightly refuses the made-up pad), tests | Every button on the panel |
| Battery > Charge limit, Passthrough, Power | Emulated without the battery service: no values | Values and effect (M1 step 3, B3) |
| Sleep > Auto sleep, Off after, Resume game | Emulated | B37 |
| Network > Wi-Fi | Emulated without a radio: says it could not look, B goes back | Joining (check 7). One join on one unit so far |
| Network > Bluetooth | Tests | Nobody has paired a controller on a handheld |
| System > Language | Row emulated. The guest had no translation files | M5. No native speaker has read Spanish or Portuguese |
| System > RAM reserve | Emulated | |
| System > Problem report | Emulated screen, tests. Saved once on C | |
| Quit > Sleep, Restart, Shutdown | Rows emulated | Each does it (checks 14 to 17) |

## Apps

| App | Tried | Found, and what it needs before a tester gets it |
| --- | --- | --- |
| Clock, Stopwatch, Timer | Computer | Says when the card took nothing. Ringing: clock checks K |
| Photos | Computer (empty card, broken and odd files) | HEIC and large pictures on the A53 |
| Game picture | Computer | The picture in a game |
| Shortcuts | Computer | Don't publish before a build that reads them. In games |
| Playtime, Screen limits | Computer | A real journal from games, the limit in a game |
| Files | Computer | Big copies, a second card |
| Terminal | Computer | |
| File sharing | Computer without Wi-Fi, tests | A phone on real Wi-Fi |
| Radio | Computer without Wi-Fi, tests | Sound, stations. Offline it says "Couldn't load", not that Wi-Fi is missing |
| Scraper | Computer (its picture index not built), tests | A real run over Wi-Fi |
| Moonlight | Computer without a PC, tests | A PC, sound, delay |
| Backup | Computer (no second card) | A second card |
| Own cloud, RomM | Computer: first screens, no server | They ask for the address before they look for Wi-Fi. A real server |
| Syncthing | Computer: first screens, its program not built | Everything after "Add a device" |
| Tailscale | Tests | A real account |
| Achievements | Not tried: its sources could not be fetched here | An account, offline rules |
| Web browser, Brattoi | Tests only for their own parts, the engines not run | A handheld |
| Kerf, LittleGPTracker, SunVox | Not tried | A handheld |

## Fixed by this pass

- Update and save-import screens cut every line at 40 letters, so a message could lose its
  instruction ("...repair the build first"). Long lines now wrap.
- File sharing on a birdOS without `bird-phone` said "Connecting to Wi-Fi..." for ever. It now
  says there is no Wi-Fi.
- The install guide sent a tester to **Quit > Reload**, which is gone.

## Proposed for the alpha

1. **Keep the app store off.** That hides all the apps, as main does today. None has run on a handheld.
2. **Create and Tools** then do nothing. They are two of the nine roots, so hiding them is dani's call.
3. Game names longer than 18 letters are cut off with no mark ("Banana Kingdom - T"). Not changed.
