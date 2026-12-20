#!/bin/sh
# Mac-side development over the RG34XX-SP USB link.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd -P)
BIRD=${BIRD:-/Volumes/BIRD}
DATA=${DATA:-/Volumes/BIRD-DATA}
STATE=${BIRD_USB_HOME:-$HOME/.config/birdos}
KEY=$STATE/usb_ed25519
KNOWN_HOSTS=$STATE/known_hosts
MOUNT=${BIRD_USB_MOUNT:-/sbin/mount}
SLOT=${BIRD_USB_SLOT-0}
case "$SLOT" in
    [0-9]) ;;
    *) echo 'BIRD_USB_SLOT must be a single digit' >&2; exit 1 ;;
esac
DEVICE=root@10.55.$SLOT.1
HOST_IP=10.55.$SLOT.2
STOCK_ROOT=$ROOT/kernel/rocknix/stock-root

fail() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

usage() {
	cat <<'HELP'
Usage: ./bird-usb.sh COMMAND [ARGUMENTS]

  setup [--remove]  Install or remove the card's USB SSH authorization
  status            Check the local USB key, USB SSH, and BIRD mount
  doctor            Diagnose USB enumeration, SSH, and both card volumes
  ssh [args...]      Open a shell or run a command over USB
  run COMMAND        Run one non-interactive command over USB (stdin passes through)
  snapshot          Print current boot, readiness, and live diagnostics
  portmaster        Summarize the latest direct PortMaster launch
  rescue-save ID DEST
                    Verify a private host copy and release one shutdown hold
  logs [DEST]        Copy device logs into a new directory
  try FILE...        Bind stock-root files over the installed copies until reboot
  try --undo        Unmount the live test files
  setup-screen-off-charge
                     Install screen-off charging support for the next boot
  setup-battery-settings
                     Install or upgrade the Tools > Battery charge policy
  card              Reboot into card mode and wait for the verified volumes
  eject             Eject the verified card so the device restarts
  reboot            Reboot the device over USB
  --help            Show this help
HELP
}

. "$ROOT/firmware/mac-stock-root-card-identity.sh"

mount_line() {
	BIRD_USB_VOLUME=$1 awk '
		{ split_at = index($0, " on ") }
		split_at && index(substr($0, split_at + 4), ENVIRON["BIRD_USB_VOLUME"] " (") == 1 {
			print
			exit
		}'
}

mounted_card() {
	MOUNTS=$("$MOUNT") || fail 'could not list mounted volumes'
	BIRD_MOUNT=$(printf '%s\n' "$MOUNTS" | mount_line "$BIRD")
	DATA_MOUNT=$(printf '%s\n' "$MOUNTS" | mount_line "$DATA")
	[ -n "$BIRD_MOUNT" ] && [ -n "$DATA_MOUNT" ] || fail 'mount both BIRD and BIRD-DATA'
	validate_stock_root_card_identity
}

check_authorized_path() {
	for component in "$DATA/Bird" "$DEV"; do
		[ ! -L "$component" ] || fail "refusing symlink: $component"
		[ ! -e "$component" ] || [ -d "$component" ] || fail "not a directory: $component"
	done
	[ ! -L "$AUTHORIZED" ] || fail "refusing symlink: $AUTHORIZED"
	[ ! -e "$AUTHORIZED" ] || [ -f "$AUTHORIZED" ] || fail "not a regular file: $AUTHORIZED"
}

setup_key() (
	mounted_card
	DEV=$DATA/Bird/dev
	AUTHORIZED=$DEV/authorized_keys
	check_authorized_path
	if [ "${1:-}" = --remove ]; then
		rm -f "$AUTHORIZED"
		printf '%s\n' 'Removed USB SSH authorization. USB SSH is disabled on the next boot.'
		exit 0
	fi

	umask 077
	[ ! -L "$STATE" ] || fail "refusing symlink: $STATE"
	mkdir -p "$STATE"
	chmod 0700 "$STATE"
	[ ! -L "$KEY" ] && [ ! -L "$KEY.pub" ] || fail 'refusing symlinked USB key'
	if [ ! -e "$KEY" ]; then
		ssh-keygen -q -t ed25519 -N '' -C birdos-usb -f "$KEY" </dev/null
	fi
	[ -f "$KEY" ] || fail "not a regular file: $KEY"
	mkdir -p "$DEV"
	check_authorized_path
	TEMP_KEY=$(mktemp "$DEV/.authorized_keys.XXXXXX")
	trap 'rm -f "$TEMP_KEY"' 0
	trap 'exit 1' HUP INT TERM
	if [ -f "$KEY.pub" ]; then
		cat "$KEY.pub" >"$TEMP_KEY"
	else
		ssh-keygen -y -f "$KEY" >"$TEMP_KEY"
	fi
	[ -s "$TEMP_KEY" ] || fail 'USB public key is empty'
	check_authorized_path
	if [ ! -f "$AUTHORIZED" ] || ! cmp -s "$TEMP_KEY" "$AUTHORIZED"; then
		mv -f "$TEMP_KEY" "$AUTHORIZED"
	fi
	printf '%s\n' 'Bird/dev/authorized_keys enables USB SSH on the device.' \
		'Run ./bird-usb.sh setup --remove with the card mounted to disable it.'
)

run_client() {
	client=$1
	shift
	exec "$client" -F /dev/null -i "$KEY" \
		-o "BindAddress=$HOST_IP" \
		-o IdentitiesOnly=yes -o PasswordAuthentication=no \
		-o "UserKnownHostsFile=\"$KNOWN_HOSTS\"" -o GlobalKnownHostsFile=/dev/null \
		-o StrictHostKeyChecking=accept-new -o ConnectTimeout=5 \
		-o ServerAliveInterval=5 -o ServerAliveCountMax=3 "$@"
}

ssh_batch() (
	run_client ssh -o BatchMode=yes "$DEVICE" "$@"
)

probe_ssh() (
	# accept-new can enroll a host during a probe. Keep those writes temporary.
	umask 077
	SNAPSHOT=$(mktemp -d "${TMPDIR:-/tmp}/bird-usb-status.XXXXXX") || exit 1
	trap 'rm -rf "$SNAPSHOT"' 0
	trap 'exit 1' HUP INT TERM
	if [ -f "$KNOWN_HOSTS" ]; then
		cat "$KNOWN_HOSTS" >"$SNAPSHOT/known_hosts" || exit 1
	fi
	KNOWN_HOSTS=$SNAPSHOT/known_hosts
	ssh_batch true </dev/null
)

status() {
	key=no
	ssh_reachable=no
	card_mounted=no
	[ ! -f "$KEY" ] || key=yes
	if probe_ssh >/dev/null 2>&1; then
		ssh_reachable=yes
	fi
	if [ -n "$("$MOUNT" | mount_line "$BIRD")" ]; then
		card_mounted=yes
	fi
	printf 'USB key present: %s\nSSH at %s reachable: %s\nBIRD volume mounted: %s\n' \
		"$key" "${DEVICE#root@}" "$ssh_reachable" "$card_mounted"
	[ "$ssh_reachable" = yes ] || [ "$card_mounted" = yes ]
}

doctor() (
	export LC_ALL=C
	registry=$(ioreg -p IOUSB -w0) || fail 'could not inspect the Mac USB registry'
	usb=$(printf '%s\n' "$registry" | awk '
		/[[:space:]]birdOS link@/ {link = 1}
		/[[:space:]]birdOS card@/ {card = 1}
		END {
			if (link && card) print "network and card"
			else if (link) print "network"
			else if (card) print "card"
			else print "absent"
		}')
	printf 'birdOS USB gadget: %s\n' "$usb"
	mounts=$("$MOUNT") || fail 'could not list mounted volumes'
	bird_mount=$(printf '%s\n' "$mounts" | mount_line "$BIRD")
	data_mount=$(printf '%s\n' "$mounts" | mount_line "$DATA")
	printf 'BIRD: %s\nBIRD-DATA: %s\n' "${bird_mount:-not mounted}" "${data_mount:-not mounted}"
	ready=1
	if [ -n "$bird_mount" ] && [ -n "$data_mount" ]; then
		if card_check=$( (validate_stock_root_card_identity) 2>&1); then
			printf '%s\n' 'Card identity and writable mounts: verified'
			ready=0
		else
			printf 'Card check: %s\n' "$card_check"
		fi
	fi
	if [ ! -f "$KEY" ]; then
		printf '%s\n' 'USB SSH: local key missing. Run setup with the verified card mounted.'
	elif [ "$usb" = card ]; then
		printf '%s\n' 'USB SSH: unavailable in card mode'
	elif ssh_check=$(probe_ssh 2>&1); then
		printf '%s\n' 'USB SSH: reachable'
		ready=0
	else
		printf 'USB SSH: unavailable\n%s\n' "$ssh_check"
		# A sleeping handheld can stay enumerated while the Mac loses its
		# DHCP lease. Avoid suggesting a cable pull in either card mode.
		if [ "$usb" = network ] && [ -z "$bird_mount$data_mount" ]; then
			case "$ssh_check" in
				*"bind $HOST_IP: Can't assign requested address"*|*"bind $HOST_IP: Cannot assign requested address"*)
					printf 'The Mac has no birdOS USB address (%s). Wake the handheld to the menu. If already awake, reconnect USB.\n' "$HOST_IP"
					;;
				*'No route to host'*|*'Host is down'*|*'Operation timed out'*)
					printf '%s\n' 'USB is enumerated but the handheld is not responding. Check that it is awake at the menu.'
					;;
			esac
		fi
	fi
	return "$ready"
)

interactive_ssh() {
	if [ "$#" -eq 0 ]; then
		run_client ssh "$DEVICE"
	fi
	# One argument is a command line for the device's shell, as with ssh.
	[ "$#" -gt 1 ] || run_client ssh "$DEVICE" "$1"
	# OpenSSH joins command arguments with spaces before the remote shell sees
	# them. Quote each word so spaces, quotes, and shell operators survive.
	remote=
	for word do
		remote="$remote '"
		while :; do
			case "$word" in
				*"'"*)
					remote="$remote${word%%\'*}'\\''"
					word=${word#*\'}
					;;
				*) break ;;
			esac
		done
		remote="$remote$word'"
	done
	run_client ssh "$DEVICE" "${remote# }"
}

snapshot() {
	ssh_batch 'sh -s' <<'REMOTE'
set -eu
export LC_ALL=C
printf 'boot_id='
cat /proc/sys/kernel/random/boot_id
printf 'kernel='
uname -r
printf 'uptime_seconds='
awk '{print $1}' /proc/uptime
printf 'release='
awk '{for (i = 1; i <= NF; i++) if ($i ~ /^bird_release=/) {sub(/^bird_release=/, "", $i); print $i; found=1; break}}
     END {if (!found) print "unknown"}' /proc/cmdline
for name in bird-first-frame-ready bird-storage-anchor-ready application-contract-ready; do
	if [ -f "/run/bird/$name" ]; then
		printf '%s=present\n' "$name"
	else
		printf '%s=absent\n' "$name"
	fi
done
for p in /run/bird/unsaved-*; do
	[ ! -d "$p" ] || printf 'save_pending_or_unresolved=%s\n' "${p##*unsaved-}"
done
printf '\nLive battery\n'
for field in axp20x-usb/online axp20x-usb/present axp20x-usb/health \
		axp20x-usb/voltage_now axp20x-usb/input_current_limit axp20x-usb/usb_type \
		battery/present battery/health battery/capacity battery/status battery/charge_behaviour \
		battery/voltage_now battery/current_now battery/constant_charge_current_max; do
	value=$(cat "/sys/class/power_supply/$field" 2>/dev/null) || value=unavailable
	printf '%s=%s\n' "$field" "$value"
done
printf 'battery/current_now_calibration=unknown\n'
unit=bird-charge-limit.service
ready=no
if [ -f /run/bird-powerstate/charge-ready ]; then
	unit=powerstate.service
	ready=yes
elif [ -f /run/bird-battery-policy/ready ]; then
	ready=yes
fi
service=$(systemctl is-active "$unit" 2>/dev/null) || :
printf 'limiter_unit=%s\n' "$unit"
printf 'limiter=%s ready=%s\n' "${service:-unknown}" "$ready"
policy=/storage/bird-data/Bird/state/battery-policy
if [ -f "$policy" ] && [ ! -L "$policy" ]; then
	# B1, percentage, passthrough. A fifth byte means the record is invalid.
	od -An -tu1 -N5 "$policy" | awk '
		NF == 4 && $1 == 66 && $2 == 49 && $3 >= 50 && $3 <= 100 &&
		$3 % 5 == 0 && $4 <= 1 {
			printf "saved_limit=%d passthrough=%d\n", $3, $4
			valid=1
		}
		END {if (!valid) print "policy=invalid-or-unreadable"}'
else
	printf '%s\n' 'policy=no-regular-record'
fi
printf '\nFailed systemd units\n'
systemctl list-units --failed --plain --no-legend --no-pager
printf '\nFailed Bird autostart steps\n'
if [ -r /var/log/boot.log ]; then
	awk '/^Bird autostart step failed: /' /var/log/boot.log
else
	printf '%s\n' '(boot log missing)'
fi
printf '\nActive runtime file mounts\n'
awk '$5 ~ /^\/flash\/bird\/[A-Za-z0-9._-]+$/ {print $4, $5}' /proc/self/mountinfo
printf '\nEarly launcher log\n'
if [ -f /run/bird/initramfs-launcher.log ]; then
	cat /run/bird/initramfs-launcher.log
else
	printf '%s\n' '(missing)'
fi
printf '\nUSB link log\n'
log=/storage/bird-data/Bird/log/usb-link-latest.log
if [ -f "$log" ]; then
	cat "$log"
else
	printf '%s\n' '(missing)'
fi
REMOTE
}

portmaster_report() {
	ssh_batch '/usr/bin/python3 -I -B -' <<'REMOTE'
from pathlib import Path
import re

boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()[:8]
print(f"current_boot={boot}")
# Wi-Fi can correct the clock mid-session. Prefer boot-relative start ticks.
sessions = {}
for path in Path("/storage/bird-data/Bird/log").glob("stock-root-content-*-portmaster.log"):
    match = re.fullmatch(r"stock-root-content-([0-9a-f]{8})-([0-9]{1,16})-portmaster\.log", path.name)
    if match and not path.is_symlink() and path.is_file():
        prefix, tick = match.groups()
        if prefix not in sessions or int(tick) > sessions[prefix][0]:
            sessions[prefix] = (int(tick), path)
if not sessions:
    print("session=missing")
    raise SystemExit
prefix = boot if boot in sessions else max(sessions, key=lambda key: sessions[key][1].stat().st_mtime_ns)
tick, path = sessions[prefix]
print(f"session={'current' if prefix == boot else 'previous'} boot={prefix} start_cs={tick}")

# The runner captures the provider's output in the session. Standalone logs
# and the network journal span launches and can contain unrelated failures.
log = path.read_text(errors="replace")
before, started, provider = log.partition("Bird portmaster launch start\n")
provider = provider.partition("Bird managed scope return ")[0].partition("Bird portmaster launch status=")[0]

def field(pattern, text=log):
    match = re.search("^" + pattern + r"(?:\s|$)", text, re.M | re.ASCII)
    return match[1] if match else "unknown"

display = field(r"display_path=(kiosk|sway)", before)
ready = field(r"Bird content stage=(kiosk|sway)-ready", before)
prepare = field(r"Bird portmaster prepare status=(\d{1,3})", before)
network = field(r"Bird portmaster network-start status=(\d{1,3})", before)
stop = field(r"Bird portmaster network stop status=(ok|\d{1,3})", before)
launch = field(r"Bird portmaster launch status=(\d{1,3})")
result = field(r"Bird ROCKNIX session result=(\d{1,3})")
termination = field(r"Bird managed scope return status=143 class=(sigterm)")
mode = "not-observed"
if started:
    mode = "offline" if "Bird portmaster launch offline\n" in before else "online"
print(f"display={display} ready={ready} prepare={prepare} network_start={network} network_stop={stop}")
print(f"launch={mode} wrapper_status={launch} session_status={result} termination={termination}")

error = "none-observed"
for category, pattern in (
    ("timeout", "TimeoutError:"), ("dependency", "ModuleNotFoundError:|ImportError:"),
    ("filesystem", "FileNotFoundError:|PermissionError:"), ("display", "SDLError:|SDL_Error:"),
    ("signal", "Segmentation fault|Aborted .*core dumped"), ("python", r"Traceback \(most recent call last\):"),
):
    if re.search(pattern, provider):
        error = category
        break
failure = "unknown"
if "Bird content stage=guard-failed " in before:
    failure = "guard"
elif "Bird Sway start failed stage=" in before:
    failure = "compositor"
elif prepare not in ("unknown", "0"):
    failure = "prepare"
elif "Bird portmaster battery-cache unavailable" in before:
    failure = "battery-cache"
elif network == "69" and not started:
    if stop not in ("unknown", "ok") or result not in ("unknown", "0"):
        failure = "network-stop"
elif network not in ("unknown", "0") and not started:
    failure = "network-start"
elif launch not in ("unknown", "0") and not (launch == "143" and termination == "sigterm"):
    failure = "wrapper"
elif result not in ("unknown", "0") and not started:
    if "Bird content stage=services-start " in before and "Bird content stage=services-ready " not in before:
        failure = "services"
    elif "Bird content stage=guard-ready " in before and "Bird content stage=contract-ready " not in before:
        failure = "application-contract"
print(f"failure_stage={failure} provider_error={error}")
REMOTE
}

fetch_logs() (
	DEST=${1:-$ROOT/kernel/work/usb-logs/$(date -u +%Y%m%dT%H%M%SZ)}
	case "$DEST" in /*) ;; *) DEST=$PWD/$DEST ;; esac
	[ ! -e "$DEST" ] && [ ! -L "$DEST" ] || fail "destination already exists: $DEST"
	mkdir -p "$(dirname "$DEST")"
	run_client scp -o BatchMode=yes -r "$DEVICE:/storage/bird-data/Bird/log/" "$DEST"
)

setup_screen_off_charge() {
	helper=$ROOT/kernel/rocknix/usb-screen-off-charge.py
	[ -f "$helper" ] && [ ! -L "$helper" ] || fail 'screen-off charging helper is missing or unsafe'
	ssh_batch '
set -eu
umask 077
stage=$(mktemp -d /run/bird-screen-off-install.XXXXXX)
trap '\''rm -f "$stage/activate.py"; rmdir "$stage"'\'' EXIT
cat >"$stage/activate.py"
/usr/bin/python3 -I -B "$stage/activate.py" install
' <"$helper"
}

setup_battery_settings() {
	helper=$ROOT/kernel/rocknix/usb-battery-policy.py
	[ -f "$helper" ] && [ ! -L "$helper" ] || fail 'battery policy helper is missing or unsafe'
	ssh_batch '
set -eu
umask 077
stage=$(mktemp -d /run/bird-battery-install.XXXXXX)
trap '\''rm -f "$stage/policy.py"; rmdir "$stage"'\'' EXIT
cat >"$stage/policy.py"
/usr/bin/python3 -I -B "$stage/policy.py" install
' <"$helper"
}

try_files() (
	export LC_ALL=C
	for file do
		name=${file##*/}
		case "$name" in ''|*[!A-Za-z0-9._-]*) fail "invalid filename: $file" ;; esac
		case "$file" in /*) ;; *) file=$PWD/$file ;; esac
		parent=$(CDPATH= cd -- "${file%/*}" && pwd -P) || fail "invalid stock-root path: $file"
		[ "$parent" = "$STOCK_ROOT" ] && [ -f "$file" ] && [ ! -L "$file" ] || \
			fail "expected a regular file directly in $STOCK_ROOT: $file"
	done
	for file do
		name=${file##*/}
		live=/run/bird/live/$name
		target=/flash/bird/$name
		ssh_batch "
set -e
test -f '$target' && test ! -L '$target' || {
	printf '%s\\n' 'Missing regular target: $target' >&2
	exit 1
}
umask 022
mkdir -p /run/bird/live
cat > '$live.new' && chmod 0755 '$live.new' && mv -f '$live.new' '$live' || exit 1
if grep -q ' $target ' /proc/self/mountinfo; then
	umount '$target'
fi
mount --bind '$live' '$target'
" <"$file"
	done
	printf '%s\n' 'A reboot undoes the live bind mounts.'
)

undo_try() {
	ssh_batch 'sh -s' <<'REMOTE'
set -e
# mountinfo records the source path relative to its backing filesystem.
# Resolve that root first, then match only same-name, direct-child file binds.
targets=$(awk -v live=/run/bird/live '
	$5 == live || $5 == "/" || index(live, $5 "/") == 1 {
		if (length($5) >= length(base)) {
			base = $5
			root = $4
			device = $3
		}
	}
	$5 ~ /^\/flash\/bird\/[A-Za-z0-9._-]+$/ {
		ids[NR] = $1
		parents[$1] = $2
		devices[$1] = $3
		roots[$1] = $4
		targets[$1] = $5
	}
	END {
		if (base == "") exit 1
		if (base == "/") base = ""
		if (root == "/") root = ""
		prefix = root substr(live, length(base) + 1)
		for (id in targets) {
			parent = parents[id]
			if ((parent in targets) && targets[parent] == targets[id]) covered[parent] = 1
		}
		for (i = 1; i <= NR; i++) {
			if (!(i in ids) || (ids[i] in covered)) continue
			id = ids[i]
			target = targets[id]
			source = prefix "/" substr(target, length("/flash/bird/") + 1)
			# Walk the visible stack only while the top mount is ours.
			while ((id in targets) && targets[id] == target && devices[id] == device && roots[id] == source) {
				print target
				id = parents[id]
			}
		}
	}
' /proc/self/mountinfo)
for target in $targets; do
	if [ -f "$target" ] && [ ! -L "$target" ]; then
		umount "$target"
	fi
done
REMOTE
}

reboot_command() {
	# Probe and check RAM before the command that may drop SSH.
	ssh_batch 'for p in /run/bird/unsaved-*; do if [ -e "$p" ] || [ -L "$p" ]; then echo "Pending save recovery: $p" >&2; exit 74; fi; done' </dev/null ||
		fail 'the device does not answer SSH or has an unresolved save'
	result=0
	ssh_batch "$1" </dev/null || result=$?
	case "$result" in 0|255) return 0 ;; *) return "$result" ;; esac
}

enter_card_mode() {
	WAIT=${BIRD_USB_WAIT:-90}
	case "$WAIT" in *[!0-9]*) fail 'BIRD_USB_WAIT must be a number of seconds' ;; esac
	[ -z "$("$MOUNT" | mount_line "$BIRD")" ] || \
		fail 'BIRD is already mounted; eject it first'
	reboot_command '/flash/bird/bird-usb-link.sh card' || return "$?"
	started=$(date +%s)
	while :; do
		if line=$( (mounted_card; printf '%s\n' "$BIRD_MOUNT") 2>/dev/null); then
			printf '%s\n' "$line"
			return 0
		fi
		[ "$(($(date +%s) - started))" -lt "$WAIT" ] || fail 'timed out waiting for verified BIRD and BIRD-DATA mounts'
		sleep 1
	done
}

eject_card() (
	mounted_card
	. "$ROOT/firmware/mac-bird-card-lock.sh"
	trap 'bird_card_lock_release' 0
	trap 'exit 1' HUP INT TERM
	locked_whole=$WHOLE
	bird_card_lock_acquire
	mounted_card
	[ "$WHOLE" = "$locked_whole" ] || fail 'card identity changed after acquiring its lock'
	diskutil eject "/dev/$WHOLE"
	printf '%s\n' 'The device restarts by itself after eject.'
)

command=${1:-}
# A network slot cannot identify an arbitrary mounted volume on the Mac.
case "$SLOT:$command" in
    [1-9]:setup|[1-9]:eject|[1-9]:card) fail 'lab slots support network access only' ;;
esac
[ "$#" -eq 0 ] || shift
case "$command" in
	setup)
		case "$#:${1:-}" in 0:|1:--remove) setup_key "$@" ;; *) fail 'usage: setup [--remove]' ;; esac
		;;
	status|doctor|snapshot|portmaster|setup-screen-off-charge|setup-battery-settings|card|eject|reboot|--help)
		[ "$#" -eq 0 ] || fail "$command takes no arguments"
		case "$command" in
			status) status ;;
			doctor) doctor ;;
			snapshot) snapshot ;;
			portmaster) portmaster_report ;;
			setup-screen-off-charge) setup_screen_off_charge ;;
			setup-battery-settings) setup_battery_settings ;;
			card) enter_card_mode ;;
			eject) eject_card ;;
			reboot) reboot_command 'systemctl --no-block start reboot.target' ;;
			--help) usage ;;
		esac
		;;
	ssh) interactive_ssh "$@" ;;
	run)
		[ "$#" -eq 1 ] || fail 'usage: run COMMAND'
		run_client ssh -o BatchMode=yes "$DEVICE" "$1"
		;;
	rescue-save)
		[ "$#" -eq 2 ] || fail 'usage: rescue-save ID DEST'
		exec python3 -I -B "$ROOT/kernel/rocknix/usb-save-rescue.py" "$@"
		;;
	logs)
		[ "$#" -le 1 ] || fail 'usage: logs [DEST]'
		fetch_logs "$@"
		;;
	try)
		[ "$#" -gt 0 ] || fail 'usage: try FILE... or try --undo'
		if [ "$1" = --undo ]; then
			[ "$#" -eq 1 ] || fail 'usage: try --undo'
			undo_try
		else
			try_files "$@"
		fi
		;;
	'') usage; exit 1 ;;
	*) fail "unknown command: $command" ;;
esac
