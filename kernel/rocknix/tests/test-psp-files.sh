#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The multi-file writer needs neither PPSSPP nor its hash of a state slot.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-psp.XXXXXX")
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
mkdir -p "$tmp/Common/Crypto"
cp "$root/tools/damaged/apps/psp.h" "$tmp/Common/Crypto/sha256.h"
if [ "$(uname -s)" = Darwin ]; then
    # Only the state copier uses the Linux sendfile signature.
    mkdir "$tmp/sys"
    printf '%s\n' '#pragma once' '#include <unistd.h>' 'ssize_t sendfile(int, int, off_t *, size_t);' >"$tmp/sys/sendfile.h"
fi
"${CXX:-c++}" -std=gnu++17 -Wall -Wextra -Werror -I"$tmp" "$root/tools/system/check-psp-files.cpp" -o "$tmp/check"
(cd "$tmp" && ./check)
