# DSperate for Nintendo DS

A review of [DSperate](https://github.com/beebono/DSperate) v4.6.0
(`6e87946d`, 2026-12-13) as an open replacement for DraStic. **Proposal.**
Nothing here is in a build or on a unit, and DraStic stays in the alpha.
No handheld has run it for us yet, so there is no speed verdict.

Labels: **source** was read, **emulated** ran under QEMU on a cloud machine
(times there are not device times), **model** is arithmetic.

## What it is

- GPL-3.0, source-built, no BIOS or firmware files needed (it has FreeBIOS and
  makes its own firmware). It can use real dumps.
- ARM to AArch64 recompiler, NEON 2D, software 3D on three workers. An optional
  GPU 3D path needs Vulkan, which birdOS doesn't build, or OpenGL ES 3.1. The
  ES path was tuned on the RG35XX SP's Mali-G31 with the vendor driver.
  Panfrost is untested (source).
- It reads and keeps DraStic's `.dsv` game saves. DraStic save states can't be
  loaded. The state names differ (`game_0.dss`, `KEY.0.dss`), so neither
  overwrites the other's (source).
- Built here with GCC 13.3 against Ubuntu's SDL2: 6.2 MB stripped, 2.9 MB as
  xz. All 44 upstream tests pass (emulated; `input` needs its default LTO
  build to link).

## Where it already fits

| Part | DSperate (source) | birdOS |
| --- | --- | --- |
| Screen | Its own KMS page flips, three buffers, no compositor | Our kernel has the CMA heap it allocates from. The launch owner would treat it like RetroArch, not a kiosk game |
| Threads | One role per core, CPU 0 for sound and drivers, real-time priority 5 | Device interrupts are on CPU 0. PipeWire's 83 and 88 stay above it |
| Saves | Temporary file, fsync, rename, folder fsync | Same contract as [ours](DATA_V1.md#standalone-ds) |
| Frame skip | Off by default | DraStic defaults to skipping |

## What birdOS should change

1. **Save off the game thread.** One second after a game stops writing, the
   save is written and synced between two frames, so the game stands still for
   as long as the card takes. [save-writer.patch](../tools/dsperate/save-writer.patch)
   hands a copy to a thread on CPU 0. Leaving, loading a state and restarting
   still wait for it, and a failed write is reported and tried again. Emulated,
   900 frames, six saves, 60 ms added to each fsync: 582 ms lost before, 17 ms
   after (one start-up frame), same save bytes. The stall on our cards is not
   measured.
2. **A panel mode at the DS's rate.** A DS runs at 59.8261 Hz and the panel at
   60.0006, so a finished picture waits 0 to 16.7 ms and one is shown twice
   every 5.7 s (model). [panel-timing.py](../tools/system/panel-timing.py)
   finds 26,720 kHz, 818 x 546, 59.826074 Hz, 0.4 ppm away. It carries the same
   risks as the [GBA mode](DISPLAY_REFRESH_PROPOSAL.md) and should follow it.
3. **Start each frame from the refresh.** With the rates matched, read the
   buttons and emulate so the picture is ready just before the refresh. That
   removes the wait in item 2, about 8 ms on average (model). The slack has to
   come from B's worst frame time.
4. **Leave behind the menu.** Exit writes the save, then closes. Give the last
   save to the [save queue](RETURN_PATH.md) and return at once.
5. **Build only our device.** Drop the Wayland, fbdev, Vulkan and other-board
   paths. Decide on achievements, network play and DSi. `DSPERATE_LITE` is too
   blunt: it also drops save states.

## Build notes

- Upstream's compiler profiles match exact compilers: GCC 10.5, 12.4, 13.3 and
  15.1. Our SDK is 14.4, so a birdOS build gets **none** until we train one
  with `tools/pgo_refresh.sh`. Configuring with `DSPERATE_PGO=use` stops on the
  mismatch.
- Upstream builds for generic AArch64 and measures on a Cortex-A55. The test
  below includes a Cortex-A53 build that reuses the counts.
- The built-in analog stick codes for about 70 games come from a source
  with no licence. Leave `cheat/analog_db` out.

## Open risks

- **Origin.** The author calls it clean-room, but the
  [method notes](https://github.com/beebono/DSperate/blob/main/docs/techniques/00-method-and-measurements.md)
  describe decompiling a DraStic build with symbols, and show no separation
  between that work and the new code. They say Exophase approved that build for
  distribution. We have not confirmed it. dani should know this before it ships.
- **Author.** Nearly all commits are one person's, written largely with AI
  tools, several releases a month. Pin a commit and rerun our checks per update.
- **Accuracy.** Its default CPU timing is `fast`, not `exact`.

## Test on B

Use disposable copies of games and saves. Never on C, whose CPU mask is fixed:
DSperate pins threads to cores.

Build the binaries with [build.sh](../tools/dsperate/build.sh) (Docker, Ubuntu
24.04, GCC 13.3). It pins the source commit and refuses another compiler.
Every build has new checksums, even on one host, so use SHA256SUMS to check
copies of one build, not to compare two builds.

1. **Cost.** [ds-bench.sh](../tools/dsperate/ds-bench.sh) `GAME.nds BINARY...`
   runs three builds and DraStic's own benchmark, alternating, with no screen or
   sound, in a temporary directory. The first try on B gave no numbers: the
   system's SDL has no screenless driver. build.sh now also makes a small SDL
   that has only that, used for these runs alone. Use Mario Kart DS, a 2D game
   and a heavy 3D game. Both emulators count the same stretch from power-on, give
   or take some start-up frames. Pass: DSperate's p99 "frame ms" under 12 of the
   DS's 16.7.
2. **Screen.** Launch each under the kiosk, then DSperate on KMS, sound on:
   late frames, press to picture (40 presses, two launches), PSS, CPU use,
   temperature and clock over 60 s, frame skip off in both.
3. **Leaving.** Launch to first picture, exit to menu, and a save made ten
   seconds before leaving read back in the other emulator.
4. **Heat and battery.** Thirty minutes each, then battery voltage unplugged.

Reject it if it loses frames where DraStic with frame skip off does not, if
press to picture is longer, or if any save differs.
