#!/bin/bash
# One isolated build per selected core. No installed packs or ROMs.
set -euo pipefail
export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
arch=aarch64
libdir=lib
prefix=aarch64-birdos-linux-gnu-
if [[ ${1:-} = armhf ]]; then
    shift
    arch=arm
    libdir=lib32
    prefix=arm-birdos-linux-gnueabihf-
    export LDFLAGS="-Wl,-z,noexecstack"
fi
export CC=${prefix}gcc CXX=${prefix}g++ AR=${prefix}ar RANLIB=${prefix}ranlib STRIP=${prefix}strip
export CFLAGS="-mcpu=cortex-a53 -O2" CXXFLAGS="-mcpu=cortex-a53 -O2"
export BUILD_SYSROOT=$("$CC" -print-sysroot)
base=/work/cores
mkdir -p "$base"
work=$(mktemp -d "$base/build.XXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
tar --strip-components=6 -xf /inputs/patches.tgz --wildcards '*/projects/ROCKNIX/packages/emulators/libretro/*/patches/*'
mkdir info
tar --strip-components=1 -xf /inputs/info.tgz -C info
# The ELF export list cannot detect an unresolved call inside the core.
# Reuse the optimizer's metadata probe with only the new target libraries.
tar -xf /inputs/source.tgz --strip-components=3 --wildcards '*/libretro-common/include/libretro.h'
"$CC" -I. -O2 /tools/a53/core-probe.c -ldl -o probe
lib=/work/root/target/usr/lib
loader=("$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib")
check_load() {
    local file=$1
    "${loader[@]}" --list "$file" >"$work/imports"
    awk -v dir="$lib/" '
        $1 == "linux-vdso.so.1" || index($1,dir) == 1 { next }
        $2 != "=>" || index($3,dir) != 1 { print; exit 1 }
    ' "$work/imports"
    timeout 8 "${loader[@]}" "$work/probe" "$file"
}
# The arm64 builder cannot execute hard-float clients. Exercise their
# metadata in the multilib guest under the actual COMPAT kernel.
if [[ $arch = arm ]]; then
    cp probe "$base/probe32"
    awk '$2 == "pcsx_rearmed"' /recipe/cores.lock >selected
    awk '$2 != "box86.tgz" {sub(/.tgz$/, "", $2); print $1, $2, $2 "-lr", ".", "-", "-"}' /recipe/armhf.sources >>selected
else
    cp /recipe/cores.lock selected
fi
one() (
    core=$1
    target="$base/core-${core//_/-}"
    [[ ! -e $target ]] || { echo "$target exists" >&2; exit 1; }
    mkdir "$work/src-$core"
    cd "$work/src-$core"
    while read -r hash owner pkg path repo revision; do
        [[ $owner = "$core" ]] || continue
        file=/inputs/core/$owner.tgz
        if [[ $repo = - ]]; then file=/inputs/$owner.tgz; fi
        if [[ $path = . ]]; then
            package=$pkg
            sha=$revision
        else
            mkdir -p "$path"
            file=/inputs/core/$owner-${path##*/}.tgz
        fi
        echo "$hash  $file" | sha256sum -c -
        tar -xf "$file" --strip-components=1 -C "$path"
    done <"$work/selected"
    for patch in "$work/$package"/patches/{,"$arch"/}*.patch; do
        if [[ -f $patch ]]; then
            # PCSX renamed the option label and moved it. Match only the
            # GPU option block so another default cannot be changed.
            if [[ $patch = */pcsx_rearmed-patch-enable-threaded-rendering.patch ]]; then
                file=frontend/libretro_core_options.h
                sed -i '/"pcsx_rearmed_gpu_thread_rendering",/,/^   },$/s/^      "disabled",$/      "sync",/' "$file"
                sed -n '/"pcsx_rearmed_gpu_thread_rendering",/,/^   },$/p' "$file" | grep -qx '      "sync",'
            else
                sed 's/@DEVICE@/H700/g' "$patch" | patch -p1 --fuzz=0
            fi
        fi
    done
    case "$core" in
        gambatte|beetle_pce_fast|nestopia|genesis_plus_gx) bash /recipe/core-options.sh "$core" ;;
    esac
    output=${core}_libretro
    metadata=$output
    args=()
    case "$core" in
        a5200|cap32|dosbox_pure|fmsx|freeintv|neocd|pokemini|prosystem) ;;
        puae2021) args=("LDFLAGS=-Wl,--no-undefined -lm -lpthread") ;;
        beetle_*) output=${core/beetle/mednafen}_libretro; metadata=$output ;;
        fuse|genesis_plus_gx|gw) args=(-f Makefile.libretro) ;;
        gambatte) args=(-f Makefile.libretro platform=unix "GIT_VERSION=\" ${sha:0:10}\"") ;;
        fake08) args=(-C platform/libretro) ;;
        gearcoleco|gearsystem) args=(-C platforms/libretro) ;;
        handy) args=(platform=emuelec) ;;
        mgba)
            # Preserve the threaded rendering configuration, retarget the CPU.
            sed -i '/^else ifeq ($(platform), goadvance)/,/^else/s/-mcpu=cortex-a35/-mcpu=cortex-a53/g' Makefile.libretro
            args=(-f Makefile.libretro platform=goadvance) ;;
        nestopia|snes9x) args=(-C libretro) ;;
        gpsp) args=(platform=H700) ;;
        desmume)
            # The backup helper positions the cursor on the last written
            # byte. A fresh state can have no backup bytes yet. Seeking to
            # -1 aborts the RAM-backed save on armhf during state restore.
            file=desmume/src/mc.cpp
            [[ $(grep -Fc 'fpMC->fseek(addr-1, SEEK_SET);' "$file") == 1 ]]
            sed -i 's/fpMC->fseek(addr-1, SEEK_SET);/fpMC->fseek(addr ? addr - 1 : 0, SEEK_SET);/' "$file"
            patch -p1 --fuzz=0 <"$work/$package/patches/gles/000-enable-gles.patch"
            args=(-C desmume/src/frontend/libretro platform=armv-unix-hardfloat-cortex-a53) ;;
        pcsx_rearmed) args=(-f Makefile.libretro platform=H700 GIT_VERSION="$sha") ;;
        picodrive)
            args=(-f Makefile.libretro)
            export CFLAGS="$CFLAGS -Wno-error=incompatible-pointer-types" ;;
        stella) args=(-C src/os/libretro platform=aarch64) ;;
        vice_x64) args=(EMUTYPE=x64) ;;
        mame2003_plus) args=(ARCH= NATIVE_CC=/usr/bin/gcc LD="$CC") ;;
        fbneo)
            args=(-C src/burner/libretro USE_CYCLONE=0 profile=performance NEON_FLAGS=)
            sed -i 's/-static-libgcc -static-libstdc++/-static-libgcc/' src/burner/libretro/Makefile ;;
        flycast2021)
            output=flycast_libretro
            metadata=$output
            sed -i 's/define CORE_OPTION_NAME "reicast"/define CORE_OPTION_NAME "flycast2021"/g' core/libretro/libretro_core_option_defines.h
            # A block comment in SelectFramebuffer also swallows Render.
            # Restore the matching allocation, draw and deletion methods.
            sed -i '/^void PostProcessor::Init()/,$ {s|/\*||g; s|\*/||g;}' core/rend/gles/postprocess.cpp
            echo '53c6c56a7374f323a7085f73faf7ff12935b039e060a1ec4087160bc27aeb547  core/rend/gles/postprocess.cpp' | sha256sum -c -
            args=(platform=H700 LDFLAGS_END=-Wl,--no-undefined ARCH=aarch64 HAVE_OPENMP=0 HAVE_LTCG=0 FORCE_GLES=1 GIT_VERSION="${sha:0:7}") ;;
        mupen64plus_next)
            export CFLAGS="$CFLAGS -DHAVE_UNISTD_H -Wno-error=incompatible-pointer-types"
            sed -i '/include <string>/a #include <cstdint>' mupen64plus-rsp-paraLLEl/rsp_disasm.{cpp,hpp}
            args=(platform=H700 GL_LIB=-lGLESv2 GLES3=1 "GIT_VERSION=\" ${sha:0:7}\"") ;;
        vecx) args=(-f Makefile.libretro HAS_GPU=1 HAS_GLES=1) ;;
        yabasanshiro)
            export CFLAGS="$CFLAGS -Wno-implicit-function-declaration"
            args=(-C yabause/src/libretro FORCE_GLES=1 platform=rockpro64 HAVE_NEON=0) ;;
        tic80)
            cmake -S . -B build -DCMAKE_TOOLCHAIN_FILE=/work/root/host/share/buildroot/toolchainfile.cmake \
                -DBUILD_DEMO_CARTS=OFF -DBUILD_EDITORS=OFF -DBUILD_LIBRETRO=ON -DBUILD_PLAYER=OFF \
                -DBUILD_PRO=OFF -DBUILD_SDL=OFF -DBUILD_SDLGPU=OFF -DBUILD_SOKOL=OFF \
                -DBUILD_STATIC=ON -DBUILD_TOOLS=OFF -DBUILD_TOUCH_INPUT=ON -DBUILD_WITH_ALL=OFF \
                -DBUILD_WITH_{FENNEL,LUA,WREN,ZLIB}=ON \
                -DBUILD_WITH_{JANET,MRUBY,POCKETPY,QUICKJS,SCHEME,SQUIRREL,WASM}=OFF \
                -DCMAKE_BUILD_TYPE=Release
            args=(-C build) ;;
        *) exit 2 ;;
    esac
    make -j4 CC="$CC" CXX="$CXX" AR="$AR" RANLIB="$RANLIB" "${args[@]}"
    so=$(find . -name "$output.so" -type f)
    test -f "$so"
    info="$work/info/$metadata.info"
    if [[ $core = fake08 ]]; then info=platform/libretro/fake08_libretro.info; fi
    dest="$work/pack/usr/$libdir/libretro"
    mkdir -p "$dest"
    "$STRIP" -o "$dest/${core}_libretro.so" "$so"
    install -m 644 "$info" "$dest/${core}_libretro.info"
    cd "$dest"
    if [[ $arch = arm ]]; then
        "${prefix}readelf" -h "$core"_libretro.so | grep -q 'Flags:.*hard-float ABI'
    else
        "${prefix}readelf" -h "$core"_libretro.so | grep -q 'Machine:.*AArch64'
    fi
    "${prefix}nm" -D --defined-only "$core"_libretro.so >"$work/exports"
    for symbol in api_version init deinit get_system_info load_game run serialize unserialize; do
        grep -q " retro_$symbol$" "$work/exports"
    done
    if [[ $arch = aarch64 ]]; then check_load "$dest/${core}_libretro.so"; fi
    sha256sum "$core"_libretro.*
    cd "$work"
    mv -T pack "$target"
    rm -rf "$work/src-$core"
)
if [[ $# = 0 ]]; then
    set -- $(awk '$4 == "." {print $2}' selected)
fi
for name in "$@"; do
    [[ $name =~ ^[a-z0-9_]+$ ]] || exit 2
    one "$name"
done
