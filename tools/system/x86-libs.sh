#!/bin/bash
# x86-libs.sh FOLDER PROGRAMS LIBRARIES: put the Ubuntu files x86.tsv names for
# FOLDER (x86-64 or i386) over what Box64 or Box86 shipped, so that each has a
# known source. bash goes to PROGRAMS under its listed name.
set -euo pipefail
here=$(dirname "${BASH_SOURCE[0]}")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
found=0
while IFS=$'\t' read -r name sha package inside _; do
    [[ $name == "$1"/* && $package != - ]] || continue
    [ -d "$work/$package" ] || dpkg-deb -x "${INPUTS:-/inputs}/x86/$package" "$work/$package"
    leaf=${name#*/}
    case $leaf in bash-*) out=$2/$leaf ;; *) out=$3/$leaf ;; esac
    # Only replace: a name Box no longer ships needs a new look at x86.tsv.
    test -e "$out"
    cp --remove-destination -L "$work/$package/$inside" "$out"
    echo "$sha  $out" | sha256sum -c --quiet -
    found=$((found + 1))
done < <(grep -v '^#' "$here/x86.tsv")
test "$found" -gt 0
