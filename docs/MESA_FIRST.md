# The first time a picture needs a new shader

2026-12-26. **On main, off, in no build.** `mesa_few=1` in [compose.sh](../tools/system/compose.sh) turns it on, for the
64-bit driver, together with the [repairs](MESA_REPAIRS.md) and the [counts](MESA_COUNTED.md). The base then needs a fresh volume.

A game waits when it draws with a shader that isn't in the driver's cache (`/storage/.cache/mesa_shader_cache`, kept
across starts). Two parts of that wait, and of a start in a window, are work nobody asked for.

| What | Before | After | How known |
| --- | --- | --- | --- |
| The first new shader of a program: all built-in functions of the shading language | 29 ms | about 1 ms | before: measured on a handheld earlier. After: estimated from the count, 12.5 million instructions fewer |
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
  than today, some 15 million each. Counted in emulation, same machine code for the chip.

## Checked

- The same 56 configs with every value.
- All 420 functions with 221,953 calls in two versions of the language, old driver against new in emulation: the same 575
  programs link, with the same machine code, and every error text is the same, the lists of candidates too.
- Both patches apply cleanly to the recipe's Mesa, alone and on top of the other switches.

## Before it goes on

1. B: the first new shader of a game with today's driver and with this one.
2. One start each of an app in the compositor, a Nintendo 64, a PSP and a Dreamcast game with an empty cache: same pictures.

The tools are in [tools/cloud/frame-path](../tools/cloud/frame-path): `mesa-shader-cost.c` compiles the shaders that a game
handed to the driver and prints what each costs, `mesa-all-builtins.c` calls every built-in function with some 90 kinds of
arguments and prints what the driver makes of it.

## Compiled with the build

**On main, off, in no build.** `mesa_ready=1` in [compose.sh](../tools/system/compose.sh) puts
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
- The programs: [n64-programs](../tools/system/n64-programs), 140 for GLideN64 and 47 for glN64, the lists that the
  emulator itself kept after a few minutes of six and five games. A list holds color settings as numbers, nothing of a game.
  A program that isn't there is compiled when it is needed, as today.
- The counts of [mesa_counted](MESA_COUNTED.md) still fit with this patch in the source: only the functions it changes, four of
  the cache's own, are built without them. Without a named file a start opens the same files as before, one variable is
  looked up, and the whole start of the emulator with a kept cache is 347.3 million instructions with the patch and 347.3 to 347.4
  without.
- The maker: [n64-ready.sh](../tools/cloud/n64-ready.sh) lets the real emulator compile the lists with the build's own
  driver on a pretended G31, with an empty cartridge. 9 seconds in emulation, 801 KB and 31 KB, byte for byte the same twice.

Checked in emulation: a game's 44 programs from the file are the ones compiled from source, but for the running number in
the name that Mesa gives a shader. Truncated, empty, random or missing files change no program and end no game.

Before it goes on: the first picture and the first minute of real games on B, with and without the file. The build then has
to run the maker after its driver and its emulator, and the emulator has to name the file for itself alone.
