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
# Bash before 4.1 goes on after a failed [[ ]] under set -e, and that check is all
# that stops a core with no counts. The build runs in a newer Bash.
bads=(broken empty)
if bash -c 'set -e; [[ -n "" ]]; true' 2>/dev/null; then
    bads=(broken)
    echo 'skip - a core with no counts needs Bash that stops at a failed [[ ]]'
fi
for bad in "${bads[@]}"; do
    if run "$bad" >/dev/null 2>&1; then echo "$bad passed" >&2; exit 1; fi
done
echo "PASS cores are trained, and a different second build stops the recipe"
