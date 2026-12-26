#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# mesa-counts-check.sh LOG   Did the compiler use the counts it was given (docs/MESA_COUNTED.md)? From the log of a build with
# -fprofile-use and -Wmissing-profile. It never fails by itself: a function without its counts is compiled as usual.
#   refused     the function was compiled with other flags or changed since it was counted
#   not found   nothing is filed under this function. For those private to a file GCC files the counts under the
#               file's path, so a build folder of another name loses them all
#   files       without any counts: 220 are never linked into the driver (tests, tools, the other libraries)
set -eu
names() { { grep -o "$1" "$2" || true; } | sort -u | wc -l | tr -d ' '; }
[ -s "$1" ] || { echo "no log of the build" >&2; exit 1; }
refused=$(names "control flow of function '[^']*'" "$1")
lost=$(names "profile for function '[^']*' not found" "$1")
files=$(names "'[^']*' profile count data file not found" "$1")
echo "counts: $refused functions refused, $lost not found, $files files without"
[ "$refused" -le 20 ] && [ "$lost" -le 40 ] && [ "$files" -le 240 ] || { echo "The counts don't fit this build: take them anew with tools/cloud/mesa-counts.sh" >&2; exit 1; }
