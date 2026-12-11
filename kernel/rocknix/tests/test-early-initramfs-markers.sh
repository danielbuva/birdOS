#!/bin/sh
# Exercise the production rewrite and its build assertions without ROCKNIX inputs.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
PAYLOAD=$(mktemp -d "${TMPDIR:-/tmp}/bird-init.XXXXXX")
trap 'rm -rf "$PAYLOAD"' EXIT
OFFICIAL_INIT=$PAYLOAD/official
fail() { echo "$*" >&2; exit 1; }
cat >"$OFFICIAL_INIT" <<'EOF'
mount_flash() {
  if [ -f /flash/post-flash.sh ]; then
    . /flash/post-flash.sh
  fi
}
hidecursor
for BOOT_STEP in mount_flash cleanup_flash mount_sysroot mount_storage prepare_sysroot
do
  ${BOOT_STEP}
done
# move some special filesystems
EOF
sed -n '/^# Inject three fixed calls/,/^cp -fp /{ /^cp -fp /!p; }' \
    "$ROOT/kernel/rocknix/build-stock-root-early-initramfs.sh" >"$PAYLOAD/rewrite"
. "$PAYLOAD/rewrite"
sh -n "$PAYLOAD/init"
sed -n '/bird-init step=/p; /bird-card-mode.sh check/p; /if ! \. \/bird-release-loader.sh/p' \
    "$PAYLOAD/init" >"$PAYLOAD/actual"
cat >"$PAYLOAD/expected" <<'EOF'
  printf "bird-init step=card_mode\n" >/dev/kmsg || :
  /bird-card-mode.sh check
    printf "bird-init step=release_loader\n" >/dev/kmsg || :
    if ! . /bird-release-loader.sh; then
    printf "bird-init step=release_loader_done\n" >/dev/kmsg || :
  printf "bird-init step=%s\n" "$BOOT_STEP" >/dev/kmsg || :
printf "bird-init step=done\n" >/dev/kmsg || :
EOF
diff -u "$PAYLOAD/expected" "$PAYLOAD/actual"
