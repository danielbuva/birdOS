#!/bin/sh
# Exercise the production rewrite and its build assertions without ROCKNIX inputs.
set -eu
if [ "${1-}" != --one ]; then
    BIRD_REST_SHELL=0 sh "$0" --one
    unset BIRD_REST_SHELL
    sh "$0" --one
    exit 0
fi
shift
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
PAYLOAD=$(mktemp -d "${TMPDIR:-/tmp}/bird-init.XXXXXX")
trap 'rm -rf "$PAYLOAD"' EXIT
OFFICIAL_INIT=$PAYLOAD/official
fail() { echo "$*" >&2; exit 1; }
cat >"$OFFICIAL_INIT" <<'EOF'
/usr/bin/busybox mkdir -p /dev
/usr/bin/busybox mkdir -p /proc
/usr/bin/busybox mkdir -p /sys
/usr/bin/busybox mkdir -p /tmp
/usr/bin/busybox mkdir -p /flash
/usr/bin/busybox mkdir -p /sysroot
/usr/bin/busybox mkdir -p /storage
/usr/bin/busybox mkdir -p /run
/usr/bin/busybox mkdir -p /update
/usr/bin/busybox mount -t devtmpfs devtmpfs /dev
/usr/bin/busybox mount -t proc proc /proc
/usr/bin/busybox mount -t sysfs sysfs /sys
/usr/bin/busybox mount -t tmpfs -o mode=755,size=20%,nr_inodes=800k,nosuid,nodev,strictatime tmpfs /run
. /functions 2>/dev/null
MACHINE_UID="$(probe serial)"
[ -z "${MACHINE_UID}" ] && MACHINE_UID="$(probe mac)"
clear >/dev/console
# script functions
debug_shell() {
  showcursor
  StartProgress spinner "Exporting storage... "
  StopProgress "done"
}
error() {
  echo "*** Error in ${BOOT_STEP}: $1: $2 ***" >&2
  debug_shell >&2
  return 1
}
mount_common() {
  mount "$1" "$2" && return 0
  StartProgress countdown "Power off in 3s... " 3 "NOW"
  poweroff
}
load_splash() { echo original; }
set_consolefont() {
  local hres
    hres="$(fbset 2>/dev/null | awk '/geometry/ { print $2 }')"
  printf '%s\n' "$hres"
}
is_key_pressed() {
  for evdev in /dev/input/event*; do
    evtest --query "$evdev" EV_KEY $1
    if [ $? -eq 10 ]; then return 0; fi
  done
  return 1
}
KEY_VOLUMEDOWN=114
KEY_VOLUMEUP=115
recovery_mode() {
  if ! is_key_pressed $KEY_VOLUMEDOWN; then
    return
  fi
  g=/sys/kernel/config/usb_gadget/msc
}
request_repair() {
  force_fsck
}
check_disks() {
  fsck_mock "$RUN_FSCK_DISKS"
      /usr/sbin/fsck -T -M -p -a ${RUN_FSCK_DISKS} >/dev/fsck.latest 2>&1
      FSCK_RET=$?
}
mount_flash() {
  mount_part "$boot" "/flash" "ro,noatime"
  if [ -f /flash/post-flash.sh ]; then
    . /flash/post-flash.sh
  fi
}
mount_sysroot() {
    mount_part "/flash/${IMAGE_SYSTEM}" "/sysroot" "ro,loop"
}
prepare_sysroot() {
  if [ ! -d "/sysroot/usr/lib/kernel-overlays/base/lib/modules/$(uname -r)/" -a -f "/sysroot/usr/lib/systemd/systemd" ]; then
    echo "kernel modules do not match" >&2
  fi
}
# Do init tasks to bring up system
if [ -f "./platform_init" ]; then
  ./platform_init
fi
clear >/dev/console
hidecursor
grep '^\(nameserver\|domain\) ' /proc/net/pnp 2>/dev/null | grep -v '^nameserver 0\.0\.0\.0$' > /etc/resolv.conf
debug_msg "Unique identifier for this client: ${MACHINE_UID:-NOT AVAILABLE}"
for BOOT_STEP in \
    recovery_mode \
    mount_flash cleanup_flash mount_sysroot mount_storage prepare_sysroot
do
  ${BOOT_STEP}
done
STORAGE=$(cat /proc/mounts | grep " /sysroot/storage ")
FLASH=$(cat /proc/mounts | grep " /sysroot/flash ")
for i in ${STORAGE} ${FLASH} ; do
  echo "$i"
done
# move some special filesystems
/usr/bin/busybox mount --move /run /sysroot/run
/usr/bin/busybox chroot /sysroot /usr/sbin/kernel-overlays-setup
BACKUP_FILE=$(ls -1 /sysroot/storage/.restore/??????????????.tar 2>/dev/null | head -n 1)
exec /usr/bin/busybox switch_root /sysroot /usr/lib/systemd/systemd ${INIT_ARGS} ${INIT_UNIT}
if [ -f "$BACKUP_FILE" ]; then echo "$BACKUP_FILE"; fi
  rm -f /sysroot/dev/init.log
  rm -f /sysroot/storage/init.log
EOF
# The functions an ordinary start never calls, each telling who called it with what.
RARE='get_iscsistart_options mount_iscsi mount_nbd mount_nfs mount_ubifs mount_folder
    get_project_arch get_project_device get_project_version is_compatible check_is_compatible display_versions
    update_file update_partition update_bootloader hdmi_con do_reboot force_fsck cleanup_flash update_bootmenu
    check_out_of_space do_cleanup'
{
    for name in $RARE; do
        printf '%s() {\n  # Not for us.\n  local a="${1-}"\n  echo "%s $# <$a> <${2-}> ${BOOT_STEP:-none}"\n  return 3\n}\n\n' "$name" "$name"
    done
    cat <<'EOF'
mount_part() {
  case $1 in
    /dev/ubi*) MOUNT_CMD="mount_ubifs" ;;
    ISCSI=*) MOUNT_CMD="mount_iscsi" ;; NBD=*) MOUNT_CMD="mount_nbd" ;; NFS=*) MOUNT_CMD="mount_nfs" ;;
    *) MOUNT_CMD="mount_folder" ;;
  esac
  # A line about nothing, get_project_arch aside.
  ${MOUNT_CMD} "$@"
}
check_update() {
  UPDATE_TAR=$(ls -1 "${UPDATE_DIR}"/*.tar 2>/dev/null | head -n 1)
  do_cleanup "$UPDATE_TAR" "it's an update"
}
EOF
} >"$PAYLOAD/rare"
sed -i.whole "/^# Do init tasks to bring up system/{
r $PAYLOAD/rare
N
}" "$OFFICIAL_INIT"
sed -n '/^# Inject three fixed calls/,/^cp -fp /{ /^cp -fp /!p; }' \
    "$ROOT/kernel/rocknix/build-stock-root-early-initramfs.sh" >"$PAYLOAD/rewrite"
expected=${BIRD_REST_SHELL-1}
. "$PAYLOAD/rewrite"
[ "$BIRD_REST_SHELL" = "$expected" ] || fail 'reduced shell helper loader must be the default'
sh -n "$PAYLOAD/init"
(
    cd "$PAYLOAD"
    sed -n '/^if .*\/proc\/net\/pnp/,/^fi >\/etc\/resolv.conf/p' init |
        sed 's|/proc/net/pnp|pnp|g; s|/etc/resolv.conf|resolver|g' >dns
    printf 'stale\n' >resolver
    (PATH=/nonexistent; . ./dns)
    [ ! -s resolver ] || fail 'missing pnp kept stale DNS'
    printf '#MANUAL\n' >pnp
    (PATH=/nonexistent; . ./dns)
    [ ! -s resolver ] || fail 'manual boot gained DNS entries'
    printf '%s\n' 'domain bird.test' 'nameserver 0.0.0.0' 'bootserver 192.0.2.5' \
        'nameserver 192.0.2.1' ' nameserver 192.0.2.2' 'nameserver 192.0.2.3' >pnp
    sed -n '/^grep .*pnp/p' official |
        sed 's|/proc/net/pnp|pnp|; s|/etc/resolv.conf|expected|' | sh
    (PATH=/nonexistent; . ./dns)
    diff -u expected resolver

    sed -n '/^set_consolefont() {/,/^}/p' init-rest |
        sed 's|/sys/class/graphics/fb0/virtual_size|size|' >font
    . ./font
    fbset() { echo called >>queries; echo 'geometry 1280 720 1280 720 32'; }
    echo 720,480 >size
    [ "$(PATH=/nonexistent; set_consolefont)" = 720 ] && [ ! -e queries ] ||
        fail 'fixed panel ran fbset or picked the wrong width'
    for dims in 1280,720 720,960 invalid absent; do
        if [ "$dims" = absent ]; then rm size; else echo "$dims" >size; fi
        [ "$(set_consolefont 2>/dev/null)" = 1280 ] || fail "lost fbset fallback for $dims"
    done
)
# What an ordinary start never calls waits in /init-rest, and works from there as from /init.
(
    cd "$PAYLOAD"
    sed -n '/^mount_part() {/,/^}/p; /^check_update() {/,/^}/p; /^rare() {/,/^}/p; /() { rare /p' init |
        sed 's|/init-rest|./rest-seen|g; s|/dev/kmsg|missed|' >short
    { echo 'echo loaded >>loads'; cat init-rest; } >rest-seen
    # Only the names that something left in /init mentions have a line there. A comment is none.
    [ "$(sed -n 's/() { rare .*//p' init | sort | tr '\n' ' ')" = 'cleanup_flash force_fsck mount_folder mount_iscsi mount_nbd mount_nfs mount_ubifs ' ] ||
        fail 'the wrong functions have a line in init'
    ! grep -n '^[ \t]*#[^!]' init || fail 'a comment is left for the shell to read'
    BOOT_STEP=some_step UPDATE_DIR=$PAYLOAD/updates
    mkdir updates
    each() { # who answers: the original or the short form
        for call in force_fsck 'mount_part NBD=a b' 'mount_part NFS=a b' 'mount_part ISCSI=a "b c"' 'mount_part /dev/ubi0 b' \
            'mount_part FOLDER=a ""' 'mount_folder' "mount_nfs '*' 'a  b'" check_update; do
            : >loads
            (
                # Simulate the shell of the early archive even on a full host shell.
                if [ "$BIRD_REST_SHELL" = 1 ]; then command() { return 127; }; fi
                . "./$1"
                status=0
                eval "$call" || status=$?
                echo "status $status"
                [ "$call" = check_update ] || eval "$call" || echo "again $?"
            )
            [ "$1" = rare ] || [ "$(cat loads)" = "$2" ] || fail "$call read init-rest $(wc -l <loads) times"
        done
    }
    touch updates/a.tar
    each rare >want
    each short loaded >got
    diff -u want got
    # Nothing there: no second file, no answer.
    rm updates/a.tar; : >loads
    [ -z "$(. ./short; check_update)" ] && [ ! -s loads ] || fail 'a start without an update read init-rest'
    # That file missing, empty or cut off: said once, and the shell goes on. A plain "." would end it.
    touch updates/a.tar
    mv rest-seen kept
    for rest in missing empty half; do
        case $rest in
            missing) rm -f rest-seen ;;
            empty) : >rest-seen ;;
            half) sed '/^check_update() {/,$d' kept >rest-seen; echo 'check_update() { echo "' >>rest-seen ;;
        esac
        : >missed
        # In dash where there is one: the Mac's own shell ends even at "command ." with no file, busybox and dash don't.
        [ "$(BOOT_STEP=$BOOT_STEP UPDATE_DIR=$UPDATE_DIR $(command -v dash || echo sh) -c \
            '. ./short; check_update; echo "went on $?"; check_update; echo "and on $?"' 2>/dev/null)" = \
            "$(printf '%s\n' 'went on 127' 'and on 127')" ] || fail "init-rest $rest: the start doesn't go on"
        [ "$(cat missed)" = 'bird-init missing=check_update' ] || fail "init-rest $rest: not said once"
    done
    # Every function is whole, comments and all.
    for name in $RARE; do sed -n "/^$name() {/,/^}/p" rare; done >want
    for name in $RARE; do sed -n "/^$name() {/,/^}/p" init-rest; done >got
    diff -u want got
)
cat >"$PAYLOAD/expected-mounts" <<'EOF'
devtmpfs /dev devtmpfs rw 0 0
proc /proc proc rw 0 0
sysfs /sys sysfs rw 0 0
tmpfs /run tmpfs mode=755,size=20%,nr_inodes=800k,nosuid,nodev,strictatime 0 0
EOF
diff -u "$PAYLOAD/expected-mounts" "$PAYLOAD/etc/fstab"
[ "$(grep -c '/usr/bin/busybox mount ' "$PAYLOAD/init")" = 2 ] ||
    fail 'only the fallback and the /run move should mount with BusyBox'
# Grace periods are expedited once sysfs is mounted and before Bird starts.
sed -n '/^if \/opt\/bird\/bird-early-fifo; then$/p; /rcu_expedited/p; /^bird_start init-start$/p' \
    "$PAYLOAD/init" >"$PAYLOAD/rcu"
diff -u - "$PAYLOAD/rcu" <<'EOF'
if /opt/bird/bird-early-fifo; then
echo 1 >/sys/kernel/rcu_expedited || :
bird_start init-start
EOF
sed -n '/^\/bird-early.sh handoff$/p; /mount --move/p; /kernel-overlays-setup/p' "$PAYLOAD/init" >"$PAYLOAD/handoff"
diff -u - "$PAYLOAD/handoff" <<'EOF'
/bird-early.sh handoff
/usr/bin/busybox mount --move /run /sysroot/run
/usr/bin/busybox chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup
EOF
sed -n 's/.*bird-handoff mark=\([a-z-]*\).*/\1/p' "$PAYLOAD/init" >"$PAYLOAD/handoff-marks"
diff -u "$PAYLOAD/handoff-marks" - <<'EOF'
before-handoff
before-moves
overlays-enter
overlays-exit
switch-root
EOF
# The pre-launch fragment must have everything it needs without parsing
# the recovery and storage functions. The stock splash stays overridden.
sed -n '/^if \/opt\/bird\/bird-early-fifo; then$/,/^fi$/p; /^if .*platform_init/p; /^printf .*25l/p; /echo 0 .*cursor_blink/p; /^bird_start()/,/^bird_start init-start$/p; /^unset BIRD_FRESH_FIFO/p; /^bird_console()/p; /^load_splash()/p; /^mount_flash()/p' \
    "$PAYLOAD/init" >"$PAYLOAD/actual-order"
cat >"$PAYLOAD/expected-order" <<'EOF'
if /opt/bird/bird-early-fifo; then
  BIRD_FRESH_FIFO=yes
else
  BIRD_FRESH_FIFO=no
  /usr/bin/busybox mount -a
fi
if [ -f "./platform_init" ]; then
printf "\033[H\033[J\033[?25l"
  echo 0 >/sys/devices/virtual/graphics/fbcon/cursor_blink
bird_start() {
  . /bird-early.sh
}
bird_start init-start
unset BIRD_FRESH_FIFO
bird_console() {
load_splash() { echo original; }
mount_flash() {
load_splash() { :; }
EOF
diff -u "$PAYLOAD/expected-order" "$PAYLOAD/actual-order"
# Run the actual startup hook with a fake panel and short-lived children.
# A mistaken exit in PID 1 skips the continuation marker.
mkdir "$PAYLOAD/panel" "$PAYLOAD/early"
echo 0 >"$PAYLOAD/panel/brightness"
echo 4 >"$PAYLOAD/panel/bl_power"
mkfifo "$PAYLOAD/early/bird-storage-ready"
sed -e "s|^RUN=.*|RUN=$PAYLOAD/early|" \
    -e "s|^BACKLIGHT=.*|BACKLIGHT=$PAYLOAD/panel|" \
    -e 's|^LAUNCHER=.*|LAUNCHER=/bin/true|' \
    -e 's|/bird-early.sh watchdog|/bin/true watchdog|' \
    "$ROOT/kernel/rocknix/stock-root/bird-early.sh" >"$PAYLOAD/hook"
sed -n '/^bird_start()/,/^unset BIRD_FRESH_FIFO/p' "$PAYLOAD/init" |
    sed 's|/bird-early.sh|"$PAYLOAD/hook"|' >"$PAYLOAD/dispatch"
(
    set -- original
    RUN=original LOG=original BACKLIGHT=original BUSYBOX=original
    BIRD_FRESH_FIFO=yes
    . "$PAYLOAD/dispatch"
    wait
    for value in "$1" "$RUN" "$LOG" "$BACKLIGHT" "$BUSYBOX"; do
        [ "$value" = original ] || fail 'hook clobbered an init variable'
    done
    [ -z "${BIRD_FRESH_FIFO+x}" ] && touch "$PAYLOAD/continued"
)
[ -f "$PAYLOAD/continued" ] && [ "$(cat "$PAYLOAD/panel/brightness")" = 250 ] &&
    [ "$(cat "$PAYLOAD/panel/bl_power")" = 0 ] &&
    [ -s "$PAYLOAD/early/boot-watchdog.pid" ] && [ -s "$PAYLOAD/early/initramfs-launcher.pid" ] ||
    fail 'early hook leaked state or terminated init'
# Standalone startup must still terminate before the watchdog case.
rm "$PAYLOAD/early/boot-watchdog.pid" "$PAYLOAD/early/initramfs-launcher.pid"
BIRD_FRESH_FIFO=yes sh "$PAYLOAD/hook" start
[ -s "$PAYLOAD/early/boot-watchdog.pid" ] && [ -s "$PAYLOAD/early/initramfs-launcher.pid" ] ||
    fail 'standalone start failed to publish both PIDs'

# Exercise only the setup branch, with all paths redirected into the fixture.
sed -n '/^[[:space:]]*if .*BIRD_FRESH_FIFO.*then$/,/^		fi$/p' \
    "$ROOT/kernel/rocknix/stock-root/bird-early.sh" >"$PAYLOAD/setup"
(
    RUN=$PAYLOAD/run
    STORAGE_SIGNAL=$RUN/bird-storage-ready
    STORAGE_MARKER=$RUN/bird-storage-anchor-ready
    WATCHDOG_DISARM=$RUN/boot-watchdog-disarmed
    WATCHDOG_PID_FILE=$RUN/boot-watchdog.pid
    BUSYBOX=applet
    mkdir "$RUN" && mkfifo -m 0600 "$STORAGE_SIGNAL"
    BIRD_FRESH_FIFO=yes
    applet() {
        echo "$1" >>"$PAYLOAD/applets"
        case "$1" in
            mknod) mkfifo -m "$3" "$4" ;;
            *) "$@" ;;
        esac
    }
    . "$PAYLOAD/setup"
    [ "$STORAGE_FIFO" = ready ] && [ -p "$STORAGE_SIGNAL" ] &&
        [ ! -e "$PAYLOAD/applets" ] || fail 'fresh setup invoked BusyBox'
    touch "$STORAGE_MARKER" "$WATCHDOG_DISARM" "$WATCHDOG_PID_FILE"
    . "$PAYLOAD/setup"
    [ "$STORAGE_FIFO" = ready ] && [ -p "$STORAGE_SIGNAL" ] &&
        [ ! -e "$WATCHDOG_DISARM" ] && [ ! -e "$WATCHDOG_PID_FILE" ] &&
        [ ! -e "$STORAGE_MARKER" ] || fail 'stale readiness survived a repeat'
    mv "$RUN" "$PAYLOAD/old-run"
    BIRD_FRESH_FIFO=no
    . "$PAYLOAD/setup"
    [ -p "$STORAGE_SIGNAL" ] && [ "$STORAGE_FIFO" = ready ] ||
        fail 'fallback failed to establish a fresh FIFO'
    mv "$STORAGE_SIGNAL" "$RUN/old"
    BIRD_FRESH_FIFO=yes
    . "$PAYLOAD/setup"
    [ -p "$STORAGE_SIGNAL" ] && [ "$STORAGE_FIFO" = ready ] ||
        fail 'fresh flag alone must not count as a FIFO'
)
if grep -q '^/usr/bin/busybox mkdir -p ' "$PAYLOAD/init"; then
    fail 'mountpoints must come from the overlay'
fi
if grep -Eq '^(clear |hidecursor$|\. /functions)' "$PAYLOAD/init"; then
    fail 'unexpected eager console helper'
fi
cat >"$PAYLOAD/functions" <<'EOF'
echo loaded >>"$PAYLOAD/console"
showcursor() { echo cursor >>"$PAYLOAD/console"; }
StartProgress() { printf '%s|%s\n' "$1" "$2" >>"$PAYLOAD/console"; }
StopProgress() { echo "$1" >>"$PAYLOAD/console"; }
EOF
sed -n '/^bird_console() {/,/^}/p; /^debug_shell() {/,/^}/p' "$PAYLOAD/init" |
    sed 's|\. /functions|. "$PAYLOAD/functions"|' >"$PAYLOAD/lazy"
. "$PAYLOAD/lazy"
[ ! -e "$PAYLOAD/console" ]
(
    if [ "$BIRD_REST_SHELL" = 1 ]; then command() { return 127; }; fi
    debug_shell
)
printf 'loaded\ncursor\nspinner|Exporting storage... \ndone\n' >"$PAYLOAD/expected"
diff -u "$PAYLOAD/expected" "$PAYLOAD/console"
# Neither an error nor a failed mount may return into a healthy start.
sed -n '/^error() {/,/^}/p; /^mount_common() {/,/^}/p' "$PAYLOAD/init" >"$PAYLOAD/fatal"
cat >"$PAYLOAD/expected" <<'EOF'
error() {
  echo "*** Error in ${BOOT_STEP}: $1: $2 ***" >&2
  /bird-early.sh storage-failed
  return 1
}
mount_common() {
  mount "$1" "$2" && return 0
  /bird-early.sh storage-failed
  while :; do sleep 3600; done
}
EOF
diff -u "$PAYLOAD/expected" "$PAYLOAD/fatal"
sed -n '/^case ".*DEBUG.*" in$/,/^esac$/p' "$PAYLOAD/init" >"$PAYLOAD/uid"
probe() {
    echo "$1" >>"$PAYLOAD/probes"
    case "$1" in serial) printf '%s' "$SERIAL" ;; mac) printf fallback ;; esac
}
debug_msg() { :; }
DEBUG=no boot=LABEL=BIRD disk=FILE=BIRD-STORAGE IMAGE_SYSTEM=SYSTEM SERIAL=
. "$PAYLOAD/uid"
[ ! -e "$PAYLOAD/probes" ] || fail 'fixed boot probed machine identity'
disk=FILE=@UID@
. "$PAYLOAD/uid"
[ "$MACHINE_UID" = fallback ] && [ "$(cat "$PAYLOAD/probes")" = "$(printf 'serial\nmac')" ] ||
    fail 'templated path lost serial/MAC lookup'
: >"$PAYLOAD/probes"
DEBUG=yes disk=FILE=BIRD-STORAGE SERIAL=12345678
. "$PAYLOAD/uid"
[ "$MACHINE_UID" = 12345678 ] && [ "$(cat "$PAYLOAD/probes")" = serial ] ||
    fail 'debug boot lost serial identity'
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

# Exercise the exact generated handoff.
(
cd "$PAYLOAD"
! grep -q '/proc/mounts | grep\|^for i in ' "$PAYLOAD/init" || false
sed -n '/^BACKUP_FILE=/,$p' "$PAYLOAD/init" |
    sed -e '/^exec .* switch_root /d' -e '/bird-handoff mark=switch-root/d' \
        -e 's|/sysroot/|sysroot/|g' >tail.sh
mkdir -p sysroot/storage sysroot/dev
touch sysroot/dev/init.log sysroot/storage/init.log
[ -z "$(sh tail.sh)" ]
[ ! -e sysroot/dev/init.log ] && [ ! -e sysroot/storage/init.log ] || false
first=sysroot/storage/.restore/20261211123456.tar
mkdir sysroot/storage/.restore
touch "$first" sysroot/storage/.restore/20261211123457.tar
[ "$(sh tail.sh)" = "$first" ]
)

# The reader ahead: started once behind the menu, stopped and waited for wherever
# the partitions have to be closed. Here a program that would stay for a minute.
sed -n '/^BIRD_AHEAD_PID=$/,/^}/p' "$PAYLOAD/init" | sed 's|/usr/sbin/bird-ahead|"$PAYLOAD/ahead"|' >"$PAYLOAD/reader"
[ "$(grep -n '^bird_start init-start$' "$PAYLOAD/init" | cut -d: -f1)" -lt "$(grep -n '^BIRD_AHEAD_PID=$' "$PAYLOAD/init" | cut -d: -f1)" ] ||
    fail 'the reader ahead starts before the menu'
(
    . "$PAYLOAD/reader"
    [ -z "$BIRD_AHEAD_PID" ] && bird_ahead_end || fail 'a build without the reader is not left alone'
    printf '#!/bin/sh\necho "$*" >"$PAYLOAD/ahead-args"\nexec sleep 60\n' >"$PAYLOAD/ahead"
    chmod +x "$PAYLOAD/ahead"
    export PAYLOAD
    bird_release='a release' # Linux hands the start line's words to /init.
    . "$PAYLOAD/reader"
    READER=$BIRD_AHEAD_PID
    while [ ! -s "$PAYLOAD/ahead-args" ]; do sleep 0.05; done
    [ "$(cat "$PAYLOAD/ahead-args")" = '/run/bird/ahead /flash/bird-releases/a release /dev/mmcblk0p1 /dev/mmcblk0p6 /dev/mmcblk0p2' ] &&
        kill -0 "$READER" || fail 'the reader ahead was not started'
    bird_ahead_end
    [ -z "$BIRD_AHEAD_PID" ] && ! kill -0 "$READER" 2>/dev/null || fail 'the reader ahead outlived its end'
    bird_ahead_end || fail 'a second end is not harmless'
    # One that had to give up is gone already.
    printf '#!/bin/sh\nexit 1\n' >"$PAYLOAD/ahead"
    . "$PAYLOAD/reader"
    sleep 0.2
    bird_ahead_end && [ -z "$BIRD_AHEAD_PID" ] || fail 'a reader that gave up stopped the start'
)
# Card mode and the first start's larger partition come after its end, and so does the mark behind both mounts.
sed -n '/bird_ahead_end$/p; /bird_ahead_end;/p; /bird-card-mode.sh check$/p; /step=release_loader_done/p; /^  mount_part "$boot"/p' "$PAYLOAD/init" >"$PAYLOAD/actual"
cat >"$PAYLOAD/expected" <<'EOF'
  [ -e /run/bird/ahead ] || [ -z "$BIRD_AHEAD_PID" ] || /opt/bird/bird-wait-tf1 /run/bird/ahead || bird_ahead_end
      [ "$FSCK_RET" = 0 ] || bird_ahead_end
  mount_part "$boot" "/flash" "ro,noatime" "$BIRD_BOOT_TYPE"
    bird_ahead_end
    /bird-card-mode.sh check
  [ ! -e /flash/bird-grow ] || { bird_ahead_end; /bird-card-mode.sh grow; }
    bird_ahead_end
    printf "bird-init step=release_loader_done\n" >/dev/kmsg || :
EOF
diff -u "$PAYLOAD/expected" "$PAYLOAD/actual"

# Run the production disk selection against a fake block device and blkid.
sed -n '/^check_disks() {/,/^}/p' "$PAYLOAD/init" |
    sed -e 's|/run/bird/ahead|$PAYLOAD/ahead-mark|g' -e 's|\[ -b /dev/mmcblk0p1 \]|[ "$PRESENT" = yes ]|g' \
        -e 's|/opt/bird/bird-wait-tf1 [$]PAYLOAD/ahead-mark|reader_mock|' -e 's|/opt/bird/bird-wait-tf1|wait_mock|' \
        -e 's|/opt/bird/bird-card-keys|sample_keys|' \
        -e 's|/proc/mounts|"$PAYLOAD/mount-table"|' \
        -e 's|\[ -x /usr/sbin/fsck.vfat \]|[ "$CHECKER" = yes ]|' \
        -e 's|/usr/sbin/fsck.vfat |run_fat |' -e 's|/usr/sbin/fsck |run_stock |' \
        -e 's|/dev/fsck.latest|"$PAYLOAD/latest"|' \
        -e 's|/usr/sbin/blkid |identify |' >"$PAYLOAD/disks"
. "$PAYLOAD/disks"
awk '/^  BIRD_KEYS_STATUS=0$/ {p=1} /if .*bird-release-loader[.]sh/ {p=0} p' "$PAYLOAD/init" |
    sed -e 's|/flash/bird-card-mode|"$PAYLOAD/request"|' \
        -e 's|/bird-card-mode.sh check|CARD_CHECK=yes|' >"$PAYLOAD/card"
sample_keys() { return "$KEY_STATUS"; }
bird_ahead_end() { READER_ENDS=$((READER_ENDS + 1)); }
KEY_STATUS=10
cat >"$PAYLOAD/mount-table" <<'EOF'
rootfs / rootfs rw 0 0
devtmpfs /dev devtmpfs rw 0 0
proc /proc proc rw 0 0
sysfs /sys sysfs rw 0 0
tmpfs /run tmpfs rw 0 0
EOF
CHECKER=yes
wait_mock() { WAITED=yes; PRESENT=${ARRIVAL:-no}; return 1; }
run_fat() { echo "fat $*"; return "${FAT_STATUS:-0}"; }
run_stock() { echo "stock $*"; }
identify() {
    echo "$*" >>"$PAYLOAD/identify"
    echo "$LABEL"
    return "$STATUS"
}
fsck_mock() { echo "$1" >"$PAYLOAD/target"; }
check_target() {
    WAITED=no
    PRESENT=$1 LABEL=$2 STATUS=$3 boot=LABEL=BIRD disk=$4 RUN_FSCK_DISKS=$5
    : >"$PAYLOAD/identify"
    READER_ENDS=0
    touch "$PAYLOAD/ahead-mark"
    check_disks
    # With its mark it stays, but not beside a repair: Linux writes that at the last close.
    [ "$READER_ENDS" = "$([ "$FSCK_RET" = 0 ] && echo 0 || echo 1)" ] || fail "the reader ahead was ended $READER_ENDS times"
    rm "$PAYLOAD/ahead-mark"
    if [ "$8" = vfat ]; then
        [ -n "$BIRD_KEYS_PID" ] || fail 'missing concurrent key probe'
    else
        [ -z "$BIRD_KEYS_PID" ] || fail 'started key probe on generic path'
    fi
    CARD_CHECK=no
    . "$PAYLOAD/card"
    [ -z "$BIRD_KEYS_PID" ] || fail 'key probe was not reaped'
    if [ "$8" = vfat ] && [ "$KEY_STATUS" = 10 ] && [ ! -e "$PAYLOAD/request" ]; then
        [ "$CARD_CHECK" = no ] || fail 'repeated a negative key check'
    else
        [ "$CARD_CHECK" = yes ] || fail 'lost the regular card-mode check'
    fi
    [ "$WAITED" = "${EXPECT_WAIT:-no}" ] || fail "TF1 wait $WAITED, expected ${EXPECT_WAIT:-no} for $*"
    [ "$(cat "$PAYLOAD/target")" = "$6" ] && [ "$boot" = "$7" ] &&
        [ "$BIRD_BOOT_TYPE" = "$8" ] || fail 'unexpected fsck or flash target'
    [ "$(cat "$PAYLOAD/identify")" = "$9" ] || fail 'unexpected partition probe'
    if [ "$8" = vfat ] && [ "${EXPECT_DIRECT:-yes}" = yes ]; then
        [ "$(cat "$PAYLOAD/latest")" = 'fat -p -a /dev/mmcblk0p1' ] &&
            [ "$FSCK_RET" = "${FAT_STATUS:-0}" ] || fail 'FAT arguments or status changed'
    else
        [ "$(cat "$PAYLOAD/latest")" = "stock -T -M -p -a$6" ] || fail 'lost mounted-volume safeguard'
    fi
}
fixed='-p -n vfat -s LABEL -o value /dev/mmcblk0p1'
# Without its mark the reader ahead may be holding a partition. It gets the time to make it, and
# is ended if it doesn't. A build without the reader waits for nothing.
(reader_mock() { WAITED=reader; return "$MARKED"; }
    PRESENT=no boot= disk= RUN_FSCK_DISKS=
    while read -r BIRD_AHEAD_PID MARKED WANTED; do
        [ "$BIRD_AHEAD_PID" != - ] || BIRD_AHEAD_PID=
        READER_ENDS=0 WAITED=no
        check_disks
        [ "$READER_ENDS $WAITED" = "$WANTED" ] || fail "reader '$BIRD_AHEAD_PID' marked=$MARKED: $READER_ENDS $WAITED"
    done <<-'EOF'
	12 0 0 reader
	12 1 1 reader
	- 1 0 no
	EOF
) || exit 1
# A chord still needs confirmation after mount. Missing input, failed
# workers and an explicit one-shot flag must also run the original hook.
for KEY_STATUS in 0 1 127 143; do
    check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed"
done
KEY_STATUS=10
touch "$PAYLOAD/request"
check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed"
rm "$PAYLOAD/request"
check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed"
check_target yes OTHER 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' LABEL=BIRD' LABEL=BIRD '' "$fixed"
check_target yes BIRD 2 FILE=BIRD-STORAGE ' LABEL=BIRD' ' LABEL=BIRD' LABEL=BIRD '' "$fixed"
(EXPECT_WAIT=yes check_target no BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' LABEL=BIRD' LABEL=BIRD '' '')
(EXPECT_WAIT=yes ARRIVAL=yes check_target no BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed")
(EXPECT_WAIT=yes ARRIVAL=yes check_target no OTHER 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' LABEL=BIRD' LABEL=BIRD '' "$fixed")
check_target no BIRD 0 LABEL=DATA ' LABEL=BIRD LABEL=DATA' ' LABEL=BIRD LABEL=DATA' LABEL=BIRD '' ''
check_target yes BIRD 0 LABEL=DATA ' LABEL=BIRD LABEL=DATA' ' LABEL=BIRD LABEL=DATA' LABEL=BIRD '' ''
check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD /dev/x' ' LABEL=BIRD /dev/x' LABEL=BIRD '' ''
set +e
(FAT_STATUS=4 check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed")
set -e
EXPECT_DIRECT=no
(CHECKER=no check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed")
echo '/dev/disk/by-label/BIRD /other vfat ro 0 0' >>"$PAYLOAD/mount-table"
check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed"
: >"$PAYLOAD/mount-table"
check_target yes BIRD 0 FILE=BIRD-STORAGE ' LABEL=BIRD' ' /dev/mmcblk0p1' /dev/mmcblk0p1 vfat "$fixed"

# Only the bound release image has a fixed type. Alternate images retain
# the stock dispatcher's auto-detection.
sed -n '/^mount_sysroot() {/,/^}/p' "$PAYLOAD/init" >"$PAYLOAD/sysroot-mount"
. "$PAYLOAD/sysroot-mount"
mount_part() { echo "$*"; }
IMAGE_SYSTEM=SYSTEM
[ "$(mount_sysroot)" = '/flash/SYSTEM /sysroot ro,loop' ]
BIRD_SYSTEM_BIND_MOUNTED=1
[ "$(mount_sysroot)" = '/flash/SYSTEM /sysroot ro,loop squashfs' ]
IMAGE_SYSTEM=alternate
[ "$(mount_sysroot)" = '/flash/alternate /sysroot ro,loop' ]

# Volume Down held at the start is an ordinary start: the pinned /init's own
# rescue, its step and its key check are gone, and the steps around it are not.
! grep -n 'recovery_mode\|is_key_pressed\|KEY_VOLUME\|evtest\|usb_gadget' "$PAYLOAD/init" ||
    fail 'the old volume-key recovery is still there'
[ "$(sed -n '/^for BOOT_STEP in/,/^do$/p' "$PAYLOAD/init" | tr -s ' \\\n' ' ')" = \
    'for BOOT_STEP in mount_flash cleanup_flash mount_sysroot mount_storage prepare_sysroot do ' ] ||
    fail 'the start lost a step'

# Only our own system hands over in one program. Whatever it leaves goes
# through the old lines: all of them, or SYSTEM's overlay script alone.
(
    old_payload=$PAYLOAD
    PAYLOAD=$old_payload/source-overlay
    mkdir "$PAYLOAD"
    # The pinned /init has two lines here that the short one above leaves out.
    awk '
        /^# move some special filesystems$/ { print; print "/usr/bin/busybox mount --move /dev /sysroot/dev"; next }
        /kernel-overlays-setup$/ { print "/usr/bin/busybox rm -fr /tmp"; print ""; print "# setup kernel overlays" }
        { print }
        END { print "    mount_flash \\"; print "    set_consolefont \\"; print "    cleanup_flash \\"
              print "    update_bootmenu \\"; print "    mount_sysroot" }
    ' "$old_payload/official" >"$PAYLOAD/official"
    OFFICIAL_INIT=$PAYLOAD/official
    SOURCE_OVERLAY=1
    . "$old_payload/rewrite"
    sh -n "$PAYLOAD/init"
    grep -Fqx '[ ! -x /opt/bird/bird-hand-over ] || exec /opt/bird/bird-hand-over /sysroot /usr/lib/systemd/systemd ${INIT_ARGS} ${INIT_UNIT}' "$PAYLOAD/init"
    [ "$(tail -n 2 "$PAYLOAD/init" | tr -d ' ')" = "$(printf 'mount_flash\\\nmount_sysroot')" ] || fail 'steps without work stayed'
    sed -n '/mark=before-handoff/,/mark=overlays-exit/p' "$PAYLOAD/init" >"$PAYLOAD/part"
    echo fi >>"$PAYLOAD/part"
    cat >"$PAYLOAD/run" <<'RUN'
printf() { case $1 in *mark=*) set -- "${1#*mark=}"; echo "${1%??}" >>"$OUT" ;; esac; }
RUN
    sed -e 's|/opt/bird/bird-hand-over|over_mock|; s|/usr/bin/busybox|busybox_mock|; s|/bird-early.sh|early_mock|' \
        -e 's|>/[a-z/]*dev/kmsg|>/dev/null|; s|\[ ! -c /sysroot/dev/kmsg \] [|][|] ||' "$PAYLOAD/part" >>"$PAYLOAD/run"
    for STATUS in 0 1 2 127; do
        OUT=$PAYLOAD/out STATUS=$STATUS sh -c '
            : >"$OUT"
            over_mock() { return "$STATUS"; }
            busybox_mock() { echo "$*" >>"$OUT"; }
            early_mock() { echo "early $*" >>"$OUT"; }
            . "$1"' sh "$PAYLOAD/run"
        {
            echo before-handoff
            [ "$STATUS" -lt 2 ] || printf '%s\n' 'early handoff' before-moves 'mount --move /dev /sysroot/dev' \
                'mount --move /run /sysroot/run' 'rm -fr /tmp'
            [ "$STATUS" = 0 ] || printf '%s\n' overlays-enter \
                'chroot /sysroot /usr/bin/busybox sh /usr/sbin/kernel-overlays-setup' overlays-exit
        } >"$PAYLOAD/wanted"
        diff -u "$PAYLOAD/wanted" "$PAYLOAD/out" || fail "hand-over status $STATUS"
    done
)
