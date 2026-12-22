# Handheld checks owed

Checks still owed for changes already on `main`. Remove a line once its result is
recorded in the document that owns it.

Reviewed up to main b391bc3 (2026-12-22). Nothing below has been measured on a
handheld by this review. Keep the 20% battery minimum, 70% cap and C's CPU mask.

## Ready for the next build
4faa4f8 (+73c02d2), c3ffa94 (+14e7d64), f7158aa, fc8cb39, cb1bbcd (+b391bc3), f97f72a (+b391bc3),
1ae526a, 288047e, 2876618, 21d896c, 168b769 (does nothing alone).

**Leave out:** de046a5 (GBA screen mode, see B5). The HDMI variant (57c468e) needs another change first.

## 1. Build (Mac)
- `tools/system/build.sh fetch-cores stella fuse && tools/system/build.sh cores stella fuse`
- Both RetroArch ABIs after 14e7d64, the kiosk, both launchers, then `tools/system/build.sh console-multilib` and check-system.py.
- `bird-pipewire.patch` has only been checked with `git apply` against the pinned file: watch that it applies in the full series.
- Run test-bird-kiosk.sh with the SYSTEM tree.

## 2. On C, first install (safety and sound)
1. `cat /sys/power/mem_sleep`: must not list `deep`.
2. `bird-bench.py boot` and `mem` against build 10, cold.
3. Speaker at the saved volume, volume keys, headphones in and out during play, lid closed (muted) and open (same level).
4. Sound in RetroArch, MPV, one kiosk port, and a 32-bit Pulse client; then USB and Bluetooth headsets.
5. RetroArch: `pw-dump` while playing. Expect a 48 kHz stream asking for 512 frames at the 64 ms setting. Compare first sound, button to sound and xruns with alsathread/44100. Try pause, fast-forward and rewind.
6. Tools > Bluetooth with Bluetooth off: first frame, D-pad, B returns to the same row. Switch it on, pair a classic pad and the 8BitDo, switch the pad off and on (the row follows), B during a search, X twice forgets.
7. Atari 2600 and Spectrum 128K: play, leave, resume, listen to the first second. New Stella and Fuse binaries use new save folders, so states from the old build appear only after import.

## 3. On B (speed and power)
- **B1 Kiosk timing:** [FRAME_LATENCY](FRAME_LATENCY.md) "Device checks" 1 to 5. `kiosk-latency --frames 1200` with `--work 0`, `8`, `12`, `15`, with `BIRD_KIOSK_COMMIT_LEAD_MS=0` against unset, at rest and with four busy loops. Reject if `refreshes_without_new_frame` or `discarded` rise. Then PPSSPP, DraStic, OpenBOR, and leaving a game.
- **B2 Tools rows:** MENU DIMMING agrees with `bird-dim status` and OFF keeps the menu lit past a minute. POWER cycles balanced, performance, saver; the file `Bird/state/power-mode` holds the word, or is gone for balanced; the next game logs `Bird power mode=`. Both values still show after coming back from Bluetooth. `bird-nav-latency.py` and boot unchanged.
- **B2b Import saves row:** the last row of Tools. With no `Bird/choices.txt` it shows and opens the tool. With a file holding only `bird-choices 1` it is gone, nothing else moves and no gap is left. Opening Tools and moving in it cost the same as before.
- **B3 Power modes:** saver lowers `scaling_max_freq` about 3 s into Gambatte, Snes9x, mGBA and Genesis Plus GX, and it is back at `cpuinfo_max_freq` at the menu after a normal exit, a forced stop and a killed bird-scope. Performance: GPU governor `performance` in N64 and Dreamcast, `simple_ondemand` at the menu. Balanced: `/run/bird/perf.state` never appears. Battery: ten minutes each, ABBA, unplugged.
- **B4 Heat:** the CPU cooling device is bound to both trips, then control against CPU-only cooling (GAMING_THERMAL_PROPOSAL.md).
- **B5 GBA screen mode (separate trial build with de046a5):** a person must watch the panel, one panel version at a time. FIRST measure game launch and return to menu against the same build without it. Then 26.2 MHz pixel clock and pll-video0 at 393 MHz in `clk/clk_summary`, no tearing, rolling, colour shift or edge artefacts, 16.743 ms refresh for ten minutes, menu back at 60 Hz after a normal exit, exit chord, killed RetroArch and standby, no sound crackle, battery against today.
- **B6 RetroArch frame delay:** delay 0 against automatic with caps 10 and 12 on Gambatte, Nestopia and Gearsystem, two launches each, 40 presses each ([FRAME_LATENCY](FRAME_LATENCY.md)).

## 4. Later
- C's restart: [C_RESTART](C_RESTART.md) checks 1 to 5 on C (read-only), loops 6 and 7 on B only.
- Save import: copies of real muOS and Knulli cards into a disposable birdOS card.
- HDMI: [HDMI](HDMI.md) device checks, after the sound rule moves into bird-audio.c.
