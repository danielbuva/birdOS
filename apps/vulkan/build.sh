#!/bin/bash
# app.py runs this inside the toolbox (tools/apps/release.sh), in a folder that holds the patched
# sources of upstream.tsv. $1 is the app folder. About six minutes on eight cores.
set -euo pipefail
[ -n "${BIRD_TOOLBOX:-}" ] || { echo "build it with tools/apps/release.sh KEY OUT vulkan" >&2; exit 1; }
out=$(realpath "$1")
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
root=$(realpath "$recipe/../..")
src=$PWD
b=$(mktemp -d)
trap 'rm -rf "$b"' EXIT
cross=aarch64-linux-gnu
mkdir -p "$out/bin" "$out/lib" "$out/LICENSES"

# Only this app needs these, so they are not in the toolbox. Mesa compiles a few shaders of its
# own on the build computer, which takes LLVM.
packages=(xz-utils python3-mako python3-yaml python3-packaging python3-ply ninja-build bison flex glslang-tools
    libwayland-bin llvm-18-dev libclang-18-dev clang-18 libclang-cpp18-dev libclc-18-dev libllvmspirvlib-18-dev
    libclang-rt-18-dev spirv-tools zlib1g-dev libdrm-dev libexpat1-dev libelf-dev "gcc-14-$cross" "g++-14-$cross")
for p in zlib1g libzstd libdrm libwayland libudev libgbm libgles libegl libxkbcommon libasound2; do packages+=("$p-dev:arm64"); done
if ! dpkg -s "${packages[@]}" >/dev/null 2>&1; then
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${packages[@]}" >/dev/null
fi
# Mesa takes these when they are there, and birdOS has neither at a fixed place. Zstd is linked in.
rm -f /usr/lib/$cross/pkgconfig/libudev.pc /usr/lib/$cross/libzstd.so
meson() { python3 "$src/meson/meson.py" "$@"; }
native=$(gcc -print-multiarch)

# Mesa's tools for this computer, then the driver.
mesa=(-Dbuildtype=release -Dgallium-drivers= -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dopengl=false
    -Dgles1=disabled -Dgles2=disabled -Dvideo-codecs= -Dbuild-tests=false)
PKG_CONFIG_LIBDIR=/usr/lib/$native/pkgconfig:/usr/share/pkgconfig meson setup "$b/tools" "$src/mesa" "${mesa[@]}" \
    -Dplatforms= -Dvulkan-drivers= -Dtools=panfrost -Dmesa-clc=enabled -Dinstall-mesa-clc=true \
    -Dprecomp-compiler=enabled -Dinstall-precomp-compiler=true -Dllvm=enabled -Dshared-llvm=enabled --prefix "$b/host" >/dev/null
ninja -C "$b/tools" install >/dev/null
export PATH=$b/host/bin:$PATH
PKG_CONFIG_LIBDIR=/usr/lib/$native/pkgconfig meson setup "$b/protocols" "$src/wayland-protocols" -Dtests=false --prefix "$b/wp" >/dev/null
ninja -C "$b/protocols" install >/dev/null
libs=$b/wp/share/pkgconfig:/usr/lib/$cross/pkgconfig:/usr/share/pkgconfig
# driver-counts.tar.xz says which paths the driver takes while it draws and compiles shaders, so that GCC
# makes those fast (README.md). It fits this compiler and these sources. Changed functions are built without it.
# GCC files the counts of private functions under the path of their file, so the build folder has to lie in the sources.
args="'-mcpu=cortex-a53', '-mno-outline-atomics', '-fprofile-partial-training', '-Wmissing-profile', \
'-Wno-error=coverage-mismatch', '-ffunction-sections', '-fno-ipa-cp-clone', '-fno-unroll-loops', '-fno-tracer'"
cat >"$b/cross.ini" <<T
[binaries]
c = '$cross-gcc-14'
cpp = '$cross-g++-14'
ar = '$cross-gcc-ar-14'
strip = '$cross-strip'
pkg-config = 'pkg-config'
[built-in options]
c_args = [$args]
cpp_args = [$args]
[properties]
pkg_config_libdir = '$libs'
needs_exe_wrapper = true
[host_machine]
system = 'linux'
cpu_family = 'aarch64'
cpu = 'cortex-a53'
endian = 'little'
T
driver=$src/mesa/in-use
rm -rf "$driver"
meson setup "$driver" "$src/mesa" --cross-file "$b/cross.ini" "${mesa[@]}" -Doptimization=2 -Db_ndebug=true -Db_pgo=use \
    -Dplatforms=wayland -Dvulkan-drivers=panfrost -Dvulkan-layers= -Dmesa-clc=system -Dprecomp-compiler=system \
    -Dllvm=disabled -Dxmlconfig=disabled -Dexpat=disabled -Dpanfrost-rust=false -Ddisplay-info=disabled \
    -Dzstd=enabled -Dshader-cache-max-size=32M >/dev/null
tar -xJf "$recipe/driver-counts.tar.xz" -C "$driver"
ninja -C "$driver" >"$b/driver.log" || { tail -40 "$b/driver.log" >&2; exit 1; }
lost=$({ grep -o "profile for function '[^']*' not found" "$b/driver.log" || true; } | sort -u | wc -l)
refused=$({ grep -o "control flow of function '[^']*'" "$b/driver.log" || true; } | sort -u | wc -l)
echo "driver counts: $refused functions refused, $lost not found"
[ "$refused" -le 20 ] && [ "$lost" -le 40 ] || { echo "The counts don't fit these sources: take them anew with driver-counts.sh" >&2; exit 1; }
$cross-strip --strip-unneeded -o "$out/lib/libvulkan_panfrost.so" "$driver/src/panfrost/vulkan/libvulkan_panfrost.so"
printf '{"file_format_version":"1.0.1","ICD":{"api_version":"1.3.0","library_path":"./libvulkan_panfrost.so"}}\n' >"$out/lib/driver.json"

# The loader, which looks nowhere but where VK_DRIVER_FILES points.
cat >"$b/cross.cmake" <<T
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER $cross-gcc)
set(CMAKE_CXX_COMPILER $cross-g++)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
T
cmake -S "$src/vulkan-headers" -B "$b/headers" -DCMAKE_INSTALL_PREFIX="$b/vk" -DVULKAN_HEADERS_ENABLE_MODULE=OFF >/dev/null
cmake --install "$b/headers" >/dev/null
PKG_CONFIG_LIBDIR=$libs cmake -S "$src/vulkan-loader" -B "$b/loader" -G Ninja -DCMAKE_TOOLCHAIN_FILE="$b/cross.cmake" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$b/vk" -DCMAKE_C_FLAGS=-mcpu=cortex-a53 -DUPDATE_DEPS=OFF -DBUILD_TESTS=OFF \
    -DBUILD_WSI_XCB_SUPPORT=OFF -DBUILD_WSI_XLIB_SUPPORT=OFF -DBUILD_WSI_XLIB_XRANDR_SUPPORT=OFF \
    -DBUILD_WSI_DIRECTFB_SUPPORT=OFF -DBUILD_WSI_WAYLAND_SUPPORT=ON \
    -DSYSCONFDIR=/nowhere -DFALLBACK_CONFIG_DIRS=/nowhere -DFALLBACK_DATA_DIRS=/nowhere >/dev/null
ninja -C "$b/loader" >/dev/null
$cross-strip --strip-unneeded -o "$out/lib/libvulkan.so.1" "$b/loader/loader/libvulkan.so.1"

# birdOS's SDL with Vulkan switched on. Everything else as in tools/system.
for p in sdl2-gamepad sdl2-mappings sdl2-wayland; do patch -s -f --fuzz=0 -p1 -d "$src/sdl" -i "$root/tools/system/$p.patch"; done
mkdir "$b/sdl"
(cd "$b/sdl"
 PKG_CONFIG_LIBDIR=/usr/lib/$cross/pkgconfig:/usr/share/pkgconfig "$src/sdl/configure" --host=$cross --prefix=/usr \
    CFLAGS="-O2 -mcpu=cortex-a53" CXXFLAGS="-O2 -mcpu=cortex-a53" --disable-static --enable-shared --disable-rpath \
    --enable-video-wayland --enable-video-vulkan --enable-video-kmsdrm --enable-video-opengles --enable-video-opengles1 \
    --enable-video-opengles2 --disable-video-opengl --disable-video-x11 --without-x --disable-video-rpi --disable-video-dummy \
    --disable-video-offscreen --disable-video-directfb --disable-video-vivante --disable-libdecor \
    --enable-alsa --enable-pulseaudio --disable-pipewire --disable-jack --disable-sndio --disable-arts --disable-esd \
    --disable-libsamplerate --enable-libudev --disable-dbus --disable-ime --disable-ibus --disable-fcitx
 make -j"$(nproc)") >"$b/sdl.log" 2>&1 || { tail -20 "$b/sdl.log"; exit 1; }
$cross-strip --strip-unneeded -o "$out/lib/libSDL2-2.0.so.0" "$b/sdl/build/.libs/libSDL2-2.0.so.0"

# What recomps link for a window that picks a file (README.md).
mkdir "$out/recomp"
for name in libgtk-3.so.0 libgdk-3.so.0 libpangocairo-1.0.so.0 libpango-1.0.so.0 libharfbuzz.so.0 libatk-1.0.so.0 \
    libcairo-gobject.so.2 libcairo.so.2 libgdk_pixbuf-2.0.so.0 libgio-2.0.so.0 libgobject-2.0.so.0 libglib-2.0.so.0; do
    $cross-gcc -Os -s -shared -fPIC -nostdlib -Wall -Wextra -Werror -Wl,-z,max-page-size=4096 -Wl,-soname,$name \
        -o "$out/recomp/$name" "$recipe/recomp.c"
done

# Our page and the checks it runs.
mkdir "$b/shaders"
for s in "$recipe"/shaders/*; do
    name=$(basename "$s")
    glslangValidator -V --target-env vulkan1.2 --vn "${name/./_}" -o "$b/shaders/$name.h" "$s" >/dev/null
done
flags=(-mcpu=cortex-a53 -O2 -std=gnu11 -s -Wall -Wextra -Werror -I"$b/vk/include" -I"$b/shaders" "-Wl,--unresolved-symbols=ignore-in-shared-libs")
$cross-gcc "${flags[@]}" -o "$out/bin/check" "$recipe/check.c" "$out/lib/libvulkan.so.1"
$cross-gcc "${flags[@]}" -I"$src/sdl/include" -I"$b/sdl/include" -I"$root/apps/kit" -I"$root/launcher" -o "$out/bin/vulkan" \
    "$recipe/page.c" "$root/apps/kit/bird-kit.c" "$root/apps/kit/qrcodegen.c" "$out/lib/libSDL2-2.0.so.0" "$out/lib/libvulkan.so.1"

cp "$src/mesa/docs/license.rst" "$out/LICENSES/Mesa.txt"
cp "$src/vulkan-loader/LICENSE.txt" "$out/LICENSES/Vulkan-Loader-Apache-2.0.txt"
cp "$src/sdl/LICENSE.txt" "$out/LICENSES/SDL-Zlib.txt"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp /usr/share/doc/libzstd-dev/copyright "$out/LICENSES/Zstandard.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$out/LICENSES/qrcodegen-MIT.txt"
