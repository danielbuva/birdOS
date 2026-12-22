# DSperate for Nintendo DS

A review of and plan for [DSperate](https://github.com/beebono/DSperate) v4.6.0
(`6e87946d`, 2026-12-13) as an open replacement for DraStic. **Proposal.**
Nothing here is in a build or on a unit, and DraStic stays in the alpha.
The [first partial numbers on B](#first-numbers-on-b) have it slower than DraStic.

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
   measured. The test cartridge is [save-test.nds.gz](../tools/dsperate/save-test.nds.gz),
   our own, built from save-test.c.
2. **Match the screen's rate.** A DS runs at 59.8261 Hz and the panel at
   60.0006. At the DS's own rate one picture is shown twice every 5.7 s
   (model). Start with `limiter = 60`: 0.29% fast, in step with today's panel,
   no screen switch, and what [DraStic already does](#the-screens-rate). The
   exact rate waits for a way to change it [without turning the panel
   off](DISPLAY_REFRESH_PROPOSAL.md#switching-with-the-panel-on-h700-retimepatch).
3. **Start each frame from the refresh.** Read the buttons and emulate so the
   picture is ready just before the refresh. A finished picture now waits 0 to
   16.7 ms, about 8 on average (model). The slack has to come from B's worst
   frame time. This works at 60 Hz too, so it doesn't wait for item 2.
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

## What nuubOS's melonDS shows (elsewhere)

[nuubOS](https://github.com/baf93/nuubOS/blob/7be237d/docs/dev/emulation.md) tuned
melonDS for the same chip: 27 patches and a trained compiler profile took a Mario Kart DS race
from 26 to about 50 pictures a second on an RG CubeXX. Its authors found full speed
out of reach there. That supports DSperate as the base. Read on 2026-12-22, not run.

Ideas to check in DSperate, none taken yet:

- **Training paid most per hour of work,** 28 to 31.5 with the profile alone. Ours has to be
  trained with our own compiler ([build notes](#build-notes)).
- **Fast memory for the DTCM,** where most games keep their stack. melonDS missed it by a
  bug and lost about 41,000 slow accesses a frame. Count DSperate's slow accesses in one race.
- **One worker for each 2D screen,** and the 3D picture in balanced bands.
- **The emulation thread at real-time priority** saved about 1 ms a frame there. Try it
  with [play-trace](../tools/a53/README.md#play-trace-isolated-lab-only) `--place`, no build needed.

## Open risks

- **Origin.** The author calls it clean-room, but the
  [method notes](https://github.com/beebono/DSperate/blob/main/docs/techniques/00-method-and-measurements.md)
  describe decompiling a DraStic build with symbols, and show no separation
  between that work and the new code. They say Exophase approved that build for
  distribution. We have not confirmed it. dani should know this before it ships.
- **Author.** Nearly all commits are one person's, written largely with AI
  tools, several releases a month. Pin a commit and rerun our checks per update.
- **Accuracy.** Its default CPU timing is `fast`, not `exact`.

## Plan to replace DraStic

This is the one plan for DS (Duet's was folded in on 2026-12-22). Nothing
below changes a default until B's numbers exist and dani has seen them.

### Order

| Step | What | Waits for |
| --- | --- | --- |
| 1 | [Test on B](#test-on-b), DSperate started by hand | A slot on B |
| 2 | dani picks DSperate or DraStic from the comparison | Step 1, and an answer on [origin](#open-risks) |
| 3 | Build recipe with our SDK and a trained profile, output in the `ds` part | Step 2 |
| 4 | Launch change, in the same commit as the part's new contents | Step 3, Dot's task 44 |
| 5 | Remove DraStic's shim, starter, checks and `providers.sources` row | Step 4 proven on B, then C |
| Done in source | Remove DeSmuME, gpSP, the 32-bit PCSX and 32-bit RetroArch | In the build after 12 |

There is never a build with both emulators or a switch between them. Going back
means reverting step 4: `.dsv` saves work in both.

### DeSmuME: removed, not moved to 64-bit

No menu entry started it, and it is not a fallback for DSperate: DraStic is,
until step 5. It went with gpSP, the 32-bit PCSX and `retroarch32`, which
nothing started either. All 1,553 PortMaster port archives' scripts and all
96 runtimes were searched on 2026-12-22 and none names `retroarch32`.
`usr/lib32` stays for Box86 and 32-bit ports.

The `|-DESMUME SAVE-|` checks in `drastic-save.c` stay: that is the footer of
the `.dsv` format DraStic and DSperate use. `.dsv` stays in `relocate.py`,
which refuses to lose a save someone made by hand. The `DeSmuME` row in
`bird-pair.h` and its stand-in in `compose.sh` also stay, so a `.dsv` a core
loaded by hand writes is still kept in step with its states.

### Configurator: one DS option whose contents change

The page should keep **one** Nintendo DS option. Two would ask people to pick an engine,
and the losing one would have to be withdrawn later.

- **Done on main (2026-12-22):** the part is named `ds`, not `drastic`, in
  [alpha-parts.py](../tools/system/alpha-parts.py), `options.json` and the generated catalogue.
  The part name is written into each card's `Bird/choices.txt`, so swapping the emulator is an
  ordinary update with no rename rule. The option's text still says "DraStic, by Exophase".
- **At step 4:** the `ds` part holds `usr/bin/dsperate` and `usr/share/dsperate` instead of
  `usr/config/drastic` and `usr/lib/libdrastouch.so`. Change the option's text, licence row
  and size. About 2.9 MB (xz, test build) against 8,069,120 bytes (LZ4 pack). LZ4 will be larger.
- It stays a part although it is under the 5 MB line, so cards keep one name and it can
  still be left out.
- `.config/drastic` on a card is the player's. Leave it.

"Release a small birdOS alpha" owns these files.

### Launch: DSperate drives the screen itself

DSperate flips its own pages, so it takes RetroArch's place on the panel, not a kiosk
game's. It skips the compositor's start, its 3 ms commit lead and its memory.

Today `g->app` in [bird-run.h](../tools/system/bird-run.h) means both "not RetroArch" and
"needs the kiosk". Split the second meaning out:

```c
/* DSperate flips its own pages, as RetroArch does. */
static bool kiosk(const struct game *g) { return g->app && g->app != DS; }
```

| Where in bird-run.h | Change |
| --- | --- |
| `requested`, program name | `"dsperate"` maps to `DS` |
| `provider`, first check | `kiosk(g) && !filled(KIOSK)`. The guide check stays on `g->app` |
| `provider`, DS check | Game readable and `/usr/bin/dsperate` executable |
| `play`, `early` | `kiosk(g) && g->app != PORT` |
| `session`, `display_path` and `kiosk_start` | Use `kiosk(g)`. Keep the governor write on `g->app`: RetroArch sets its own, DSperate doesn't |
| `session`, `OSD` | No change if DSperate listens on the kiosk's volume socket (`@bird-kiosk-osd`, free when no kiosk runs) and draws the bar. Without that, DS games lose the volume bar |
| `child`, environment | **Replace** `SDL_VIDEODRIVER=wayland` with `kmsdrm` and drop `WAYLAND_DISPLAY`. Appending doesn't work, since `getenv` returns the first match |
| `child`, exec | Below, with no starter script |

```c
execve("/usr/bin/dsperate", (char *const[]){ "dsperate",
    "--config", "/usr/share/dsperate/birdos.ini", "--saves", ROMS "nds",
    "--states", ROMS "savestates/nds", g->path, NULL }, (char **)env);
```

The fixed settings go in `birdos.ini`: `sink = kms` (automatic can pick fbdev on an H700),
`limiter = 60`, `save_file = dsv` (the default writes `.sav` for a new game, so going back to
DraStic would miss it), `cache = off` (zipped games otherwise unpack beside the ROM) and frame skip
off. Whether a second, writable file is needed for the player's own changes is open.

In [run-content.sh](../kernel/rocknix/stock-root/run-content.sh), one route:
`nds dsperate dsperate-sa`, with the matching case in `content-tuples.sh`. When the owner
declines a launch, that script calls `runemu.sh`, which doesn't know DSperate. Its case
must run the same command itself.

- **Saves.** [start_drastic.sh](../tools/system/start_drastic.sh) refuses to start when two save
  folders hold different saves for one game. A card whose `backup` is a real folder, not a link,
  keeps its saves outside `ROMS/nds`. Copy them over, never replacing, before the
  first DSperate launch on such a card.
- **Leaving.** The exit chord ends the scope with SIGTERM. DSperate handles that and writes the
  save before it closes.
- **Missing part.** Dot's task 44 adds the mount and the message, and may edit `bird-run.h`.
  Step 4 goes after it. Nothing here touches that file before then.
- **Tests.** `check-run.py` needs a DSperate stand-in that checks arguments, the environment, that
  no kiosk starts and that SIGTERM ends it. `check-drastic.py` goes in step 5.

### The screen's rate

**Don't pass the DS's rate to the kiosk for DraStic.** It would make DraStic worse.
The pinned DraStic, run on the test cartridge with a shim that records its SDL calls
(emulated, 20 s each, frame skip off unless stated):

| Simulated screen | DraStic's speed, DS frames/s | Pictures handed over/s |
| --- | ---: | ---: |
| Never waits | 60.00 | 60.00 |
| Never waits, reports 50 Hz | 60.00 | 60.00 |
| Waits at 75 Hz | 60.00 | 60.00 |
| Waits at 59.826 Hz, frame skip as shipped | 59.98 | 58.08 |
| Waits at 59.826 Hz | 59.83 | 59.83 |

- DraStic holds **60.00 by its own clock**, not the DS's 59.83, and ignores the rate the screen
  reports. It asks SDL for no vertical sync, and SDL 2.30.12 then doesn't wait under Wayland
  (source). So on birdOS it is the "never waits" row.
- Today that is nearly in step with the 60.0006 Hz panel. On a 59.83 Hz panel it would make one
  picture too many about every 5.7 s, and that one would be dropped (model).
- The line would do nothing today anyway: the shipped panel description has no such mode.
  With `panel_rates=1` it is a full switch, so the panel turns off and on at launch and
  return.
- DSperate doesn't use the kiosk, so it never needs the line. When a switch that keeps the panel
  on exists, DSperate or SDL picks the mode, and `limiter` goes back to `auto`.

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

### First numbers on B

Incomplete, 2026-12-22, build v0.1.0-alpha.1-i4e5879b at 1416 MHz. Mario Kart DS,
1,800 frames counted, one run each. B stopped answering over USB during the second
round and the rest was lost. It did not crash: it ran 27 more minutes on battery and
shut down cleanly, so the cable most likely came loose.

| Emulator | Average ms a frame | p99 | Worst |
| --- | ---: | ---: | ---: |
| DraStic | 8.06 | not reported | not reported |
| DSperate a53-noprofile | 10.53 | 13.66 | 17.02 |
| DSperate a53 | 12.44 | 16.19 | 19.91 |
| DSperate generic | 12.89 | 18.22 | 22.89 |

- All three builds miss the 12 ms p99 limit above. a53-noprofile stays inside the DS's
  16.7 ms at p99, generic doesn't.
- With scaling to the made-up screen, a53-noprofile averaged 15.15 ms and 396 of 1,800
  frames (22%) went over 16.7. That is SDL's software path, not the page flips
  DSperate would use on the panel, so only the screen test can say what scaling costs.
- DraStic ran its shipped settings: 3D at four times the pixels, frame skip allowed. The
  first makes its number worse, the second could make it better. ds-bench.sh now draws
  every frame and runs both 3D sizes, so these rows can't be compared with later ones.
- Upstream's profile looks like a loss on our CPU. One run each doesn't prove it.

Reject it if it loses frames where DraStic with frame skip off does not, if
press to picture is longer, or if any save differs.
