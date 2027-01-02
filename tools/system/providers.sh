#!/bin/bash
# Optional standalone emulators and port adapters. Run after base clients.
set -euo pipefail
cd /work/root
deps=(libogg libvorbis libvpx sdl2_image sdl2_mixer sdl2_ttf sdl2_net)
opts=()
for p in "${deps[@]}"; do opts+=("BR2_PACKAGE_${p^^}=y"); done
make -s "${opts[@]}" show-info >extensions.json
make "${opts[@]}" "${deps[@]/%/-source}"
python3 - <<'PY' >extensions.sha256
import hashlib
import json
from pathlib import Path

base = json.load(open("packages.json"))
extended = json.load(open("extensions.json"))
for name in sorted(extended.keys() - base.keys()):
    for item in extended[name]["downloads"]:
        path = Path(extended[name]["dl_dir"]) / item["source"]
        print(hashlib.sha256((Path("/work/cache") / path).read_bytes()).hexdigest(), path)
PY
echo '394135f005e3a982f36287c1bbbfdddfb6bf653c82ae085ce611586d84d38e7c  extensions.sha256' | sha256sum -c -
[[ $1 != fetch-native-apps ]] || exit 0
[[ $1 != fetch-providers ]] || exec bash /recipe/port-libs.sh "$1"
make "${opts[@]}" "${deps[@]}"
# Per-package legal targets append to the base manifest without updating
# its checksums. Give these seven packages their own complete Buildroot
# report, including dependencies. Repeating this stage replaces that report.
make "${opts[@]}" "PACKAGES=${deps[*]}" LEGAL_INFO_DIR=/work/root/extension-legal-info legal-info
(cd extension-legal-info && sha256sum --quiet -c legal-info.sha256)
# Autotools leaves SDK RPATHs on SDL extensions until Buildroot finalizes the target.
make target-finalize

export PATH=/work/root/host/bin:$PATH
inputs=/inputs/providers
prefix=aarch64-birdos-linux-gnu
export CC=$prefix-gcc CXX=$prefix-g++
sdk=$("$CC" -print-sysroot)
mkdir "/work/$1"
cd "/work/$1"
dest=$PWD/root/usr
board=$PWD/emulators/standalone
mkdir -p "$dest"/{bin,lib,config}
packages=('*/projects/ROCKNIX/packages/emulators/standalone/'{ppsspp-sa,openbor}'/*'
          '*/projects/ROCKNIX/packages/apps/'{control-gen,list-guid,oga_controls}'/*')
if [[ $1 == providers ]]; then
    packages+=('*/projects/ROCKNIX/packages/emulators/standalone/drastic-sa/*'
               '*/projects/ROCKNIX/packages/apps/portmaster/*'
               '*/projects/ROCKNIX/packages/compat/box64/*')
fi
tar -xf /inputs/patches.tgz --strip-components=4 --wildcards "${packages[@]}"
unpack() {
    mkdir -p "$2"
    tar -xf "$1" -C "$2" --strip-components=1
}
for name in openbor oga; do unpack "$inputs/$name.tgz" "$name"; done
unpack "$inputs/ppsspp-2.0.2.tar.xz" ppsspp
unpack "$inputs/ppsspp-sdl3-3.4.18.tar.gz" sdl3
unpack "$inputs/ppsspp-sdl3-ttf-3.2.2.tar.gz" sdl3-ttf
if [[ $1 == providers ]]; then
    unpack "$inputs/box64.tgz" box64
fi
unpack /inputs/hotkey.tgz hotkey
cmake_opts=(-G Ninja -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5)
# The toolchain file takes a Release build's -O3 away (opt-check.py).
export CMAKE_EXPORT_COMPILE_COMMANDS=ON
o3=(-DCMAKE_C_FLAGS_RELEASE="-O3 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O3 -DNDEBUG")
# PPSSPP and its SDL3 stay at -O2 until a handheld has compared: the start order, the
# counts and the Vulkan work were measured that way.
psp_level=2 psp_opt=()
if [[ ${BIRD_PPSSPP_O3:-0} = 1 ]]; then psp_level=3 psp_opt=("${o3[@]}"); fi
# The Buildroot toolchain supplies A53 and fortify flags and ignores
# environment CFLAGS. Normalize only __FILE__ in the native build.
if [[ $1 == native-apps ]]; then
    sed -i '1iadd_compile_options(-ffile-prefix-map=/work/native-apps=/work/providers)' {sdl3,sdl3-ttf,ppsspp}/CMakeLists.txt
fi
# Only PPSSPP uses SDL3, so it is linked in. A kiosk client needs Wayland,
# OpenGL ES and PipeWire (PulseAudio as the second choice), and evdev reads every controller. Without libudev it
# lists /dev/input itself and inotify reports a new controller. libudev read about
# 2,300 files under /sys for the same answer at every start.
for patch in mappings pipewire; do patch -d sdl3 -p1 --fuzz=0 <"/recipe/sdl3-$patch.patch"; done
sed -i '1iadd_compile_options(-ffunction-sections)' {sdl3,ppsspp}/CMakeLists.txt
cmake -S sdl3 -B sdl3/build "${cmake_opts[@]}" ${psp_opt[@]+"${psp_opt[@]}"} -DCMAKE_INSTALL_PREFIX="$PWD/sdl" -DSDL_SHARED=OFF -DSDL_STATIC=ON \
    -DSDL_TEST_LIBRARY=OFF -DSDL_X11=OFF -DSDL_KMSDRM=OFF -DSDL_VULKAN=OFF -DSDL_OPENGL=OFF -DSDL_GPU=OFF \
    -DSDL_CAMERA=OFF -DSDL_SENSOR=OFF -DSDL_HIDAPI=OFF -DSDL_WAYLAND_LIBDECOR=OFF -DSDL_DBUS=OFF -DSDL_LIBUDEV=OFF \
    -DSDL_ALSA=OFF -DSDL_JACK=OFF -DSDL_SNDIO=OFF -DSDL_OSS=OFF -DSDL_PIPEWIRE=ON -DSDL_PULSEAUDIO=ON
# SDL leaves out what it doesn't find without failing.
for have in SDL_{VIDEO_DRIVER_WAYLAND,VIDEO_OPENGL_EGL,VIDEO_OPENGL_ES2,AUDIO_DRIVER_{PIPEWIRE,PULSEAUDIO},INPUT_LINUXEV} HAVE_INOTIFY; do
    grep -rqE "^#define $have 1" sdl3/build/include-config-release
done
python3 -B /recipe/opt-check.py sdl3/build "$psp_level"
ninja -C sdl3/build -j3 install
cmake -S sdl3-ttf -B sdl3-ttf/build "${cmake_opts[@]}" "${o3[@]}" -DCMAKE_INSTALL_PREFIX="$PWD/sdl" \
    -DSDL3_DIR="$PWD/sdl/lib/cmake/SDL3" -DBUILD_SHARED_LIBS=OFF -DSDLTTF_SAMPLES=OFF \
    -DSDLTTF_HARFBUZZ=OFF -DSDLTTF_PLUTOSVG=OFF -DSDLTTF_VENDORED=OFF
python3 -B /recipe/opt-check.py sdl3-ttf/build 3
ninja -C sdl3-ttf/build -j3 install
(
    cd ppsspp
    git apply /recipe/ppsspp.patch
    cp /recipe/bird-{save,close,psp,psp-job,psp-frames,psp-write,psp-resume,pick}.h .
    cp "$CHEEVOS/emulator/bird-cheevos.h" .
    cp "$CHEEVOS/store.h" bird-cheevos-store.h
    git apply /recipe/psp-boot.patch
    git apply /recipe/psp-menu.patch
    git apply /recipe/psp-speed.patch
    git apply /recipe/psp-levels.patch
    git apply /recipe/psp-ahead.patch
    git apply /recipe/psp-early.patch
    git apply /recipe/psp-frames.patch
    git apply /recipe/psp-animation.patch
    git apply /recipe/psp-interrupt.patch
    git apply /recipe/psp-video-copy.patch
    git apply "$CHEEVOS/emulator/ppsspp.patch"
    # StartEarly reads the desktop size before SDL has a display.
    if [[ -f /contract/panel.h ]]; then
        grep -qx '#define BIRD_DEVICE_FB_WIDTH 640U' /contract/panel.h
        sed -i 's/g_DesktopWidth = 720;/g_DesktopWidth = 640;/' SDL/SDLMain.cpp
        grep -qF 'g_DesktopWidth = 640;' SDL/SDLMain.cpp
    fi
    # What a start runs, and then what games use, lies in one stretch (docs/SD_CARD.md,
    # "Programs laid out by use"). The rest can stay on the card, and what nothing calls goes.
    echo 'int main(void) { return 0; }' | "$CXX" -xc++ - -Wl,--verbose -o /dev/null |
        awk -f /recipe/start-order.awk /recipe/psp-start.txt - >start.ld
    sed -i '1iadd_link_options(-Wl,-T,${CMAKE_CURRENT_LIST_DIR}/start.ld,--gc-sections,-z,pack-relative-relocs)' CMakeLists.txt
    # Its assets come from SYSTEM. They must match the program, and a copy on
    # the card would stay behind at an update. birdOS's one font has nothing
    # to add to PPSSPP's own, so it doesn't ask Fontconfig at every start.
    cmake -S . -B build "${cmake_opts[@]}" ${psp_opt[@]+"${psp_opt[@]}"} -DCMAKE_INSTALL_DATADIR=/usr/config \
        -DSDL3_DIR="$PWD/../sdl/lib/cmake/SDL3" -DSDL3_ttf_DIR="$PWD/../sdl/lib/cmake/SDL3_ttf" \
        -DCMAKE_DISABLE_FIND_PACKAGE_{Fontconfig,X11}=ON -DUSE_SYSTEM_FFMPEG=ON -DBUILD_SHARED_LIBS=OFF \
        -DUNITTEST=OFF -DSIMULATOR=OFF -DHEADLESS=OFF -DUSE_DISCORD=OFF -DUSE_CCACHE=OFF \
        -DUSING_FBDEV=ON -DUSING_EGL=OFF -DUSING_GLES2=ON -DARM_NO_VULKAN=ON -DVULKAN=OFF \
        -DUSE_VULKAN_DISPLAY_KHR=OFF -DUSING_X11_VULKAN=OFF -DUSE_WAYLAND_WSI=ON -DPPSSPP_NO_X11=ON \
        -DUSE_SYSTEM_LIBPNG=ON
    grep -qF 'ASSETS_DIR=\"/usr/config/ppsspp/assets/\"' build/build.ninja
    if [[ $1 == native-apps ]]; then
        grep -qF -- '-ffile-prefix-map=/work/native-apps=/work/providers' build/build.ninja
    fi
    python3 -B /recipe/opt-check.py build "$psp_level"
    ninja -C build -j3 PPSSPPSDL
    # It would link libX11 and libXext although nothing in it calls them.
    ! "${CXX%g++}readelf" -dW build/PPSSPPSDL | grep -E 'libX|libudev' || exit 1
    # The script is for a program that can lie at any address, and .start is its proof.
    "${CXX%g++}readelf" -hSW build/PPSSPPSDL | awk '/Type: +DYN/ || / \.start / { found++ } END { exit found != 2 }'
    cd build
    sed -n '/SaveState.cpp.o:/,+4p' build.ninja |
        grep -E '^  (FLAGS|DEFINES|INCLUDES) =' | cut -d= -f2- >check-flags
    "$CXX" @check-flags -UNDEBUG /recipe/check-psp.cpp -o check-psp \
        -Wl,--wrap=link,--wrap=close,--wrap=rename lib/lib{Common,snappy,libzstd_static}.a
    mkdir check-tmp
    cd check-tmp
    lib=/work/root/target/usr/lib
    "$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib" ../check-psp
    grep -qF 'return AVERROR_EOF;' ../../Core/HW/MediaEngine.cpp
    "$CC" -O2 -Wall -Wno-deprecated-declarations -DEMPTY=AVERROR_EOF /recipe/check-movie.c \
        -o ../check-movie -lavformat -lavcodec -lavutil
    timeout 60 "$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib:$lib/pulseaudio" ../check-movie
)
for app in control-gen list-guid; do
    "$CXX" -O2 -mcpu=cortex-a53 $(pkg-config --cflags sdl2) apps/$app/$app.cpp \
        -o "$dest/bin/$app" $(pkg-config --libs sdl2)
done
(
    cd hotkey
    make -j2 INCLUDES="-O2 -mcpu=cortex-a53"
    cp gptokeyb "$dest/bin/"
    cp inputfilter.so "$dest/lib/"
)
(
    cd oga
    git apply ../apps/oga_controls/patches/000-fix-libevdev.patch
    "$CC" -O2 -mcpu=cortex-a53 $(pkg-config --cflags sdl2 libevdev) main.c -o "$dest/bin/oga_controls" $(pkg-config --libs sdl2 libevdev)
)
(
    cd openbor
    patch -p1 <"$board"/openbor/patches/openbor-02-addplatform.patch
    sed -i 's/-Werror//g' engine/Makefile
    echo "a848d2a5b5fd0970bc3d35ce62b81daa6b5f2055483a4141997423d9c442c525  engine/Makefile" | sha256sum -c -
    cd engine
    git apply /recipe/openbor.patch
    cp /recipe/bird-openbor.{c,h} /recipe/bird-{save,close,aside}.h .
    printf '7144\nb8303cc\n' |bash version.sh
    make -j2 MAIN="openbor.o openborscript.o bird-openbor.o" BUILD_LINUX_aarch64=1 RPATH_LIBS= SDKPATH="$sdk" PREFIX="$prefix" CC="$CC"
    cp OpenBOR "$dest/bin/"
    make -f Makefile -f - BUILD_LINUX_aarch64=1 RPATH_LIBS= SDKPATH="$sdk" PREFIX="$prefix" CC="$CC" check-bird <<'CHECK'
.PHONY: check-bird
check-bird: $(OBJS)
	$(CC) $(CFLAGS) -I. -o $@ $(OBJS) /recipe/check-openbor.c -Wl,--wrap=main,--wrap=write,--wrap=fsync,--wrap=close,--wrap=rename $(LIBS)
CHECK
    mkdir check-tmp
    cd check-tmp
    lib=/work/root/target/usr/lib
    "$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib" ../check-bird
)
if [[ $1 == providers ]]; then
    (
        cd "$board/drastic-sa/sources"
        patch --fuzz=0 -p1 </recipe/drastic-touch.patch
    )
    "$CC" -shared -fPIC -mcpu=cortex-a53 -O2 -I/recipe -I/notice -o "$dest/lib/libdrastouch.so" \
        "$board/drastic-sa/sources/libdrastouch.c" /recipe/drastic-save.c /recipe/drastic-slot.c \
        /recipe/drastic-start.c -ldl
    "$CC" -O2 -fno-builtin -Wall -Wextra -Werror -DBIRD_SAVE_RUN='"run"' -Wl,--wrap=write,--wrap=fsync,--wrap=close,--wrap=rename \
        -I/notice /recipe/drastic-save.c /recipe/check-drastic-save.c -ldl -lz -o check-drastic-save
    (
        mkdir save-check
        cd save-check
        lib=/work/root/target/usr/lib
        "$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib" ../check-drastic-save
    )
    cmake -S box64 -B box64/build "${cmake_opts[@]}" "${o3[@]}" -DARM_DYNAREC=ON -DARM64=ON -DCMAKE_C_FLAGS=-mcpu=cortex-a53
    python3 -B /recipe/opt-check.py box64/build 3
    ninja -C box64/build -j3 box64
fi
# PortMaster's GPL helpers from source (the 32-bit ones are apps-armhf's).
if [[ $1 == providers ]]; then
    bash /recipe/portmaster-tools.sh aarch64 "$PWD/portmaster"
fi
bash /recipe/install-providers.sh "$1"
