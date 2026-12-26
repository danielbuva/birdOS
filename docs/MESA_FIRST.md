# The first time a picture needs a new shader

2026-12-26. **On main, off, in no build.** `mesa_few=1` in [compose.sh](../tools/system/compose.sh) turns it on, for the
64-bit and the 32-bit driver. The base then needs a fresh volume.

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
