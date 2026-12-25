#!/usr/bin/env bash
# train in tools/system/cores.sh, with stand-ins for the compiler and the core: it builds
# twice, uses the counts, and stops when the second build plays differently.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source tools/system/cores.sh
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
sed -n '/^train() {$/,/^}$/p' tools/system/cores.sh >"$work/train"
[[ -s $work/train ]]; source "$work/train"
command -v timeout >/dev/null || timeout() { shift; "$@"; }
printf '#!/bin/sh\necho "$2 $3 $4 $5 $6 $(cat "$1")"\n' >"$work/observe"; chmod +x "$work/observe"
loader=(env)
build() {
    printf '%s\n' "$1" >>"$work/flags"
    case $1 in
        *generate*) mkdir -p "$work/counts-$core"; [[ $core = empty ]] || echo 1 >"$work/counts-$core/x.gcda" ;;
        *) [[ ! -e x.o ]] || { echo "old objects left"; exit 1; } ;;
    esac
    so=core.so; touch x.o
    if [[ $core = broken && $1 = *use* ]]; then echo other >$so; else echo same >$so; fi
}
try() ( core=$1; mkdir "$work/$core"; cd "$work/$core"; train Frame.md Frame.sms )
run() { bash -c "$(declare -f try train build timeout 2>/dev/null || declare -f try train build)
set -euo pipefail; work='$work'; loader=(env); try $1"; }
run good
[[ $(wc -l <"$work/flags") -eq 2 ]]
sed -n 1p "$work/flags" | grep -q -- "-fprofile-generate -fprofile-dir=$work/counts-good"
sed -n 2p "$work/flags" | grep -q -- "-fprofile-use=$work/counts-good "
[[ $(wc -l <"$work/counts-good.first") -eq 2 ]]
for bad in broken empty; do
    if run "$bad" >/dev/null 2>&1; then echo "$bad passed" >&2; exit 1; fi
done
echo "PASS cores are trained, and a different second build stops the recipe"
