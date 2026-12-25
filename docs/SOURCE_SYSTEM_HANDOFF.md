# Independent system handoff

The independent system is built from pinned source without a ROCKNIX image.
A, B and C run [build 20](#installed-build-v010-alpha1-i1bb4ab6) since 25 December 2026. Until dani says keep, the
build before stays beside it: 18 on A and B, 17 on C. The
older sections below describe their predecessors, and their measurements were
taken under systemd unless they say otherwise.

Read with the [dev plan](../DEV_PLAN.md), the [ownership map](../ROCKNIX_AUDIT.md#stage-1-ownership-map),
the [recipes and contracts](../tools/system/README.md) and the
[runtime evidence](BOOT_TO_GAME_HANDOFF.md).

## Installed build v0.1.0-alpha.1-i1bb4ab6

On A, B and C since 25 December 2026, identical bytes, source `1bb4ab6a`, build 20, development key, through Updates in
each handheld's own menu. A development build for these three only, never for other people.

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 427,032,576 bytes | `a76b6eaccf70ee4e8e3c42ae9434731da414c435288bb854b4ea820be01a9d1f` |
| Linux 7.0.11, 5,938,190 bytes | `fdbf4d2be5ff20a3bec5572e7aa5055f33d20e8a61a51029721241d900baddde` |
| Panel DTB | `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d` |
| Combined early archive | `55a4f380d03fe6d63f522f8f6e419fdd3b2274afeb19c99dd3ac96572b805ecc` |
| BIRD's files as one pack | `1ad32c1861edc814b3023641c0333ceb13714631016fea18cbc7558796c10a2b` |
| Deploy manifest | `76d0ebdb56cd10f9e4de7b2559b1839b45cff805be14aff5c64d9631684c8ffa` |

**Seen on the units.** Every start was a warm restart. Saves and states were byte for byte the same after each install. The
[times](BASELINE.md) are in the baseline. Each of these showed its picture and went back to the menu; nobody listened to the sound:

| Unit | Tried |
| --- | --- |
| A | Five games, Files, Calculator, Clock, Calendar |
| B | Metroid Fusion, Mario Kart 64, Mario Kart DS |
| C | Crazy Taxi from its saved position, Mario Kart DS, Banjo-Kazooie, the port 6 Feet Under, Kerf, LittleGPTracker, SunVox |

**Themes and apps**, signed with the test key: 20 themes and 9 apps on A, 19 and 8 on B, 20 and 12 on C. 20 has room for 32 packages
and 32 rows. They don't change the start's times by more than the spread, and none runs at the menu after a start. The other themes and apps
were not opened on B and C. **These theme packages must not be published:** they carry a private list. The ones for a release are built anew.

**The four sync apps are on no unit.** Backup, Cloud, RomM and Syncthing are started after every game, also when none is set up. On B that made
the way back from Metroid Fusion to the menu about 7 ms longer: median 130 ms with them against 123 without (measured, 44 returns each, 12 blocks
with a restart before each; block medians 122 to 136 against 121 to 129). They came off B again. The first
return after a restart is the same with and without them (135 ms, n=6 each); only later ones are slower, and the time is already lost when the
game's own process ends. So something left over from their run before is likelier than their start itself. What it is has not been looked for.
`tools/apps/after-game-trial.py` repeats the comparison and counts what is left before each exit.

B's clock had never been set and said January 1970. It was set from the Mac and kept its time over a restart.

**Known fault:** L2+R2 promises a repair, but shows only a blue screen when SYSTEM or a small file of the build is damaged. The card then
needs a reader.

**Still owed on 20:** an ordinary power off and start by hand, sleep and wake with the lid, Wi-Fi join, Bluetooth, the sound.

## Earlier build v0.1.0-alpha.1-i607a8df

On A until 24 December and on C until 25 December 2026, both since 23 December, identical bytes, source `607a8df1`, build 15,
development key, through Tools > Update from build 13. B ran PaperPlane until 24 December.

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 296,181,760 bytes | `48060ac8d1621eca60c8c84aa4d132d48a330d4db538d1f3d18f48f92f3b1073` |
| Linux 7.0.11 zstd, 5,940,049 bytes | `1531e4dc1b731490a397270e971e665ba81c6107f6c61ea93bf417e076719cb0` |
| Panel DTB | `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d` |
| Combined early archive | `6797bab6502f249d0f46a2634e0ee7fbcd787cf2a629c14f76d4a1a1c54edd46` |
| Deploy manifest | `829fdfb382a4d12e3e1b666ade34238ee4e2f7c0f1e0513ed56807939132f92a` |

The start-up times are in [BOOT_STAGES](BOOT_STAGES.md#what-build-15-brought). Saves, states
and settings were the same after each install. Seen running: on A a Game Boy game, Super
Mario 64 and Wipeout Pulse (no picture check, sound only for the last two); on C two ports and a
Game Boy game, and Wi-Fi on a saved network. Going back to build 13 took 38 s on C.

A's build 13 was deleted on 24 December to make room for 17. C can't go back to 13: a [fault in its card's free-space
record](ONE_BUILD_UPDATE.md#two-files-on-one-block) had damaged build 13's SYSTEM, and the
repair removed it. The parts that were left went on 24 December, before 17 was installed.

**On `main` since build 15:** the [card check](ONE_BUILD_UPDATE.md#two-files-on-one-block) in the
updater and after each start, and the RAM RESERVE row's number on the first menu after
power-on, an updater that [accepts Loaders 1 and 2](ONE_BUILD_UPDATE.md#supported-loaders), a
menu that [starts again after a crash](../ACTIVE_PATH.md#failure-and-host-repair-semantics),
and the [CPU boost step](PROVISIONING.md#cpu-boost-step-source-only) asked once per card.
All source only. The rest is in `git log 607a8df1..`.

## Earlier build v0.1.0-alpha.1-ie59d38d

On C and A from 22 to 23 December 2026, identical bytes, source `e59d38d`, build 13,
development key. Both took it through Tools > Update, which first asked to keep
build 12. B stays on build 12 until the game measurements there are done.

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 295,559,168 bytes | `7124dc4c1ad2bde33443da4dab57601a59d85c47cc60270eb4838302305a7a1d` |
| Linux 7.0.11 LZ4 | `9cd48616b410ea89ec4d2727771a5c955ddca403f7348e9aaabe64493f938a86` |
| Panel DTB | `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d` |
| Combined early archive | `fe21c3b656078b49667cc9e28cfeff7490b59c40d01b884854bfca5536f4ad39` |
| Deploy manifest | `629ffb980a5c3fba425502790226762dcb760a54077f9d587a878b68bb7e5abe` |

New since build 12: gpSP, DeSmuME, 32-bit PCSX and the 32-bit RetroArch are
gone (7.0 MB, nothing else left SYSTEM), RetroArch reconnects its sound, the crash
note names its cause, and the fixes to Tools and the updater. Box86 and Box64 start.

On C, warm restarts and an idle menu as in the [baseline](BASELINE.md):

| | Build 13 | Build 12 |
| --- | ---: | ---: |
| Menu, kernel time, n=6 | 141 ms (140-148) | 141 (140-144) |
| Storage ready, kernel time, n=6 | 550 ms (543-555) | 555 (551-559) |
| Applications ready, kernel time, n=6 | 1530 ms (1510-1550) | about 1564 |
| Menu hand-over to sound, Game Boy, warm, n=5 | 0.10 s (0.10-0.11) | 0.10 (0.10-0.11) |
| Exit helper to menu, Game Boy, n=6 | 116 ms (max 140) | 111 (max 137) |
| All processes at the menu, PSS, n=1 | 33.3 MB | 33.2 |

On C the update took 71 s from A pressed to the new build answering. Going
back to build 12 from Tools > Update took 46 s and installing 13 again 83 s. All
44 save and state files were unchanged each time. GBA, Game Boy, 2600 and
Spectrum games resumed on 13, and GBA and Game Boy again on 12.

## On main, not in build 13

What build 15 brought beyond `e59d38d`. The checks in the last column are still owed unless
[build 15](#earlier-build-v010-alpha1-i607a8df) says they were seen.

| Change | Expected effect | Check |
| --- | --- | --- |
| [bird-ready](BASELINE.md#fixed-hardware-that-start-up-still-checks) replaces the start-up scripts, no wait for the backlight | Games can start sooner. Isolated on C: 0.50 s of scripts became 0.024 s | Order of work, 5 |
| Device replay covers 100 devices instead of about 630 | 0.14 instead of 0.43 s in the background, repeated on an idle C | Order of work, 5 |
| [First cuts](COMPONENTS.md#first-cuts): coreutils, kmod, HarfBuzz, Bash, RetroArch, unused tools | Fewer libraries at every program start | Section 1 |
| [exFAT rename fix](CLOUD_SAVE_BOUNDARIES.md#cause-and-fix-2026-12-22) | No wrong checksum after a save | P4 |
| [Recent games](RECENT_GAMES.md) | New list | B21 |
| Saturn states keep the sound chip | A resumed game sounds right | B18 |
| [States that keep everything](RETROARCH_LATENCY.md#what-our-patches-add-to-the-state) in Gearsystem, Genesis Plus GX, Beetle PCE Fast and Gambatte | A resumed game goes on with the same picture and sound. Saving no longer disturbs a running Game Boy game | B26 |
| [Snes9x that no file can end](RETROARCH_LATENCY.md#a-snes-file-may-not-end-the-program) | A bad or oddly titled SNES file no longer takes the game program down | B24 |
| [Bluetooth headsets](AUDIO_SESSION.md#bluetooth-headsets) play again, at the saved volume | Silent on builds 11 to 13 | What needs a person, 8 and 7 |
| Run-ahead and preemptive frames only on the five cores found exact, off by default as before | No setting can play a game wrong or write a wrong save this way | B19, step 5 |
| [Only the pads that exist](FRAME_LATENCY.md#what-retroarch-itself-costs-per-frame) in RetroArch | About a third fewer instructions a frame outside the emulator, guest | B25 |
| [Signed optional parts, and the kernel written in one piece](ONE_BUILD_UPDATE.md#ready-for-the-next-build) | A card may leave parts out; the loader reads the kernel without a gap | Checks owed in ONE_BUILD_UPDATE |
| USB link waits for a late or busy controller (bc26878d) | The developer link no longer gives up at start-up | Order of work, 5 |
| [A failed start](#start-up-work-paused-on-2026-12-22) shows a message and switches off | No menu that opens nothing | Seen once on a unit |
| Old logs cleaned up again | By hand on C it removed 500 files | Read the log folder |
| Safe RetroArch sound buffers below 64 ms, default unchanged | Allows the listening trials | Section 2, item 3 |

Built only with a switch, and off: [screen rates](DISPLAY_REFRESH_PROPOSAL.md) (`panel_rates`),
[first light](KERNEL_SPECIALIZATION.md#first-light) (`panel_light`),
[three-level page tables](KERNEL_SPECIALIZATION.md#three-level-page-tables) (`va39`),
[games on the plane](PLANE_DISPLAY.md), [films on the decoder](VIDEO_DECODE.md) and
[idle cores that power down](IDLE_POWER.md#idle-cores-that-power-down).
The checks are in [HANDHELD_CHECKS](HANDHELD_CHECKS.md).

## Start-up work paused on 2026-12-22

The kernel, FAT check, release check and panel parts are in
[BOOT_STAGES](BOOT_STAGES.md#next-boot-work). This is the rest.

**On the units.** A and C run build 13, with bird-init and the updater. C's other
slot is build 12. **A's other slot, `v0.1.0-alpha.1-i221a3d8`, does not start:** its menu
comes up and nothing opens. While A runs build 13, L2+R2 at power-on offers that build,
so choose B there. If A ever sits in it, L2+R2 and then A returns to build 13. The next
correct install through Tools > Update is expected to replace it: confirm that on a copy
of the card's files first. BIRD passed a read-only fsck.fat after the failed start.
Its exFAT partition was flagged as not cleanly unmounted and has not been checked.

| Piece | Where it stands | Next step |
| --- | --- | --- |
| Failed start shows a message and switches off (16f06d2) | On `main`, not installed. Guest: a missing and a damaged storage image and a frozen data partition all ended in the message and a power off, after 18, 33 and 48 s. A healthy start still reached the final system | See it once on a unit. The restart that follows a stuck power off ran only on the host |
| Storage step that only mounts (221a3d8, back on `main` in 9e76aa3) | Expected to save about 54 ms on C, not measured. A's trial failed because it was packed by hand and kept `STORAGE_IMAGE` at the path that `provision/payload.py` replaces | Goes with the next build |
| USB link waits for a late controller (bc26878) | On `main`, host-tested | Goes with the next build |

**Guards**, on `main` since 9e76aa3: signing refuses a package whose storage path is not
the card's, and `release.sh` starts the exact files in a guest, with their real storage
mount, before it signs them. Builds come only from `release.sh`, never from copied files.

**No trial through the updater while nobody can press a button.** The tool that starts a
build from memory instead is [trial.py](../kernel/uboot-fast/jump/README.md#trying-a-build-from-memory).
It has not run on a unit. The first run is a deliberate hang on A. Never use it on C,
because birdjump parks CPUs.

**Build 16 is signed and will not be installed. Build 17 takes its place** (2026-12-23, `v0.1.0-alpha.1-id003cf2`, development key, floor 3).
Its source is `d003cf2e`: `9e69f8f` plus the [power-cut fix](ONE_BUILD_UPDATE.md#power-cuts-between-two-writes),
which changes no compiled program, so the stages up to the reader come from `9e69f8f`. Its exact files start in
the guest, with and without the owner's firmware on the card, and `offline.py build-verify` accepts them for
all three loaders. The power-cut check with the full-size files of 15 and 16 found every install, go back and
repair whole at each of about 3.6 million cut points. **Keep is why 16 stays off the handhelds:** after a cut there, the
updater stops at some points and asks for a check on a computer, and in the emulator that repair emptied 1 of 120
saves at two of four such points. Build 15 has the same fault. The steps below are for 17 too, which is signed and
checked. They need dani's go-ahead.

**Build 17 is signed, passed its own power-cut check and runs on A since 24 December** (built 2026-12-23,
`v0.1.0-alpha.1-i9d5b19a`, development key, floor 3). Its source is `9d5b19a8`: `84c07774` plus one fix without which
the app store didn't compile. In the guest it started with default settings, with the owner's changed files and with a
new card's. The signed files' recipe also started there with Game Boy, Mega Drive, Super Nintendo and Supervision test
games in the build's own RetroArch, with sound into a silent output and no picture, and with both rows of a small installed
app. The app was put on the card directly, not through the store. `offline.py build-verify` accepts the bundle for all
three loaders. The Supervision core's file is 62,376 bytes, 28,672 as a pack.

The power-cut check ran with the full-size files of 15 and 17, in the emulator only: about 3.44 million cut points in
install, go back, keep and repair, no failure, and a complete build started twice from every card it tried. After a few
cuts in an install, a keep or a repair, files are left whose blocks are marked free, all in `Bird/incoming` or
`Bird/runtime`. That is the fault the safer deletion ends.

On A it went on over USB with the steps below, all three, and dani saw it running. Its card says `write through`, so Linux knows of no write
cache. The card check found no fault before, between or after the steps, and SYSTEM and KERNEL on A have these
SHA-256s. After the restart no service failed, and applications were ready at 0.69 s of Linux uptime (n=1). Screen clock registers under 17, for build 18's comparison: PLL-DE
(`0x03001060`) `0xB8001800`, PLL-VIDEO0 (`0x03001040`) `0xB8000C00`, display engine (`0x03001600`) `0x80000000`.

| Build 17 | SHA-256 |
| --- | --- |
| SYSTEM | `20acf47bea402e46fa14b69b104a29b97c25e0632fe7ae69450b75602827ea9d` |
| KERNEL | `6c5e45af02f5f02b1b89799fb356b813218290b5fbbb28fa2d1410b12cd5ed16` |
| The `.birdupdate` file | `80f230094e8a57ba9963c4181d1a036cf448331eb51cf2cfeaa17c5244495c10` |

**Don't use Keep in build 17's own Tools > Update.** The safer deletion is on `main`, so run `bird-update.py accept`
from there: no cut in it leaves shared blocks ([numbers](ONE_BUILD_UPDATE.md#two-files-on-one-block), emulator only). After a cut during Keep, 17
finishes on the handheld with every save right ([half of the fix](ONE_BUILD_UPDATE.md#power-cuts-between-two-writes)). But a later disk check on a computer can still
cost saves: in the worst case tried, `fsck.exfat -y` emptied `ROMS/GBA`, 60 of 120 saves. **If power is ever cut during a Keep, copy the saves off over USB or
Wi-Fi before that card goes into any computer.** macOS may check it by itself.

**The L2+R2 repair in 16 and 17 can't replace a damaged system file on the games partition.** A missing one works, and
saves aren't touched. The ways out are going back to the old build with L2+R2, or `offline.py build-repair` from `main`
under Linux with a card reader. The fix is on `main` and in build 18's commits. `bird-update.py` has no repair.

**Build 18 is signed and runs on A since 24 December, with 17 beside it** (2026-12-24, `v0.1.0-alpha.1-i52d1f6b`,
development key, floor 3). Its source is `52d1f6ba`: `295bf331` plus a line without which the static musl didn't build.
The kernel, early archive, Dreamcast core and SYSTEM are compiled anew, the rest comes from 17's stages, whose sources did
not change. In the guest it started in all three variants, with 512, 1024 and 2048 MiB, with four test games and both rows
of an installed app. `offline.py build-verify` accepts it for five loaders, bird-boot's `1c9d2aa6` and `43ded73e` included.
Its power-cut check, updating from 17, passed at every write for installing, going back, installing again and repair. **Keep failed
after 8 of 337 cuts**: 18's own updater refuses the short names that a cut deletion of the old build leaves. The console still starts and
no save is touched. `main` fixes it (255e1f6b), so don't use Keep in build 18's own Tools > Update either: remove 17 over USB with `main`'s
`bird-update.py accept`. With `main`'s updater (861eeb98) Keep then passed at all 337 cuts, and repair at all but one of 568,698: a cut
after write 568693 leaves `Bird/log/rescue.txt` naming free blocks, which a later save could be given too. No other file is named.
Rebuilt from the write log: the card has the log's bytes (write 568692) and its name (568693), and marks the block as used one write later (568694). f003e4bf marks the block first, under a temporary name that every start moves aside, and only then gives the log its name, so this order can't come about. Build 20 is the first with it, and its own cut check has to show it. On A the install took 101 s, the file map was clean before and after, the saves are the same, and the screen's clock
registers read the same as under 17, so the shorter clock search picks the same settings there.

| Build 18 | SHA-256 |
| --- | --- |
| SYSTEM, 285,048,832 bytes | `b3ce2a1745307a1590ea143198b80aaa3b7253a93020d9366049a8a88028e23c` |
| KERNEL, 5,936,851 bytes | `0d26b559bad1fd82a81de7ac4d326db1f05e06e880ed8313d4b3f0c720cb3f49` |
| Early archive | `f1bb35edc2316d064ad64fe0b271a29066735175511d0aab1b98614eaffd9302` |
| The `.birdupdate` file | `8914423a5d045106b5abfdb007d7f6b38ebb3e6993fb1b1d5a9b688299fe1d6b` |

**After an installed app was used, an ordinary power off leaves the games partition marked as not cleanly closed**
(guest, build 18, both variants; the code is the same in 15 and 17). The app's package stays mounted, so the partition can't
go read-only. Without an app the mark is gone after the power off. C's log of a refused remount names a port's runtime file, the
same cause. In the emulator the files were whole, only the mark stays, and it never goes away by itself. Fixed on `main` for
build 19 ([how, and what else changed at power off](SUPERVISOR.md)).

Order: A, then C. The bundle and its `.birdupdate` stay on the Mac. `bird-source-b16`
and its `-armhf` pair hold its stages and the checked downloads.

| Build 16 | SHA-256 |
| --- | --- |
| SYSTEM | `b0ce81109d505dbc034633569ed43803e0d7ec01af27260d0634b54b92fe0ab5` |
| KERNEL | `5cf0710dd525b5a542f425d90455487ba754534d750e9faf0d8a2850ad0e8f4f` |
| dtb.img, as in build 15 | `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d` |
| The `.birdupdate` file | `f9b01c4182ca865ca0898755ab6275f15da268d7467a043fc3450166be41a958` |

**A takes it over USB, not from Tools > Update.** A has Loader 2, and build 15's updater
refuses it. With dani's go-ahead for A, from a checkout of `main` that has `offline.erase`:

1. `BIRD_USB_SLOT=1 ./bird-update.py accept KEY.pub`. This deletes build 13, which A still holds.
   An install refuses while a second old build is there. A power cut here costs at most build 13's space until a
   disk check. Copy the saves off before that check all the same.
2. `BIRD_USB_SLOT=1 ./bird-update.py install BUNDLE KEY.pub`, then restart A.
3. Check it. Keep it with `bird-update.py accept` again, not in Tools > Update. Later updates on A work in
   Tools > Update from the build on that has the safer deletion itself.

Going back to build 15 works until step 3. Tools > Update on 15 will refuse again, so
the way forward from there is step 2.

**Before and after an install on A or C, look at the card.** This only reads:

```sh
BIRD_USB_SLOT=1 ./bird-usb.sh ssh 'python3 -B - /dev/mmcblk0p2; ls -a /storage/bird-data/Bird /storage/bird-data/Bird/incoming' <kernel/rocknix/provision/card_map.py
```

| It prints | Then |
| --- | --- |
| No fault, and `incoming` is empty | Go on. C may use Tools > Update |
| Something left in `incoming`, or faults only under `/Bird/incoming` or `/Bird/runtime/.*.installing` | Install over USB, which moves them out of the way. **Don't open Tools > Update on build 15:** it deletes `incoming` before it looks, and [a save may have its blocks](ONE_BUILD_UPDATE.md#two-files-on-one-block) |
| Any other fault | Stop. Nothing here repairs that, and nothing may be deleted on that card |

Build 15's own half of Tools > Update does only that deletion and unpacks the new installer into
memory. Build 16's installer does the rest. The USB route runs nothing of build 15's. If power is
lost during the install, look again and go on over USB. After it, no fault should be left. A
folder `Bird/.lost-1` stays until a computer's disk check, for which the saves are copied off
first: never delete it by hand.

Build 16, and the checkout that installs it, need the
[power-cut fix](ONE_BUILD_UPDATE.md#power-cuts-between-two-writes). Don't go back from build 15 to 13
on A: build 15's own go back has the fault. An install uses the new build's updater, on C from
Tools > Update too, and so does going back from build 16.
These steps passed in the emulated console, power cuts included, with
[stand-ins for both loaders](ONE_BUILD_UPDATE.md#supported-loaders) and small test builds, not with build 16. After a power
loss, start with step 1 again if A still runs build 15. If it runs the new build, go to step 3.

**For the build after 17:** its kernel works out the screen's clock setting directly instead of searching for it. A start
from memory finds the clock already set and can't prove that. So read the screen's clock settings over USB before the install and
after an ordinary restart with the new build, and compare them.

Before it, replay the update on a read-only copy of B's boot area. A's and C's copies
passed with the installed loader in the emulator.

## Installed build v0.1.0-alpha.1-if50566a

On A, B and C from 22 December 2026 (B only since build 13), identical bytes, source `f50566a`, build
12, development key. C took it through Tools > Update. A and B came from build
8, which has no such screen, so the Mac updater put it there for the last time.
The build to go back to is build 10 on C and build 8 on A and B. Numbers and
the panel IDs are in the [baseline](BASELINE.md).

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 302,587,904 bytes | `ed4e76bd34149cef748dd52ac42d068f31aeb1f05c4d4ff958f00b622e7fcd24` |
| Linux 7.0.11 LZ4 | `dea5627201a2d6a229749a6dd863408e8348e25428235b5afcba562d9918279a` |
| Panel DTB | `b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d` |
| Combined early archive | `91b4cc7a3894dce6ed72c04be38ac59bd863aa7fe7c06aa8ee58dd24efd2b809` |
| Deploy manifest | `e4294f4077c2e5a8ca164a7d0a51cdae2c79452f87894e21dec6b256d1e0a787` |

`--follows` in `build-sign` is the lowest build an update may replace, not the
previous one. Build 12 was first signed with 11, and C on build 10 refused it
after unpacking. It is signed with 3.

## Earlier build v0.1.0-alpha.1-i4e5879b

On A and B since 22 December 2026 (C had it too), identical bytes, source `4e5879b`, build 8
of the [one-build updates](ONE_BUILD_UPDATE.md), development key. The first
with an [alpha version](ALPHA.md). Build 7, v0.1.0-alpha.1-i5f30d59, is the
previous build on A. B has accepted build 8.

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 302,567,424 bytes | `bee9a15244f16110c7bf40b982a2d9fab6b4a5c509f5ea6c0ace4e9248971b06` |
| Linux 7.0.11 LZ4, as in build 4 | `3bee82900302296d21720d7205e9eeb0cf7c35bbe8c0afa80ecd438791f97a84` |
| Panel DTB | `19b4392fdbce15593df232a2ea6b7978402ab81466d00dcb14f2883a2fbc15b5` |
| Combined early archive | `60e18afdeaae8b4a99acd071ca0a1967d85fa2fc9e5103881f6b2a1e685fbc9a` |
| Deploy manifest | `a54b6ed67d188fd531454c324000aff9dd62069063b379ec1c93f69b52221bdd` |

New since build 4: the version, the [crash note](CRASH_LOG.md#the-note-on-the-card)
(build 8), and the fix for card mode's tools (build 7). The early BusyBox has
no `chmod`, so in earlier builds the card never filled and the rescue tool
could not load. `check-boot.py` now rejects an early script that uses a missing command.

Guest checks passed as for build 4. On the devices, restarts on USB power,
median [min-max]:

| | Menu, ms of kernel time | Storage ready, ms | Restart command to next kernel start, s |
| --- | --- | --- | --- |
| C, build 7, n=16 in two runs | 140 and 140.5 [138-145] | 551 and 552.5 [550-562] | 2.31 and 2.30 [2.21-2.34] |
| C, build 8, n=8 | 141 [139-145] | 547 [545-551] | 2.33 [2.29-2.36] |
| A, build 7, n=5 | 141 [139-141] | 553 [550-556] | 1.77 [1.74-1.78] |

The last column is timed from the Mac over USB. With build 7 C reached a
usable menu 1059.8 ms [1039.4-1072.8] after counter start, n=6. On C, build 7
launched a Game Boy game through the menu's request files, went back to
v6.23-iabd7fa4 and forward again. On A the rescue question appeared on the
screen and went back from build 8 to build 7. Not checked: build 8 with a game.

## Build 4, v6.23-iabd7fa4

On A and C on 21 December 2026. Source is
`abd7fa4`. PID 1 is [bird-init](SUPERVISOR.md). The USB slot is card data
(`Bird/dev/usb-slot`), so no unit needs its own build. It is build 4 of the
[one-build updates](ONE_BUILD_UPDATE.md), signed with the development key and
carrying the rescue tool.

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 302,567,424 bytes | `de2018df16a5a5e77ee02cfc9785a14c58dfeeaedb29d388a179fe3723de4778` |
| Linux 7.0.11 LZ4, 8,091,093 bytes | `3bee82900302296d21720d7205e9eeb0cf7c35bbe8c0afa80ecd438791f97a84` |
| Panel DTB | `19b4392fdbce15593df232a2ea6b7978402ab81466d00dcb14f2883a2fbc15b5` |
| Combined early archive | `d795c68237b8ea6e0e6e20cf12b962b59263eab718ea6a067744265e3290bbcc` |
| Deploy manifest | `7a2017de3ba381116d8b1ea868d7cef011175740263419cc58b18d236dc906e6` |

New since build 3: the kernel's `uhid` module for
[Low Energy controllers](BLUETOOTH.md#low-energy-controllers). Build 3 brought
the [loading box fix](RETURN_PATH.md) and Bluetooth's driver and pin released on
`off`. Frontends and providers are build 3's.

Installed over USB by [the updater](ONE_BUILD_UPDATE.md) on A and C and
accepted. C first went back to build 3, a different kernel (28 s and a restart),
started cleanly there, and took build 4 again (78 and 69 s). All three have loader [`fe50103b`](LPDDR3.md),
written separately from the update.

Guest checks passed: SYSTEM with defaults, overrides and fresh storage, boot
at 512, 1024 and 2048 MiB, the FAT handoff to services, and the save checks on
both ABIs. On the devices:

* **Start-up on C**, restarts on USB power, n=8, median [min–max] ms of kernel
  time: usable menu 141 [139–142], storage ready 543 [537–547], application
  contract 1560 [1550–1570]. Build 3, back on C in between, n=8: 140.5, 533
  [527–539] and 1560. The 10 ms sit in one step, the first read of SYSTEM from
  the card. B took 23 ms there with build 3's bytes and C 4, so the file's
  place on the card probably decides it. Three of five starts of build 3 had
  storage ready at 921 to 932, waiting on card writes while the settings image
  mounted. It passed by itself; the cause is not proven. Build 2 gave 141, 530
  and 1530, v6.23-i08fe2b7 with bird-init gave 197, 613 and
  1750, v6.23-i19f7bd7 140, 524 and 1540.
* **First Game Boy launch on C** (build 2) 9 s after a restart: 1.02 s [1.01–1.05], n=5,
  against 1.28 before the [read-ahead](SD_CARD.md).
* **Exits on C** (build 2), exit signal over USB after 6 s of play, n=8 each. Crazy Taxi
  (Dreamcast): menu back in 0.34 to 0.37 s, save complete in 1.80 to 1.86 s.
  Blast Corps (N64): 0.50 to 0.88 s and 1.10 to 1.53 s. Every state file was
  replaced, nothing was left behind, and a menu restart right after an exit
  worked. Build 4, Crazy Taxi, n=3: menu 0.37 to 0.38 s, save 1.82 to 1.85.
  Build 3, n=8: menu 0.32 to 0.41 s, save 1.80 to 3.61 s,
  slowest right after the install; the log of the last launch shows its resume.
* **[Bluetooth](BLUETOOTH.md) on A**: three rounds of on and off, the drivers
  loaded only while on.
* **Shutdown on C** (build 3), requested as the menu does, over USB (n=1): it left USB and
  was still off a minute later. The restart before it, after a Dreamcast exit,
  logged no refused read-only remount and the settings image needed no recovery.

B had five clean [cold starts](LPDDR3.md) with build 3. Not checked yet: the rescue tool,
exits with the real buttons, a USB pad or sound device, a paired controller.

## Private integration at 08fe2b7

The previous build used clean source
`08fe2b7d0f1dac418596a62f64e1ed1f40aa3ede` and release ID
`v6.23-i08fe2b7`. A matching release name alone cannot identify a device:
the SYSTEM now on B and C is not the one in this table. The USB slot
changes the boot inventory. Preserve each board's original card, prefix,
profile, owner key and host identity.

| Component | SHA-256 |
| --- | --- |
| SYSTEM, 328,192,000 bytes | `60aa21391d846c29d2996806d64e6102f6a4c26fee8d50978b8fb476d777c342` |
| Linux 7.0.11 LZ4 | `d2f7b709ffefe69df998a83dbdfb2ebf0b274598b4c36f8b28fcca90e44f6931` |
| Panel DTB | `e6458c1fc25cfeeeab3d496443df647b44fad8179175b5a198a5b6e1a49397a2` |
| Combined early archive | `57900e36e7ada77c77d33969c74d9f12e779415fd64938c8a293042b959af431` |
| Blank STORAGE before provisioning | `82c37386a7b8b03c7cf5836894caba32af88627cdde16082d89e34adc3d92383` |

All 11,659 regular files matched a separate extraction. The 38 core
binaries include three ARM32 cores. Both frontends passed their disposable
save tests. The service guest passed defaults, overrides and fresh storage.
The Mac suite passed 127 tests with two Playwright skips. Five focused
reruns passed with Chromium and filesystem tools, including the skipped
tests. Linux-only sections of the Mac suite remain conditional.
The source decoder passed 512, 1024 and 2048 MiB. Separate layout A images
passed FAT and exFAT handoff and the owner-key tests on slots 2 and 0.
These tests start after firmware. Linked SPL replay exercised SD setup,
placement and failures separately on both loader binaries.

The previous ROCKNIX builds and independent comparisons below are
historical evidence. Its manifest digests by slot were

- B, slot 2, `e1cef117bd06e841075908d0bb848756ee7e5d8cb3610cd5d11774b7030cf1b7`
- C, slot 0, `bb0ddbfe20789121397a978d194aeec5c6035b1fb01458effe7b351034881055`

### Physical evidence on 20 December 2026

Private recovery reference only. Both original layout A cards passed
reader identification, independent double reads covering all allocations
and every byte to be replaced, filesystem checks and physical readback.
C had the exFAT dirty flag after shutdown. Its offline checker found no
structural errors. Four regenerated catalogue files differed from the USB
snapshot. All personal files matched. The previous stock account database
failed the guest's locked-root check. Use the independent locked seed and
retain C's own owner key, host identity and settings. Keep its input service
CPU online files read-only and the lid open. An attempt to power off the
old installation on attached USB restarted C and the closed-lid policy
parked cores automatically. This is separate from the unexplained reset.

The Mac recovery check reconstructed both provisioned images using one
shared SYSTEM. The populated extents matched the card readbacks and both
reconstructed images passed the service guest again. Recovery restores the
installation snapshot. Preserve subsequent saves and profile changes before
any repair. No fault injection on either original card.

| Device and start | Firmware counter to usable, ms | Linux usable / storage / apps, ms |
| --- | --- | --- |
| B restart, n=3 | 1080.69–1082.01 | 193–196 / 620–628 / 2900–2980 |
| C restart, n=3 | 1126.91–1171.51 | 195–197 / 614–617 / 2910–2990 |
| B first cold | 1230.41 | 199 / 643 / 2930 |
| C first cold | 1167.06 | 198 / 1003 / 3350 |
| B second cold | 1202.85 | 198 / 639 / 2970 |
| C second cold | 1135.57 | 195 / 611 / 2980 |

Both units shut down normally on unplug with an idle menu. The operator
confirmed lights out and working D-pad input on the next open-lid start.
The two live SYSTEM hashes, both full prefixes, the three C input service
mounts and native screen-off services checked out. All 21 preserved files
on B and 8 on C matched after removing disposable additions and restoring
test saves and recent entries. Derived catalogue files are counted separately.
Enable the native screen-off service again after restoring the initial
installation snapshot. Never reuse the old stock suspend override.

The counter origin is not measured power-on. Previous B with local mixer
overrides was 1078–1079 on restart and 1214 cold. Apps took 3220–3240.
C's previous closed reference was 2001.93 with apps at 5520 (n=1).
Card contents, system, lid and loader differ across trials. Attribute
neither delta to an individual component.

- Physical menu, D-pad, selection, back, tone, video, reading and return
  passed on each. SSH, catalogue, Favorites, battery policy and personal
  data checked against each unit's own records. B's DAC was on without
  the three local audio overrides. Software standby muted B and restored
  its 45% sink and input. No standby or CPU cycling trial on C.
- Gambatte and DraStic ran on both, with PCM movement and save checks
  across restart. DS cartridge byte 33 advanced from 2 to 4 on each.
  C applied the automatic GB state and pushed 230 frames with zero drops.
  The SDL2 Wayland port rendered 182 frames on B and 181 on C. B also
  exercised mGBA and Beetle PCE Fast. The new PCE core uses a separate
  managed namespace. Never move old progress implicitly. A single earlier
  PCE launch had no confirmed input source. No repeated launch during tests.
- USB advertised 500 mA. B above 70% selected 100 mA as configured.
  C inhibited charging at 70%. Its first sample at 12 seconds showed
  1500 mA before settling to 500 mA. Check early USB timing separately.
  These are PMIC settings. Physical current, a new 68% crossing, headset
  switching, accessory reconnect, shared and disk saves, live rescue
  and exhaustive emulator coverage remain open.

## Installed development system on B

The following measurements describe the **previous** private installation.

Card B, slot 2, 2 GiB, original layout A and experimental loader
`7b370b2a`. The complete original card was read twice and the recovery
copy verified before replacing the two filesystems. Retain the whole
prefix. Use the private B wrapper in the device lab instructions for SSH.
Keep personal saves out of this profile.

- `v6.23-bdev`, manifest `e03d25941d89`, SYSTEM `3ce607b9d06f`,
  Linux 7.0.11 `d2f7b709ffef`, panel DTB `e6458c1fc25c`. Incremental
  multilib with 38 cores. Apps, launcher, early init and composition at
  a088914 reused the 35d7fd8 base and 6edfe16 stage inputs. Later main
  changes require fresh qualification. The actual B filesystems passed
  guest startup and SSH checks before card installation.
- First boot reached the menu but the generic codec profile left DAC off.
  PCM stalled and two game exits timed out (137). Enabling DAC restored
  DMA. B ran the generated [mixer paths](../tools/system/README.md#audio-session)
  via a persistent WirePlumber override. The SYSTEM digest excludes it.
  Check the next integrated root without the override, including jack
  insertion, unplug, saved levels and first sound.
- Physical display, D-pad, tone, video and reading passed. Gambatte, mGBA
  and Beetle PCE Fast resumed and saved across ordinary shutdown. All
  three returned to the selected row with input ownership restored.
  ARM32 gpSP ran 120 frames with null drivers. Volume survived restart.
  Both ABI observers initialized and closed all 38 installed cores in
  disposable processes. Nestopia and fMSX also passed their authored
  input, picture, sound and state checks on B. Other cores still need
  content coverage.
- With the override, warm counter to usable menu was 1078–1079 ms (n=2),
  cold 1214 ms (n=1). Linux input 190–193 ms, usable 192–195 ms, storage
  620–639 ms and apps 3220–3240 ms. First Gambatte selection after boot
  reached the KMS buffer log at 882 ms and moving PCM at 1262 ms. Repeat
  109 and 301 ms (one pair, 20 ms polling). Neither measures perception.
  The closed reference lacked power margin for a matched launch trial.
- Closed boot with native charge guard initially failed the volume step
  and persisted standby mute through restart (apps at 4960 ms, n=1).
  With the new route and volume scripts in local service overrides,
  apps reached 3250–3330 ms (n=10). First software wake restored the
  previously audible speaker at 55. Deliberate mute survived close and
  wake. Retest early wake and accessory changes on the integrated root.
  Start open for timings because early standby can save the temporary
  performance governor. The natural 70% cutoff reported inhibit-charge,
  both health fields Good and zero faults. On a later closed boot B held
  at 69% with charging inhibited, then naturally reached 68% and logged
  charger=enabled. The PMIC reported auto and the battery Charging.
  One crossing on powered USB, configured at 500 mA with both supplies
  Good and zero faults. No forced drain or external current measurement.
- Prioritize cold provider and graphics startup. The smaller kernel loaded
  about 74 ms faster than the reference, while initramfs transfer and
  unpack added about 16 and 13 ms respectively. Check the extra 190–210 ms
  to app readiness with the override against integrated audio prewarming.
  Keep the H700 mixer behavior, fixed controls, provider compatibility
  scripts and verified suspend policy until their consumers are covered.
  Inspect the Wayland probe before direct KMS and repeated service setup
  before removing libraries or accessory paths.

### Cold application reads on B

On powered USB after software wake with the performance governor, compare
the first selection after restart and the same item again. The trials
changed read-ahead on the read-only SYSTEM loop after startup. Restore
the 128 KiB default after each trial.

| First selection | 128 KiB | 16 KiB |
| --- | ---: | ---: |
| Gambatte first KMS buffer log, ms | 887.5–888.2 | 808.1–808.7 |
| Gambatte card reads to that point, KiB | 10644–10700 | 9180 |
| Gambatte three buffers and audio log, ms | 1327–1334 | 1290–1299 |
| mGBA first KMS buffer log, ms | 951 | 862 |
| Movie kiosk ready, ms | 1023 | 935 |
| Movie moving PCM, ms | 2002 | 1823 |

Gambatte ABBA, two runs per setting. One pair each for mGBA and MPV.
The mGBA control included an extra wake before selection. The movie
resumed from different saved positions. The observer polled every 8 ms
after button release. These are software events and whole-card counters.
Repeat games read zero sectors through the buffer markers. Gambatte's
first exit took 259–289 ms at 128 KiB and 279–289 ms at 16 KiB. Movie
return took 273 and 281 ms. Keep the default pending matched first
content and return measurements on the integrated root, including larger
cores and sustained reads. Keep the separate data volume unchanged.

### B guest comparison

The private comparison `v6.23-bcheck` (manifest `63492e434d6c`, SYSTEM
`606a390c9b1e`) combined RC4 stage outputs at 7a73734 with composition
and boot runtime at 96553f2. All 11,660 files matched the extracted root.
Only bird-gain and WirePlumber state-routes differed inside SYSTEM from
RC4 `51c29fda72f4`. The boot partition carries the volume deferral.
The B image passed guest FAT and exFAT handoff through services and slot
2 owner-key checks. The decoder fixture passed at 512, 1024 and 2048 MiB.
This comparison preceded the current integrated installation.

On B, the RAM-bound RC4 ARM64 frontend ran Gambatte with the installed
core, saved and returned (355 frames, zero drops). Process PSS during
play was 45,717 KiB versus 45,506 installed, one sample each with
different backing stores. Only Beetle PCE Fast and DeSmuME changed core
binaries versus B. In isolated processes their authored cartridges kept
advancing across installed → comparison → comparison → installed, raw
and compressed. This checks bytes in a shared disposable directory.
Changing core identity also changes managed paths. Keep real migration
and the later shutdown fixes as separate gates.

## Private integration

**Historical comparison.** `4dadacea11fc-multilib-8c39d8860048`, all languages,
38 cores and both ABIs. Rebuilt base at 35d7fd8, frontends, cores, reader,
providers and boot inputs at 6edfe16, SYSTEM at ffa6add, C trial overlay
at 4dadace. The earlier comparison used `d68cc76357da-multilib-03c6cb28bfdc`.

- All six SYSTEM inventories matched the extracted bytes. Multilib has
  11,654 regular files, 972,409,225 bytes before compression and
  327,749,632 bytes on disk. Common sparse seed `82c37386a7b8`.
- A second clean ARM64 base and SDL provider build reused the other
  component outputs and ARM32 tree. The only extra file was a duplicate
  183-byte libmount initializer. With the byte comparison in `console.sh`
  the multilib SYSTEM, file manifest and STORAGE matched byte for byte.
- Full and multilib passed guest boot at 512, 1024 and 2048 MiB with the
  panel and HDMI trees. Native also passed. Private signed rehearsals
  covered split and native updates, six profile transitions around
  multilib, languages, pack removal and restoration, repair and user data.
- The [private spare](CARD_LAB.md#independent-first-boot) binds this
  SYSTEM to `v6.23-multilib` at e4ca6b5 with an empty catalogue. Deployment
  manifest `6796cc6ccf51`, whole file `907ee96611c3`. An ARM64 guest
  mounted the actual FAT and exFAT partitions through to services.
- C ran its own trial PID 1 from RAM under the previous kernel.
  Production trust and save migration remain open.

### Matched trials on C

The incremental 15 December assembly `239f7e24c6d0-multilib-a5c3eea0d1f6`
reused the base, providers, reader, port libraries, native apps and 36 cores.
The clean 16 December replay is `fd6314b714b5-multilib-ade635988af4`.
Treat both as comparisons. For each row below, rotate programs from RAM
on the installed kernel, CPUs 0–3 with the installed governor, null audio
and video, two warmups, eight measured runs. Times are process medians in ms.

| Workload | Installed | Earlier | Current |
| --- | ---: | ---: | ---: |
| GB one frame vs 15 Dec | 96.8 | 112.1 | 60.1 |
| GB one frame vs 16 Dec | 95.5 | 68.5 | 59.9 |
| GB 600 frames vs 16 Dec | 650.8 | 584.2 | 575.4 |
| MPV five frames vs 16 Dec | 234.9 | 188.0 | 187.4 |
| ARM32 gpSP one frame vs 16 Dec | — | 67.9 | 58.3 |
| ARM32 gpSP 600 frames vs 16 Dec | — | 382.0 | 369.2 |

Keep full RELRO. The old partial RELRO experiment recovered 42 ms at
480 MHz by allowing lazy binding. On C the loader now reports 5,034
startup relocations on ARM64 (14,899 on 15 December, 5,031 on 16 December)
and 4,928 on ARM32. The build checks count 5,037 and 4,932 symbol
relocations in the two files. All 38 cores loaded with eager binding.

**Open ARM32 regression.** The previous integration has identical ARM32
frontend and DeSmuME bytes. There, 160 unpaced frames without
auto-load or auto-save, slowed from 12,623.5 to 12,728.8 ms in eight of
eight pairs vs 16 December. With resume it went from 13,479.1 to 13,502.4 ms
and peak RSS fell from 132,054 to 120,938 KiB. Crossing just the frontends
on resume gave 13,376.2 ms for the new frontend and old core, 13,599.5 for
the old frontend and new core. Investigate core `46e4cd27` against
`6d6e7eec` with the save guarantees intact. One-frame startup improved in
both modes. The current resume medians are 13,474.7 and 13,479.9 ms,
with overlapping ranges. This does not measure paced play or preferred DraStic.

In six paired whole-system trials under the same installed kernel with
CPUs 0–3 at the performance setting, application readiness moved from
4013 [3912–4465] to 1504 [1461–1519] ms from PID 1. Settled process PSS
fell from 39,053 to 35,013 KiB. Over five seconds of idle, the trial
cgroup accrued 0.57 and 0 ms CPU respectively. These are [isolated runtime
trials](BOOT_TO_GAME_HANDOFF.md#what-start-up-still-waits-for). The
installed early menu does not wait for PID 1.

In six more pairs, queue a ZIP before the storage signal with data already
mounted. PCM advanced at 2051.5 [2034–2076] ms with the built-in pad and
2468 [2428–2517] ms with two. The second display change followed at 2095
and 2513 ms. Cancellation, missing content, replacing an intent and input
reconnection passed. Twelve settled game returns matched the original
visible pixels at 179 [174–198] ms from the exit helper to the usable menu.

MPV paused, sought, reconnected and resumed audio and video. In two reader
runs 44 injected page turns changed the display buffer in 19.2 [9.2–35.1]
ms. Two Penguin Command starts reached PCM at 5028 and 5051 ms. SDLPoP
started without licensed game data. Both original scripts ran under the
kiosk and returned on a controlled exit. Both logged a missing UTF-8
Compose table in this build. Physical display, sound and gameplay remain
unverified.

In a separate C trial both ports found the [restored keyboard data](../tools/system/README.md).
All 5,125 sequences and a custom include matched on both ABIs. First table
lookup with the text vs prepared fallback took 11.59 vs 0.15 ms on ARM64
and 14.59 vs 0.26 ms on ARM32 (four alternating pairs). No measured
whole-port gain.

### Clean rebuild, 16 December

Every stage ran from empty volumes with the network off outside the fetch
stages, so the declared inputs are complete. RetroArch loads FFmpeg's
recorder and player only on use, libraries bind their own calls at link time,
FFmpeg uses OpenSSL and the kernel drops unused drivers. Host only, one
pinned CPU in an arm64 container, alternated runs, median (p95) ms:

| Workload | n | 15 December candidate | Rebuilt |
| --- | ---: | ---: | ---: |
| `retroarch --version` | 150 | 4.57 (5.91) | 1.69 (2.20) |
| GB, one frame | 150 | 7.31 (7.89) | 4.31 (4.78) |
| GB, 600 frames | 60 | 64.74 (67.07) | 60.66 (64.09) |
| MPV, five frames | 60 | 68.61 (72.55) | 66.37 (69.93) |

RetroArch resolves 5,031 symbols before main instead of 14,899. The rebuild
also contains the save fixes up to fd6314b, so this is not the linking change
alone. The matched hardware results above include the later integration
changes as well.

Differences from 15 December, 330 of 11,076 files in the multilib image:

- Shared libraries and programs in both ABIs: the link option and FFmpeg's
  inputs. `ld.so.cache` follows them.
- Two new files: `libretroarch-media.so`, one per ABI.
- Six cores: save fixes in beetle_ngp, gambatte, handy, mgba, pokemini and
  puae2021. TIC-80 is the only core whose build takes Buildroot's link flags.
  The other 28 AArch64 and all three armhf cores are identical.
- Those seven cores have new save owners.
- Kernel built-in module lists, and Python's record of the build flags.
- The device tree, boot firmware and STORAGE seed are identical.

## Device references

| Unit | Installed | Notes |
| --- | --- | --- |
| A with card A | v0.1.0-alpha.1-ie59d38d (build 13), slot 1 | 2048 MiB, layout A, DATA p2, 31 GB card, written from the first [alpha](ALPHA.md) test image |
| B with card B | v0.1.0-alpha.1-if50566a (build 12), slot 2 | 2048 MiB, layout A, DATA p2 |
| C with card C | v0.1.0-alpha.1-ie59d38d (build 13), slot 0 | 2048 MiB, layout A, DATA p2 |

That table is of 22 December. A has `1c9d2aa6` with bird-boot since 24 December, B and C `fe50103b`. All are ours for development. dani needs no backup
or recovery copy of A or B.

Read `kernel/work/device-lab/README.md` before SSH. Verify SID, CID, layout,
release and the 16 MiB prefix against that unit's own backup. Never exchange
prefixes. Keep C open. Keep the 70% cap and recheck USB limits and
the protected timer after every reconnect. The supervised minimum on stable
USB is 20%. See [screen-off charging](../DEV_WORKFLOW.md#screen-off-charging).

Previous C reference (v6.23-packs1, b69dec7e, one-copy e739931c)

- C reached usable menu, storage and apps at 2009, 2452 and 7323 ms from the
  ARM counter (206, 649 and 5520 from Linux), one observation on the
  current boot. The loader offset was 1802.845 ms.
- The gauge held 70% for 1,005 samples over 4 h 11 min with charging paused.
  A natural restart at 68% is unobserved on C.
- The previous suspend script logged a missing `/tmp/.process-kill-data` when
  no content runs. The final state was correct.
- C's clock was about 41 hours ahead of the Mac. Use monotonic time, and
  check time trust before testing expiry.

## Reset evidence

C restarted during repeated [standby trials](BOOT_TO_GAME_HANDOFF.md#software-standby).
The fresh Linux log has PSCI 1.1, CPU_IDLE with the menu governor but
no registered idle driver, a 16 s sunxi watchdog and panic=5. Neither
the current log nor an empty pstore distinguishes a reset, a panic or
a supply event. The builds of that time had no RAM or block pstore
backend. Every build since has a [crash log](CRASH_LOG.md)
(a note on the card plus the PMIC power-off cause; RAM does not survive a
restart on C). Preserve the
existing recovery media.

A [stress run](C_RESTART.md#the-stress-run-on-c) on 2026-12-24 did not bring it back, so C's old limits on core
switching and standby are gone. Ranked candidate causes are in [C's restart](C_RESTART.md). None is proven.

Separate the following checks. None identifies a cause for C's reset.

- [Linux clock order](../tools/system/README.md#clock-transitions).
  In the linked 7.0.11 control both muxes returned before the PLL
  callbacks. Test the ordered kernel on a separate disposable system
  before considering real transitions. Leave the wider gate policy
  separate. The PHY2 vote leak also reproduces independently.
- PSCI. C advertises PSCI 1.1 via SMC. Only s2idle was exposed under
  mem_sleep. A successful CPU-off entry in the log says nothing about
  subsequent CPU-on, reset reason or deep sleep support.
- TF2. The second slot uses a separate PE4 supply. The live regulator
  was disabled. The keep-power property belongs to SDIO Wi-Fi. Reconcile
  ROCKNIX 0159 with card-present, card-absent and rail measurements before
  changing the DTB. Confirm firmware pin handling with the loader owner.
- Wake. The installed DT marks the lid switch as a wake source. Verify
  lid, power button, USB and PMIC wake independently from standby grabs.
- Before moving display probes, inject a DE33 planes device with no
  driver data, then bind, unbind and retry. Balance clocks, reset and
  device references on every exit. Establish supplier readiness and
  lifetime before the mixer retains a pointer. No reset attribution.

Coordinate reset reason capture and any future ramoops window with
the firmware owner. A window would have to survive DRAM initialization,
avoid the loader, decompression, DTB, initrd and active Linux ranges
on both memory sizes, and be reserved consistently in the final DTB.
Do not assume DRAM retention or repurpose an address. A firmware
observation of reset status before clearing it could avoid a RAM
reservation. The current ABI, boot layout and release pins are unchanged.

## Reuse before rebuilding

On this Mac the ignored `kernel/work/composition` holds the checked source
archives. Docker images `bird-source` and `bird-source-boot` use tag
2025.02.20, linux/arm64. A build uses one volume and its `-armhf` pair.

`bird-source-final` and `bird-source-final-armhf` are the only pair kept: build 15's, all
stages from `607a8df1`. `compose.sh` rejects a pair whose `buildroot.patch` differs, and then
only its `cache` folder of checked downloads carries over to an empty pair. Otherwise a stage
can be reused while its recipe and everything below it are unchanged.

**No stage after the base checks the recipe an earlier output came from.**
`system-multilib` packs whatever is there. `tools/system/changed-steps.py BUILT` names the steps of
`release.sh` to run again since the commit the outputs were built from, in about two seconds. It follows the
names in the recipes in both commits, and a file it can't place counts as changed for every step that could read it.
It works on whole steps, so a single core or package is still chosen by eye. `release.sh` keeps the
commit of each finished step in the volume (`/work/built/STEP`) and refuses to pack an old one. The record lies
in the first volume of the pair, and both volumes name their pair (`/work/built/pair`). A step runs again only if both
names fit and no container has either volume, because its older output is deleted first. One writer for each pair.
A base without a record gets one by hand only if its log proves the commit,
and then both volumes get the name as well. Don't take
cores from `bird-source-clean` or `bird-source-replay`. Their Flycast cannot
resume Dreamcast games.

Object files and some sources were trimmed from the two bases to save disk.
If a base recipe changes, run `make PACKAGE-dirclean` for the changed package
and `busybox` before the `base` or `armhf` stage, or use empty volumes.
The serial-Image is a guest diagnostic. Never substitute it for the H700 kernel.

For the host suite put a Python with the two packages that
[CI installs](../.github/workflows/host-tests.yml) first in PATH, unset WORK
and run `./run-host-tests.sh`. Assembly steps refuse to overwrite finished trees. Never deploy
`images/rootfs.squashfs` or use a private test as production provenance.

[`release.sh`](../tools/system/release.sh) runs every stage of the one build in
order, times each, and ends with a signed `.birdupdate` file. It needs a clean
checkout of a pushed commit and an unused volume pair:

~~~sh
BIRD_SOURCE_VOLUME=bird-source-next BIRD_CACHE_VOLUME=bird-source-final \
    tools/system/release.sh OUT NUMBER FOLLOWS KEYS
~~~

For a full replay use an unused volume pair and the same checked cache. Only
the fetch stages need network access.

~~~sh
(
set -eu
export BIRD_SOURCE_VOLUME=bird-source-new
export PATH="/opt/homebrew/opt/llvm/bin:$PATH"
for stage in fetch check base fetch-boot firmware kernel early \
             fetch-cores cores apps clients saves system system-test \
             fetch-providers providers port-libs fetch-reader reader \
             fetch-native-apps native-apps system-native system-native-test \
             system-full system-full-test system-packs system-packs-test \
             fetch-armhf armhf apps-armhf saves-armhf \
             system-multilib system-multilib-test
do
    tools/system/build.sh "$stage"
done
for profile in console-full console-multilib; do
    for display in off on; do
        BIRD_PROFILE=$profile BIRD_HDMI=$display tools/system/build.sh boot-test
    done
done
BIRD_LANGUAGES=en,es,fr BIRD_IMAGE_SUFFIX=regional tools/system/build.sh system-multilib
for stage in native-boot-test update-test native-update-test multilib-update-test; do
    tools/system/build.sh "$stage"
done
)
~~~

For a [native-only build](../tools/system/README.md#native-applications-without-compatibility-imports)
omit the compatibility providers and port libraries. Keep the reader.
Testing transitions between profiles requires both endpoints.

## Source assemblies and earlier comparisons

Buildroot 2025.02.20, GCC 14.4, glibc 2.41, Linux 6.12 userspace headers.
TF-A 2.12, U-Boot 2026.01 and Linux 7.0.11. The private update rehearsals
pin `d2f7b709ffef` (LZ4, 8,439,040 bytes). A second clean build reproduced
the compressed and raw Image (`49bad7e55100`, 15,990,792 bytes). This adds
deferred page initialization to the previous `4c78a4e500b3` build. Keep
the production verifier and card unchanged. The kernel includes the
[codec](../tools/system/README.md#codec-power-up),
[charging, fault](../tools/system/README.md#battery-and-usb-current),
[USB host](../tools/system/README.md#usb-host-power),
[clock](../tools/system/README.md#clock-transitions) and
[gamepad](../tools/system/README.md#h700-gamepad) fixes. QEMU has no PMIC or
H700 clocks. Physical validation still includes the first audible sample
and any speaker pop without the 700 ms delay. Earlier pins are in Git.

| Private assembly | Bytes | SHA-256 prefix | Retention |
| --- | ---: | --- | --- |
| console | 162742272 | 0348061bf4a2 | Common runtime and cores |
| console-packs | 119615488 | 6ee906c9cc6b | Kept with 35 core packs and shared MPV |
| console-full | 317284352 | 32f29b6bfd34 | Kept with optional providers |
| console-native | 224636928 | 9c1cde622f2b | Native providers only |
| console-multilib | 354856960 | 1bceb020935e | Kept with both ABIs. Adds the [two-step device replay](../tools/system/README.md#device-replay), [split audio session](../tools/system/README.md#audio-session) and [trimmed startup](../tools/system/README.md#startup-units). Run [on C](BOOT_TO_GAME_HANDOFF.md#trimmed-startup-units) |
| native en/es/fr | 220532736 | 55a3fe71519d | Earlier offline composition test |
| multilib en/es/fr | 350408704 | 788d879f24d8 | Used by the multilib update rehearsal |


SYSTEM sizes exclude the packs and the separate 256 MiB STORAGE seed
(`9f4270517377`, 21,868,544 bytes used). Existing STORAGE and DATA are kept
on updates.

The frontend is RetroArch 1.22.2 with 35 AArch64 and three armhf cores.
Managed [core and metadata selection](BOOT_TO_GAME_HANDOFF.md#managed-provider-replay)
ignores user shadows in `/tmp/cores`. MPV, KOReader, PPSSPP, OpenBOR and
Box64/86 are source builds.

### Remaining imports

Each import that still enters the source build, from the pinned ROCKNIX
tree (`patches.tgz` at 3e4ee585) or a closed or sealed archive, with what
runs it and what happens next. Traced on 2026-12-22 against `main`; nothing
here changes installed state.

| Import | Recipe | What still runs it | Verdict |
| --- | --- | --- | --- |
| setemu.sh, bezels.sh, rocknix-memory-manager, amionline, run, 090-systemd.conf | console.sh | Nothing | **Retired** in 2876618. [retired-imports.tsv](../tools/system/retired-imports.tsv) gives each reason; its test keeps them out. Needs Mac: a console-multilib build and check-system.py |
| 23 kernel patches, 14 H700 device trees, 10 panel blobs | kernel.sh | The kernel and its display | **Keep, pinned per file.** Board support with no upstream or own replacement yet. Drop each patch when mainline carries it ([rehearsal](KERNEL_SPECIALIZATION.md)) |
| TF-A asm patch, U-Boot DRAM patch | firmware.sh | The loader | **Keep.** Loader changes need dani's decision |
| BusyBox init template, busybox-init.conf, functions, kernel-overlays-setup | compose.sh, early.sh, console.sh | The early archive before bird-init | **Own later.** Part of the [deferred architecture pass](BOOT_CONTRACT.md#pre-release-architecture-pass-deferred) |
| runemu.sh, setsettings.sh, ten profile.d files, volume, brightness, chksysconfig, suspendmode, rocknix-fake-suspend, H700 ledcontrol | console.sh, wrapper.py | The script launch path, start_*.sh, standby policy and fixed workers | **Own in steps.** Each is hash-pinned and specialized. bird-run already fixes the profile's exports for direct launches; the script path still sources ten profile files per launch, eight from ROCKNIX. Wait for the frame latency and performance mode work, which change these paths now |
| system.cfg, retroarch.cfg and core options, four .opt files, controller database, mpv keys, hotkey map, hwdb and udev rule, tmpfiles, RetroArch mounts and sounds | console.sh | Defaults copied on first use | **Keep as pinned data.** Defaults, not code; user copies survive updates |
| Units: hdmi-hotplug, video, sixaxis@, var.mount, userconfig, machine-id, rocknix.target | console.sh, units.sh | bird-init's table and systemctl names | **Owned by the supervisor, HDMI and Bluetooth work.** Not touched here |
| NetworkManager.conf, iwd main.conf | console.sh | Wi-Fi | **Owned by the Wi-Fi work** |
| Realtek Wi-Fi and Bluetooth firmware, regulatory database | console.sh | The radio and the kernel's regulatory check | **Keep, justified.** Closed firmware runs on the radio and has no open replacement; the database is signed data the kernel verifies. Licence notices ship beside them |
| 12 RetroArch and 54 core patches | apps.sh, cores.sh | RetroArch and its cores | **Owned by the frame latency work** |
| DraStic, the PortMaster archive, Box64 and Box86, 38 compatibility binaries, x86 shells and libraries | providers.sh, armhf.sh, port-libs.sh | DS, ports | **Optional parts** (dot, issue #5 tasks 43 and 44). Redistribution is dani's (task 42). The native profile already builds without seven of them |

Found while tracing: mount-storage.sh wrote `swap.conf` for the memory
manager, which nothing starts under bird-init. That write is gone. Swap and
zram belong to [idle memory](IDLE_MEMORY.md#full-memory). Licensing,
redistribution, codec notices and security review are open. The silicon
boot ROM cannot be replaced.

## What the trials established

| Change | Result on C unless noted | Evidence |
| --- | --- | --- |
| Source clients, warm GB launch | 1020 → 884 ms, return unchanged. Placement and settings differed | [Comparison](BOOT_TO_GAME_HANDOFF.md#source-sdk-and-client-comparison) |
| Direct settings | 910 ms cache hit → 882, 1259 on a miss | [Sessions](BOOT_TO_GAME_HANDOFF.md#direct-source-sessions) |
| Joined save writer, scope client, gated launch | Return about 505 → 353 ms, launch 862 → 838 | [Quit](BOOT_TO_GAME_HANDOFF.md#final-quit-and-thumbnail), [scope](BOOT_TO_GAME_HANDOFF.md#foreground-scope-identity), [gate](BOOT_TO_GAME_HANDOFF.md#gated-launch) |
| Generated core options | GB process 655 → 623 ms, peak memory down in four cores | [Cores](BOOT_TO_GAME_HANDOFF.md#core-loading-and-translated-options) |
| Software standby | Blank 328 → 23 ms, ready 827 → 287 | [Standby](BOOT_TO_GAME_HANDOFF.md#software-standby) |
| Prepared reader languages | Spanish page workload 855 → 299 ms | [Languages](../tools/a53/README.md#prepared-language-catalogs) |
| Port libraries | All 59 legacy paths load, ten more from source | [Ports](../tools/system/README.md#port-library-ownership) |
| Image modes | All pass guest defaults, overrides, damage and five restart points | [Guest](../tools/system/README.md#read-only-system-and-guest) |

These are separate experiments and overlap. Never add them. Counterexamples
matter as much: direct core linking did not speed play, one corrected Listen
start took 1745 ms, and the default source AAC encoder was slower until tuned.
