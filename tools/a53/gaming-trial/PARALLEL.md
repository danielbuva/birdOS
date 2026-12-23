# ParaLLEl N64 as a trial core

**State: run on A on 2026-12-23 from memory, eight games, see below.** Not in the build,
not in `cores.lock`. The question is whether it can replace Mupen64Plus-Next, for every
game or only where that one falls below full speed (F-Zero X).

- **Source:** `libretro/parallel-n64` at `7c5fcd0`, archive 7,211,545 bytes, SHA-256
  `fbc32797e66f54007784a93fa7f2972227f086f862edaa1203efd29a80eb55a6`.
- **Patch:** `parallel-angrylion.patch`, `patch -p1 --fuzz=0`. After it these folders are
  deleted before the build, so nothing in them can be compiled: `mupen64plus-video-angrylion`,
  `mupen64plus-video-paraLLEl`, `mupen64plus-rsp-paraLLEl`.
- **Build,** in the SDK of the installed build, with `CFLAGS` and `CXXFLAGS` `-mcpu=cortex-a53 -O2`
  as in `cores.sh` (its Makefile adds `-Ofast`):

```sh
make platform=unix ARCH=aarch64 FORCE_GLES=1 HAVE_PARALLEL=0 HAVE_PARALLEL_RSP=0 \
  HAVE_THR_AL=0 "GIT_VERSION=\" 7c5fcd0\"" CC=… CXX=… AR=…
```

- **Options:** `parallel-n64-gfxplugin = "gln64"`, `parallel-n64-gfxplugin-accuracy = "veryhigh"`,
  `parallel-n64-screensize = "640x480"` (then `320x240`), `parallel-n64-rspplugin = "auto"`.
- **Core info:** `parallel_n64_libretro.info` is in the pinned `info.tgz`.

## On A: three games

Build 15, 1416 MHz, `n64cmp.py` with the same presses for both, 640x480. F-Zero X twice, the others once.

| | speed | sound breaks a minute | press to picture, median | memory |
| --- | --- | --- | --- | --- |
| F-Zero X, Mupen64Plus-Next | 53 / 53% | 1726 / 1733 | 70 / 72 ms | 187 / 176 MB |
| F-Zero X, ParaLLEl | 97 / 97% | 58 / 43 | 41 / 41 ms | 201 / 193 MB |
| Super Mario 64, Mupen64Plus-Next | 100% | 0 | 54 ms | 146 MB |
| Super Mario 64, ParaLLEl | 100% | 0 | 49 ms | 182 MB |
| Mario Kart 64, Mupen64Plus-Next | 94% | 271 | 71 ms | 171 MB |
| Mario Kart 64, ParaLLEl | 100% | 0 | 46 ms | 197 MB |

- F-Zero X in ParaLLEl loses half a second when the race loads and then stays at 58 to 60 pictures a
  second. Nobody steers, so both cores crash out at the same moment, and the presses fall in "Retire".
- The sound has the right pitch and speed in Mario Kart 64. The two recordings match best at the same pitch
  (0.82, against 0.28 at 20% higher; Super Mario 64 0.96). ParaLLEl starts at 32,040 samples a second and
  tells RetroArch the game's own rate once the game sets it. The meter read only the first one, which gave
  84% from sound samples and scenes 7 to 10 s apart between the cores. The 100% is from pictures and right.
  `run.c` follows the change now.
- Eight pairs of pictures: a light blue outline around the car on F-Zero X's settings screen is wrong
  in ParaLLEl. No other fault seen.
- The save file has one layout in both cores (296,960 bytes). Each leaves the other's new file as it
  was. Not tried yet: a save with progress in it, states, 320x240, more games.

## On A: five more games

2026-12-23, same build and conditions, gln64 at 640x480, one run each. Mostly titles, menus and openings, not play.

| | speed, today's core | ParaLLEl | sound breaks a minute | ParaLLEl's picture |
| --- | --- | --- | --- | --- |
| Star Fox 64 | 82.5% | 100% | 688, then 0 | Too dark |
| Super Smash Bros. | 87.4% | 100% | 916, then 0 | Fine |
| Perfect Dark | 91% | 100% | 484, then 0 | Broken, not usable |
| Diddy Kong Racing | 97.8% | 100% | 125, then 0 | Broken, not usable |
| Paper Mario | 66.6% | 100% | 1299, then 0 | Right. Today's core draws the boxes wrong |

- **So gln64 can't replace our core for every game.** It fits game by game, after a look at the pictures. Glide64 and
  Rice are in the same core (`glide640`, `rice640` in `n64cmp.sh`), see below.
- **Why Star Fox 64 is dark:** gln64 ignores the console's gamma switch (`VI_STATUS` bit 3). Today's pictures are about the
  square root of ParaLLEl's values. A square root at the end of each frame could fix it. Not built.
- `parallel-n64-gfxplugin-accuracy` does nothing for gln64. Only Glide64 reads it.
- ParaLLEl writes shader files and `gles2n64.conf` into the card's bios folder. `n64cmp.sh` lays a folder in memory over it.

## The four renderers

2026-12-23, one run each. Speed, then sound breaks a minute. Today is Mupen64Plus-Next. Openings and menus, except
the first four games.

| | today | gln64 | Glide64 | Rice |
| --- | --- | --- | --- | --- |
| F-Zero X | right, 53%, 1730 | outline, 97%, 50 | cars pink, 97%, 105 | thin lines, 97%, 48 |
| Super Mario 64 | right, 100%, 0 | **right, 100%, 0** | right, 100%, 0 | cap and hills dark, 100%, 0 |
| Mario Kart 64 | right, 94%, 271 | **right, 100%, 0** | right, 33%, 739 | logo dark, 99%, 33 |
| Star Fox 64, first mission | right, 93%, 238 | too dark, 97%, 169 | title only | too dark, ships lit wrong, 99%, 19 |
| Super Smash Bros. | about 49% in the opening | **right, 95 to 97%, 348** | not run | parts missing, stops |
| Diddy Kong Racing | **mostly right, 95 to 99%, 49** | blue screen | logo right | crashes |
| Perfect Dark | right, 91%, 484 | torn | 16 steps a second, black | nearly right, 100%, 0 |
| Paper Mario | boxes wrong, 67%, 1299 | **right, 100%, 0** | not run | letters smeared, 100%, 0 |

No renderer fits all. Rice shades lit objects wrongly. Star Fox 64's 100% further up is its opening, not play.

## What the switch needs

- **Battery saves stay found.** `run-content.sh` names both folders after the core, so a plain switch would
  look for saves in a new, empty folder and the player's progress would seem gone. N64 must keep
  `Saves/mupen64plus_next_p2`, for both cores, so that going back works too. Only once saves with real
  progress have passed in both directions.
- **States get their own folder,** `States/parallel_n64_p2_s1`. The two cores can misread each other's. A game
  with only an old position then starts from its battery save, and the old position stays on the card.

## What the patch does

Upstream's unix build always turned Angrylion on, whatever the command line said, and other
parts leaned on it. The patch lets `HAVE_THR_AL=0` count, takes Angrylion (and GLideN64, which
this build has not) out of the graphics option with gln64 as the default, and links the thread
helpers gln64 and Rice need. **One line matters for speed:** without Angrylion, `auto` chose
low-level graphics emulation for the fast renderers. The patch keeps high-level, as upstream
does when Angrylion is built in.

`mupen64plus-video-gliden64` stays in the tree: gln64 uses its `CombinerKeyJournal`.

## Licenses of what is compiled

From the headers of all sources and headers the compiler read.

| Part | License | Files without a notice |
| --- | --- | --- |
| `mupen64plus-core` | GPL-2.0-or-later, few MIT, BSD, zlib | 9 |
| `mupen64plus-rsp-hle` | GPL-2.0-or-later | 4 |
| `mupen64plus-rsp-cxd4` | CC0 | 3 |
| `gles2n64` (the renderer we want) | LGPL-3.0, by its `src/COPYING` | nearly all |
| `glide2gl` | GPL-2.0-or-later | 24 of 63 |
| `gles2rice` | GPL-2.0-or-later | 2 |
| `libretro-common` | MIT, few public domain | 1 |
| `libretro` | MIT, GPL | 14 of 20 |
| `CombinerKeyJournal` | none in the file; GLideN64 is GPL-2.0-or-later | all |
| **`Graphics`** | **none stated in any file** | **all** |
| Angrylion | not compiled | |

**What others concluded:** Debian packaged this core's predecessor
([copyright file](https://metadata.ftp-master.debian.org/changelogs/main/libr/libretro-mupen64plus/stable_copyright)):
GPL-2.0-or-later for everything not listed apart, `libretro` and `gles2n64` GPL-3.0-or-later, and
**Angrylion taken out**, as here. libretro's own page says
[GPLv2](https://docs.libretro.com/library/parallel_n64/). So the core as a whole would ship as
GPL-3.0-or-later, like RetroArch, with its source and our patch.

**Still thin:** `Graphics` (the shared RDP and RSP code) names no license, and Debian's file has no line for it either. No file
read by the compiler forbids selling or commercial use. LGPL-3.0
fits with it because the GPL parts say "or later", `rsp-hle` in every source but
`resample_hq.c`, which has no notice.

## Saves, from the source

- **Battery saves fit both ways:** same order and size in both cores (296,960 bytes: EEPROM
  2 KB, four controller paks, SRAM, FlashRAM). Not tried yet, including the byte order inside.
- **Positions don't.** Both write `M64+SAVE`, but ours is version `0x00010900` and ParaLLEl's
  `0x00010009`. ParaLLEl refuses ours cleanly. **Ours checks only the leading 1, so it would
  read a ParaLLEl position wrongly.** Each core has its own folder, so they meet only if files
  are moved. Changing the core would leave everyone's N64 positions behind.
