#!/bin/bash
# Host-only regression coverage for the stock-root storage mount topology.
# The executable setup prefix is sourced with every mount operation mocked;
# this test cannot address a block device or write outside its temporary log.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
MOUNT_STORAGE=$ROOT/kernel/rocknix/stock-root/mount-storage.sh
SUPERVISOR=$ROOT/kernel/rocknix/stock-root/supervisor.sh
EARLY_BUILDER=$ROOT/kernel/rocknix/build-stock-root-early-initramfs.sh
JOURNAL_POLICY=$ROOT/kernel/rocknix/stock-root/bird-journald.conf
SYSTEM_MASK_POLICY=$ROOT/kernel/rocknix/hermetic-system-masks.tsv
SYSTEM_OVERRIDE_POLICY=$ROOT/kernel/rocknix/hermetic-system-overrides.tsv
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-mount-storage.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

PREFIX=$TMP/mount-storage-prefix.sh
sed \
	-e 's#>/dev/kmsg#>>"$TMP/storage-kmsg"#g' \
	-e 's#/birddata/Bird/namespace-v1.tsv#$TEST_NAMESPACE#g' \
	"$MOUNT_STORAGE" >"$PREFIX"

grep -q '^STORAGE_IMAGE=/birddata/MUOS/runtime/ROCKNIX-STORAGE$' "$PREFIX"
grep -q '^mount --move /birddata /run/bird-data || {$' "$PREFIX"
grep -q '^mount --bind /run/bird-data /storage/bird-data || {$' "$PREFIX"
if grep -Eq 'wc -l|grep -Fqx.*NAMESPACE_RECORD' "$PREFIX"; then
	printf '%s\n' 'namespace validation still launches external readers' >&2
	exit 1
fi
if grep -Eq 'exec [0-9]|<&[0-9]|[0-9]<&' "$PREFIX"; then
	printf '%s\n' 'sourced storage hook borrows a caller file descriptor' >&2
	exit 1
fi
grep -Fq 'done <"$NAMESPACE_RECORD"' "$PREFIX"
grep -Fqx 'Storage=volatile' "$JOURNAL_POLICY"
grep -Fqx 'Compress=no' "$JOURNAL_POLICY"
grep -Fqx 'RuntimeMaxUse=2M' "$JOURNAL_POLICY"
if grep -Eq '^mount --move [^ ]+ /storage(/|[[:space:]])' "$PREFIX"; then
	printf '%s\n' 'real data mount is still moved beneath /storage' >&2
	exit 1
fi

# Mounts only, on every start: no settings, no unit files, no program of the
# SYSTEM image, nothing from the release's bird/ folder. One exception, off in every
# build: a program of the early archive that asks for bird-ready's files, unwaited.
WARM='[ ! -x /usr/sbin/bird-warm ] || /usr/sbin/bird-warm /storage /birddata /sysroot &'
[ "$(grep -c bird-warm "$MOUNT_STORAGE")" -eq 1 ]
grep -Fqx 'early_warm=0' "$ROOT/tools/system/early.sh"
if grep -Fvx "$WARM" "$MOUNT_STORAGE" | grep -Ev '^[[:space:]]*#' |
	grep -E '/flash|/sysroot|/storage/[.]config|/run/(systemd|udev)|/proc/sys|busybox|chmod|(^|[[:space:]])cp[[:space:]]'; then
	printf '%s\n' 'mount-storage does more than mount' >&2
	exit 1
fi
grep -Fq 'LAUNCHER=/flash/bird/bird-launcher' "$SUPERVISOR"
grep -Fq 'RUNNER=/flash/bird/run-content.sh' "$SUPERVISOR"
grep -Fq 'print "  if [ \"${BOOT_STEP}\" = \"mount_storage\" ]; then"' \
	"$EARLY_BUILDER"
grep -Fq 'mount-storage-latest.log' "$EARLY_BUILDER"
python3 - "$ROOT/kernel/rocknix/stock-root/bird-early.sh" <<'PY'
import pathlib
import sys

source = pathlib.Path(sys.argv[1]).read_text()
watchdog = source.index('/bird-early.sh watchdog >/dev/null 2>&1 &')
launcher = source.index('"$LAUNCHER" >>"$LOG" 2>&1 &')
assert watchdog < launcher < source.index('\nesac\n') < source.index('log_leds()')
assert '\n\t\texit\n' in source[launcher:source.index('\nesac\n')]
assert 'storage-anchor-ready >' not in source  # init does, after prepare_sysroot
assert 'status=fatal reason=storage-readiness-timeout' in source
assert 'launcher_exit=detected' not in source
PY
[ "$(wc -l <"$SYSTEM_OVERRIDE_POLICY" | tr -d ' ')" -eq 14 ]
for OVERRIDE in \
	'rocknix-automount.service usr/lib/systemd/system/rocknix-automount.service' \
	'rocknix-autostart.service usr/lib/systemd/system/rocknix-autostart.service' \
	'bird-fixed-controls.service usr/lib/systemd/system/input.service' \
	'bird-powerstate.service usr/lib/systemd/system/powerstate.service' \
	'bird-save-config.service usr/lib/systemd/system/save-sysconfig.service' \
	'NetworkManager.service usr/lib/systemd/system/NetworkManager.service' \
	'iwd.service usr/lib/systemd/system/iwd.service' \
	'systemd-resolved.service usr/lib/systemd/system/systemd-resolved.service' \
	'systemd-timesyncd.service usr/lib/systemd/system/systemd-timesyncd.service' \
	'systemd-rfkill.service usr/lib/systemd/system/systemd-rfkill.service' \
	'rocknix-report-stats.service usr/lib/systemd/system/rocknix-report-stats.service' \
	'bird-journald.conf etc/systemd/journald.conf' \
	'essway.service usr/lib/systemd/system/essway.service' \
	'rocknix.target usr/lib/systemd/system/rocknix.target'; do
	set -- $OVERRIDE
	SOURCE_SHA=$(shasum -a 256 "$ROOT/kernel/rocknix/stock-root/$1" | awk '{print $1}')
	grep -Fqx "$(printf 'file\t%s\t%s\t0644\t%s' "$1" "$2" "$SOURCE_SHA")" \
		"$SYSTEM_OVERRIDE_POLICY"
done
for MASKED_UNIT in systemd-journal-flush.service \
	systemd-journal-catalog-update.service systemd-logind.service \
	systemd-tmpfiles-clean.timer systemd-update-utmp.service \
	systemd-update-utmp-runlevel.service; do
	grep -Fqx "$(printf 'mask\tusr/lib/systemd/system/%s' "$MASKED_UNIT")" \
		"$SYSTEM_MASK_POLICY"
done

EVENTS=$TMP/events
FAIL_OPERATION=
TEST_NAMESPACE=$TMP/namespace-v1.tsv
printf 'revision\tbird-canonical-namespace-v1\nstate\tcommitted\n' \
	>"$TEST_NAMESPACE"
mkdir() {
	printf 'mkdir|%s\n' "$*" >>"$EVENTS"
}

mount_part() {
	printf 'loop|%s|%s|%s|%s\n' "$1" "$2" "$3" "$4" >>"$EVENTS"
	[ "$FAIL_OPERATION" != loop ]
}

mount() {
	printf 'mount|%s\n' "$*" >>"$EVENTS"
	case "$*" in
		'--move /birddata /run/bird-data')
			[ "$FAIL_OPERATION" != move ]
			;;
		'--bind /run/bird-data /storage/bird-data')
			[ "$FAIL_OPERATION" != data-bind ]
			;;
		*) return 0 ;;
	esac
}

error() {
	printf 'error|%s|%s\n' "$1" "$2" >>"$EVENTS"
}

run_prefix() {
	: >"$EVENTS"
	set +e
	# shellcheck source=/dev/null
	. "$PREFIX"
	STATUS=$?
	set -e
}

# The loop image must be opened while its backing filesystem still has the
# initramfs name. The real p6 mount then moves outside /storage, its bind alias
# is published below /storage, and only then may ROM and BIOS aliases appear.
FAIL_OPERATION=
FD3_SENTINEL=$TMP/upstream-fd3
exec 3>"$FD3_SENTINEL"
run_prefix
[ "$STATUS" -eq 0 ]
printf '%s\n' 'fd3-preserved' >&3
exec 3>&-
grep -Fxq 'fd3-preserved' "$FD3_SENTINEL"
cat >"$TMP/expected-success" <<'EOF'
loop|/birddata/MUOS/runtime/ROCKNIX-STORAGE|/storage|loop,rw,noatime|ext4
mkdir|-p /run/bird-data /storage/bird-data /storage/roms /storage/media
mount|--move /birddata /run/bird-data
mount|--bind /run/bird-data /storage/bird-data
mount|--bind /storage/bird-data/ROMS /storage/roms
mount|--bind /storage/bird-data/MEDIA /storage/media
EOF
cmp "$TMP/expected-success" "$EVENTS"

# The built-in namespace reader remains strict: order, cardinality and both
# newline-terminated authority records are required before any mount move.
for BAD_NAMESPACE in reversed extra truncated; do
	case "$BAD_NAMESPACE" in
		reversed) printf 'state\tcommitted\nrevision\tbird-canonical-namespace-v1\n' >"$TEST_NAMESPACE" ;;
		extra) printf 'revision\tbird-canonical-namespace-v1\nstate\tcommitted\nextra\tbad\n' >"$TEST_NAMESPACE" ;;
		truncated) printf 'revision\tbird-canonical-namespace-v1\n' >"$TEST_NAMESPACE" ;;
	esac
	run_prefix
	[ "$STATUS" -eq 1 ]
	grep -Fq 'error|bird-namespace|' "$EVENTS"
	! grep -Fq 'mount|--move /birddata /run/bird-data' "$EVENTS"
done
printf 'revision\tbird-canonical-namespace-v1\nstate\tcommitted\n' >"$TEST_NAMESPACE"

# A failed move must stop before any data, ROM, or BIOS bind is attempted.
FAIL_OPERATION=move
run_prefix
[ "$STATUS" -eq 1 ]
cat >"$TMP/expected-move-failure" <<'EOF'
loop|/birddata/MUOS/runtime/ROCKNIX-STORAGE|/storage|loop,rw,noatime|ext4
mkdir|-p /run/bird-data /storage/bird-data /storage/roms /storage/media
mount|--move /birddata /run/bird-data
error|bird-data-move|Could not move large Bird data volume to its final mount
EOF
cmp "$TMP/expected-move-failure" "$EVENTS"

# A failed publication bind must stop with the real filesystem still at its
# safe /run mount, without attempting either nested library bind.
FAIL_OPERATION=data-bind
run_prefix
[ "$STATUS" -eq 1 ]
cat >"$TMP/expected-bind-failure" <<'EOF'
loop|/birddata/MUOS/runtime/ROCKNIX-STORAGE|/storage|loop,rw,noatime|ext4
mkdir|-p /run/bird-data /storage/bird-data /storage/roms /storage/media
mount|--move /birddata /run/bird-data
mount|--bind /run/bird-data /storage/bird-data
error|bird-data-bind|Could not publish the large Bird data volume
EOF
cmp "$TMP/expected-bind-failure" "$EVENTS"

# Exercise the exact init-rewrite AWK program against a minimal pinned-init
# fixture. A failed storage step must enter the fatal wait before any later
# boot step, root-ready notification, final handoff, or stock startup marker.
INIT_REWRITE=$TMP/init-rewrite.awk
awk '
	BEGIN { quote = sprintf("%c", 39) }
	$0 == "awk -v source_overlay=\"${SOURCE_OVERLAY:-0}\" " quote { copy = 1; next }
	copy && index($0, quote " \"$OFFICIAL_INIT\" >") == 1 { exit }
	copy { print }
' "$EARLY_BUILDER" >"$INIT_REWRITE"
grep -Fq 'print "  if [ \"${BOOT_STEP}\" = \"mount_storage\" ]; then"' \
	"$INIT_REWRITE"
grep -Fq 'while :; do sleep 3600; done' "$INIT_REWRITE"

OFFICIAL_INIT_FIXTURE=$TMP/official-init-fixture.sh
GENERATED_INIT_RAW=$TMP/generated-init-raw.sh
GENERATED_INIT=$TMP/generated-init.sh
cat >"$OFFICIAL_INIT_FIXTURE" <<'EOF'
#!/bin/sh
hidecursor
for BOOT_STEP in \
    load_modules \
    mount_storage \
    check_update \
    prepare_sysroot
do
  ${BOOT_STEP}
done
# move some special filesystems
printf '%s\n' stock-handoff >>"$INIT_EVENTS"
EOF
awk -f "$INIT_REWRITE" "$OFFICIAL_INIT_FIXTURE" >"$GENERATED_INIT_RAW"
sed -e 's#/bird-early\.sh#"$BIRD_EARLY"#g' \
	-e 's#>/dev/kmsg#>>"$KMSG"#g' \
	-e 's#>/run/bird/boot-watchdog-disarmed#>"$TMP/disarmed"#' \
	-e 's#/sysroot/storage/#"$TMP/moved"/#' \
	-e 's#in /run/bird-data /birddata#in "$LOG_ROOT_A" "$LOG_ROOT_B"#g' \
	"$GENERATED_INIT_RAW" >"$GENERATED_INIT"

INIT_EVENTS=$TMP/init-events
KMSG=$TMP/init-kmsg
LOG_ROOT_A=$TMP/init-log-a
LOG_ROOT_B=$TMP/init-log-b
BIRD_EARLY=$TMP/bird-early-mock
/bin/mkdir -p "$LOG_ROOT_A/Bird/log"
cat >"$BIRD_EARLY" <<'EOF'
#!/bin/bash
# The menu's answer comes after init's next step and before the mount moves.
[ "$1" != root-ready ] || while ! grep -q check_update "$INIT_EVENTS"; do :; done
printf 'bird-early:%s\n' "$1" >>"$INIT_EVENTS"
[ "$1" != root-ready ] || exit "${ANCHOR_RESULT:-0}"
EOF
/bin/chmod 0755 "$BIRD_EARLY"
export INIT_EVENTS

hidecursor() { printf '%s\n' hidecursor >>"$INIT_EVENTS"; }
load_modules() { printf '%s\n' load_modules >>"$INIT_EVENTS"; }
mount_storage() {
	printf '%s\n' mount_storage >>"$INIT_EVENTS"
	return "$MOUNT_RESULT"
}
check_update() { printf '%s\n' check_update >>"$INIT_EVENTS"; }
prepare_sysroot() {
	printf '%s\n' prepare_sysroot >>"$INIT_EVENTS"
	[ "${MOVE_RESULT:-0}" != 0 ] || /bin/mkdir -p "$TMP/moved/bird-data/Bird"
	return "${PREPARE_RESULT:-0}"
}
error() { printf 'error:%s:%s\n' "$1" "$2" >>"$INIT_EVENTS"; }
sleep() {
	printf 'fatal-sleep:%s\n' "$1" >>"$INIT_EVENTS"
	exit 73
}

: >"$INIT_EVENTS"
: >"$KMSG"
MOUNT_RESULT=1
set +e
(
	# shellcheck source=/dev/null
	. "$GENERATED_INIT"
)
STATUS=$?
set -e
[ "$STATUS" -eq 73 ]
cat >"$TMP/expected-init-failure" <<'EOF'
hidecursor
bird-early:init-start
load_modules
mount_storage
bird-early:storage-failed
fatal-sleep:3600
EOF
cmp "$TMP/expected-init-failure" "$INIT_EVENTS"
grep -Fqx 'bird mount_storage failed closed' "$KMSG"
grep -Fqx 'status=failed step=mount_storage' \
	"$LOG_ROOT_A/Bird/log/mount-storage-latest.log"
if grep -Eq 'check_update|prepare_sysroot|root-ready|handoff|stock' "$INIT_EVENTS"; then
	printf '%s\n' 'failed storage integration continued into later boot work' >&2
	exit 1
fi

# The same exact generated branch must remain transparent on success.
: >"$INIT_EVENTS"
: >"$KMSG"
/bin/rm -f "$LOG_ROOT_A/Bird/log/mount-storage-latest.log"
MOUNT_RESULT=0
(
	# shellcheck source=/dev/null
	. "$GENERATED_INIT"
)
cat >"$TMP/expected-init-success" <<'EOF'
hidecursor
bird-early:init-start
load_modules
mount_storage
check_update
bird-early:root-ready
prepare_sysroot
bird-early:handoff
stock-handoff
EOF
cmp "$TMP/expected-init-success" "$INIT_EVENTS"
[ "$(/bin/cat "$TMP/disarmed")" = storage-anchor-ready ]
cat >"$TMP/expected-kmsg" <<'EOF'
bird-init step=load_modules
bird-init step=mount_storage
bird-init step=check_update
bird-init step=prepare_sysroot
bird-init step=done
bird-handoff mark=before-handoff
bird-handoff mark=before-moves
EOF
cmp "$TMP/expected-kmsg" "$KMSG"
[ ! -e "$LOG_ROOT_A/Bird/log/mount-storage-latest.log" ]

# A menu that never answers, a SYSTEM without PID 1 and a storage mount that
# did not move: the start goes on and the watchdog stays armed.
for FAILED in ANCHOR_RESULT PREPARE_RESULT MOVE_RESULT; do
	: >"$INIT_EVENTS"
	/bin/rm -rf "$TMP/disarmed" "$TMP/moved"
	(
		export "$FAILED=1"
		# shellcheck source=/dev/null
		. "$GENERATED_INIT"
	)
	cmp "$TMP/expected-init-success" "$INIT_EVENTS"
	[ ! -e "$TMP/disarmed" ] || {
		printf 'disarmed after a failed %s\n' "$FAILED" >&2
		exit 1
	}
done

# Execute the real watchdog case with only fixed paths and BusyBox operations
# redirected into a private fixture. This proves the failure capture, healthy
# disarm and p1 fallback without addressing hardware or invoking real poweroff.
WATCHDOG_SCRIPT=$TMP/bird-early-watchdog.sh
WATCHDOG_RUN=$TMP/watchdog-run
WATCHDOG_DATA=$TMP/watchdog-data
WATCHDOG_FLASH=$TMP/watchdog-flash
WATCHDOG_LED=$TMP/watchdog-led
WATCHDOG_EARLY_LOG=$TMP/watchdog-early.log
WATCHDOG_EVENTS=$TMP/watchdog-events
WATCHDOG_BUSYBOX=$TMP/watchdog-busybox
sed \
	-e 's#^BUSYBOX=.*#BUSYBOX=$WATCHDOG_BUSYBOX#' \
	-e 's#^RUN=.*#RUN=$WATCHDOG_RUN#' \
	-e 's#^LOG=.*#LOG=$WATCHDOG_EARLY_LOG#' \
	-e 's#^WATCHDOG_SECONDS=.*#WATCHDOG_SECONDS=0#' \
	-e 's# -f 1 /proc/uptime# -f 1 "$WATCHDOG_RUN/boot-id"#g' \
	-e 's#^NOTICE=.*#NOTICE=watchdog_notice#' \
	-e 's#^SYSRQ=.*#SYSRQ=$WATCHDOG_RUN/sysrq#' \
	-e 's#/proc/sys/kernel/random/boot_id#"$WATCHDOG_RUN/boot-id"#g' \
	-e 's#/sysroot/storage/bird-data#$WATCHDOG_DATA#g' \
	-e 's#/storage/bird-data#$WATCHDOG_DATA#g' \
	-e 's#/run/bird-data#$WATCHDOG_DATA#g' \
	-e 's#/birddata#$WATCHDOG_DATA#g' \
	-e 's#/flash#$WATCHDOG_FLASH#g' \
	-e 's#/sys/class/leds/red:status/brightness#$WATCHDOG_LED#g' \
	"$ROOT/kernel/rocknix/stock-root/bird-early.sh" >"$WATCHDOG_SCRIPT"
! grep -q '/proc/sysrq-trigger' "$WATCHDOG_SCRIPT"
{ printf '#!/bin/sh\n'
	printf 'watchdog_notice() { printf "notice\\n" >>"$WATCHDOG_EVENTS"; }\n'
	sed 1d "$WATCHDOG_SCRIPT"; } >"$WATCHDOG_SCRIPT.new"
mv "$WATCHDOG_SCRIPT.new" "$WATCHDOG_SCRIPT"
cat >"$WATCHDOG_BUSYBOX" <<'EOF'
#!/bin/sh
COMMAND=$1
shift
case "$COMMAND" in
	cut) exec /usr/bin/cut "$@" ;;
	cat) exec /bin/cat "$@" ;;
	dd) exec /bin/dd "$@" ;;
	head) exec /usr/bin/head "$@" ;;
	ls) exec /bin/ls "$@" ;;
	rm) exec /bin/rm "$@" ;;
	dmesg) printf '%s\n' 'mock kernel storage failure' ;;
	mount) printf 'mount:%s\n' "$*" >>"$WATCHDOG_EVENTS" ;;
	kill) printf 'kill:%s\n' "$*" >>"$WATCHDOG_EVENTS" ;;
	poweroff) printf 'poweroff:%s\n' "$*" >>"$WATCHDOG_EVENTS" ;;
	sleep) exec /bin/sleep 0.05 ;;
	sync) [ ! -e "$WATCHDOG_RUN/stuck" ] || exec /bin/sleep 5 ;;
	*) printf 'unexpected busybox command: %s\n' "$COMMAND" >&2; exit 91 ;;
esac
EOF
/bin/chmod 0755 "$WATCHDOG_SCRIPT" "$WATCHDOG_BUSYBOX"
export WATCHDOG_RUN WATCHDOG_DATA WATCHDOG_FLASH WATCHDOG_LED \
	WATCHDOG_EARLY_LOG WATCHDOG_EVENTS WATCHDOG_BUSYBOX
/bin/mkdir -p "$WATCHDOG_RUN" "$WATCHDOG_DATA/Bird/log" "$WATCHDOG_FLASH"
printf '%s\n' 'mock early launcher failure' >"$WATCHDOG_EARLY_LOG"
printf '%s\n' 'fixture-ready' >"$WATCHDOG_RUN/readiness-fixture"
printf '%s\n' '01234567-89ab-cdef-0123-456789abcdef' >"$WATCHDOG_RUN/boot-id"
printf '%s\n' 4321 >"$WATCHDOG_RUN/initramfs-launcher.pid"
: >"$WATCHDOG_EVENTS"
# The record is written beside the countdown. Wait for it, within reason.
watchdog_recorded() {
	RECORD_TRIES=0
	until grep -Fqx "$1" "$WATCHDOG_EVENTS"; do
		RECORD_TRIES=$((RECORD_TRIES + 1))
		[ "$RECORD_TRIES" -lt 100 ] || { printf 'no record: %s\n' "$1" >&2; exit 1; }
		/bin/sleep 0.1
	done
}
"$WATCHDOG_SCRIPT" watchdog
watchdog_recorded "mount:-o remount,ro $WATCHDOG_DATA"
# The menu loses the screen before the message appears.
[ "$(head -n 2 "$WATCHDOG_EVENTS")" = "$(printf 'kill:-KILL 4321\nnotice')" ]
[ "$(cat "$WATCHDOG_RUN/sysrq")" = b ]
WATCHDOG_LOG=$(find "$WATCHDOG_DATA/Bird/log" -type f \
	-name 'boot-watchdog-*.log' -print)
[ "$(printf '%s\n' "$WATCHDOG_LOG" | wc -l | tr -d ' ')" -eq 1 ]
grep -Fqx 'schema=bird-early-storage-watchdog-v1' "$WATCHDOG_LOG"
grep -Fqx 'boot_id=01234567-89ab-cdef-0123-456789abcdef' "$WATCHDOG_LOG"
grep -Fqx 'status=fatal reason=storage-readiness-timeout' "$WATCHDOG_LOG"
grep -Fqx 'section=mounts' "$WATCHDOG_LOG"
grep -Fqx 'section=mount-storage' "$WATCHDOG_LOG"
grep -Fq 'value=fixture-ready' "$WATCHDOG_LOG"
grep -Fqx 'section=kernel' "$WATCHDOG_LOG"
grep -Fqx 'mock kernel storage failure' "$WATCHDOG_LOG"
grep -Fqx 'poweroff:-n -f' "$WATCHDOG_EVENTS"

/bin/rm -rf "$WATCHDOG_DATA"
/bin/mkdir -p "$WATCHDOG_DATA/Bird/log"
printf '%s\n' storage-anchor-ready >"$WATCHDOG_RUN/boot-watchdog-disarmed"
: >"$WATCHDOG_EVENTS"
"$WATCHDOG_SCRIPT" watchdog
[ ! -s "$WATCHDOG_EVENTS" ]
if find "$WATCHDOG_DATA/Bird/log" -type f -print | grep -q .; then
	printf '%s\n' 'healthy watchdog left a persistent record' >&2
	exit 1
fi

/bin/rm -rf "$WATCHDOG_DATA"
/bin/rm -f "$WATCHDOG_RUN/boot-watchdog-disarmed"
printf '%s\n' 'bad/id' >"$WATCHDOG_RUN/boot-id"
: >"$WATCHDOG_EVENTS"
"$WATCHDOG_SCRIPT" watchdog
watchdog_recorded "mount:-o remount,ro $WATCHDOG_FLASH"
grep -Fqx 'schema=bird-early-storage-watchdog-v1' \
	"$WATCHDOG_FLASH/bird-watchdog-failure.txt"
grep -Fqx 'status=fatal reason=storage-readiness-timeout' \
	"$WATCHDOG_FLASH/bird-watchdog-failure.txt"
grep -Fqx 'section=kernel' "$WATCHDOG_FLASH/bird-watchdog-failure.txt"
grep -Fqx 'boot_id=unknown' "$WATCHDOG_FLASH/bird-watchdog-failure.txt"
grep -Fqx 'poweroff:-n -f' "$WATCHDOG_EVENTS"

# A failed step ends the wait at once, and a card that never finishes a
# write cannot hold back the power off.
sed 's#^WATCHDOG_SECONDS=.*#WATCHDOG_SECONDS=100000#' "$WATCHDOG_SCRIPT" >"$WATCHDOG_SCRIPT.long"
/bin/chmod 0755 "$WATCHDOG_SCRIPT.long"
/bin/mkdir -p "$WATCHDOG_DATA/Bird/log"
"$WATCHDOG_SCRIPT" storage-failed
[ -e "$WATCHDOG_RUN/boot-failed" ]
: >"$WATCHDOG_RUN/stuck"
: >"$WATCHDOG_EVENTS"
"$WATCHDOG_SCRIPT.long" watchdog
grep -Fqx 'poweroff:-n -f' "$WATCHDOG_EVENTS"
! grep -Fqx "mount:-o remount,ro $WATCHDOG_DATA" "$WATCHDOG_EVENTS"
grep -Fqx 'status=fatal reason=boot-step-failed' "$WATCHDOG_RUN/boot-watchdog-unknown.log"

printf '%s\n' 'stock-root mount-storage topology tests: PASS'
