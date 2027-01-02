#!/bin/bash
# Private artifacts only. No release tooling or device mounts.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
inputs=${BIRD_SOURCE_DIR:-$repo/kernel/work/composition}
image=bird-source:2025.02.21
volume=${BIRD_SOURCE_VOLUME:-bird-source-2025.02.21}
cmd=${1:-}
[[ $volume =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]+$ ]] || exit 2
selected=false
if [[ $cmd = fetch-selected-cores || $cmd = selected-cores ]]; then
    [[ $# = 2 ]] || exit 2
    owners=$(python3 -B "$here/release_inputs.py" "$2" --core-owners)
    # No arguments to the legacy recipe means *all* cores.
    [[ -n $owners ]] || exit 0
    read -r -a ids <<< "$owners"
    selected=true
    if [[ $cmd = fetch-selected-cores ]]; then cmd=fetch-cores; else cmd=cores; fi
    set -- "$cmd" "${ids[@]}"
fi
case "$cmd" in
    stage-selected-cores)
        [[ $# = 5 ]] || exit 2
        exec python3 -B "$here/packs.py" --stage-selected-cores "${@:2}" ;;
    release-inputs)
        exec python3 -B "$here/release_inputs.py" "${@:2}" ;;
    check-selection|compose-selection)
        exec python3 -B "$here/packs.py" "--$cmd" "${@:2}" ;;
    boot-test)
        if [[ $# = 2 && -f "$2/deploy-manifest.tsv" ]]; then
            fixture=$(cd "$2" && pwd)
        elif [[ $# != 1 ]]; then exit 2; fi
        case "${BIRD_PROFILE:-console-full}" in console-full|console-multilib) ;; *) exit 2 ;; esac ;;
    native-update-test|native-boot-test)
        [[ $# -le 2 && ${BIRD_HDMI:-off} = off ]] || exit 2
        native_plan=
        if [[ $# = 2 ]]; then
            native_plan=$2
            if [[ $native_plan != /* ]]; then native_plan=$PWD/$native_plan; fi
            python3 -B - "$repo/kernel/rocknix/provision" "$native_plan" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
import selection
if selection.read(Path(sys.argv[2]))["profile"] != "native":
    raise SystemExit("expected a native selection")
PY
            set -- "$cmd"
        fi ;;
    update-test|multilib-update-test)
        [[ ${BIRD_HDMI:-off} = off ]] || exit 2
        prefix=
        if [[ $cmd = multilib-update-test && $# = 4 && $2 = --spare ]]; then
            prefix=$3
            output=$4
            if [[ $prefix != /* ]]; then prefix=$PWD/$prefix; fi
            if [[ $output != /* ]]; then output=$PWD/$output; fi
            [[ -f $prefix && ! -L $prefix && ! -e $output && ! -L $output ]] || exit 2
            set -- "$cmd"
        elif [[ $# != 1 ]]; then exit 2; fi ;;
    fetch-armhf) [[ $# = 1 ]] || exit 2; mkdir -p "$inputs/providers" ;;
    select-packs) [[ $# -ge 2 ]] || exit 2 ;;
    cores|fetch-cores)
        for core in "${@:2}"; do
            [[ $core =~ ^[a-z0-9_]+$ ]] && grep -q " $core .* \. " "$here/cores.lock" || exit 2
        done ;;
    *) [[ $# = 1 ]] || exit 2 ;;
esac
case "$cmd" in
    fetch-seed) mkdir -p "$inputs" ;;
    check-seed) exec python3 -B "$repo/kernel/rocknix/tests/test-storage-seed.py" --sources "$inputs" ;;
    fetch|fetch-cores) mkdir -p "$inputs/core" ;;
    fetch-native-apps|fetch-providers|fetch-reader|fetch-dsperate) mkdir -p "$inputs/providers" ;;
    fetch-armhf|armhf|apps-armhf) volume=$volume-armhf ;;
    native-apps|providers|port-libs|reader|dsperate|select-packs) ;;
    fetch-boot) mkdir -p "$inputs/boot" ;;
    check|base|apps|clients|system|system-test|system-native|system-native-test|system-full|system-full-test|system-multilib|system-multilib-test|system-packs|system-packs-test|cores|saves|kernel|firmware|start|early|update-test|multilib-update-test|native-update-test|native-boot-test|boot-test) ;;
    *) echo "usage: build.sh release-inputs PLAN|check-selection PLAN|compose-selection PLAN [NAME]|fetch-seed|check-seed|fetch|check|base|fetch-armhf|armhf|apps-armhf|fetch-native-apps|native-apps|fetch-providers|providers|port-libs|fetch-reader|reader|fetch-dsperate|dsperate|apps|clients|system|system-test|system-native|system-native-test|system-full|system-full-test|system-multilib|system-multilib-test|system-packs|system-packs-test|select-packs NAME [OPTION ...]|fetch-cores|cores [id ...]|saves|fetch-boot|kernel|firmware|start|early|update-test|multilib-update-test [--spare PREFIX OUTPUT]|native-update-test [PLAN]|native-boot-test [PLAN]|boot-test [FIXTURE]" >&2; exit 2 ;;
esac
[[ -d $inputs ]] || { echo "no downloaded sources in $inputs: run 'tools/system/build.sh fetch' first" >&2; exit 1; }
cd "$inputs"
archive() {
    local hash=$1 file=$2 url=$3
    # An older download of the same name (a core's name has no version) is replaced
    # once the right one is here. Any other step stops at it.
    if [[ $cmd = fetch* ]] && ! { [[ -e $file ]] && echo "$hash  $file" | shasum -a 256 -c --status -; }; then
        curl --proto '=https' -fsSL --retry 3 "$url" -o "$file.part"
        echo "$hash  $file.part" | shasum -a 256 -c -
        mv "$file.part" "$file"
    fi
    [[ -e $file ]] || { echo "$inputs/$file is not downloaded yet: run the fetch stages first (docs/BUILDING.md)" >&2; exit 1; }
    echo "$hash  $file" | shasum -a 256 -c -
}
if [[ $cmd = fetch-seed ]]; then
    while read -r hash file url; do
        case $file in
            patches.tgz|hotkey.tgz|hiscore.dat) archive "$hash" "$file" "$url" ;;
        esac
    done <"$here/sources"
    exit 0
fi
if [[ $selected = true ]]; then
    # compose.sh fingerprints Buildroot; cores.sh consumes the other three.
    # The SDK volume and its separately verified Buildroot cache are still required.
    extra=
    # ONScripter's libraries are one archive of its own.
    [[ " ${*:2} " != *" onscripter "* ]] || extra=onscripter-deps.tar.xz
    for needed in buildroot.tar.xz patches.tgz source.tgz info.tgz $extra; do
        row=$(awk -v file="$needed" '$2 == file {print; n++} END {if (n != 1) exit 1}' "$here/sources")
        read -r hash file url <<< "$row"
        archive "$hash" "$file" "$url"
    done
fi
if [[ $cmd = fetch-cores ]]; then
    while read -r hash owner package path repo_name revision; do
        if [[ $# -gt 1 && " ${*:2} " != *" $owner "* ]]; then continue; fi
        file=core/$owner.tgz
        if [[ $path != . ]]; then file="core/$owner-${path##*/}.tgz"; fi
        archive "$hash" "$file" "https://codeload.github.com/$repo_name/tar.gz/$revision"
    done <"$here/cores.lock"
    # ONScripter's libraries are a source of their own, not a core.
    if [[ $# = 1 || " ${*:2} " = *" onscripter "* ]]; then
        read -r hash file url <<< "$(awk '$2 == "onscripter-deps.tar.xz"' "$here/sources")"
        archive "$hash" "$file" "$url"
    fi
    exit 0
fi
# These download-only stages verify their own locks below and exit before
# building. They do not consume the common SDK/assets; the build stages do.
if [[ $selected = false && $cmd != fetch-reader && $cmd != fetch-dsperate ]]; then
    while read -r hash file url; do archive "$hash" "$file" "$url"; done <"$here/sources"
fi
[[ $cmd != check ]] || exit 0
# The x86 files that replace Box64's and Box86's own (x86.tsv).
case $cmd in
    fetch-providers|providers|fetch-armhf|apps-armhf)
        mkdir -p x86
        while read -r hash file url; do archive "$hash" "x86/$file" "$url"; done < <(grep -v '^#' "$here/x86.lock") ;;
esac
case $cmd in
    fetch-armhf|apps-armhf)
        while read -r hash file url; do archive "$hash" "$file" "$url"; done <"$here/armhf.sources"
        # PortMaster's helpers are built for both ABIs from the providers' pins (portmaster-tools.sh).
        mkdir -p providers
        while read -r hash file url; do archive "$hash" "providers/$file" "$url"; done < <(grep ' gptokeyb2\?\.tgz ' "$here/providers.sources") ;;
    fetch-native-apps|native-apps|fetch-providers|providers|fetch-reader|reader|fetch-dsperate|dsperate)
        list=${cmd#fetch-}
        if [[ $list == native-apps ]]; then list=providers; fi
        lock=$here/$list.sources
        if [[ $list == dsperate ]]; then lock=$repo/tools/dsperate/source.lock; fi
        while read -r hash file url; do
            if [[ $cmd == *native-apps ]]; then
                case "$file" in
                    ppsspp-*|openbor.tgz|oga.tgz) ;;
                    *) continue ;;
                esac
            fi
            archive "$hash" "providers/$file" "$url"
        done < <(grep -v '^#' "$lock")
        # The license texts of the old port libraries (compat.tsv). Their
        # full sources are fetched by source-bundle.py.
        if [[ $list == providers && $cmd != *native-apps ]]; then
            mkdir -p providers/compat
            while read -r hash file url; do
                case "$file" in
                    *.debian.tar.*|*.diff.gz|libogg_*.tar.gz|libxml2-*) archive "$hash" "providers/compat/$file" "$url" ;;
                esac
            done < <(grep -v '^#' "$here/compat.lock")
        fi
        if [[ $cmd = fetch-reader || $cmd = fetch-dsperate ]]; then exit 0; fi ;;
esac
case "$cmd" in
    fetch-boot|kernel|firmware|start|early|update-test|multilib-update-test|native-update-test|native-boot-test|boot-test|system|system-test|system-native|system-native-test|system-full|system-full-test|system-multilib|system-multilib-test|system-packs|system-packs-test)
        while read -r hash file url; do
            # Existing boot-test volumes already carry their linked archive.
            case "$file" in
                musl-*) [[ $cmd = fetch-boot || $cmd = early || $cmd = system* ]] || continue ;;
                fortify-headers-*) [[ $cmd = fetch-boot || $cmd = early ]] || continue ;;
            esac
            archive "$hash" "boot/$file" "$url"
        done <"$here/boot.sources"
        if [[ $cmd != system && $cmd != system-native && $cmd != system-full && $cmd != system-packs && $cmd != system-multilib ]]; then image=bird-source-boot:2025.02.21; fi
        if [[ $cmd = fetch-boot ]]; then
            docker build --platform linux/arm64 -f "$here/Boot.Dockerfile" -t "$image" "$here"
            exit
        fi ;;
esac
extra=()
# Mount the selected panel for programs that draw on it. The kernel also
# needs the selected input contract for the built-in gamepad.
if [[ -n ${BIRD_DEVICE:-} ]]; then
    [[ $BIRD_DEVICE =~ ^(rg35xxsp|rg35xxh|rgcubexx|rg28xx)$ ]] || { echo "Unknown device: $BIRD_DEVICE" >&2; exit 2; }
    # START wakes the panel before Linux, and has tables for the SP's only: U-Boot starts the others.
    [[ $BIRD_DEVICE = rg35xxsp || $cmd != start ]] || { echo "No START for $BIRD_DEVICE yet (devices/README.md)" >&2; exit 2; }
    # One volume holds one handheld's parts: a release's volume never takes another's, and
    # release.sh refuses the mark left here.
    docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work" "$image" \
        bash -ec '[[ ! -s /work/built/base ]] || exit 3; mkdir -p /work/built; echo "$1" >/work/built/device' mark "$BIRD_DEVICE" || {
        echo "$volume holds a release's parts, or could not be read: give $BIRD_DEVICE its own volume" >&2; exit 2; }
    case "$cmd" in
        kernel|start|boot-test|saves) extra+=(-e "BIRD_DEVICE=$BIRD_DEVICE") ;;
        apps|dsperate|providers|native-apps|system|system-native|system-full|system-multilib|system-packs)
            extra+=(-v "$repo/devices/$BIRD_DEVICE/bird-device-contract.h:/contract/panel.h:ro") ;;
        *) echo "BIRD_DEVICE is not supported for $cmd" >&2; exit 2 ;;
    esac
fi
if [[ -n ${BIRD_ALPHA_PARTS:-} ]]; then
    if [[ $cmd != system-multilib || $BIRD_ALPHA_PARTS != 1 || -n ${BIRD_IMAGE_SUFFIX:-} ]]; then
        echo "BIRD_ALPHA_PARTS=1 requires system-multilib without a suffix" >&2
        exit 2
    fi
    alpha_release=$(python3 -B "$here/version.py")
    extra+=(-e BIRD_ALPHA_PARTS=1 -e "BIRD_ALPHA_RELEASE=$alpha_release")
fi
case "$cmd" in
    saves) extra+=(--tmpfs /run/bird:mode=1777 --tmpfs /storage:mode=1777 -e CHECK_DISPOSABLE_RUN=1) ;;
    # check-psp leaves a game's state there, as a closing PPSSPP does.
    providers|native-apps) extra+=(--tmpfs /run/bird:mode=1777) ;;
    dsperate) extra+=(-v "$repo/tools/dsperate:/dsperate:ro") ;;
    # release.sh's keys, for cores.sh to put beside each emulator.
    cores) extra+=(-e "BIRD_CORE_KEYS=${BIRD_CORE_KEYS:-}") ;;
esac
# n64-ready.sh runs the Nintendo 64 emulator, which keeps its lists there.
case "$cmd" in system|system-native|system-full|system-multilib|system-packs) extra+=(--tmpfs /storage:mode=1777) ;; esac
case "$cmd" in
    kernel|apps|apps-armhf|system|system-native|system-full|system-multilib|system-packs)
        contract="$repo/launcher/bird-device-contract.h"
        python3 -B "$repo/generate-device-contract.py" "$repo/bird-device-contract.tsv" "$contract" --check
        if [[ $cmd = kernel && -n ${BIRD_DEVICE:-} ]]; then
            python3 -B "$repo/tools/device/screen.py" --check "$BIRD_DEVICE"
            contract="$repo/devices/$BIRD_DEVICE/bird-device-contract.h"
        fi
        extra+=(-v "$contract:/contract/bird-device-contract.h:ro"
                -v "$repo/launcher/bird-menu-dim.h:/contract/bird-menu-dim.h:ro"
                -v "$repo/launcher/bird-playlog.h:/contract/bird-playlog.h:ro"
                -v "$repo/launcher/bird-straight-word.h:/contract/bird-straight-word.h:ro"
                -v "$repo/launcher/bird-charger-start.h:/contract/bird-charger-start.h:ro")
        # The app store draws with the app kit (docs/APPS.md), and so does
        # bird-playlimit, which counts with the playtime app's code.
        extra+=(-v "$repo/apps/kit:/kit/apps/kit:ro" -v "$repo/launcher:/kit/launcher:ro"
                -v "$repo/apps/playtime:/kit/apps/playtime:ro" -v "$repo/apps/game-menu:/kit/apps/game-menu:ro"
                -v "$repo/apps/guide:/kit/apps/guide:ro" -v "$repo/apps/notes:/kit/apps/notes:ro"
                -v "$repo/tools/phone:/kit/tools/phone:ro" -v "$repo/apps/scraper:/kit/apps/scraper:ro"
                -v "$repo/tools/music:/kit/tools/music:ro"
                -v "$repo/apps/player:/kit/apps/player:ro" -v "$repo/apps/patches:/kit/apps/patches:ro"
                -v "$repo/bird-patch.py:/kit/bird-patch.py:ro")
        # The welcome of a new card, with the two headers it takes from elsewhere.
        extra+=(-v "$repo/apps/welcome:/kit/apps/welcome:ro"
                -v "$repo/tools/system/language-names.generated.h:/kit/tools/system/language-names.generated.h:ro")
        # Tools > Import saves: plain Python files, nothing compiled.
        for name in import_os_saves.py import_screen.py other_saves.py other_lists.py relocate.py; do
            extra+=(-v "$repo/kernel/rocknix/provision/$name:/import/$name:ro")
        done
        # Wi-Fi for a job and the phone form (docs/TRANSFER.md).
        extra+=(-v "$repo/tools/phone:/phone:ro") ;;
esac
if [[ ${BIRD_LANGUAGES:-all} != all ]]; then
    case "$cmd" in
        system-native|system-full|system-multilib)
            extra+=(-e "BIRD_LANGUAGES=$BIRD_LANGUAGES")
            if [[ -n ${BIRD_IMAGE_SUFFIX:-} ]]; then
                [[ $BIRD_IMAGE_SUFFIX =~ ^[a-z][a-z0-9]{0,15}$ ]] || exit 2
                extra+=(-e "BIRD_IMAGE_SUFFIX=$BIRD_IMAGE_SUFFIX")
            fi ;;
        *) echo "Set BIRD_LANGUAGES only when composing native, full or multilib" >&2; exit 2 ;;
    esac
fi
if [[ $cmd = system-packs || $cmd = select-packs ]]; then
    extra+=(-v "$repo/site/catalog.json:/project/site/catalog.json:ro"
           -v "$repo/kernel/rocknix/provision:/project/kernel/rocknix/provision:ro"
           -v "$here:/project/tools/system:ro")
    if [[ $cmd = select-packs ]]; then
        docker volume inspect "$volume" >/dev/null
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work" \
            "${extra[@]}" "$image" bash -ec 'export PATH=/work/root/host/bin:$PATH
                exec python3 -B /project/tools/system/packs.py "$@"' select "${@:2}"
        exit
    fi
fi
# The providers stage puts the 32-bit programs of apps-armhf into PortMaster's zip.
if [[ $cmd = system-multilib* || $cmd = providers ]]; then
    docker volume inspect "$volume-armhf" >/dev/null
    extra+=(-v "$volume-armhf:/armhf:ro")
fi
# The host can see both tar end blocks before Docker forwards the last
# zero padding. Read these private streams to EOF. Keep pipefail for a
# real producer failure or incomplete member.
extract_guest() {
    tar --ignore-zeros -xf - -C "$guest"
}
# bird-init is PID 1. The guest binds a copy built with one more table row,
# the check, over the image's; everything else is the shipped table.
init_check() {
    docker run --rm --network none --platform linux/arm64 --pull never -v "$volume:/work:ro" \
        -v "$here:/recipe:ro" -v "$repo/launcher/bird-charger-start.h:/contract/bird-charger-start.h:ro" \
        "$image" bash -ec '
            source /recipe/alone.sh
            alone -O2 -I/contract -DBIRD_INIT_CHECK="\"/run/bird/check\"" -o /tmp/probe /recipe/bird-init.c
            cat /tmp/probe' >"$guest/bird-init-check"
}
if [[ $cmd = system*-test ]]; then
    profile=console
    check=("$here/check-system.py")
    members=(SYSTEM STORAGE)
    if [[ $cmd = system-packs-test ]]; then
        profile=console-packs
        check+=(--packs)
        members+=(-C lab selection route.sh)
    fi
    provider_dir=providers
    if [[ $cmd = system-native-test ]]; then
        profile=console-native
        provider_dir=native-apps
        check+=(--providers --native)
    fi
    if [[ $cmd = system-full-test ]]; then profile=console-full; check+=(--providers); fi
    if [[ $cmd = system-multilib-test ]]; then profile=console-multilib; check+=(--providers --multilib); fi
    guest=$(mktemp -d)
    trap 'rm -rf "$guest"' EXIT
    docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
        ${extra[@]+"${extra[@]}"} "$image" tar cf - -C /work/boot linux/Image early/base.cpio.gz \
            -C "/work/$profile" "${members[@]}" |
        extract_guest
    if [[ $cmd = system-packs-test ]]; then
        # Supply the original pair before either guest has mounted its copy.
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" /work/root/host/bin/unsquashfs -cat \
            /work/console-packs/lab/selection/packs/core-gambatte.birdpack pack.tsv >"$guest/check-pack.tsv"
    fi
    init_check
    if [[ $cmd = system-native-test || $cmd = system-full-test || $cmd = system-multilib-test ]]; then
        # Use the exact headers, feature defines and static libraries from
        # the provider build. Keep the probe out of SYSTEM and the SDK.
        docker run --rm --network none --platform linux/arm64 --pull never -v "$volume:/work:ro" \
            -v "$here:/recipe:ro" -e "provider_dir=$provider_dir" "$image" bash -ec '
                cd "/work/$provider_dir/ppsspp/build"
                sed -n "/I18n.cpp.o:/,+4p" build.ninja |
                    grep -E "^  (FLAGS|DEFINES|INCLUDES) =" | cut -d= -f2- >/tmp/flags
                /work/root/host/bin/aarch64-linux-g++ @/tmp/flags /recipe/check-ppsspp.cpp \
                    -o /tmp/probe -s -Llib -Wl,--start-group -lCommon -lcityhash \
                    -lxxhash -llibzip -lz -Wl,--end-group -ldl -lpthread
                cat /tmp/probe' >"$guest/check-ppsspp"
        # release.sh runs it again, on the signed parts build.
        [[ -z ${BIRD_PPSSPP_PROBE:-} ]] || cp "$guest/check-ppsspp" "$BIRD_PPSSPP_PROBE"
    fi
    if [[ $cmd = system-native-test || $cmd = system-multilib-test ]]; then
        docker run --rm --network none --platform linux/arm64 --pull never -v "$volume:/work:ro" \
            -v "$here:/recipe:ro" "$image" bash -ec '
                /work/root/host/bin/aarch64-birdos-linux-gnu-gcc -mcpu=cortex-a53 -Os -std=gnu11 \
                    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
                    -Wl,--wrap=pa_context_set_sink_volume_by_index \
                    -o /tmp/probe /recipe/bird-gain.c /recipe/check-gain.c -lpulse
                cat /tmp/probe' >"$guest/check-gain"
    fi
    if [[ $cmd = system-multilib-test ]]; then
        for bits in 64 32; do
            sdk=$volume
            if [[ $bits = 32 ]]; then sdk=$volume-armhf; fi
            docker run --rm --network none --platform linux/arm64 --pull never -v "$sdk:/work:ro" \
                -v "$here:/recipe:ro" "$image" bash -ec '
                    /work/root/host/bin/*birdos-linux*-gcc -Os -std=gnu11 -Wall -Wextra -Werror \
                        -s -fpie -pie -Wl,-z,relro,-z,now -o /tmp/probe /recipe/check-compose.c -lxkbcommon
                    cat /tmp/probe' >"$guest/check-compose$bits"
        done
    fi
    python3 -B "${check[@]}" "$guest"
    python3 -B "${check[@]}" "$guest" --overrides
    if [[ $cmd = system-multilib-test ]]; then python3 -B "${check[@]}" "$guest" --fresh; fi
    exit 0
fi
if [[ $cmd = boot-test || $cmd = update-test || $cmd = multilib-update-test || $cmd = native-update-test || $cmd = native-boot-test ]]; then
    if [[ -n ${BIRD_GUEST_DIR:-} ]]; then
        # release.sh signs a build from the tree these checks used.
        guest=$BIRD_GUEST_DIR
        mkdir "$guest"
    else
        guest=$(mktemp -d)
        trap 'rm -rf "$guest"' EXIT
    fi
    docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
        "$image" bash -ec 'cd /work
        tar cf - -C root init.template -C /work/root/target usr/bin/busybox usr/lib/{ld-linux-aarch64.so.1,libc.so.6,libm.so.6,libresolv.so.2} \
            -C /work/boot firmware linux/{Image,Image.lz4,Image.zst,config,modules.builtin,rocknix-singleadc-joypad.c,sun50i-h700-anbernic-rg34xx-sp.dtb} early/{busybox,base.cpio.gz} \
                $(cd boot; ls -d linux/names || true)' |
        extract_guest
    if grep -q '^PANEL2 = [12]' "$here/card.py"; then
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" tar cf - -C /work/boot linux/sun50i-h700-{anbernic-rg34xx-sp-v2-panel,bird-rg-sp}.dtb | extract_guest
    fi
    if grep -q '^START = 1' "$here/card.py" && [[ ${BIRD_DEVICE:-rg35xxsp} = rg35xxsp ]]; then
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" tar cf - -C /work/boot start/START | extract_guest
    fi
    if [[ -n ${BIRD_DEVICE:-} ]]; then
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" tar cf - -C /work/boot "linux/sun50i-h700-anbernic-$(case $BIRD_DEVICE in rg35xxh) echo rg35xx-h ;;
                rgcubexx) echo rgcubexx ;; rg28xx) echo rg28xx ;; *) echo rg35xx-sp-v2-panel ;; esac).dtb" | extract_guest
    fi
    init_check
    if [[ $# = 1 ]]; then
        profile=console-full
        if [[ $cmd = boot-test ]]; then profile=${BIRD_PROFILE:-console-full}; fi
        if [[ $cmd = native-boot-test ]]; then profile=console-native; fi
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" tar cf - -C /work "$profile/SYSTEM" "$profile/STORAGE" \
                -C apps/root/usr/bin bird-kiosk | extract_guest
        fixture=$guest/fixture
        release=source-test
    else
        release=$(awk -F '\t' '$1 == "release" {print $2}' "$fixture/deploy-manifest.tsv")
    fi
    [[ -n $release ]] || exit 1
    BIRD_RELEASE_ID="$release" sh "$repo/kernel/rocknix/build-stock-root-early-initramfs.sh" --source-overlay "$guest"
    if [[ $# = 1 ]]; then python3 -B "$here/card.py" "$guest" "${BIRD_HDMI:-off}" "$profile"; fi
    if [[ $cmd = native-boot-test || $cmd = native-update-test ]]; then
        set -- "$guest" --native-boot
        if [[ $cmd = native-update-test ]]; then
            docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
                "$image" tar cf - -C /work console-native/SYSTEM | extract_guest
            set -- "$guest" --native
        fi
        if [[ -n $native_plan ]]; then
            # Independently identify each provider at its build origin. Never
            # construct this receipt from a staged tree or a downloaded ZIP.
            docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
                "$image" bash -euc '
                cd /work
                export LC_ALL=C
                mkdir /tmp/console-native
                sha256sum apps/root/usr/bin/{retroarch,mpv,bird-kiosk} apps/root/usr/lib/libretroarch-media.so \
                    cores/core-*/usr/lib/libretro/*_libretro.{so,info} \
                    native-apps/root/usr/bin/{ppsspp,OpenBOR,oga_controls,control-gen,gptokeyb,list-guid,start_ppsspp.sh,start_OpenBOR.sh} \
                    native-apps/root/usr/lib/inputfilter.so native-apps/root/usr/config/ppsspp/assets/lang/*.ini \
                    reader/root/usr/lib/koreader/luajit >/tmp/console-native/provider-inputs.sha256
                tar cf - console-native/{manifest.sha256,languages} -C /tmp console-native/provider-inputs.sha256' |
                extract_guest
            set -- "$@" --selection "$native_plan"
        fi
        python3 -B "$here/updates.py" "$@"
        exit 0
    fi
    if [[ $cmd = multilib-update-test ]]; then
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" bash -ec 'grep -qx all /work/console-multilib/languages
                tar cf - -C /work console-multilib/SYSTEM console-multilib-regional/{SYSTEM,languages} console-packs/{SYSTEM,packs,lab/route.sh}' |
            extract_guest
        # Packs carry their release. Make the same providers for later ones.
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            -v "$repo/site/catalog.json:/project/site/catalog.json:ro" -v "$here:/project/tools/system:ro" \
            -v "$repo/kernel/rocknix/provision:/project/kernel/rocknix/provision:ro" \
            -v "$repo/configurator/build-packs.py:/project/configurator/build-packs.py:ro" \
            -v "$repo/configurator/build-catalog.py:/project/configurator/build-catalog.py:ro" \
            -v "$repo/generate-portmaster-provider-manifest.py:/project/generate-portmaster-provider-manifest.py:ro" \
            "$image" bash -ec 'export PATH=/work/root/host/bin:$PATH
                python3 -B /project/tools/system/profile_updates.py --selections /tmp/selections >&2
                tar cf - -C /tmp selections' | extract_guest
        set -- "$guest"
        if [[ -n ${prefix:-} ]]; then set -- "$@" --spare "$prefix" "$output"; fi
        python3 -B "$here/profile_updates.py" "$@"
        exit 0
    fi
    if [[ $cmd = update-test ]]; then
        docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
            "$image" tar cf - -C /work console-packs/SYSTEM console-packs/lab | extract_guest
        python3 -B "$here/updates.py" "$guest"
        exit 0
    fi
    for ram in 512 1024 2048; do
        python3 -B "$here/check-boot.py" "$guest" "$fixture" --ram "$ram"
    done
    python3 -B "$repo/kernel/rocknix/tests/test-hdmi-off-dtb.py" "$guest"
    python3 -B "$repo/kernel/rocknix/tests/test-boot-terminals.py" --guest "$guest" "$fixture"
    if [[ $# = 1 ]]; then
        handoff=(--handoff)
        if [[ $profile = console-multilib ]]; then handoff+=(--multilib); fi
        python3 -B "$here/check-system.py" "$guest" "${handoff[@]}"
    fi
    exit 0
fi
if [[ $cmd = port-libs ]]; then
    docker volume inspect "$volume" >/dev/null
    exec docker run --rm --platform linux/arm64 --network none --pull never --init \
        -v "$volume:/base:ro" -v "$volume:/publish" -v "$here:/recipe:ro" -v "$inputs:/inputs:ro" \
        "$image" bash /recipe/compose.sh port-libs
fi
network=none
if [[ $cmd = fetch* ]]; then
    docker build --platform linux/arm64 -t "$image" "$here"
    network=bridge
fi
# Give bird-onward the signed release input list. The early stage cannot run card.py.
if [[ $cmd = early ]]; then extra+=(-e "ONWARD_INPUTS=$(python3 -B "$here/card.py" --input-header)"); fi
docker run --platform linux/arm64 --rm --pull never --network "$network" --init ${BIRD_PREBUILD:+--label bird.prebuild} \
    ${extra[@]+"${extra[@]}"} -v "$volume:/work" -v "$here:/recipe:ro" -v "$inputs:/inputs:ro" \
    -v "$repo/kernel/rocknix/stock-root:/bird:ro" -e "BIRD_GUIDE_PAGES=${BIRD_GUIDE_PAGES:-1}" \
    -e "BIRD_PPSSPP_O3=${BIRD_PPSSPP_O3:-0}" \
    -v "$repo/apps/achievements:/cheevos:ro" -e CHEEVOS=/cheevos \
    -v "$repo/apps/game-menu:/game-menu:ro" -e GAME_MENU=/game-menu \
    -v "$repo/apps/kit:/kit/apps/kit:ro" -v "$repo/launcher:/kit/launcher:ro" -v "$repo/tools/pip:/kit/tools/pip:ro" \
    -v "$repo/launcher/bird-label.h:/bird-label.h:ro" -e BIRD_LABEL=/bird-label.h \
    -v "$repo/launcher/bird-level-draw.h:/bird-level-draw.h:ro" -e LEVEL_DRAW=/bird-level-draw.h \
    -v "$repo/launcher/bird-words.h:/bird-words.h:ro" -e BIRD_WORDS=/bird-words.h \
    -v "$repo/launcher/bird-notice.h:/notice/bird-notice.h:ro" \
    -v "$repo/LICENSE:/own/LICENSE:ro" -v "$repo/LICENSING.md:/own/LICENSING.md:ro" \
    -v "$repo/kernel/rocknix:/integration:ro" -v "$repo/kernel/uboot-fast:/loader:ro" \
    -v "$repo/kernel/uboot-fast:/kernel/uboot-fast:ro" -v "$repo/kernel/bird-boot:/kernel/bird-boot:ro" \
    -v "$repo/tools/kernel-split:/tools/kernel-split:ro" \
    -v "$repo/tools/a53/bluez-probe.c:/tools/a53/bluez-probe.c:ro" \
    -v "$repo/tools/a53/core-probe.c:/tools/a53/core-probe.c:ro" \
    -v "$repo/tools/a53/core-observe.c:/tools/a53/core-observe.c:ro" \
    -v "$repo/tools/a53/frame_roms.py:/tools/a53/frame_roms.py:ro" \
    -v "$repo/tools/retroarch:/tools/retroarch:ro" -v "$here:/tools/system:ro" \
    -v "$repo/configurator/build-packs.py:/project/configurator/build-packs.py:ro" \
    -v "$repo/configurator/build-catalog.py:/project/configurator/build-catalog.py:ro" \
    -v "$repo/generate-portmaster-provider-manifest.py:/project/generate-portmaster-provider-manifest.py:ro" \
    "$image" bash -c "$(cat "$here/compose.sh")" compose "$@"
