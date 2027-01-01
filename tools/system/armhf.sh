#!/bin/bash
# Optional H700 hard-float payload for ports: Box86 and 32-bit libraries. No second init, services or writable seed.
set -euo pipefail
cd /work
export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
mkdir box86
tar xf /inputs/box86.tgz --strip-components=1 -C box86
# Any division in a 32-bit bash crashed it.
patch -d box86 -p1 --fuzz=0 </recipe/box86-imaxdiv.patch
# Buildroot links terminfo into ncurses. Keep the guest lookup name.
sed -i '/^#define LIBNAME libtinfo6$/a #define ALTNAME "libncurses.so.6"' box86/src/wrapped/wrappedlibtinfo6.c
export CMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake -S box86 -B box86/build -G Ninja -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
    -DARM_DYNAREC=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS=-mcpu=cortex-a53 \
    -DCMAKE_C_FLAGS_RELEASE="-O3 -DNDEBUG" \
    -DCMAKE_EXE_LINKER_FLAGS=-Wl,-z,noexecstack
python3 -B /recipe/opt-check.py box86/build 3
ninja -C box86/build -j3 box86

mkdir compat
dest=/work/compat/root
usr=$dest/usr
lib=$usr/lib32
sdk=/work/root/target/usr/lib
bash /recipe/portmaster-tools.sh armhf /work/portmaster
mkdir -p "$usr"/{bin,config,lib,share/box86/lib} "$lib"/{pulseaudio,dri} "$dest/etc/binfmt.d"
arm-linux-strip -o "$usr/bin/box86" box86/build/box86
cp box86/tests/bash "$usr/bin/bash-x86"
cp box86/x86lib/* "$usr/share/box86/lib/"
bash /recipe/x86-libs.sh i386 "$usr/bin" "$usr/share/box86/lib"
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
# The port can be 32-bit only. Its loader needs libbz2 before OpenAL can start.
# Keep all intermediates in the disposable compat tree.
(
    cd /work/compat
    mkdir bzip2
    tar -xzf "/inputs/bzip2.tgz" --strip-components=1 -C bzip2
    (cd bzip2 && arm-linux-gcc -mcpu=cortex-a53 -O3 -DNDEBUG -D_FILE_OFFSET_BITS=64 -fPIC -shared -Wl,-soname,libbz2.so.1.0 \
        -Wl,-z,noexecstack -o libbz2.so.1.0 blocksort.c huffman.c crctable.c randtable.c compress.c decompress.c bzlib.c)
    bash /recipe/port-openal.sh 3
    cp -L bzip2/libbz2.so.1.0 openal/build/libopenal.so.1 "$lib/"
    for name in libbz2.so.1.0 libopenal.so.1; do
        arm-linux-strip --strip-unneeded "$lib/$name"
        arm-linux-readelf -Wd "$lib/$name" >dynamic
        grep -qF "Library soname: [$name]" dynamic
        if grep -E 'RPATH|RUNPATH|TEXTREL' dynamic; then exit 1; fi
    done
)
ln -s ../lib32/ld-linux-armhf.so.3 "$usr/lib/"
for path in pipewire-0.3 spa-0.2 dri alsa-lib; do
    case $path in
        dri) obj=libEGL ;;
        alsa-lib) obj=libasound ;;
        *) obj=libpipewire-0.3 ;;
    esac
    strings "$lib/$obj.so" | grep -Fx "/usr/lib32/$path"
done
arm-linux-readelf -l "$usr/bin/box86" | grep 'GNU_STACK.* RW '
cd "$dest"
find . -type f -print0 | sort -z | xargs -0 sha256sum >../manifest.sha256
