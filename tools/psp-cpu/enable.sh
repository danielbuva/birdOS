#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Explicit patch selection in an extracted tree. No switches means no changes.
set -euo pipefail
lab=$(cd -- "$(dirname -- "$0")" && pwd)
cd "${1:?usage: enable.sh SOURCE [--probe [--callouts] [--work] [--bytes] [--traffic] [--streams [--routes] [--access]]] [--egl] [--vertices] [--layout] [experiments...]}"
shift
export GIT_CEILING_DIRECTORIES="$(dirname "$PWD")"
test -f bird-cheevos.h && test -f bird-psp.h || exit 1
patches=()
probe=0
traffic=0
streams=0
routes=0
access=0
vertices=0
layout=0
rects=0
project=0
extras=()
changes=()
exits=()
for option in "$@"; do
    case "$option" in
        --probe) patches+=("$lab/profile/probe.patch"); probe=1 ;;
        --callouts|--work|--bytes) extras+=("$lab/profile/${option#--}.patch") ;;
        --streams) extras+=("$lab/profile/streams.patch"); streams=1 ;;
        --routes) extras+=("$lab/profile/routes.patch"); routes=1 ;;
        --access) extras+=("$lab/profile/access.patch"); access=1 ;;
        --traffic) extras+=("$lab/profile/traffic.patch"); traffic=1 ;;
        --egl) patches+=("$lab/profile/egl.patch") ;;
        --vertices) patches+=("$lab/profile/vertices.patch"); vertices=1 ;;
        --layout) patches+=("$lab/profile/layout.patch"); layout=1 ;;
        # Three independent edits share a few context lines. Apply
        # --miss, --timeout, --indirect in that order when selected.
        --timeout) exits=("$lab/patches/timeout.patch" ${exits[@]+"${exits[@]}"}) ;;
        --indirect) exits+=("$lab/patches/indirect.patch") ;;
        --rects) rects=1; changes+=("$lab/patches/rects.patch") ;;
        --project) project=1 ;;
        --normals|--positions|--colors|--bounds|--flush|--batch|--extent|\
        --link|--dot|--bones|--depth|--clut|--neonhash|--shaderkeys|\
        --context|--sysregs|--entry|--miss|--dispatch|--mapped|--decode|--transfer|\
        --vertexstep)
            changes+=("$lab/patches/${option#--}.patch") ;;
        *) echo "Unknown patch $option" >&2; exit 2 ;;
    esac
done
if (( ${#extras[@]} && !probe )); then
    echo "Detailed counters and byte captures require --probe" >&2
    exit 2
fi
if (( routes && !streams )); then
    echo "Decoder destinations require --streams" >&2
    exit 2
fi
if (( access && !streams )); then
    echo "Vertex access measurements require --streams" >&2
    exit 2
fi
patches+=(${extras[@]+"${extras[@]}"} ${changes[@]+"${changes[@]}"} ${exits[@]+"${exits[@]}"})
if (( project )); then
    # Both paths reserve a GLES vertex range before draw submission.
    # Keep the rectangle assertion and use one guard for the final push.
    if (( rects )); then
        patches+=("$lab/patches/combined/rects-project.patch")
    fi
    patches+=("$lab/patches/project.patch")
fi
if (( ${#patches[@]} )); then
    # Check the combined diff, since two probes can touch the same file.
    cat "${patches[@]}" | git apply --check --whitespace=error-all -
    if (( layout )); then
        # Use the target linker's own script just as the provider does.
        recipe="$lab/../system"
        test ! -e start.ld
        script=$(mktemp ./start.ld.XXXXXXXX)
        trap 'rm -f -- "$script"' EXIT
        echo 'int main(void) { return 0; }' |
            "${CXX:-aarch64-linux-gnu-g++}" -xc++ - -Wl,--verbose -o /dev/null |
            awk -f "$recipe/start-order.awk" "$recipe/psp-start.txt" - >"$script"
        mv -n "$script" start.ld
        test ! -e "$script"
        trap - EXIT
    fi
    cat "${patches[@]}" | git apply --whitespace=error-all -
fi
if (( probe )); then
    cp "$lab/profile/capture.h" bird-capture.h
fi
if (( traffic )); then
    cp "$lab/profile/traffic.h" bird-traffic.h
fi
if (( probe || vertices )); then
    cp "$lab/profile/probe.h" bird-probe.h
fi
if (( vertices )); then
    {
        if (( project )); then echo '#define BIRD_TEST_PROJECT 1'; fi
        cat "$lab/profile/vertices.h"
    } >bird-vertices.h
    cp "$lab/profile/decode.h" bird-decode.h
    cp "$lab/profile/strides.h" bird-strides.h
    cp "$lab/profile/rectangles.h" bird-rectangles.h
fi
