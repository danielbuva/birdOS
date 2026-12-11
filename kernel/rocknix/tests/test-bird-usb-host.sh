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
for program in ssh scp ssh-keygen diskutil mount ps; do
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
[ "$(stat -f '%Lp' "$BIRD_USB_HOME")" = 700 ] || fail 'wrong state directory mode'
cmp -s "$AUTH" "$BIRD_USB_HOME/usb_ed25519.pub" || fail 'wrong authorized key'
inode=$(stat -f '%i' "$AUTH")
"$TOOL" setup >"$OUT"
[ "$(stat -f '%i' "$AUTH")" = "$inode" ] || fail 'setup rewrote the unchanged key'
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
for option in '<-F>' '</dev/null>' '<-i>' "<$BIRD_USB_HOME/usb_ed25519>" \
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
contains "$OUT" '/sbin/mount_msdos'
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
contains "$TRACE" '<systemctl --no-block reboot>'
expect_failure 1 env SSH_RESULT=1 "$TOOL" reboot
printf '%s\n' 'ok - card reboots, verifies mounts, reports FSKit, and times out'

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

: >"$TRACE"
"$TOOL" --help >"$OUT"
contains "$OUT" 'Usage: ./bird-usb.sh'
contains "$OUT" 'try --undo'
[ ! -s "$TRACE" ] || fail 'help invoked an external device tool'
printf '%s\n' 'ok - locked eject, successful eject, and help'
