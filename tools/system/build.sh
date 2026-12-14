#!/bin/bash
# Private artifacts only. No release tooling or device mounts.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
inputs=${BIRD_SOURCE_DIR:-$repo/kernel/work/composition}
image=bird-source:2025.02.20
volume=${BIRD_SOURCE_VOLUME:-bird-source-2025.02.20}
cmd=${1:-}
case "$cmd" in
    fetch) mkdir -p "$inputs" ;;
    check|base) ;;
    *) echo "usage: build.sh fetch|check|base" >&2; exit 2 ;;
esac
cd "$inputs"
while read -r hash file url; do
    if [[ $cmd = fetch && ! -e $file ]]; then
        curl --proto '=https' -fsSL --retry 3 "$url" -o "$file.part"
        echo "$hash  $file.part" | shasum -a 256 -c -
        mv "$file.part" "$file"
    fi
    echo "$hash  $file" | shasum -a 256 -c -
done <"$here/sources"
[[ $cmd != check ]] || exit 0
network=none
if [[ $cmd = fetch ]]; then
    docker build --platform linux/arm64 -t "$image" "$here"
    network=bridge
fi
docker run --platform linux/arm64 --rm --pull never --network "$network" --init \
    -v "$volume:/work" -v "$here:/recipe:ro" -v "$inputs:/inputs:ro" \
    -v "$repo/kernel/rocknix/stock-root:/bird:ro" \
    "$image" bash /recipe/compose.sh "$cmd"
