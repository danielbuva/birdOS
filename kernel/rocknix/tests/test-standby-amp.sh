#!/bin/bash
# The speaker amplifier in standby, on a pretend codec.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
if [ ! -f /usr/include/sound/asound.h ]; then
	echo 'SKIP: needs the Linux sound headers'
	exit 77
fi
TMP=$(mktemp -d "${TMPDIR:-/tmp}/standby-amp.XXXXXX")
trap 'rm -rf -- "$TMP"' EXIT
cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -I"$ROOT/tools/system" \
	-o "$TMP/test" "$ROOT/kernel/rocknix/tests/standby-amp-host.c"
cd "$TMP" && ./test
