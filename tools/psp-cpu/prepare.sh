#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Unpack the provider into a fresh, disposable tree, even inside another git worktree.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
recipe=$here/../system
ach=$here/../../apps/achievements
archive=${1:?usage: prepare.sh ppsspp-2.0.2.tar.xz NEW_DIRECTORY}
dest=${2:?missing directory}
sha=e3d26045861453796908c3319fef7e2ffd55ebe8af269b8dfc903f1206849462
grep -q "^$sha ppsspp-2\.0\.2\.tar\.xz " "$recipe/providers.sources"
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
mkdir "$dest"
tar -xf "$archive" --strip-components=1 -C "$dest"
cd "$dest"
export GIT_CEILING_DIRECTORIES="$(dirname "$PWD")"
git apply "$recipe/ppsspp.patch"
cp "$recipe"/bird-{save,close,psp,psp-job,psp-frames,psp-write,psp-resume,pick}.h .
cp "$ach/emulator/bird-cheevos.h" .
cp "$ach/store.h" bird-cheevos-store.h
git apply "$recipe/psp-boot.patch"
git apply "$recipe/psp-menu.patch"
git apply "$recipe/psp-speed.patch"
git apply "$recipe/psp-levels.patch"
git apply "$recipe/psp-ahead.patch"
git apply "$recipe/psp-early.patch"
git apply "$recipe/psp-frames.patch"
git apply "$recipe/psp-animation.patch"
git apply "$recipe/psp-interrupt.patch"
git apply "$recipe/psp-video-copy.patch"
git apply "$ach/emulator/ppsspp.patch"

# Only the disposable control drops the joined changes. enable.sh can
# then restore any subset without applying the same changes twice.
git apply --reverse "$recipe/psp-speed.patch"
