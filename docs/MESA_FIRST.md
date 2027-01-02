# The first time a picture needs a new shader

2026-12-26. `mesa_few=1` in [compose.sh](../tools/system/compose.sh) turns it on, for the
64-bit driver, together with the [repairs](MESA_REPAIRS.md) and the [counts](MESA_COUNTED.md). The base then needs a fresh volume.

A game waits when it draws with a shader that isn't in the driver's cache (`/storage/.cache/mesa_shader_cache`, kept
across starts). Two parts of that wait, and of a start in a window, are work nobody asked for.

| What | Before | After | How known |
| --- | --- | --- | --- |
| The first new shader of a program: all built-in functions of the shading language | 23.5 ms | 2.0 ms | measured on B, compiling a program's first and smallest shader, means of six |
| A program that starts in a window: the list of screen formats | 11.5 million instructions to start the driver | 7.5 million | counted in emulation |

- [mesa-few-builtins.patch](../tools/system/mesa-few-builtins.patch): Mesa makes 420 functions with thousands of
  signatures and bodies, a shader calls a handful. Now each is made when it is first called.
  [mesa-builtins.patch](../tools/system/mesa-builtins.patch), which is in the build, already skips all of them while every
  shader comes from the cache.
- [mesa-few-configs.patch](../tools/system/mesa-few-configs.patch): the driver compared every config with every format of
  the compositor by reading 48 values of each pair. Now it reads the eight that decide first. RetroArch goes straight to the
  panel and has its own filter, so this is for apps, ports and whatever else runs in the compositor.
- [mesa-few-steps.patch](../tools/system/mesa-few-steps.patch): two loops of the shader compiler that ran for nothing, at
  the end of every hash and over 4,096 words of every buffer of constants. With counts that include making programs
  ([mesa-shaders](../tools/cloud/mesa-shaders)), eight programs like those of our emulators take 14% fewer instructions
  than today, some 15 million each. Counted in emulation, same machine code for the chip. On B, five of them take
  124.5 ms instead of 135.8.

## Checked

- The same 56 configs with every value.
- All 420 functions with 221,953 calls in two versions of the language, old driver against new in emulation: the same 575
  programs link, with the same machine code, and every error text is the same, the lists of candidates too.
- Both patches apply cleanly to the recipe's Mesa, alone and on top of the other switches.

## Before it goes on

One start each of an app in the compositor, a Nintendo 64, a PSP and a Dreamcast game with an empty cache: same pictures.

The tools are in [tools/cloud/frame-path](../tools/cloud/frame-path): `mesa-shader-cost.c` compiles the shaders that a game
handed to the driver and prints what each costs, `mesa-all-builtins.c` calls every built-in function with some 90 kinds of
arguments and prints what the driver makes of it.

## Do kept programs stop the stutter in play?

No (B, build 23, December 26, 24 runs of two to three minutes, the order none, all, all, none). *None* starts with an empty
cache, *all* with every program that the game needed in the run before. Pictures that took more than 50 ms:

| Game | None kept | All kept | First picture, none and all kept (second round) |
| --- | --- | --- | --- |
| PSP 1 | 5, 4 | 4, 3 | 1.06 s, 0.97 s |
| PSP 2 | 2, 0 | 0, 0 | 0.98 s, 0.90 s |
| PSP 3 | 20, 4 | 2, 2 | 0.75 s, 0.65 s |
| Dreamcast 1 | 38, 38 | 36, 38 | 0.91 s, 0.86 s |
| Dreamcast 2 | 3, 3 | 3, 3 | 0.91 s, 0.83 s |
| Dreamcast 3 | 12, 12 | 13, 12 | 0.96 s, 0.91 s |

Of all the pictures over 50 ms only two fell together with a program being made, one of them among the 20 of PSP 3's very first run. A
Nintendo 64 game says the same: 3 % between a full and an empty cache
([the translator is the cause](../tools/a53/gaming-trial/PARALLEL.md#pauses-while-a-game-is-translated)). What programs kept
beforehand do save is about 0.1 s before the first picture.

## Compiled with the build

`mesa_ready=1` in [compose.sh](../tools/system/compose.sh) puts
[mesa-ready.patch](../tools/system/mesa-ready.patch) into the 64-bit driver. The base then needs a fresh volume. Alone it
changes nothing: the driver reads such a file only when `MESA_READY_SHADERS` names one.

Why: a new driver can't use the programs that an older one kept. After an update, and on a new card, each Nintendo 64 game
compiles its programs again before the first picture, on one core. The driver of a build never changes, so the build
can compile them once for everybody.

| Work of the driver before the first picture | Today's driver | With the switches above | Ready programs |
| --- | --- | --- | --- |
| The 39 programs that most games share | 2,386 million instructions | 2,095 | 127 |
| A real game with 44 programs | not counted | 1,753 | 93 |

Counted in emulation. How many milliseconds that is on the handheld is open.

- The name stands for two files, NAME.foz and NAME_idx.foz, in Mesa's own format, opened for reading only and looked at
  before the cache on the card. The keys hold the driver's build number, so another driver finds nothing in them and
  compiles as before. With the entries come their sources' marks, and nothing is read by the compiler's front end.
- The programs: [n64-programs](../tools/system/n64-programs), 243 for GLideN64 and 478 for glN64, the lists that the
  emulator itself kept in over 90 games on two handhelds. A list holds color settings as numbers, nothing of a game.
  A program that isn't there is compiled when it is needed, as today.
- The maker: [n64-ready.sh](../tools/system/n64-ready.sh) lets the real emulator compile the lists with the build's own
  driver on a pretended G31, with an empty cartridge. 20 seconds in emulation, byte for byte the same twice. One pair of files
  for each of the two drawing plugins: 1.5 MB and 41 KB, 1.0 MB and 92 KB.

Checked in emulation: a game's 44 programs from the file are the ones compiled from source, but for the running number in
the name that Mesa gives a shader. Truncated, empty, random or missing files change no program and end no game.

The N64 cache is controlled by `n64_ready` in [cores.sh](../tools/system/cores.sh), **off**, one switch for all three parts:

- [parallel-ready.patch](../tools/system/parallel-ready.patch): the emulator names the files to the driver, those of the
  plugin that it takes, before the display opens. Nothing else in the system names them. No start pays for a missing file more than a failed open.
- cores.sh keeps a small host that runs the emulator without a frontend, in no SYSTEM.
- [image.sh](../tools/system/image.sh) makes the files when SYSTEM is made, because there the driver and the emulator are
  final: from a changed driver come changed files. The stand-in for the chip is three files of the Mesa that was just built
  ([mesa-stand-in.py](../tools/system/mesa-stand-in.py)). Then the maker starts the emulator again with an empty cache and stops the
  build when the driver doesn't find its programs. They are 2.6 MB before compression, in `/usr/lib/n64-ready`.

The maker, the stand-in and the check ran in the cloud with build 23's own driver: 0 of 2,076 entries were not found again.
The whole step in the real builder is owed.

**On B, December 27, 2026, six games, two starts each way, by turns.** The driver and a file made for it were laid over build 24.
The driver found almost none of the programs in the file: a game left as many programs in the card's own cache with it as
without. So these times say what such a file could bring at most, not what this one brings.

| Start of a game | First picture, against an empty cache | Pauses in the first 600 pictures, time beyond 25 ms a picture |
| --- | --- | --- |
| Everything kept from the start before | 35 to 85 ms sooner in four games, about 0.1 s in one | up to 0.13 s less of 4.1 s in one game, no clear change in the others |
| After an update: the game's list is there, its programs are not | 0.2 to 0.5 s later in four games | shorter by about as much |

A shared index selected before opening the display can accommodate a
renderer selected after cartridge identification. It improved some
starts with an empty cache. The installed read cost and the benefit
with a warm cache are unproven. The system ships no Nintendo 64 cache.
The frontend's [stock GL programs](GAME_LAUNCH.md#built-in-opengl-programs)
are a separate build step.
