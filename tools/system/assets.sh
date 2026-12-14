#!/bin/bash
# Match the immutable reference inputs. Never populate a user's upper layer.
set -euo pipefail
export LC_ALL=C
profiles=$1/emulators/libretro/retroarch/retroarch-joypads/gamepads
dest=$PWD/usr/share
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir assets gamepads joypads overlays
tar -xf /inputs/joypads.tgz --no-same-owner --strip-components=1 -C gamepads
# The original package flattens five directories. First name wins, then
# platform mappings supersede generic ones.
cp -a --update=none gamepads/{linuxraw,sdl2,udev,x,xinput}/*.cfg joypads/
cp -a --no-preserve=ownership "$profiles/." joypads/
tar -xf /inputs/overlays.tgz --no-same-owner --strip-components=1 -C overlays \
    --wildcards '*/borders/*' '*/ctr/*' '*/effects/*' '*/keyboards/*' '*/misc/*'
tar -xf /inputs/assets.tgz --no-same-owner --strip-components=1 -C assets \
    --exclude=src --exclude=wallpapers --exclude='*/xmb/automatic' --exclude='*/xmb/dot-art' \
    --exclude='*/xmb/flatui' --exclude='*/xmb/pixel' --exclude='*/xmb/retrosystem' \
    --exclude='*/xmb/systematic' --wildcards '*/COPYING' '*/README.md' '*/ctr/*' \
    '*/fonts/*' '*/glui/*' '*/ozone/*' '*/rgui/*' '*/sounds/*' '*/xmb/*'

# A different controller set needs a new review of the H700 affinity shortcut.
for dir in joypads assets overlays; do
    find "$dir" -type f -print0 | sort -z | xargs -0 sha256sum >"$dir.list"
done
sha256sum -c - <<'SUM'
eedadd113300da8493d32db601c38cb5eab9a07799187c7b2bee2ea97c566b8f  joypads.list
fdbf0e95bc05a31f471fac6fadaa644da661c49ee8833c772538736df3aa5ee9  assets.list
8b2868f36379fe145690e698f585d11236b76efda7ef65b1bc1a8b4b785d508b  overlays.list
SUM
cp -a joypads/. "$dest/libretro/autoconfig/"
cp -a assets/. "$dest/retroarch-assets/"
cp -a overlays/. "$dest/retroarch-overlays/"
