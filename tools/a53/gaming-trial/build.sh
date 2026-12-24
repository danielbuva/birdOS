#!/bin/bash
# On the Mac. build.sh retroarch SDK_VOLUME OUT   Trial builds for B, in the Docker volume birdlab-gaming-ra, which is kept between runs.
#   retroarch   OUT/retroarch-repeat (this checkout's RetroArch with bird-repeat.patch) and OUT/retroarch-main (without)
# RetroArch's prepared source (apps.sh up to its patches, bird-repeat.patch left out) must be in the volume as /r/a/retroarch.
# The other trial builds come from the recipes: Flycast with only flycast-range.patch and with both patches, and Mesa's panfrost_dri.so and sun4i-drm_dri.so with mesa-readpixels.patch.
set -eu; [ $# -ge 3 ]; what=$1 sdk=$2; mkdir -p "$3"; out=$(cd "$3" && pwd); here=$(cd "$(dirname "$0")" && pwd)
docker volume inspect "$sdk" >/dev/null
inner=$(sed '1,/^# INSIDE$/d' "$0")
docker run --rm --label birdlab=gaming --network none -v "$sdk:/work:ro" -v birdlab-gaming-ra:/r -v "$here/../../system:/recipe:ro" \
    -v "$out:/o" bird-source:2025.02.20 bash -c "$inner
$what"; exit
# INSIDE
set -eo pipefail; ulimit -s 65536; prefix=aarch64-birdos-linux-gnu-
export PATH=/work/root/host/bin:/work/root/host/sbin:$PATH SOURCE_DATE_EPOCH=1794939800 CC=${prefix}gcc CXX=${prefix}g++
retroarch() {
export CFLAGS="--sysroot=/work/apps/sdk -mcpu=cortex-a53 -O2 -DUDEV_TOUCH_SUPPORT" LDFLAGS="--sysroot=/work/apps/sdk"; export CXXFLAGS="$CFLAGS"
export PKG_CONFIG=/work/root/host/bin/pkg-config PKG_CONF_PATH=/work/root/host/bin/pkg-config PKG_CONFIG_SYSROOT_DIR=/work/apps/sdk PKG_CONFIG_LIBDIR=/work/apps/sdk/usr/lib/pkgconfig:/work/apps/sdk/usr/share/pkgconfig
cd /r/a/retroarch; cp bird-pace.h /r/pace.base; cp /recipe/bird-pace.h .; patch -p1 --fuzz=0 < /recipe/bird-repeat.patch
[ -e config.mk ] || ./configure --prefix=/usr --host="${prefix%-}" --disable-qt --disable-x11 \
 --disable-alsa --disable-tinyalsa --disable-oss --disable-pulse --enable-udev --enable-zlib --disable-builtinzlib --enable-freetype --disable-sdl2 \
 --enable-kms --enable-ffmpeg --enable-wayland --disable-discord --disable-vg --disable-sdl --disable-neon --enable-opengles --enable-opengles3 --enable-opengles3_1 \
 --disable-opengl --disable-opengl1 --disable-vulkan
m() { make -j6 HAVE_UPDATE_ASSETS=0 HAVE_LIBRETRODB=1 HAVE_BLUETOOTH=0 HAVE_NETWORKING=1 HAVE_ZARCH=1 HAVE_QT=0 HAVE_LANGEXTRA=1 retroarch libretroarch-media.so; }
m; cp retroarch /o/retroarch-repeat; cp libretroarch-media.so /o/
patch -R -p1 --fuzz=0 < /recipe/bird-repeat.patch; cp /r/pace.base bird-pace.h; touch gfx/video_driver.c gfx/drivers/gl3.c gfx/drivers_context/drm_ctx.c
m; cp retroarch /o/retroarch-main; ${prefix}strip /o/*; sha256sum /o/*
}
