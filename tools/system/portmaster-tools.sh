#!/bin/bash
# The GPL programs PortMaster starts beside a port, built from their source for one ABI.
# PortMaster's zip has them built already but without source, so ours take their place
# in it (generate-portmaster-provider-manifest.py, BUILT). sdl_resolution has no
# published source at all and is our own (sdl-resolution.c).
# usage: portmaster-tools.sh aarch64|armhf OUT   (from a folder of an SDK volume)
set -euo pipefail
case $1 in
    aarch64) cross=aarch64-birdos-linux-gnu suffix= ;;
    armhf) cross=arm-linux suffix=.armhf ;;
    *) echo "usage: portmaster-tools.sh aarch64|armhf OUT" >&2; exit 2 ;;
esac
arch=$1 out=$2
export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
mkdir "$out" "$out/src" "$out/src/gptokeyb" "$out/src/gptokeyb2"
tar xf /inputs/providers/gptokeyb.tgz --strip-components=1 -C "$out/src/gptokeyb"
tar xf /inputs/providers/gptokeyb2.tgz --strip-components=1 -C "$out/src/gptokeyb2"
# Both include libevdev's headers and use nothing of the library, only the kernel's
# own input types. So no SDK needs libevdev for them.
for dir in libevdev libevdev-1.0/libevdev; do
    mkdir -p "$out/src/include/$dir"
    echo '#include <linux/input.h>' >"$out/src/include/$dir/libevdev.h"
    echo '#include <linux/uinput.h>' >"$out/src/include/$dir/libevdev-uinput.h"
done
read -ra sdl_flags <<<"$(pkg-config --cflags sdl2)"
read -ra sdl_libs <<<"$(pkg-config --libs sdl2)"
flags=(-O2 -mcpu=cortex-a53 -I"$out/src/include" "${sdl_flags[@]}")
link=(-Wl,--as-needed -Wl,-z,noexecstack)

g=$out/src/gptokeyb/src
# Not output_x11.cpp: ports get a virtual keyboard from the kernel.
"$cross-g++" "${flags[@]}" -I"$g" "$g"/{analog,config,gptokeyb,input,keyboard,output_uinput,util,xbox360}.cpp \
    -o "$out/gptokeyb$suffix" "${link[@]}" "${sdl_libs[@]}" -lm

g2=$out/src/gptokeyb2
# Its CMake file stops on any warning, so the files are compiled directly. control.txt
# preloads the library by this name.
"$cross-gcc" -O2 -mcpu=cortex-a53 -shared -fPIC "$g2/interpose/interpose.c" \
    -Wl,-soname,"libinterpose.$arch.so" -o "$out/libinterpose.$arch.so" "${link[@]}" -ldl -lpthread
"$cross-gcc" "${flags[@]}" -I"$g2/interpose" "$g2"/src/{analog,config,event,ini,input,keyboard,keys,main,state,util,xbox360}.c \
    -o "$out/gptokeyb2$suffix" "${link[@]}" -L"$out" -l":libinterpose.$arch.so" "${sdl_libs[@]}" -lm

"$cross-gcc" "${flags[@]}" -Wall -Wextra -Werror /recipe/sdl-resolution.c \
    -o "$out/sdl_resolution.$arch" "${link[@]}" "${sdl_libs[@]}"

"$cross-strip" --strip-unneeded "$out"/{gptokeyb"$suffix",gptokeyb2"$suffix",libinterpose."$arch".so,sdl_resolution."$arch"}
rm -r "$out/src"
# What these were built from. The two ABIs are made by two stages, and install-providers.sh
# stops if one is left over from another recipe.
(cd /recipe && sha256sum portmaster-tools.sh sdl-resolution.c && grep ' gptokeyb2\?\.tgz ' providers.sources) >"$out/built-from"
