#!/bin/sh
# Naming, renaming and deleting a collection (launcher/bird-collection-screen.h).
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-collection-screen.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

grep -Fq '#include "bird-collection-screen.h"' "$ROOT/launcher/bird-input-tester.c"

CC=${CC:-clang}
"$CC" -std=c11 -D_GNU_SOURCE -O1 -fsanitize=address,undefined -fno-sanitize-recover=undefined \
	-Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable -Wno-macro-redefined \
	-I "$ROOT/launcher" \
	"$ROOT/kernel/rocknix/tests/collection-screen-host.c" -o "$TMP/host"
# The screen allocates nothing, and LeakSanitizer can't run under ptrace.
ASAN_OPTIONS="${ASAN_OPTIONS:+$ASAN_OPTIONS:}detect_leaks=0" "$TMP/host"
