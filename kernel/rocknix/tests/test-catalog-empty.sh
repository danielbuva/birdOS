#!/bin/sh
# The committed library is empty, exactly as the generator writes it, and the
# builds refuse one that is not.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-catalog-empty.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
mkdir "$TMP/none"
python3 -B "$ROOT/generate-launcher-catalog.py" --allow-empty --media-root "$TMP/none" \
	--output "$TMP/empty.h" "$TMP/none" >/dev/null
cmp -s "$TMP/empty.h" "$ROOT/launcher/catalog.generated.h" || {
	echo 'launcher/catalog.generated.h is not the empty library' >&2
	exit 1
}
sh "$ROOT/tools/check-catalog.sh"
python3 -B "$ROOT/kernel/rocknix/tests/made-up-library.py" "$TMP/full.h"
if sh "$ROOT/tools/check-catalog.sh" "$TMP/full.h" 2>/dev/null; then
	echo 'check-catalog.sh accepted a library with entries' >&2
	exit 1
fi
