# Handheld checks owed

Checks still owed for changes already on `main`. Remove a line once its result is
recorded in the document that owns it.

Reviewed up to main adc6640 (2026-12-22). Keep the 20% battery minimum, 70% cap and C's CPU mask.

## Ready for the next build
An ordinary build from main at the commit that added this line, or later. The
screen-rate records are off by default since f43e7b2, so de046a5 no longer has to be
kept out. The HDMI display tree stays a separate choice.

## Order of work
Set by the phase lead, 2026-12-22. The sections below hold the steps.

1. **Baseline build** of `main` on A, B and C through Tools > Update. Then the checks
   that need no hands, B1 (kiosk timing) and B6 (frame delay) first.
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
3. **Which panel B has.** A and C report 305201, the original. Read B's ID from its start
   log ("MIPI Display ID") and leave pin PE6 alone.
4. **B5b, then B5.** A 120 Hz look with dani watching, then the screen rates.
5. **P1**, the next kernel build after the baseline.

## 1. Build (Mac)
- `tools/system/build.sh fetch-cores stella fuse mgba && tools/system/build.sh cores stella fuse mgba`. mGBA now builds with CMake and both its save checks must run.
- Both RetroArch ABIs after 14e7d64, the kiosk, both launchers, then `tools/system/build.sh console-multilib` and check-system.py.
- `bird-pipewire.patch` has only been checked with `git apply` against the pinned file: watch that it applies in the full series.
- Run test-bird-kiosk.sh with the SYSTEM tree.
- After the next `console-multilib` build: `python3 tools/system/load-map.py --system SYSTEM > /tmp/load-map.json`, with SYSTEM the image (needs unsquashfs) or its folder. If it stops on an unclaimed file, add its path to a row of `load-map.tsv` and run it again. Commit the table and `load-map-sizes.tsv`, which then hold real sizes. In the JSON, read `missing` (a library nobody ships) and `blocked` (what still links to a library marked remove) before acting on the [first cuts](COMPONENTS.md#first-cuts).
- `usr/lib/bird-import` holds the three Python files and the device's python3 imports `import_screen`. With `BIRD_ALPHA_PARTS=1`, seven parts.
- Start one game the script way (the run-content.sh fallback), after 2876618 removed six files.
- After the default kernel build, `h700-retime.patch` applies and builds in the full patch series.
- Unused 32-bit emulators removed (the build after 12): `tools/system/build.sh fetch-armhf && tools/system/build.sh armhf && tools/system/build.sh apps-armhf`, `apps`, the cores, `saves`, `system-multilib` and `system-multilib-test` pass. There is no `saves-armhf`. `apps-armhf` still needs an `-armhf` volume without `box86` and `compat`. Old `apps` and `cores` folders there are no longer used: delete them once. The SYSTEM has no `usr/bin/retroarch32` and no gpsp, desmume or pcsx_rearmed32 core, has `usr/bin/box86`, and is about 7 MB smaller than build 12.

## 2. On C, first install (safety and sound)
1. Done on build 11 (2026-12-22): no `deep`, boot, memory, saved volume, volume keys, RetroArch, MPV, a port and a 32-bit client ([results](AUDIO_SESSION.md#on-c)).
2. Not covered on build 11: sound in DraStic and in a real PSP game (PPSSPP only opened a dummy file), a game queued before boot, headphones in and out during play, lid closed (muted) and open (same level), USB and Bluetooth headsets.
3. RetroArch: button to sound, pause, fast-forward and rewind.
4. Tools > Bluetooth with Bluetooth off: first frame, D-pad, B returns to the same row. Switch it on, pair a classic pad and the 8BitDo, switch the pad off and on (the row follows), B during a search, X twice forgets.
5. Atari 2600 and Spectrum 128K: play, leave, resume, listen to the first second for a click.
6. Core parking (21d896c), after it passed on B: with the lid closed all four cores stay online, and waking is no slower. Read only, change no CPU state by hand.
7. Tools > Wi-Fi (8c2534e): time A to the list, join a WPA2 network, a wrong password leaves the working profile alone, PortMaster reconnects after a restart. After leaving, the radio and stack are off and `/run/bird/network-request` is gone. No network name or password in `Bird/log`. On a card without Wi-Fi the row goes straight back to the menu. The rest is in [WIFI](WIFI.md).
8. Saves after an update ([contract](DATA_V1.md#managed-core-ownership)), first on C, then B and A:
9. Build 12: applications ready against 1750 ms on build 11 (1560 on build 10), and a game queued before boot has sound at the saved volume ([start-up](AUDIO_SESSION.md#start-up)).
   1. On the old build, save inside a GBA and a GB game and note the place. Leave an Atari 2600 and a Spectrum game half-way. List `Saves`, `States` and their hashes over SSH.
   2. Install the new build. As soon as the menu shows, start the GBA game: the in-game save is there. `Bird/log` says "Bird save brought over".
   3. Back at the menu, wait until `Bird/state/saves-p2` appears. `Bird/log/save-adoption.log` has no "could not". The GB save is there, and the 2600 and Spectrum games resume. Every file in a `_p1_` folder has its old hash.
   4. Restart. `bird-bench.py boot`, launch and return times match the build before (the check adds one name lookup per launch).
   5. Save again in the GBA game, install the next build and look once more. Then switch back to the first build that has this change: the newest save is there in both.
   6. Once on B, cut the power within 10 seconds of the first menu after an install. After the next start every save is there.
10. After the 32-bit emulators were removed: one GBA, PlayStation and DS game open with their saves, a PortMaster port with a 32-bit binary and one Box86 port start with sound, and one port that uses RetroArch (2048) starts. Old `.dsv` files keep their hashes.

## 3. On B (speed and power)
- **B1 Kiosk timing:** [FRAME_LATENCY](FRAME_LATENCY.md) "Device checks" 1 to 5. `kiosk-latency --frames 1200` with `--work 0`, `8`, `12`, `15`, with `BIRD_KIOSK_COMMIT_LEAD_MS=0` against unset, at rest and with four busy loops. Reject if `refreshes_without_new_frame` or `discarded` rise. Then PPSSPP, DraStic, OpenBOR, and leaving a game.
- **B2 Tools rows:** MENU DIMMING agrees with `bird-dim status` and OFF keeps the menu lit past a minute. POWER cycles balanced, performance, saver; the file `Bird/state/power-mode` holds the word, or is gone for balanced; the next game logs `Bird power mode=`. Both values still show after coming back from Bluetooth. `bird-nav-latency.py` and boot unchanged.
- **B2b Import saves row:** the last row of Tools. With no `Bird/choices.txt` it shows and opens the tool. With a file holding the lines `bird-choices 1`, `-portmaster-runtime` and `-save-import`, it and PORTMASTER are gone, no gap is left, and the rows are still right on the first frame after a game. Opening Tools and moving in it cost the same as before.
- **B3 Power modes:** on C, build 11 restored every mode but saver never capped and performance cost 72 ms at launch. Both are fixed in a7b7b2d, so check on C too, after the next build: the cap reads 1008000, the GPU hold comes 3 s into the game, launch time equals balanced, and no kernel warning. Saver lowers `scaling_max_freq` about 3 s into Gambatte, Snes9x, mGBA and Genesis Plus GX, and it is back at `cpuinfo_max_freq` at the menu after a normal exit, a forced stop and a killed bird-scope. Performance: GPU governor `performance` in N64 and Dreamcast, `simple_ondemand` at the menu. Balanced: `/run/bird/perf.state` never appears. Battery: ten minutes each, ABBA, unplugged.
- **B4 Heat (f7158aa):** the CPU cooling device is bound to both trips. Under load the clock drops one step at 60 C and as far as needed at 70 C, and comes back. Then control against CPU-only cooling (GAMING_THERMAL_PROPOSAL.md).
- **B5 Screen rates (separate trial build, `panel_rates=1` in tools/system/kernel.sh):** a person must watch the panel, one panel version at a time. No record becomes a default before this.
  1. Boot with `drm.debug=0x02` (these are driver messages; 0x04 hides them). Start and leave a GBA game. The kernel log says "Retiming to 826 x 527 totals", then "813 x 533" on the way out, with no "Disabling the CRTC" in between.
  2. No dark, torn or rolled frame at either switch. Repeat 20 times, also with four busy loops, because a late write is the risk.
  3. Time launch and return against the default build with `bird-bench.py`. The switch waits for one screen refresh, so expect up to about 17 ms and no 250 ms gap.
  4. Back at 60 Hz (813 x 533) after a normal exit, the exit chord, a killed RetroArch, and the lid closed and opened during the game and at the menu.
  5. Then SNES (824 x 525) and a 50 Hz game (828 x 628), the largest changes. Ten minutes each: steady refresh, no crackle, no edge artefacts. Our kernel has no debugfs, so there is no `clk_summary`: check the pixel clock from the measured refresh and the totals.
- **B5b 120 Hz first look, needs dani watching:** one minute, then back to 60 Hz. B already advertises the 52 MHz mode, so this needs no trial build, only [refresh-look](../tools/a53/README.md#a-look-at-another-refresh-isolated-lab-only) over SSH with the menu on screen. Without arguments it shows 60 Hz for three seconds, 120 Hz for a minute and 60 Hz again. Any button stops it and brings 60 Hz back. It refuses a panel that isn't the original.
  1. dani watches for flicker, lines, wrong colors, a shifted picture, and how long the screen is dark at each switch. Any of these: press any button. At 120 Hz the upper white block should move clearly smoother than the lower one.
  2. Vblank intervals are about 8.33 ms during the minute and 16.67 ms after it. The menu comes back and takes buttons.
  3. It is a look, not a change of default. The rest is the [physical screen gate](DISPLAY_REFRESH_PROPOSAL.md#needs-mac-physical-screen-gate).
- **B5c 60 to 120 Hz with the screen on (same trial build):** the mode list has twelve extra 720 x 480 modes on the original panel, six of them at 52 MHz. `refresh-look --home 26000:826x527 --look 52000:826x527 --swaps 20 --seconds 3` switches 20 times. `switch_ms` stays near one refresh instead of about 250. The log says "Retiming to" and never "Disabling the CRTC". dani looks for a flash, a roll or a dark moment. Any of these: 120 Hz goes back to the full switch.
- **P1 Panel ID only in setup (h700-panel-id.patch, default kernel):** the canonical kernel build ends with both display trees at their pinned hashes. On A, B and C the picture comes up as before, `cat /sys/bus/spi/devices/spi0.0/panel_id` prints 305201 with the screen on, and the start log has no "MIPI Display ID" line. Compare `bird-bench.py boot` with the baseline. Open the file twenty times during a game: no glitch. Setup does not use it yet ([PROVISIONING](PROVISIONING.md#which-panel-source-and-host-only)).
- **P3 Built-in inputs without checks (default build):** the menu takes buttons at the first picture and its log says `input /dev/input/event4`. The same after leaving a game, and with a USB pad plugged in from the start. Lid closed and opened, volume and power keys in a game, buttons in a film, L2 and R2 at power-on. With the HDMI tree: a TV keeps standby away, and without one the lid still works. Every new kernel first passes `tools/cloud/check-boot-order.py`, because the numbers now stand alone.
- **P2 First light (separate trial build, `panel_light=1`, dani watching):** film ten cold starts of the baseline and ten of the trial in slow motion with the power light in view. Compare the first readable menu, and look for a white flash, lines or a fade. Then `refresh-look --swaps 5 --seconds 5` on both builds: `switch_ms` should drop by about 115. Lid closed and opened ten times. Any flash that the baseline doesn't have: the trial is rejected ([why](KERNEL_SPECIALIZATION.md#first-light)).
- **Every trial above and below:** record it with `play-trace --label GAME --arm NAME`, the control without `--arm`, in ABBA order, and keep the `compare` output. [Which reader covers what](../tools/a53/README.md#which-reader-covers-what).
- **B6 RetroArch late reading:** off against on for Gambatte, Nestopia and Gearsystem, two launches and 40 presses each, then Snes9x, Genesis Plus GX and Beetle PCE Fast. An override file switches it, no rebuild ([steps](FRAME_LATENCY.md#trial-on-b-check-b6)). Needs the first build with bird-pace.patch.
- **B6c RetroArch at 120 Hz (after B5b, B6):** add `video_swap_interval = "0"` to Nestopia's override. The log line says "Content mode: 720x480 at 120.00" with verbose logging, flips come every 16.67 ms and vblanks every 8.33, no black frames, normal game speed and sound. Battery over ten minutes against 60 Hz, ABBA. The menu is back at 60 Hz after every kind of exit.
- **B6b Games without the GPU (separate trial build):** the nine steps in [PLANE_DISPLAY](PLANE_DISPLAY.md#trial-on-b). After B6, because it raises the same delay.
- **B7 Core parking (21d896c):** `suspend.core_parking_required` reads 0, all cores are online with the lid closed, waking is no slower than before.
- **B8 RAM set:** the strap reads set 15, LPDDR4, 1100000 uV ([LPDDR3](LPDDR3.md)).
- **B9 Problem report:** press it twice: report-01, then report-02, A returns to the same row. Before that, play a game with an apostrophe in its name and connect a Bluetooth device. Read a report on the Mac: no game, Wi-Fi or Bluetooth name, address or serial number, and both the kernel and menu log sections are filled. Then fill BIRD-DATA: "REPORT NOT SAVED", the menu comes back, no `report.tmp` stays.
- **B10 mGBA, old core against new:** frame time and late frames, press to picture, sound in a 32768 Hz and a 65536 Hz game, one save, quit and resume, BIOS if present.
- **B11 Import saves:** with no old card it says so and returns. With a copy of a muOS card: counts, A copies, each save loads in its game, a second run finds nothing new. Hash the old card before and after on the Mac: every partition unchanged. Also import a game that was already tried on birdOS: its automatic state still opens first, so check what the player sees.
- **B12 What runs where:** [SCHEDULING](SCHEDULING.md#trial-on-b) steps 1 to 3 with [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only): its own cost, one trace of each baseline game plus Saturn and a port, then games on cores 1 to 3 against today's free placement in ABBA order. Traces from step 2 also fill G2 and the wakeups in G7. Never on C.
- **B13 PCSX-ReARMed, pinned against newer (one trial core, no other change):** build e18c574 with the [recipe changes](GAMING_STACK.md#pcsx-rearmed-version) on a branch and put it beside the pinned core.
  1. In an empty folder, `time ps-bench -n 2000 -w 300 CORE.so PROGRAM` for both at 1008 and 1416 MHz, median of five. PROGRAM is the built scene, or any PlayStation game on the card (it runs without buttons). Compare elapsed time: `ms` adds up all threads.
  2. Three games, one of them heavy in 3D and one with films, ABBA, 40 presses and 10 minutes each: frame time, late frames, press to picture, sound underruns, battery voltage, memory. Record each with `play-trace`.
  3. Launch time with the BIOS folder as shipped and with 50 files in it.
  4. A resume point and a memory card save made on the pinned core open in the newer one, and the other way round. No `pcsx-card2.mcd` appears.
  5. If all hold, PCSX with two images and no video thread, as in the short queue test. Adopt it only at a steady 60 fps.
- **FEL, needs dani's hands:** the six checks in [FEL](FEL.md#device-checks-for-dani).

## 4. Later
- A 1 GB unit should read set 14, 1.2 V and 1024 MiB. dani has none.
- C's restart: [C_RESTART](C_RESTART.md) checks 1 to 5 on C (read-only), loops 6 and 7 on B only.
- Save import: copies of real muOS and Knulli cards into a disposable birdOS card.
- HDMI: [HDMI](HDMI.md) device checks with a TV: sound at boot with and without it, plugged in and pulled out with music playing, headphones and Bluetooth.
