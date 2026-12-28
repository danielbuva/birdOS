#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# profile.sh ARCHIVE NEW_DIRECTORY [additional CMake options ...]
# All training inputs are generated. Use a new output per version.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${2:?Need a new output directory}")
mkdir "$out"
mkdir "$out/profile"
DRAWING_ONLY=1 "$lab/build.sh" "$1" "$out" "${@:3}" \
    -DDSPERATE_PGO=generate -DDSPERATE_PGO_DIR="$out/profile" \
    "-DDSPERATE_TUNE=-mcpu=cortex-a53 -fprofile-partial-training"
"$lab/train.sh" "$out"
