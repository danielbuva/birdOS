#!/bin/bash
# Prepare a fresh Linux VM (Debian/Ubuntu, x86-64 or arm64) for birdOS builds,
# guest boots and the full host suite. No device access. Without root it
# skips apt, Docker and binfmt and installs Python modules for the user.
#
#   tools/cloud/bootstrap.sh doctor   report what this VM can and cannot run
#   tools/cloud/bootstrap.sh setup    install packages, start Docker, register
#                                     arm64/armhf emulation, place test inputs
#   tools/cloud/bootstrap.sh inputs   only place the pinned test inputs
#
# Test inputs come from $BIRD_TEST_INPUTS (a tar of the two trees) or a
# release asset cloud-test-inputs-20260701.tar.xz on danielbuva/birdOS, or are
# assembled automatically from the pinned official ROCKNIX disk image.
# Each is checked against the tree digest below (the SHA-256 of
# tools/cloud/test-inputs.manifest).
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
cmd=${1:-doctor}

INPUTS_NAME=cloud-test-inputs-20260701.tar.xz
INPUTS_TREES=(rocknix-system-exact-20260701 rocknix-official-initramfs-20260701)
INPUTS_DIGEST=0068e64e1eef61646535f6be6fc242b55bf4a95078e5352e9a19a398aa4c66ca
ROCKNIX_IMAGE_URL=https://github.com/ROCKNIX/distribution/releases/download/20260701/ROCKNIX-H700.aarch64-20260701-DDR4.img.gz
ROCKNIX_IMAGE_SHA=5b26c704ddab59e61eb7ead115879ad5370c20973be7118b823e32726bed24dc
UBOOT_SHA=03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654
UBOOT_URL=https://codeload.github.com/u-boot/u-boot/tar.gz/refs/tags/v2026.01
UBOOT_PATH=$HOME/rocknix-distribution-20260701/sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz

APT_PACKAGES=(clang lld llvm squashfs-tools e2fsprogs dosfstools mtools
    cpio zstd xz-utils lz4 curl git python3 python3-pip qemu-system-arm qemu-user
    qemu-user-static binfmt-support patch make gcc device-tree-compiler
    gcc-aarch64-linux-gnu bison flex swig python3-dev python3-setuptools libssl-dev libgnutls28-dev uuid-dev)
PIP_PACKAGES=('tuf==7.0.1' 'securesystemslib[crypto]==1.3.1' 'playwright==1.62.0' 'unicorn==2.1.1')

as_root() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo -n "$@"; fi; }
have_root() { [ "$(id -u)" = 0 ] || sudo -n true 2>/dev/null; }
ok() { printf 'ok    %s\n' "$*"; }
no() { printf 'MISS  %s\n' "$*"; missing=$((missing + 1)); }
warn() { printf 'warn  %s\n' "$*"; }

docker_up() { docker info >/dev/null 2>&1; }

start_docker() {
    docker_up && return 0
    command -v docker >/dev/null || return 1
    if command -v systemctl >/dev/null && systemctl is-system-running >/dev/null 2>&1; then
        as_root systemctl start docker
    else
        as_root sh -c 'nohup dockerd >/var/log/dockerd.log 2>&1 &'
    fi
    for _ in $(seq 30); do docker_up && return 0; sleep 1; done
    return 1
}

register_binfmt() {
    [ "$(uname -m)" = aarch64 ] && return 0  # native arm64; armhf runs on most arm64 hosts
    [ -e /proc/sys/fs/binfmt_misc/register ] || as_root mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
    for arch in aarch64 arm; do
        [ -e /proc/sys/fs/binfmt_misc/qemu-$arch ] && continue
        conf=/usr/lib/binfmt.d/qemu-$arch.conf
        if [ -f "$conf" ]; then
            as_root sh -c "cat '$conf' >/proc/sys/fs/binfmt_misc/register"
        else
            docker_up && docker run --rm --privileged tonistiigi/binfmt --install arm64,arm >/dev/null
        fi
    done
}

place_uboot() {
    if [ -f "$UBOOT_PATH" ] && echo "$UBOOT_SHA  $UBOOT_PATH" | sha256sum -c --status; then return 0; fi
    mkdir -p "$(dirname "$UBOOT_PATH")"
    local cached=${BIRD_SOURCE_DIR:-$repo/kernel/work/composition}/boot/uboot.tgz
    if [ -f "$cached" ]; then cp "$cached" "$UBOOT_PATH.part"
    else curl --proto '=https' -fsSL --retry 3 "$UBOOT_URL" -o "$UBOOT_PATH.part" || return 1; fi
    echo "$UBOOT_SHA  $UBOOT_PATH.part" | sha256sum -c --status || { rm -f "$UBOOT_PATH.part"; return 1; }
    mv "$UBOOT_PATH.part" "$UBOOT_PATH"
}

inputs_ok() {
    [ -d "$repo/kernel/work/${INPUTS_TREES[0]}" ] &&
        [ "$(python3 -B "$here/tree_digest.py" "$repo/kernel/work" "${INPUTS_TREES[@]}")" = "$INPUTS_DIGEST" ]
}

from_official_image() (
    local work=$1 cache tool
    for tool in curl mcopy unsquashfs cpio; do
        command -v "$tool" >/dev/null || { warn "ROCKNIX input replay needs $tool"; return 1; }
    done
    # One compressed download plus a disposable FAT and squashfs copy.
    if [ "$(df -Pk "$work" | awk 'NR==2 {print $4}')" -lt 5242880 ]; then
        warn 'ROCKNIX input replay needs 5 GiB of free disk'
        return 1
    fi
    cache=$(mktemp -d "$work/.download.XXXXXX") || return 1
    trap 'rm -rf "$cache"' EXIT
    curl --proto '=https' --proto-redir '=https' -fLSs --retry 2 "$ROCKNIX_IMAGE_URL" \
        -o "$cache/ROCKNIX.img.gz" || return 1
    python3 -B "$here/test_inputs.py" from-image "$cache/ROCKNIX.img.gz" "$ROCKNIX_IMAGE_SHA" "$work"
)

place_inputs() {
    inputs_ok && return 0
    local work=$repo/kernel/work stage
    mkdir -p "$work"
    stage=$(mktemp -d "$work/.inputs.XXXXXX")
    if [ -n "${BIRD_TEST_INPUTS:-}" ]; then
        if ! tar -xf "$BIRD_TEST_INPUTS" -C "$stage"; then rm -rf "$stage"; return 1; fi
    elif command -v gh >/dev/null; then
        local id
        id=$(gh api 'repos/danielbuva/birdOS/releases?per_page=100' \
            --jq ".[] | .assets[] | select(.name == \"$INPUTS_NAME\") | .id" 2>/dev/null | head -n 1)
        [ -n "$id" ] && gh api "repos/danielbuva/birdOS/releases/assets/$id" \
            -H 'Accept: application/octet-stream' | tar -xf - -C "$stage"
    fi
    if [ "$(python3 -B "$here/tree_digest.py" "$stage" "${INPUTS_TREES[@]}" 2>/dev/null)" != "$INPUTS_DIGEST" ]; then
        rm -rf "$stage"
        [ -z "${BIRD_TEST_INPUTS:-}" ] || return 1
        from_official_image "$work"
        return
    fi
    for tree in "${INPUTS_TREES[@]}"; do rm -rf "${work:?}/$tree"; mv "$stage/$tree" "$work/$tree"; done
    rm -rf "$stage"
}

setup() {
    if ! have_root; then
        warn 'no root: skipping apt, Docker and binfmt. Install tools under $HOME (see README)'
    elif command -v apt-get >/dev/null; then
        as_root apt-get update -q
        DEBIAN_FRONTEND=noninteractive as_root apt-get install -y -q "${APT_PACKAGES[@]}" ||
            warn 'some packages failed; see doctor'
        # Ubuntu 24.04 names the ASan runtime after the clang major version.
        local major
        major=$(clang --version 2>/dev/null | sed -n 's/.*clang version \([0-9]*\).*/\1/p' | head -n 1)
        [ -n "$major" ] && DEBIAN_FRONTEND=noninteractive as_root apt-get install -y -q "libclang-rt-$major-dev" >/dev/null 2>&1
        command -v docker >/dev/null || DEBIAN_FRONTEND=noninteractive as_root apt-get install -y -q docker.io ||
            warn 'Docker is not installable here'
    else
        warn 'not a Debian/Ubuntu host: install the packages listed in tools/cloud/README.md'
    fi
    local user=()
    have_root || user=(--user)
    python3 -m pip install -q "${user[@]}" "${PIP_PACKAGES[@]}" 2>/dev/null ||
        python3 -m pip install -q "${user[@]}" --break-system-packages "${PIP_PACKAGES[@]}" || warn 'pip install failed'
    if have_root; then
        python3 -m playwright install --with-deps chromium >/dev/null 2>&1 || warn 'Chromium for the configurator tests did not install'
        start_docker || warn 'Docker daemon not running: builds and guest tests need it'
        register_binfmt || warn 'arm64/armhf emulation not registered'
    else
        python3 -m playwright install chromium >/dev/null 2>&1 || warn 'Chromium for the configurator tests did not install'
    fi
    place_uboot || warn 'pinned U-Boot source not fetched'
    place_inputs || warn "pinned ROCKNIX test inputs not placed (set BIRD_TEST_INPUTS or use tools/cloud/test_inputs.py)"
    doctor
}

reach() {  # any HTTP answer from the host itself; a refused proxy tunnel gives 000
    local code
    code=$(curl -sS -o /dev/null -m 15 -w '%{http_code}' "https://$1/" 2>/dev/null)
    [ -n "$code" ] && [ "$code" != 000 ]
}

doctor() {
    missing=0
    local arch cores mem disk
    arch=$(uname -m) cores=$(nproc) mem=$(awk '/MemTotal/ {printf "%d", $2/1048576}' /proc/meminfo)
    disk=$(df -Pk "$repo" | awk 'NR==2 {printf "%d", $4/1048576}')
    echo "host: $arch, $cores cores, ${mem} GiB RAM, ${disk} GiB free at $repo"
    if [ "$arch" = aarch64 ]; then ok 'native arm64: builder containers run at full speed'
    else warn "x86-64: arm64 builder containers run under qemu-user (several times slower)"; fi
    have_root || warn 'no root: rootless lanes only (no Docker builder, no binfmt)'
    [ "$mem" -ge 8 ] || warn 'under 8 GiB RAM'
    for tool in clang ld.lld llvm-readelf python3 unsquashfs mksquashfs mkfs.ext4 mkfs.vfat cpio zstd lz4 qemu-system-aarch64 qemu-aarch64; do
        command -v "$tool" >/dev/null && ok "$tool" || no "$tool"
    done
    echo 'int main(void){return 0;}' | clang -x c -fsanitize=address -o /tmp/bird-asan-probe - 2>/dev/null &&
        ok 'clang ASan runtime' || no 'clang ASan runtime (libclang-rt-dev)'
    rm -f /tmp/bird-asan-probe
    python3 -c 'import tuf, securesystemslib, playwright' 2>/dev/null && ok 'python test modules' || no 'python test modules'
    if docker_up; then
        ok "Docker daemon ($(docker info --format '{{.Driver}}' 2>/dev/null))"
        docker run --rm --platform linux/arm64 --pull missing ubuntu:24.04 true >/dev/null 2>&1 &&
            ok 'arm64 containers' || no 'arm64 containers (binfmt/qemu-user-static)'
        docker run --rm --platform linux/arm/v7 --pull missing ubuntu:24.04 true >/dev/null 2>&1 &&
            ok 'armhf containers (saves-armhf, apps-armhf)' || no 'armhf containers'
        local vols
        vols=$(docker volume ls -q | grep -E '^bird-' | tr '\n' ' ')
        [ -n "$vols" ] && echo "      build volumes: $vols"
    else
        no 'Docker daemon: tools/system/build.sh, boot-test and update tests need it'
    fi
    { [ -f "$UBOOT_PATH" ] && echo "$UBOOT_SHA  $UBOOT_PATH" | sha256sum -c --status; } && ok 'pinned U-Boot v2026.01 source' || no 'pinned U-Boot v2026.01 source'
    inputs_ok && ok 'pinned ROCKNIX test inputs' || no 'pinned ROCKNIX test inputs (README: Pinned test inputs)'
    # Source hosts named by the locks, plus Buildroot's mirror and the builder image's apt.
    local hosts
    hosts=$(cat "$repo"/tools/system/{sources,boot.sources,armhf.sources,providers.sources,reader.sources} 2>/dev/null |
        awk '{print $3}' | awk -F/ 'NF > 2 {print $3}' | sort -u)
    hosts=$(printf '%s\n' $hosts sources.buildroot.net ports.ubuntu.com snapshot.ubuntu.com registry-1.docker.io cdn.playwright.dev | sort -u)
    local blocked=()
    for host in $hosts; do reach "$host" || blocked+=("$host"); done
    if [ ${#blocked[@]} = 0 ]; then ok 'every pinned source host is reachable'
    else no "unreachable source hosts: ${blocked[*]}"; fi
    if command -v gh >/dev/null && gh api user --jq .login >/dev/null 2>&1; then ok 'gh signed in'; else warn 'gh not signed in'; fi
    echo
    if [ "$missing" = 0 ]; then echo 'Everything needed for builds, guest tests and host tests is here.'
    else echo "$missing item(s) missing. See tools/cloud/README.md for what each one blocks."; fi
    return 0
}

case "$cmd" in
    doctor) doctor ;;
    setup) setup ;;
    inputs) place_uboot; place_inputs && ok 'pinned test inputs placed' || { no 'pinned test inputs'; exit 1; } ;;
    *) sed -n '2,13p' "$0"; exit 2 ;;
esac
