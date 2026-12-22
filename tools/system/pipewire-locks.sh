#!/bin/sh
# One use: the archive locks of compose.sh for PipeWire 1.6.12 and WirePlumber
# 0.5.14, from the archive lists of a finished 1.2.8 volume pair. Only reads the
# volumes. Delete this file once compose.sh holds the results.
#   tools/system/pipewire-locks.sh VOLUME      also reads VOLUME-armhf
set -eu
new() {     # new VOLUME PRESENT_LOCK CHANGED_LINES
    docker volume inspect "$1" >/dev/null       # run would create a missing one
    docker run --rm --platform linux/arm64 --network none --pull never -v "$1:/work:ro" bird-source:2025.02.20 \
        cat /work/root/archives.sha256 >"$tmp/old"
    [ "$(sum "$tmp/old")" = "$2" ] || { echo "$1 is not the build compose.sh locks now" >&2; exit 1; }
    sed -e 's|^7670f617220cc053948fc8f2c1ff788192479ef5d4f373d878ac8a7cab76a71c\(.*\)pipewire-1\.2\.8|21f8e48f8cd0eaf9ade514c5088c267317d2e99c947277841a8480e721147e23\1pipewire-1.6.12|' \
        -e 's|^4926399cffe3da12f1338e1feec53ef944e86ae7c719384bff87490d7e3edbc7\(.*\)wireplumber-0\.5\.5|2807a9d1e97075ba10f8b7b8156e31175817d620fa7fc84442b5474123eff5db\1wireplumber-0.5.14|' \
        "$tmp/old" >"$tmp/new"
    [ "$(diff "$tmp/old" "$tmp/new" | grep -c '^>')" = "$3" ] || { echo "$1: expected $3 changed lines" >&2; exit 1; }
    echo "$1  lock=$(sum "$tmp/new")"
}
sum() { if command -v sha256sum >/dev/null; then sha256sum <"$1"; else shasum -a 256 <"$1"; fi | cut -d' ' -f1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
new "$1" 4ef4d002c06fade3da3309d7b68d0fa8dadf222465108c495628803c91d8dbb3 2
new "$1-armhf" aa6326396a8ec74b56d7b571fc39d45efe21d16afdb6426d89713c70ce8d4cd1 1
