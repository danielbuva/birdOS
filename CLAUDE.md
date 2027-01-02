# birdOS agent guide

birdOS uses one source implementation on `main`, specialized at build time
for each device. The [target matrix](devices/README.md) separates RG34XX-SP
and RG35XX SP development builds from incomplete ports. Each card carries
only the code, assets, dependencies and setup its users need. Both builds
use [bird-init](docs/SUPERVISOR.md) as PID 1. ROCKNIX is a pinned upstream
source. `AGENTS.md` links here. The private handoff records exact builds,
live assignments and recovery dependencies.

We are building one system, not improving a set of parts: read
[the vision](DEV_PLAN.md#the-vision) first. Any part may be completely reimagined, because
we control the whole stack.

Start with `git pull`, [DEV_PLAN.md](DEV_PLAN.md), the private note
`DEV_PLAN-status.md` ([where](#public-repo-private-notes)) and `git log -30`. Then read
only what the task needs:

| Need | Read |
| --- | --- |
| Launcher, readiness and runtime contracts | [ACTIVE_PATH.md](ACTIVE_PATH.md) |
| PID 1, services, device events | [SUPERVISOR](docs/SUPERVISOR.md) |
| The public alpha: decisions, checklist, known problems | [ALPHA](docs/ALPHA.md) |
| Making the menu interchangeable: the contract, adding a frontend or a look and its check, what is still a proposal | [FRONTENDS](docs/FRONTENDS.md) |
| Configurator, packs, a card made from choices | [CHOICES](docs/CHOICES.md), [configurator](configurator/README.md) |
| Apps: package format, starting, data, the app store (draft) | [APPS](docs/APPS.md) |
| Long jobs behind the menu: update download, an app's own job | [BACKGROUND_JOBS](docs/BACKGROUND_JOBS.md) |
| App kit: screen, buttons, lists, keyboard and QR code for our own apps | [apps/kit](apps/kit/README.md) |
| Welcome on a new card: the screens and what opens it once (in no build) | [welcome](apps/welcome/README.md) |
| TV: live channels over Wi-Fi from the owner's own lists, what decides how fast a channel opens | [tv](apps/tv/README.md) |
| Clock, calendar, alarms and timer; calculator; the command line; the photo viewer; button shortcuts; game picture | [clock](apps/clock/README.md), [calculator](apps/calculator/README.md), [terminal](apps/terminal/README.md), [photos](apps/photos/README.md), [shortcuts](apps/shortcuts/README.md), [picture](apps/picture/README.md) |
| Bezels, scanlines and LCD grid: the display plane, what it costs, checks | [PICTURE_FRAMES](docs/PICTURE_FRAMES.md) |
| xmbird, the cross-menu theme: what it shows, its cost, its legal points, how to build and film it | [xmbird](apps/xmbird/README.md) |
| Warbler: the menu as a classic music player, its Listen player, and skins (.wsz) | [warbler](apps/warbler/README.md) |
| Art Book Next as a look: layouts, the art pack made from the author's files, credits and terms | [artbook](apps/artbook/README.md) |
| Peacock, one level at a time in very large cards of art: how a press never waits, its cost | [peacock](apps/peacock/README.md) |
| Pipit, a game store walked in first person with your own library on its shelves: buttons, its cost | [pipit](apps/pipit/README.md) |
| Lifelist, the bird book theme: plates, sightings from Playtime, its legal points | [lifelist](apps/lifelist/README.md) |
| Linnet, the pressed-flower journal theme: plants, page turn, game cards, cost | [linnet](apps/linnet/README.md) |
| Birdtext, the television text theme: page numbers, pages that write in, its cost | [birdtext](apps/birdtext/README.md) |
| ES-DE and Batocera themes converted ahead of time: what is kept and lost, speed, safety, licenses | [ES_THEMES](docs/ES_THEMES.md) |
| The theme maker page, the small program a made theme is, and the machine that runs it (off on handhelds) | [THEME_EDITOR](docs/THEME_EDITOR.md) |
| Skylark, one row under a wide sky that follows the clock: its sky, cost, credit | [skylark](apps/skylark/README.md) |
| Turnstone, the view from an evening train: a stop for each press, its cost, credit | [turnstone](apps/turnstone/README.md) |
| tern, the endless strip theme: buttons, what a scrolling frame costs, why the panel is not panned | [tern](apps/tern/README.md) |
| Nightingale, the night sky theme: constellations that draw themselves, tonight's moon, its cost | [nightingale](apps/nightingale/README.md) |
| Halcyon, the floating island theme: how it moves, its cost, credit | [halcyon](apps/halcyon/README.md) |
| Kingfisher, the glass aquarium theme: a grid of tiles, what moves, what is kept drawn, its cost | [kingfisher](apps/kingfisher/README.md) |
| Treecreeper, the bonsai theme in text characters: it grows as the person plays, its cost | [treecreeper](apps/treecreeper/README.md) |
| Hummingbird, the charm bracelet theme: charms that swing and settle, cost | [hummingbird](apps/hummingbird/README.md) |
| Gannet, the dive into the sea: a level of the menu for every depth, sea life, its cost | [gannet](apps/gannet/README.md) |
| Courser, the menu as a subway map: buttons, telling lines apart without color, what a press costs | [courser](apps/courser/README.md) |
| Weaver, the menu as a technical drawing of the handheld: parts, leader lines, a circle that opens, its cost | [weaver](apps/weaver/README.md) |
| Nuthatch, the menu as a vending machine: packets drop into a tray that keeps the way back, its cost | [nuthatch](apps/nuthatch/README.md) |
| Jay, the menu as a newspaper: a front page, pages that unfold, its cost | [jay](apps/jay/README.md) |
| Tumbler, the menu on a Ferris wheel: cabins, rows that ride the rim, its cost | [tumbler](apps/tumbler/README.md) |
| Owlet, the rainy window theme with an owl: what moves, its rest, the clock, its cost | [owlet](apps/owlet/README.md) |
| Roller, the pinball table theme: bumpers, lamps, the dot display, its cost | [roller](apps/roller/README.md) |
| Goldcrest, boxes inside boxes: the zoom, what a box shows, its cost | [goldcrest](apps/goldcrest/README.md) |
| Roadrunner, the road into a neon sunset: how it rolls, its cost, credit | [roadrunner](apps/roadrunner/README.md) |
| Waxwing, the menu inside a lava lamp: how the wax moves, its cost, credit | [waxwing](apps/waxwing/README.md) |
| Fantail, the fan of paint swatches: how it swings, its cost | [fantail](apps/fantail/README.md) |
| Cardinal, big cards one behind the other: how the flight moves, its cost, credit | [cardinal](apps/cardinal/README.md) |
| Lovebird, two panels for a folding handheld, art above and little doors below: buttons, cost, credit | [lovebird](apps/lovebird/README.md) |
| Finch, the café theme in soft colors: treats on a counter, time of day, its cost | [finch](apps/finch/README.md) |
| Crossbill, the menu as a crossword: the laid-out grid, letter squares, its cost | [crossbill](apps/crossbill/README.md) |
| Raven, the haunted house theme: the rooms are Home, portraits, its cost | [raven](apps/raven/README.md) |
| Bellbird, the arena scoreboard theme: lineup cards, floodlights, its cost | [bellbird](apps/bellbird/README.md) |
| Condor, the giant-letter theme: what fits, long names, its cost | [condor](apps/condor/README.md) |
| Dunnock, the bare row theme: one row of squares on black, hints while a button is held, its cost | [dunnock](apps/dunnock/README.md) |
| Waxbill, GamePal ported as a soft light theme: the hopping icon, cards for games without art, cost, credit | [waxbill](apps/waxbill/README.md) |
| Cockatoo, the theme for ages 5 to 7: big cards, a bird that answers, research, cost | [Cockatoo](apps/cockatoo/README.md) |
| Duckling, the menu for ages 2 to 4: only while locked, friends instead of names, what was found about small children | [duckling](apps/duckling/README.md) |
| Shrike, the action anime theme: slanted slashes, the Morevna figures and their license, its cost | [shrike](apps/shrike/README.md) |
| Goshawk, the mecha cockpit theme: freely licensed machines, the launch screen, their licenses, its cost | [goshawk](apps/goshawk/README.md) |
| Kestrel, the film computer theme: frames that draw in, real readouts, its cost | [kestrel](apps/kestrel/README.md) |
| Shearwater, the tilted shelf of covers: a reached cover stands upright, its cost, credit | [shearwater](apps/shearwater/README.md) |
| Albatross, the chosen row opening into a wide banner, the list folding like an accordion, cost, credit | [albatross](apps/albatross/README.md) |
| Lorikeet, one strong color for each console: box art, a details page, its movement and cost | [lorikeet](apps/lorikeet/README.md) |
| Bowerbird, the early-1990s desktop theme: icons, windows, outlines, its cost | [bowerbird](apps/bowerbird/README.md) |
| Swift, the sticker wall theme (ages 11 to 13): the wall, made-up covers, its cost | [swift](apps/swift/README.md) |
| Tanager, the bright icon grid theme with widgets: buttons, how it moves, its cost, credit | [tanager](apps/tanager/README.md) |
| Magpie, the island map theme for ages 8 to 10: things to find, stamps for games without art, its cost | [magpie](apps/magpie/README.md) |
| Nightjar, the browser with circling lights, painted machines and opening cases, its model file and cost | [Nightjar](apps/nightjar/README.md) |
| birdcube, the glass cube theme: buttons, cost, live drawing against pictures, legal points | [birdcube](apps/birdcube/README.md) |
| Dipper, the liquid border theme: tiles and panels that swell out of the screen's edge, cost | [Dipper](apps/dipper/README.md) |
| Phoebe, the magical anime theme with licensed paintings: what moves, what the start carries, credits | [phoebe](apps/phoebe/README.md) |
| Lyrebird, a theme the player makes their own: photo, color, layout, favorites up front | [lyrebird](apps/lyrebird/README.md) |
| wheelbird, the click-wheel style theme: lists, split view, shelf of covers, costs, legal points | [wheelbird](apps/wheelbird/README.md) |
| Violetear, the violet tile theme: the tiles that divide anew, its cost | [violetear](apps/violetear/README.md) |
| Egret, the menu as a Swiss poster on e-ink: nothing moves; and the kit the other looks of that research share (`launcher/flock/kit.h`, `tools/flock`) | [egret](apps/egret/README.md) |
| Heron, the museum at night: framed works under a lamp, a placard for each game, its cost | [heron](apps/heron/README.md) |
| Lark, an old workstation's front panel: dock, drawers, windows | [lark](apps/lark/README.md) |
| Siskin, a shelf of tapes: spines, the inlay card, reels, its cost | [siskin](apps/siskin/README.md) |
| Toucan, loud blocks with hard shadows: the grid, its cost | [toucan](apps/toucan/README.md) |
| Merlin, a patch panel: the cable, the sequencer list, its cost | [merlin](apps/merlin/README.md) |
| Cormorant, a see-through pocket player: the glass, the wheel, its cost | [cormorant](apps/cormorant/README.md) |
| Oriole, a card catalog drawer: tabbed cards, its cost | [oriole](apps/oriole/README.md) |
| Sandpiper, a shore: shells, photos, footprints, its cost | [sandpiper](apps/sandpiper/README.md) |
| Plover, a small planet: places that turn, its cost | [plover](apps/plover/README.md) |
| Puffin, little things on a floor of tiles: the objects, the hopping pointer, its cost | [puffin](apps/puffin/README.md) |
| Bunting, Wagtail and Sparrow: a cover grid, a row and a console wall, each with a dock; the drawing is shared (`launcher/basics`) | [bunting](apps/bunting/README.md), [wagtail](apps/wagtail/README.md), [sparrow](apps/sparrow/README.md) |
| Harrier, Osprey and Rook, classic frontends: consoles then games with covers and details (one program) | [harrier](apps/harrier/README.md), [osprey](apps/osprey/README.md), [rook](apps/rook/README.md) |
| Avocet, vector lines: a ring of wire things over a grid, its cost | [avocet](apps/avocet/README.md) |
| Screen colors and night light; battery history and time left | [screen](apps/screen/README.md), [battery](apps/battery/README.md) |
| Zoom in a game | [ZOOM](docs/ZOOM.md) |
| A picture of one's own behind the menu at start, and the menu's colors from it | [START_PICTURE](docs/START_PICTURE.md) |
| The menu inside a game (Menu button), and how a frontend themes our own screens | [GAME_MENU](docs/GAME_MENU.md) |
| Performance display over a game, and notes pinned to a game | [PERFORMANCE_DISPLAY](docs/PERFORMANCE_DISPLAY.md), [notes](apps/notes/README.md) |
| The last two minutes as a short film after a week away; a tune kept from a game into Listen (both off) | [LAST_TIME](docs/LAST_TIME.md), [KEEP_SONG](docs/KEEP_SONG.md) |
| Go back to any second of a session (study, in no build): is a moment exact, what it costs, how it would work | [GO_BACK](docs/GO_BACK.md) |
| Translations and hacks: a patch beside a game, and looking up which exist | [PATCHES](docs/PATCHES.md) |
| File transfer, the file browser, and Wi-Fi or a phone form for an app's job | [TRANSFER](docs/TRANSFER.md) |
| SSH and SFTP from a computer: the safety design | [REMOTE_ACCESS](docs/REMOTE_ACCESS.md) |
| Web browser: WPE WebKit, its buttons and its closed box | [browser](apps/browser/README.md) |
| Vulkan for ports, the experimental add-on: driver patches, what it costs, what is owed | [vulkan](apps/vulkan/README.md) |
| Game guides: where they come from, the in-game reader, Menu + Y | [guide](apps/guide/README.md) |
| Moonlight: PC games over Wi-Fi, delay part by part, what others ship | [MOONLIGHT](docs/MOONLIGHT.md) |
| Playing together: two handhelds over Wi-Fi, what works, saves | [NETPLAY](docs/NETPLAY.md) |
| Playtime and screen time: the journal, what is counted, limits | [PLAYTIME](docs/PLAYTIME.md) |
| RetroAchievements without Wi-Fi: rules, card, emulators, cost | [ACHIEVEMENTS](docs/ACHIEVEMENTS.md) |
| Scraper: matching, the picture index, the files a frontend reads | [SCRAPER](docs/SCRAPER.md) |
| A second SD card: its games, whose save it is, pulling it | [SECOND_CARD](docs/SECOND_CARD.md) |
| Models of the start, saves, power, updates, emulators as parts, sound, music, Wi-Fi, background jobs, a game's life, playtime, charging, Home tiles, the Menu button, the converter, the loader, the split kernel, the order of the drivers, save states on a second card, filling a new card and the Vulkan driver's handover to the graphics chip, and `tools/model-marks.py`, which says when code they describe changed | [start](tools/start-model/README.md), [saves](tools/save-model/README.md), [power](tools/power-model/README.md), [updates](tools/update-model/README.md), [parts](tools/parts-model/README.md), [sound](tools/sound-model/README.md), [music](tools/music-model/README.md), [Wi-Fi](tools/wifi-model/README.md), [background jobs](tools/jobs-model/README.md), [a game's life](tools/game-model/README.md), [playtime](tools/playtime-model/README.md), [charging](tools/charging-model/README.md), [Home tiles](tools/home-model/README.md), [Menu button](tools/menu-button-model/README.md), [converter](tools/converter-model/README.md), [loader](tools/loader-model/README.md), [split kernel](tools/kernel-split/model), [drivers](tools/driver-model/README.md), [state backup](tools/backup-model/README.md), [first start](tools/grow-model/README.md), [graphics chip](tools/gpu-model/README.md) |
| Every program that writes, renames or deletes a save, a list or the playtime | [SAVE_WRITERS](docs/SAVE_WRITERS.md) |
| Can a save be lost: model, exFAT power-cut test, all-night run on a handheld | [tools/save-model](tools/save-model/README.md) |
| Saves and games in step: the shared rules, RomM, a second card, what comes next | [SYNC](docs/SYNC.md), [backup](apps/backup/README.md) |
| Use a handheld like a player, by itself: every page, setting, program, games, sleep, long mixes | [walk](tools/walk/README.md) |
| USB, measuring, charging | [DEV_WORKFLOW.md](DEV_WORKFLOW.md) |
| Independent system recipes | [tools/system](tools/system/README.md) |
| Building on another computer, signing with your own key, installing that build | [BUILDING](docs/BUILDING.md) |
| Loader, memory map, handoff to Linux | [boot contract](docs/BOOT_CONTRACT.md), [uboot-fast](kernel/uboot-fast/README.md), [bird-boot](kernel/bird-boot/README.md) (experiment), [LPDDR3 units](docs/LPDDR3.md) |
| The candidate loader path by path: what runs, what never does, where each failure ends | [LOADER_PATHS](docs/LOADER_PATHS.md) |
| The last loader before it is locked: every idea, in or out, and what deep sleep costs a start | [LOADER_LOCK](docs/LOADER_LOCK.md) |
| The proposed faster loader start: request, trial, further ideas | [LOADER_START](docs/LOADER_START.md) |
| Is every technique for a faster start used up? Each stage and its floor, what was judged, what never was (study) | [BOOT_TECHNIQUES](docs/BOOT_TECHNIQUES.md) |
| What the boot ROM does, what of it depends on us, and early memory set-up (study) | [BOOT_ROM](docs/BOOT_ROM.md) |
| Every boot stage with its cost and whether it is needed, ranked proposals (investigation) | [BOOT_STAGES](docs/BOOT_STAGES.md) |
| Every instruction from reset to a ready app, counted, with ranked findings (audit) | [BOOT_AUDIT](docs/BOOT_AUDIT.md) |
| Who calls what in Loader 2, BL31 and bird-boot, with counts: ask the map instead of reading the code | [LOADER_WEB](docs/LOADER_WEB.md) |
| The loader to be locked: every idea, the split, the fallback for a hanging build, sleep, what stays unsafe | [LOADER_LOCK](docs/LOADER_LOCK.md), [LOADER_SAFETY](docs/LOADER_SAFETY.md) |
| What in the loader can overlap, move or be rethought, with a timeline and the lowest time in reach (study) | [LOADER_STUDY](docs/LOADER_STUDY.md) |
| How much of Linux has to arrive before the menu, and the rest after the jump (on for build 38, beside a whole kernel) | [KERNEL_SPLIT](docs/KERNEL_SPLIT.md) |
| Each piece of Linux's work between the jump and the menu, ranked cuts, and whether a game within one second is possible (study) | [LINUX_BEFORE_MENU](docs/LINUX_BEFORE_MENU.md) |
| Could the loader show a working menu, or only its background, before Linux? No, and why (study) | [MENU_BEFORE_LINUX](docs/MENU_BEFORE_LINUX.md) |
| Who waits for whom between the usable menu and applications, when a person could first need each step, and ranked changes (study) | [APPS_READY_PATH](docs/APPS_READY_PATH.md) |
| From A on a game to its first picture, piece by piece, with ranked ideas (study, checked against the recordings) | [GAME_LAUNCH](docs/GAME_LAUNCH.md) |
| DSperate as a replacement for DraStic | [DSPERATE](docs/DSPERATE.md) |
| Kept code: a Dreamcast game's hot paths translated again across blocks, proven equal and kept on the card (experiment, stopped, off) | [KEPT_CODE](docs/KEPT_CODE.md), [its tools](tools/a53/kept/README.md) |
| Who loads each file in SYSTEM, with a first verdict | [load map](docs/COMPONENTS.md#load-map) |
| The start's 70 small files as one packed file (on for build 19) | [BIRD_PACK](docs/BIRD_PACK.md) |
| Converter: a card of another system to birdOS and back, on a computer | [CONVERTER](docs/CONVERTER.md) |
| Saves, packs, updates and recovery | [DATA_V1](docs/DATA_V1.md), [COMPONENTS](docs/COMPONENTS.md), [OFFLINE_UPDATE](docs/OFFLINE_UPDATE.md), [one-build design](docs/ONE_BUILD_UPDATE.md) |
| How long the power button is held to start | [POWER_KEY](docs/POWER_KEY.md) |
| Starting from the charger to hold the limit while off (built, off) | [CHARGER_START](docs/CHARGER_START.md) |
| The end of the battery: what happens today, and a design to save and switch off first (not built) | [LOW_BATTERY](docs/LOW_BATTERY.md) |
| Idle memory: what holds it, what was cut | [IDLE_MEMORY](docs/IDLE_MEMORY.md) |
| Idle and menu power: what still runs, how to measure | [IDLE_POWER](docs/IDLE_POWER.md) |
| Power inside a frame: what the chip's clock and voltage can give, why predicting a frame saves little, the test that settles it (study) | [FRAME_POWER](docs/FRAME_POWER.md) |
| Which of the two screens a unit has: how a card finds out and keeps it (off), what only such a unit can show | [UNIT_SETUP](docs/UNIT_SETUP.md) |
| Deep sleep: policy, latency split, trial steps | [DEEP_SLEEP](docs/DEEP_SLEEP.md) |
| Leaving a game: path, cuts, proposals | [RETURN_PATH](docs/RETURN_PATH.md) |
| Power off step by step: what it waits for, what was cut, marks | [POWER_OFF](docs/POWER_OFF.md) |
| SD card reads, read-ahead, SYSTEM compression | [SD_CARD](docs/SD_CARD.md) |
| The emulated board's card with the waits and faults of real ones, and how far off it is | [EMULATED_CARD](docs/EMULATED_CARD.md) |
| The memory card at 1.8 V, two to three times the bus speed: the switch, the way back, what only a handheld can show (on for build 38) | [CARD_1V8](docs/CARD_1V8.md) |
| Crash log and restart causes | [CRASH_LOG](docs/CRASH_LOG.md) |
| A core that hangs in a game restarts the handheld (off): when it doesn't, what it costs, the trial | [HANG_GUARD](docs/HANG_GUARD.md) |
| Sound: the one audio process, routes and volume | [AUDIO_SESSION](docs/AUDIO_SESSION.md) |
| Radio and Listen playing on after they are left: the setting, its controls, the program | [MUSIC](docs/MUSIC.md) |
| A small video over a game (picture in picture): buttons, which games, the plane | [PIP](docs/PIP.md) |
| HDMI out: TV mode, sound route, device checks | [HDMI](docs/HDMI.md) |
| Languages: one optional file each, adding a text, releasing one | [LANGUAGES](docs/LANGUAGES.md) |
| Writing any text a person reads: screens, menu, website, docs | [WORDING](docs/WORDING.md) |
| The menu's tree: roots, rows, settings, home tiles, favorites, for every frontend | [MENU](docs/MENU.md) |
| Button layouts: which controller and style, the two files, who goes by them | [BUTTONS](docs/BUTTONS.md) |
| Collections, "Add to" on Y, the random game on X | [COLLECTIONS](docs/COLLECTIONS.md) |
| Carrying an in-game save to another emulator after a switch: which pairs can, when it asks, safety | [SAVE_CARRY](docs/SAVE_CARRY.md) |
| Players: several people and a guest, each with their own saves and lists | [PLAYERS](docs/PLAYERS.md) |
| Recent, from its root | [RECENT_GAMES](docs/RECENT_GAMES.md) |
| From one game straight to another without the menu (Menu held, Select tapped), off until C has tried it | [GAME_SWITCH](docs/GAME_SWITCH.md) |
| The last 30 seconds of a game as a video: recorder, encoder driver, saver, what C must find first | [CLIPS](docs/CLIPS.md) |
| Bluetooth switch, pairing and controllers | [BLUETOOTH](docs/BLUETOOTH.md) |
| Wi-Fi: Settings > Network > Wi-Fi, saved networks, the network stack | [WIFI](docs/WIFI.md) |
| How birdOS itself should play games: menu, game, sound and saves as one design (proposal) | [PLAYING_GAMES](docs/PLAYING_GAMES.md) |
| Play-time tuning, power modes, how play is measured; what is changed in each emulator; Saturn | [gaming stack](docs/GAMING_STACK.md), [emulators](docs/EMULATORS.md), [Saturn](docs/SATURN.md) |
| The small player for light consoles (off): what it lacks, its tests | [player](apps/player/README.md) |
| Threads in play: cores, priority, what wakes them | [SCHEDULING](docs/SCHEDULING.md) |
| One press from the button to the picture and the sound: every stage, what can go, ranked, and the film that would settle it | [PRESS_PATH](docs/PRESS_PATH.md) |
| Buttons, sticks and how games read them | [input latency](docs/INPUT_LATENCY.md) |
| Menu + X: the D-pad as the left stick, for games on a handheld without sticks | [DPAD_STICK](docs/DPAD_STICK.md) |
| Tilt and turn games (WarioWare: Twisted!) with the left stick | [TILT](docs/TILT.md) |
| Press to light on each display path, and the kiosk's commit timing | [frame latency](docs/FRAME_LATENCY.md) |
| A game shown row by row just ahead of the panel's light: what it gains, the rule that keeps a late row off the screen, the changed cores, a kit for a unit (study and lab, in no build) | [AHEAD_OF_LIGHT](docs/AHEAD_OF_LIGHT.md), [lab](tools/a53/ahead/README.md) |
| From a program to the panel: every copy and redraw, and what can go | [FRAME_PATH](docs/FRAME_PATH.md) |
| What a bad file, update or network could do: fixed, open, accepted | [SECURITY](docs/SECURITY.md) |
| Fixes from ROCKNIX, nuubOS and the original projects: take, measure or leave | [UPSTREAM_FIXES](docs/UPSTREAM_FIXES.md) |
| Is a newer Mesa worth it on the Mali-G31? | [MESA](docs/MESA.md) |
| How a picture gets from a program to the GPU, and the shorter way | [MESA_UPLOAD](docs/MESA_UPLOAD.md) |
| The graphics driver built from counts of real drawing: numbers, new counts | [MESA_COUNTED](docs/MESA_COUNTED.md) |
| Nine faults of the graphics driver, repaired, with a picture test for each | [MESA_REPAIRS](docs/MESA_REPAIRS.md) |
| The first time a picture needs a new shader: less waiting in the driver | [MESA_FIRST](docs/MESA_FIRST.md) |
| Software games on the display plane, without the GPU (experiment) | [PLANE_DISPLAY](docs/PLANE_DISPLAY.md) |
| Films on the H700 video decoder (experiment) | [VIDEO_DECODE](docs/VIDEO_DECODE.md) |
| How the Cortex-A53 runs code: pairing, delays, branches, caches, and what it changed | [CORTEX_A53](docs/CORTEX_A53.md) |
| Hardware tuning | [tools/a53](tools/a53/README.md) |
| Cloud VM builds and tests | [tools/cloud](tools/cloud/README.md) |
| Behavior that must not regress | [DEVICE_PROFILE.md](DEVICE_PROFILE.md), [REGRESSION_BASELINES.md](REGRESSION_BASELINES.md) |

Keep three states apart in code, notes and reports: what is **installed**
on a unit, the **integrated development build**, and **experiments or
proposals**. A passing build or guest test does not change what is installed.

## Public repo, private notes

This repository is public. Plans, checks owed on our own handhelds, their test
logs, comparisons with other firmware, handoffs and what the owner said for us
alone don't go into it. They live in notes:

- Cloud sessions: `/mnt/project-files/notes/`. This is the copy to edit.
- The private Obsidian vault, `Repo notes/`: the same text, and the only copy of
  finished notes.

A name such as `HANDHELD_CHECKS.md B42` or `SOURCE_SYSTEM_HANDOFF.md#reset-evidence`
in code or a page means that note. Don't link to a note from a public page, and
don't copy its content back. A page that explains how something works stays here.

## Working together

- Multiple sessions share `main`. Pull before editing and again before
  pushing. Never force-push or overwrite someone else's changes. Check
  others' edits before changing shared files.
- The dev plan note names current work, not permanent owners. Before using a
  handheld, check which session has it. Select the unit explicitly and
  never mix A, B and C cards, prefixes or backups.
- Use the main checkout for serial work. For parallel edits on the Mac use
  `~/.codex/worktrees/<name>/birdOS`. Remove idle, clean checkouts with
  `git worktree remove`. Preserve uncommitted work, stashes, active build
  inputs and device recovery files.
- Keep temporary output in ignored `kernel/work/` or a temporary directory.
  No sibling project folders, per-run journals or committed build outputs.
- Keep the host storage footprint as small as possible and always clean
  up after yourself, after each experiment and before handing off. Remove
  your obsolete builds, extracted trees, test images, logs, Docker images,
  containers, volumes and build cache, and worktrees. Tag the Docker images
  you build so you can remove exactly those. Leave no archives. Use Git for source history.
  Keep one current build when it also serves for recovery. During a change
  retain the last known-good build until recovery is verified.
- Share verified immutable source caches, SDKs and toolchains read-only
  across workers. Isolate writable outputs. Before removing shared resources,
  check active sessions, mounts, unique work and reproduction inputs.
  Use targeted cleanup, never a global prune.
- Keep only backups with a current recovery purpose. Rarely used copies
  may live on an external disk (the private handoff note names it). Verify the volume and copied bytes before
  removing local copies. Keep required on-hand recovery files available
  during device work. Retire superseded copies once replacement is verified.

## How to approach a change

Use the [eight stages](DEV_PLAN.md#engineering-stages) to choose where to
intervene and the [priorities](DEV_PLAN.md#performance-priorities) to judge
the result. Start at system cohesion and go only as deep as the evidence
warrants.

**Reuse the implementation. Reconsider the architecture.** Both sides of an
interface can change. Eliminate, simplify, integrate, relocate or retain
work deliberately. birdOS is not general purpose: how long a part has been worked
on is no reason to keep it, full speed is not where optimizing stops, and
layers that share a frame are designed together and tried by experiment
([what the vision asks](DEV_PLAN.md#what-this-asks-of-the-work)). Before accepting "required", name the user outcome, the
first consumer, the earliest safe start and the latest safe finish, and
compare one design outside the current function, process or boot phase. See
[challenging the design](DEV_PLAN.md#challenge-the-current-design). Do not
move setup, IPC or polling onto the boot or menu path.

**Minimal by default.** Ship and run only what the chosen handheld and
its users need. Prefer build-time choices for fixed facts. Smaller is not proof of
faster. Before removing anything, check accessory, accessibility, offline
and recovery use. Absence in one trace is not evidence. Offer substantial
optional capabilities in the configurator under the
[feature policy](DEV_PLAN.md#feature-policy). Preserve selections, saves and
settings.

**Correctness before speed.** Never trade saves, recovery, verification or
emulation accuracy for latency. Track upstream provenance, licenses and
security fixes for every component.

## House rules

- Optimize in strict order: latency everywhere, then memory, then battery,
  then storage. Never pay a higher-priority cost for a lower-priority gain.
- Solo prototype: commit and push straight to `main` in small commits. No PRs.
- Work autonomously and batch anything that needs the owner to the end. For sudo
  on the Mac, open Terminal with the command already running (osascript) so
  the owner only types the password; don't hand over commands to paste.
- birdOS's own code is GPL-2.0-or-later ([LICENSING.md](LICENSING.md)). Patches
  keep their project's license. Check a license before copying code in, and
  keep GPL code out of libraries that closed programs load.
- Native ports: never do per-port work. Ports run under the bird-kiosk
  compositor. Only first-class apps like RetroArch get the direct
  no-compositor path.
- Hardware discovery happens once, in initial setup. Its answer is then fixed
  on the card, so no start or launch pays for a check (2026-12-22,
  [rule and open cases](docs/PROVISIONING.md#per-unit-initialization)). What is
  fixed for a target (input names, paths, panel dimensions) belongs in
  the build contract. A new device must add no runtime work to another. One exception for now: the
  loader still detects RAM geometry live on every boot. Never cache electrical
  RAM timing.
- Verify every change on the device with before and after timings
  (`bird-bench.py`). Don't trust or claim untested results. Say whether a
  result is host, guest, isolated on a device or installed.
- For supervised SSH work and ordinary interactive trials on stable
  external power use a 20% minimum. Check live voltage, health, heat,
  the 70% development cap and the battery trend. Stop on lost margin.
  Keep operation-specific safety margins for writes and recovery.
  See [screen-off charging](DEV_WORKFLOW.md#screen-off-charging).
- Use the current private device assignments and guarded wrappers, including
  for a new port. No electrical experiments. [Deep sleep](docs/DEEP_SLEEP.md)
  needs explicit owner approval.
- A new loader, partition layout, boot record, trust model, release or
  production promotion needs the owner's decision. The raw loader area is not
  part of ordinary updates.

## Commands

Host tests (macOS or Linux, up to about 17 minutes for everything; this is
what CI runs):

```sh
./run-host-tests.sh              # everything
./run-host-tests.sh kiosk xor    # only tests whose name contains a word
```

A test exits 77 with `SKIP: reason` when the host lacks something real
(Docker, or the Mac-only `kernel/work` ROCKNIX trees); sections that can't
run print `skip - reason`. A skip is not a pass: read the `NOT TESTED` list; a run in which
nothing was tested exits 77, a name no test has exits 2. Linux needs `clang`, `lld` and `libclang-rt-dev`.
CI runs hourly when `main` has an untested commit, and on manual dispatch.
CI also compiles the C we ship with GCC 14 for AArch64 and a recent clang,
warnings as errors: `tools/compilers/check.py gcc|clang`.

For B and C use the identity-checking wrappers in the private device lab
guide. They call `bird-usb.sh` and `bird-bench.py`.

```sh
tools/system/build.sh check      # independent system stages, see its README
python3 bird-bench.py boot|mem|report   # boot and memory measurements
```

`bird-usb.sh` offers `ssh`, `snapshot`, `logs` and `card`. Never let macOS
write BIRD: its FAT driver corrupts 8.3 short names. The release page and
configurator live in `site/` and `configurator/`. `python3 -B site/publish.py OUT --looks DIR` writes the site as it goes online, with the looks that `tools/look-web/build.py DIR` built.

## Deployment boundaries

[DEV_WORKFLOW.md](DEV_WORKFLOW.md) and the private note `SOURCE_SYSTEM_HANDOFF.md` are the authority.

- The split kernel and the whole fallback belong to the same build.
  An unaccepted update can also have a previous signed build on the card.
  See [failure and rollback](docs/ONE_BUILD_UPDATE.md). Preserve both
  until recovery has been verified. Never overwrite a selector to bypass
  a failed check or include the raw loader in an ordinary update.
- Each card keeps its provisioning, device contract, trust keys and data.
  Check the exact installed identity separately from the local source.
- Add workflow hardening only for an observed failure or a direct risk of
  losing data or production state.

## Launcher

Active path: `launcher/bird-launcher.c`, `launcher/catalog.generated.h`
(from `generate-launcher-catalog.py`), `launcher/menu.generated.h` (from
`generate-launcher-menu.py`), `firmware/generate-launcher-bootlogo.py`,
the two builders in `kernel/rocknix/` and `launcher-runtime-host.c`.

Architecture:
- Freestanding AArch64 Linux. No libc, dynamic loader, SDL, DRM compositor,
  font library, image decoder, runtime configuration parser, widget
  framework or plugin system. No dynamic allocation without approval.
- No rendering thread or fixed-rate frame loop. Idle blocks in ppoll with no
  periodic wakeup.
- Direct framebuffer and evdev ownership. Storage, application setup, audio,
  networking, controls and optional services stay outside the launcher.
- Never add a boot-time ROM scan. The card's catalog
  ([LIBRARY_INDEX](docs/LIBRARY_INDEX.md)) is built in the background and
  replaces the embedded tables only when its identity differs.

Readiness:
- Boot means a usable menu. Do not show interactive controls before input
  works. First-frame ready never waits for storage or applications.
- A selection made before storage is one cancellable pending intent.
- Visible frame, usable frame, storage readiness and application readiness
  are different contracts. Never infer one from another.

Keep this behavior:
- The nine roots and their trails from `launcher/menu.tsv`. A simple setting is a
  row there, never an app of its own. No page that only says it is empty.
- D-pad navigation, wrapping and paging. A
  selects. B goes back and reloads the main page.
- Favorites persistence, cached browsing before storage, pending launch.
- Exact page and selection after content. Game and media request handoff.
- Charging and battery display. Input reconnect recovery.
- No full redraw because storage became ready. No duplicate launches. No
  loss of launcher or input ownership during later initialization.

Performance:
- Button-to-photon speed counts as latency. Input comes before storage and
  power events. No persistence or verbose logging before the visible
  response.
- Reduce memory traffic and syscalls before arithmetic or branch tricks. A
  selection movement or battery update must not redraw the whole screen.
- Keep a full-render fallback for first render, view changes, recovery and
  uncertain framebuffer state.

Implementation:
- Generate data at build time. Change generated files through their
  generator. Prefer fixed structs and enums. Keep hot rendering functions
  static and visible to the optimizer.
- No product features during performance work. No visual changes unless asked.

## Finishing a change

1. Inspect the active call path before editing and name the hot path.
2. Add or update focused tests and run the relevant ones. For launcher work
   compile both the final-root and early-initramfs variants.
3. Explain why the old implementation existed, then what changed. Report
   files, tests, measured differences and what still needs the device. Host
   metrics are instruction, syscall or byte counts, not device latency.
4. Update the affected contract in the same commit, and the dev plan note's
   row if the result or next step changed. Update
   [ROADMAP.md](ROADMAP.md) only when a user-visible feature changes. Record decisions once. Git is the history.

The private Obsidian vault holds
detailed evidence and reasoning. Start at `birdOS roadmap.md` when it is
available and update the one note that owns a finding, with conditions,
range, n, counterexamples and commit. Never publish its contents. Builds
and tests must work without it.

For H700 tuning inspect the linked binary before blaming the source, keep
analysis offline and advisory, and extend `tools/a53` only for a repeatable
gap with a test. A feature that changes drawing, sound, input, scheduling or
start-up lands with [the reader that measures it](tools/a53/README.md#which-reader-covers-what).
Record reviewed choices in `tools/a53/profiles.json`. A
timing flag prompts investigation and never decides by itself.
