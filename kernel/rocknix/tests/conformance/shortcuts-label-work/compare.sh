#!/usr/bin/env bash
# Host-only positive read-only route. Arguments: repo root and independent prior app source.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$1" && pwd)"
before="$(realpath "$2")"
kit="$repo/apps/kit"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
for version in base after; do mkdir -p "$tmp/source-$version/apps/shortcuts"; ln -s "$kit" "$tmp/source-$version/apps/kit";done
cp "$before" "$tmp/source-base/apps/shortcuts/shortcuts.c"
cp "$repo/apps/shortcuts/shortcuts.c" "$tmp/source-after/apps/shortcuts/shortcuts.c"
python -B "$repo/generate-launcher-menu.py" --languages "$tmp/lang"
printf 'normal\n' > layout
printf 'colour\n' > style
mkdir state
printf 'hold l3\nsave r3\nload up\nmenu down\nfps left\nfast right\nrewind r1\npicture b\nnext-slot y\nlast-slot a\n' > fixture
for mode in route initial; do
  unset SHORTCUT_INITIAL
  if [[ "$mode" == initial ]]; then export SHORTCUT_INITIAL=1; fi
  for geom in normal narrow square; do
    case "$geom" in
      normal) contract=();;
      narrow) contract=(-DBIRD_CONTRACT_HEADER=\"$repo/devices/rg35xxsp/bird-device-contract.h\");;
      square) contract=(-DBIRD_CONTRACT_HEADER=\"$repo/kernel/rocknix/tests/square-display-contract.h\");;
    esac
    gcc -O2 -std=gnu11 -ffunction-sections -fdata-sections "${contract[@]}" -I"$kit" -c "$kit/bird-kit.c" -o kit.o
    gcc -O2 -std=gnu11 -ffunction-sections -fdata-sections "${contract[@]}" -I"$kit" -c "$kit/qrcodegen.c" -o qr.o
    for version in base after; do
      rm -f nav-$version.gcda
      sed "s|SHORTCUT_SOURCE|$tmp/source-$version/apps/shortcuts/shortcuts.c|" "$here/nav.c" > nav-$version.c
      gcc -O2 -std=gnu11 -ffunction-sections -fdata-sections "${contract[@]}" -I"$kit" --coverage -c nav-$version.c -o nav-$version.o
      gcc --coverage -Wl,--gc-sections nav-$version.o kit.o qr.o -o "$version"
    done
    for lang in en de es fr it ja ko pt ru zh; do
      for config in default supplied; do
        if [[ "$config" == supplied ]]; then cp fixture state/shortcuts; else rm -f state/shortcuts; fi
        for version in base after; do
          KIT_WORDS="$tmp/lang" KIT_LANGUAGE="$lang" KIT_LAYOUT="$tmp/layout" KIT_LAYOUT_STYLE="$tmp/style" ./"$version" "$tmp/state" "$version.raw"
        done
        cmp base.raw after.raw
        if [[ "$config" == supplied ]]; then cmp fixture state/shortcuts; else [[ ! -e state/shortcuts ]]; fi
        echo "$mode $geom $lang $config exact"
      done
    done
    for version in base after; do
      rm -f shortcuts.c.gcov
      gcov -b -c nav-$version.gcno >/dev/null
      echo "$mode $version $geom"
      grep 'while (i < PADS && button\[i\].code != code)' shortcuts.c.gcov
      grep 'static const char \*value' shortcuts.c.gcov
    done
  done
done
