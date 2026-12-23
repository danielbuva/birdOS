#!/bin/bash
# build.sh APP "STORE..." OUT: fill the package of one way to sync (docs/SYNC.md).
# Python, and the kit's bird-ask for its screens.
set -euo pipefail
sync=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$sync/../../.." && pwd)
app=$1 store=$2 out=$3
cc=${CC:-aarch64-birdos-linux-gnu-gcc}
mkdir -p "$out/bin" "$out/py" "$out/LICENSES"
cp "$root/apps/$app/app.tsv" "$out/"
for program in "$app" "$app"-{after,app,wifi}; do
	[ ! -f "$root/apps/$app/$program" ] || install -m755 "$root/apps/$app/$program" "$out/bin/"
done
for part in cards engine screen web $store; do install -m644 "$sync/sync_$part.py" "$out/py/"; done
install -m644 "$root/apps/$app/${app}_app.py" "$root"/kernel/rocknix/provision/{import_os_saves,relocate}.py "$out/py/"
"$cc" ${CFLAGS:--mcpu=cortex-a53 -Os} -std=gnu11 -s -I"$root/apps/kit" -o "$out/bin/bird-ask" \
	"$root"/apps/kit/{bird-ask,bird-kit,qrcodegen}.c
install -m644 "$root/LICENSE" "$out/LICENSES/GPL-2.0-or-later.txt"
sed "/^ \*\/$/q" "$root/apps/kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
