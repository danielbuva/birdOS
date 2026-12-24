#!/bin/sh
# The early click player (bird-click.c) with a stand-in card and clock.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
if [ "$(uname -s)" != Linux ] || [ ! -f /usr/include/sound/asound.h ]; then
	echo 'SKIP: needs the Linux sound headers'
	exit 77
fi
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-click.XXXXXX")
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
"${CC:-clang}" -DBIRD_HOST -D_GNU_SOURCE -std=gnu11 -Wall -Wextra -Werror -O1 -o "$TMP/test" \
	"$ROOT/kernel/rocknix/tests/bird-click-host.c"
"$TMP/test"
