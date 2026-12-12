#!/bin/sh
# Exercise the production rewrite and its build assertions without ROCKNIX inputs.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
PAYLOAD=$(mktemp -d "${TMPDIR:-/tmp}/bird-init.XXXXXX")
trap 'rm -rf "$PAYLOAD"' EXIT
OFFICIAL_INIT=$PAYLOAD/official
fail() { echo "$*" >&2; exit 1; }
cat >"$OFFICIAL_INIT" <<'EOF'
is_key_pressed() {
  for evdev in /dev/input/event*; do
    evtest --query "$evdev" EV_KEY $1
    if [ $? -eq 10 ]; then return 0; fi
  done
  return 1
}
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

# Exercise the generated recovery function with private input fixtures.
mkdir "$PAYLOAD/input"
touch "$PAYLOAD/input/event0" "$PAYLOAD/input/event2" "$PAYLOAD/input/event4"
printf '%s\n' gpio-keys-volume >"$PAYLOAD/name"
sed -n '/^is_key_pressed() {/,/^}/p' "$PAYLOAD/init" |
    sed "s|/sys/class/input/event2/device/name|$PAYLOAD/name|g; s|/dev/input/|$PAYLOAD/input/|g" >"$PAYLOAD/keys"
. "$PAYLOAD/keys"
evtest() {
    [ "$1" = --query ] && [ "$3" = EV_KEY ] || fail 'invalid evtest arguments'
    printf '%s/%s\n' "${2##*/}" "$4" >>"$PAYLOAD/calls"
    case "${2##*/}" in
        event2) return "$VOLUME_STATUS" ;;
        event4) return 10 ;;
        *) return 0 ;;
    esac
}
check_keys() {
    VOLUME_STATUS=$1
    : >"$PAYLOAD/calls"
    result=0
    is_key_pressed "$2" || result=$?
    [ "$result" = "$3" ] || fail "unexpected recovery key status $result"
    [ "$(paste -sd ' ' "$PAYLOAD/calls")" = "$4" ] || fail 'unexpected recovery queries'
}
check_keys 0 114 1 'event2/114'
check_keys 10 114 0 'event2/114'
check_keys 10 115 0 'event2/115'
check_keys 1 114 0 'event2/114 event0/114 event2/114 event4/114'
touch "$PAYLOAD/input/event5"
check_keys 0 114 0 'event0/114 event2/114 event4/114'
rm "$PAYLOAD/input/event5"
printf '%s\n' gpio-keys-lid >"$PAYLOAD/name"
check_keys 0 114 0 'event0/114 event2/114 event4/114'
