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
[[ $1 != fetch-providers ]] || exec bash /recipe/port-libs.sh "$1"
make "${opts[@]}" "${deps[@]}"
make "${opts[@]}" "${deps[@]/%/-legal-info}"
# Autotools leaves SDK RPATHs on SDL extensions until Buildroot finalizes the target.
make target-finalize

export PATH=/work/root/host/bin:$PATH
inputs=/inputs/providers
prefix=aarch64-birdos-linux-gnu
export CC=$prefix-gcc CXX=$prefix-g++
sdk=$("$CC" -print-sysroot)
mkdir /work/providers
cd /work/providers
dest=$PWD/root/usr
board=$PWD/emulators/standalone
mkdir -p "$dest"/{bin,lib,config}
tar -xf /inputs/patches.tgz --strip-components=4 --wildcards \
    '*/projects/ROCKNIX/packages/emulators/standalone/'{ppsspp-sa,drastic-sa,openbor}'/*' \
    '*/projects/ROCKNIX/packages/apps/'{portmaster,control-gen,list-guid,oga_controls}'/*' \
    '*/projects/ROCKNIX/packages/compat/box64/*'
unpack() {
    mkdir -p "$2"
    tar -xf "$1" -C "$2" --strip-components=1
}
for name in ppsspp openbor oga box64; do unpack "$inputs/$name.tgz" "$name"; done
unpack "$inputs/drastic.tar.gz" drastic
unpack /inputs/hotkey.tgz hotkey
cmake_opts=(-G Ninja -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5)
(
    cd ppsspp
    while read -r _ lib _; do
        [[ $lib = psp-*.tgz ]] || continue
        name=$(basename "$lib" .tgz)
        path=ext/${name#psp-}
        case $path in
            ext/debugger) path=assets/debugger ;;
            ext/filesystem) path=ext/armips/ext/filesystem ;;
        esac
        test -d "$path"
        unpack "$inputs/$name.tgz" "$path"
    done </recipe/providers.sources
    for diff in "$board"/ppsspp-sa/patches/*.patch; do
        case $diff in
            */002-fullscreen-drm.patch) git apply --recount "$diff" ;;
            *) git apply "$diff" ;;
        esac
    done
    sed -i 's/set(GIT_VERSION "unknown")/set(GIT_VERSION "v1.20.2")/' git-version.cmake
    export CFLAGS="-O2 -mcpu=cortex-a53 -DEGL_NO_X11=1 -DMESA_EGL_NO_X11_HEADERS=1"
    export CXXFLAGS="$CFLAGS"
    # The autotools SDL_ttf CMake file resolves /usr on the builder. Select the cross pkg-config fallback.
    cmake -S . -B build "${cmake_opts[@]}" -DCMAKE_DISABLE_FIND_PACKAGE_SDL2_ttf=ON -DUSE_SYSTEM_FFMPEG=ON -DBUILD_SHARED_LIBS=OFF \
        -DUSING_QT_UI=OFF -DUNITTEST=OFF -DSIMULATOR=OFF -DHEADLESS=OFF -DUSE_DISCORD=OFF \
        -DUSING_FBDEV=ON -DUSING_EGL=OFF -DUSING_GLES2=ON -DARM_NO_VULKAN=ON -DVULKAN=OFF \
        -DUSE_VULKAN_DISPLAY_KHR=OFF -DUSING_X11_VULKAN=OFF -DUSE_WAYLAND_WSI=ON -DUSE_SYSTEM_LIBPNG=ON
    ninja -C build -j3 PPSSPPSDL
)
for app in control-gen list-guid; do
    "$CXX" -O2 -mcpu=cortex-a53 $(pkg-config --cflags sdl2) apps/$app/$app.cpp \
        -o "$dest/bin/$app" $(pkg-config --libs sdl2)
done
"$CC" -shared -fPIC -mcpu=cortex-a53 -O2 -o "$dest/lib/libdrastouch.so" \
    "$board/drastic-sa/sources/libdrastouch.c" -ldl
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
    printf '7144\nb8303cc\n' |bash version.sh
    make -j2 BUILD_LINUX_aarch64=1 RPATH_LIBS= SDKPATH="$sdk" PREFIX="$prefix" CC="$CC"
    cp OpenBOR "$dest/bin/"
)
cmake -S box64 -B box64/build "${cmake_opts[@]}" -DARM_DYNAREC=ON -DARM64=ON -DCMAKE_C_FLAGS=-mcpu=cortex-a53
ninja -C box64/build -j3 box64
bash /recipe/install-providers.sh
