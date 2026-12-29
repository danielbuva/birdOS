#!/bin/bash
# The archives of a complete source bundle, for a GitHub release (one file there
# holds at most 2 GiB). Unpacked in one folder they are the bundle again.
#
#   source-archives.sh BUNDLE OUT NAME
#
# BUNDLE is a folder of source-bundle.py, OUT a folder that is not there yet. An update's
# source is a `source-bundle.py --difference`: that is one archive, made the same way.
set -euo pipefail
[[ $# = 3 && -f $1/MANIFEST.tsv && ! -e $2 ]] || { sed -n '2,9s/^# \{0,1\}//p' "$0" >&2; exit 2; }
bundle=$(cd "$1" && pwd); name=$3
mkdir -p "$2"; out=$(cd "$2" && pwd)
export COPYFILE_DISABLE=1  # No "._" files from a Mac.
owner=(--uid 0 --gid 0 --uname root --gname root)
if tar --version | grep -q GNU; then owner=(--owner root:0 --group root:0); fi
cd "$bundle"
if [[ -d buildroot && -d locked ]]; then
    emulators=()
    for part in locked/core locked/providers locked/ports; do [[ ! -d $part ]] || emulators+=("$part"); done
    rest=()
    for entry in *; do case $entry in buildroot|locked|apps) ;; *) rest+=("$entry") ;; esac; done
    tar "${owner[@]}" -cf "$out/$name-base.tar" "${rest[@]}"
    tar "${owner[@]}" -cf "$out/$name-buildroot.tar" buildroot
    tar "${owner[@]}" --exclude locked/core --exclude locked/providers --exclude locked/ports -cf "$out/$name-parts.tar" locked
    [[ ${#emulators[@]} = 0 ]] || tar "${owner[@]}" -cf "$out/$name-emulators.tar" "${emulators[@]}"
    [[ ! -d apps ]] || tar "${owner[@]}" -cf "$out/$name-apps.tar" apps
else
    tar "${owner[@]}" -cf "$out/$name.tar" -- *
fi
cd "$out"
for file in *.tar; do
    [[ $(wc -c <"$file") -lt 2147483648 ]] || { echo "$file is too large for a release" >&2; exit 1; }
done
shasum -a 256 -- *.tar >SHA256SUMS
cat SHA256SUMS
