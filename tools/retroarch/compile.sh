#!/bin/bash
# Runs in the pinned build container, without network access.
set -eo pipefail
TC=/work/build.ROCKNIX-H700.aarch64/toolchain
export PATH=$TC/bin:$PATH
export CC=aarch64-rocknix-linux-gnu-gcc CXX=aarch64-rocknix-linux-gnu-g++
echo "088e5129e588d3491ee72d26c57e10637c6ebaeae083b6c4c50004401bd9996a  $TC/bin/$CC-15.2.0" | sha256sum -c -
shipping=/shipping
if [ "$2" = pilot ]; then
    shipping=/tmp/shipping
    mkdir "$shipping"
    tar xf /link.tar -C "$shipping"
else
    echo "fb5993d30ab6eace26761106d890c5c7d5c64530b9c541bd7d188b4497afeee2  /shipping/usr/bin/retroarch" | sha256sum -c -
fi

cd /tmp
tar xf /out/package.tar
package=$PWD/projects/ROCKNIX/packages/emulators/libretro/retroarch
export ARCH=aarch64 DEVICE=H700 DISPLAYSERVER=wl OPENGLES_SUPPORT=yes PREFER_GLES=yes PIPEWIRE_SUPPORT=yes VULKAN_SUPPORT=no
. "$package/package.mk"
test "$PKG_VERSION" = "$1"
mkdir src
cd src
tar --strip-components=1 -xzf /inputs/source.tgz
# Refresh only the context above 0004. Upstream now calculates Hz.
sed -i 's/g_drm_connector->modes\[i\].vrefresh);/drm_calc_refresh_rate(\&g_drm_connector->modes[i]));/' "$package"/patches/0004-*.patch
for patch in "$package"/patches/*.patch; do
    git apply "$patch"
done
grep -q '"/var/run/drmMode"' gfx/common/drm_common.c
# ROCKNIX libass exports this entry point without a separate FriBidi DSO.
sed -i 's/-lfribidi -lass/-lass/' qb/config.libs.sh
SDK=/tmp/sdk
while read -r hash file; do
    case $file in
        *_amd64.deb) dpkg-deb -x "/inputs/$file" /tmp/host ;;
        *) dpkg-deb -x "/inputs/$file" "$SDK" ;;
    esac
done </recipe/sdk.sha256
export PATH=/tmp/host/usr/bin:$PATH
lib=$SDK/usr/lib/aarch64-linux-gnu
# Only headers and shared-link metadata. Never link the SDK archives or stubs.
find "$lib" -maxdepth 1 \( -name '*.a' -o -name '*.so' \) -delete
sed -i '/^Requires.private:/d' "$lib"/pkgconfig/*.pc
export PKG_CONFIG=$TC/bin/pkg-config PKG_CONF_PATH=$TC/bin/pkg-config
export PKG_CONFIG_PATH= PKG_CONFIG_SYSROOT_DIR=$SDK
export PKG_CONFIG_LIBDIR=$lib/pkgconfig:$SDK/usr/share/pkgconfig:$TC/aarch64-rocknix-linux-gnu/sysroot/usr/lib/pkgconfig
export CFLAGS="-mcpu=cortex-a53+crc+fp+simd -O2 -I$SDK/usr/include -I$SDK/usr/include/aarch64-linux-gnu"
export CXXFLAGS="$CFLAGS"
mkdir /tmp/link
for name in $(cat /recipe/link.txt); do
    ln -s "$shipping/usr/lib/lib$name.so" /tmp/link/
done
export LDFLAGS="-L/tmp/link -Wl,-rpath-link,$shipping/usr/lib -Wl,-rpath-link,$shipping/usr/lib/pulseaudio"
export SOURCE_DATE_EPOCH=1782864000
PKG_BUILD=$PWD
pre_configure_target
case $2 in
    control|pilot) media=1 ;;
    game)
        media=0
        PKG_CONFIGURE_OPTS_TARGET=${PKG_CONFIGURE_OPTS_TARGET/--enable-wayland/--disable-wayland}
        PKG_CONFIGURE_OPTS_TARGET=${PKG_CONFIGURE_OPTS_TARGET/--enable-ffmpeg/--disable-ffmpeg --disable-ssa} ;;
    *) exit 2 ;;
esac
./configure --prefix=/usr --host=aarch64-rocknix-linux-gnu $PKG_CONFIGURE_OPTS_TARGET
cp config.mk COPYING /out/
for flag in KMS UDEV ALSA PULSE PIPEWIRE SDL2 DYNAMIC OVERLAY OPENGLES3_1; do
    grep -qx "HAVE_$flag = 1" config.mk || { echo "Missing $flag"; exit 1; }
done
for flag in FFMPEG SSA WAYLAND; do
    grep -qx "HAVE_$flag = $media" config.mk || { echo "Unexpected $flag"; exit 1; }
done
make -j8 V=1 HAVE_UPDATE_ASSETS=0 HAVE_LIBRETRODB=1 HAVE_BLUETOOTH=0 HAVE_NETWORKING=1 HAVE_ZARCH=1 HAVE_QT=0 HAVE_LANGEXTRA=1
aarch64-rocknix-linux-gnu-strip -o /out/retroarch retroarch
needed() {
    aarch64-rocknix-linux-gnu-readelf -d "$1" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | sort
}
needed /out/retroarch >/out/needed
if [ "$2" = pilot ]; then
    echo "347f14004a1656901b90d1b4b1a29a4d782fea4a5eefd35c407fc28cbd3810ee  /out/retroarch" | sha256sum -c -
    exit 0
fi
needed /shipping/usr/bin/retroarch >stock
if [ "$media" = 0 ]; then
    sed -i -E '/^lib(ass|avcodec|avdevice|avformat|avutil|swscale|swresample|wayland-egl|wayland-client|wayland-cursor)\./d' stock
fi
diff -u stock /out/needed
sha256sum /out/retroarch
