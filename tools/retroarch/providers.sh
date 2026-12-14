#!/bin/bash
# Independent of the shipping filesystem. Runs in the offline GCC container.
set -euo pipefail
TC=/work/build.ROCKNIX-H700.aarch64/toolchain
export PATH=$TC/bin:$PATH SOURCE_DATE_EPOCH=1782864000
prefix=aarch64-rocknix-linux-gnu-
export CC=${prefix}gcc CXX=${prefix}g++ AR=${prefix}ar RANLIB=${prefix}ranlib
echo "088e5129e588d3491ee72d26c57e10637c6ebaeae083b6c4c50004401bd9996a  $TC/bin/$CC-15.2.0" | sha256sum -c -
export CFLAGS="-mcpu=cortex-a53+crc+fp+simd -O2"
export CXXFLAGS="$CFLAGS"
mkdir /tmp/gambatte /tmp/zlib
cd /tmp/gambatte
tar xzf /inputs/gambatte.tgz --strip-components=1
make -j8 -f Makefile.libretro platform=unix GIT_VERSION='" 6924c76ba0"'
${prefix}strip -o /out/gambatte_libretro.so gambatte_libretro.so
cp COPYING /out/Gambatte.COPYING
cd /tmp/zlib
tar xzf /inputs/zlib.tgz --strip-components=1
./configure --shared --prefix=/usr
make -j8 libz.so.1.3.1
${prefix}strip -o /out/libz.so.1.3.1 libz.so.1.3.1
cp LICENSE /out/zlib.LICENSE
cd /out
sha256sum gambatte_libretro.so libz.so.1.3.1
