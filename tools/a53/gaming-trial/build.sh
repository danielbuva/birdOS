#!/bin/bash
# On the Mac. build.sh retroarch|n64 SDK_VOLUME OUT [INPUTS]   Trial builds for B, in the Docker volume birdlab-gaming-ra, which is kept between runs.
#   retroarch   OUT/retroarch-repeat (this checkout's RetroArch with bird-repeat.patch) and OUT/retroarch-main (without)
#   n64         OUT/mupen64plus_next_libretro.so (this checkout's recipe) and OUT/mupen-proof.so, which draws every picture and
#               tells proof.so which it would have skipped. INPUTS is the folder with the recipe's source archives.
# RetroArch's prepared source (apps.sh up to its patches, bird-repeat.patch left out) must be in the volume as /r/a/retroarch.
# The other trial builds come from the recipes: Flycast with only flycast-range.patch, with both patches, the core with only
# mupen-blit.patch, and Mesa's panfrost_dri.so and sun4i-drm_dri.so with mesa-readpixels.patch.
set -eu; [ $# -ge 3 ]; what=$1 sdk=$2; mkdir -p "$3"; out=$(cd "$3" && pwd); here=$(cd "$(dirname "$0")" && pwd)
docker volume inspect "$sdk" >/dev/null
inner=$(sed '1,/^# INSIDE$/d' "$0")
docker run --rm --label birdlab=gaming --network none -v "$sdk:/work:ro" -v birdlab-gaming-ra:/r -v "$here/../../system:/recipe:ro" \
    ${4:+-v "$4:/inputs:ro"} -v "$out:/o" bird-source:2025.02.20 bash -c "$inner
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
n64() {
. /recipe/cores.sh
export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
export CC=${prefix}gcc CXX=${prefix}g++ AR=${prefix}ar RANLIB=${prefix}ranlib CFLAGS="-mcpu=cortex-a53 -O2" CXXFLAGS="-mcpu=cortex-a53 -O2" BUILD_SYSROOT=$(aarch64-birdos-linux-gnu-gcc -print-sysroot)
F=GLideN64/src
if [ ! -e /r/mup/ok ]; then rm -rf /r/mup; mkdir -p /r/mup/src; cd /r/mup; cores_vendor_inputs /inputs; cd src; cores_prepare_source /inputs /recipe /r/mup mupen64plus_next aarch64; cores_build_source_edits mupen64plus_next; touch /r/mup/ok
else cd /r/mup/src; [ ! -e ../keep ] || { rm -rf $F; mv ../keep $F; }; patch -R -p1 --fuzz=0 < ../last.patch; patch -p1 --fuzz=0 < /recipe/mupen-repeat.patch; sha=$(cat ../sha); fi
cp /recipe/mupen-repeat.patch ../last.patch; echo $sha > ../sha
export CFLAGS="$CFLAGS -DHAVE_UNISTD_H -Wno-error=incompatible-pointer-types"
m() { make -j6 CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" platform=H700 GL_LIB=-lGLESv2 GLES3=1 "GIT_VERSION=\" ${sha:0:7}\""; }
drop() { find . -path '*GLideN64*' -name '*.o' -delete; }
[ ! -e ../built ] || drop; m; touch ../built; ${prefix}strip -o /o/mupen64plus_next_libretro.so mupen64plus_next_libretro.so
rm -rf ../keep; cp -a $F ../keep
W=$F/Graphics/OpenGLContext/ThreadedOpenGl/opengl_WrappedFunctions.h
sed -i 's|} else if (_isRepeat(pBuffer, coord)) {|} else if ((bird_proof = _isRepeat(pBuffer, coord)), false) {|; s|^void FrameBufferList::renderBuffer()|int bird_proof;\n&|' $F/FrameBuffer.cpp
sed -i 's|libretro_swap_buffer = !m_repeat;|libretro_swap_buffer = true; { typedef void (*Mark)(int); static Mark mark = (Mark)dlsym(RTLD_DEFAULT, "bird_mark"); if (mark) mark(m_mark); }|; s|^\tbool m_repeat = false;|&  int m_mark = 0;|; s|ptr->m_repeat = repeat;|ptr->m_mark = bird_proof; bird_proof = 0;|; 1i #include <dlfcn.h>\nextern int bird_proof;' $W
grep -c "bird_proof" $F/FrameBuffer.cpp $W; rm -f ../built; find . -path '*GLideN64*' -name '*.o' -delete
m; ${prefix}strip -o /o/mupen-proof.so mupen64plus_next_libretro.so; rm -rf $F; mv ../keep $F; find . -path '*GLideN64*' -name '*.o' -delete; touch ../built
sha256sum /o/*
}
