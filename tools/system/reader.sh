#!/bin/bash
# Preserve KOReader's own patch, configure, compile and install graph.
# Supply the selected Linux/arm64 archives from the verified offline set.
set -euo pipefail
inputs=/inputs/providers
export PATH=/work/root/host/bin:$PATH
mkdir /work/reader
cd /work/reader
unpack() {
    mkdir -p "$2"
    tar -xf "$inputs/$1.tgz" --strip-components=1 -C "$2"
}
unpack ko src
cd src
unpack koreader-base base
patch -p1 --fuzz=0 </recipe/reader.patch
unpack koreader-fonts resources/fonts
unpack koreader-translations l10n
unpack crengine base/thirdparty/kpvcrlib/crengine
unpack luafilesystem base/luafilesystem
unzip -p "$inputs/reader-spore.rock" lua-spore-0.4.0.tar.gz >../spore.tar
echo '3dffb8313ea8afca8900dec6a913811c31c9df10c7ee44188d5afef649402d07  ../spore.tar' | sha256sum -c -
cat >>base/thirdparty/cmake_modules/koenv.sh <<'SH'
# project is assigned by the CMake-generated build before these hooks run.
locked_archive() {
    case "$project" in
        lua-Spore) echo /work/reader/spore.tar ;;
        *) echo "/inputs/providers/reader-$project.tar" ;;
    esac
}
download_archive() { mkdir -p "${1%/*}" && cp "$(locked_archive)" "$1"; }
clone_git_repo() { test -s "$(locked_archive)"; }
checkout_git_repo() { extract_archive "$1" "$(locked_archive)"; }
SH
# This project stages .pc paths with absolute prefixes. The SDK wrapper's
# default sysroot would prepend a second root to the Leptonica headers.
export PKG_CONFIG_SYSROOT_DIR=/
sed -i '/^RELEASE_DATE :=/d; /^VERSION :=/d' Makefile
make TARGET=linux LINUX_ARCH=arm64 CHOST=aarch64-birdos-linux-gnu USE_NO_CCACHE=1 \
    PARALLEL_JOBS=3 VERSION=v2025.04-68-g8f71c0044_2025-05-17 INSTALL_DIR=out all
dest=/work/reader/root/usr/lib/koreader
mkdir -p "$dest"
rsync -aL --exclude='*.dbg' --exclude='/.git*' --exclude=/resources/fonts/ --exclude=/resources/icons/src/ \
    --exclude=/l10n/templates/ --exclude=/ev_replay.py out/koreader/ "$dest/"
cd "$dest"
test -z "$(find . -type l -print -quit)"
lib=/work/root/target/usr/lib
loader=("$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$PWD/libs:$lib")
# Parsing 10 MB of source took 0.4 s of every launch. Keep names and line
# numbers: plugins find their directory through the chunk name. languages.py
# edits three files for the selected image and admission.py reads them back.
find . -type f -name '*.lua' ! -path ./reader.lua ! -path ./frontend/gettext.lua \
    ! -path ./frontend/ui/language.lua -printf '%P\0' | sort -z | while IFS= read -r -d '' file; do
    "${loader[@]}" ./luajit -bgd "$file" /work/reader/chunk.raw
    cmp -s -n 3 /work/reader/chunk.raw <(printf '\033LJ')
    cat /work/reader/chunk.raw >"$file"
done
rm /work/reader/chunk.raw
find . -type f -print0 | sort -z | xargs -0 sha256sum >/work/reader/manifest.sha256
# Real page engines, deterministic generated content and private cache.
export HOME=/tmp KO_HOME=/tmp/reader-data KO_MULTIUSER=1
mkdir "$KO_HOME"
printf 'hello\n' >/tmp/book.txt
"${loader[@]}" ./luajit reader.lua --help
BIRD_READER_CACHE=1 "${loader[@]}" ./luajit /recipe/check-reader.lua
mkdir /tmp/reader-notes
KO_HOME=/tmp/reader-notes BIRD_READER_DATA=1 "${loader[@]}" ./luajit /recipe/check-reader.lua
BIRD_READER_PIXELS=/tmp/page.raw BIRD_READER_INPUT=1 "${loader[@]}" ./luajit /recipe/check-reader.lua /tmp/book.txt
echo "394bb24cae063e6bdc7f66fb62f97b9ad548021935a0aee50742afe4cfba790f  /tmp/page.raw" | sha256sum -c -
sha256sum -c --quiet /work/reader/manifest.sha256
