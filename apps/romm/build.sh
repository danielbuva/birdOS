#!/bin/bash
# Fill the package folder $1 (docs/APPS.md). Python, and bird-ask for its screens.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
out=$1
cc=${CC:-aarch64-birdos-linux-gnu-gcc}
mkdir -p "$out/bin" "$out/py" "$out/LICENSES"
cp "$here/app.tsv" "$out/"
install -m755 "$here/romm" "$here/romm-after" "$out/bin/"
install -m644 "$here/romm_app.py" "$root"/tools/apps/sync/sync_{engine,screen,romm}.py \
	"$root"/kernel/rocknix/provision/{import_os_saves,relocate}.py "$out/py/"
"$cc" ${CFLAGS:--mcpu=cortex-a53 -Os} -std=gnu11 -s -I"$root/apps/kit" -o "$out/bin/bird-ask" \
	"$root"/apps/kit/{bird-ask,bird-kit,qrcodegen}.c
install -m644 "$root/LICENSE" "$out/LICENSES/GPL-2.0-or-later.txt"
sed "/^ \*\/$/q" "$root/apps/kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
