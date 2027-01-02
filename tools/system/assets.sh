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
# The other overlay sets are touch controls and Nintendo 3DS screens. This
# device has no touchscreen. The icon themes left out of assets need the XMB
# menu and a changed setting. Its default set also serves Ozone and messages.
# Anything a user puts in /storage/overlays or /storage/assets still shows.
# The whole-screen borders are 16:9 pictures of commercial game art, consoles and a
# TV, with no license from their owners. Ours are drawn by bird-frame.h.
tar -xf /inputs/overlays.tgz --no-same-owner --strip-components=1 -C overlays \
    --exclude='*/ctr' --exclude='*/borders/img' --exclude='*/borders/gb*.cfg' \
    --exclude='*/borders/nes-smb2*.cfg' --exclude='*/borders/snes-*.cfg' --exclude='*/borders/tv-*.cfg' \
    --wildcards '*/borders/*' '*/effects/*'
# Five wallpapers name an author and no license (gadsby_*, c1902, jcpenny).
tar -xf /inputs/assets.tgz --no-same-owner --strip-components=1 -C assets \
    --exclude=src --exclude=wallpapers --exclude='*/xmb/automatic' --exclude='*/xmb/dot-art' \
    --exclude='*/xmb/daite' --exclude='*/xmb/flatui' --exclude='*/xmb/flatux' --exclude='*/xmb/pixel' --exclude='*/xmb/retrosystem' \
    --exclude='*/xmb/systematic' --exclude='*/rgui/wallpaper/gadsby_*' --exclude='*/rgui/wallpaper/c1902*' \
    --exclude='*/rgui/wallpaper/jcpenny*' --wildcards '*/COPYING' '*/README.md' \
    '*/fonts/*' '*/glui/*' '*/ozone/*' '*/rgui/*' '*/sounds/*' '*/xmb/*'

# A different controller set needs a new review of the H700 affinity shortcut.
for dir in joypads assets overlays; do
    find "$dir" -type f -print0 | sort -z | xargs -0 sha256sum >"$dir.list"
done
sha256sum -c - <<'SUM'
eedadd113300da8493d32db601c38cb5eab9a07799187c7b2bee2ea97c566b8f  joypads.list
245dd4c903b9eef90c2819d5e110eaa7b51c751e8d24f62943cf47e7bcb1a652  assets.list
afe3c25048f4826ddf957d11d1e7dc13159b77189b2bde3c574143d95382e274  overlays.list
SUM
cp -a joypads/. "$dest/libretro/autoconfig/"
cp -a assets/. "$dest/retroarch-assets/"
cp -a overlays/. "$dest/retroarch-overlays/"
