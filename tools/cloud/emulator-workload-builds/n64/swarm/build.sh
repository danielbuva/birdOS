#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Normal source-only libdragon SDK and original scene builds, no system install.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
if (( $# < 1 || $# > 2 )); then
    echo "usage: $0 NEW_OUTSIDE_REPO_DIR [previously verified SDK prefix]" >&2
    exit 2
fi
out=$(realpath -m "$1")
case "$out/" in "$repo/"*) echo "output must be outside the repository" >&2; exit 2;; esac
mkdir "$out"
export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1794939800
unset PYTHONOPTIMIZE
compiler_sha=fac8e6572493a66468b7d45df41b042f90b1a630ec96aa218bd5fb1f320a0a4d
sdk_rev=e356bf3f56f7afbf7e5246329562f145965cfdfc
sdk_tree=0e4c1bee6abcdce466ff3f206cb062e4ab0f43ee
if (( $# == 2 )); then
    export N64_INST
    N64_INST=$(realpath "$2")
else
    deb="$out/gcc-toolchain-mips64-amd64.deb"
    python3 -B "$here/../../fetch-verified.py" \
        https://github.com/DragonMinded/libdragon/releases/download/toolchain-continuous-prerelease/gcc-toolchain-mips64-amd64.deb \
        "$deb" "$compiler_sha"
    dpkg-deb --contents "$deb" > "$out/deb-contents.txt"
    if grep -Ei '(bios|ipl3|firmware|bootrom|[.]rom$|[.]bin$|[.]bmp$|[.]ttf$|[.]otf$|[.]wav$|[.]mp3$|[.]ogg$|[.]mid$|[.]flac$|[.]z64$|[.]n64$|[.]png$|[.]jpg$|[.]avi$|[.]mp4$|[.]zip$|[.]7z$)' "$out/deb-contents.txt"; then
        echo "unexpected firmware/media path" >&2
        exit 2
    fi
    mkdir "$out/compiler"
    dpkg-deb -x "$deb" "$out/compiler"
    export N64_INST="$out/compiler/opt/libdragon"
    sdk="$out/sdk-source"
    git init -q "$sdk"
    git -C "$sdk" remote add origin https://github.com/DragonMinded/libdragon.git
    git -C "$sdk" config remote.origin.promisor true
    git -C "$sdk" config remote.origin.partialclonefilter blob:none
    timeout 120 git -C "$sdk" -c protocol.version=2 fetch --depth 1 --filter=blob:none origin "$sdk_rev"
    test "$(git -C "$sdk" rev-parse FETCH_HEAD^{tree})" = "$sdk_tree"
    git -C "$sdk" cat-file --batch-all-objects --batch-check='%(objecttype)' > "$out/metadata-objects.txt"
    if grep -qx blob "$out/metadata-objects.txt"; then
        echo "server returned content before selection" >&2; exit 2
    fi
    cut -f2 "$here/sdk-objects.tsv" | sed 's|^|/|' > "$out/source.allow"
    git -C "$sdk" sparse-checkout init --no-cone
    git -C "$sdk" sparse-checkout set --no-cone --stdin < "$out/source.allow"
    timeout 120 git -C "$sdk" checkout --detach FETCH_HEAD
    test "$(git -C "$sdk" rev-parse HEAD)" = "$sdk_rev"
    python3 - "$sdk" "$here/sdk-objects.tsv" <<'PY'
from pathlib import Path
import hashlib, re, subprocess, sys
sdk=Path(sys.argv[1])
rows={}
for line in Path(sys.argv[2]).read_text().splitlines():
    sha, path=line.split("\t")
    p=Path(path)
    if not re.fullmatch("[0-9a-f]{40}",sha) or p.is_absolute() or ".." in p.parts:
        raise SystemExit("bad lock")
    assert path not in rows
    rows[path]=sha
actual={line.split()[1] for line in subprocess.check_output(
    ["git","-C",str(sdk),"cat-file","--batch-all-objects","--batch-check=%(objecttype) %(objectname)"],
    text=True,stderr=subprocess.DEVNULL).splitlines() if line.startswith("blob ")}
assert actual==set(rows.values()), "unexpected Git blob set"
for path,sha in rows.items():
    b=(sdk/path).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==sha,path
p=(sdk/"boot/bin/ipl3_prod.z64").read_bytes()
assert hashlib.sha256(p).hexdigest()=="7e4a1506edc288823d3cdbf5850a12e3a952b1d8ce0708cdda32e5a53c898c07"
s=(sdk/"tools/ipl3.h").read_text()
m=re.search(r"default_ipl3\[\]\s*=\s*\{(.*?)\};",s,re.S)
assert m
assert bytes(int(x,16) for x in re.findall(r"0x([0-9a-fA-F]{2})",m.group(1)))==p
PY
    export GIT_NO_LAZY_FETCH=1
    make -j6 -C "$sdk" install
    make -j6 -C "$sdk/tools" n64tool-install n64sym-install n64elfcompress-install ed64romconfig-install
fi
export PATH="$N64_INST/bin:$PATH"
mips64-elf-gcc --version
# Verify the exact tested SDK and host tooling, rather than silently
# using arbitrary installed libraries in the optional prefix mode.
(cd "$N64_INST" && sha256sum -c "$here/sdk-installed.sha256")
gcc -std=c11 -O2 -Wall -Wextra -Werror -DHOST_TEST "$here/scene.c" -o "$out/host-check"
"$out/host-check" > "$out/host-1.txt"
"$out/host-check" > "$out/host-2.txt"
cmp "$out/host-1.txt" "$out/host-2.txt"
for n in 1 2; do
    mkdir "$out/build-$n"
    cp "$here/scene.c" "$here/Makefile" "$out/build-$n/"
    make -j6 -C "$out/build-$n" all
    (cd "$out/build-$n" && sha256sum -c "$here/output.sha256")
done
cmp "$out/build-1/swarm.z64" "$out/build-2/swarm.z64"
cmp "$out/build-1/build/swarm.elf" "$out/build-2/build/swarm.elf"
python3 - "$out/build-1/swarm.z64" <<'PY'
import hashlib,sys
b=open(sys.argv[1],"rb").read()
assert hashlib.sha256(b[64:6344]).hexdigest()=="4bb3b85be13e4856a26e7c4d6106dc526191b3563922c83346fa8b6821b91a11"
print("standard independently licensed open IPL3 payload verified")
PY
