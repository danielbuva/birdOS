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
    cores|fetch-cores)
        for core in "${@:2}"; do
            [[ $core =~ ^[a-z0-9_]+$ ]] && grep -q " $core .* \. " "$here/cores.lock" || exit 2
        done ;;
    *) [[ $# = 1 ]] || exit 2 ;;
esac
case "$cmd" in
    fetch|fetch-cores) mkdir -p "$inputs/core" ;;
    check|base|cores) ;;
    *) echo "usage: build.sh fetch|check|base|fetch-cores|cores [id ...]" >&2; exit 2 ;;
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
network=none
if [[ $cmd = fetch ]]; then
    docker build --platform linux/arm64 -t "$image" "$here"
    network=bridge
fi
docker run --platform linux/arm64 --rm --pull never --network "$network" --init \
    -v "$volume:/work" -v "$here:/recipe:ro" -v "$inputs:/inputs:ro" \
    -v "$repo/kernel/rocknix/stock-root:/bird:ro" \
    "$image" bash /recipe/compose.sh "$@"
