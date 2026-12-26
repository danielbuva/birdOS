#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fails when the menu's compiled library is not empty. Every build and package
# takes launcher/catalog.generated.h, so it must never hold anyone's games or
# media: the card's own catalogue supplies them. usage: check-catalog.sh [HEADER]
set -eu
header=${1:-"$(dirname "$0")/../launcher/catalog.generated.h"}
for line in 'CATALOG_ENTRY_COUNT 0U' 'CATALOG_MEDIA_ENTRY_COUNT 0U' 'CATALOG_STRING_POOL_BYTES 1UL'; do
	grep -qx "#define $line" "$header" || {
		echo "$header holds a library; regenerate it empty: docs/LIBRARY_INDEX.md" >&2
		exit 1
	}
done
