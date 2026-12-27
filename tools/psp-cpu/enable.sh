#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Explicit patch selection in an extracted tree. No switches means no changes.
set -euo pipefail
lab=$(cd -- "$(dirname -- "$0")" && pwd)
cd "${1:?usage: enable.sh SOURCE [--probe [--callouts]] [--egl]}"
shift
export GIT_CEILING_DIRECTORIES="$(dirname "$PWD")"
test -f bird-cheevos.h && test -f bird-psp.h || exit 1
patches=()
probe=0
callouts=0
for option in "$@"; do
    case "$option" in
        --probe) patches+=("$lab/profile/probe.patch"); probe=1 ;;
        --callouts) patches+=("$lab/profile/callouts.patch"); callouts=1 ;;
        --egl) patches+=("$lab/profile/egl.patch") ;;
        *) echo "Unknown patch $option" >&2; exit 2 ;;
    esac
done
if (( callouts && !probe )); then
    echo "--callouts requires --probe" >&2
    exit 2
fi
if (( ${#patches[@]} )); then
    git apply --check "${patches[@]}"
    git apply "${patches[@]}"
fi
if (( probe )); then
    cp "$lab/profile/probe.h" bird-probe.h
    cp "$lab/profile/capture.h" bird-capture.h
fi
