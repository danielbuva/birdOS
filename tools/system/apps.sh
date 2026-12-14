#!/bin/bash
# Build against a private copy of the completed target SDK. Never add
# application headers or libraries to Buildroot's own package sysroot.
set -eo pipefail
host=/work/root/host
export PATH=$host/bin:$host/sbin:$PATH SOURCE_DATE_EPOCH=1794939800
prefix=aarch64-birdos-linux-gnu-
bits=64
neon=--disable-neon
if [[ ${1:-} = armhf ]]; then
    prefix=arm-birdos-linux-gnueabihf-
    bits=32
    neon=--enable-neon
fi
cc=${prefix}gcc
cxx=${prefix}g++
base=$("$cc" -print-sysroot)
work=/work/apps
sdk=$work/sdk
dest=$work/root
mkdir "$work"
cd "$work"
mkdir -p "$dest/usr/bin" "$dest/usr/lib" licenses
cp -a "$base" "$sdk"
sed "s|$base|$sdk|g" "$host/etc/meson/cross-compilation.conf" >cross
grep -F "$sdk" cross
unpack() {
    mkdir -p "$2"
    tar --strip-components=1 -xf "/inputs/$1.tgz" -C "$2"
}
meson_build() (
    src=$1
    shift
    meson setup "$src/build" "$src" --cross-file="$work/cross" --buildtype=release \
        --wrap-mode=nodownload --prefix=/usr --libdir=lib -Db_ndebug=true "$@"
    ninja -C "$src/build" -j4
    DESTDIR="$sdk" ninja -C "$src/build" install
)
media() {
    # WirePlumber uses Lua 5.4. Keep the 5.1 JIT ABI private to MPV.
    unpack luajit luajit
    make -C luajit -j4 PREFIX=/usr STATIC_CC="$cc" DYNAMIC_CC="$cc -fPIC" \
        HOST_CC=/usr/bin/gcc TARGET_LD="$cc" TARGET_AR="${prefix}ar rcus" TARGET_STRIP=true \
        TARGET_CFLAGS="-mcpu=cortex-a53 -O2"
    make -C luajit PREFIX=/usr DESTDIR="$sdk" LDCONFIG=true install
    cp luajit/COPYRIGHT licenses/LuaJIT
    unpack placebo placebo
    unpack glad placebo/3rdparty/glad
    unpack vulkan-headers placebo/3rdparty/Vulkan-Headers
    meson_build placebo -Dvulkan=disabled -Dopengl=enabled -Ddemos=false -Dtests=false
    cp placebo/LICENSE licenses/libplacebo
    cp placebo/3rdparty/glad/LICENSE licenses/glad
    cp placebo/3rdparty/Vulkan-Headers/LICENSE.txt licenses/Vulkan-Headers
    unpack mpv mpv
    # The SDK's top-level lua.h belongs to WirePlumber's Lua 5.4. Meson
    # puts that directory before LuaJIT's even with -Dlua=luajit.
    sed -i -E 's@^#include <(lua|lualib|lauxlib)\.h>@#include <luajit-2.1/\1.h>@' mpv/player/lua.c
    meson_build mpv -Dbuild-date=false -Dsdl2=enabled -Dlua=luajit -Dpipewire=enabled \
        -Dalsa=enabled -Dpulse=enabled -Ddrm=enabled -Dwayland=enabled -Dx11=disabled \
        -Degl=enabled -Degl-wayland=enabled -Degl-drm=enabled -Dvulkan=disabled
    ninja -C mpv/build -t deps >mpv.headers
    grep -Fq '/luajit-2.1/lua.h' mpv.headers
    ! grep -q '/usr/include/lua.h' mpv.headers || exit 1
    cp mpv/LICENSE.* licenses/
    cp -a "$sdk"/usr/lib/{libluajit-5.1,libplacebo}.so.* "$dest/usr/lib/"
    cp "$sdk/usr/bin/mpv" "$dest/usr/bin/"
}
kiosk() (
    export PKG_CONFIG_SYSROOT_DIR=$sdk PKG_CONFIG_LIBDIR=$sdk/usr/lib/pkgconfig:$sdk/usr/share/pkgconfig
    xdg=$sdk/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml
    wayland-scanner server-header "$xdg" xdg-shell-protocol.h
    wayland-scanner client-header "$xdg" xdg-shell-client-protocol.h
    libs=(wlroots-0.19 wayland-server xkbcommon)
    flags=$(pkg-config --cflags --libs "${libs[@]}")
    # Keep the launcher's freestanding objects separate from the kiosk.
    "$cc" --sysroot="$sdk" -mcpu=cortex-a53 -O2 -std=c11 -ffunction-sections -fdata-sections \
        -Wall -Wextra -Werror -I. /bird/bird-kiosk.c $flags \
        -Wl,-z,now,-z,relro,--gc-sections,--as-needed -o "$dest/usr/bin/bird-kiosk"
)
frontend() (
    # GCC 14.4 needs more than the Docker default stack in cunrolli.
    ulimit -s 65536
    export CC=$cc CXX=$cxx CFLAGS="--sysroot=$sdk -mcpu=cortex-a53 -O2 -DUDEV_TOUCH_SUPPORT" LDFLAGS="--sysroot=$sdk"
    if [[ $bits = 32 ]]; then LDFLAGS+=" -Wl,-z,noexecstack"; fi
    export CXXFLAGS="$CFLAGS" PKG_CONFIG=$host/bin/pkg-config PKG_CONF_PATH=$host/bin/pkg-config
    export PKG_CONFIG_SYSROOT_DIR=$sdk PKG_CONFIG_LIBDIR=$sdk/usr/lib/pkgconfig:$sdk/usr/share/pkgconfig
    unpack source retroarch
    tar --strip-components=7 -xf /inputs/patches.tgz --wildcards \
        '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/patches/*.patch' \
        '*/projects/ROCKNIX/packages/emulators/libretro/retroarch/retroarch-joypads/gamepads/H700 Gamepad.cfg'
    install -Dm644 'retroarch-joypads/gamepads/H700 Gamepad.cfg' "$dest/usr/share/libretro/autoconfig/H700 Gamepad.cfg"
    tar --strip-components=1 -xf /inputs/assets.tgz -C "$dest/usr/share" --wildcards '*/rgui/*'
    mkdir "$dest/usr/share/retroarch-assets"
    mv "$dest/usr/share/rgui" "$dest/usr/share/retroarch-assets/"
    cd retroarch
    sed -i 's/g_drm_connector->modes\[i\].vrefresh);/drm_calc_refresh_rate(\&g_drm_connector->modes[i]));/' ../patches/0004-*.patch
    for patch in ../patches/*.patch; do git apply "$patch"; done
    git apply /recipe/h700-pad.patch
    grep -q '"/var/run/drmMode"' gfx/common/drm_common.c
    ./configure --prefix=/usr --host="${prefix%-}" --disable-qt --disable-x11 \
        --enable-alsa --enable-udev --enable-zlib --disable-builtinzlib --enable-freetype --enable-sdl2 \
        --enable-kms --enable-ffmpeg --enable-wayland --disable-discord --disable-vg \
        --disable-sdl "$neon" --enable-opengles --enable-opengles3 --enable-opengles3_1 \
        --disable-opengl --disable-opengl1 --disable-vulkan
    grep -qx "HAVE_BUILTINZLIB = 0" config.mk
    for flag in KMS UDEV ALSA PULSE PIPEWIRE SDL2 DYNAMIC OVERLAY OPENGLES3_1 FFMPEG SSA WAYLAND XKBCOMMON; do
        grep -qx "HAVE_$flag = 1" config.mk || { echo "Missing $flag"; exit 1; }
    done
    make -j4 HAVE_UPDATE_ASSETS=0 HAVE_LIBRETRODB=1 HAVE_BLUETOOTH=0 HAVE_NETWORKING=1 \
        HAVE_ZARCH=1 HAVE_QT=0 HAVE_LANGEXTRA=1
    if [[ $bits = 32 ]]; then
        grep -qx "HAVE_NEON = 1" config.mk
        cp retroarch "$dest/usr/bin/retroarch32"
    else
        cp retroarch "$dest/usr/bin/"
    fi
    cp COPYING "$work/licenses/RetroArch"
    for spec in gfx/video_filters:video:filt libretro-common/audio/dsp_filters:audio:dsp; do
        IFS=: read -r folder category ext <<<"$spec"
        make -C "$folder" -j4 compiler="$CC" extra_flags="$CFLAGS"
        install -Dm644 -t "$dest/usr/share/retroarch/filters/${bits}bit/$category" "$folder"/*.so "$folder"/*."$ext"
    done
)
if [[ $bits = 64 ]]; then
    media
    kiosk
fi
frontend
find "$dest/usr/bin" "$dest/usr/lib" "$dest/usr/share/retroarch/filters" -type f \
    \( -name '*.so*' -o -path "$dest/usr/bin/*" \) -exec "${prefix}strip" {} +
(cd "$dest" && find . -type f -print0 | sort -z | xargs -0 sha256sum) >manifest.sha256
