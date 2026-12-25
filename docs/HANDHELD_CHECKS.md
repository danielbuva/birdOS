# Handheld checks owed

Checks still owed for changes already on `main`. Remove a line once its result is
recorded in the document that owns it.

This is the only list of physical checks. Pages that own a subject hold the steps,
and [section 4](#4-checks-kept-with-their-subject) names them. Keep the 20% battery
minimum and the 70% cap.

Reviewed 2026-12-25. A, B and C run [build 20](SOURCE_SYSTEM_HANDOFF.md#installed-build-v010-alpha1-i1bb4ab6). Until dani
says keep, 18 stays beside it on A and B, and 17 on C. Trials
are off by default and stay out of an ordinary build.

## Before the first build after 20: DraStic on A, B and C

That build carries no DraStic. On each unit, before installing it, make the folder
from the unit's own build and check it, then check DS after the update
([steps](DSPERATE.md#units-a-b-and-c)). The folder is on all three cards since 2026-12-25. The check after the update is owed.

## Order of work
Set by the phase lead, 2026-12-22. The sections below hold the steps.

1. **Baseline build**: done, [build 12](BASELINE.md) was measured. Build 13 matches it.
   Now the checks that need no hands, B1 (kiosk timing) and B6 (late reading) first.
2. **G1 to G7 on that build**, before anything else changes. The
   [table in GAMING_STACK](GAMING_STACK.md#benchmarks) has the methods:

   | ID | Measure |
   | --- | --- |
   | G1 | Button to displayed frame, from an injected press to the page flip |
   | G2 | Frame intervals: p50, p99, longest, missed and repeated |
   | G3 | Core time per frame at 936, 1008, 1200 and 1416 MHz |
   | G4 | Sound delay and underruns |
   | G5 | Average power over ten minutes, on battery |
   | G6 | Settled temperature and time to the first trip, thirty minutes, lid open |
   | G7 | Memory and wakeups in play |

   One fixed scene per class (GB, GBA, SNES, MD, PS1, N64, Dreamcast, PSP, DS, a
   GameMaker port, one other engine), at least ten presses each, median and range. Record
   them in GAMING_STACK. Phases 2 to 4 are judged against these numbers.
3. Done: all three units report [panel 305201](BASELINE.md#panels), the original.
4. Done: B5b and B5, the 120 Hz and console rate looks, passed on A.
5. **The next ordinary build:** P1, P3, P4, B6, B6c, and `bird-ready`'s real
   gain in [start-up](BASELINE.md). With the narrower device replay, compare with build 13:
   the same modules in `lsmod`, the same records for block, net, rfkill and usb, Tools >
   Wi-Fi and Bluetooth open, a pad plugged in before power-on works, `/sys/fs/pstore` is filled. It needs no trial build, only override files.
6. **Trial files beside that build,** each swapped alone, on B: the Saturn core (B18),
   the PlayStation core (B13), the kiosk (B14, then B15).
7. **Trial builds,** one change each: first light (P2), screen rates (B5d, B5c), games
   without the GPU (B6b), films on the decoder (B17).
8. **B12** can run on build 12 at any time, and again after 5.

## What needs a person
One list, grouped by what has to be at hand. Everything else runs unattended.
Times are guesses.

**Any handheld, about 10 minutes**
1. Manage > Software > Updates with an update file on the card: is the text the right way up,
   and are A and B the printed buttons? Install with a real A.
2. Hold power until it is off while it says "INSTALLING", turn it on, install again.
3. Turn it off, hold L2 and R2 while turning it on, and go back to the previous build.
   A has no previous build now, so not there. From the build after 20 on also without a
   previous build: the screen says how to repair from the update file. Do that with the cable
   ([steps](ONE_BUILD_UPDATE.md#rescue-tool), "Needs C").
4. Turn it on and choose a game before the first second is over. It starts, and
   its first sound is at the saved volume.
5. Close and open the lid in a game: silent when closed, same loudness when open.
6. Restart from off with the power key five times, for the cold start time.
   6b. Film one of them with a phone at 240 frames a second, from the key press
   to the first lit menu. It gives the time before the counter starts and the
   time of the first light, which no log has. **This waits for the end of the
   [boot roadmap](BOOT_STAGES.md#next-boot-work)**, with PaperPlane filmed the same way.

**Beside A, first starts from memory, nothing installed** (each comes back to the installed build with the power button if it hangs)
- `card_find`, before a build with it goes out ([why](BOOT_STAGES.md#linux-finds-the-card)): a start from power-off (a start from memory finds a card that is awake), two other makes of card in the first slot, a card in the
  second slot, both at the start and pushed in later, and Wi-Fi joins after a start. Its times and one ordinary standby on A are done (2026-12-25).
- The same helper in an ordinary start: the log says "Checking disk(s): /dev/mmcblk0p1" every time, and the menu, storage and applications come when they did before. In no build yet.

**With headphones, a USB headset and a Bluetooth headset, about 10 minutes**
7. Plug in and pull out during play: the sound moves each time and never jumps in
   loudness. The same for each headset.
   Bluetooth needs a build with the [headset fixes](AUDIO_SESSION.md#bluetooth-headsets):
   builds 11 to 13 are silent. It starts at the saved volume, on AAC and on SBC.
   Two units can check the radio without a person ([how](AUDIO_SESSION.md#two-units)).
   After the speaker has passed at 48 ms (section 2, item 3): a heavy game on the
   headphones at 64 and 48 ms, listening for crackles.
   Then close the lid on a game with sound from the speaker, switch the headset on, open the lid, switch the headset off: the speaker plays again.

**With the 8BitDo pad, about 5 minutes**
8. Pair it from Manage > Network > Bluetooth, switch it off and on, forget it (section 2, item 4).

**With a Wi-Fi password, about 5 minutes**
9. Manage > Network > Wi-Fi: join, then a wrong password, then PortMaster after a restart (section 2, item 7).

**With a TV and an HDMI cable, about 15 minutes, not in build 20**
10. TV1 to TV13 in [HDMI](HDMI.md#on-a-handheld): menu, games and a film on the TV, plugged in and pulled out while they run. Needs a build with `hdmi_modules=1 tv_out=1`, after `hdmi_modules` has had its own start-up trial.

**Watching the screen on B, about 15 minutes**
11. First light (P2) and how films look (B17, item 4).

**Watching and listening on A, about 10 minutes**
11b. Press a button when the bar breaks, then hear or record the tones (A1).

**Listening on B, about 20 minutes**
Two Saturn games, ten minutes each, with the new sound setting (B18, step 3), then
load a save made on the other setting and hear whether the sound comes back.

**With B's card and the Mac's card reader**
12. Approve or refuse a [loader](LOADER_START.md) by its exact digest, and later the [deep sleep](DEEP_SLEEP.md) one. A bad one leaves B dark until the card is rewritten in the reader.
13. The [USB rescue checks](FEL.md#device-checks-for-dani). `sunxi-fel` is built on the Mac in `kernel/work/fel/`.

**Everyday use, any handheld, about 20 minutes**

14. Select+Start leaves a game, also within a second of starting it and pressed twice.
    The menu comes back once, on the same row.
15. Lid closed and opened quickly in a game, sleep, wake, and Quit > Shutdown. The save
    is there each time.
16. One game of every kind (RetroArch, PSP, DS, OpenBOR, a port), a film, music and a
    book: picture, sound, brightness and volume keys, and a controller pulled out.
17. Charging stops at the limit and starts again below it.

**Only with a spare card and a way to rewrite it**

18. A power cut during an update, a build that doesn't start, and repair with L2 + R2.

## 1. Build (Mac)
The next build needs an [empty volume pair](SOURCE_SYSTEM_HANDOFF.md#reuse-before-rebuilding), so every stage runs again. This is the one list of what may not be reused from build 13:

| Rebuild | Because of |
| --- | --- |
| Base, on a fresh Buildroot volume, and with it everything below | `buildroot.patch` (coreutils, kmod, HarfBuzz, Bash) |
| Kernel and modules | The exFAT rename fix |
| RetroArch | Fewer libraries, `bird-pipewire.patch`, and the new `bird-exact.patch` and `bird-input.patch` |
| Cores Yabasanshiro, Gearsystem, Genesis Plus GX, Beetle PCE Fast, Gambatte, Snes9x | Their state and loading patches. Nestopia is unchanged and only gets the new run-ahead check |

Watch for these:

- RetroArch with all its patches and the committed flags compiles, links and starts (**guest**, 20448d30, Ubuntu's GCC 13, FFmpeg 6.1.1 and PipeWire 1.0.5). There it saved and resumed a game in each of the six cores below, and refused run-ahead only for Genesis Plus GX. The kernel with the exFAT fix built too, and each with `panel_rates=1` and `panel_light=1` (Dot, **host**, e10b1b5, same inputs since). Not covered: the pinned SDK, PipeWire 1.2.8, picture, sound and buttons.
- Cores with new patches: Yabasanshiro, Gearsystem, Genesis Plus GX, Beetle PCE Fast, Gambatte and Snes9x. Their checks run in the `cores` stage and must pass on AArch64. The committed cores.sh built the last five and Nestopia together at 842de7ce, and every check in it passed, but with Ubuntu's GCC 13 and under qemu-user (**guest**).
- Run test-bird-kiosk.sh with the SYSTEM tree.
- [First cuts](COMPONENTS.md#first-cuts): coreutils, kmod, HarfBuzz and Bash changed `buildroot.patch`, so the base needs a fresh Buildroot volume. The set of source archives is the same, so its lock must still match. RetroArch only needs its own rebuild. The prune step prints each tool set it dropped and stops on one that matches nothing.
- With the PipeWire 1.6 update: also build it without GSettings, by adding to `buildroot.patch` the change of `-Dgsettings=enabled` to `-Dgsettings=disabled` in `package/pipewire/pipewire.mk` (line 181 in 2025.02.20). Its Pulse module then no longer opens GLib in the sound process. Check with `load-map.py --system` that the module needs no libgio.
- The [start-cost](../tools/a53/README.md#start-cost-isolated-lab-only) lines for build 12 [are taken](BASELINE.md#program-starts); C's raw lines are in the Mac's `kernel/work/release-main/start-12.jsonl`. On the build with the cuts, take the same with `--arm cut`, and `sha256sum` of 64 MiB of zeros in `/tmp`, second run counted, against 187 ms. If it is slower, the kernel's hash sockets are missing: revert the coreutils commit.
- With the cuts installed: applications ready against 1564 ms and Game Boy hand-over to sound against 0.10 s ([baseline](BASELINE.md)), lsmod as before, a film with subtitles, one port, sound in a game over HDMI and a headset, and an SSH shell with arrow keys. In a RetroArch game and in a film, press and hold both volume keys, and the same with Menu held: the message appears at each step and ends on the level that holds. At the menu no shell starts for a key except bird-volume.sh.
- After the next `console-multilib` build: `python3 tools/system/load-map.py --system SYSTEM > /tmp/load-map.json`, with SYSTEM the image (needs unsquashfs) or its folder. If it stops on an unclaimed file, add its path to a row of `load-map.tsv` and run it again. Commit the table and `load-map-sizes.tsv`, which then hold real sizes. In the JSON, read `missing` (a library nobody ships) and `blocked` (what still links to a library marked remove) before acting on the [first cuts](COMPONENTS.md#first-cuts).
- `usr/lib/bird-import` holds the three Python files and the device's python3 imports `import_screen`. With `BIRD_ALPHA_PARTS=1`, seven parts.
- Start one game the script way (the run-content.sh fallback), after 2876618 removed six files.
- The `cores` stage now runs [check-runahead.py](RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames) on Nestopia, Snes9x, Gambatte, Beetle PCE Fast and Gearsystem, and stops if one of them isn't exact. Run it once by hand on the canonical mGBA and Genesis Plus GX: it exits 0.

**The build after 20** also needs fresh volumes, `bird-source-2025.02.21` and its
`-armhf` pair: the [upstream security fixes](UPSTREAM_SECURITY_REVIEW.md#taken-for-the-build-after-20)
change Buildroot, FFmpeg, two kernel files and the reader. A Docker trial build of
`8d04ab9c` passed in the guest (2026-12-25); no unit has run them.

## 2. On C, first install (safety and sound)
1. Done on build 11 (2026-12-22): no `deep`, boot, memory, saved volume, volume keys, RetroArch, MPV, a port and a 32-bit client ([results](AUDIO_SESSION.md#on-c)).
2. Not covered on build 11: sound in DraStic and in a real PSP game (PPSSPP only opened a dummy file), a game queued before boot, headphones in and out during play, lid closed (muted) and open (same level), USB and Bluetooth headsets.
3. RetroArch: [press to sound](AUDIO_SESSION.md#measuring-it-on-a-unit) at 64, 48 and 40 ms and SDL's default against 1024 samples, speaker and headphones, then pause, fast-forward and rewind. Needs the first build with this `bird-pipewire.patch`. First check that the patch took: in a RetroArch game `chrt -p` or `/proc/PID/task/*/sched` shows its `data-loop.0` at real-time 83 (normal on build 12). The defaults change only after this passes; for ports the code is `tools/system/sound-ports.patch`, for RetroArch it is one setting ([what to watch](AUDIO_SESSION.md#review-of-the-smaller-buffers)).
4. Manage > Network > Bluetooth with Bluetooth off: first frame, D-pad, B returns to the same row. Switch it on, pair a classic pad and the 8BitDo, switch the pad off and on (the row follows), B during a search, X twice forgets.
5. Atari 2600 and Spectrum 128K: play, leave, resume, listen to the first second for a click.
6. Core parking (21d896c), after it passed on B: with the lid closed all four cores stay online, and waking is no slower. Read only, change no CPU state by hand.
7. Manage > Network > Wi-Fi (8c2534e): the first names appear within about 2 s and the list fills on screen (the first scan is empty in builds 12 and 13), join a WPA2 network, once picked within 2 s, a wrong password leaves the working profile alone, then restart and open PortMaster: it reconnects with the saved network without asking (Wi-Fi is off in the menu by design, so nothing connects before that). With the fixed script from RAM on C, a WPA2 join and the reconnect PortMaster uses passed (2026-12-23). Owed on the installed build: the list, a join, a wrong password (refused after about 7 s), and the reconnect after a real restart. After leaving, the radio and stack are off and `/run/bird/network-request` is gone. No network name or password in `Bird/log`. On a card without Wi-Fi the row goes straight back to the menu. The rest is in [WIFI](WIFI.md).
8. Saves after an update ([contract](DATA_V1.md#managed-core-ownership)). Build 12 on C and B, 2026-12-22: made-up GBA and GB battery files and half-way GBA, GB, 2600 and Spectrum games came over, opened and resumed, with every old file unchanged. B's 79 new files came with no "could not". Build 13 on C, back to 12 and forward again: every file unchanged. Still owed: a real in-game save, and, with a person, a power cut on B within 10 seconds of the first menu after an install.
9. A game queued before boot has sound at the saved volume ([start-up](AUDIO_SESSION.md#start-up)). Needs a person: USB is up too late to queue one. The rest of build 12's start-up is [measured](BASELINE.md).
10. After the 32-bit emulators were removed: one GBA, PlayStation and DS game open with their saves, a PortMaster port with a 32-bit binary and one Box86 port start with sound, and one port that uses RetroArch (2048) starts. Old `.dsv` files keep their hashes. On build 13 on C the GBA games opened with their saves and Box86 starts. C has no PlayStation or DS game and no port, so the rest needs B.
11. PipeWire 1.6.12 ([what passed on A](AUDIO_SESSION.md#pipewire-1612)), on any unit with the first build that has it:
    - Memory after use, against build 13: the same steps on both after a fresh restart (30 s at the menu, three Game Boy starts, five minutes of one game, MPV for a minute, 30 s at the menu), then PSS of `pipewire`, twice each. Pass: at most 250 KiB more at both menu readings.
    - One real port has sound, and the log of `pipewire` has no error.
    - Bluetooth, once A and C both run the build, with A playing and C as the headset: [the two-unit check](AUDIO_SESSION.md#two-units). If it fails, [undo the update](AUDIO_SESSION.md#pipewire-1612).
12. PortMaster and ports (2026-12-23 fixes): time from A to its menu with a saved network, twice, and once without one. Leave during the connecting. Install a port, and see it in the list without a restart. The supervisor log shows one `supervisor boot_id` line for that start and `library index after=portmaster`. Copy a game over USB, restart, stay on its system page and see it appear about 9 s in with the same game still selected ([how](LIBRARY_INDEX.md#a-new-list-behind-an-open-menu)); hold the D-pad through that moment once. A fresh 6 Feet Under prepares itself and plays with sound. Then the [port messages](../ACTIVE_PATH.md#ports-that-do-not-run): start a port that needs files without them, one whose runtime was moved out of `PortMaster/libs`, and one with a plain folder in place of `PortMaster`. The text is readable over the closed game, A or B returns to the menu at the same row, and a normal port that is left shows nothing.
13. The 32-bit libraries in their part (after build 22, [design](CHOICES.md#the-32-bit-libraries-moved-into-their-part)):
    update a card with PortMaster to that build. The part is there, a 32-bit port and a Box86 port play with sound, and
    PortMaster still lists 32-bit ports. Delete "32-bit ports": that port now says it is not on this card, a 64-bit one
    plays. Add it again, then go back to the older build and start both.

## 3. On B (speed and power)
- **B1 Kiosk timing:** done on A. [No clear gain in games](FRAME_LATENCY.md#the-kiosk-that-waits-only-while-it-helps-a-build-13), so it is off on `main`. Left for later: a port that draws a steady 60 a second.
- **M1 The new menu (default build):** [what to expect](MENU.md). Builds up to 15 have these rows in Tools.
  1. Boot, launch, return and `bird-nav-latency.py` against build 15: no change expected. Home draws seven rows, nine with an app under Create and Tools.
  2. Home has no Create or Tools until an app is on them; then both come in between Watch and Recent. Every page opens, B returns to its row, and nothing says it is empty.
  3. Settings with A and with left and right: MENU DIMMING agrees with `bird-dim status`, POWER writes `Bird/state/power-mode` and the next game logs `Bird power mode=`, CHARGE LIMIT and PASSTHROUGH reach the charger. All values are there after coming back from Bluetooth.
  4. Quit > Sleep: the screen goes dark, power wakes it on the same row, and closing the lid during it is harmless.
  5. Home tiles: swap two, put Favorites on the fifth. Create is then absent from Manage while it is empty. Restart: how long after the first picture do the tiles change?
  6. Y on a song, an album, a system and PortMaster, then Favorites. B from each returns to Favorites. Restart: all are there.
- **M3 Rows of installed apps:** [the rules](MENU.md#rows-of-installed-apps).
  1. Without apps, against the build before: first picture, step in a list and return from a game, no change expected.
  2. With 32 rows in the list: the same three, and how long after a cold start the rows come.
  3. Open an app, come back to its row, find it in Recent, press Y on it. Remove it: row and entries are gone. Install it again: they are back.
- **M4 Game pictures:** [the rules](MENU.md#game-pictures).
  1. Without the scraper, against the build before: first picture, step in a list and return from a game, no change expected.
  2. With it and a scraped system: is the slide even, with no tear or jump? How long from rest to a drawn picture, first game and later ones?
  3. Hold down through a long list with the panel open: as fast as with Pictures off. Press during the slide: the step comes at once.
  4. Play from the open panel and come back: the list is at the left in the first picture, the game's picture follows.
  5. Behind: how long from rest to a changed screen, and is B out of the list as fast as with Pictures off? In rows: a step and a page turn against off.
  6. Start with and without `launcher/bird-pictures.h` in the early menu: about 0.35 ms is expected.
- **M6 Chevrons around values:** Manage > Content, Battery and Home tiles show `<` and `>` around each value, clear at arm's length, also on the longest row in each language.
- **M7 Kid and kiosk mode:** [the rules](MENU.md#locking-the-menu). L1 L2 R1 R2 and Select locks and unlocks, also with the card just in; in Kids only Favorites and Quit, B never reaches a full list; still locked after a restart and after a game. In a RetroArch, a PSP and a DS game the menu button opens nothing while locked. Set an unlock code: a wrong one stays locked, the right one unlocks.
- **M8 Search:** [the rules](MENU.md#search). Menu > Search: type a few letters quickly and watch that every press shows at once, with the whole library. Play a result and leave the game: the same letters and row are back. Menu from the keyboard and B back. Do the letters read well at arm's length?
- **M10 Quick panel:** [the rules](MENU.md#the-quick-panel). Menu opens it at once on Home, in a game list with pictures and over one theme; B leaves the screen exactly as it was. Brightness changes in the panel and by Menu + volume. Search and B come back to the same row. Wi-Fi and Sleep from the panel return to that row. Press Menu as early as the buttons work after power on. With Screensaver on, leave the panel open for two minutes.
- **M9 Collections:** [the rules](COLLECTIONS.md). Host-tested only.
  1. Against the build before: first picture, step in a list and return from a game, no change expected.
  2. Does the printed Y open "Add to" and the printed X pick a random game? In the keyboard, which printed button is "Y PAGE"? The Wi-Fi screen numbers X and Y the other way round from the menu, so one of them may name the wrong one.
  3. Make, fill, rename and delete a collection. Restart: all is there. How long from A on New collection to the keyboard, and from START back to the menu?
  4. Start a song from a collection with several: it plays on, the bumpers skip, and the chosen song is first.
  5. Rename a listed game on a computer after one start with it listed, start twice: it is still in the list.
- **M9 Emulator and power:** [the rules](MENU.md#emulator-and-power). Start on Game Boy, choose mGBA, play: it offers to bring the save (SC1). Start on one game, choose Saver, and see `scaling_max_freq` drop in it and not in the next game. Mega Drive with PicoDrive and one arcade game with the other core start. Also from a search result and after a restart.
- **SC1 to SC3 [Saves that move with the emulator](SAVE_CARRY.md)**, a build after 20, a test game only. **SC1** Game Boy with a save: choose mGBA,
  BRING IT ALONG, the save is there. Play on and save, go back to Gambatte: WHICH SAVE DO YOU WANT? with two dates, mGBA lit, and its save loads.
  B at a question returns to the menu and it asks again. Leave a game right after its
  first save, switch the emulator at once and start it again: the save is offered. Also as the very first game after a start. **SC2** An arcade game with a save: THE SAVE STAYS BEHIND,
  and it is back after switching back. Power off while a question stands, once for a game that `run-content.sh` starts: how long does it take? **SC3** Time from A to the first picture of a game nobody switched, before and after.
- **PL1 to PL10 Players:** [the list](PLAYERS.md#on-a-handheld). PL2 (each system keeps two people's saves apart) ran on C with 20 for seven systems: none mixed. The others are owed.
- **M5 Languages:** [the rules](LANGUAGES.md). The card needs `Bird/languages/es.birdlang` and `pt.birdlang`, from `generate-launcher-menu.py --languages`.
  1. In English, against the build before: first picture, step in a list and return from a game, no change expected.
  2. Change to Español: the whole screen at once? Go through Manage: every accent readable, nothing cut off.
  3. Restart: how long is English visible before the words change? Play a game and come back: Spanish from the first picture.
  4. A on Language: choose another on the screen, and the menu comes back in it on the same row. X removes one. Downloading needs a published release.
- **M2 Does the boot ROM use the clock's words?** **Answered on A, 2026-12-24: no.** `rom-facts.py` found the ROM that [BOOT_ROM](BOOT_ROM.md) read, and it never touches 0x07000100 to 0x0700013c. Whether [the tiles](MENU.md#the-first-picture) move there is the menu work's call.
- **B2b Rows of parts left out:** with a file holding the lines `bird-choices 1`, `-portmaster-runtime` and `-save-import`, PORTMASTER and IMPORT SAVES are gone, and so is the page Saves. Still right on the first frame after a game.
- **B3 Power modes:** [passed on C](GAMING_STACK.md) in Gambatte and, for performance, Dreamcast on build 12. Left: Saver lowers `scaling_max_freq` about 3 s into Gambatte, Snes9x, mGBA and Genesis Plus GX, and it is back at `cpuinfo_max_freq` at the menu after a normal exit, a forced stop and a killed bird-scope. Performance: GPU governor `performance` in N64 and Dreamcast, `simple_ondemand` at the menu. Balanced: `/run/bird/perf.state` never appears. Battery: ten minutes each, ABBA, unplugged.
- **B4 Heat (f7158aa):** both trips bind on B, and the 60 °C step [slows nothing](GAMING_STACK.md#hardware-facts-that-shape-policy). Left: thirty minutes of a heavy game with the clock logged. Under 70 °C it stays at 1416 MHz; above, it drops and comes back.
- **B5 Screen rates, the look (no build, no install, about 2 minutes, needs dani watching):** the installed
  kernel of build 17 and newer already retimes with the panel on, and
  [refresh-look](../tools/a53/README.md#a-look-at-another-refresh-isolated-lab-only) `--console` asks it for each
  console's rate without the rates being in the panel's file. Nothing is written to the card. Original panel only;
  it refuses any other. A revised (v2) panel needs its own look before it gets records.
  1. **Whoever has the unit** (C has build 17, A has 18): copy `refresh-look`, built as in the README, to `/tmp`
     over USB. Check charge (20% or more). Menu on screen, no game or app. `bird-dim off`.
  2. **dani** picks the unit up and watches the screen. Then run `/tmp/refresh-look --console >/tmp/refresh.json`.
     It takes about 70 seconds: 60.00 for 3 s, then for each rate 8 s of it and 3 s of 60.00 again. The large number
     is the rate being shown, without its point: 6000, 5973, 6010, 5992, 5983, 5000, 4970. A white block moves
     across.
  3. **What to look for:** a dark, rolled or torn moment when the number changes; while it stays, flicker (most
     likely at 5000 and 4970), lines or shimmer, changed colors, or a missing edge of the thin white frame. **To
     stop, press any button** (not power): 60 Hz comes back at once, and the number that was up is the finding. If
     the screen stays wrong, hold power until off and start again. Nothing persists.
  4. **Whoever has the unit** then reads `/tmp/refresh.json` and runs `bird-dim on`. Passed: `"end":"done"`,
     `"restored":true`, every stay `"missed":0`, `ms.p50` within 0.05 of 1000 / `hz` (16.74, 16.64, 16.69, 16.71,
     20.00, 20.12, so the panel really took the totals) and `switch_ms` under 100 (a full mode switch is over 200).
  **Ran on A, 2026-12-24 (isolated, build 18, n=1 each):** every number passed: 0 missed at 59.73, 60.10, 59.92, 59.83, 50.00 and
  49.70 Hz, switches 67 to 74 ms there and 50 to 54 back, mode restored. dani watched and saw no difference between
  any of them, 50.00 and 49.70 included. **B5 passed on A.**
- **B5d Screen rates in games (trial kernel from the build-20 tree with `panel_rates=1`, started from memory):**
  nothing here needs dani except the lid, in step 4. `panel_rates` stays 0 in
  [kernel.sh](../tools/system/kernel.sh) until this passes; then it becomes 1. The control is a kernel from the same
  tree as it is (`panel_rates=0`), also from memory. Build 19 is no control: build 20 changes how RetroArch starts.
  0. `cat /sys/bus/spi/devices/spi0.0/panel_id` prints 305201, the original panel. Any other: stop.
  1. Menu on screen, `bird-dim off`: `/tmp/refresh-look --console >/tmp/refresh.json`, with B5's pass marks. Nobody
     has to watch. This is the first run on a unit of the totals written from the interrupt.
  2. Start and leave a GBA game 20 times. With `echo 2 >/sys/module/drm/parameters/debug` around one of them, the
     kernel log says "Retiming to 826 x 527 totals", then "813 x 533", with no "Disabling the CRTC" in between. Then
     `echo 0` to the same file.
  3. Cost of the switch: GBA launch and return with `bird-bench.py`, trial against control, ABBA. The new totals are
     written in the blank that already ends the mode set, so expect no difference.
  4. After each of these the panel is back at 813 x 533: a normal exit, the exit chord, a killed RetroArch, a killed
     RetroArch with `/run/bird/quick-close` present, and the lid closed and opened during the game and at the menu.
     To read it, `echo 2` as above before the way out: the last "Retiming to" or mode line names it.
  5. A GBA, a SNES and a 50 Hz game, ten minutes each: the log line "Content mode" names the record, no sound
     crackle, no late pictures in `play-trace`.
- **B5b 120 Hz first look, needs dani watching:** one minute, then back to 60 Hz. B already advertises the 52 MHz mode, so this needs no trial build, only [refresh-look](../tools/a53/README.md#a-look-at-another-refresh-isolated-lab-only) over SSH with the menu on screen. Without arguments it shows 60 Hz for three seconds, 120 Hz for a minute and 60 Hz again. Any button stops it and brings 60 Hz back. It refuses a panel that isn't the original.
  1. dani watches for flicker, lines, wrong colors, a shifted picture, and how long the screen is dark at each switch. Any of these: press any button. At 120 Hz the upper white block should move clearly smoother than the lower one.
  2. Vblank intervals are about 8.33 ms during the minute and 16.67 ms after it. The menu comes back and takes buttons.
  3. It is a look, not a change of default. The rest is the [physical screen gate](DISPLAY_REFRESH_PROPOSAL.md#needs-mac-physical-screen-gate).
  **Ran on A, 2026-12-24 (isolated, build 18, n=1): passed as a look.** 7,201 refreshes at 120.00 Hz, 0 missed, 8.33 ms (7.95 to
  8.72). The full mode switch took 413 ms there and 437 back. dani saw the upper block clearer than the lower one and named no fault.
- **B5c 60 to 120 Hz with the screen on (trial kernel, `panel_rates=2`):** the mode list has twelve extra 720 x 480 modes on the original panel, six of them at 52 MHz. `refresh-look --home 26000:826x527 --look 52000:826x527 --swaps 20 --seconds 3` switches 20 times. `switch_ms` stays near one refresh instead of about 250. The log says "Retiming to" and never "Disabling the CRTC". dani looks for a flash, a roll or a dark moment. Any of these: 120 Hz goes back to the full switch.
- **P1 Panel ID only in setup (h700-panel-id.patch, default kernel):** the canonical kernel build ends with both display trees at their pinned hashes. On A, B and C the picture comes up as before, `cat /sys/bus/spi/devices/spi0.0/panel_id` prints 305201 with the screen on, and the start log has no "MIPI Display ID" line. Compare `bird-bench.py boot` with the baseline. Open the file twenty times during a game: no glitch. Setup does not use it yet ([PROVISIONING](PROVISIONING.md#which-panel-source-and-host-only)).
- **P3 Built-in inputs without checks (default build):** the menu takes buttons at the first picture and its log says `input /dev/input/event4`. The same after leaving a game, and with a USB pad plugged in from the start. Lid closed and opened, volume and power keys in a game, buttons in a film, L2 and R2 at power-on. With the HDMI tree: a TV keeps standby away, and without one the lid still works. Every new kernel first passes `tools/cloud/check-boot-order.py`, because the numbers now stand alone.
- **P4 Saves right after a rename (exfat-rename.patch, default kernel):** the patch applies with no fuzz and the canonical build ends. On B, save a state in a game whose state name is shorter than its temporary name by a [15-character step](CLOUD_SAVE_BOUNDARIES.md#cause-and-fix-2026-12-22), hold power until off within 5 seconds, put the card in the Mac and run `diskutil unmount` and `fsck_exfat -n` on BIRD-DATA: no file is reported. Do the same once on build 12 to see it fail. Until this kernel is on a unit, answer no when a repair tool offers to delete a file on its card: birdOS can still read it, and a clean shutdown puts it right.
- **P4b What a save costs (exfat-replace.patch, exfat-new-file.patch):** with the build after 20 and with 19 or 20 on the same unit and card: the time of one save and one state, 20 times each, from leaving a game to the menu, a start, and a changed setting. The patch adds no card write, so nothing should change. **Done with the kernels on A from memory, 2026-12-25:** two kernels the same but for exfat-new-file.patch, two runs of each in turn. A new 32 KB save 15 and 12 ms without, 74 and 13 with; a 2 MB state 117 and 120, then 118 and 119; 48 MB read while saves go on 5,225 and 5,155, then 6,254 and 5,377, the longest wait in it 624 and 855, then 718 and 874. Starts are level (five each: menu 93 and 92, applications 440 and 440). No cost beyond the card's own spread, but two runs can't rule out a small one. Still owed: a save while a game loads from the card: the load must take as long as with 20. **Five more runs each, 2026-12-25** (medians of the starts' medians, ms; before, with exfat-new-file.patch, with the first exfat-deleted-name.patch): menu 94, 94, 92.5; applications 450 each; new 32 KB save 12.7, 13.0, 11.3; the same save again 18.0, 18.1, **49.6** (16 to 129); a new 2 MB state 115, 119, 117; 48 MB load while saving 5,196, 5,100, 5,449; 100 deletes 7.0, 6.3, **28.5**; 400 deletes 19, 19, **94** (worst 750). So exfat-new-file.patch costs nothing measurable, and the other one was written anew. **The second form of exfat-deleted-name.patch, 2026-12-25** (kernels of 5c51407f that differ only in it, ten starts from memory, five each in turn; without, with): menu 84, 84; storage 272, 268; applications 440, 440; new 32 KB save 10.9, 12.9 (10.2 to 16.8, 9.5 to 41.0); the same save again 21.2, 16.4; a new 2 MB state 116.0, 118.2, again 122.3, 121.4; setting 13.1, 12.9; 48 MB load alone 2,248, 2,256, while saving 5,284, 5,163; 100 deletes 6.09, 6.43 (the only row whose spreads don't touch); 400 deletes 18.2, 18.8; save after them 20.3, 21.2; `sync` after 100 deletes 4.4, 4.4. One save alone is 10 card writes and 73 sectors with both, and an idle minute none. Reading in play after 400 deletes without a sync is as without them. 100 deletes and a restart at once: 1.26, 1.27 s to the next menu, once each. No exFAT error in the kernel log, card check clean at the end. **Owed on a handheld:** an ordinary power off right after deletes, with a hand on the button afterwards: the next start finds the files gone and the card check is clean. And a real game's save and leaving a game, with the build.
- **P2 First light (separate trial build, `panel_light=1`, dani watching):** film ten cold starts of the baseline and ten of the trial in slow motion with the power light in view. Compare the first readable menu, and look for a white flash, lines or a fade. Then `refresh-look --swaps 5 --seconds 5` on both builds: `switch_ms` should drop by about 115. Lid closed and opened ten times. Any flash that the baseline doesn't have: the trial is rejected ([why](KERNEL_SPECIALIZATION.md#first-light)).
- **P2b Panel woken at driver start (separate trial build, `panel_early=1`):** the steps are in [BOOT_STAGES](BOOT_STAGES.md#next-boot-work). The status line can be read without a person. The shorter waits need dani watching for a flash, lines or a fade.
- **P5 Start checks and zstd kernel (default build):** after an update `kernel_pieces` is 1. On the second start `/dev/fsck.latest` says "fsck.fat skipped". Compare `bird-bench.py boot` with build 13: menu about 90 ms sooner, storage ready about 135 ms sooner (estimate). After BIRD was written in a card reader, the next start runs the full check once.
- **Every trial above and below:** record it with `play-trace --label GAME --arm NAME`, the control without `--arm`, in ABBA order, and keep the `compare` output. [Which reader covers what](../tools/a53/README.md#which-reader-covers-what).
- **B6 RetroArch late reading, with B19 and the short queue for GBA and PlayStation:** `late.py` runs all of it from memory and `latesum.py` judges it ([steps and pass marks](FRAME_LATENCY.md#trial-on-a-unit-check-b6)). Build 17 or newer, no rebuild. The same script tries 48 ms of sound (`sound`) and, with a RetroArch built after 2026-12-24, [the queue that shrinks](FRAME_LATENCY.md#the-queue-that-shrinks) (`shrink`).
- **B6d Button to light and sound on film, dani, not asked for yet:** 25 minutes after the trials, [what to film](PRESS_PATH.md#the-film-that-would-settle-the-total).
- **B6c RetroArch at 120 Hz (after B5b, B6):** add `video_swap_interval = "0"` to Nestopia's override. The log line says "Content mode: 720x480 at 120.00" with verbose logging, flips come every 16.67 ms and vblanks every 8.33, no black frames, normal game speed and sound. Battery over ten minutes against 60 Hz, ABBA. The menu is back at 60 Hz after every kind of exit.
- **A1 Step 0 of the game player, on A, after the start-up work (nothing installed):** build [light-race and codec-rate](../tools/a53/README.md#drawing-ahead-of-the-light-isolated-lab-only), copy them to `/tmp`, `bird-dim off`, menu on screen. Not on C: the busy loops keep every core at full load. (1) `light-race --sweep` three times, with someone pressing when the bar breaks. (2) `light-race`, then with `--busy 4`, ten minutes each. (3) `codec-rate`, then with `--busy 4`, recorded from the headphone socket and read with `codec_rate.py`, and once through the speaker by ear. Watch heat and battery. **Pass:** at rest and with busy loops `ahead_ms.least` stays above the sweep's `spare_ms`, `late`, `early` and `lost_pictures` are 0, every tone is `clean` in `steady` and `nudge`, `gaps` is 0 and `measured_hz` within 0.01%. A click in `jump` alone is fine: a game sets its rate before it starts. Then `bird-dim` back as it was, and a game with sound to see that all is as before.
- **B6b Games without the GPU (separate trial build):** the nine steps in [PLANE_DISPLAY](PLANE_DISPLAY.md#trial-on-b). After B6, because it raises the same delay.
- **B7 Core parking (21d896c):** `suspend.core_parking_required` reads 0, all cores are online with the lid closed, waking is no slower than before.
- **B8 RAM set:** the strap reads set 15, LPDDR4, 1100000 uV ([LPDDR3](LPDDR3.md)).
- **B9 Problem report:** on C, build 12: report-01 is saved, A returns to the same row, the kernel and menu log sections are filled and no game, pad or hardware address is in it. Still owed: press it twice: report-01, then report-02, A returns to the same row. Before that, play a game with an apostrophe in its name and connect a Bluetooth device. Read a report on the Mac: no game, Wi-Fi or Bluetooth name, address or serial number, and both the kernel and menu log sections are filled. Then fill BIRD-DATA: "REPORT NOT SAVED", the menu comes back, no `report.tmp` stays.
- **B10 mGBA, old core against new:** frame time and late frames, press to picture, sound in a 32768 Hz and a 65536 Hz game, one save, quit and resume, BIOS if present.
- **B11 Import saves:** with no old card it says so and returns. With a copy of a muOS card: counts, A copies, each save loads in its game, a second run finds nothing new. Hash the old card before and after on the Mac: every partition unchanged. Also import a game that was already tried on birdOS: its automatic state still opens first, so check what the player sees.
- **B12 What runs where:** [SCHEDULING](SCHEDULING.md#trial-on-b) steps 1 to 3 with [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only): its own cost, one trace of each baseline game plus Saturn and a port, then games on cores 1 to 3 against today's free placement in ABBA order. Traces from step 2 also fill G2 and the wakeups in G7. Never on C.
- **B13 PCSX-ReARMed, pinned against newer (one trial core, no other change):** build e18c574 with the [recipe changes](GAMING_STACK.md#pcsx-rearmed-version) on a branch and put it beside the pinned core.
  1. In an empty folder, `time ps-bench -n 2000 -w 300 CORE.so PROGRAM` for both at 1008 and 1416 MHz, median of five. PROGRAM is the built scene, or any PlayStation game on the card (it runs without buttons). Compare elapsed time: `ms` adds up all threads.
  2. Three games, one of them heavy in 3D and one with films, ABBA, 40 presses and 10 minutes each: frame time, late frames, press to picture, sound underruns, battery voltage, memory. Record each with `play-trace`.
  3. Launch time with the BIOS folder as shipped and with 50 files in it.
  4. A resume point and a memory card save made on the pinned core open in the newer one, and the other way round. No `pcsx-card2.mcd` appears.
  5. If all hold, PCSX with two images and no video thread, as in the short queue test. Adopt it only at a steady 60 fps.
- **B14 The program's own picture on the panel (trial kiosk, no other change):** build bird-kiosk with [kiosk-scanout.patch](../tools/cloud/frame-path/kiosk-scanout.patch) and put it beside the installed one ([why](FRAME_PATH.md#the-kiosk-change)). `BIRD_KIOSK_TEST_SCANOUT=0` is the control.
  1. First the installed kiosk with `BIRD_KIOSK_DEBUG=1` and a PPSSPP game: its log says "cannot be scanned out" for each picture. If it doesn't, stop and report the log.
  2. The trial kiosk says "Direct scan-out enabled" within the first second and doesn't go back, in PPSSPP, DraStic, OpenBOR, a film, an X11 port, a 32-bit port and a Box86 port. Colors, edges and size look the same as before.
  3. Volume and brightness bar up and away twenty times: no flash, and the log returns to "enabled". Lid closed and opened. Leave the game: the menu comes back, twenty times.
  4. `kiosk-latency --frames 1200` with `--work 0`, `8`, `12`, `14`, trial against control in ABBA order: `refreshes_without_new_frame` and `discarded` do not rise.
  5. The heaviest PSP game that misses frames, ten minutes each, ABBA with `play-trace`: late frames, GPU busy share, battery. Reject if the game itself draws fewer pictures.
  6. `CmaFree` in `/proc/meminfo` during the game and after it: at least 8 MB stay free, and it all comes back.
- **B15 Lighter film scaling (after B14):** a 720p and a 480p film with `--profile=fast` against without. dani compares sharpness and moving edges on the panel. Dropped pictures (`vo-drop-frame-count`), GPU busy share and battery over ten minutes. If nobody sees a difference it becomes the default.
- **B16 Newer Mesa (only if someone wants to reopen it):** the trial image and the bar to pass are in [MESA](MESA.md#if-it-is-tried-later).
- **B17 Films on the video decoder (separate trial build):** build it with the steps in [VIDEO_DECODE](VIDEO_DECODE.md#trial-on-b). Every comparison alternates old and new on the same film, unplugged, screen at the same brightness.
  1. **Idle first, no film.** The menu, a game and boot time as in the baseline. `lsmod` has no `sunxi_cedrus`. `CmaTotal` is 96 MB larger, `MemAvailable` within 2 MB of the baseline, and a game that fills memory (Dreamcast, PSP) runs as before.
  2. `time modprobe sunxi-cedrus`, then `/dev/video0` and `/dev/media0` exist and the kernel log has no warning.
  3. **Right pictures.** For one H.264, HEVC 8 and 10 bit, VP9, VP8 and MPEG-2 film: the trial build adds `BR2_PACKAGE_FFMPEG_FFMPEG=y`, then `ffmpeg -hwaccel drm -hwaccel_output_format drm_prime -i FILM -vf hwdownload,format=nv12 -frames:v 500 -f framemd5 -` equals the same command without the two `-hwaccel` options. Leave the 10-bit one out of the comparison, it is shown as 8 bit, and look at it instead. Include a 720-wide and a 1080p H.264 film: others saw errors with those.
  4. **On the plane.** Start MPV with the options in the document. It says "Using HW-overlay mode". dani looks for: right colors in an SD and an HD film against the old build, no green or shifted edge, subtitles and MPV's messages in front, no flash at the start, at a seek or on leaving, no tearing in a pan.
  5. **Numbers**, 1080p24 H.264 and HEVC, ten minutes each: CPU time of MPV from `/proc/PID/stat`, dropped pictures from MPV's status line, temperature, clock, the GPU's `runtime_status` (`suspended` while no subtitle changes), battery voltage and current. Time from start to first picture, and for a seek.
  6. **Memory while playing:** `CmaFree` and MPV's own memory for 720p, 1080p H.264, 1080p HEVC 10 bit and 1080p VP9. A 4K film falls back to the CPU at the start and says so. Fill memory with a game's leftovers first and start a film: the pool still empties in time.
  7. **Trouble.** Lid closed and opened in the middle of a film, 20 seeks in a row, a truncated file, leaving during the first second, 20 films one after the other. After each the next film plays. If the log says the decoder timed out, note the film and whether it needs a restart.
  8. With a TV ([HDMI](HDMI.md#on-a-handheld), TV6): the film plays under the kiosk with `--hwdec=drm`, and unplugging the TV in the middle doesn't end it.
- **B18 Saturn's sound chip in batches, and save states (one core, never on C):** `tools/system/build.sh fetch-cores yabasanshiro`, then `tools/system/build.sh cores yabasanshiro`. The build runs [check-saturn.py](../tools/system/check-saturn.py) itself: every line must say 0 frames differ and 0 after a resume. That is the first run on a real AArch64 processor, so stop and report if it doesn't. Put the core on B ([why](GAMING_STACK.md#saturns-sound-chip-in-batches)).
  1. The option goes in `/storage/.config/retroarch/config/YabaSanshiro/YabaSanshiro.opt` (folder name from the source, check it): `yabasanshiro_sound_thread = "batch"`. It counts from the next start of a game. Remove the line for the control. RetroArch rewrites the file, so change it with no game running.
  2. Two games, one in 3D, same scene, ABBA, 60 s each: `play-trace --label GAME --arm batch` against no arm, balanced mode, on battery. Expect the sound thread to fall well below the main thread. If it still "never sleeps", the game keeps the chip's interrupt on: note the game and try another.
  3. dani listens for ten minutes to each game on `batch`: no crackle, missing or late effects, music at the right speed, film sound in step.
  4. **Save states, whichever path wins** ([why](GAMING_STACK.md#saturn-save-states)). Before the new core goes in, keep one resume point made by the old one. With the new core, in both games and one with CD music: play until music and effects run, quit, resume, and listen for a minute. The same tune goes on and effects still sound. Do it ten times, a few of them while the game loads from disc: no hang. Save on `batch` and load on `follow`, and the other way round.
  5. The old resume point still opens and the game plays. Its music may be wrong until the game starts a new tune, as before.
  6. Reject `batch` if either game shows more late pictures, the main thread uses more CPU, or anything sounds different. If both pass, it becomes the default in saturn-sound.patch. Steps 4 and 5 are judged apart: a hang or an old state that no longer opens rejects saturn-state.patch.
- **B19 One preemptive frame (no rebuild, after B6):** Nestopia, then Snes9x, then Gambatte. With Gearsystem and Beetle PCE Fast these are the five cores that [play exactly from a restored state](RETROARCH_LATENCY.md#run-ahead-and-preemptive-frames). A disposable run with `run_ahead_enabled = "false"`, `preemptive_frames_enable = "true"` and `run_ahead_frames = "1"` applied after the managed settings, which otherwise write zero. Confirm the values in the log.
  1. ABBA with `play-trace --arm preempt`, 40 presses and 10 minutes each: press to flip should fall by about one refresh in a game that reacts a frame late.
  2. Late flips, above all on the frames with a press, which run the core twice. Longest frame, sound underruns, battery voltage.
  3. With late reading on as well. Reject the pair if presses now miss their flip.
  4. Save in the game, leave, start again: the save is there. Suspend and resume once.
  5. Genesis Plus GX and mGBA refuse it, whatever the setting: one start with it on plays normally and the log says why.
- **B21 Recent (default build):** [what to expect](RECENT_GAMES.md).
  1. Play three games, one started from Favorites. Recent lists them, newest first. A on the third goes on at the frame it was left. After it the list is back with that game first, and B goes Home. A song, a book and PortMaster join the same list.
  2. Menu and volume up twice from a row deep in a system: the brightness changes and the row is back.
  3. Manage > Content > RECENT LIST through 18, 36, OFF and 9, with a restart at OFF: Menu does nothing. At 9 the games played meanwhile are there.
  4. Start a game and hold power until it is off within two seconds. The earlier games are all listed.
  5. `bird-nav-latency.py -n 40 --button menu` against the D-pad on the same build. Then `bird-bench.py` for boot, launch and return against build 12, with the list shown and hidden: no change expected, launch perhaps a little shorter.
- **B22 Idle cores that power down (trial loader and kernel, B only, never C):** [why and how](IDLE_POWER.md#idle-cores-that-power-down). After the loader trials of `direct` and deep sleep. The loader needs dani's yes by its digest.
  1. Before anything is built: `cat /sys/devices/soc0/revision` on A, B and C, read only. Note the low three bits in [C_RESTART](C_RESTART.md#what-powering-down-idle-cores-says-about-it).
  2. Build with the canonical compiler: `sleep/build.sh`, `idle/build.sh`, then the loader with `SLEEP_BL31=OUT/bl31-both.bin`. `SLEEP_INPUTS=DIR python3 kernel/rocknix/tests/test-uboot-cpu-idle.py` passes. The kernel gets h700-cpu-idle.patch and both display trees cpu-idle.dtso. Start it from USB first, like deep sleep.
  3. The new kernel on **today's** loader: `/sys/devices/system/cpu/cpuidle/current_driver` says `none`, and boot, menu and a game are as before.
  4. On the trial loader the driver is `psci_idle`, `cpu1/cpuidle/state1/default_status` is `disabled`, and `usage` stays 0 on all four cores through boot and a game. Deep sleep still passes its own trial.
  5. `core-wake` on cores 1, 2 and 3, first at a fixed clock, then on `ondemand`. `timer_us` and `wake_us` in `rest` against `off` is the real cost of a wake: put it into cpu-idle.dtso in place of 500. `held` equals `off`, or games can't have it.
  6. `idle_power.py OUT.json light=25 rest=1`, [unplugged and then charging](IDLE_POWER.md#measuring-it). The cores are without power most of the time, and `rest=1` draws less by more than its margin. If not, drop the whole thing.
  7. `bird-nav-latency.py` with the launcher on core 0 and the state on, against `base`: no slower. G1 in Gambatte, Snes9x and N64 with the request held (`exec 9>/dev/cpu_dma_latency; echo 0 >&9` in a shell that stays open): no change, and `play-trace` shows `powered_down_pct` 0 and no more late pictures, ABBA.
  8. An hour at the menu with the state on at a fixed clock, then an hour on `ondemand`. No restart, no hang, clean kernel log. Any restart: stop, keep the crash log, write it in C_RESTART.
- **B23 Three-level page tables (separate trial build, `va39=1` in tools/system/kernel.sh):** the canonical kernel and modules build, and nothing else changes ([why, and what to expect](KERNEL_SPECIALIZATION.md#three-level-page-tables)). Small gain at best, so any loss ends it.
  1. `play-trace` says `address_bits` 39. The menu comes up, `bird-bench.py boot` and `mem` are no worse than the baseline, and `PageTables` in `/proc/meminfo` at the menu is lower.
  2. Everything that maps memory its own way starts and plays ten minutes: PPSSPP, Crazy Taxi, Mario 64, a Saturn game, a DS game, a PlayStation game, GBA, a film, KOReader, OpenBOR, a 64-bit port, a 32-bit port, a Box86 and a Box64 port, one Mono port. Load a save state and leave each one normally. Any crash or refused start ends the trial: keep the log.
  3. PSP, Dreamcast, N64 and DS, same scene, two starts of each build in ABBA order, 60 s each: `play-trace --label GAME --arm va39`, then the same with `--tlb`. Reject if late pictures or CPU time rise. `TLB misses` should not change. Lower CPU time at the same misses is the gain.
  4. Game start and return to the menu, five each, against the baseline.
  5. Lid closed and opened in a game and at the menu, Bluetooth and Wi-Fi switched on, sound through the speaker.
- **B24 Snes9x that no file can end (core build, then default build):** `tools/system/build.sh fetch-cores snes9x`, then `tools/system/build.sh cores snes9x`. The build runs [check-snes9x.py](../tools/system/check-snes9x.py) itself. On B: one SNES game starts, plays, and resumes from a point the old core made ([why](RETROARCH_LATENCY.md#a-snes-file-may-not-end-the-program)).
- **B25 Only the pads that exist (default build):** [what changed](FRAME_LATENCY.md#what-retroarch-itself-costs-per-frame). The frontend builds with the canonical toolchain first. Its table is a computer's, so what counts here is that nothing is missing.
  1. In a SNES game with the built-in buttons: every button, and every hotkey with Menu held, also Menu held first and Menu pressed last. The volume and brightness keys as before.
  2. Start a two-player game, then connect a Bluetooth or USB pad while it runs: it plays as player two, and its own hotkeys work. Pull it out with a direction held: player two stops moving and player one plays on. Connect it again.
  3. The same with the pad connected before the start. With a third pad if one is at hand.
  4. `play-trace` in one Game Boy game against the build before, ABBA, ten minutes each: `retroarch` uses no more CPU time. Expect a few tenths of a percent of a core less.
- **B26 Resume points that keep everything (default build):** the [four state patches](RETROARCH_LATENCY.md#what-our-patches-add-to-the-state).
  1. Before installing, on build 12 or 13: a resume point in the middle of music in one Master System, Game Gear, Mega Drive (with FM music), PC Engine, Game Boy and Game Boy Color game.
  2. On the new build each of them opens. The sound may start over, and Master System and Game Gear music may be missing until the next tune.
  3. Leave each game mid-music and resume it: picture and music go on as if it had never stopped. In the Mega Drive game save in the game as well, leave and start again: the save is there.
- **B27 PSP without GPU waits:** passed on A with [PPSSPP 2.0.2](GAMING_STACK.md#wipeout-on-psp), 2026-12-24.
- **B28 Card and exFAT fixes (trial kernel):** rows 2, 5 and 8 of the [list](UPSTREAM_FIXES.md#take-next-in-this-order). The patches apply with no fuzz. On a disposable card: read speed as before, a save, a rename and a move between folders with `sync`, then `fsck.exfat` finds nothing. The error paths need a guest that fails a chosen read or write, not a handheld.
- **B29 Wi-Fi under load (trial kernel, not C):** rows 3 and 4. `iw dev wlan0 get power_save`, then 100 pings and a 50 MB copy each way, with saving on and off. Then an hour of copying: no lock-up and no runaway interrupt count in `/proc/interrupts`. Wi-Fi off and on ten times.
- **B30 Dreamcast sound and PipeWire's wake-up (one change at a time):** rows 6 and 7. The same minute of Soulcalibur and one other game: dropouts counted by PipeWire, late pictures, and dani listening. An old state opens.
- **B31 What 70% really is (read-only, each unit):** when charging stops at 70%, unplug and leave the menu open for 30 minutes, then read `voltage_now` and `capacity` of the battery. Around 3.9 V fits 70%. Close to 4.1 V means the gauge reads low. Do not change the limit.
- **B32 The end of the battery (reads only, on B, never C):** at which percent and voltage birdOS must [save and switch off](LOW_BATTERY.md). dani only unplugs it, plays, and charges it again.
  1. **A session, with B on USB** (stop anything else that uses B, the optimizer included, until step 3): `BIRD_USB_SLOT=2 ./bird-usb.sh ssh 'cat >/storage/battery_end.py' <tools/a53/battery_end.py`, then `BIRD_USB_SLOT=2 ./bird-usb.sh ssh 'systemd-run --unit=bird-battery-end python3 -B /storage/battery_end.py record /storage/battery-end.tsv'`. After a minute `tail -2 /storage/battery-end.tsv` shows a percent and millivolts. Say the percent: from 20% it takes one to two hours, from higher longer.
  2. **dani:** unplug B, start a game one may lose, best a heavy one (PlayStation, N64, Dreamcast or PSP), and play or leave it running with the lid open until it goes off by itself. Note whether it went off in one moment, or was dim or stuck first. Then plug it into the Mac and start it. Don't restart it before it dies: the recording ends at a restart.
  3. **A session:** `BIRD_USB_SLOT=2 ./bird-usb.sh ssh 'cat /storage/battery-end.tsv' >battery-end.tsv`, `python3 tools/a53/battery_end.py report battery-end.tsv`, delete both files on B, and check the card with `bird-usb.sh card`. The line `Levels:` goes into `bird-battery-empty.h`, on [its branch](LOW_BATTERY.md#where-it-stands). A second run with a light game is optional: then take the higher percent and voltages.
- **B33 What each part draws, in milliwatts (installed build, on A):** [one session of 45 minutes](IDLE_POWER.md#the-one-session-with-dani). Unplug once, plug into the computer once. It covers brightness, standby's dark screen, the CPU governor and floor, and the sticks.
- **B43 What an idle chip saves at its lowest voltage (optional and not planned: dani closed [the study](FRAME_POWER.md) on 2026-12-25; cable, nobody there, 24 minutes, on B or A):** [frame-rest](../tools/a53/README.md#power-inside-a-frame-isolated-lab-only), first run only. `frame_power.py read` says GO ON or KILLED for [a rest between frames](FRAME_POWER.md#the-smallest-experiment), and gives the first number in busy cores for the governor arm of B33. The second run, with a voltage change in every frame, only after GO ON and the coordinator's yes. Unplugged in B33's session, `--arms top,low --rounds 3` reads the same in millivolts.
- **B34 Music and paused films dim (the build after 16):** an album dims after a minute without a gap in the sound, and one press lights it and does its job. A film never dims while it plays, dims a minute after a pause, and is bright when it goes on. Standby and back in both.
- **B35 Speaker amplifier in standby (the build after 16, needs ears):** in a game with music, `touch /storage/bird-data/Bird/state/standby-amp`, then close and open the lid ten times at normal volume and ten with it loud. No pop either way, and no sound missing that bothers anyone. Then once each with headphones in, put in while asleep, and taken out while asleep: sound comes from the right place. `restored` in `suspend-latest.log` as before. `idle_power.py asleep` in standby shows what is left. If it pops, delete [bird-amp.h](../tools/system/bird-amp.h). If not, it becomes the default.
- **B36a PortMaster from an earlier build (a build with `ad00b9a1`):** on a card whose `ROMS/Ports/PortMaster/.bird-release-complete` was written by build 16 or older (or any other digest than this build's), open PortMaster and start an installed port. Both start, no message, and the folder keeps its mark, settings and runtimes.
- **B36 PortMaster after its own update (a build with the new `control.txt`, needs Wi-Fi):** open PortMaster and say yes to the update it offers. It restarts itself and may look at the system once for some seconds. Its list must still offer ports (not all "incompatible"). Leave, start one port twice and compare the second start with one before the update: no slower. `ls ROMS/Ports/PortMaster/device_info_*.env` may show one file from that first look, no newer one after the ports.
- **B37 Auto sleep under a sleeping handheld (a build after 17):** set Hardware > Sleep > Auto sleep to 5 min, unplugged. At the menu press power and leave it for 7 minutes: the screen stays dark. Wake it and touch nothing: it sleeps again after 5 to 10 minutes. The same with the lid.
- **B38 The charge limit while off (build 19 or later, A, about 4 hours, mostly waiting):** limit 70, battery 40 to 55%. (1) Quit > Shutdown with a wall charger in. It must stay off. (2) After 3 hours unplug, then start it and at once read `capacity`, `voltage_now` and `voltage_max` in `/sys/class/power_supply/battery/`. Expect about 4.0 V or less. The percentage is the finding: our gauge's 70% has read 4.10 V, so it may show well under 70. This run also answers B31: before step (1), let it charge to the cap once, unplug, leave the menu open 30 minutes and read the same two values. 4.2 V or near 100% means the voltage did not hold. `voltage_max` must read 4200000. Note a percentage that jumps to 100 while the voltage is near 4.0 V: the gauge counted the low voltage as full. (3) With it off and unplugged, put the cable in: does it start, and does the screen light? Again with the lid shut: about ten seconds after the start it must be asleep. [What it does and why](../tools/system/README.md#the-limit-while-switched-off).
- **B39 How a game's sound begins (the first build with it, needs ears):** play Crazy Taxi into a race, leave, and start it again five times: no click and no burst before the music, which fades in within about half a second and doesn't break. The same with Soulcalibur. A Game Boy and a SNES game, going on and from the beginning: nothing is missing at the start. [What it does and why](AUDIO_SESSION.md#how-a-games-sound-begins).
- **FEL, needs dani's hands:** the six checks in [FEL](FEL.md#device-checks-for-dani).

- **B40 The power light (build 19 or later, A, needs eyes):** Manage > Hardware > Battery > RED LIGHT AT shows 35%. Above that charge the light is steady green. Choose 50% with the battery under it: red at once, green again at a choice under the charge. With the cable in it follows the same rule. Sleep and wake: dark asleep, the right colour within 40 s. Note whether green and red are ever lit together. With a loader built after 2026-12-24: green from the moment it lights, never red, on a charged unit.

- **B41 The radio's controller can be bound again (any unit but B, a build with `bird-network.sh chip`, over USB):** the [recovery](WIFI.md#a-radio-that-didnt-answer-at-start) for a radio missed at start has not run on the real controller. With Wi-Fi closed and Bluetooth off: `echo 4021000.mmc >/sys/bus/platform/drivers/sunxi-mmc/unbind`, then the same name into `bind`. `dmesg` shows a new SDIO card at address 0001 on `mmc2`, `rtw88` loads, and Manage > Network > Wi-Fi lists networks. Then Bluetooth on finds devices.
- **B42 The early first game (build 20 or later, A or C):** a game chosen before the menu's shell is there starts beside it
  ([row 9](APPS_READY_PATH.md#what-could-change-ranked)). With build 19 and build 20's two start switches, A's shell takes over at 550 ms and applications are ready at 375. Off without
  the file `Bird/dev/first-game` on BIRD-DATA, and removing it takes it back. Use a card where nobody but the owner plays, no app takes part in
  games (Playtime), and the first entry of Recent is a Game Boy game from the first card. Any of these leaves the game to the shell, as today.

  **Part 1, times, needs no hands (starts from memory, USB, nothing installed).** Build [early-press](../tools/bench/early-press.c) with the
  compiler line of `bird-warm` in `early.sh`, put it into the trial's early archive, and add as last line of the trial's `mount-storage.sh`:
  `/usr/sbin/early-press /dev/input/event4 330 544 360 544 390 544 420 305 460 305 &`. That is up three times to Recent, A, and A on its first game
  (build 20 also has Recent on the Menu button; later builds have the quick panel there). The complete guest comes first:
  [first-press-docker.sh](../tools/cloud/README.md#first-press) runs both arms, a power cut in the early game and a press that comes too early,
  and says PASS or FAIL for each. On A it belongs to the first trial of build 20 from memory, after the plain starts. On the handheld eight starts without the file and eight with it, the first of each not counted. Per start:
  1. `dmesg` has `early-press code=305 at_us=`, and `/run/bird/initramfs-launcher.log` has `launch_request boot_ms=` right after it. No such
     line means that Recent was not there yet: press A later, the same for both arms.
  2. After the game, `Bird/log/stock-root-content-latest.log` has its stages in both arms (`Bird content stage=session-start uptime=`,
     `provider-start`). With the file the shell's log also says `bird first game owner=... joined`. Compare the press to `provider-start`, and
     to the first picture where the trial can see it: the game's files may take longer while the shell still loads.
  3. Leave with the exit chord (`14000 314+315` behind the other presses does it without hands). The menu is back on the same row, `/run/bird/first-game` ends in ` 0`, and the save is there.
  `systemctl is-system-running` says `starting` until that game ends, so wait for `applications ready` in the log and not for that.

  **It passes when** the game starts at least 100 ms sooner in the median, no start is later than the slowest without, and every game comes back
  to the menu.

  **Part 2, by hand, about 5 minutes (dani or anyone beside it, with the file, ordinary starts).** (1) Switch on, open Recent and press A as soon as the
  picture is there, three times: the game comes, sound too, the exit chord leads back to the row. (2) Once wait ten seconds before A: the
  same. (3) Once switch off with the power button in such a game: it saves and goes off, and the next start resumes there. (4) Once close
  the lid in it and open it again. Afterwards remove the file, or say that it may stay on for the next build.

- **B47 A first game beside the sound server (A, the first build with `bird-sound-gate.patch`; build 20 has neither half):**
  [what it is](AUDIO_SESSION.md#a-game-that-starts-beside-the-sound-server). Starts into a Game Boy game through Resume Game,
  eight without and eight with `Bird/dev/sound-late`. **Passes** when the picture comes at least 100 ms sooner in the median,
  every start has its sound from the first frame at the saved volume, and no game fails to start. Then once with PipeWire
  held back past 3 s: the game starts, silent. Then the same eight with `Bird/dev/first-game` as well.
  **First half done on A, not passed and closed:** the first picture comes 43 ms sooner in the median. Resume Game never takes the early first game's way,
  and neither does a card with an app that uses the play log (Battery), so the rest needs presses as in B42.
- **ST1 to ST5 The start without the menu** ([what it is](RECENT_GAMES.md#a-start-without-the-menu), build 22 at the
  earliest, after B47's numbers). Needed first: whoever starts the game keeps a time limit, so the picture can't stay
  for good (never turned on without it; agreed with the work on opening games: 10 s from the hand-over to the
  emulator's start, then the ordinary menu. Time a screen waits on the person, such as carrying a save over or a
  second card's question, doesn't count. The wait ends with TERM, never KILL: saves are adopted before the
  emulator starts); a trial build with
  `-DBIRD_STRAIGHT` and 2.5 KB more in the early menu's limit; `Bird/dev/resume-picture`; RESUME GAME: LAST.
  - **ST1** (A, no hands) Write the word into the clock's `nvmem` file from the running system and restart: black, the
    picture, the game; `black_frame_visible` in the log and no `first_frame_visible`; the word is 0 afterwards. Five
    starts with the word and five without: the game must not come later than with the menu shown first. Note the time
    from `storage_ready` to the hand-over with and without a kept picture.
  - **ST2** (A, no hands) A word for another release: menu. The picture's file deleted, or the state changed after it:
    the game's name, then the game. No note and RESUME GAME: ON: menu. Applications held back: the time limit ends it.
  - **ST3** (needs dani's hands) Switch off from inside a Game Boy game with the power button, then start: the word
    lasted over the switch-off. The same after a night off. A start made by plugging in the charger must not open the
    game.
  - **ST4** (needs dani's hands) Tap and hold buttons during such a start: the menu every time, and no game afterwards.
  - **ST5** (needs dani's eyes) The picture beside the game's own first frame, for a Game Boy, a GBA and a PlayStation
    game: size, place and dimming, and whether the jump or the moment of lit black before it bothers.

- **B44 An emulator read ahead (C, needs no hands, nothing installed, about an hour):** what
  [reading it before its game is chosen](APPS_READY_PATH.md#an-emulator-before-its-game-is-chosen) gains and costs with the real reader.
  [ahead.py](../tools/a53/gaming-trial/ahead.py) says at its top what it needs. A PSP game, an arcade one and last a Game Boy one, six times each way:
  `bash quiet.sh python3 -B ahead.py ahead.jsonl 6 PSP/X.iso CPS1/X.zip GB/X.gb`. On build 17 the emulators lie in SYSTEM, so the mount (measured by itself) is not in it.

  **It passes when** `ahead` brings PSP's first picture at least 0.25 s forward, and `usual-ahead` against `usual` too (only the emulator is out of memory, as after an ordinary start), `early` is no later than `none` for any game, `other` is no later than Game Boy's own
  `none`, `again` reads nothing from the card, a PSP start with `ahead` takes less than 0.5 MB from it (or its files are missing in the list), a press in the menu changes its picture no later beside the reader (middle within 2 ms, longest within one
  refresh, 17 ms), no press is missed, and with the reader beside them the middle of the sleeps is not later and a 32 KB read waits at most 10 ms more.

  With a build that has it: put the file `Bird/dev/emulator-ahead` on BIRD-DATA, start again (it is read once at the start), rest on PSP for two seconds, start a game. `/run/bird/log/init` says `bird-ahead start`
  once for each console, and `/proc/mounts` has the part. Scroll the list with box art while it reads. Delete an emulator right after resting on it: no refusal.
- **B48 The game under the cursor read ahead (C, a build with it, `Bird/dev/emulator-ahead`):** rest one second on a SNES or N64
  game not played since the start, then A; six times each, against the same without the rest (scroll to it and press at
  once). **Passes** when the picture comes at least 150 ms sooner in the median, resting through a list of 32 MB games
  makes no menu press later, and Battery shows no clear extra drain after ten minutes of browsing.
  [What it is](APPS_READY_PATH.md#the-game-under-the-cursor).
- **B45 Sleep, wake and Power held after the empty-battery change (the first build with it, any unit, by hand):** the switch is
  off, but [bird-standby](LOW_BATTERY.md#where-it-stands) changed for everybody. In a game: a short press sleeps and another
  wakes, the same with the lid; two quick presses leave it awake with sound and buttons; hold Power and it saves, goes off,
  and the next start goes on there. At the menu: sleep, wake and hold once each.
- **B46 A start from the charger (a build with `BIRD_CHARGER_START 1`, A, a wall charger, by hand, about 20 minutes):**
  (1) Shutdown, then put the charger in with the lid open: logo, menu for a moment, the battery for 5 s, dark. Read
  `power_reason` later: `on 0x04`. (2) Power: the menu at once. (3) Shutdown, charger out and in, lid shut: the same,
  dark. Open: the menu. (4) Again, then pull the charger: off within about 15 s. (5) Again with Power held as the
  charger goes in: the menu stays; note `power_reason`. (6) Restart from the menu after (2): an ordinary start.
  (7) Hold Power in a game, then charger in: no game opens; the next start by Power opens it. (8) Leave it on the
  charger until the lamp goes out: the percent is the limit. First of all, B38 step 1: Shutdown with the wall
  charger in stays off; then again with a nearly empty battery and a weak cable. If it starts again, stop there.
  [What it does](CHARGER_START.md#what-is-built).

## 4. Checks kept with their subject
Not repeated above. Each page holds the steps and what would reject the change.

| Subject | Steps | State |
| --- | --- | --- |
| Buttons and sticks | [INPUT_LATENCY](INPUT_LATENCY.md#needs-c) | Installed |
| Leaving a game | [RETURN_PATH](RETURN_PATH.md#needs-c) | Installed. Game Boy timed, DraStic, ports and the rare cases not |
| Power off, step by step (P1 to P5, the build after 19; P1, P2 and P4 on A and P5 on C without hands, P5 before a build with the changed RetroArch is signed, P3 with dani) | [POWER_OFF](POWER_OFF.md#marks) | Emulator and host test, on no unit |
| Goodbye at switching off (in no build, A, the first build with it; the panel switch too, P3 with dani) | [POWER_OFF](POWER_OFF.md#a-goodbye-on-the-screen-in-no-build) | Host test and emulator, off, in no build |
| Leaving a game without a shell, and the quicker close (steps 8 and 9, C, the build after 19) | [RETURN_PATH](RETURN_PATH.md#needs-c) | Host test and emulator. The quicker close is off |
| Boss Game Studios' lists read by GLideN64 (`n64_boss=1` against `0` in otherwise the same build after 20, C): World Driver Championship and Stunt Racer 64, a race in each. Pictures and sound beside the interpreter's, three positions a game loaded in a fresh start, leaving and coming back, speed over the same 84 seconds | [PARALLEL](../tools/a53/gaming-trial/PARALLEL.md#boss-game-studios-program) | Off. A test cartridge draws right on a computer |
| N64 pages after coming back (`n64_page=1` against `0` in otherwise the same build after 20, C). All of it before the switch goes on: a position saved by build 20 loads with it. Positions of 18 and 19 are another emulator's and are left alone, as in build 20: the game starts from its own save, nothing crashes. A position saved with it, taken back to build 20, loads or is refused, and the game's own save has the same checksum before and after. Then ten exits and ten returns of each, alternating, in Super Mario 64 and in Pokemon Stadium on the page for choosing Pokemon: the page is whole at once, and leaving and coming back are no slower. Slower: numbers to dani first | [PARALLEL](../tools/a53/gaming-trial/PARALLEL.md#a-page-that-is-drawn-once) | Off. On a computer build 20's core loads the new file, and the pictures match |
| Game Boy Advance states that go on exactly (`mgba_rest=1`, GB1 to GB4, C, build 22; GB1 before the update, GB4 goes back a build) | [GO_BACK](GO_BACK.md#the-repair-alone) | Off, in no build. On a computer 82 games open each other's states |
| From game to game without the menu (GS3 to GS5, GS7, GS8, and the name while choosing, C, build 22) | [GAME_SWITCH](GAME_SWITCH.md#on-c) | GS1, GS2, GS6 tried on C with build 20: fast and no save lost, but the name comes too late. Repaired on `main`, off |
| The last 30 seconds as a video (CL1 to CL6, C, the first build with it; CL1 takes a minute and decides the rest, CL6 with dani) | [CLIPS](CLIPS.md#on-c) | Host test and emulated Linux, off, in no build |
| Delete and add one emulator (the build after 20; the first build with emulators as parts, B or C) | Run one game of it, leave, `part delete`: `losetup` no longer shows its file, the row goes, saves are there. Then power off: no disk check at the next start. `part add` from the update file: the time of each, and the game goes on where it was. The same with the last RetroArch emulator. With a full card and a save that waits: deleting another part brings it onto the card ([order](CHOICES.md#delete-or-add-one-part-on-the-handheld)) | Host test and emulator, in no build |
| An update that brings a look and a language (the build after 20, any unit) | With a look chosen and the menu in Spanish: install, restart. Once with the look's new file at the top of BIRD-DATA: the same look starts, with new texts, and Updates says up to date. Once without: the update says that the theme is off, our menu starts, and Updates takes the file afterwards. Over Wi-Fi only this look is fetched. The time from A to the restart with and without looks ([rules](ONE_BUILD_UPDATE.md#looks-and-languages-that-come-along)) | Host test and emulator, in no build |
| SD card and first reads | [SD_CARD](SD_CARD.md#needs-c) | Installed |
| Memory at the menu and in play | [IDLE_MEMORY](IDLE_MEMORY.md#needs-c) | Installed. The huge-page reserve and swap trials are open |
| Menu power and dimming | [IDLE_POWER](IDLE_POWER.md#the-one-session-with-dani), dimming [by hand](IDLE_POWER.md#dimming-by-hand) | Installed |
| Kernel start | [KERNEL_SPECIALIZATION](KERNEL_SPECIALIZATION.md#needs-c) | Installed, the total is in the [baseline](BASELINE.md) |
| Upstream security fixes (the build after 20, C, B for the PSP movie) | [UPSTREAM_SECURITY_REVIEW](UPSTREAM_SECURITY_REVIEW.md#taken-for-the-build-after-20) | On main, Docker trial build passed in the guest, on no unit |
| Bluetooth | [BLUETOOTH](BLUETOOTH.md#needs-c) | Installed, needs pads |
| Crash note | [CRASH_LOG](CRASH_LOG.md#device-trial) | Installed. Holding the power key passed on A, left on C |
| Updater and rescue | [ONE_BUILD_UPDATE](ONE_BUILD_UPDATE.md#on-c) | Updater works on C and A. Left: hands, a real power cut, repair. With the first build signed with `--packs`: leave a part out, add one through Manage > Software > Updates, go back, and time keep, which no longer reads the old build. The counter on the screen must move while it unpacks. The update log says `kernel pieces: 1` |
| Updates over Wi-Fi (UW1 to UW4, in no build) | [ONE_BUILD_UPDATE](ONE_BUILD_UPDATE.md#over-wi-fi) | Host-tested and in an ARM guest, on no unit |
| Playtime (in build 17; history and year in review for build 20) | [PLAYTIME](PLAYTIME.md#on-a-handheld) | Host-tested, not run |
| File sharing, Files and `bird-phone` (T1 to T8, in no build) | [TRANSFER](TRANSFER.md#on-a-handheld) | Host-tested, on no unit |
| Remote access, SSH and SFTP (R1 to R7, in no build) | [REMOTE_ACCESS](REMOTE_ACCESS.md#on-a-handheld) | Host-tested with a real sshd, on no unit |
| RomM, own cloud, Tailscale, Syncthing (need the app hooks) | [SYNC](SYNC.md#on-a-handheld) | Tested against real servers and programs on a PC, in build 17, not run |
| RPG Maker games (in no build): a `.easyrpg` game starts with music and sound, saves, finds the save after a restart, and leaves to the menu | [configurator](../configurator/README.md) | Ran on a computer only |
| ScummVM (in no build): a game with a `Name.scummvm` file starts with its theme and fonts, the pointer is usable with the stick, saving in the game and going back to the menu work, and a card without the part shows no ScummVM games | [configurator](../configurator/README.md) | Built in the cloud, on no unit |
| Silent games (in no build): a ScummVM folder without a `.scummvm` file shows in the menu after the next boot and starts the right game; a `.cue` whose file is missing shows GAME FILE MISSING with the name, and a good disc game still starts | `bird-library-index.py` `scummvm_hooks`, `scummvm-hook.patch`, `missing_disc_file` | Host tests; the patched file compiled, the core never run with an empty hook |
| Missing BIOS message (in no build): an Atari ST or Lynx game without its file shows the name, A goes back to the menu; with the file it starts | `run-content.sh`, `missing_bios` | Screen seen under emulation only |
| A game that does not start (after build 20): a `.gb` file of random bytes shows GAME DID NOT START, A goes back to the menu; a good game still starts and quits without it | `supervisor.sh` `game_notice` | Host tests; RetroArch 1.18 exits 1 on such a file (PC) |
| A full card (after build 20): leave a game whose save cannot be written; A SAVE IS NOT ON THE CARD shows after this game or a later one (one game later when the same game is played again, as its newer save is still being written), once, with its name; after making room, power off keeps it | `supervisor.sh` `save_notice` | Host tests only |
| New game systems (in no build): for each folder, a game starts, has sound, saves, loads a state and leaves to the menu; 3D speed of Vircon32 and Quake; Atari ST and X68000 key controls with only the buttons; Doom and Cave Story find their files | [configurator](../configurator/README.md) table | Built in the cloud, on no unit |
| Kerf app (needs the app format on the unit) | [apps/kerf](../apps/kerf/README.md#owed-on-a-handheld) | Built, on no unit |
| Web browser (in no build): a port from itch.io with only the buttons, memory, start time, graphics chip | [browser](../apps/browser/README.md#on-a-handheld) | Computer-tested, on no unit |
| Our own apps (in no build): the kit's X and Y, screen and typing | [app kit](../apps/kit/README.md#on-a-handheld) | Host-tested, on no unit |
| New x86 bash and libraries under Box64 and Box86 (build 20): run both shells, and Deponia or Airline Tycoon if bought | [ALPHA_SOURCE_OFFER](ALPHA_SOURCE_OFFER.md#box64-and-box86) | Checked as files only |
| Licenses screen (in no build): Manage > System > Information > Licenses, page one long text, B back | [ALPHA_SOURCE_OFFER](ALPHA_SOURCE_OFFER.md#to-run-on-the-mac) | Host-tested, on no unit |
| Clock: ringing in a game and asleep, waking from off (K1 to K5) | [clock](../apps/clock/README.md#on-a-handheld) | Host-tested, on no unit |
| Scraper (S1 to S6, needs the app format and `bird-phone` on the unit) | [SCRAPER](SCRAPER.md#on-a-handheld) | Host-tested and in an ARM emulator, on no unit |
| Games on a second card (C1 to C5, in no build) | [SECOND_CARD](SECOND_CARD.md#on-a-handheld) | Host-tested and in an ARM guest, on no unit |
| Backup to a second card (BK1 to BK5, needs the app format) | [backup](../apps/backup/README.md#on-a-handheld) | Host-tested, on no unit |
| Holding Power, going on at the next start, auto sleep, OFF AFTER with a closed lid (H1 to H6) | [RECENT_GAMES](RECENT_GAMES.md#going-on-after-power-off) | Host-tested, in build 17, not run |
| The emulators, kiosk and RetroArch start of build 20 | [GAMING_STACK](GAMING_STACK.md#what-came-with-build-20) | In 20. PSP passed 15 games, the N64 17, the rest runs on C |
| PSP games go on where they were left, and close sooner (PR1 to PR4) | [RECENT_GAMES](RECENT_GAMES.md#psp-games-go-on-too) | Tested with the whole PPSSPP on a computer, in build 17, not run |
| Super Game Boy and Watara Supervision (in build 17): a game in `ROMS/SGB` shows its border with straight edges, `ROMS/SUPERVISION` starts, sounds and saves, and a game in `ROMS/GB` still loads its old state | [PAPERPLANE_FEATURES](PAPERPLANE_FEATURES.md#two-more-systems) | Tried on a computer, in build 17, not run |
| Game picture app (G1 to G3, needs the app format) | [picture](../apps/picture/README.md#on-a-handheld) | Host-tested, on no unit |
| Bezels and screen filters (F1 to F7, needs the next RetroArch and the app) | [PICTURE_FRAMES](PICTURE_FRAMES.md#on-a-handheld) | Host-tested, on no unit |
| Shortcuts app (P1, P2, needs the same build) | [shortcuts](../apps/shortcuts/README.md#on-a-handheld) | Host-tested, on no unit |
| Terminal: speed, letters, a USB keyboard (T1 to T5) | [terminal](../apps/terminal/README.md#on-a-handheld) | Host-tested, on no unit |
| Power off after an app was used: no new `Bird/log/bird-init-shutdown.log` entry, and as quick as before. The menu comes back after its supervisor is killed (for build 19) | [SUPERVISOR](SUPERVISOR.md) | Emulator and host test, on no unit |
| The card's longest pause under load, on A and C, to choose how long power off waits for a stuck card | [card-pause.py](../tools/system/card-pause.py) | Script host-tested, on no unit |
| Apps and the app store (A1 to A7) | [APPS](APPS.md#on-a-handheld) | Host-tested and in an ARM guest, in build 17, not run |
| Achievements without Wi-Fi: start, frames, power cut (R1 to R7) | [ACHIEVEMENTS](ACHIEVEMENTS.md#on-a-handheld) | Host-tested, on no unit |
| Photos: speed, a real iPhone picture, memory (P1 to P5) | [photos](../apps/photos/README.md#on-a-handheld) | Host-tested, on no unit |
| LittleGPTracker app | [apps/lgpt](../apps/lgpt/README.md#owed-on-a-handheld) | Built, on no unit |
| SunVox app | [apps/sunvox](../apps/sunvox/README.md#owed-on-a-handheld) | Built, on no unit |
| Moonlight: delay part by part, Wi-Fi, buttons, sound (M1 to M9; the decoder needs a kernel with it) | [MOONLIGHT](MOONLIGHT.md#on-a-handheld) | Tested in an emulated machine against a real PC program, on no unit |
| Themes: start time with none, one, several and one chosen, and the way back (TH1 to TH10, not in build 17) | [FRONTENDS](FRONTENDS.md#on-a-handheld) | Host-tested and in an ARM guest, on no unit |
| A look chosen with the card, on a card with many games: the first Quit > Shutdown puts it in place behind a dark screen. Time it from the press until the light goes out, against a usual shutdown. The next start shows the look. Holding Power in a game and a closed lid skip the step | [FRONTENDS](FRONTENDS.md#choosing-one-and-keeping-it) | Host-tested only, not in the ARM guest, on no unit |
| Play > Together: two units, link and two players, saves (N1 to N11, and the round trip over Wi-Fi and Bluetooth, which needs no build) | [NETPLAY](NETPLAY.md#on-a-handheld) | Wi-Fi hosting measured on A and C. Bluetooth re-test owed |
| Patches beside games and the lookup screens (PA1 to PA3) | [PATCHES](PATCHES.md#on-a-handheld) | Host-tested, on no unit |
| The first PSP game on a card keeps its place (21) | [RECENT_GAMES](RECENT_GAMES.md) | Move PPSSPP's settings folder away, start a PSP game, leave, start it again: it goes on. Passed in the emulator with stand-ins |
| The menu inside a game (GM1 to GM13, needs the next RetroArch, PPSSPP and kiosk) | [GAME_MENU](GAME_MENU.md#on-a-handheld) | GM1 to GM3, GM6 and GM8 passed on C with 20, RetroArch only. Owed: GM4, GM5 with 21, GM7, GM9 to GM13 |
| Performance display over a game (PD1 to PD6, needs the next RetroArch and the in-game menu) | [PERFORMANCE_DISPLAY](PERFORMANCE_DISPLAY.md#on-a-handheld) | PD1 to PD3 and most of PD5 passed on C with 20. Owed: PD4, the lid, a TV, PSP and Dreamcast |
| Last time, and Keep this song (LT1, LT2, LT4's power off, LT5, LT6, KS1 to KS3, KS6, KS7, C, build 22) | [LAST_TIME](LAST_TIME.md#on-c), [KEEP_SONG](KEEP_SONG.md#on-c) | LT3, LT4, KS4, KS5 tried on C with build 20: no cost, no save touched. Both off |
| Game notes (NT1 to NT3, needs the in-game menu) | [notes](../apps/notes/README.md#on-a-handheld) | Host-tested, on no unit |
| Menu sounds, music, screensaver, clips and haptics (MS1 to MS12, needs the next build) | [below](#menu-sounds-screensaver-and-clips) | Host-tested, on no unit |
| Screen colours app (S1 to S6, needs the app). No unit has read the panel's colour registers yet | [screen](../apps/screen/README.md#on-a-handheld) | Host-tested, on no unit |
| Battery history app (H1 to H3, needs the app) | [battery](../apps/battery/README.md#on-a-handheld) | Host-tested, on no unit |
| Time left: unplugged play until a number shows, compare it with what the battery then lasts, gone on the cable, not moved by a sleep, the same in a game (for build 20) | [MENU](MENU.md#time-left) | Host-tested, on no unit |
| Zoom in a game (Z1 to Z4, needs the next RetroArch) | [ZOOM](ZOOM.md#on-a-handheld) | Patch compiles on a computer, on no unit |
| Closed to the network (for build 20): with Wi-Fi on and a RetroArch game running, nothing answers a computer on UDP 55355, 5355 or 5353; the in-game menu still controls RetroArch, Moonlight still finds a PC, and sending a file from a phone works | [SECURITY](SECURITY.md) | Host-tested, on no unit |
| Books after the reader's change (the first build with it): a book already begun opens at its page with its font size and highlights, as fast as before, twice; a new book keeps its place; the reader's own settings and gestures are as they were | [SECURITY](SECURITY.md#fixed) | Changed files tested on a computer, on no unit |
| Start picture and its colors (SP1 to SP5, for build 20) | [START_PICTURE](START_PICTURE.md#on-a-handheld) | Host-tested, on no unit |
| A game drawn just ahead of the light: how long a unit holds a frame up, what would have torn, the gain by its own clock (AL1 to AL4 with a kit that draws and installs nothing; AL5 with eyes) | [AHEAD_OF_LIGHT](AHEAD_OF_LIGHT.md#on-a-handheld) | Lab on a computer, in no build, on no unit |
| Loader start | [LOADER_START](LOADER_START.md#trial-on-b) | Built, needs dani's approval |
| Deep sleep | [DEEP_SLEEP](DEEP_SLEEP.md#trial-on-b) | Source only, after the loader |

### N64 repairs, one at a time

Build 21 has build 20's Nintendo 64 emulator, with Yoshi's Story on GLideN64. Each repair after it has a switch in `tools/system/cores.sh`, all off, and every mix
of them builds ([PARALLEL](../tools/a53/gaming-trial/PARALLEL.md#one-switch-for-each-repair-after-build-20)). C plays the
games of one switch with the day's emulator and with the same one plus that switch, from the same position: pictures side by side
first, then speed, sound, leaving, the save's checksum. Passed: the switch goes on in the next build.

| Order | Switch | Games on C | Passed when |
| --- | --- | --- | --- |
| 1 | `n64_second` | Yoshi's Story, chosen for gles2n64 by hand (build 21 uses GLideN64): the page after losing a Yoshi, the pause menu in play and after coming back. Beside it: Paper Mario, Ogre Battle 64 | The menu's texts read right, no slower |
| 2 | `n64_left` | Gauntlet Legends (now missing triangles), Factor 5's games | The missing surfaces are there, nothing else changes |
| 3 | `n64_mask` | Snowboard Kids 2, the round blend before a race. Beside it: Zelda and Banjo-Tooie | The scene shows in the hole |
| 4 | `n64_shorter` | Battle for Naboo, Rogue Squadron, then one game of each renderer for ten minutes | Faster, pictures and saves the same |
| 5 | `n64_boss` | [Its row](#4-checks-kept-with-their-subject), World Driver Championship and Stunt Racer 64 | |
| 6 | `n64_nearer` | Perfect Dark's hall, Pokemon Stadium | Pictures the same, no slower |
| 7 | `n64_page` | [Its row](#4-checks-kept-with-their-subject), Super Mario 64 and Pokemon Stadium | |
| 8 | `n64_sky`, `n64_area` | Vigilante 8 and Rocket: Robot on Wheels, chosen for gles2n64 by hand. In builds 20 and 21 GLideN64 draws both right | Right on gles2n64 too, and faster there than on GLideN64. If not, both patches go |

### Menu sounds, screensaver and clips

Settings are under Manage > Appearance.

1. **MS1** All off: start and menu times as before, and no `bird-chime` process.
2. **MS2** Clicks: **dani listens.** Is the click pleasant, is it too loud, does it lag behind the press, is there a
   pop from the amplifier? Try the speaker and headphones.
3. **MS3** Music: **dani listens** to our own tune, then puts songs in `Bird/music` and listens again. Volume keys work.
4. **MS4** With Both on, start a game: the music stops at once, the game's sound is as before, and music returns in
   the menu. Close the lid: silence. Time a game start against MS1.
5. **MS5** Screensaver on: leave the menu a minute, then five. It shows, then dims, and the first press only ends it.
   With auto sleep on, it still sleeps at its usual time.
6. **MS6** Game clips on, then open the scraper with a video on the card (S7). Rest on that game: the clip starts
   after a second. Hold down through the list: scrolling is as fast as without clips.
7. **MS7** An hour on battery with music in the menu, and one without, to see what it costs.
8. **MS8** Clicks on, restart, press down as soon as the menu shows, again and again. **dani listens:** is the very
   first press heard, how late is it, and is there a pop when the speaker comes on or a second or two later, when the
   sound service takes over?
   How soon after power-up the speaker is really audible was never measured: only an ear or a microphone can tell.
9. **MS9** Clicks on, choose a game as early as possible: it starts at its usual time with its sound. Then with volume
   0 and with headphones plugged in: early clicks follow both.
10. **MS10** Apps ready with clicks on against off, 8 starts each: no more than 10 ms later. With clicks off, no
    `bird-click` was started (no `/run/bird-click`).
11. **MS11** A look with its own sounds chosen, sounds on: **dani listens:** its sounds in its menu, from the first press
    after a restart, and ours again after going back to the birdOS menu.
12. **MS12** (needs the build after 20) Manage > Appearance > Haptics: **dani feels** Light, Medium and Strong, each
    as it is chosen, then moves quickly through a long list with each. Say which is a clean tick, whether Light is
    felt at all, whether any lags behind the press or runs into the next, and which to keep. Then: a game started
    from the menu does not leave the motor running, and no press buzzes with Off.

### The small player

[bird-play](../apps/player/README.md), off, in no build. The kit lays it over RetroArch with bind mounts until a restart, on
build 17 or later. Unattended except SP7. Stop at the first lost or changed save.

1. **SP1** `trial.sh fit` for one game of each console. All say "plays this", or a reason that is true for that card.
2. **SP2** GB, GBA, SNES, NES, MD, ten starts each, press to first picture and to first sound, against RetroArch, in memory and
   after dropping caches. Passes if both are sooner in every case.
3. **SP3** Ten minutes each of the heaviest GBA, SNES and MD game: late pictures and sound breaks, against RetroArch in the
   same scene. Passes with no more of either.
4. **SP4** Press to picture with play-trace, plain and with `late`. Passes if no later than RetroArch in the same mode.
5. **SP5** 50 rounds of the counting games: ten seconds of play, exit chord, the next round in the other player.
   `rom.py read` finds every file whole and growing.
6. **SP6** Sleep and wake in a game, an alarm in a game and one during sleep, headphones in and out, volume keys, then
   music in the menu. Each is heard, and the game's sound is back within a second (six after an alarm).
7. **SP7** **dani plays** each console a few minutes. Colors, size and sound like RetroArch? In-game menu, slots, fast forward?
8. **SP8** From a build that has it on: a game chosen before applications are ready, three starts from power-off, picture and
   sound from the counter. The aim is under one second.
9. **SP9** Ten minutes of GB and GBA on battery each way: power, since the processor draws now.

## 5. Later
- Brattoi ([apps/brattoi](../apps/brattoi/README.md), needs the app store): time from the row to its first screen, to the first word of a help answer and of a chat, words a second, buttons while the model works, memory back after quitting, the lid during an answer.
- **U1 Pin PE6 on a known unit** ([why](UNIT_SETUP.md#what-only-a-unit-can-show)): it should read low with its pull-up on.
  Reading it switches the pin from function 7 to an input for a moment, so the unit's owner thread gives the slot. Nothing is written to the card.
- **U2 The way out of a dark screen** (a trial build with `PANEL2 = 1`, dani beside the unit): put `update/panel2.conf` in place of
  the start file and restart. The picture is dark or wrong. Over SSH the ID should still read 305201. Then off, L2 + R2 and on:
  the unit restarts once by itself and the picture is back. If the ID can't be read, `PANEL2` stays 0.
- **U3 A unit with the revised screen and LPDDR3 memory** (none here): a fresh card finds the screen on its first start
  ([steps 3 to 5](UNIT_SETUP.md#what-only-a-unit-can-show)). Memory: set 14, 1.2 V and 1024 or 512 MiB, then [LPDDR3](LPDDR3.md#before-writing-a-unit) steps 4 and 5.
- C's restart: [C_RESTART](C_RESTART.md) checks 1 to 5 on C (read-only). The [stress run](C_RESTART.md#the-stress-run-on-c) did what loops 6 and 7 were for.
- Save import: copies of real muOS and Knulli cards into a disposable birdOS card.
- HDMI sound: with TV2 to TV9 in [HDMI](HDMI.md#on-a-handheld), also headphones and a Bluetooth headset while on the TV: the jack changes nothing, the headset takes the sound.
