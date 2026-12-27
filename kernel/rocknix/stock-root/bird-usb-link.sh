#!/bin/bash
# Developer link: key-only SSH over USB networking. It exists only while the
# owner's public key is on the card, so an ordinary card starts nothing.

set -u

KEYS=${BIRD_USB_KEYS:-/storage/bird-data/Bird/dev/authorized_keys}
STATE=${BIRD_USB_STATE:-/storage/.cache/bird-usb}
RUN=${BIRD_USB_RUN:-/run/bird/usb}
LOG=${BIRD_USB_LOG:-/storage/bird-data/Bird/log/usb-link-latest.log}
CONFIGFS=${BIRD_USB_CONFIGFS:-/sys/kernel/config}
UDC_ROOT=${BIRD_USB_UDC_ROOT:-/sys/class/udc}
NET_ROOT=${BIRD_USB_NET_ROOT:-/sys/class/net}
NM_POLICY_DIR=${BIRD_NM_POLICY_DIR:-/run/NetworkManager/conf.d}
FLASH=${BIRD_USB_FLASH:-/flash}
SYSTEMD_RUN=${BIRD_SYSTEMD_RUN_PROGRAM:-/usr/bin/systemd-run}
SYSTEMCTL=${BIRD_SYSTEMCTL_PROGRAM:-/usr/bin/systemctl}
IP_PROGRAM=${BIRD_IP_PROGRAM:-/usr/sbin/ip}
PYTHON=${BIRD_PYTHON_PROGRAM:-/usr/bin/python3}
KEYGEN=${BIRD_SSH_KEYGEN_PROGRAM:-/usr/bin/ssh-keygen}
SELF=/flash/bird/bird-usb-link.sh
GADGET=$CONFIGFS/usb_gadget/birdlink
# Each lab card keeps its USB slot beside its key, so every unit runs the
# same boot files. Slot 0 when absent; anything but one digit is refused.
SLOT=$(cat "${KEYS%/*}/usb-slot" 2>/dev/null || echo 0)
case $SLOT in [0-9]) ;; *) SLOT=0 ;; esac
DEVICE_IP=10.55.$SLOT.1
HOST_IP=10.55.$SLOT.2
MAC=82:ba:1c:92:$(printf %02x $((0x78 + SLOT)))

step_fail() {
	printf 'Bird USB link failed step=%s\n' "$1"
	exit 1
}

find_interface() {
	# ROCKNIX's udev rule renames the interface to "gadget". Use no other
	# name, because a rename under a half-finished setup would break it.
	INTERFACE=gadget
	for _ in $(seq 1 100); do
		[ ! -d "$NET_ROOT/$INTERFACE" ] || return 0
		sleep 0.1
	done
	return 1
}

# The link is the only way in without a person, so a USB controller that is
# late or still busy costs a wait, never the link.
find_controller() {
	for _ in $(seq 1 100); do
		for UDC in "$UDC_ROOT"/*; do
			[ ! -e "$UDC" ] || { UDC=${UDC##*/}; return 0; }
		done
		sleep 0.1
	done
	return 1
}

bind_gadget() {
	for _ in $(seq 1 100); do
		{ printf '%s\n' "$UDC" >"$GADGET/UDC"; } 2>/dev/null && return 0
		sleep 0.1
	done
	return 1
}

link_up() {
	umask 077
	mkdir -p "$STATE" "$RUN" "$NM_POLICY_DIR" || step_fail state
	# NetworkManager starts later for PortMaster and must leave this alone.
	printf '%s\n' '[device-bird-usb]' 'match-device=interface-name:gadget;interface-name:usb*' \
		'managed=0' >"$NM_POLICY_DIR/91-bird-usb.conf" || step_fail policy
	chmod 0644 "$NM_POLICY_DIR/91-bird-usb.conf"
	[ -s "$STATE/ssh_host_ed25519_key" ] || \
		"$KEYGEN" -q -t ed25519 -N '' -f "$STATE/ssh_host_ed25519_key" || \
		step_fail host-key

	[ -d "$CONFIGFS/usb_gadget" ] || \
		mount -t configfs configfs "$CONFIGFS" || step_fail configfs
	find_controller || step_fail no-usb-controller
	[ ! -d "$GADGET" ] || step_fail already-configured
	mkdir -p "$GADGET/strings/0x409" "$GADGET/configs/c.1/strings/0x409" \
		"$GADGET/functions/ncm.usb0" || step_fail gadget
	# configfs inherits a 2 mA default. Declare the USB 2.0 development
	# budget before enumeration. The limiter checks for host configuration
	# separately before recovering a stranded minimum on the AXP717.
	{
		printf '%s\n' 0x1d6b >"$GADGET/idVendor" &&
		printf '%s\n' 0x0103 >"$GADGET/idProduct" &&
		printf '%s\n' 0x0200 >"$GADGET/bcdUSB" &&
		printf '%s\n' birdOS >"$GADGET/strings/0x409/manufacturer" &&
		printf '%s\n' 'birdOS link' >"$GADGET/strings/0x409/product" &&
		printf 'birdos-link-%04d\n' $((SLOT + 1)) >"$GADGET/strings/0x409/serialnumber" &&
		printf '%s\n' link >"$GADGET/configs/c.1/strings/0x409/configuration" &&
		printf '%s\n' 500 >"$GADGET/configs/c.1/MaxPower" &&
		printf '%s\n' "$MAC:b1" >"$GADGET/functions/ncm.usb0/dev_addr" &&
		printf '%s\n' "$MAC:b2" >"$GADGET/functions/ncm.usb0/host_addr" &&
		ln -s "$GADGET/functions/ncm.usb0" "$GADGET/configs/c.1/ncm.usb0"
	} || step_fail gadget-attributes
	bind_gadget || step_fail gadget-bind

	find_interface || step_fail interface
	"$IP_PROGRAM" address replace "$DEVICE_IP/30" dev "$INTERFACE" || step_fail address
	"$IP_PROGRAM" link set "$INTERFACE" up || step_fail link

	: >"$RUN/udhcpd.leases"
	# No router or DNS option: the computer keeps its own internet route.
	printf '%s\n' "interface $INTERFACE" "start $HOST_IP" "end $HOST_IP" \
		'option subnet 255.255.255.252' 'option lease 3600' 'max_leases 1' \
		"lease_file $RUN/udhcpd.leases" "pidfile $RUN/udhcpd.pid" \
		>"$RUN/udhcpd.conf" || step_fail dhcp-config
	"$SYSTEMD_RUN" --quiet --collect --unit=bird-usb-dhcp \
		-- /usr/sbin/udhcpd -f "$RUN/udhcpd.conf" || step_fail dhcp
	"$SYSTEMD_RUN" --quiet --collect --unit=bird-usb-sshd \
		--property=Restart=on-failure --property=RestartSec=2 \
		-- /usr/sbin/sshd -D -e -f /dev/null \
		-o "ListenAddress=$DEVICE_IP" \
		-o "HostKey=$STATE/ssh_host_ed25519_key" \
		-o "AuthorizedKeysFile=$KEYS" \
		-o "AllowUsers=root@$HOST_IP" \
		-o PermitRootLogin=prohibit-password \
		-o PubkeyAuthentication=yes \
		-o PasswordAuthentication=no \
		-o KbdInteractiveAuthentication=no \
		-o StrictModes=no \
		-o "PidFile=$RUN/sshd.pid" \
		-o 'Subsystem=sftp /usr/lib/openssh/sftp-server' || step_fail sshd
	printf 'Bird USB link ready interface=%s udc=%s\n' "$INTERFACE" "$UDC"
}

# BusyBox mount on the final root changes only the mount flags and leaves the
# FAT superblock read-only while reporting success, so call mount(2) directly.
remount_flash() {
	"$PYTHON" -c '
import ctypes, sys
flags = 32 | 1024 | (sys.argv[1] == "ro")  # MS_REMOUNT | MS_NOATIME | MS_RDONLY
sys.exit(ctypes.CDLL(None).mount(None, sys.argv[2].encode(), None, flags, None) != 0)
' "$1" "$FLASH"
}

request_card_mode() {
	remount_flash rw || step_fail remount
	if ! : >"$FLASH/bird-card-mode"; then
		remount_flash ro
		step_fail request
	fi
	sync
	remount_flash ro || :
	"$SYSTEMCTL" --no-block start reboot.target || step_fail reboot
}

case "${1:-}" in
	start)
		[ -s "$KEYS" ] || exit 0
		exec "$SYSTEMD_RUN" --quiet --collect --no-block \
			--unit=bird-usb-link -- "$SELF" up
		;;
	up)
		[ -s "$KEYS" ] || exit 0
		# The SSH server, ip and the interface's udevd read about 3.5 MB from
		# the card. A first game opens 0.1 s later beside them, which no
		# owner's card has. Whatever becomes of the read, the link comes.
		/usr/bin/busybox timeout 5 "$SYSTEMCTL" start bird-readahead || :
		mkdir -p "${LOG%/*}" "$RUN"
		exec >"$LOG" 2>&1
		link_up
		;;
	card) request_card_mode ;;
	*)
		printf 'usage: %s {start|card}\n' "$0" >&2
		exit 2
		;;
esac
