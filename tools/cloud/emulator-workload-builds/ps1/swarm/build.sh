#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Build the original swarm using the existing verified cube support builds.
# Inputs must already be present in the parent PS1 build's cache layout.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
parent=$(cd "$here/.." && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
work=$(realpath -m "${1:?usage: bash ps1/swarm/build.sh OUTSIDE_REPO_DIR}")
case "$work/" in "$repo/"*) echo "output must be outside repository" >&2; exit 2;; esac
export LC_ALL=C LANG=C TZ=UTC
# Fail closed on missing exact inputs before the parent builder can fetch.
(cd "$work/cache/source" && sha256sum -c "$parent/source.sha256")
while IFS=$'\t' read -r sha path; do
    package="$work/cache/debs/${path##*/}"
    echo "$sha  $package" | sha256sum -c -
    dpkg-deb --contents "$package" > "$package.contents"
    if grep -Ei '(bios|firmware|bootrom|[.]rom$|[.]wav$|[.]mp3$|[.]ogg$|[.]mid$|[.]flac$|[.]png$|[.]jpg$|[.]avi$|[.]mp4$)' "$package.contents"; then
        echo "unexpected package firmware/media path" >&2
        exit 2
    fi
done < "$parent/toolchain.tsv"
bash "$parent/build.sh" "$work"
# One shared original logic implementation, not a duplicate port.
world="$here/../../n64/swarm/scene.c"
python3 - "$world" "$work/world.h" <<'PY'
from pathlib import Path
import hashlib, sys
b = Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(b).hexdigest() == "60ff3b6b1ebf8c2a00393df15e413dd97dd40a2336799ce598b9199c62e6bc5d"
assert b.count(b"#ifdef HOST_TEST\n") == 1
prefix = b.split(b"#ifdef HOST_TEST\n", 1)[0]
Path(sys.argv[2]).write_bytes(prefix)
PY
gcc -std=c11 -O2 -Wall -Wextra -Werror -DHOST_TEST "$world" -o "$work/host-logic"
"$work/host-logic" > "$work/logic-1.txt"
"$work/host-logic" > "$work/logic-2.txt"
cmp "$work/logic-1.txt" "$work/logic-2.txt"
cat "$work/logic-1.txt"
tool="$work/toolchain"
export PATH="$tool/usr/bin:$PATH"
export LD_LIBRARY_PATH="$tool/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cc="$tool/usr/bin/mipsel-linux-gnu-gcc-14"
flags=(-g -O3 -DNDEBUG -Wall -Wa,--strip-local-absolute -ffreestanding
       -fno-builtin -fno-pic -fno-pie -nostdlib -fdata-sections -ffunction-sections
       -fsigned-char -fno-strict-overflow -march=r3000 -mabi=32 -mfp32
       -mno-mt -mno-llsc -mno-abicalls -mgpopt -mno-extern-sdata -G8
       -mno-check-zero-division -Isrc -Isrc/libc)
for n in 1 2; do (
    cd "$work/build-$n"
    cp "$here/scene.c" "$work/world.h" .
    "$cc" "${flags[@]}" -std=gnu17 -c scene.c -o obj/swarm.o
    "$cc" -march=r3000 -mabi=32 -mfp32 -mno-abicalls -G8 -no-pie -static -nostdlib \
       -Wl,-gc-sections -Tcmake/executable.ld obj/swarm.o obj/src_common_gpu.c.o obj/src_common_trig.c.o libsupport.a -lgcc -o swarm.elf
    python3 -B tools/convertExecutable.py swarm.elf swarm.exe
    sha256sum -c "$here/output.sha256"
); done
cmp "$work/build-1/swarm.exe" "$work/build-2/swarm.exe"
