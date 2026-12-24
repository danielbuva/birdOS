#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Play together (docs/NETPLAY.md): the direct Wi-Fi link between two handhelds
# and what the next game has to know about it. Installed as /usr/bin/bird-link.
# Nothing here runs until a person opens Play > Together.
#
#   bird-link host CODE          open a network of our own
#   bird-link join CODE          join the other handheld's
#   bird-link wait               until the other game is listening
#   bird-link session host|join netplay|cable ROM
#   bird-link stop               everything off again

set -u

RUN=${BIRD_NETPLAY_DIR:-/run/bird/netplay}
FLAG=${BIRD_NETWORK_FLAG:-/run/bird/network-request}
NETWORK=${BIRD_NETWORK_PROGRAM:-/flash/bird/bird-network.sh}
SYSTEMCTL=${BIRD_SYSTEMCTL_PROGRAM:-/usr/bin/systemctl}
IWCTL=${BIRD_IWCTL_PROGRAM:-/usr/bin/iwctl}
IP=${BIRD_IP_PROGRAM:-/usr/sbin/ip}
IW=${BIRD_IW_PROGRAM:-/usr/sbin/iw}
RFKILL=${BIRD_RFKILL_PROGRAM:-/usr/sbin/rfkill}
UDHCPD=${BIRD_UDHCPD_PROGRAM:-/usr/sbin/udhcpd}
SYS_NET=${BIRD_SYS_CLASS_NET:-/sys/class/net}
CORE_OPTIONS=${BIRD_GAMBATTE_OPTIONS:-/storage/.config/retroarch/config/Gambatte/Gambatte.opt}
LOG=${BIRD_LINK_LOG:-/storage/bird-data/Bird/log/link-latest.log}
# Tries of 200 ms. Tests make them few.
TRIES=${BIRD_LINK_TRIES:-150}
DEV=wlan0
HOST_ADDRESS=10.42.42.1
GUEST_ADDRESS=10.42.42.2
# The same three digits for each part, as Gambatte's twelve options want them.
HOST_DIGITS=010042042001
PORT=55435
# The name says nothing: the code on the host's screen is the password.
SSID=birdOS-link

say() { printf 'bird link %s\n' "$*"; }

# The radio and its daemon only: no NetworkManager, resolver or clock service.
radio_up() {
	mkdir -p "$RUN" "${FLAG%/*}" && touch "$FLAG" || return 1
	"$SYSTEMCTL" start dbus.service iwd.service || return 1
	"$RFKILL" unblock wifi || return 1
	for ((i = 0; i < TRIES; i++)); do
		# iwd removes the kernel's wlan0 as it starts and makes it again.
		[[ -d $SYS_NET/$DEV && $("$IWCTL" device list 2>/dev/null) == *$DEV* ]] && return 0
		sleep 0.2
	done
	say radio=missing
	return 69
}

# Sleeping between beacons costs tens of milliseconds a packet.
awake() { "$IW" dev "$DEV" set power_save off || say power_save=unchanged; }

address() {
	"$IP" addr flush dev "$DEV" || :
	"$IP" addr add "$1/24" dev "$DEV" && "$IP" link set "$DEV" up
}

host() {
	radio_up || return
	"$IWCTL" device "$DEV" set-property Mode ap || return 1
	"$IWCTL" ap "$DEV" start "$SSID" "birdlink-$1" || return 1
	address "$HOST_ADDRESS" || return 1
	awake
	# For another device that is not a birdOS handheld: it gets its address.
	printf '%s\n' "start 10.42.42.10" "end 10.42.42.20" "interface $DEV" "max_leases 10" \
		"pidfile $RUN/udhcpd.pid" "lease_file $RUN/udhcpd.leases" "option subnet 255.255.255.0" >"$RUN/udhcpd.conf" || return 1
	: >"$RUN/udhcpd.leases"
	"$UDHCPD" -S "$RUN/udhcpd.conf" || say dhcp=unavailable
	say host=up
}

join() {
	radio_up || return
	"$IWCTL" device "$DEV" set-property Mode station || :
	# A password kept from an earlier session would win over this one.
	forget
	for ((i = 0; i < TRIES; i++)); do
		[ "$((i % 10))" -ne 0 ] || "$IWCTL" station "$DEV" scan >/dev/null 2>&1 || :
		if "$IWCTL" --passphrase "birdlink-$1" station "$DEV" connect "$SSID" >/dev/null 2>&1; then
			address "$GUEST_ADDRESS" || return 1
			awake
			say join=up
			return 0
		fi
		sleep 0.2
	done
	say join=not-found
	return 1
}

# RetroArch gives up when nobody listens yet, so the guest's game starts only
# once the host's does. The host drops this short connection.
wait_host() {
	for ((i = 0; i < TRIES * 4; i++)); do
		if (exec 3<>"/dev/tcp/$HOST_ADDRESS/$PORT") 2>/dev/null; then
			return 0
		fi
		sleep 0.2
	done
	say wait=timeout
	return 1
}

# What run-content.sh adds to the one game named here. Saves: docs/NETPLAY.md.
session() {
	local role=$1 kind=$2 rom=$3
	case "$role:$kind" in host:netplay|join:netplay|host:cable|join:cable) ;; *) return 2 ;; esac
	mkdir -p "$RUN" || return 1
	rm -f "$RUN/args"
	printf '%s\n' "$rom" >"$RUN/game" && printf '%s\n' "$role" >"$RUN/role" &&
		printf '%s\n' "$kind" >"$RUN/kind" || return 1
	{
		# A game that goes on from a saved moment, rewinds or runs ahead
		# would not be the game the other side has.
		printf '%s\n' 'savestate_auto_load = "false"' 'savestate_auto_save = "false"' \
			'rewind_enable = "false"' 'run_ahead_enabled = "false"' \
			'preemptive_frames_enable = "false"' 'auto_overrides_enable = "false"'
		if [ "$kind" = netplay ]; then
			# Nothing outside this link: no lobby, port forwarding or relay.
			printf '%s\n' 'netplay_public_announce = "false"' 'netplay_nat_traversal = "false"' \
				'netplay_use_mitm_server = "false"' 'netplay_max_connections = "1"' \
				'netplay_start_as_spectator = "false"' 'netplay_password = ""' \
				"netplay_ip_port = \"$PORT\""
		else
			printf '%s\n' 'global_core_options = "true"' 'game_specific_options = "false"' \
				"core_options_path = \"$RUN/core.opt\""
		fi
	} >"$RUN/append.cfg" || return 1
	if [ "$kind" = cable ]; then
		{
			if [ -f "$CORE_OPTIONS" ]; then
				grep -v '^gambatte_gb_link_' "$CORE_OPTIONS" || :
			fi
			printf '%s\n' 'gambatte_gb_link_network_port = "56400"'
			if [ "$role" = host ]; then
				printf '%s\n' 'gambatte_gb_link_mode = "Network Server"'
			else
				printf '%s\n' 'gambatte_gb_link_mode = "Network Client"'
				for ((i = 0; i < 12; i++)); do
					printf 'gambatte_gb_link_network_server_ip_%d = "%s"\n' "$((i + 1))" "${HOST_DIGITS:i:1}"
				done
			fi
		} >"$RUN/core.opt" || return 1
	fi
	# Written last: its presence is what turns the next launch of this game.
	case "$role:$kind" in
		host:netplay) printf '%s\n' --host ;;
		join:netplay) printf '%s\n' --connect "$HOST_ADDRESS" ;;
	esac >"$RUN/args"
}

forget() { "$IWCTL" known-networks "$SSID" forget >/dev/null 2>&1 || :; }

stop() {
	local pid=
	if [ -r "$RUN/udhcpd.pid" ] && read -r pid <"$RUN/udhcpd.pid"; then
		kill "$pid" 2>/dev/null || :
	fi
	if [ -e "$FLAG" ]; then
		# The guest must not rejoin this by itself later in the same start.
		forget
		"$IWCTL" device "$DEV" set-property Mode station 2>/dev/null || :
		"$IP" addr flush dev "$DEV" 2>/dev/null || :
	fi
	rm -rf "$RUN"
	"$NETWORK" stop
}

case "${1:-}" in
	host|join) [[ ${2:-} =~ ^[0-9]{4}$ ]] || exit 2 ;;
	session) [ $# -eq 4 ] || exit 2 ;;
	wait|stop) ;;
	*) exit 2 ;;
esac
mkdir -p "${LOG%/*}" 2>/dev/null || LOG=/dev/null
exec >>"$LOG" 2>&1
case "$1" in
	host) host "$2" ;;
	join) join "$2" ;;
	wait) wait_host ;;
	session) session "$2" "$3" "$4" ;;
	stop) stop ;;
esac
