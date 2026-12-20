#!/bin/sh
# Exercise the Mac USB client with an isolated card, lock, and SSH fixture.

set -eu

SOURCE_ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd -P)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-usb-host-test.XXXXXX")
TMP=$(CDPATH= cd -- "$TMP" && pwd -P)
trap 'rm -rf "$TMP"' 0
trap 'exit 1' HUP INT TERM

fail() {
	printf 'FAIL: %s\n' "$*" >&2
	exit 1
}

expect_failure() {
	expected=$1
	shift
	result=0
	"$@" >"$OUT" 2>&1 || result=$?
	[ "$result" -eq "$expected" ] || {
		cat "$OUT" >&2
		fail "expected exit $expected, got $result from $*"
	}
}

contains() {
	case "$(cat "$1")" in
		*"$2"*) ;;
		*) fail "$1 is missing: $2" ;;
	esac
}

REPO=$TMP/repo
TOOL=$REPO/bird-usb.sh
STOCK=$REPO/kernel/rocknix/stock-root
BIRD=$TMP/BIRD
DATA=$TMP/BIRD-DATA
BIRD_USB_HOME=$TMP/host-state
BIRD_USB_MOUNT=mount
BIRD_USB_WAIT=0
BIRD_DEVICE_INFO=$TMP/device-info.tsv
WHOLE=birdusbtest
TRACE=$TMP/trace
OUT=$TMP/output
BIN=$TMP/bin
LOCKS=$TMP/card-locks
MOUNT_TABLE=$TMP/mounts
SSH_RESULT=0
LOCK_OWNER=$$
AUTH=$DATA/Bird/dev/authorized_keys
export BIRD DATA BIRD_USB_HOME BIRD_USB_MOUNT BIRD_USB_WAIT BIRD_DEVICE_INFO
export TRACE MOUNT_TABLE SSH_RESULT LOCK_OWNER
mkdir -p "$BIN" "$STOCK" "$REPO/firmware" "$BIRD" "$DATA"
cp "$SOURCE_ROOT/bird-usb.sh" "$TOOL"
cp "$SOURCE_ROOT/kernel/rocknix/usb-screen-off-charge.py" "$REPO/kernel/rocknix/"
cp "$SOURCE_ROOT/kernel/rocknix/usb-save-rescue.py" "$REPO/kernel/rocknix/"
cp "$SOURCE_ROOT/kernel/rocknix/usb-battery-policy.py" "$REPO/kernel/rocknix/"
cp "$SOURCE_ROOT/firmware/mac-stock-root-card-identity.sh" "$REPO/firmware/"
# Use the real lock operations with a private lock namespace for the fixture.
sed "s|^	BIRD_CARD_LOCK_ROOT=/tmp/bird-card-locks$|	BIRD_CARD_LOCK_ROOT='$LOCKS'|" \
	"$SOURCE_ROOT/firmware/mac-bird-card-lock.sh" >"$REPO/firmware/mac-bird-card-lock.sh"
contains "$REPO/firmware/mac-bird-card-lock.sh" "BIRD_CARD_LOCK_ROOT='$LOCKS'"

cat >"$BIN/stub" <<'STUB'
#!/bin/sh
set -eu
program=${0##*/}
printf '%s\n' "$program" >>"$TRACE"
printf '<%s>\n' "$@" >>"$TRACE"
case "$program" in
	mount)
		# The card's volumes exist only once the device was told to show them.
		[ "${CARD_MODE:-0}" -eq 0 ] || grep -q 'bird-usb-link.sh card' "$TRACE" || exit 0
		cat "$MOUNT_TABLE"
		;;
	ssh)
		cat >"$TRACE.stdin"
		for arg do :; done
		case "$arg" in
			'for p in /run/bird/unsaved-'*) exit "${SSH_PROBE:-0}" ;;
			'python3 -I -B - '*)
				[ -n "${RESCUE_ROOT:-}" ] || exit 99
				sed "s|/run/bird|$RESCUE_ROOT|g" "$TRACE.stdin" | sh -c "$arg"
				exit $? ;;
			'cat /run/bird/unsaved-'*)
				[ -n "${RESCUE_ROOT:-}" ] || exit 99
				cat "$RESCUE_ROOT/${arg#cat /run/bird/}"
				[ -z "${CORRUPT:-}" ] || printf mismatch
				exit 0 ;;
		esac
		[ "$arg" != true ] || [ "${SSH_PROBE:-unset}" = unset ] || exit "$SSH_PROBE"
		for arg do
			case "$arg" in
				UserKnownHostsFile=*)
					hosts=${arg#*=}
					hosts=${hosts#\"}
					hosts=${hosts%\"}
					if [ "${SSH_ENROLL:-0}" -eq 1 ]; then
						printf '%s\n' 'stub enrollment' >>"$hosts"
					fi
					;;
			esac
		done
		[ -z "${SSH_ERROR:-}" ] || printf '%s\n' "$SSH_ERROR" >&2
		exit "$SSH_RESULT"
		;;
	ssh-keygen)
		for arg do key=$arg; done
		[ ! -e "$key" ] || exit 91
		printf 'private fixture\n' >"$key"
		printf 'ssh-ed25519 public-fixture birdos-usb\n' >"$key.pub"
		;;
	scp)
		for arg do dest=$arg; done
		mkdir "$dest"
		;;
	diskutil) [ "$#" -eq 2 ] && [ "$1" = eject ] ;;
	ioreg)
		[ "$*" = '-p IOUSB -w0' ] || exit 99
		if [ -n "${USB_MODE:-}" ]; then
			printf '  | +-o birdOS %s@00100000  <class IOUSBHostDevice>\n' "$USB_MODE"
		fi
		;;
	systemctl)
		if [ "$*" = 'is-active bird-charge-limit.service' ] || [ "$*" = 'is-active powerstate.service' ]; then
			printf '%s\n' "${LIMITER_STATE:-active}"
			[ "${LIMITER_STATE:-active}" = active ] || exit 3
			exit 0
		fi
		[ "$*" = 'list-units --failed --plain --no-legend --no-pager' ] || exit 99
		printf '%s\n' 'fixture.service loaded failed failed Fixture'
		;;
	ps)
		[ "$#" -eq 4 ] && [ "$1" = -p ] && [ "$3" = -o ] || exit 99
		case "$4" in
			lstart=) printf '%s\n' "fixture$2" ;;
			state=) [ "$2" = "$LOCK_OWNER" ] && printf '%s\n' S ;;
			*) exit 99 ;;
		esac
		;;
	*) exit 99 ;;
esac
STUB
chmod 0755 "$BIN/stub"
for program in ssh scp ssh-keygen diskutil ioreg mount ps systemctl; do
	ln -s stub "$BIN/$program"
done
PATH=$BIN:$PATH
export PATH

printf '%s\t%s\t%s\n' \
	"$BIRD" 'Part of Whole' "$WHOLE" \
	"$DATA" 'Part of Whole' "$WHOLE" \
	"/dev/$WHOLE" 'Device Location' External \
	"/dev/$WHOLE" 'Removable Media' Removable \
	"/dev/$WHOLE" 'Disk Size' '(512074186752 Bytes)' \
	"$BIRD" 'Device Identifier' "${WHOLE}s1" \
	"$BIRD" 'Partition Offset' '16777216 Bytes' \
	"$BIRD" 'Disk Size' '(134217728 Bytes)' \
	"$BIRD" 'Volume Read-Only' No \
	"$DATA" 'Device Identifier' "${WHOLE}s6" \
	"$DATA" 'Partition Offset' '8753512448 Bytes' \
	"$DATA" 'Disk Size' '(503320672768 Bytes)' \
	"$DATA" 'Volume Read-Only' No \
	"/dev/${WHOLE}s5" 'Partition Offset' '163577856 Bytes' \
	"/dev/${WHOLE}s5" 'Disk Size' '(8589934592 Bytes)' >"$BIRD_DEVICE_INFO"
sed 's/Removable$/Fixed/' "$BIRD_DEVICE_INFO" >"$TMP/wrong-info.tsv"
printf '/dev/%ss1 on %s (msdos, local, fskit)\n/dev/%ss6 on %s (exfat, local)\n' \
	"$WHOLE" "$BIRD" "$WHOLE" "$DATA" >"$MOUNT_TABLE"
cp "$MOUNT_TABLE" "$TMP/mounted"

: >"$TRACE"
expect_failure 1 env BIRD_DEVICE_INFO="$TMP/wrong-info.tsv" "$TOOL" setup
contains "$OUT" 'refusing non-removable disk'
[ ! -e "$BIRD_USB_HOME" ] || fail 'wrong card created host state'
mkdir "$TMP/other"
ln -s "$TMP/other" "$DATA/Bird"
expect_failure 1 "$TOOL" setup
contains "$OUT" "refusing symlink: $DATA/Bird"
rm "$DATA/Bird"
mkdir "$DATA/Bird"
ln -s "$TMP/other" "$DATA/Bird/dev"
expect_failure 1 "$TOOL" setup
contains "$OUT" "refusing symlink: $DATA/Bird/dev"
rm "$DATA/Bird/dev"
[ -z "$(ls -A "$TMP/other")" ] || fail 'setup wrote through a symlink'

"$TOOL" setup >"$OUT"
contains "$OUT" 'authorized_keys enables USB SSH'
contains "$OUT" 'setup --remove'
[ "$(stat -c '%a' "$BIRD_USB_HOME" 2>/dev/null || stat -f '%Lp' "$BIRD_USB_HOME")" = 700 ] || fail 'wrong state directory mode'
cmp -s "$AUTH" "$BIRD_USB_HOME/usb_ed25519.pub" || fail 'wrong authorized key'
inode=$(stat -c '%i' "$AUTH" 2>/dev/null || stat -f '%i' "$AUTH")
"$TOOL" setup >"$OUT"
[ "$(stat -c '%i' "$AUTH" 2>/dev/null || stat -f '%i' "$AUTH")" = "$inode" ] || fail 'setup rewrote the unchanged key'
[ "$(awk '$0 == "ssh-keygen" {n++} END {print n+0}' "$TRACE")" -eq 1 ] ||
	fail 'setup did not generate exactly one key'
for option in '<ed25519>' '<-N>' '<>' '<birdos-usb>'; do
	contains "$TRACE" "$option"
done
printf 'keep\n' >"$DATA/Bird/dev/other"
"$TOOL" setup --remove >"$OUT"
"$TOOL" setup --remove >"$OUT"
[ ! -e "$AUTH" ] && [ -f "$DATA/Bird/dev/other" ] && [ -f "$BIRD_USB_HOME/usb_ed25519" ] ||
	fail 'setup --remove touched the wrong files'
ln -s "$DATA/Bird/dev/other" "$AUTH"
expect_failure 1 "$TOOL" setup --remove
expect_failure 1 "$TOOL" setup
[ -L "$AUTH" ] && [ "$(cat "$DATA/Bird/dev/other")" = keep ] || fail 'unsafe key handling'
rm "$AUTH"
printf '%s\n' 'ok - setup, idempotence, identity checks, symlink refusal, and removal'

: >"$TRACE"
"$TOOL" ssh printf '%s\n' "don't expand \$HOME" </dev/null
for option in '<-F>' '</dev/null>' '<-i>' "<$BIRD_USB_HOME/usb_ed25519>" '<BindAddress=10.55.0.2>' \
	'<IdentitiesOnly=yes>' '<PasswordAuthentication=no>' \
	"<UserKnownHostsFile=\"$BIRD_USB_HOME/known_hosts\">" '<GlobalKnownHostsFile=/dev/null>' \
	'<StrictHostKeyChecking=accept-new>' '<ConnectTimeout=5>' '<ServerAliveInterval=5>' \
	'<ServerAliveCountMax=3>' '<root@10.55.0.1>'; do
	contains "$TRACE" "$option"
done
if awk '$0 == "<BatchMode=yes>" {found=1} END {exit !found}' "$TRACE"; then
	fail 'interactive SSH requested batch mode'
fi
remote=$(sed -n '$s/^<\(.*\)>$/\1/p' "$TRACE")
[ "$(sh -c "$remote")" = "don't expand \$HOME" ] || fail 'remote arguments lost quoting'

: >"$TRACE"
BIRD_USB_SLOT=2 "$TOOL" ssh true </dev/null
contains "$TRACE" '<BindAddress=10.55.2.2>'
contains "$TRACE" '<root@10.55.2.1>'
BIRD_USB_SLOT=1 "$TOOL" status >"$OUT"
contains "$OUT" 'SSH at 10.55.1.1 reachable: yes'
for action in setup card eject; do
    expect_failure 1 env BIRD_USB_SLOT=1 "$TOOL" "$action"
done
expect_failure 1 env BIRD_USB_SLOT=12 "$TOOL" ssh true

printf 'existing trust\n' >"$BIRD_USB_HOME/known_hosts"
SSH_ENROLL=1 "$TOOL" status >"$OUT"
contains "$OUT" 'USB key present: yes'
contains "$OUT" 'SSH at 10.55.0.1 reachable: yes'
contains "$OUT" 'BIRD volume mounted: yes'
contains "$TRACE" '<BatchMode=yes>'
contains "$TRACE" '<true>'
[ "$(cat "$BIRD_USB_HOME/known_hosts")" = 'existing trust' ] || fail 'status modified trust'
SSH_RESULT=255 "$TOOL" status >"$OUT"
contains "$OUT" 'SSH at 10.55.0.1 reachable: no'
: >"$MOUNT_TABLE"
expect_failure 1 env SSH_RESULT=255 "$TOOL" status
contains "$OUT" 'BIRD volume mounted: no'
cp "$TMP/mounted" "$MOUNT_TABLE"
"$TOOL" logs "$TMP/log copy"
contains "$TRACE" '<root@10.55.0.1:/storage/bird-data/Bird/log/>'
contains "$TRACE" '<-r>'
expect_failure 1 "$TOOL" logs "$TMP/log copy"
contains "$OUT" 'destination already exists'
printf '%s\n' 'ok - SSH options and quoting, read-only status, and log destination'

: >"$TRACE"
sed -n '2p' "$TMP/mounted" >"$MOUNT_TABLE"
expect_failure 1 env USB_MODE=card "$TOOL" doctor
contains "$OUT" 'birdOS USB gadget: card'
contains "$OUT" 'BIRD: not mounted'
contains "$OUT" "on $DATA (exfat, local)"
contains "$OUT" 'unavailable in card mode'
if grep -qx ssh "$TRACE"; then
	fail 'doctor tried SSH in USB card mode'
fi
cp "$TMP/mounted" "$MOUNT_TABLE"
USB_MODE=card "$TOOL" doctor >"$OUT"
contains "$OUT" 'Card identity and writable mounts: verified'
expect_failure 1 env USB_MODE=card BIRD_DEVICE_INFO="$TMP/wrong-info.tsv" "$TOOL" doctor
contains "$OUT" 'refusing non-removable disk'
: >"$MOUNT_TABLE"
expect_failure 1 env USB_MODE=link SSH_RESULT=255 SSH_ERROR='host key changed' "$TOOL" doctor
contains "$OUT" 'birdOS USB gadget: network'
contains "$OUT" 'host key changed'
lease_error="bind 10.55.0.2: Can't assign requested address"
expect_failure 1 env USB_MODE=link SSH_RESULT=255 SSH_ERROR="$lease_error" "$TOOL" doctor
contains "$OUT" 'no birdOS USB address (10.55.0.2)'
contains "$OUT" 'reconnect USB'
expect_failure 1 env USB_MODE=link SSH_RESULT=255 SSH_ERROR='Operation timed out' "$TOOL" doctor
contains "$OUT" 'handheld is not responding'
sed -n '2p' "$TMP/mounted" >"$MOUNT_TABLE"
expect_failure 1 env USB_MODE=link SSH_RESULT=255 SSH_ERROR="$lease_error" "$TOOL" doctor
if grep -q 'reconnect USB' "$OUT"; then fail 'suggested cable pull with data mounted'; fi
: >"$MOUNT_TABLE"
USB_MODE=link SSH_ENROLL=1 "$TOOL" doctor >"$OUT"
contains "$OUT" 'USB SSH: reachable'
[ "$(cat "$BIRD_USB_HOME/known_hosts")" = 'existing trust' ] || fail 'doctor modified trust'
cp "$TMP/mounted" "$MOUNT_TABLE"
printf '%s\n' 'ok - doctor identifies incomplete card mode, bad identity, and SSH failures'

: >"$TRACE"
"$TOOL" snapshot
contains "$TRACE" '<BatchMode=yes>'
contains "$TRACE" '<sh -s>'
PROC=$TMP/proc
RUN=$TMP/run
STORAGE=$TMP/storage
mkdir -p "$PROC/sys/kernel/random" "$PROC/self" "$RUN/bird" "$STORAGE/bird-data/Bird/log"
printf 'boot-fixture\n' >"$PROC/sys/kernel/random/boot_id"
printf '12.34 23.45\n' >"$PROC/uptime"
printf 'quiet bird_release=dev-current panic=5\n' >"$PROC/cmdline"
printf '10 0 0:22 /bird/live/fix.sh /flash/bird/fix.sh rw - tmpfs tmpfs rw\n' >"$PROC/self/mountinfo"
printf 'first_frame_visible boot_ms=535 input_ready=1\n' >"$RUN/bird/initramfs-launcher.log"
touch "$RUN/bird/bird-first-frame-ready" "$RUN/bird/bird-storage-anchor-ready"
printf 'Bird USB link ready\n' >"$STORAGE/bird-data/Bird/log/usb-link-latest.log"
printf 'ordinary boot chatter\nBird autostart step failed: audio status=127\n' >"$TMP/boot.log"
SUPPLIES=$TMP/supplies
POLICY=$STORAGE/bird-data/Bird/state/battery-policy
mkdir -p "$SUPPLIES/battery" "$SUPPLIES/axp20x-usb" "$RUN/bird-battery-policy" "${POLICY%/*}"
touch "$RUN/bird-battery-policy/ready"
printf '1\n' >"$SUPPLIES/axp20x-usb/online"
printf '1\n' >"$SUPPLIES/axp20x-usb/present"
printf 'Good\n' >"$SUPPLIES/axp20x-usb/health"
printf '5100000\n' >"$SUPPLIES/axp20x-usb/voltage_now"
printf 'Good\n' >"$SUPPLIES/battery/health"
printf '1024000\n' >"$SUPPLIES/battery/constant_charge_current_max"
printf '100000\n' >"$SUPPLIES/axp20x-usb/input_current_limit"
printf '100\n' >"$SUPPLIES/battery/capacity"
printf 'Not charging\n' >"$SUPPLIES/battery/status"
printf 'B1\106\000' >"$POLICY"
sed -e "s|/proc/|$PROC/|g" \
	-e "s|/sys/class/power_supply/|$SUPPLIES/|g" \
	-e "s|/run/bird-powerstate/|$RUN/bird-powerstate/|g" \
	-e "s|/run/bird-battery-policy/|$RUN/bird-battery-policy/|g" \
	-e "s|/var/log/boot.log|$TMP/boot.log|g" \
	-e "s|/run/bird/|$RUN/bird/|g" -e "s|/storage/bird-data/|$STORAGE/bird-data/|g" \
	"$TRACE.stdin" >"$TMP/snapshot.sh"
sh "$TMP/snapshot.sh" >"$OUT"
for entry in 'boot_id=boot-fixture' 'uptime_seconds=12.34' 'release=dev-current' \
	'axp20x-usb/online=1' 'battery/status=Not charging' 'battery/capacity=100' \
	'axp20x-usb/input_current_limit=100000' \
	'axp20x-usb/voltage_now=5100000' 'axp20x-usb/present=1' 'axp20x-usb/health=Good' \
	'battery/health=Good' 'battery/current_now_calibration=unknown' \
	'battery/constant_charge_current_max=1024000' \
	'battery/current_now=unavailable' 'limiter=active ready=yes' 'saved_limit=70 passthrough=0' \
	'bird-first-frame-ready=present' 'bird-storage-anchor-ready=present' \
	'application-contract-ready=absent' 'fixture.service' '/bird/live/fix.sh /flash/bird/fix.sh' \
	'Bird autostart step failed: audio status=127' \
	'first_frame_visible boot_ms=535' 'Bird USB link ready'; do
	contains "$OUT" "$entry"
done
! grep -q 'ordinary boot chatter' "$OUT" || fail 'snapshot copied unrelated boot log lines'
printf '!' >>"$POLICY"
rm "$RUN/bird-battery-policy/ready"
LIMITER_STATE=inactive sh "$TMP/snapshot.sh" >"$OUT"
contains "$OUT" 'policy=invalid-or-unreadable'
contains "$OUT" 'limiter=inactive ready=no'
mkdir -p "$RUN/bird-powerstate"
touch "$RUN/bird-powerstate/charge-ready"
sh "$TMP/snapshot.sh" >"$OUT"
contains "$OUT" 'limiter_unit=powerstate.service'
contains "$OUT" 'limiter=active ready=yes'
contains "$OUT" 'Bird USB link ready'
expect_failure 255 env SSH_RESULT=255 "$TOOL" snapshot
printf '%s\n' 'ok - snapshot reports release, readiness, runtime file mounts, and live logs'

: >"$TRACE"
expect_failure 1 "$TOOL" portmaster unexpected
[ ! -s "$TRACE" ] || fail 'invalid PortMaster request contacted the device'
expect_failure 255 env SSH_RESULT=255 "$TOOL" portmaster
"$TOOL" portmaster
contains "$TRACE" '</usr/bin/python3 -I -B ->'
sed -e "s|/proc/|$PROC/|g" -e "s|/storage/|$STORAGE/|g" "$TRACE.stdin" >"$TMP/report.py"
python3 - "$TMP/report.py" "$PROC" "$STORAGE" <<'PY'
from pathlib import Path
import subprocess
import sys

script, proc, storage = map(Path, sys.argv[1:])
(proc / "sys/kernel/random/boot_id").write_text("abcd0123-1234-5678\n")
logs = storage / "bird-data/Bird/log"
def report(*fields):
    output = subprocess.check_output([sys.executable, "-I", "-B", script], text=True)
    assert "PRIVATE" not in output, output
    for field in fields:
        assert field in output.split(), (field, output)

(logs / "stock-root-content-abcd0123-500-kind4.log").write_text("PRIVATE")
(logs / "stock-root-content-PRIVATE-500-portmaster.log").write_text("PRIVATE")
(logs / "stock-root-content-abcd0123-900-portmaster.log").symlink_to(logs / "usb-link-latest.log")
report("session=missing")
old = logs / "stock-root-content-11111111-4567-portmaster.log"
old.write_text("Bird portmaster launch start\nTimeoutError: PRIVATE\n")
report("current_boot=abcd0123", "session=previous", "boot=11111111", "provider_error=timeout")

latest = logs / "stock-root-content-abcd0123-100-portmaster.log"
latest.write_text("display_path=kiosk\nBird Sway start failed stage=socket-timeout\n")
old.touch()
(logs / "stock-root-content-abcd0123-99-portmaster.log").write_text(old.read_text())
report("session=current", "start_cs=100", "display=kiosk", "failure_stage=compositor",
       "provider_error=none-observed")
ready = "display_path=kiosk\nBird content stage=kiosk-ready uptime=2\nBird portmaster prepare status=0 uptime=3\n"
latest.write_text(ready + "Bird portmaster battery-cache unavailable\n")
report("failure_stage=battery-cache")
network = ready + "profile=PRIVATE\nBird portmaster network-start status="
latest.write_text(network + "1\n")
report("failure_stage=network-start", "network_start=1", "launch=not-observed")
stop = network + "69\nBird portmaster network stop status="
latest.write_text(stop + "1\n")
report("failure_stage=network-stop", "network_start=69")
launch = "Bird portmaster launch start\n"
done = "Bird portmaster launch status=0\nBird ROCKNIX session result=0 uptime=8\n"
latest.write_text(stop + "ok\nBird portmaster launch offline\n" + launch +
                  "Traceback (most recent call last):\nModuleNotFoundError: PRIVATE\n" + done)
report("network_start=69", "network_stop=ok", "ready=kiosk", "launch=offline", "wrapper_status=0",
       "failure_stage=unknown", "provider_error=dependency")
latest.write_text(network + "0\n" + launch + "xkbcommon: ERROR: PRIVATE\n" + done + "TimeoutError: PRIVATE\n")
report("launch=online", "session_status=0", "failure_stage=unknown", "provider_error=none-observed")
latest.write_text(network + "0\n" + launch + "Bird managed scope return status=143 class=sigterm uptime=9\n"
                  "Bird portmaster launch status=143\nBird ROCKNIX session result=143 uptime=10\n")
report("termination=sigterm", "wrapper_status=143", "failure_stage=unknown")
latest.write_text(network + "0\n" + launch + "Bird portmaster launch status=1\n")
report("failure_stage=wrapper")
print("ok - direct PortMaster diagnostics isolate boots, launch stages, offline handoff and provider errors")
PY

printf 'runtime fixture\n' >"$STOCK/test-script.sh"
mkdir "$STOCK/subdir"
cp "$STOCK/test-script.sh" "$STOCK/subdir/nested.sh"
cp "$STOCK/test-script.sh" "$STOCK/invalid name"
cp "$STOCK/test-script.sh" "$TMP/outside.sh"
ln -s test-script.sh "$STOCK/symlink.sh"
: >"$TRACE"
for invalid in "$STOCK/subdir/nested.sh" "$STOCK/invalid name" "$TMP/outside.sh" "$STOCK/symlink.sh"; do
	expect_failure 1 "$TOOL" try "$STOCK/test-script.sh" "$invalid"
done
[ ! -s "$TRACE" ] || fail 'try contacted SSH before validating every input'
(
	cd "$REPO"
	"$TOOL" try ./kernel/rocknix/stock-root/test-script.sh >"$OUT"
)
contains "$OUT" 'A reboot undoes'
cmp -s "$TRACE.stdin" "$STOCK/test-script.sh" || fail 'try did not pipe file contents'
for command in "test -f '/flash/bird/test-script.sh'" 'umask 022' \
	'mkdir -p /run/bird/live' "cat > '/run/bird/live/test-script.sh.new'" \
	"chmod 0755 '/run/bird/live/test-script.sh.new'" \
	"mv -f '/run/bird/live/test-script.sh.new' '/run/bird/live/test-script.sh'" \
	"grep -q ' /flash/bird/test-script.sh ' /proc/self/mountinfo" "umount '/flash/bird/test-script.sh'" \
	"mount --bind '/run/bird/live/test-script.sh' '/flash/bird/test-script.sh'"; do
	contains "$TRACE" "$command"
done

"$TOOL" try --undo
contains "$TRACE" '<sh -s>'
contains "$TRACE.stdin" '/proc/self/mountinfo'
cat >"$TMP/mountinfo" <<'MOUNTS'
10 0 8:5 / / rw - ext4 /dev/root rw
20 10 0:22 / /run rw - tmpfs tmpfs rw
30 10 8:1 /bird-releases/prod/bird /flash/bird ro - vfat /dev/mmcblk0p1 ro
31 30 0:22 /bird/live/test-script.sh /flash/bird/test-script.sh rw - tmpfs tmpfs rw
32 30 0:22 /bird/other/other.sh /flash/bird/other.sh rw - tmpfs tmpfs rw
33 30 0:22 /bird/live/deep.sh /flash/bird/subdir/deep.sh rw - tmpfs tmpfs rw
34 30 8:5 /bird/live/isolate.sh /flash/bird/isolate.sh rw - ext4 /dev/root rw
35 30 0:22 /bird/live/folder /flash/bird/folder rw - tmpfs tmpfs rw
36 30 0:22 /bird/live/covered.sh /flash/bird/covered.sh rw - tmpfs tmpfs rw
37 36 0:22 /other/covered.sh /flash/bird/covered.sh rw - tmpfs tmpfs rw
MOUNTS
mkdir -p "$TMP/targets/folder" "$TMP/targets/subdir"
touch "$TMP/targets/test-script.sh" "$TMP/targets/other.sh" \
	"$TMP/targets/subdir/deep.sh" "$TMP/targets/isolate.sh" "$TMP/targets/covered.sh"
# Rewrite the input and the actual unmount operation, leaving the mountinfo
# selection logic and its device paths intact.
sed -e "s|/proc/self/mountinfo|$TMP/mountinfo|" \
	-e "s|if \[ -f \"\$target\" \] \&\& \[ ! -L \"\$target\" \]; then|target='$TMP/targets'/\${target##*/}; if [ -f \"\$target\" ] \&\& [ ! -L \"\$target\" ]; then|" \
	-e 's/umount "\$target"/printf "%s\\n" "$target"/' "$TRACE.stdin" >"$TMP/undo.sh"
[ "$(sh "$TMP/undo.sh")" = "$TMP/targets/test-script.sh" ] || fail 'undo selected the wrong mounts'
printf '%s\n' 'ok - live file validation, bind commands, and selective undo'

RESCUE_ROOT=$TMP/rescue
export RESCUE_ROOT
owner=1234567890abcdef1234567890abcdef
pending=$RESCUE_ROOT/unsaved-$owner
mkdir -p "$pending"
printf 'a game.state.auto' >"$pending/0.path"
printf 'hello\000world' >"$pending/0.data"
expect_failure 1 "$TOOL" rescue-save ../bad "$TMP/bad"
touch "$RESCUE_ROOT/content-session.pid"
expect_failure 1 "$TOOL" rescue-save "$owner" "$TMP/busy"
rm "$RESCUE_ROOT/content-session.pid"
expect_failure 1 env CORRUPT=1 "$TOOL" rescue-save "$owner" "$TMP/mismatch"
[ -d "$pending" ] || fail 'failed rescue released hold'
"$TOOL" rescue-save "$owner" "$TMP/export"
cmp "$TMP/export/0.data" "$RESCUE_ROOT/rescued-$owner/0.data"
cmp "$TMP/export/0.path" "$RESCUE_ROOT/rescued-$owner/0.path"
[ ! -d "$pending" ] && [ -s "$TMP/export/inventory.json" ] || fail 'missing rescue receipt'
unset RESCUE_ROOT
SSH_PROBE=0
export SSH_PROBE
: >"$TRACE"
expect_failure 1 "$TOOL" card
contains "$OUT" 'BIRD is already mounted'
CARD_MODE=1
export CARD_MODE
: >"$TRACE"
expect_failure 1 env SSH_PROBE=255 "$TOOL" card
contains "$OUT" 'does not answer SSH'
: >"$TRACE"
SSH_RESULT=255 "$TOOL" card >"$OUT"
contains "$TRACE" '</flash/bird/bird-usb-link.sh card>'
contains "$OUT" "on $BIRD (msdos, local, fskit)"
: >"$TRACE"
expect_failure 1 env SSH_RESULT=1 "$TOOL" card
[ "$(grep -c '^mount$' "$TRACE")" = 1 ] || {
	fail 'card polled mounts after a remote failure'
}
: >"$TRACE"
expect_failure 1 env BIRD_DEVICE_INFO="$TMP/wrong-info.tsv" "$TOOL" card
contains "$OUT" 'timed out waiting for verified BIRD and BIRD-DATA mounts'
sed -n '1p' "$TMP/mounted" >"$MOUNT_TABLE"
: >"$TRACE"
expect_failure 1 env SSH_RESULT=255 "$TOOL" card
contains "$OUT" 'timed out waiting for verified BIRD and BIRD-DATA mounts'
cp "$TMP/mounted" "$MOUNT_TABLE"
unset CARD_MODE
SSH_RESULT=255 "$TOOL" reboot
contains "$TRACE" '<systemctl --no-block start reboot.target>'
expect_failure 1 env SSH_RESULT=1 "$TOOL" reboot
printf '%s\n' 'ok - card reboots, verifies mounts, and times out'

# The card lock relies on macOS /usr/bin/lockf, so eject is macOS-only.
if [ -x /usr/bin/lockf ]; then
	mkdir -m 700 "$LOCKS"
	ln -s "$$:fixture$$:0" "$LOCKS/$WHOLE.lock"
	: >"$TRACE"
	expect_failure 1 "$TOOL" eject
	contains "$OUT" 'another Bird card transaction is active'
	if awk '$0 == "diskutil" {found=1} END {exit !found}' "$TRACE"; then
		fail 'eject called diskutil while locked'
	fi
	rm "$LOCKS/$WHOLE.lock"
	"$TOOL" eject >"$OUT"
	contains "$OUT" 'device restarts by itself'
	contains "$TRACE" '<eject>'
	contains "$TRACE" "</dev/$WHOLE>"
else
	printf '%s\n' 'skip - locked and successful eject need macOS /usr/bin/lockf'
fi

: >"$TRACE"
"$TOOL" --help >"$OUT"
contains "$OUT" 'Usage: ./bird-usb.sh'
contains "$OUT" 'try --undo'
[ ! -s "$TRACE" ] || fail 'help invoked an external device tool'
printf '%s\n' 'ok - locked eject, successful eject, and help'

: >"$TRACE"
expect_failure 1 "$TOOL" setup-screen-off-charge unexpected
[ ! -s "$TRACE" ] || fail 'invalid screen-off setup contacted the device'
"$TOOL" setup-screen-off-charge >"$OUT"
contains "$TRACE" '<BatchMode=yes>'
contains "$TRACE" 'mktemp -d /run/bird-screen-off-install.XXXXXX'
contains "$TRACE" '/usr/bin/python3 -I -B "$stage/activate.py" install'
cmp -s "$TRACE.stdin" "$REPO/kernel/rocknix/usb-screen-off-charge.py" ||
	fail 'screen-off setup uploaded different helper bytes'
printf '%s\n' 'ok - screen-off setup uploads only the exact helper and runs its installer'

: >"$TRACE"
"$TOOL" setup-battery-settings >"$OUT"
contains "$TRACE" 'mktemp -d /run/bird-battery-install.XXXXXX'
contains "$TRACE" '/usr/bin/python3 -I -B "$stage/policy.py" install'
cmp -s "$TRACE.stdin" "$REPO/kernel/rocknix/usb-battery-policy.py" ||
	fail 'battery setup uploaded different policy bytes'

python3 - "$REPO/kernel/rocknix/usb-battery-policy.py" "$TMP" <<'PY'
from pathlib import Path
import runpy
import sys

helper = runpy.run_path(sys.argv[1])
supplies = Path(sys.argv[2]) / "battery-supplies"
usb = supplies / "axp20x-usb"
battery = supplies / "battery"
usb.mkdir(parents=True)
battery.mkdir()
status = battery / "status"
input_power = usb / "online"
capacity = battery / "capacity"
update = helper["update_charger"]
source = helper["UsbInput"](supplies)
limit = usb / "input_current_limit"
notice = battery / "uevent"
limit.write_text("1500000\n")
(battery / "present").write_text("1\n")
(battery / "health").write_text("Good\n")
(usb / "health").write_text("Good\n")
(usb / "voltage_now").write_text("5100000\n")

def simulate(level, policy, previous, was_online=True):
    capacity.write_text(str(level))
    return update(supplies, policy, previous, was_online, source)

input_power.write_text("1")
status.write_text("Charging\n")
assert simulate(100, (70, False), None, was_online=False) == (False, True)
assert status.read_text() == "Not charging\n" and capacity.read_text() == "100"
assert limit.read_text() == "100000\n" and notice.read_text() == "change\n"
notice.write_text("")
assert simulate(100, (70, False), False) == (False, True)
assert notice.read_text() == ""
assert simulate(99, (70, False), False) == (False, True)
assert notice.read_text() == "change\n"
assert simulate(99, (70, True), False) == (False, True)
assert limit.read_text() == "1500000\n"
assert simulate(71, (70, False), False) == (False, True)
assert limit.read_text() == "100000\n"
assert simulate(70, (70, False), False) == (False, True)
assert limit.read_text() == "1500000\n"
sample = helper["gauge_sample"]
packet = b"change@\0POWER_SUPPLY_NAME=battery\0POWER_SUPPLY_CAPACITY="
assert sample(packet + b"69\0") == 69
alert = helper["health_alert"]
assert alert(packet + b"69\0POWER_SUPPLY_HEALTH=Hot\0")
assert not alert(packet + b"69\0POWER_SUPPLY_HEALTH=Good\0")
assert not alert(packet.replace(b"battery", b"pad") + b"69\0POWER_SUPPLY_HEALTH=Hot\0")
for bad in (b"69", b"\0", b"101\0", b"99999999999\0", b"-1\0", b"9a\0"):
    assert sample(packet + bad) is None
assert sample(packet.replace(b"battery", b"pad") + b"69\0") is None
notice.write_text("")
capacity.write_text("69")
assert update(supplies, (70, False), False, True, source, 69) == (False, True)
assert notice.read_text() == "" and source.capacity == 69
assert simulate(69, (70, False), False) == (False, True)
capacity.write_text("68")
assert update(supplies, (70, False), False, True, source, 68) == (True, True)
assert notice.read_text() == "change\n"
assert status.read_text() == "Charging\n"
assert simulate(80, (80, False), True) == (False, True)
assert status.read_text() == "Not charging\n"
assert simulate(79, (80, False), False) == (False, True)
assert simulate(78, (80, False), False) == (True, True)
assert status.read_text() == "Charging\n"
assert simulate(55, (80, True), True) == (False, True)
assert simulate(55, (80, False), False) == (True, True)
assert simulate(100, (100, False), False) == (True, True)
input_power.write_text("0")
assert simulate(50, (80, True), True) == (True, False)
assert status.read_text() == "Charging\n"
input_power.write_text("1")
assert simulate(50, (80, True), False, was_online=False) == (False, True)
assert status.read_text() == "Not charging\n"

# Service stop, external renegotiation and USB detach must not carry the
# old source's current into another connection.
simulate(91, (70, False), False)
source.restore()
assert limit.read_text() == "1500000\n"
simulate(91, (70, False), False)
limit.write_text("500000\n")
simulate(91, (70, True), False)
assert limit.read_text() == "500000\n"
simulate(91, (70, False), False)
input_power.write_text("0")
assert simulate(91, (70, False), False) == (False, False)
input_power.write_text("1")
assert simulate(91, (70, True), False, was_online=False) == (False, True)
assert limit.read_text() == "100000\n" and source.saved is None

# A reboot may retain the 100 mA setting but lose the in-memory owner.
# Never infer a budget from the charger label or the board maximum.
from unittest.mock import patch
gadget = supplies / "birdlink"
udc = supplies / "udc/musb"
udc.mkdir(parents=True)
(gadget / "configs/c.1").mkdir(parents=True)
power = gadget / "configs/c.1/MaxPower"
(gadget / "UDC").write_text("musb\n")
power.write_text("500\n")
(udc / "state").write_text("configured\n")
(udc / "function").write_text("birdlink\n")
(usb / "usb_type").write_text("Unknown SDP [DCP] CDP\n")
with patch.dict(update.__globals__, GADGET=gadget, UDC=udc.parent), \
        patch("time.monotonic") as clock:
    source = helper["UsbInput"](supplies)
    clock.return_value = 0
    assert simulate(46, (70, False), None, was_online=False) == (True, True)
    assert status.read_text() == "Charging\n" and limit.read_text() == "100000\n"
    for path, bad in ((power, "2"), (power, "1500"), (gadget / "UDC", ""),
                      (udc / "state", "suspended"), (udc / "function", "card"),
                      (usb / "health", "Unknown"), (battery / "health", "Hot"),
                      (usb / "voltage_now", "4200000"), (usb / "voltage_now", "?")):
        good = path.read_text()
        path.write_text(bad)
        clock.return_value += 10
        simulate(46, (70, False), True)
        path.write_text(good)
        simulate(46, (70, False), True)
        assert limit.read_text() == "100000\n"
    input_power.write_text("0")
    assert simulate(46, (70, False), True) == (True, False)
    input_power.write_text("1")
    clock.return_value += 10
    simulate(46, (70, False), True, was_online=False)
    clock.return_value += 9
    simulate(46, (70, False), True)
    assert limit.read_text() == "100000\n"
    clock.return_value += 1
    notice.write_text("")
    simulate(46, (70, False), True)
    assert limit.read_text() == "500000\n" and notice.read_text() == "change\n"
    # Preserve a new negotiation or a deliberate reduction later in the session.
    limit.write_text("100000\n")
    for _ in range(3):
        clock.return_value += 10
        simulate(47, (70, False), True)
    assert limit.read_text() == "100000\n"
    source = helper["UsbInput"](supplies)
    simulate(47, (70, False), None, was_online=False)
    limit.write_text("250000\n")
    clock.return_value += 10
    simulate(47, (70, False), True)
    assert limit.read_text() == "250000\n"
    # A quick replug whose events still say online, and a limit the charger
    # driver lowers after the attach event, both end at 100 mA on a
    # configured link. Each recovers once. A later reduction stays.
    for late in (False, True):
        source = helper["UsbInput"](supplies)
        limit.write_text("500000\n")
        simulate(47, (70, False), None, was_online=False)
        clock.return_value += 60
        simulate(47, (70, False), True)
        if not late:
            limit.write_text("100000\n")
        source.cable_changed()
        simulate(47, (70, False), True)
        clock.return_value += 2
        limit.write_text("100000\n")
        simulate(47, (70, False), True)
        assert limit.read_text() == "100000\n"
        clock.return_value += 10
        simulate(47, (70, False), True)
        assert limit.read_text() == "500000\n"
        clock.return_value += 10
        simulate(47, (70, False), True)
        limit.write_text("100000\n")
        for _ in range(3):
            clock.return_value += 10
            simulate(47, (70, False), True)
        assert limit.read_text() == "100000\n"
    # Keep the charge cap and two-point dead band through a restart.
    limit.write_text("100000\n")
    source = helper["UsbInput"](supplies)
    assert simulate(71, (70, False), None, was_online=False) == (False, True)
    clock.return_value += 10
    assert simulate(70, (70, False), False) == (False, True)
    assert limit.read_text() == "100000\n"
    clock.return_value += 10
    assert simulate(69, (70, False), False) == (False, True)
    assert limit.read_text() == "500000\n" and status.read_text() == "Not charging\n"
    assert simulate(68, (70, False), False) == (True, True)
    assert status.read_text() == "Charging\n"
    # Booting with a DCP label and a 2 A PMIC limit was also observed on
    # C. Limit an enumerated link regardless of health or charger mode.
    source = helper["UsbInput"](supplies)
    limit.write_text("2000000\n")
    assert simulate(70, (70, False), None, was_online=False) == (False, True)
    assert limit.read_text() == "500000\n"
    limit.write_text("1500000\n")
    (battery / "health").write_text("Overheat\n")
    assert simulate(46, (70, False), False) == (None, True)
    assert status.read_text() == "Not charging\n" and limit.read_text() == "500000\n"
    (battery / "health").write_text("Good\n")
    assert simulate(46, (70, False), None) == (True, True)
    (udc / "state").write_text("not attached\n")
    limit.write_text("1500000\n")
    simulate(46, (70, False), True)
    assert limit.read_text() == "1500000\n"
    simulate(71, (70, False), True)
    assert limit.read_text() == "100000\n" and source.saved == 1500000
    (udc / "state").write_text("suspended\n")
    simulate(70, (70, False), False)
    assert limit.read_text() == "100000\n"
    (udc / "state").write_text("configured\n")
    simulate(70, (70, False), False)
    assert limit.read_text() == "500000\n" and source.saved is None
    limit.write_text("2000000\n")
    simulate(71, (70, False), False)
    assert source.saved == 500000 and limit.read_text() == "100000\n"
    source.restore()
    assert limit.read_text() == "500000\n"
    simulate(71, (70, False), False)
    input_power.write_text("?")
    try:
        simulate(70, (70, False), False)
    except ValueError:
        pass
    else:
        raise AssertionError("unreadable source")
    input_power.write_text("1")
    source.restore()
    assert source.saved is None and limit.read_text() == "100000\n"
    # A retained local service sees the enable bit after a kernel update.
    # Standby alone never restarts the charger. An actual lost enable
    # must recover below threshold, including after a failed control read.
    control = battery / "charge_behaviour"
    latch = battery / "charge_faults"
    latch.write_text("0\n")
    auto, paused = "[auto] inhibit-charge\n", "auto [inhibit-charge]\n"
    control.write_text(auto)
    status.write_text("Not charging\n")
    assert simulate(69, (70, False), None, was_online=False) == (True, True)
    assert control.read_text() == auto and status.read_text() == "Not charging\n"
    control.write_text("unknown\n")
    assert simulate(46, (70, False), False) == (False, True)
    assert control.read_text() == "unknown\n"
    control.write_text(paused)
    assert simulate(46, (70, False), True) == (True, True)
    assert control.read_text() == "auto\n"
    control.write_text(auto)
    assert simulate(70, (70, False), True) == (False, True)
    assert control.read_text() == "inhibit-charge\n"
    control.write_text(paused)
    assert simulate(69, (70, False), None) == (False, True)
    assert control.read_text() == paused
    latch.write_text("40\n")
    assert simulate(68, (70, False), False) == (False, True)
    assert control.read_text() == paused and latch.read_text() == "40\n"
    control.write_text(auto)
    assert simulate(68, (70, False), True) == (False, True)
    assert control.read_text() == "inhibit-charge\n"
    latch.write_text("0\n")
    control.write_text(paused)
    import errno
    from unittest.mock import patch
    write = Path.write_text
    def racing_fault(path, data, *args, **kwargs):
        if path == control and data == "auto\n":
            raise OSError(errno.EBUSY, "simulated latch")
        return write(path, data, *args, **kwargs)
    with patch.object(Path, "write_text", racing_fault):
        assert simulate(68, (70, False), False) == (False, True)
        assert control.read_text() == paused
    assert simulate(68, (70, False), False) == (True, True)
    assert control.read_text() == "auto\n"
    latch.unlink()
    control.write_text(paused)
    assert simulate(68, (70, False), False) == (False, True)
    assert control.read_text() == paused
    control.write_text("unknown\n")
    assert simulate(70, (70, False), None) == (False, True)
    assert control.read_text() == "inhibit-charge\n"
    control.unlink()
limit.unlink()
status.write_text("Charging\n")
assert simulate(99, (70, False), True) == (False, True)
assert status.read_text() == "Not charging\n"

settings = supplies / "battery-policy"
read_policy = helper["read_policy"]
assert read_policy(settings, (70, True)) == (80, False)
settings.write_bytes(b"B1" + bytes((95, 1)))
assert read_policy(settings, (70, True)) == (95, True)
settings.write_bytes(b"B1" + bytes((95, 1)) + b"!")
assert read_policy(settings, (70, True)) == (70, True)

event = helper["INOTIFY_EVENT"]
changed = helper["settings_changed"]
assert changed(event.pack(1, 0x80, 0, 16) + b"battery-policy\0\0", b"battery-policy")
assert not changed(event.pack(1, 0x80, 0, 8) + b"other\0\0\0", b"battery-policy")
assert changed(event.pack(-1, helper["IN_Q_OVERFLOW"], 0, 0), b"battery-policy")
print("ok - battery setup, charging hysteresis, passthrough, USB reattach, and settings events")
PY

python3 - "$REPO/kernel/rocknix/usb-screen-off-charge.py" "$TMP" <<'PY'
import hashlib
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys

helper = runpy.run_path(sys.argv[1])
temp = Path(sys.argv[2])
transform = helper["transform_policy"]
unit = helper["UNIT"].splitlines()
assert b"After=input.service rocknix.target" in unit
assert b"Before=shutdown.target" in unit
assert b"Nice=19" in unit
original = b"""check_charging() {
  return 1
}
do_shutdown() {
  # Check if charger has been connected while suspended
  check_charging
  if [ "$?" = 0 ]; then return 0; fi
  # Unmute audio - otherwise wireplumber will keep it muted on next boot
  printf 'normal shutdown\n'
}
"""
modified = transform(original)
native = transform(original, native=True)
assert b"[[ -f /run/bird-powerstate/charge-ready ]]" in native
assert b"bird-charge-limit.service" not in native
assert b"bird-charge-limit.service" in modified and b"bird-powerstate" not in modified
for invalid in (original + helper["CHARGING_HEADER"],
                original.replace(helper["SHUTDOWN_CHARGING"], b"")):
    try:
        transform(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("suspend provider drift accepted")

online = temp / "charge-online"
flag = temp / "charge-delay-flag"
provider = temp / "charge-provider.sh"
policy = modified.decode().replace("/sys/class/power_supply/axp20x-usb/online",
                                  shlex.quote(str(online)))
policy = policy.replace("/usr/bin/systemctl", "systemctl")
provider.write_text("""systemctl() { [ "$LIMITER_ACTIVE" = yes ]; }
check_hdmi_connected() { return 1; }
sleep() {
    printf 'waited %s\n' "$1"
    if [ "$WAKE_DURING_WAIT" = yes ]; then
        rm "$DELAY_FLAG_FILE"
    else
        printf '0\n' >"$ONLINE_FILE"
    fi
}
""" + policy + '\nif [ "$CHECK_ONLY" = yes ]; then check_charging; else do_shutdown; fi\n')


def run(power, active="yes", wake="no", check="no"):
    online.write_text(f"{power}\n")
    flag.touch()
    return subprocess.run(
        ["/bin/bash", str(provider)],
        env={**os.environ, "ONLINE_FILE": str(online), "DELAY_FLAG_FILE": str(flag),
             "LIMITER_ACTIVE": active, "WAKE_DURING_WAIT": wake, "CHECK_ONLY": check},
        text=True, capture_output=True,
    )


assert run(1, check="yes").returncode == 0
assert run(0, check="yes").returncode == 1
assert run(1, active="no", check="yes").returncode == 1
assert run(1, active="no").stdout.splitlines() == ["normal shutdown"]
assert run(1).stdout.splitlines() == ["waited 30", "normal shutdown"]
assert run(1, wake="yes").stdout.splitlines() == ["waited 30"]
print("ok - screen-off provider guards USB charging, follows unplug, and respects wake")

published = temp / "charge-activator"
old = b"previous verified activator"
new = b"updated verified activator"
previous = hashlib.sha256(old).hexdigest()
publish = helper["publish"]
# Exercise real publication with temporary files owned by the test user.
publish.__globals__["read_owned_file"] = Path.read_bytes
publish(published, old, 0o600)
with published.open("rb") as old_reader:
    publish(published, new, 0o600, previous)
    assert old_reader.read() == old
assert published.read_bytes() == new
publish(published, new, 0o600, previous)
published.write_bytes(b"different local policy")
try:
    publish(published, new, 0o600, previous)
except ValueError:
    assert published.read_bytes() == b"different local policy"
else:
    raise AssertionError("unrecognized activator was replaced")
assert not list(temp.glob(".bird-new-*"))
print("ok - screen-off setup upgrades its known activator and preserves unknown files")
PY
