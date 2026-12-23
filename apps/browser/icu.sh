#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# icu.sh libicudata.so.N OUT: the same library with half of the tables.
#
# ICU carries the words for days, money and countries in 800 regional variants, and word lists for
# scripts that the browser has no letters for. A page that asks for one of those gets ICU's neutral form.
# What reads old encodings and what knows time zones stays whole.
set -euo pipefail
from=$(realpath "$1") out=$(realpath -m "$2")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
name=$(basename "$out")
set -- $(readelf --dyn-syms -W "$from" | awk '/icudt[0-9]+_dat/ { print $2, $3, $8 }')
[ "$#" = 3 ]    # address, size and name of the one thing in it, in read-only data: address is file offset
dd if="$from" of="$tmp/icu.dat" iflag=skip_bytes,count_bytes skip=$((0x$1)) count=$(($2)) bs=1M status=none
entry=${3%_dat}
data=$tmp/${entry}l.dat
mv "$tmp/icu.dat" "$data"
keep='en|en_001|en_150|en_US|en_US_POSIX|en_GB|de|fr|es|es_|es_419|it|pt|pt_PT|nl|pl|sv|da|nb|no|fi|cs|sk|hu|ro|hr|sl|tr|ru|uk|bg|el'
icupkg -l "$data" >"$tmp/all"
python3 - "$keep" "$tmp/all" >"$tmp/drop.lst" <<'PICK'
import re, sys
useless = re.compile(r"translit/.*|rbnf/.*|unames\.icu")
# a language, perhaps with a script and a country, on its own or in one of the folders
language = re.compile(r"(?:[a-z]+/)?(?!res_)([a-z]{2,3}(?:_[A-Za-z0-9_]*)?)\.res")
for name in open(sys.argv[2]).read().split():
    found = language.fullmatch(name)
    if useless.fullmatch(name) or found and found[1] not in sys.argv[1].split("|"):
        print(name)
PICK
mkdir "$tmp/asm"
icupkg -r "$tmp/drop.lst" "$data" "$tmp/asm/${entry}l.dat"     # its name goes into it
genccode -a gcc -e "$entry" -d "$tmp/asm" "$tmp/asm/${entry}l.dat" >/dev/null
clang --target=aarch64-linux-gnu -fuse-ld=lld -nostdlib -shared -Wl,-soname,"$name" -Wl,-z,noexecstack \
    -o "$out" "$tmp"/asm/*.[sS]
