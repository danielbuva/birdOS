#!/bin/bash
# Optional H700 hard-float payload. No second init, services or writable seed.
set -euo pipefail
cd /work
export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
mkdir box86
tar xf /inputs/box86.tgz --strip-components=1 -C box86
# Buildroot links terminfo into ncurses. Keep the guest lookup name.
sed -i '/^#define LIBNAME libtinfo6$/a #define ALTNAME "libncurses.so.6"' box86/src/wrapped/wrappedlibtinfo6.c
cmake -S box86 -B box86/build -G Ninja -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
    -DARM_DYNAREC=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS=-mcpu=cortex-a53 \
    -DCMAKE_EXE_LINKER_FLAGS=-Wl,-z,noexecstack
ninja -C box86/build -j3 box86
bash /recipe/apps.sh armhf
bash /recipe/cores.sh armhf

mkdir compat
dest=/work/compat/root
usr=$dest/usr
lib=$usr/lib32
sdk=/work/root/target/usr/lib
mkdir -p "$usr"/{bin,config,lib,share/box86/lib} "$lib"/{pulseaudio,dri} "$dest/etc/binfmt.d"
cp -a apps/root/usr/bin/retroarch32 "$usr/bin/"
cp apps/root/usr/lib/libretroarch-media.so "$lib/"
cp -a apps/root/usr/share/retroarch "$usr/share/"
for core in cores/core-*; do cp -a "$core/usr/lib32/." "$lib/"; done
arm-linux-strip -o "$usr/bin/box86" box86/build/box86
cp box86/tests/bash "$usr/bin/bash-x86"
cp box86/x86lib/* "$usr/share/box86/lib/"
cp box86/system/box86.box86rc "$usr/config/"
ln -s /storage/.config/box86.box86rc "$dest/etc/box86.box86rc"
tar -xOf /inputs/patches.tgz --wildcards '*/projects/ROCKNIX/packages/compat/box86/config/box86.conf' >"$dest/etc/binfmt.d/box86.conf"
test -s "$dest/etc/binfmt.d/box86.conf"
# Retain unversioned symlinks for dlopen. Skip SDK linker scripts and
# debugger helpers. Keep the shared KMSRO/Panfrost file a single inode.
find "$sdk" -maxdepth 1 \( -name '*.so' -o -name '*.so.[0-9]*' \) \
    ! -name libgcc_s.so ! -name '*-gdb.py' -exec cp -a -t "$lib" {} +
cp -a "$sdk"/{alsa-lib,pipewire-0.3,spa-0.2,ossl-modules} "$lib/"
cp -a "$sdk"/pulseaudio/libpulsecommon-*.so "$lib/pulseaudio/"
cp -a "$sdk"/dri/{panfrost,sun4i-drm}_dri.so "$lib/dri/"
test "$lib/dri/panfrost_dri.so" -ef "$lib/dri/sun4i-drm_dri.so"
ln -s ../lib32/ld-linux-armhf.so.3 "$usr/lib/"
for path in pipewire-0.3 spa-0.2 dri alsa-lib; do
    case $path in
        dri) obj=libEGL ;;
        alsa-lib) obj=libasound ;;
        *) obj=libpipewire-0.3 ;;
    esac
    strings "$lib/$obj.so" | grep -Fx "/usr/lib32/$path"
done
for file in "$usr"/bin/{box86,retroarch32} "$lib/libretro"/*.so; do
    arm-linux-readelf -l "$file" | grep 'GNU_STACK.* RW '
done
test "$(find "$lib/libretro" -name '*.so' | wc -l)" -eq 3
cd "$dest"
find . -type f -print0 | sort -z | xargs -0 sha256sum >../manifest.sha256
