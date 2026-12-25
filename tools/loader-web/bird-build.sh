#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Build only the standalone experiment and a line-number twin. No packaging.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd -P)
cd "$root"
test "$#" = 2 || { echo "Usage: $0 PACKAGE UBOOT_TGZ" >&2; exit 2; }
package=$(cd "$1" && pwd -P)
archive=$(cd "$(dirname "$2")" && pwd -P)/$(basename "$2")
out=$root/kernel/work/loader-web/bird
image=$(docker image inspect --format '{{.Id}}' bird-source-boot:2025.02.21)
pins=$root/tools/loader-web/inputs/bird-boot-tools.sha256
verify() {
    [ "$(shasum -a 256 "$2" | cut -d' ' -f1)" = "$1" ] || { echo "SHA-256 mismatch $2" >&2; exit 1; }
}
verify 2b333ab9a548b57e031c8c3b877324a62a776be684c6bd9a3d19f63857d96e81 "$pins"
verify 03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654 "$archive"
verify 2ba50dfd063623caaedd7f344522b2110c105f40ff6c0544ae11c0947342ce52 "$package/payload.bin"
# Run the unmodified main snapshot even if this analysis branch predates it.
rev=d367b012625fc47ea0ae6bee3beaeb2ee6a55f91
test "$(git rev-parse "$rev:kernel/bird-boot")" = 6e2d2a952323d074dcc766003c7546d0e9b2f8b1
test "$(git rev-parse "$rev:kernel/uboot-fast/panel")" = 4fba26e5b35e15bd55768f816810304f18f983b0
mkdir -p "$out"
source_dir=$(mktemp -d "$out/source.XXXXXX")
trap 'find "$source_dir" -depth -delete' EXIT
git archive "$rev" kernel/bird-boot kernel/uboot-fast/panel | tar -x -C "$source_dir"
(cd "$source_dir" && shasum -a 256 -c "$root/tools/loader-web/inputs/bird-boot.sha256")
active=$(docker ps --format '{{.Names}}')
# Only one small standalone payload, compiled one file at a time in an
# existing image. Bound it to a tenth of one CPU when other jobs are up.
quota=1
if [ -n "$active" ]; then quota=0.10; fi
echo "Standalone payload only, CPU quota $quota, image $image"
docker run --rm --init --pull=never --cpus="$quota" --memory=192m --memory-swap=192m --pids-limit=20 --name "loader-web-bird-$$" --network none --platform linux/arm64 \
    --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:rw,exec,nosuid,size=32m \
    -v "$source_dir/kernel/bird-boot:/repo/kernel/bird-boot:ro" \
    -v "$source_dir/kernel/uboot-fast/panel:/repo/kernel/uboot-fast/panel:ro" \
    -v "$pins:/input/tools.sha256:ro" -v "$archive:/input/uboot.tgz:ro" -v "$package/payload.bin:/input/payload.bin:ro" \
    -v "$out:/result:rw" -w /repo "$image" sh -eu -c '
    export LC_ALL=C TZ=UTC SOURCE_DATE_EPOCH=1782880730
    sha256sum -c /input/tools.sha256
    aarch64-linux-gnu-gcc -dumpfullversion
    export CROSS_COMPILE=aarch64-linux-gnu-
    kernel/bird-boot/build.sh /input/uboot.tgz /input/payload.bin 384 /result/release
    printf "%s\n" "#!/bin/sh" "exec aarch64-linux-gnu-gcc -g \"\$@\"" > /tmp/lines-gcc
    chmod +x /tmp/lines-gcc
    ln -s "$(command -v aarch64-linux-gnu-objcopy)" /tmp/lines-objcopy
    export CROSS_COMPILE=/tmp/lines-
    kernel/bird-boot/build.sh /input/uboot.tgz /input/payload.bin 384 /result/debug
    cd /result
    cmp release/bird-boot.bin debug/bird-boot.bin
    cmp release/bird-boot.dtb debug/bird-boot.dtb
    cmp /input/payload.bin release/uboot.bin
    cmp /input/payload.bin debug/uboot.bin
    sha256sum release/bird-boot.* debug/bird-boot.*'
