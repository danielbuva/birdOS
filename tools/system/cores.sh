#!/bin/bash
# One isolated build per selected core. No installed packs or ROMs.
set -euo pipefail
export PATH=/work/root/host/bin:$PATH SOURCE_DATE_EPOCH=1794939800
prefix=aarch64-birdos-linux-gnu-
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
one() (
    core=$1
    target="$base/core-${core//_/-}"
    [[ ! -e $target ]] || { echo "$target exists" >&2; exit 1; }
    mkdir "$work/src-$core"
    cd "$work/src-$core"
    while read -r hash owner pkg path repo revision; do
        [[ $owner = "$core" ]] || continue
        file=/inputs/core/$owner.tgz
        if [[ $path = . ]]; then
            package=$pkg
            sha=$revision
        else
            mkdir -p "$path"
            file=/inputs/core/$owner-${path##*/}.tgz
        fi
        echo "$hash  $file" | sha256sum -c -
        tar -xf "$file" --strip-components=1 -C "$path"
    done </recipe/cores.lock
    for patch in "$work/$package"/patches/{,aarch64/}*.patch; do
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
            args=(platform=H700 ARCH=aarch64 HAVE_OPENMP=0 HAVE_LTCG=0 FORCE_GLES=1 GIT_VERSION="${sha:0:7}") ;;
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
    dest="$work/pack/usr/lib/libretro"
    mkdir -p "$dest"
    "$STRIP" -o "$dest/${core}_libretro.so" "$so"
    install -m 644 "$info" "$dest/${core}_libretro.info"
    cd "$dest"
    "${prefix}readelf" -h "$core"_libretro.so | grep -q 'Machine:.*AArch64'
    "${prefix}nm" -D --defined-only "$core"_libretro.so >"$work/exports"
    for symbol in api_version init deinit get_system_info load_game run serialize unserialize; do
        grep -q " retro_$symbol$" "$work/exports"
    done
    sha256sum "$core"_libretro.*
    cd "$work"
    mv -T pack "$target"
    rm -rf "$work/src-$core"
)
if [[ $# = 0 ]]; then
    set -- $(awk '$4 == "." {print $2}' /recipe/cores.lock)
fi
for name in "$@"; do
    [[ $name =~ ^[a-z0-9_]+$ ]] || exit 2
    one "$name"
done
