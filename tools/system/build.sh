#!/bin/bash
# Private artifacts only. No release tooling or device mounts.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
inputs=${BIRD_SOURCE_DIR:-$repo/kernel/work/composition}
image=bird-source:2025.02.20
volume=${BIRD_SOURCE_VOLUME:-bird-source-2025.02.20}
cmd=${1:-}
[[ $volume =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]+$ ]] || exit 2
case "$cmd" in
    boot-test) [[ $# = 2 && -f "$2/deploy-manifest.tsv" ]] || exit 2
        fixture=$(cd "$2" && pwd) ;;
    cores|fetch-cores)
        for core in "${@:2}"; do
            [[ $core =~ ^[a-z0-9_]+$ ]] && grep -q " $core .* \. " "$here/cores.lock" || exit 2
        done ;;
    *) [[ $# = 1 ]] || exit 2 ;;
esac
case "$cmd" in
    fetch|fetch-cores) mkdir -p "$inputs/core" ;;
    fetch-providers|fetch-reader) mkdir -p "$inputs/providers" ;;
    fetch-armhf|armhf) volume=$volume-armhf ;;
    providers|reader) ;;
    fetch-boot) mkdir -p "$inputs/boot" ;;
    check|base|apps|clients|system|system-test|system-full|system-full-test|cores|kernel|firmware|early|boot-test) ;;
    *) echo "usage: build.sh fetch|check|base|fetch-armhf|armhf|fetch-providers|providers|fetch-reader|reader|apps|clients|system|system-test|system-full|system-full-test|fetch-cores|cores [id ...]|fetch-boot|kernel|firmware|early|boot-test FIXTURE" >&2; exit 2 ;;
esac
cd "$inputs"
archive() {
    local hash=$1 file=$2 url=$3
    if [[ $cmd = fetch* && ! -e $file ]]; then
        curl --proto '=https' -fsSL --retry 3 "$url" -o "$file.part"
        echo "$hash  $file.part" | shasum -a 256 -c -
        mv "$file.part" "$file"
    fi
    echo "$hash  $file" | shasum -a 256 -c -
}
if [[ $cmd = fetch-cores ]]; then
    while read -r hash owner package path repo_name revision; do
        if [[ $# -gt 1 && " ${*:2} " != *" $owner "* ]]; then continue; fi
        file=core/$owner.tgz
        if [[ $path != . ]]; then file="core/$owner-${path##*/}.tgz"; fi
        archive "$hash" "$file" "https://codeload.github.com/$repo_name/tar.gz/$revision"
    done <"$here/cores.lock"
    exit 0
fi
while read -r hash file url; do archive "$hash" "$file" "$url"; done <"$here/sources"
[[ $cmd != check ]] || exit 0
case $cmd in
    fetch-providers|providers|fetch-reader|reader)
        while read -r hash file url; do
            archive "$hash" "providers/$file" "$url"
        done <"$here/${cmd#fetch-}.sources"
        if [[ $cmd = fetch-reader ]]; then exit 0; fi ;;
esac
case "$cmd" in
    fetch-boot|kernel|firmware|early|boot-test|system|system-test|system-full|system-full-test)
        while read -r hash file url; do archive "$hash" "boot/$file" "$url"; done <"$here/boot.sources"
        if [[ $cmd != system && $cmd != system-full ]]; then image=bird-source-boot:2025.02.20; fi
        if [[ $cmd = fetch-boot ]]; then
            docker build --platform linux/arm64 -f "$here/Boot.Dockerfile" -t "$image" "$here"
            exit
        fi ;;
esac
if [[ $cmd = system-test || $cmd = system-full-test ]]; then
    profile=console
    check=("$here/check-system.py")
    if [[ $cmd = system-full-test ]]; then profile=console-full; check+=(--providers); fi
    guest=$(mktemp -d)
    trap 'rm -rf "$guest"' EXIT
    docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
        "$image" bash -ec 'tar cf - -C /work/boot linux/Image early/base.cpio.gz -C /work/'"$profile"' SYSTEM STORAGE' |
        tar xf - -C "$guest"
    python3 -B "${check[@]}" "$guest"
    python3 -B "${check[@]}" "$guest" --overrides
    exit 0
fi
if [[ $cmd = boot-test ]]; then
    guest=$(mktemp -d)
    trap 'rm -rf "$guest"' EXIT
    docker run --rm --platform linux/arm64 --network none --pull never -v "$volume:/work:ro" \
        "$image" bash -ec 'cd /work
        tar cf - -C root init.template -C /work/root/target usr/bin/busybox usr/lib/{libc.so.6,libm.so.6,libresolv.so.2} \
            -C /work/boot firmware linux/{Image,Image.lz4,modules.builtin,rocknix-singleadc-joypad.c} early/{busybox,base.cpio.gz}' |
        tar xf - -C "$guest"
    release=$(awk -F '\t' '$1 == "release" {print $2}' "$fixture/deploy-manifest.tsv")
    [[ -n $release ]] || exit 1
    BIRD_RELEASE_ID="$release" sh "$repo/kernel/rocknix/build-stock-root-early-initramfs.sh" --source-overlay "$guest"
    for ram in 512 1024 2048; do
        python3 -B "$here/check-boot.py" "$guest" "$fixture" --system "$guest" --ram "$ram"
    done
    exit 0
fi
network=none
if [[ $cmd = fetch* ]]; then
    docker build --platform linux/arm64 -t "$image" "$here"
    network=bridge
fi
docker run --platform linux/arm64 --rm --pull never --network "$network" --init \
    -v "$volume:/work" -v "$here:/recipe:ro" -v "$inputs:/inputs:ro" \
    -v "$repo/kernel/rocknix/stock-root:/bird:ro" \
    -v "$repo/kernel/rocknix:/integration:ro" -v "$repo/kernel/uboot-fast:/loader:ro" \
    -v "$repo/tools/a53/core-probe.c:/tools/a53/core-probe.c:ro" \
    -v "$repo/tools/retroarch:/tools/retroarch:ro" -v "$here:/tools/system:ro" \
    -v "$repo/configurator/build-packs.py:/project/configurator/build-packs.py:ro" \
    -v "$repo/configurator/build-catalog.py:/project/configurator/build-catalog.py:ro" \
    -v "$repo/generate-portmaster-provider-manifest.py:/project/generate-portmaster-provider-manifest.py:ro" \
    "$image" bash -c "$(cat "$here/compose.sh")" compose "$@"
