#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Lab only. The five cores as birdOS builds them (a) and with patches/ on top (b),
# one checked against the other, and their work counted row by row.
# docs/AHEAD_OF_LIGHT.md, README.md.
#
#   lab.sh fetch                             the cores' sources, at the revisions of tools/system/cores.lock
#   lab.sh build CORE x86|arm64              both sides of gambatte, genesis_plus_gx, mgba, nestopia or snes9x
#   lab.sh tools x86|arm64                   line-probe, core-race, ahead-check
#   lab.sh check CORE GAME [probe options]   a against b with the same buttons: every row, picture and sample
#   lab.sh check-all CORE DIR [probe options]
#   lab.sh sets                              public homebrew and test programs, at fixed revisions
#   lab.sh check-sets                        every one of them on its core: the proof that no picture changes
#   lab.sh count CORE GAME [probe options]   instructions at every row, under QEMU (arm64 builds)
#   lab.sh count-all CORE DIR OUT.jsonl [probe options]
#   lab.sh kit DIR                           the folder a handheld gets, from the arm64 builds (kit/KIT.md)
#
# Work goes to $AHEAD (kernel/work/ahead, which git ignores). ARCH picks the
# builds that check uses (x86; arm64 runs under $QEMU). count needs a
# qemu-aarch64 with plugins (QEMU=...) and its qemu-plugin.h (QEMU_INCLUDE=...).
set -euo pipefail
here=$(dirname "$(readlink -f "$0")")
repo=$(readlink -f "$here/../../..")
recipe=$repo/tools/system
work=${AHEAD:-$repo/kernel/work/ahead}
jobs=${JOBS:-$(nproc)}
qemu=${QEMU:-qemu-aarch64}
cores="gambatte genesis_plus_gx mgba nestopia snes9x"
# The games the changed cores are held against: set, repository, revision. The Game
# Boy set is the Free Games catalogue (apps/games/catalog.tsv). Nothing of them is kept here.
sets="nes-tests christopherpow/nes-test-roms 95d8f621ae55cee0d09b91519a8989ae0e64753b
snes-tests PeterLemon/SNES 350b394e86ec5d62f600b5cbf64cdce3721bb6ef
gba-tests jsmolka/gba-tests a7113b67e63f83a9b321696ddd7042ccfad6c881
gba-tests nba-emu/hw-test 3932a0e54dbb5d94b84798d2d5e462e080b95599
gba-tests PeterLemon/GBA efdb535c9c6212c154379c947e758e173fd1e03d
gba-tests destoer/armwrestler-gba-fixed 802e55ad61b421f4bbbc6f74f96aa4e5df4d630f
md retrobrews/md-games 69799854cb357a252ff5eda173381feb5e81aac5
sms retrobrews/sms-games 81fb3d1b9d435eb5af930e3ac2bc39de1fdcb730
gba retrobrews/gba-games add86969f1a7a3b9534822a9a015d05ed20a0dcf
snes retrobrews/snes-games 2329cb432b4cad13aa6a9d2ad0699c771780b378
nes retrobrews/nes-games d20061bf9917e8bb8b947d4dba8c59372f5762a0"
# Set, core, file endings, frames, lines a call (Snes9x and Nestopia are tried at 1 and at 8).
runs="gb gambatte gb,gbc 2400 0
md genesis_plus_gx md,bin,smd 1500 0
sms genesis_plus_gx sms 1500 0
nes-tests nestopia nes 1200 1
nes-tests nestopia nes 1200 8
nes nestopia nes 1500 1
nes nestopia nes 1500 8
snes-tests snes9x sfc,smc 900 1
snes-tests snes9x sfc,smc 900 8
snes snes9x sfc,smc 1500 1
snes snes9x sfc,smc 1500 8
gba-tests mgba gba 900 0
gba mgba gba,bin 1500 0"

die() { echo "lab.sh: $*" >&2; exit 1; }

# The recipe's own steps for one core, without the build's container.
prepare() {
    local core=$1 tree=$2 hash owner pkg path repository revision
    rm -rf "$tree"
    mkdir -p "$tree"
    while read -r hash owner pkg path repository revision; do
        [[ $owner = "$core" && $path = . ]] || continue
        echo "$hash  $work/src/$core.tgz" | sha256sum -c - >/dev/null
        tar -xf "$work/src/$core.tgz" --strip-components=1 -C "$tree"
    done <"$recipe/cores.lock"
    cd "$tree"
    p() { patch -p1 --fuzz=0 <"$recipe/$1" >/dev/null; }
    case $core in gambatte | nestopia | genesis_plus_gx) bash "$recipe/core-options.sh" "$core" ;; esac
    case $core in
    mgba) for f in bank settle arrive fast small-save; do p mgba-$f.patch; done ;;
    gambatte) for f in refuse state clock link; do p gambatte-$f.patch; done ;;
    nestopia)
        sed -i 's/\r$//' source/core/NstApu.cpp source/core/NstVideoFilterNone.cpp \
            source/core/Nst{Cartridge,CartridgeInes,Crc32,ImageDatabase}.cpp source/core/NstImageDatabase.hpp \
            source/core/api/NstApiCartridge.[ch]pp
        for f in state pixels start; do p nestopia-$f.patch; done ;;
    genesis_plus_gx)
        sed -i 's/\r$//' core/state.[ch] core/system.[ch] core/sound/sound.[ch] core/input_hw/gamepad.[ch] \
            core/vdp_render.c core/loadrom.c core/z80/z80.c libretro/libretro.c
        for f in state pixels start; do p genesis-$f.patch; done ;;
    snes9x) for f in load pixels start; do p snes9x-$f.patch; done ;;
    esac
}

# patches/CORE-lines.patch on a prepared tree. The NES project's files end their lines with CR LF.
hook() {
    local core=$1 tree=$2
    cd "$tree"
    if [[ $core = nestopia ]]; then
        sed -i 's/\r$//' $(grep '^--- a/' "$here/patches/nestopia-lines.patch" | sed 's|^--- a/||')
    fi
    patch -p1 --fuzz=0 <"$here/patches/$core-lines.patch" >/dev/null
}

compile() {
    local core=$1 tree=$2 arch=$3 out=$4 cc cxx ar ranlib fast name
    local -a args
    cd "$tree"
    if [[ $arch = arm64 ]]; then
        cc=aarch64-linux-gnu-gcc cxx=aarch64-linux-gnu-g++ ar=aarch64-linux-gnu-ar ranlib=aarch64-linux-gnu-ranlib
        export CFLAGS="-mcpu=cortex-a53 -O2" CXXFLAGS="-mcpu=cortex-a53 -O2"
        export LDFLAGS="-static-libstdc++ -static-libgcc"    # a handheld's own C++ library may be older
        fast="-Ofast -march=armv8-a+crc+fp+simd -mcpu=cortex-a53 -flto -frename-registers -ftree-vectorize -fomit-frame-pointer -fno-ident"
        if [[ $core = snes9x ]]; then    # it wants zlib, and a cross compiler brings none: mGBA carries its source
            [[ -f $work/zlib-arm64/libz.a ]] || die "build mgba for arm64 first: snes9x takes zlib from its tree"
            LDFLAGS="$LDFLAGS -L$work/zlib-arm64"
        fi
    else
        cc=gcc cxx=g++ ar=ar ranlib=ranlib
        export CFLAGS=-O2 CXXFLAGS=-O2 LDFLAGS=
        fast="-Ofast -flto -frename-registers -ftree-vectorize -fomit-frame-pointer -fno-ident"
    fi
    name=${core}_libretro.so
    case $core in
    gambatte) args=(-f Makefile.libretro platform=unix "GIT_VERSION=\" lab\"") ;;
    genesis_plus_gx) args=(-f Makefile.libretro) ;;
    nestopia | snes9x) args=(-C libretro) ;;
    mgba)
        cmake -S . -B build-$arch -DCMAKE_C_COMPILER=$cc -DCMAKE_CXX_COMPILER=$cxx -DCMAKE_SYSTEM_NAME=Linux \
            -DCMAKE_SYSTEM_PROCESSOR="$([[ $arch = arm64 ]] && echo aarch64 || echo x86_64)" -DLIBMGBA_ONLY=ON \
            -DBUILD_LIBRETRO=ON -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_FLAGS=$fast -ffast-math" \
            "-DCMAKE_SHARED_LINKER_FLAGS=$fast -ffast-math" >/dev/null
        args=(-C build-$arch mgba_libretro)
        if [[ $arch = arm64 && ! -f $work/zlib-arm64/libz.a ]]; then
            mkdir -p "$work/zlib-arm64/o"
            for f in src/third-party/zlib/*.c; do
                $cc -O2 -c "$f" -o "$work/zlib-arm64/o/$(basename "$f" .c).o"
            done
            $ar rcs "$work/zlib-arm64/libz.a" "$work/zlib-arm64"/o/*.o
        fi ;;
    esac
    make -j"$jobs" CC="$cc" CXX="$cxx" AR="$ar" RANLIB="$ranlib" "${args[@]}" >"$tree/make.log" 2>&1 ||
        { tail -30 "$tree/make.log" >&2; die "$core did not build for $arch"; }
    mkdir -p "$(dirname "$out")"
    cp "$(find . -name "$name" -type f | head -1)" "$out"
    echo "built $out"
}

tools() {
    local arch=$1 cc=cc out=$work/bin/$1
    [[ $arch = arm64 ]] && cc="aarch64-linux-gnu-gcc -mcpu=cortex-a53 -static-libgcc"
    mkdir -p "$out"
    for tool in line-probe core-race; do
        $cc -O2 -Wall -Wextra -Werror -I"$repo/apps/player" -o "$out/$tool" "$here/$tool.c" -ldl
    done
    $cc -O2 -Wall -Wextra -Werror -o "$out/ahead-check" "$here/ahead-check.c"
    echo "built $out/line-probe core-race ahead-check"
}

# One game on both sides. A line, and exit 1 when a row, a picture or the sound differs.
check() {
    local core=$1 game=$2 arch=${ARCH:-x86} run= base status=0
    shift 2
    [[ $arch = arm64 ]] && run="$qemu -L /usr/aarch64-linux-gnu"
    mkdir -p "$work/run"
    base=$work/run/$core-$(printf %s "$(basename "$game")" | tr -c "A-Za-z0-9._-" _)-$(printf %s "$game" | cksum | cut -d' ' -f1)
    export AHEAD_CORE_DIR=$work/run
    $run "$work/bin/$arch/line-probe" "$work/cores/$arch/a/${core}_libretro.so" "$game" --hashes "$base.a.txt" "$@" \
        >"$base.a.json" 2>"$base.err" || {
        echo "skip $core $(basename "$game"): the pinned core does not run it"
        rm -f "$base".?.json "$base".?.txt "$base.err"
        return 0
    }
    $run "$work/bin/$arch/line-probe" "$work/cores/$arch/b/${core}_libretro.so" "$game" --hashes "$base.b.txt" "$@" \
        >"$base.b.json" 2>"$base.err" || status=$?
    cmp -s "$base.a.txt" "$base.b.txt" || status=9
    python3 -I "$here/profile.py" --verdict "$core" "$(basename "$game")" "$status" "$base.b.json" || status=1
    rm -f "$base".?.json "$base".?.txt "$base.err"
    return $status
}

# Every game below a folder. FILTER: more words for find.
check_all() {
    local core=$1 dir=$2 list=$3 bad
    shift 3
    mkdir -p "$work/run"
    set -f                                      # FILTER's stars are for find, not for the files that lie here
    find "$dir" -type f ${FILTER:-} -print0 | sort -z |
        xargs -0 -P "$jobs" -I{} "$0" check "$core" {} "$@" | sort >"$list" || true
    set +f
    grep -v '^ok \|^skip ' "$list" || true
    bad=$(grep -vc '^ok \|^skip ' "$list" || true)
    echo "$core $*: $(grep -c '^ok ' "$list" || true) games the same, $bad not, $(grep -c '^skip ' "$list" || true)" \
        "that the pinned core does not run, $(awk '/^ok /{for(i=1;i<=NF;i++)if($i~/^frames=/){split($i,a,"=");n+=a[2]}}END{print n+0}' "$list") frames, list in $list"
    [[ $bad = 0 ]]
}

# Instructions at every row: the changed core, then the pinned one. Two lines for profile.py --table.
count() {
    local core=$1 game=$2 base side extra
    shift 2
    [[ -f $work/bin/line-count.so ]] || {
        [[ -n ${QEMU_INCLUDE:-} ]] || die "count needs QEMU_INCLUDE, the folder of qemu-plugin.h"
        cc -O2 -shared -fPIC -I"$QEMU_INCLUDE" $(pkg-config --cflags glib-2.0) -o "$work/bin/line-count.so" "$here/line-count.c"
    }
    mkdir -p "$work/run"
    base=$work/run/$core-$(printf %s "$(basename "$game")" | tr -c "A-Za-z0-9._-" _)-$(printf %s "$game" | cksum | cut -d' ' -f1)
    export AHEAD_CORE_DIR=$work/run
    for side in b a; do
        extra=
        [[ $side = a ]] && extra=--no-hook
        "$qemu" -L /usr/aarch64-linux-gnu -plugin "$work/bin/line-count.so,out=$base.$side.marks" \
            "$work/bin/arm64/line-probe" "$work/cores/arm64/$side/${core}_libretro.so" "$game" --lean $extra "$@" \
            >"$base.$side.json" 2>/dev/null ||
            { echo "{\"name\":\"$side $(basename "$game")\",\"failed\":true}"; rm -f "$base".?.marks "$base".?.json; return 1; }
        python3 -I "$here/profile.py" "$base.$side.marks" "$base.$side.json" "$side $(basename "$game")"
        rm -f "$base.$side.marks" "$base.$side.json"
    done
}

command=${1:-}
[[ $# -gt 0 ]] && shift
case $command in
fetch)
    mkdir -p "$work/src"
    while read -r hash owner pkg path repository revision; do
        [[ " $cores " = *" $owner "* && $path = . ]] || continue
        [[ -f $work/src/$owner.tgz ]] ||
            curl -fsSL --retry 3 -o "$work/src/$owner.tgz" "https://codeload.github.com/$repository/tar.gz/$revision"
        echo "$hash  $work/src/$owner.tgz" | sha256sum -c -
    done <"$recipe/cores.lock" ;;
build)
    [[ $# = 2 && " $cores " = *" $1 "* && ($2 = x86 || $2 = arm64) ]] || die "build CORE x86|arm64"
    prepare "$1" "$work/tree/$1-a-$2"
    compile "$1" "$work/tree/$1-a-$2" "$2" "$work/cores/$2/a/$1_libretro.so"
    prepare "$1" "$work/tree/$1-b-$2"
    hook "$1" "$work/tree/$1-b-$2"
    compile "$1" "$work/tree/$1-b-$2" "$2" "$work/cores/$2/b/$1_libretro.so" ;;
tools)
    [[ $# = 1 && ($1 = x86 || $1 = arm64) ]] || die "tools x86|arm64"
    tools "$1" ;;
check)
    [[ $# -ge 2 ]] || die "check CORE GAME [probe options]"
    check "$@" ;;
check-all)
    [[ $# -ge 2 ]] || die "check-all CORE DIR [probe options]"
    core=$1 dir=$2
    shift 2
    check_all "$core" "$dir" "$work/run/$core.list" "$@" ;;
sets)
    mkdir -p "$work/games/gb" "$work/dl"
    while IFS=$'\t' read -r kind file size hash license title author url rest; do
        [[ $kind = GB || $kind = GBC ]] || continue
        [[ -f $work/games/gb/$file ]] || curl -fsSL --retry 3 -o "$work/games/gb/$file" "$url"
        echo "$hash  $work/games/gb/$file" | sha256sum -c - >/dev/null
    done <"$repo/apps/games/catalog.tsv"
    while read -r name repository revision; do
        [[ -d $work/games/$name/${repository#*/} ]] && continue
        curl -fsSL --retry 3 -o "$work/dl/${repository#*/}.tgz" "https://codeload.github.com/$repository/tar.gz/$revision"
        mkdir -p "$work/games/$name/${repository#*/}.part"
        tar -xf "$work/dl/${repository#*/}.tgz" --strip-components=1 -C "$work/games/$name/${repository#*/}.part"
        mv "$work/games/$name/${repository#*/}.part" "$work/games/$name/${repository#*/}"
        rm "$work/dl/${repository#*/}.tgz"
    done <<<"$sets"
    echo "sets in $work/games" ;;
check-sets)
    failed=0
    while read -r name core endings frames strip; do
        FILTER="( -iname *.${endings//,/ -o -iname *.} ) -not -iname README.md"
        check_all "$core" "$work/games/$name" "$work/run/$name-$strip.list" --frames "$frames" --press 13 --strip "$strip" |
            tail -1 || failed=1
    done <<<"$runs"
    exit $failed ;;
count)
    [[ $# -ge 2 ]] || die "count CORE GAME [probe options]"
    count "$@" ;;
count-all)
    [[ $# -ge 3 ]] || die "count-all CORE DIR OUT.jsonl [probe options]"
    core=$1 dir=$2 out=$3
    shift 3
    set -f
    find "$dir" -type f ${FILTER:-} -print0 | sort -z |
        xargs -0 -P "$jobs" -I{} "$0" count "$core" {} "$@" >"$out.part" || true
    set +f
    mv "$out.part" "$out"
    echo "$out: $(grep -c '"name": "b ' "$out" || true) games, $(grep -c failed "$out" || true) failed" ;;
kit)
    [[ $# = 1 ]] || die "kit DIR"
    out=$1
    [[ -f $work/bin/arm64/core-race ]] || die "lab.sh tools arm64 first"
    for core in $cores; do
        [[ -f $work/cores/arm64/b/${core}_libretro.so ]] || die "lab.sh build $core arm64 first"
    done
    mkdir -p "$out/cores" "$out/games" "$work/frame-roms"
    cp "$work/bin/arm64/core-race" "$here/kit/race.sh" "$here/kit/KIT.md" "$out/"
    for core in $cores; do
        cp "$work/cores/arm64/b/${core}_libretro.so" "$out/cores/"
    done
    aarch64-linux-gnu-strip "$out/core-race" "$out"/cores/*.so
    python3 -B "$repo/tools/a53/frame_roms.py" "$work/frame-roms" >/dev/null
    for kind in gb md nes sfc gba; do
        cp "$work/frame-roms/Frame.$kind" "$out/games/"
    done
    (cd "$out" && sha256sum core-race race.sh cores/* games/* >SHA256SUMS)
    echo "kit in $out, from $(git -C "$repo" rev-parse --short HEAD)" ;;
*)
    sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
    exit 2 ;;
esac
