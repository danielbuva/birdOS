#!/bin/bash
# Every N64 game of a list with every renderer, on an Apple Mac in our own builder's container: no handheld, no
# network. The core file is the very one a build made. Pictures: tools/cloud/check-games.py.
#
#   bash tools/a53/gaming-trial/farm.sh          everything: look, core, mesa, play
#   bash tools/a53/gaming-trial/farm.sh look     only say what the SDK's volume holds (changes nothing)
#   ONLY='word|word' farm.sh play                only games with one of these words in the name
#
# apps   builds RetroArch and the other programs of tools/system/apps.sh from origin/main into birdlab-farm-apps.
# pairs  RetroArch's saves stopped before every file change: check-handover.py and check-pairs.py.
# core   builds only mupen64plus_next, from origin/main, into the volume birdlab-farm.
# mesa   builds the SDK's own Mesa source once more, to draw on the processor (softpipe), into the same volume.
# traced the same core with tools/cloud/n64-trace.patch, which writes down what each drawing command did.
# frozen the FROZEN games only, gln64 beside gliden64 and OLD, Harvest Moon with "gln64!", and Ogre Battle's film without a press.
# trace  GAME=word AT=300,600: those lists of drawing commands, into FARM/out/trace.
# play   all games of LIST with gln64, glide64, gliden64 and the OLD core; then those the core sends elsewhere by
#        its own list (LISTED) with gln64 all the same ("gln64!").
#
# SDK (the finished base of a build, maybe older than main's) is mounted read only at /work, where its paths point. Games are mounted one by one, read only. Pictures and
# tables stay in FARM, which Git ignores. What is done is not done again: remove FARM/state/NAME.ok to repeat a step.
# Never beside another container, except those in BESIDE. JOBS games at once: 6 GB hold about six.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$(git -C "$here" rev-parse --path-format=absolute --git-common-dir)/.." && pwd)
work=${WORK:-$repo/kernel/work}
FARM=${FARM:-$work/gaming-baseline/farm} INPUTS=${INPUTS:-$work/gaming-baseline/one/inputs}
SDK=${SDK:-birdlab-one} VOLUME=${VOLUME:-birdlab-farm} IMAGE=${IMAGE:-bird-source:2025.02.20}
LIST=${LIST:-$work/gaming-c/many/n64.txt} OLD=${OLD-$work/gaming-c/next4/n64-19/mupen64plus_next_libretro.so}
ROMS=${ROMS:-$work/gaming-c/many/roms:$work/gaming-baseline/games-in:$FARM/games}   # links are passed over: one may lead to another drive, and those are never mounted
LISTED=${LISTED:-Conker|Majora|Harvest Moon 64} BESIDE=${BESIDE:-keep18-hold}
FROZEN=${FROZEN:-"Ogre Battle|Yoshi|Kirby|Donkey Kong 64|Diddy Kong|GoldenEye|Paper Mario|Mario Party 3|Ridge Racer|Mario Tennis|Super Mario 64|Mario Kart 64|Majora|Banjo-Kazooie|F-Zero X|Smash"}
BEFORE=${BEFORE:-$work/gaming-baseline/one/out/cores/mupen64plus_next_libretro.so}   # the core a film once ended
JOBS=${JOBS:-6} MINUTES=${MINUTES:-2} EVERY=${EVERY:-6} ONLY=${ONLY:-} REF=${REF:-origin/main}
mkdir -p "$FARM"/{state,log,out}
say() { echo "$(date -u +%T) $*" | tee -a "$FARM/farm.log"; }
stop() { say "STOP: $*"; exit 1; }
idle() {
    local others
    others=$(docker ps --format '{{.Names}}' | grep -vxE "$BESIDE" || true)
    [ -z "$others" ] || stop "another container runs: $others"
    [ "$(sysctl -n kern.memorystatus_vm_pressure_level)" -le 2 ] || stop "the Mac is short of memory"
    [ "$(df -g "$FARM" | awk 'END {print $4}')" -ge 40 ] || stop "less than 40 GB free"
}
# NAME, more options of docker run, then -- and the command. Never a download, never a network.
box() {
    local name=$1 options=()
    shift
    while [ "$1" != -- ]; do options+=("$1"); shift; done
    shift
    docker run --rm --init --pull never --platform linux/arm64 --network none --memory 6000m --memory-swap 6000m ${CPUS:+--cpus "$CPUS"} \
        --label birdlab=gaming --name "birdlab-farm-$name" -v "$SDK:/work:ro" -e PYTHONDONTWRITEBYTECODE=1 \
        ${options[@]+"${options[@]}"} "$IMAGE" bash -ec "$@"
}
# The builder's user must be able to write into a new volume.
volume() {
    docker volume inspect "$1" >/dev/null 2>&1 && return
    docker volume create --label birdlab=gaming "$1" >/dev/null
    docker run --rm --pull never --network none --label birdlab=gaming --name birdlab-farm-own -u root \
        -v "$1:/farm" "$IMAGE" chown 1000:1000 /farm
}
step() { # NAME: runs do_NAME once, with a log
    local name=$1 begin
    [ ! -e "$FARM/state/$name.ok" ] || { say "$name: is there"; return 0; }
    idle; begin=$(date +%s); say "$name begins"
    # Not in an if or ||: that would switch set -e off inside.
    set +e; (set -e; "do_$name") >"$FARM/log/$name.log" 2>&1; local code=$?; set -e
    [ $code = 0 ] || { tail -15 "$FARM/log/$name.log"; stop "$name failed with $code after $(($(date +%s) - begin)) s: $FARM/log/$name.log"; }
    touch "$FARM/state/$name.ok"; say "$name done in $(($(date +%s) - begin)) s"
}
# main as it is when the first step is built; the later steps keep to that commit.
sources() {
    [ -d "$FARM/main" ] && { [ -e "$FARM/state/apps.ok" ] || [ -e "$FARM/state/core.ok" ]; } && return
    git -C "$repo" fetch -q origin main || stop "no main"
    [ ! -d "$FARM/main" ] || [ "$(cat "$FARM/commit")" != "$(git -C "$repo" rev-parse "$REF")" ] || return 0
    git -C "$repo" rev-parse "$REF" >"$FARM/commit"
    # A new folder, never into an older one: a file that main no longer has would stay.
    if [ -d "$FARM/main" ]; then mkdir -p "$FARM/before"; mv "$FARM/main" "$FARM/before/main-$(date -u +%Y%m%dT%H%M%S)"; fi
    mkdir "$FARM/main"
    git -C "$repo" archive "$(cat "$FARM/commit")" tools apps launcher kernel/rocknix LICENSE LICENSING.md | tar -xf - -C "$FARM/main"
    say "main is $(cut -c1-8 "$FARM/commit")"
}
do_look() {
    box look -- '
        cd /work/root/build; ls -d mesa3d-*
        for mesa in mesa3d-[0-9]*/; do
            echo "$mesa version $(cat "$mesa/VERSION")"
            ls -la "$mesa/buildroot-build/cross-compilation.conf" "$mesa/buildroot-build/build.ninja" || true
            cat "$mesa/.applied_patches_list" || true
            cat "$mesa/buildroot-build/cross-compilation.conf" || true
        done
        /work/root/host/bin/aarch64-birdos-linux-gnu-gcc --version | head -1
        /work/root/host/bin/meson --version || true
        ls -d /work/cores /work/root/target/usr/lib/ld-linux-aarch64.so.1; nproc; free -m'
}
inputs() { # every fixed source of the build but Buildroot, or the names given. SDK may be of an older Buildroot.
    local hash file url
    while read -r hash file url; do
        [ "$file" != buildroot.tar.xz ] || continue
        [ $# = 0 ] || [[ " $* " = *" $file "* ]] || continue
        echo "$hash  $INPUTS/$file" | shasum -a 256 -c -
    done <"$FARM/main/tools/system/sources"
}
do_apps() {
    local main=$FARM/main
    inputs
    # apps.sh makes its folder itself. Here it is a volume of its own, so it is there and must be empty.
    mkdir -p "$FARM/recipe"; cp -R "$main/tools/system/." "$FARM/recipe/"
    [ "$(grep -cx 'mkdir "$work"' "$FARM/recipe/apps.sh")" = 1 ]
    sed -i '' 's/^mkdir "$work"$/[ -z "$(ls -A "$work")" ]/' "$FARM/recipe/apps.sh"
    box apps -v "$VOLUME-apps:/work/apps" -v "$FARM/recipe:/recipe:ro" -v "$INPUTS:/inputs:ro" -v "$FARM/out:/out" \
        -v "$main/kernel/rocknix/stock-root:/bird:ro" -v "$main/kernel/rocknix:/integration:ro" \
        -v "$main/apps/achievements:/cheevos:ro" -e CHEEVOS=/cheevos -v "$main/apps/game-menu:/game-menu:ro" -e GAME_MENU=/game-menu \
        -v "$main/launcher/bird-label.h:/bird-label.h:ro" -e BIRD_LABEL=/bird-label.h -v "$main/tools/a53:/tools/a53:ro" \
        -v "$main/tools/retroarch:/tools/retroarch:ro" \
        -v "$main/launcher/bird-device-contract.h:/contract/bird-device-contract.h:ro" \
        -v "$main/launcher/bird-menu-dim.h:/contract/bird-menu-dim.h:ro" \
        -v "$main/launcher/bird-playlog.h:/contract/bird-playlog.h:ro" -- '
        find /work/apps -mindepth 1 -delete
        bash /recipe/apps.sh
        cp /work/apps/root/usr/bin/retroarch /out/retroarch; sha256sum /out/retroarch'
}
do_pairs() {
    # They stop the program before every change of a file, so everything they write to is in memory.
    box pairs -v "$VOLUME-apps:/work/apps:ro" -v "$FARM/main/tools/system:/recipe:ro" --tmpfs /run/bird:mode=1777 \
        --tmpfs /storage:mode=1777 -e CHECK_DISPOSABLE_RUN=1 -- '
        lib=/work/root/target/usr/lib
        run=("$lib/ld-linux-aarch64.so.1" --library-path "/work/apps/root/usr/lib:$lib:$lib/pulseaudio:/work/apps/sdk/usr/lib"
            --preload /tmp/stop.so /work/apps/root/usr/bin/retroarch)
        /work/root/host/bin/aarch64-birdos-linux-gnu-gcc -shared -fPIC -O1 -Wall -Werror /recipe/check-stop.c -o /tmp/stop.so -ldl
        failed=0
        for check in check-handover check-pairs; do
            echo "== $check"
            python3 -B "/recipe/$check.py" /tmp/stop.so /work/cores/core-gambatte/usr/lib/libretro/gambatte_libretro.so "${run[@]}" || failed=1
            echo "== $check failed so far: $failed"
        done
        exit $failed'
}
do_core() {
    inputs patches.tgz source.tgz info.tgz          # those cores.sh does not check itself
    # The SDK's strip, which also keeps the core with its symbols.
    cat >"$FARM/strip" <<'S'
#!/bin/sh
if [ "$1" = -o ] && [ $# = 3 ]; then case $2 in */usr/lib/libretro/*_libretro.so) mkdir -p /work/cores/symbols; cp "$3" "/work/cores/symbols/${2##*/}" ;; esac; fi
exec /work/root/host/aarch64-birdos-linux-gnu/bin/strip "$@"
S
    chmod 755 "$FARM/strip"
    # Patches of this branch that main does not have yet, after main's own.
    local recipe=$FARM/recipe-core extra name last
    rm -f "$recipe/cores.sh"; mkdir -p "$recipe"; cp -R "$FARM/main/tools/system/." "$recipe/"
    for extra in ${EXTRA:-}; do
        name=${extra##*/}
        [ ! -e "$FARM/main/tools/system/$name" ] || { echo "$name: main has it"; continue; }
        cp "$extra" "$recipe/$name"
        last=$(grep -n 'recipe_patch "$recipe/\(parallel\|n64\)-' "$recipe/cores.sh" | tail -1 | cut -d: -f1)
        sed -i '' "${last}a\\
            recipe_patch \"\$recipe/$name\" -p1 --fuzz=0
" "$recipe/cores.sh"
    done
    grep -n 'recipe/\(parallel\|n64\)-' "$recipe/cores.sh"
    box core -v "$VOLUME:/work/cores" -v "$FARM/strip:/work/root/host/bin/aarch64-birdos-linux-gnu-strip:ro" \
        -v "$recipe:/recipe:ro" -v "$FARM/main/tools/a53:/tools/a53:ro" -v "$INPUTS:/inputs:ro" \
        -v "$FARM/out:/out" -e "NAME=${1:-new}" -- '
        rm -rf /work/cores/core-mupen64plus-next
        bash /recipe/cores.sh mupen64plus_next
        cp /work/cores/core-mupen64plus-next/usr/lib/libretro/mupen64plus_next_libretro.so /out/$NAME.so
        cp /work/cores/symbols/mupen64plus_next_libretro.so /out/$NAME-symbols.so
        sha256sum /out/$NAME.so'
}
do_traced() { EXTRA="$FARM/main/tools/cloud/n64-trace.patch $here/n64-trace-more.patch" do_core trace; }
# WORD NAME, then what runs with $run (loader, program), /game and /cores in a container that can draw
draw() {
    local word=$1 name=$2 game folder found= folders; shift 2
    IFS=: read -ra folders <<<"$ROMS"
    game=$(grep -E -- "$word" "$LIST" | head -1); [ -n "$game" ] || stop "no game with $word"
    for folder in "${folders[@]}"; do [ ! -f "$folder/$game" ] || [ -L "$folder/$game" ] || { found=$folder/$game; break; }; done
    [ -n "$found" ] || stop "not on this Mac: $game"
    mkdir -p "$FARM/out/$name"
    box "$name" -v "$found:/game/${game##*/}:ro" -v "$VOLUME:/farm:ro" -v "$FARM/main/tools/cloud:/tools/cloud:ro" -v "$INPUTS:/inputs:ro" \
        -v "$FARM/out:/out" -v "$BEFORE:/before.so:ro" -v "$OLD:/old.so:ro" -e "OUT=/out/$name" -e "AT=${AT:-300,600}" -e "RUNS=${RUNS:-7200}" -e "STEP=${STEP:-360}" -- '
        export PATH=/work/root/host/bin:$PATH LIBGL_DRIVERS_PATH=/farm/mesa/usr/lib/dri LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
        mkdir /tmp/headers; tar -xf /inputs/source.tgz -C /tmp/headers --strip-components=3 --wildcards "*/libretro-common/include/*"
        aarch64-birdos-linux-gnu-gcc -O2 -I "$(dirname "$(find /tmp/headers -name libretro.h | head -1)")" /tools/cloud/frames.c -o /tmp/frames -lEGL -ldl
        lib=/work/root/target/usr/lib; run=("$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "/farm/mesa/usr/lib:$lib" /tmp/frames)
        game=(/game/*); '"$1"
}
do_film() { # 90 seconds from the start without a press: the core before must stop, the new one and 19's must not
    draw "Ogre Battle" film '
        for core in new before old; do
            mkdir -p "$OUT/$core"; at=0; "${run[@]}" "$([ $core = new ] && echo /out/new.so || echo /$core.so)" "$game" "$OUT/$core" 5400 120 parallel-n64-screensize=320x240 >"$OUT/$core.log" 2>&1 || at=$?
            echo "$core ended with $at, $(ls "$OUT/$core" | grep -c ppm) pictures"
        done'
}
do_trace() {
    local name=trace-${GAME//[^A-Za-z0-9]/}
    draw "$GAME" "$name" '
        export GLN64_TRACE=$OUT GLN64_TRACE_AT=$AT
        keys=$(python3 -B -c "import sys; sys.path.insert(0, \"/tools/cloud\"); import importlib; print(importlib.import_module(\"check-games\").presses($RUNS))")
        "${run[@]}" /out/trace.so "$game" "$OUT" $RUNS $STEP "press=$keys" parallel-n64-screensize=320x240 | tail -3; ls -la "$OUT"'
}
do_frozen() {
    compare frozen gln64,gliden64 "$FROZEN" yes; compare harvest 'gln64!,gliden64' 'Harvest Moon 64' yes; do_film
}
do_mesa() {
    box mesa -v "$VOLUME:/farm" -- '
        export PATH=/work/root/host/bin:$PATH
        shopt -s nullglob; trees=(/work/root/build/mesa3d-[0-9]*/)
        [ ${#trees[@]} = 1 ] || { echo "one Mesa source expected: ${trees[*]}"; exit 1; }
        mesa=${trees[0]%/}; cross=$mesa/buildroot-build/cross-compilation.conf
        [ -f "$mesa/meson.build" ] && [ -f "$cross" ] || { echo "$mesa: no source or no cross file"; exit 1; }
        rm -rf /farm/mesa-build /farm/mesa
        meson setup /farm/mesa-build "$mesa" --cross-file "$cross" --prefix=/usr --libdir=lib --buildtype=release \
            -Dplatforms= -Dgallium-drivers=swrast -Dvulkan-drivers= -Dglx=disabled -Dllvm=disabled -Degl=enabled \
            -Dgbm=disabled -Dgles1=disabled -Dgles2=enabled -Dopengl=true -Dglvnd=false -Dtools= \
            -Dgallium-va=disabled -Dgallium-vdpau=disabled -Dgallium-xa=disabled -Dshared-glapi=enabled \
            -Dvideo-codecs= -Dzstd=disabled
        ninja -C /farm/mesa-build -j4
        DESTDIR=/farm/mesa ninja -C /farm/mesa-build install
        ls -la /farm/mesa/usr/lib /farm/mesa/usr/lib/dri; test -e /farm/mesa/usr/lib/dri/swrast_dri.so'
}
# OUT RENDERERS WORD: the games of LIST whose name has WORD (an expression), and OLD beside them if it is named.
compare() {
    local out=$1 renderers=$2 word=$3 with_old=$4 game folder mounts=() count=0 found folders
    IFS=: read -ra folders <<<"$ROMS"
    while read -r game; do
        [ -n "$game" ] && grep -qE -- "$word" <<<"$game" && grep -qiE -- "$ONLY" <<<"$game" || continue
        found=
        for folder in "${folders[@]}"; do [ ! -f "$folder/$game" ] || [ -L "$folder/$game" ] || { found=$folder/$game; break; }; done
        [ -n "$found" ] || { echo "not on this Mac: $game"; continue; }
        mounts+=(-v "$found:/games/${game##*/}:ro"); count=$((count + 1))
    done <"$LIST"
    [ $count -gt 0 ] || { echo "no game"; return 1; }
    echo "$count games"; mkdir -p "$FARM/out/$out"
    if [ "$with_old" = yes ] && [ -f "$OLD" ]; then mounts+=(-v "$OLD:/old.so:ro"); fi
    box play "${mounts[@]}" -v "$VOLUME:/farm:ro" -v "$FARM/main/tools/cloud:/tools/cloud:ro" -v "$INPUTS:/inputs:ro" \
        -v "$FARM/out:/out" -e "OUT=$out" -e "RENDERERS=$renderers" -e "JOBS=$JOBS" -e "MINUTES=$MINUTES" -e "EVERY=$EVERY" -- '
        export PATH=/work/root/host/bin:$PATH CC=aarch64-birdos-linux-gnu-gcc
        export LIBGL_DRIVERS_PATH=/farm/mesa/usr/lib/dri LIBGL_ALWAYS_SOFTWARE=1
        mkdir /tmp/headers; tar -xf /inputs/source.tgz -C /tmp/headers --strip-components=3 --wildcards "*/libretro-common/include/*"
        find /tmp/headers -name libretro.h | head -1
        lib=/work/root/target/usr/lib; old=(); [ ! -e /old.so ] || old=(--old /old.so)
        python3 -B /tools/cloud/check-games.py /out/new.so /games "/out/$OUT" --system n64 \
            --headers "$(dirname "$(find /tmp/headers -name libretro.h | head -1)")" --renderers "$RENDERERS" "${old[@]}" \
            --minutes "$MINUTES" --every "$EVERY" --jobs "$JOBS" \
            --with "$lib/ld-linux-aarch64.so.1 --inhibit-cache --library-path /farm/mesa/usr/lib:$lib" \
            parallel-n64-screensize=320x240'
}
do_play() { compare all gln64,glide64,gliden64 . yes; }
do_listed() { compare listed 'gln64!,glide64,gliden64' "$LISTED" no; }

case ${1:-all} in
    look) idle; do_look ;;
    apps|pairs) idle; volume "$VOLUME-apps"; sources; step "$1" ;;
    core|mesa|traced|frozen) idle; volume "$VOLUME"; sources; step "$1" ;;
    trace|film) idle; sources; "do_$1" ;;
    play) sources; for name in core mesa; do [ -e "$FARM/state/$name.ok" ] || stop "first: farm.sh $name"; done
        # A part of the games is a trial of its own: it says nothing about the whole and is never "done".
        if [ -n "$ONLY" ]; then idle; compare "only-${ONLY//[^A-Za-z0-9]/}" "${RENDERERS:-gln64!,glide64,gliden64}" . yes; exit; fi
        step play; step listed ;;
    all) [ -z "$ONLY" ] || stop "ONLY is for play"; idle; volume "$VOLUME"; volume "$VOLUME-apps"; sources; step look
        step core; step mesa; step play; step listed; step apps; step pairs
        say "tables: $FARM/out/all/games.tsv and $FARM/out/listed/games.tsv, a picture of each game beside them" ;;
    *) sed -n '2,18p' "$0"; exit 2 ;;
esac
