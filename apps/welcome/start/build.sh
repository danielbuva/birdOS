#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The package a new card's first start is made from (kernel/rocknix/provision/
# first_start.py): sh build.sh OUT, then tools/apps/app.py pack with the build's key,
# as a theme. It is no theme and no app: card_parts.py takes it out of the list.
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
cp "$here/app.tsv" "$out/app.tsv"
CC=${CC:-clang} sh "$root/tools/look/build.sh" welcome-first "$out/.build"
# The same program twice: a theme's folder holds both, and only the early one is used.
cp "$out/.build/bird-launcher-early" "$out/early/menu"
mv "$out/.build/bird-launcher" "$out/bin/menu"
rm -r "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
