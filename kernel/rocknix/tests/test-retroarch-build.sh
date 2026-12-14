#!/bin/bash
# Offline gate. The actual cross-build additionally checks flags and NEEDED.
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=tools/retroarch
bash -n "$dir/build.sh"
bash -n "$dir/compile.sh"
awk '
    NF != 2 || length($1) != 64 || $1 !~ /^[0-9a-f]+$/ { exit 1 }
    $2 !~ /^[a-zA-Z0-9.+_~%:-]+_(arm64|all|amd64)\.deb$/ || seen[$2]++ { exit 1 }
    /_amd64.deb$/ { host++ }
    /_arm64.deb$/ { target++ }
    END { if (host != 1 || !target) exit 1 }
' "$dir/sdk.sha256"
WORK=$(mktemp -d)
export WORK
trap 'rm -rf "$WORK"' EXIT
mkdir "$WORK/inputs"
echo truncated >"$WORK/inputs/source.tgz"
for mode in check control game; do
    if "$dir/build.sh" "$mode" >"$WORK/log" 2>&1; then exit 1; fi
    grep -q 'source.tgz: FAILED' "$WORK/log"
    test ! -e "$WORK/$mode"
done
