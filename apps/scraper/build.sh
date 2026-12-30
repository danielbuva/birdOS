#!/bin/bash
# Fill the package folder $1. Runs beside the sources upstream.tsv names.
# CC is an AArch64 compiler for musl, CPU the way it names the A53, AR and
# RANLIB its archiver. The program is static: a birdOS without Wi-Fi parts has
# no curl or certificates to share, and one that has them may change them.
#
# PICTURE_INDEX takes a ready picture-index.bin. Without it the file list of
# today's collections is fetched, names only, and Wikidata is asked for details.
set -eu
out=$1
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
src=$PWD
cc=${CC:-aarch64-linux-musl-gcc}
cpu=${CPU:--mcpu=cortex-a53}
ar=${AR:-aarch64-linux-musl-ar}
ranlib=${RANLIB:-aarch64-linux-musl-ranlib}
jobs=$(nproc 2>/dev/null || sysctl -n hw.ncpu)
flags="$cpu -O2 -ffunction-sections -fdata-sections"
all=$src/static
mkdir -p "$out/bin" "$out/LICENSES" "$all/include" "$all/lib"

# objects NAME FILE...: compile side by side into libNAME.a
objects() {
	local name=$1
	shift
	mkdir -p "$all/$name"
	printf '%s\n' "$@" | xargs -P "$jobs" -I{} sh -c \
		'o=$1/$(basename "$2" .c).o; shift 2; exec "$@" -o "$o"' - "$all/$name" {} \
		$cc $flags $include -c {}
	rm -f "$all/lib/lib$name.a"
	$ar rcs "$all/lib/lib$name.a" "$all/$name"/*.o
	$ranlib "$all/lib/lib$name.a"
}

cd "$src/zlib"
include="-DHAVE_UNISTD_H=1 -I."
objects z ./*.c
cp zlib.h zconf.h "$all/include"

# Reading only, with libpng's own NEON row filters.
cd "$src/libpng"
cp scripts/pnglibconf.h.prebuilt pnglibconf.h
include="-DPNG_ARM_NEON_OPT=2 -I. -I$all/include"
objects png png.c pngerror.c pngget.c pngmem.c pngpread.c pngread.c pngrio.c pngrtran.c pngrutil.c \
	pngset.c pngtrans.c pngwio.c pngwrite.c pngwtran.c pngwutil.c \
	arm/arm_init.c arm/filter_neon_intrinsics.c arm/palette_neon_intrinsics.c
cp png.h pngconf.h pnglibconf.h "$all/include"

cd "$src/mbedtls"
include="-Iinclude -Ilibrary"
objects mbedtls library/*.c
for part in mbedx509 mbedcrypto; do	# the names curl asks for: all of it is in the one above
	$ar rcs "$all/lib/lib$part.a"
done
cp -R include/mbedtls include/psa "$all/include"

# JPEG for the sources that have no PNG, decoding only as far as the linker keeps.
cmake -S "$src/libjpeg-turbo" -B "$src/libjpeg-turbo/out" -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
	-DCMAKE_C_COMPILER="$cc" -DCMAKE_AR="$(command -v "$ar")" -DCMAKE_RANLIB="$(command -v "$ranlib")" \
	-DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="$flags" -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY \
	-DENABLE_SHARED=OFF -DWITH_TURBOJPEG=OFF -DWITH_TOOLS=OFF -DWITH_TESTS=OFF >/dev/null
cmake --build "$src/libjpeg-turbo/out" -j"$jobs" --target jpeg-static >/dev/null
cp "$src/libjpeg-turbo/out/libjpeg.a" "$all/lib"
cp "$src/libjpeg-turbo"/src/jpeglib.h "$src/libjpeg-turbo"/src/jmorecfg.h "$src/libjpeg-turbo"/src/jerror.h \
	"$src/libjpeg-turbo/out/jconfig.h" "$all/include"

# curl with HTTPS downloads and nothing else.
mkdir -p "$src/curl/out"
cd "$src/curl/out"
CC="$cc" AR="$ar" RANLIB="$ranlib" CFLAGS="$flags" CPPFLAGS="-I$all/include" LDFLAGS="-L$all/lib" \
	../configure --quiet --host=aarch64-linux-musl --disable-shared --enable-static --disable-dependency-tracking \
	--with-mbedtls="$all" --without-ca-bundle --without-ca-path --with-zlib="$all" \
	--without-brotli --without-zstd --without-libpsl --without-libidn2 --without-nghttp2 --without-libssh2 \
	--disable-ftp --disable-file --disable-ldap --disable-ldaps --disable-rtsp --disable-dict --disable-telnet \
	--disable-tftp --disable-pop3 --disable-imap --disable-smtp --disable-gopher --disable-mqtt \
	--disable-ipfs --disable-websockets --disable-proxy --disable-cookies --disable-aws --disable-doh \
	--disable-netrc --disable-mime --disable-form-api --disable-unix-sockets --disable-alt-svc --disable-hsts \
	--disable-basic-auth --disable-bearer-auth --disable-digest-auth --disable-kerberos-auth \
	--disable-negotiate-auth --disable-verbose --disable-manual --disable-docs --enable-threaded-resolver
make -s -j"$jobs" -C lib libcurl.la
cp lib/.libs/libcurl.a "$all/lib"

cd "$src"
layout=
if [[ ${BIRD_DEVICE:-} == rg35xx?* ]]; then layout=-DKIT_STATUS_SPACING; fi
# shellcheck disable=SC2086
$cc $flags -std=gnu11 -Wno-parentheses -static -s -Wl,--gc-sections -DCURL_STATICLIB \
	-I"$repo/apps/kit" -I"$repo/tools/phone" -I"$src/curl/include" -I"$all/include" \
	${layout:+"$layout"} -o "$out/bin/scraper" "$here/bird-scraper.c" "$repo/apps/kit/bird-kit.c" "$repo/apps/kit/qrcodegen.c" \
	-L"$all/lib" -lcurl -lmbedtls -lpng -ljpeg -lz -lm -lpthread

# What birdOS runs by itself (app.tsv), which takes no argument from there.
for word in auto ask job; do
	printf '#!/bin/sh\nexec "$BIRD_APP/bin/scraper" --%s\n' "$word" >"$out/bin/$word"
	chmod 755 "$out/bin/$word"
done

# The certificates: Mozilla's list, as Python's certifi carries it.
python3 -I - "$src"/certifi/*.whl "$out/cacert.pem" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as wheel, open(sys.argv[2], "wb") as out:
    out.write(wheel.read("certifi/cacert.pem"))
PY
if [ -n "${PICTURE_INDEX:-}" ]; then
	cp "$PICTURE_INDEX" "$out/picture-index.bin"
else
	python3 "$here/picture-index.py" --work "$src/names" --out "$out/picture-index.bin"
fi

cp "$repo/LICENSE" "$out/LICENSES/GPL-2.0"
cp "$src/zlib/LICENSE" "$out/LICENSES/zlib"
cp "$src/libpng/LICENSE" "$out/LICENSES/libpng"
cp "$src/libjpeg-turbo/LICENSE.md" "$out/LICENSES/libjpeg-turbo"
cp "$src/mbedtls/LICENSE" "$out/LICENSES/mbedtls"
cp "$src/curl/COPYING" "$out/LICENSES/curl"
sed -n '1,/\*\//p' "$repo/apps/kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT"
cat >"$out/LICENSES/DATA" <<'TXT'
picture-index.bin: made from the name lists of libretro-database,
https://github.com/libretro/libretro-database, CC BY-SA 4.0,
https://creativecommons.org/licenses/by-sa/4.0/ and the file names of
https://github.com/libretro-thumbnails, with facts from https://www.wikidata.org
(CC0). Changed: matched to picture names, joined, shortened and packed. picture-index.bin is under CC BY-SA 4.0 as well.

cacert.pem: Mozilla's certificate list as packaged by certifi,
https://github.com/certifi/python-certifi, MPL-2.0,
https://www.mozilla.org/MPL/2.0/
TXT
