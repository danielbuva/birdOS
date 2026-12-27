#!/bin/bash
# Keep the core's own objects and change just the frontend.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$1"
src=core/yabause/src
mapfile -t objects < <(find "$src" -name '*.o' ! -name libretro.c.o -type f | sort)
flags=(-O2 -mcpu=cortex-a53 -std=gnu11 -DAARCH64 -DDYNAREC_DEVMIYAX=1 -DIMPROVED_SAVESTATES -DARCH_IS_LINUX=1
       -DHAVE_MUSASHI=1 -DHAVE_SYS_PARAM_H -DHAVE_STDINT_H=1 -DHAVE_C99_VARIADIC_MACROS=1 -DNO_CLI
       -D__LIBRETRO__ -D_OGLES3_ -DHAVE_OPENGLES -DHAVE_OPENGLES3 -DHAVE_GLSYM_PRIVATE -DHAVE_LIBGL
       -I"$src/libretro" -I"$src" -I"$src/libretro/libretro-common/include" -I"$src/musashi")
wrap=-Wl,--wrap=setM68kCounter,--wrap=setM68kDoneCounter,--wrap=ScspClock,--wrap=YabThreadStart
gcc "${flags[@]}" -c "$here/../../system/check-saturn.c" -o console.o
g++ -no-pie console.o "${objects[@]}" "$wrap" -lGLESv2 -lm -lpthread -o console
gcc "${flags[@]}" -ffunction-sections -fdata-sections -c "$here/view.c" -o view.o
g++ "${flags[@]/-std=gnu11/-std=gnu++14}" -c "$here/blocks.cpp" -o blocks.o
g++ -no-pie view.o blocks.o "${objects[@]}" "$wrap" -Wl,--wrap=YaGetQueueSize,-Map=view.map -lEGL -lGLESv2 -ldl -lm -lpthread -o view
# No clock wrappers in the counter build. The step check uses view.
g++ -no-pie view.o blocks.o "${objects[@]}" -Wl,--gc-sections,-Map=play.map -lEGL -lGLESv2 -ldl -lm -lpthread -o play
