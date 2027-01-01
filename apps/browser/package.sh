#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# package.sh WEBKIT BUILD SYSROOT OUT: our own programs, the engine and its libraries, as one app folder.
set -euo pipefail
webkit=$(realpath "$1") build=$(realpath "$2") sysroot=$(realpath "$3") out=$(realpath "$4")
here=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
root=$here/../..
libs=$sysroot/usr/lib/aarch64-linux-gnu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

DESTDIR=$tmp cmake --install "$build" >/dev/null
from=$tmp/app to=$tmp/new/app       # to: a small root of its own, for the font index
mkdir -p "$to"/{bin,lib/gio,libexec,share/fonts,share/fontcache,LICENSES}
cp -a "$from/lib"/libWPE*.so.* "$to/lib/"
cp -a "$from/lib/wpe-webkit-2.0" "$to/lib/"
mkdir "$to/libexec/wpe-webkit-2.0"
cp "$from"/libexec/wpe-webkit-2.0/WPE{Web,Network,GPU}Process "$to/libexec/wpe-webkit-2.0/"

cc=(clang --target=aarch64-linux-gnu --sysroot="$sysroot" -fuse-ld=lld -mcpu=cortex-a53 -O2 -std=gnu11 -Wall -Wextra -Werror
    -Wl,--gc-sections,-z,pack-relative-relocs)
if [[ ${BIRD_DEVICE:-} == rg35xxsp ]]; then
    cc+=(-DBIRD_CONTRACT_HEADER="\"$root/devices/rg35xxsp/bird-device-contract.h\"")
fi
python3 "$here/block.py" "$to/share/block.json"
flags=$(PKG_CONFIG_SYSROOT_DIR=$sysroot PKG_CONFIG_LIBDIR=$libs/pkgconfig:$sysroot/usr/share/pkgconfig \
    pkg-config --cflags --libs glib-2.0 gobject-2.0 gio-unix-2.0 libsoup-3.0 wayland-client xkbcommon)
includes=$from/include/wpe-webkit-2.0
"${cc[@]}" -o "$to/bin/starter" "$here/starter.c"
(cd "$here" && "${cc[@]}" ${BROWSER_TEST:+-DBROWSER_TEST} -DBLOCK_VERSION="\"$(sha256sum "$to/share/block.json" | cut -c1-12)\"" \
    -I"$includes" -I"$includes/wpe-platform" -I"$root/apps/kit" -I"$root/launcher" \
    -o "$to/bin/bird-browse" browse.c "$root/apps/kit/bird-kit.c" "$root/apps/kit/qrcodegen.c" \
    -L"$to/lib" -l:libWPEWebKit-2.0.so.1 $flags -lm)

# Letters, with their index made now, so that no start looks for fonts. app.py sets every time to 0.
cp "$sysroot"/usr/share/fonts/truetype/liberation/Liberation{Sans,Serif,Mono}-{Regular,Bold,Italic,BoldItalic}.ttf \
    "$sysroot"/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf "$to/share/fonts/"
cp "$here/fonts.conf" "$to/share/"
touch -d @0 "$to"/share/fonts/* "$to/share/fonts"
FONTCONFIG_FILE=/app/share/fonts.conf fc-cache -y "$tmp/new" -f -s 2>/dev/null
[ -n "$(ls "$to/share/fontcache"/*cache* 2>/dev/null)" ] || { echo "no font index" >&2; exit 1; }

# The libraries birdOS doesn't promise, and theirs.
cp "$libs/gio/modules/libgiognutls.so" "$to/lib/gio/"
"$here/icu.sh" "$(ls "$libs"/libicudata.so.*.* | head -1)" "$to/lib/$(basename "$(ls "$libs"/libicudata.so.?? )")"
promised=$(sed '/^#/d' "$root/tools/apps/system-1.txt")
while :; do
    more=
    while read -r name; do
        grep -qxF "$name" <<<"$promised" && continue
        [ ! -e "$to/lib/$name" ] || continue
        cp -L "$libs/$name" "$to/lib/$name"
        more=yes
    done < <(find "$to" -type f \( -name '*.so*' -o -path '*/bin/*' -o -path '*/libexec/*' \) -exec llvm-readelf -d {} + 2>/dev/null |
        sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | sort -u)
    [ -n "$more" ] || break
done
find "$to" -type f \( -name '*.so*' -o -path '*/bin/*' -o -path '*/libexec/*' \) -exec llvm-strip --strip-unneeded {} \;

# Whose work this is.
cp "$root/LICENSE" "$to/LICENSES/GPL-2.0.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$to/LICENSES/qrcodegen-MIT.txt"
cat "$webkit/Source/WebCore/LICENSE-LGPL-2.1" "$webkit/Source/WebCore/LICENSE-APPLE" >"$to/LICENSES/WebKit.txt"
cp "$webkit/Source/ThirdParty/skia/LICENSE" "$to/LICENSES/Skia.txt"
# The license of an Ubuntu package, and which source it was built from, for
# tools/system/source-bundle.py --ubuntu.
noted() {
    cp -L "$sysroot/usr/share/doc/$1/copyright" "$to/LICENSES/$1.txt"
    local log=$sysroot/usr/share/doc/$1/changelog.Debian.gz
    [ -e "$log" ] || log=$sysroot/usr/share/doc/$1/changelog.gz
    zcat "$log" | sed -n '1s/^\([^ ]*\) (\([^)]*\)).*/\1 \2/p' | grep . >>"$to/LICENSES/ubuntu-sources.txt"
}
for package in glib-networking fonts-liberation fonts-dejavu-core; do
    noted "$package"
done
for file in "$to"/lib/*.so.*; do
    name=$(basename "$file")
    base=${name%%.so*} number=${name##*.so.} package=
    case $name in   # Debian names a package after its library, but not these
        libWPE*) continue ;;
        libicu*) base=libicu ;;
        libbrotli*) base=libbrotli ;;
        libg*-2.0.so.0) base=libglib2.0 ;;
        libharfbuzz.so.0) number=0b ;;
        libgssapi_krb5*|libcom_err*) base=${base/_/-} ;;
    esac
    for guess in "$base" "$base$number" "$base-$number"; do
        for end in "" t64; do
            [ ! -e "$sysroot/usr/share/doc/$guess$end/copyright" ] || package=$guess$end
        done
    done
    [ -n "$package" ] || { echo "no license found for $name" >&2; exit 1; }
    noted "$package"
done
cp -a "$to/." "$out/"
