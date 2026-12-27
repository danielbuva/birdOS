#!/bin/bash
# One AArch64 Linux core, in a new scratch directory. No system build.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
recipe=$here/../../system
source "$recipe/cores.sh"
[[ $# -ge 2 ]] || { echo "usage: $0 INPUTS NEW_DIRECTORY [change ...]" >&2; exit 2; }
inputs=$(realpath "$1")
mkdir "$2"
work=$(realpath "$2")
shift 2
# With no names: what the recipe builds when saturn_fast is on. With names: just those, in the order of saturn_changes.
saturn_fast=1
[[ $# = 0 ]] || saturn_changes=$*
for change in $saturn_changes; do
    [[ $change =~ ^[a-z][a-z0-9-]*$ && -f $recipe/saturn-$change.patch ]] || { echo "unknown change: $change" >&2; exit 2; }
done
cd "$work"
printf '%s\n' $saturn_changes > changes
mkdir vendor core
(cd "$inputs"; awk '$2=="patches.tgz"{print $1, " patches.tgz"}' "$recipe/sources" | sha256sum -c -)
(cd vendor; cores_vendor_inputs "$inputs")
cd core
cores_prepare_source "$inputs" "$recipe" "$work/vendor" yabasanshiro aarch64 > ../prepare.log
export GIT_CEILING_DIRECTORIES="$work" SOURCE_DATE_EPOCH=1794939800
export CC=gcc CXX=g++ AR=ar RANLIB=ranlib STRIP=strip
export CXXFLAGS="-mcpu=cortex-a53 -O2" CFLAGS="-mcpu=cortex-a53 -O2 -Wno-implicit-function-declaration"
make -C yabause/src/libretro -j2 FORCE_GLES=1 platform=rockpro64 HAVE_NEON=0 GIT_VERSION="${sha:0:7}" > ../build.log
cd ..
grep -q dynalib_arm64.s build.log
"$here/link.sh" "$work"
sha256sum core/yabause/src/libretro/yabasanshiro_libretro.so view play
