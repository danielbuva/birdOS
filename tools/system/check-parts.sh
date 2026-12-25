#!/bin/bash
# In the build's container, after both SYSTEMs: is the parts one, with its
# parts, the whole SYSTEM with files only moved? (release.sh)
set -euo pipefail
unsquash() { /work/root/host/bin/unsquashfs -no-progress -d "$1" "$2" >/dev/null; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/parts"
unsquash "$tmp/full" /work/console-multilib/SYSTEM
unsquash "$tmp/base" /work/console-multilib-alpha-parts/SYSTEM
for file in /work/console-multilib-alpha-parts/packs/*.birdpack; do
    name=${file##*/}
    unsquash "$tmp/parts/${name%.birdpack}" "$file"
done
python3 -B /recipe/alpha-parts.py "$tmp/full" --verify "$tmp/base" "$tmp/parts"
