#!/bin/bash
# Host coverage for the USB developer link and USB card mode.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
CARD=$ROOT/kernel/rocknix/stock-root/bird-card-mode.sh
LINK=$ROOT/kernel/rocknix/stock-root/bird-usb-link.sh
. "$ROOT/kernel/rocknix/tests/host_wait.sh"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-usb.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

die() {
	printf 'FAIL: %s\n' "$*" >&2
	exit 1
}

expect_event() {
	grep -Fxq "$1" "$CASE/events" || {
		cat "$CASE/events" >&2
		die "$CASE_NAME: missing event: $1"
	}
}

reject_event() {
	! grep -Fq "$1" "$CASE/events" || die "$CASE_NAME: unexpected event: $1"
}

sh -n "$CARD"
bash -n "$LINK"

# --- card mode ---------------------------------------------------------------

mkdir -p "$TMP/bin"
cat >"$TMP/bin/busybox" <<'EOF'
#!/bin/bash
# Device busybox stand-in. `sleep` is the clock; on-sleep can change the world.
APPLET=$1
shift
case "$APPLET" in
	reboot|poweroff)
		printf 'end %s %s\n' "$APPLET" "$*" >>"$CASE/events"
		kill -TERM "$PPID"
		;;
	mount)
		printf 'mount %s\n' "$*" >>"$CASE/events"
		[ ! -e "$CASE/mount-fails" ] || exit 1
		if [ -e "$CASE/stuck-mount" ]; then exit 1; fi
		;;
	umount)
		printf 'umount %s\n' "$1" >>"$CASE/events"
		[ ! -e "$CASE/stuck-mount" ] || exit 1
		grep -v " $1 " "$CASE/mounts" >"$CASE/mounts.new" || :
		mv "$CASE/mounts.new" "$CASE/mounts"
		;;
	ln) printf 'publish\n' >>"$CASE/events"; command ln "$@" ;;
	kill) printf 'kill %s\n' "$*" >>"$CASE/events" ;;
	sync|usleep) ;;
	chmod) printf '%s\n' 'chmod: applet not found' >&2; exit 127 ;; # as on the device
	sleep)
		TICK=$(($(cat "$CASE/tick") + 1))
		printf '%s\n' "$TICK" >"$CASE/tick"
		[ "$TICK" -lt 400 ] || { printf 'runaway\n' >>"$CASE/events"; kill -TERM "$PPID"; }
		[ ! -x "$CASE/on-sleep" ] || "$CASE/on-sleep" "$TICK"
		;;
	rm)
		case "$*" in *bird-card-mode*) [ ! -e "$CASE/stuck-flag" ] || exit 1 ;; esac
		command rm "$@"
		;;
	mkdir)
		command mkdir "$@"
		command mkdir -p "$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0"
		;;
	*) command "$APPLET" "$@" ;;
esac
EOF
chmod 0755 "$TMP/bin/busybox"

new_case() {
	CASE_NAME=$1
	CASE=$TMP/$1
	export CASE
	mkdir -p "$CASE/flash" "$CASE/run" "$CASE/configfs/usb_gadget" "$CASE/udc/musb" "$CASE/block"
	: >"$CASE/events"
	: >"$CASE/kmsg"
	: >"$CASE/fb"
	printf '0\n' >"$CASE/tick"
	printf 'not attached\n' >"$CASE/udc/musb/state"
	printf '%s\n' '101' >"$CASE/run/initramfs-launcher.pid"
	printf '%s\n' '102' >"$CASE/run/boot-watchdog.pid"
	printf '%s\n' 'proc /proc proc rw 0 0' \
		"/dev/mmcblk0p1 /flash vfat ro,noatime 0 0" >"$CASE/mounts"
	printf '#!/bin/sh\nexit 1\n' >"$CASE/keys"
	printf '#!/bin/sh\nexit 0\n' >"$CASE/fatcheck"
	printf '#!/bin/sh\nexit 0\n' >"$CASE/update"
	chmod 0755 "$CASE/keys" "$CASE/fatcheck" "$CASE/update"
}

hold_keys() {
	printf '#!/bin/sh\nexit 0\n' >"$CASE/keys"
}

run_card() {
	set +e
	BIRD_CARD_BUSYBOX=$TMP/bin/busybox BIRD_CARD_FLASH=$CASE/flash \
	BIRD_CARD_RUN=$CASE/run BIRD_CARD_MOUNTS=$CASE/mounts \
	BIRD_CARD_CONFIGFS=$CASE/configfs BIRD_CARD_UDC_ROOT=$CASE/udc \
	BIRD_CARD_FATCHECK=$CASE/fatcheck BIRD_CARD_UPDATE=$CASE/update \
	BIRD_CARD_FRAMEBUFFER=$CASE/fb BIRD_CARD_KEYS=$CASE/keys \
	BIRD_CARD_KMSG=$CASE/kmsg BIRD_CARD_BLOCK_ROOT=$CASE/block \
		sh "$CARD" "$@" >/dev/null 2>"$CASE/stderr"
	CARD_STATUS=$?
	set -e
	reject_event runaway
}

on_sleep() {
	{ printf '#!/bin/sh\n'; cat; } >"$CASE/on-sleep"
	chmod 0755 "$CASE/on-sleep"
}

# Ordinary boot: nothing happens at all.
new_case ordinary
run_card check
[ "$CARD_STATUS" -eq 0 ] || die 'ordinary boot check failed'
[ ! -s "$CASE/events" ] || die 'ordinary boot touched the card'

# A fresh image grows BIRD-DATA once. A failure keeps the tool for the next start.
for GROW_RESULT in 0 1; do
	new_case "grow-$GROW_RESULT"
	printf '#!/bin/sh\nprintf "grow %%s\\n" "$*" >>"$CASE/events"\nexit %s\n' "$GROW_RESULT" >"$CASE/flash/bird-grow"
	chmod 0755 "$CASE/flash/bird-grow" # FAT marks every file executable
	run_card grow
	[ "$CARD_STATUS" -eq 0 ] || die 'growing the card stopped the boot'
	expect_event 'grow /dev/mmcblk0 /dev/mmcblk0p2'
	[ ! -e "$CASE/run/bird-grow" ] || die 'the running copy of bird-grow stayed'
	reject_event end
	if [ "$GROW_RESULT" = 0 ]; then
		[ ! -e "$CASE/flash/bird-grow" ] || die 'bird-grow survived its success'
		expect_event "mount -o remount,ro $CASE/flash"
	else
		[ -e "$CASE/flash/bird-grow" ] || die 'a failed grow cannot be tried again'
		reject_event "mount -o remount,rw $CASE/flash"
	fi
done

# A request is consumed first, then an eject on the computer restarts.
new_case request-ejected
: >"$CASE/flash/bird-card-mode"
on_sleep <<'EOF'
case "$1" in
	3) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	20) : >"$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file" ;;
esac
EOF
run_card check
[ ! -e "$CASE/flash/bird-card-mode" ] || die 'request survived'
expect_event "mount -o remount,rw $CASE/flash"
expect_event "mount -o remount,ro $CASE/flash"
expect_event 'kill -KILL 101'
expect_event 'kill -KILL 102'
expect_event 'umount /flash'
expect_event 'end reboot -f'
[ "$(cat "$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/removable")" = 1 ]
[ "$(wc -c <"$CASE/fb" | tr -d ' ')" = 4194304 ] || die 'card-mode frame changed'
[ "$(head -c 4 "$CASE/fb" | od -An -tx1 | tr -d ' \n')" = a0400000 ]
# The disk is published only after the request is gone and the card is released.
[ "$(cut -d' ' -f1 "$CASE/events" | tr '\n' ' ')" = \
	'mount mount kill kill umount publish end ' ] || die 'card handoff order changed'

# Duplicate names send the card back to the computer; the repaired card boots.
new_case duplicate-names
: >"$CASE/flash/bird-card-mode"
cat >"$CASE/fatcheck" <<'EOF'
#!/bin/sh
printf 'fatcheck %s\n' "$1" >>"$CASE/events"
[ -e "$CASE/repaired" ]
EOF
on_sleep <<'EOF'
LUN=$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file
case "$1" in
	3) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	20) : >"$LUN" ;;
	21) cp "$LUN" "$CASE/returned" ;;
	40) : >"$CASE/repaired"; : >"$LUN" ;;
esac
EOF
run_card check
expect_event 'fatcheck /dev/mmcblk0'
expect_event 'end reboot -f'
[ "$(cat "$CASE/returned")" = /dev/mmcblk0 ] || die 'duplicate names were booted'
[ "$(cat "$CASE/tick")" -ge 40 ] || die 'duplicate names were booted'
[ "$(head -c 4 "$CASE/fb" | od -An -tx1 | tr -d ' \n')" = 0000c000 ]

# The device writes the computer's pending BIRD update before the name check.
# A refused update hands the card back instead of booting; a retry boots.
new_case card-update
: >"$CASE/flash/bird-card-mode"
cat >"$CASE/update" <<'EOF'
#!/bin/sh
printf 'update\n' >>"$CASE/events"
[ -e "$CASE/fixed" ]
EOF
chmod 0755 "$CASE/update"
cat >"$CASE/fatcheck" <<'EOF'
#!/bin/sh
printf 'fatcheck %s\n' "$1" >>"$CASE/events"
EOF
on_sleep <<'EOF'
LUN=$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file
case "$1" in
	3) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	20) : >"$LUN" ;;
	21) cp "$LUN" "$CASE/returned" ;;
	40) : >"$CASE/fixed"; : >"$LUN" ;;
esac
EOF
run_card check
[ "$(cat "$CASE/returned")" = /dev/mmcblk0 ] || die 'refused card update was booted'
[ "$(cat "$CASE/tick")" -ge 40 ] || die 'refused card update was booted'
[ "$(grep -c '^update$' "$CASE/events")" = 2 ] || die 'card update was not retried'
[ "$(grep -c '^fatcheck' "$CASE/events")" = 1 ] || die 'name check ran before the update'
[ "$(grep -E '^(update|fatcheck)' "$CASE/events" | tail -n 2 | tr '\n' ' ')" = \
	'update fatcheck /dev/mmcblk0 ' ] || die 'update and name check order changed'
[ "$(head -c 4 "$CASE/fb" | od -An -tx1 | tr -d ' \n')" = 0000c000 ]
expect_event 'end reboot -f'

# A check that cannot run never traps the device in card mode.
new_case broken-check
: >"$CASE/flash/bird-card-mode"
printf '#!/bin/sh\nexit 2\n' >"$CASE/fatcheck"
on_sleep <<'EOF'
case "$1" in
	3) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	20) : >"$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file" ;;
esac
EOF
run_card check
expect_event 'end reboot -f'

# The check itself, against synthetic cards.
"${CC:-clang}" -DBIRD_FAT_CHECK_HOST -Wall -Wextra -Werror -O1 -o "$TMP/fat-check" \
	"$ROOT/launcher/bird-fat-check.c"
python3 - "$TMP" <<'PY'
import struct
import subprocess
import sys

TMP = sys.argv[1]
PART = 2048 * 512


def card(dup=False, sub=False, loop=False):
    reserved, fat_sectors = 32, 600
    data = PART + (reserved + 2 * fat_sectors) * 512
    disk = bytearray(data + 400 * 512)
    disk[450] = 0x0C
    struct.pack_into("<I", disk, 454, 2048)
    struct.pack_into("<HBHB", disk, PART + 11, 512, 1, reserved, 2)
    struct.pack_into("<I", disk, PART + 36, fat_sectors)
    struct.pack_into("<I", disk, PART + 44, 2)
    disk[510:512] = disk[PART + 510:PART + 512] = b"\x55\xaa"

    def link(cluster, value):
        struct.pack_into("<I", disk, PART + reserved * 512 + 4 * cluster, value)

    def entry(cluster, index, name, attributes=0x20, first=0):
        at = data + (cluster - 2) * 512 + 32 * index
        disk[at:at + 11] = name
        disk[at + 11] = attributes
        struct.pack_into("<H", disk, at + 26, first)

    # The root fills cluster 2 and continues in 3, so duplicates cross clusters.
    link(2, 3)
    link(3, 2 if loop else 0x0FFFFFFF)
    for index in range(16):
        entry(2, index, b"FILE%03d    " % index)
    entry(3, 0, b"SUBDIR     ", 0x10, 4)
    entry(3, 1, b"FILE000    " if dup else b"OTHER      ")
    for index in range(2, 16):
        entry(3, index, b"\xe5ILE000    " if not loop else b"L%010d" % index)
    link(4, 0x0FFFFFFF)
    entry(4, 0, b".          ", 0x10, 4)
    entry(4, 1, b"A       TXT")
    entry(4, 2, b"A       TXT" if sub else b"FILE000    ")
    return disk


def check(image):
    with open(TMP + "/card.img", "wb") as out:
        out.write(image)
    return subprocess.run([TMP + "/fat-check", TMP + "/card.img"]).returncode


assert check(card()) == 0
assert check(card(dup=True)) == 1
assert check(card(sub=True)) == 1
assert check(card(loop=True)) == 2
assert check(bytes(9999)) == 2
PY

# Pulling the cable powers off; a dropout, bus reset or host sleep does not.
new_case request-unplugged
: >"$CASE/flash/bird-card-mode"
on_sleep <<'EOF'
case "$1" in
	2) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	10) printf 'not attached\n' >"$CASE/udc/musb/state" ;;
	13) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	20) printf 'default\n' >"$CASE/udc/musb/state" ;;
	80) printf 'suspended\n' >"$CASE/udc/musb/state" ;;
	200) printf 'not attached\n' >"$CASE/udc/musb/state" ;;
esac
EOF
run_card check
expect_event 'end poweroff -f'
[ "$(cat "$CASE/tick")" -ge 214 ] || die 'left before the cable was pulled'

# With no computer a request resumes boot; a rescue or failure powers off.
new_case request-no-computer
: >"$CASE/flash/bird-card-mode"
run_card check
expect_event 'end reboot -f'
[ "$(cat "$CASE/tick")" -ge 120 ]

new_case rescue-no-computer
hold_keys
run_card check
expect_event 'end poweroff -f'
reject_event 'remount,rw'

# An unremovable request cannot trap later boots.
new_case stuck-request
: >"$CASE/flash/bird-card-mode"
: >"$CASE/stuck-flag"
run_card check
[ "$CARD_STATUS" -eq 0 ] || die 'stuck request blocked boot'
reject_event kill
reject_event end
grep -q 'booting normally' "$CASE/kmsg"
[ ! -e "$CASE/configfs/usb_gadget/birdcard" ]

new_case unwritable-flash
: >"$CASE/flash/bird-card-mode"
: >"$CASE/mount-fails"
run_card check
[ "$CARD_STATUS" -eq 0 ] || die 'unwritable flash blocked boot'
reject_event end

# Never expose a card that is still mounted writable here.
for WRITABLE in /dev/mmcblk0p6 /dev/loop0; do
	new_case "writable-${WRITABLE##*/}"
	printf '%s /storage ext4 rw,noatime 0 0\n' "$WRITABLE" >>"$CASE/mounts"
	: >"$CASE/stuck-mount"
	hold_keys
	run_card check
	expect_event 'end poweroff -f'
	[ ! -e "$CASE/configfs/usb_gadget/birdcard" ] || \
		die "exposed a writable $WRITABLE"
done

# The same holds for a loop without a mount, and an unreadable mount table.
new_case attached-loop
mkdir -p "$CASE/block/loop3/loop"
printf '/x\n' >"$CASE/block/loop3/loop/backing_file"
printf '0\n' >"$CASE/block/loop3/ro"
hold_keys
run_card check
expect_event 'end poweroff -f'
reject_event publish

new_case unknown-mounts
rm "$CASE/mounts"
hold_keys
run_card check
expect_event 'end poweroff -f'
reject_event publish

new_case empty-mounts
: >"$CASE/mounts"
hold_keys
run_card check
expect_event 'end poweroff -f'
reject_event publish
# The real table is procfs, which reports size 0; host fixtures cannot.
! grep -q -- '-s "$MOUNTS"' "$CARD" || die 'mount table is tested by size'

# An unreadable backing attribute is not an eject.
new_case unreadable-backing
hold_keys
on_sleep <<'EOF'
case "$1" in
	1) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	5) rm "$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file" ;;
	60) printf 'not attached\n' >"$CASE/udc/musb/state" ;;
esac
EOF
run_card check
expect_event 'end poweroff -f'
reject_event 'end reboot'

# No USB controller is an abnormal ending, not a hang.
new_case no-controller
rmdir "$CASE/udc/musb" 2>/dev/null || rm -rf "$CASE/udc/musb"
hold_keys
run_card check
expect_event 'end poweroff -f'

# --- rescue tool ---
# A build that carries bird-rescue pins its digest here. The tool is copied off
# the card before the card is released, asked once, and run after an eject.
rescue_case() {
	new_case "$1"
	rm "$CASE/update"
	mkdir -p "$CASE/flash/bird-releases/v1"
	cat >"$CASE/flash/bird-releases/v1/bird-rescue" <<'EOF'
#!/bin/sh
printf 'rescue %s\n' "${*:-repair}" >>"$CASE/events"
if [ "${1:-}" = screen ]; then read -r ANSWER <"$CASE/screen"; exit "$ANSWER"; fi
[ "${1:-}" = offer ] || exit 0
[ -e "$CASE/go-back" ]
EOF
	echo 1 >"$CASE/screen" # the right one already
	printf 'quiet bird_release=v1 rw\n' >"$CASE/cmdline"
	chmod 0755 "$CASE/flash/bird-releases/v1/bird-rescue"
	RESCUE_SHA=$(python3 -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$CASE/flash/bird-releases/v1/bird-rescue")
	sed "s/^RESCUE_SHA=\$/RESCUE_SHA=$RESCUE_SHA/" "$ROOT/kernel/rocknix/stock-root/bird-card-mode.sh" >"$CASE/card-mode"
	CARD=$CASE/card-mode
	export BIRD_CARD_CMDLINE=$CASE/cmdline
	on_sleep <<'EOF'
case "$1" in
	3) printf 'configured\n' >"$CASE/udc/musb/state" ;;
	20) : >"$CASE/configfs/usb_gadget/birdcard/functions/mass_storage.0/lun.0/file" ;;
esac
EOF
}
cat >"$TMP/bin/sha256sum" <<'EOF'
#!/bin/sh
python3 -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest(), sys.argv[1])' "$1"
EOF
chmod 0755 "$TMP/bin/sha256sum"
ORDINARY_PATH=$PATH
PATH=$TMP/bin:$PATH

rescue_case rescue-ordinary
run_card check
[ "$CARD_STATUS" -eq 0 ] && [ ! -s "$CASE/events" ] && [ ! -e "$CASE/run/bird-rescue" ] ||
	die 'ordinary boot loaded the rescue tool'

rescue_case rescue-declined
hold_keys
run_card check
[ "$(cut -d' ' -f1,2 "$CASE/events" | grep -E '^(umount|rescue|publish|end)' | tr '\n' ' ')" = \
	'umount /flash rescue screen rescue offer publish rescue ejected end reboot ' ] || die 'rescue order changed'
[ ! -s "$CASE/fb" ] || die "the tool's words were painted over"

rescue_case rescue-went-back
hold_keys
: >"$CASE/go-back"
run_card check
expect_event 'rescue offer'
expect_event 'end reboot -f'
reject_event publish

# A card from a handheld with the other screen: nothing is asked before a picture is possible.
rescue_case rescue-other-screen
hold_keys
echo 0 >"$CASE/screen"
run_card check
expect_event 'end reboot -f'
reject_event 'rescue offer'
reject_event publish

# The first start asks once, and only when the build carries the other tree. The marker goes last.
for SCREEN in none 0 1 2; do
	rescue_case "first-screen-$SCREEN"
	printf '#!/bin/sh\n' >"$CASE/flash/bird-grow"
	chmod 0755 "$CASE/flash/bird-grow"
	if [ "$SCREEN" != none ]; then
		echo "$SCREEN" >"$CASE/screen"
		mkdir "$CASE/flash/bird-releases/v1/update"
		: >"$CASE/flash/bird-releases/v1/update/panel2.conf"
	fi
	run_card grow
	case $SCREEN in
		none) reject_event 'rescue ' ;;
		*) expect_event "rescue screen $CASE/flash" ;;
	esac
	case $SCREEN in
		none|1) [ ! -e "$CASE/flash/bird-grow" ] || die 'the first start never ends' ;;
		*) [ -e "$CASE/flash/bird-grow" ] || die 'the screen is not asked again' ;;
	esac
	if [ "$SCREEN" = 0 ]; then expect_event 'end reboot -f'; else reject_event 'end '; fi
done

# A developer's own request is for the computer, so nothing is asked.
rescue_case rescue-request
: >"$CASE/flash/bird-card-mode"
run_card check
reject_event 'rescue offer'
expect_event 'rescue repair'

# A damaged tool never runs. The bundle's copy does, under the same digest.
rescue_case rescue-damaged
hold_keys
cp "$CASE/flash/bird-releases/v1/bird-rescue" "$CASE/good"
printf 'rot\n' >>"$CASE/flash/bird-releases/v1/bird-rescue"
run_card check
reject_event 'rescue '
expect_event "mount -t exfat -o ro /dev/mmcblk0p2 $CASE/run/rescue-data"
expect_event 'end reboot -f'

rescue_case rescue-from-bundle
hold_keys
mkdir -p "$CASE/run/rescue-data/Bird/incoming/v1/boot"
mv "$CASE/flash/bird-releases/v1/bird-rescue" "$CASE/run/rescue-data/Bird/incoming/v1/boot/"
run_card check
reject_event 'rescue offer'
expect_event 'rescue repair'
expect_event 'end reboot -f'

PATH=$ORDINARY_PATH
unset BIRD_CARD_CMDLINE
CARD=$ROOT/kernel/rocknix/stock-root/bird-card-mode.sh

new_case usage
run_card bogus
[ "$CARD_STATUS" -eq 2 ] || die 'bad command accepted'

# --- developer link ------------------------------------------------------------

for PROGRAM in systemd-run systemctl ip ssh-keygen sync; do
	cat >"$TMP/bin/$PROGRAM" <<'EOF'
#!/bin/sh
printf '%s %s\n' "${0##*/}" "$*" >>"$CASE/events"
[ ! -e "$CASE/fail-${0##*/}" ]
EOF
	chmod 0755 "$TMP/bin/$PROGRAM"
done

cat >"$TMP/bin/remount" <<'EOF'
#!/bin/sh
printf 'remount %s %s\n' "$3" "$4" >>"$CASE/events"
[ ! -e "$CASE/fail-remount" ]
EOF
chmod 0755 "$TMP/bin/remount"

link_case() {
	CASE_NAME=$1
	CASE=$TMP/$1
	export CASE
	mkdir -p "$CASE/flash" "$CASE/configfs/usb_gadget" "$CASE/udc/musb" \
		"$CASE/net/gadget"
	: >"$CASE/events"
}

run_link() {
	set +e
	PATH=$TMP/bin:$PATH \
	BIRD_USB_KEYS=$CASE/keys BIRD_USB_STATE=$CASE/state BIRD_USB_RUN=$CASE/run \
	BIRD_USB_LOG=$CASE/log/link.log BIRD_USB_CONFIGFS=$CASE/configfs \
	BIRD_USB_UDC_ROOT=$CASE/udc BIRD_USB_NET_ROOT=$CASE/net \
	BIRD_NM_POLICY_DIR=$CASE/nm BIRD_USB_FLASH=$CASE/flash \
	BIRD_SYSTEMD_RUN_PROGRAM=$TMP/bin/systemd-run \
	BIRD_SYSTEMCTL_PROGRAM=$TMP/bin/systemctl BIRD_IP_PROGRAM=$TMP/bin/ip \
	BIRD_PYTHON_PROGRAM=$TMP/bin/remount \
	BIRD_SSH_KEYGEN_PROGRAM=$TMP/bin/ssh-keygen \
		bash "$LINK" "$@" >"$CASE/out" 2>&1
	LINK_STATUS=$?
	set -e
}

# No key on the card means no network, no server, nothing.
link_case link-without-key
for ACTION in start up; do
	run_link "$ACTION"
	[ "$LINK_STATUS" -eq 0 ] || die "keyless $ACTION failed"
done
: >"$CASE/keys"
run_link up
[ ! -s "$CASE/events" ] || die 'keyless link started something'
[ ! -e "$CASE/configfs/usb_gadget/birdlink" ]

link_case link-start
printf 'ssh-ed25519 AAAA test\n' >"$CASE/keys"
run_link start
expect_event 'systemd-run --quiet --collect --no-block --unit=bird-usb-link -- /flash/bird/bird-usb-link.sh up'

link_case link-up
printf 'ssh-ed25519 AAAA test\n' >"$CASE/keys"
run_link up
[ "$LINK_STATUS" -eq 0 ] || { cat "$CASE/log/link.log" >&2; die 'link failed'; }
expect_event 'ip address replace 10.55.0.1/30 dev gadget'
expect_event "systemd-run --quiet --collect --unit=bird-usb-dhcp -- /usr/sbin/udhcpd -f $CASE/run/udhcpd.conf"
SSHD=$(grep 'bird-usb-sshd' "$CASE/events")
for OPTION in '-f /dev/null' ListenAddress=10.55.0.1 PasswordAuthentication=no \
	KbdInteractiveAuthentication=no AllowUsers=root@10.55.0.2 PermitRootLogin=prohibit-password \
	"AuthorizedKeysFile=$CASE/keys"; do
	case "$SSHD" in
		*"$OPTION"*) ;;
		*) die "sshd lost $OPTION" ;;
	esac
done
grep -Fxq 'managed=0' "$CASE/nm/91-bird-usb.conf"
grep -Fxq 'end 10.55.0.2' "$CASE/run/udhcpd.conf"
! grep -Eq 'router|dns' "$CASE/run/udhcpd.conf" || die 'link claims a route'
grep -q 'ready interface=gadget udc=musb' "$CASE/log/link.log"
grep -Fxq 500 "$CASE/configfs/usb_gadget/birdlink/configs/c.1/MaxPower"

# A USB controller that appears late, or is busy at first, still gets the link.
link_case link-late
printf 'ssh-ed25519 AAAA test\n' >"$CASE/keys"
rmdir "$CASE/udc/musb"
(/bin/sleep 1; mkdir "$CASE/udc/musb") &
LATE_PID=$!
run_link up
host_wait_pid "$LATE_PID" 20 "late USB controller fixture exit"
[ "$LINK_STATUS" -eq 0 ] || { cat "$CASE/log/link.log" >&2; die 'late controller lost the link'; }
grep -q 'ready interface=gadget udc=musb' "$CASE/log/link.log"

link_case link-busy
printf 'ssh-ed25519 AAAA test\n' >"$CASE/keys"
GADGET_UDC=$CASE/configfs/usb_gadget/birdlink/UDC
(while [ ! -d "${GADGET_UDC%/*}" ]; do :; done; mkdir "$GADGET_UDC"; /bin/sleep 1; rmdir "$GADGET_UDC") &
BUSY_PID=$!
run_link up
host_wait_pid "$BUSY_PID" 20 "busy USB controller parent directory and release"
[ "$LINK_STATUS" -eq 0 ] || { cat "$CASE/log/link.log" >&2; die 'busy controller lost the link'; }
[ "$(cat "$GADGET_UDC")" = musb ] || die 'busy controller not bound'

# Nothing listens when the private address could not be set.
link_case link-no-address
printf 'ssh-ed25519 AAAA test\n' >"$CASE/keys"
: >"$CASE/fail-ip"
run_link up
[ "$LINK_STATUS" -eq 1 ] || die 'missing address accepted'
reject_event bird-usb-sshd

link_case link-card
run_link card
[ "$LINK_STATUS" -eq 0 ] || die 'card request failed'
[ -e "$CASE/flash/bird-card-mode" ] || die 'card request not recorded'
[ "$(grep remount "$CASE/events")" = "remount rw $CASE/flash
remount ro $CASE/flash" ] || die 'card request left /flash writable'
[ "$(tail -n 1 "$CASE/events")" = 'systemctl --no-block start reboot.target' ]

link_case link-card-readonly
: >"$CASE/fail-remount"
run_link card
[ "$LINK_STATUS" -eq 1 ] || die 'read-only card request accepted'
reject_event systemctl

run_link bogus
[ "$LINK_STATUS" -eq 2 ] || die 'bad link command accepted'

printf '%s\n' 'USB link and card mode tests passed'
