#!/bin/bash
# The archives of a source bundle hold every file of it, once (tools/system/source-archives.sh).
set -euo pipefail
tool=$(cd "$(dirname "$0")/../../.." && pwd)/tools/system/source-archives.sh
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
full=$work/full
for file in README.md MANIFEST.tsv birdos/a.tar config/linux buildroot/one/x locked/loose.tgz locked/core/c locked/providers/p \
    locked/ports/q locked/boot/b apps/tern/t; do
    mkdir -p "$full/$(dirname "$file")"; echo "$file" >"$full/$file"
done
again() {
    mkdir "$work/$2"
    for file in "$work/$1"/*.tar; do tar -xf "$file" -C "$work/$2"; done
    (cd "$work/$1" && shasum -a 256 -c SHA256SUMS >/dev/null)
    test "$(cat "$work/$1"/*.tar | wc -c)" -gt 0
}
"$tool" "$full" "$work/out" src >/dev/null
again out back
diff -r "$full" "$work/back"
test "$(ls "$work/out" | tr '\n' ' ')" = "SHA256SUMS src-apps.tar src-base.tar src-buildroot.tar src-emulators.tar src-parts.tar "
# No file is in two of them.
test "$(for file in "$work/out"/*.tar; do tar -tf "$file"; done | grep -v '/$' | sort | uniq -d)" = ""
# A difference is one archive.
mkdir -p "$work/diff/files"; echo x >"$work/diff/MANIFEST.tsv"; echo y >"$work/diff/files/y"
"$tool" "$work/diff" "$work/one" upd >/dev/null
again one small
diff -r "$work/diff" "$work/small"
test "$(ls "$work/one" | tr '\n' ' ')" = "SHA256SUMS upd.tar "
if "$tool" "$full" "$work/out" src 2>/dev/null; then echo "it wrote over a folder" >&2; exit 1; fi
if "$tool" "$work" "$work/new" src 2>/dev/null; then echo "it took a folder that is no bundle" >&2; exit 1; fi
echo "ok - a bundle's archives are the bundle again"
