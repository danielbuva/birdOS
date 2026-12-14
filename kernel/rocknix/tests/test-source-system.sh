#!/bin/bash
# No source archives, SDK, container engine, vault or hardware required.
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=tools/system
for script in "$dir"/*.sh; do bash -n "$script"; done
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ { exit 1 }
    $2 !~ /^[a-z][a-z0-9.-]+$/ || seen[$2]++ { exit 1 }
    $3 !~ /^https:\/\// { exit 1 }
    /codeload.github.com/ && (length($NF) < 40 || substr($NF,length($NF)-39) !~ /^[a-f0-9]+$/) { exit 1 }
    END { if (!seen["buildroot.tar.xz"] || !seen["patches.tgz"]) exit 1 }
' "$dir/sources"
for option in aarch64 cortex_a53 TOOLCHAIN_BUILDROOT_GLIBC TOOLCHAIN_BUILDROOT_CXX \
    DOWNLOAD_FORCE_CHECK_HASHES REPRODUCIBLE INIT_SYSTEMD PACKAGE_XKEYBOARD_CONFIG \
    PACKAGE_MESA3D_GALLIUM_DRIVER_PANFROST PACKAGE_MESA3D_GALLIUM_DRIVER_KMSRO \
    PACKAGE_WLROOTS_XWAYLAND PACKAGE_WIREPLUMBER PACKAGE_PIPEWIRE PACKAGE_SBC \
    PACKAGE_SDL2_KMSDRM PACKAGE_IWD PACKAGE_NETWORK_MANAGER PACKAGE_COREUTILS; do
    grep -qx "BR2_$option=y" "$dir/rg34xx_sp_defconfig"
done
grep -qx '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set' "$dir/rg34xx_sp_defconfig"
for applet in STAT UDHCPD; do grep -qx "CONFIG_$applet=y" "$dir/busybox.fragment"; done
export BIRD_SOURCE_DIR
BIRD_SOURCE_DIR=$(mktemp -d)
trap 'rm -rf "$BIRD_SOURCE_DIR"' EXIT
echo partial >"$BIRD_SOURCE_DIR/buildroot.tar.xz"
for mode in check base; do
    if "$dir/build.sh" "$mode" >"$BIRD_SOURCE_DIR/log" 2>&1; then exit 1; fi
    grep -q 'buildroot.tar.xz: FAILED' "$BIRD_SOURCE_DIR/log"
done
# A defconfig request silently ignored by Kconfig is not a build.
cp "$dir/rg34xx_sp_defconfig" "$BIRD_SOURCE_DIR/config"
sed '/BR2_PACKAGE_XKEYBOARD_CONFIG/d' "$BIRD_SOURCE_DIR/config" >"$BIRD_SOURCE_DIR/resolved"
bash "$dir/check-config.sh" "$BIRD_SOURCE_DIR/config" "$BIRD_SOURCE_DIR/config"
if bash "$dir/check-config.sh" "$BIRD_SOURCE_DIR/config" "$BIRD_SOURCE_DIR/resolved" 2>"$BIRD_SOURCE_DIR/log"; then
    exit 1
fi
grep -q BR2_PACKAGE_XKEYBOARD_CONFIG "$BIRD_SOURCE_DIR/log"
