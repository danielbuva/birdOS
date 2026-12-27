#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Explicit patch selection in an extracted tree. No switches means no changes.
set -euo pipefail
lab=$(cd -- "$(dirname -- "$0")" && pwd)
cd "${1:?usage: enable.sh SOURCE [--probe [--callouts] [--work]] [--egl]}"
shift
export GIT_CEILING_DIRECTORIES="$(dirname "$PWD")"
test -f bird-cheevos.h && test -f bird-psp.h || exit 1
patches=()
probe=0
extras=()
for option in "$@"; do
    case "$option" in
        --probe) patches+=("$lab/profile/probe.patch"); probe=1 ;;
        --callouts|--work) extras+=("$lab/profile/${option#--}.patch") ;;
        --egl) patches+=("$lab/profile/egl.patch") ;;
        *) echo "Unknown patch $option" >&2; exit 2 ;;
    esac
done
if (( ${#extras[@]} && !probe )); then
    echo "Detailed counters require --probe" >&2
    exit 2
fi
patches+=("${extras[@]}")
if (( ${#patches[@]} )); then
    # Check the combined diff, since two probes can touch the same file.
    cat "${patches[@]}" | git apply --check -
    cat "${patches[@]}" | git apply -
fi
if (( probe )); then
    cp "$lab/profile/probe.h" bird-probe.h
    cp "$lab/profile/capture.h" bird-capture.h
fi
