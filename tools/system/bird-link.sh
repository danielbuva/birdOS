#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Play together (docs/NETPLAY.md): the direct Wi-Fi link between two handhelds
# and what the next game has to know about it. Installed as /usr/bin/bird-link.
# Nothing here runs until a person opens Play > Multiplayer.
#
#   bird-link host CODE          open a network of our own
#   bird-link join CODE          join the other handheld's
#   bird-link lan                use the Wi-Fi network this handheld has saved
#   bird-link bt-host CODE       be found over Bluetooth (bird-linkd relays)
#   bird-link bt-join CODE       find the other handheld over Bluetooth
#   bird-link bt-wait netplay|cable   until the other game is listening there
#   bird-link wait [ADDRESS]     until the other game is listening
#   bird-link session host|join netplay|cable|adhoc ROM [ADDRESS]
#   bird-link tidy               undo what a cut-off session left behind
#   bird-link stop               everything off again

set -u

RUN=${BIRD_NETPLAY_DIR:-/run/bird/netplay}
SAVES_RUN=${BIRD_SAVES_RUN:-/run/bird}
FLAG=${BIRD_NETWORK_FLAG:-/run/bird/network-request}
NETWORK=${BIRD_NETWORK_PROGRAM:-/flash/bird/bird-network.sh}
SYSTEMCTL=${BIRD_SYSTEMCTL_PROGRAM:-/usr/bin/systemctl}
IWCTL=${BIRD_IWCTL_PROGRAM:-/usr/bin/iwctl}
IP=${BIRD_IP_PROGRAM:-/usr/sbin/ip}
RFKILL=${BIRD_RFKILL_PROGRAM:-/usr/sbin/rfkill}
UDHCPD=${BIRD_UDHCPD_PROGRAM:-/usr/sbin/udhcpd}
SYS_NET=${BIRD_SYS_CLASS_NET:-/sys/class/net}
CORE_OPTIONS=${BIRD_GAMBATTE_OPTIONS:-/storage/.config/retroarch/config/Gambatte/Gambatte.opt}
LOG=${BIRD_LINK_LOG:-/storage/bird-data/Bird/log/link-latest.log}
# Tries of 200 ms. Tests make them few.
TRIES=${BIRD_LINK_TRIES:-150}
DEV=wlan0
# The radio has another number after its chip was rescued (bird-network.sh).
find_dev() {
	local path
	[[ ! -d $SYS_NET/$DEV ]] || return 0
	for path in "$SYS_NET"/wlan[0-9]*; do
		[[ ! -d $path ]] || { DEV=${path##*/}; return 0; }
	done
}
find_dev
HOST_ADDRESS=10.42.42.1
GUEST_ADDRESS=10.42.42.2
PORT=55435
LINKD=${BIRD_LINKD_PROGRAM:-/usr/bin/bird-linkd}
BLUETOOTH=${BIRD_BLUETOOTH_PROGRAM:-/usr/bin/bird-bluetooth}
SYS_BT=${BIRD_SYS_CLASS_BLUETOOTH:-/sys/class/bluetooth}
# On the card: the switch is saved, so a cut-off session must not leave it on.
BT_OFF=${BIRD_LINK_BT_MARK:-/storage/bird-data/Bird/state/link-bt-was-off}
SETTINGS=${BIRD_SETTINGS:-/storage/.config/system/configs/system.cfg}
PSP_INI=${BIRD_PSP_CONFIG:-/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini}
# Which resume point is aside (retroarch_netplay in run-content.sh), one record
# for each player. "-", and so no record: nobody's saves are in place.
CARD=${BIRD_LINK_CARD:-/storage/bird-data/Bird}
PLAYER_NOW=${BIRD_PLAYER_NOW:-/run/bird/player}
RESUME=$CARD/state/link-resume
if [ -e "$PLAYER_NOW" ]; then
	player=
	IFS= read -r player <"$PLAYER_NOW"
	RESUME=$CARD/players/$player/link-resume
fi
# Tries at the password before the link closes.
GUESSES=5
GRACE=${BIRD_LINK_GRACE:-3}
# The name says nothing: the code on the host's screen is the password.
SSID=birdOS-link
# Wi-Fi switched on (bird-network.sh): the link needs the radio to itself.
WANTED=${BIRD_WIFI_WANTED:-/storage/bird-data/Bird/state/wifi-on}

say() { printf 'bird link %s\n' "$*"; }

# The radio and its daemon only: no NetworkManager, resolver or clock service.
radio_up() {
	mkdir -p "$RUN" "${FLAG%/*}" || return 1
	# bird-network.sh's lock: a stop still running must not block the radio again.
	exec {turn}>"${FLAG%/*}/network.lock" && flock -w 10 "$turn" || say turn=busy
	# Whoever had Wi-Fi up, also a background job: NetworkManager would take
	# the radio from the link. Looked at only now, as it may have just come up.
	if "$SYSTEMCTL" is-active NetworkManager.service >/dev/null 2>&1; then
		BIRD_NETWORK_TURN=held "$NETWORK" stop force || { exec {turn}>&-; return 1; }
	fi
	local status=0
	# And its mark: a background job's "stop" leaves this radio alone.
	[ "${BIRD_NETWORK_FOR:-}" = keeper ] ||
		{ mkdir -p -m 700 "${FLAG%/*}/wifi-jobs" && : >"${FLAG%/*}/wifi-jobs/held"; }
	touch "$FLAG" && "$SYSTEMCTL" start dbus.service iwd.service &&
		"$RFKILL" unblock wifi || status=1
	exec {turn}>&-
	[ "$status" -eq 0 ] || return 1
	for ((i = 0; i < TRIES; i++)); do
		# iwd removes the kernel's wlan0 as it starts and makes it again.
		find_dev
		[[ -d $SYS_NET/$DEV && $("$IWCTL" device list 2>/dev/null) == *$DEV* ]] && return 0
		sleep 0.2
	done
	say radio=missing
	return 69
}

address() {
	"$IP" addr flush dev "$DEV" || :
	"$IP" addr add "$1/24" dev "$DEV" && "$IP" link set "$DEV" up
}

# Counts who knocks (bird-linkd guard). After a few with nobody let in, the access
# point goes down and the host's screen asks for A, which opens it again under a
# new code.
guard() {
	local child=
	trap '[[ -z $child ]] || kill "$child" 2>/dev/null; exit 0' TERM
	"$LINKD" guard "$DEV" "$RUN" &
	child=$!
	wait "$child"
	[ "$?" -ne 3 ] || { "$IWCTL" ap "$DEV" stop; say guard=closed; }
}

host() {
	radio_up || return
	"$IWCTL" device "$DEV" set-property Mode ap || return 1
	"$IWCTL" ap "$DEV" start "$SSID" "birdlink-$1" || return 1
	address "$HOST_ADDRESS" || return 1
	# For another device that is not a birdOS handheld: it gets its address.
	printf '%s\n' "start 10.42.42.10" "end 10.42.42.20" "interface $DEV" "max_leases 10" \
		"lease_file $RUN/udhcpd.leases" "option subnet 255.255.255.0" >"$RUN/udhcpd.conf" || return 1
	: >"$RUN/udhcpd.leases"
	# In the foreground of its own job, so that we know which to stop.
	"$UDHCPD" -f -S "$RUN/udhcpd.conf" </dev/null &
	printf '%s\n' "$!" >"$RUN/udhcpd.pid"
	rm -f "$RUN/locked"
	guard </dev/null &
	printf '%s\n' "$!" >"$RUN/guard.pid"
	say host=up
}

join() {
	radio_up || return
	"$IWCTL" device "$DEV" set-property Mode station || :
	# A password kept from an earlier session would win over this one.
	forget
	for ((i = 0; i < TRIES; i++)); do
		[ "$((i % 10))" -ne 0 ] || "$IWCTL" station "$DEV" scan >/dev/null 2>&1 || :
		if [[ $("$IWCTL" station "$DEV" get-networks 2>/dev/null) == *"$SSID"* ]]; then
			# Twice only: the host counts every try.
			for ((i = 0; i < 2; i++)); do
				if "$IWCTL" --passphrase "birdlink-$1" station "$DEV" connect "$SSID" >/dev/null 2>&1; then
					address "$GUEST_ADDRESS" || return 1
					say join=up
					return 0
				fi
				sleep 1
			done
			say join=refused
			return 1
		fi
		sleep 0.2
	done
	say join=not-found
	return 1
}

# The fallback where the radio cannot host: both on one network, the one saved
# under Settings > Network > Wi-Fi (a router or a phone's hotspot).
lan() {
	local here
	mkdir -p "$RUN" || return 1
	rm -f "$RUN/address"
	: >"$RUN/lan"
	"$NETWORK" start || { say lan=offline; return 69; }
	here=$("$IP" -4 -o addr show dev "$DEV")
	here=${here#* inet }
	here=${here%%/*}
	ipv4 "$here" || { say lan=no-address; return 69; }
	printf '%s\n' "$here" >"$RUN/address"
	say lan=up
}

bt_saved() { grep -qx controllers.bluetooth.enabled=1 "$SETTINGS"; } 2>/dev/null

bt_up() {
	mkdir -p "$RUN" "${BT_OFF%/*}" || return 1
	[ -x "$BLUETOOTH" ] && [ -x "$LINKD" ] || { say bluetooth=missing; return 69; }
	if [ ! -e "$SYS_BT/hci0" ]; then
		# Left on, its adapter only not there yet: it stays on afterward.
		bt_saved || { : >"$BT_OFF" && sync "$BT_OFF"; } || return 1
		"$BLUETOOTH" on || return 69
		for ((i = 0; i < TRIES; i++)); do
			[ ! -e "$SYS_BT/hci0" ] || break
			sleep 0.2
		done
	fi
	# The relay and the game meet on this handheld itself.
	"$IP" link set lo up || :
}

bt_down() {
	[ -e "$BT_OFF" ] || return 0
	"$BLUETOOTH" off
	# Also when the driver would not go: kept, the mark would later switch off
	# what a person has switched on since.
	! bt_saved && rm -f "$BT_OFF"
}

relay_lives() {
	local pid=
	read -r pid <"$RUN/btlink.pid" && kill -0 "$pid"
} 2>/dev/null

# The relay outlives this script, as long as the game. One of its files says
# how it went; which one to wait for comes as the arguments.
relay() {
	local side=$1 code=$2 name alive
	shift 2
	rm -f "$RUN/up" "$RUN/none" "$RUN/refused" "$RUN/locked" "$RUN/linked" "$RUN"/ready-*
	"$LINKD" "$side" "$code" "$RUN" </dev/null &
	printf '%s\n' "$!" >"$RUN/btlink.pid"
	for ((i = 0; i < TRIES * 4; i++)); do
		relay_lives; alive=$?
		for name; do
			[ ! -e "$RUN/$name" ] || { say "bluetooth=$name"; [ "$name" = up ]; return; }
		done
		[ "$alive" -eq 0 ] || { say bluetooth=ended; return 1; }
		sleep 0.2
	done
	say bluetooth=timeout
	return 1
}

bt_wait() {
	case "$1" in netplay|cable) ;; *) return 2 ;; esac
	for ((i = 0; i < TRIES * 4; i++)); do
		[ ! -e "$RUN/ready-$1" ] || return 0
		relay_lives || { say wait=link-lost; return 1; }
		sleep 0.2
	done
	say wait=timeout
	return 1
}

ipv4() { [[ $1 =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; }

# RetroArch gives up when nobody listens yet, so the guest's game starts only
# once the host's does. The host drops this short connection.
wait_host() {
	local other=$1
	ipv4 "$other" || return 2
	for ((i = 0; i < TRIES * 4; i++)); do
		if (exec 3<>"/dev/tcp/$other/$PORT") 2>/dev/null; then
			return 0
		fi
		sleep 0.2
	done
	say wait=timeout
	return 1
}

# PPSSPP has its own local play: two keys say who serves and where. Only those
# lines are touched, and the old ones come back after the game.
psp_keys='^(EnableWlan|EnableAdhocServer|proAdhocServer|MacAddress)[ =]'

# psp_write NEW_LINES: the settings file with those four keys replaced.
psp_write() {
	awk -v keys="$psp_keys" -v add="$1" '
		function give() { while ((getline line < add) > 0) print line; given = 1 }
		/^\[/ { inside = ($0 ~ /^\[Network\]/); print; if (inside) give(); next }
		inside && $0 ~ keys { next }
		{ print }
		END { if (!given) { print "[Network]"; give() } }
	' "$PSP_INI" >"$PSP_INI.new" && sync "$PSP_INI.new" && mv -f "$PSP_INI.new" "$PSP_INI"
}

psp_restore() {
	[ -f "$PSP_INI.bird-link" ] || return 0
	psp_write "$PSP_INI.bird-link" && rm -f "$PSP_INI.bird-link" && sync
}

psp_session() {
	local role=$1 server=$2 serve=False mac=02:62:69:72:64:02
	[ "$role" != host ] || { serve=True; mac=02:62:69:72:64:01; }
	[ -f "$PSP_INI" ] || return 1
	psp_restore || return 1
	awk -v keys="$psp_keys" '/^\[/ { inside = ($0 ~ /^\[Network\]/) } inside && $0 ~ keys' \
		"$PSP_INI" >"$PSP_INI.bird-link" && sync "$PSP_INI.bird-link" || return 1
	printf '%s\n' 'EnableWlan = True' "EnableAdhocServer = $serve" "proAdhocServer = $server" \
		"MacAddress = $mac" >"$RUN/psp.ini" && psp_write "$RUN/psp.ini"
}

# The game's last progress may still be on its way to the card (bird-save-queue.h).
# The link starts from the card's save, so it waits for the writer. What the
# card refused is refused here too: written later, it would undo what the link
# saved. Opened from Play, the game goes on from it and saves it again.
saves_written() {
	local claim path
	for ((i = 0; i < TRIES * 2; i++)); do
		compgen -G "$SAVES_RUN/unsaved-*/job" >/dev/null || break
		sleep 0.2
	done
	for claim in "$SAVES_RUN"/unsaved-*/; do
		path=
		[ ! -e "${claim}superseded" ] || continue
		{ IFS= read -r -d '' path <"${claim}0.path"; } 2>/dev/null
		[[ $path != *"/${1##*/}"* ]] || { say save=not-on-the-card; return 1; }
	done
}

# What run-content.sh adds to the one game named here. Saves: docs/NETPLAY.md.
session() {
	local role=$1 kind=$2 rom=$3 server=$4 part digits=
	case "$role:$kind" in host:netplay|join:netplay|host:cable|join:cable|host:adhoc|join:adhoc) ;; *) return 2 ;; esac
	ipv4 "$server" || return 2
	mkdir -p "$RUN" || return 1
	# Ad hoc play is all in PPSSPP's settings: the game starts as ever.
	if [ "$kind" = adhoc ]; then
		psp_session "$role" "$server"
		return
	fi
	rm -f "$RUN/args"
	# The guest of a two-player game never opens its own save.
	# Its start replaces the copies of the last link, so those go back first.
	[ "$role:$kind" = join:netplay ] || { resume_back && saves_written "$rom"; } || return 1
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
				# Three digits for each part, as the twelve options want them.
				for part in ${server//./ }; do
					printf -v part '%03d' "$((10#$part))"
					digits+=$part
				done
				for ((i = 0; i < 12; i++)); do
					printf 'gambatte_gb_link_network_server_ip_%d = "%s"\n' "$((i + 1))" "${digits:i:1}"
				done
			fi
		} >"$RUN/core.opt" || return 1
	fi
	# Written last: its presence is what turns the next launch of this game.
	case "$role:$kind" in
		host:netplay) printf '%s\n' --host ;;
		join:netplay) printf '%s\n' --connect "$server" ;;
	esac >"$RUN/args"
}

# The resume point comes back if the link left the save alone, also when the
# power went or the game was killed. One that is newer than the link stays.
resume_back() {
	[ -e "$RESUME" ] || return 0
	[ -f "$RESUME" ] && [ ! -L "$RESUME" ] || return 1
	local copy= save= state= file title own=$CARD data=${CARD%/*} part core
	if [ "$RESUME" != "$CARD/state/link-resume" ]; then
		[[ $player =~ ^[a-z0-9]+$ ]] || return 1
		own=$CARD/players/$player
	fi
	# Three paths, each with its line end. With a zero byte as the delimiter,
	# read succeeds only on damage (a zero byte or a thirteenth KiB).
	local LC_ALL=C note= lines=$'^([^\n]+)\n([^\n]+)\n([^\n]+)\n$'
	if ! IFS= read -r -n 12289 -d '' note <"$RESUME" && [[ $note =~ $lines ]]; then
		copy=${BASH_REMATCH[1]}
		save=${BASH_REMATCH[2]}
		state=${BASH_REMATCH[3]}
	fi
	# The paths to Saves and States always show the current player's files.
	# Only the backup names the player. Check the entire title, including folders.
	part=${copy#"$own/link-backup/"}
	if [[ ${part%%/*} =~ ^kept-([2-9]|[1-9][0-9])$ ]]; then part=${part#*/}; fi
	core=${part%%/*}
	title=${part#*/}
	if [[ $copy != "$own/link-backup/"* || ! $core =~ ^[a-zA-Z0-9_]+$ || $title != */* ||
		/$title/ == *//* || /$title/ == */../* || /$title/ == */./* || $title == *[[:cntrl:]]* ||
		( $save != "$data/Saves/$title" && $save != "$data/Saves/${core}_p2/$title" ) ||
		( $state != "$data/States/$core/$title" && $state != "$data/States/${core}_p2_s"[12]"/$title" ) ]]; then
		# A bad read may be temporary. Each broken record can name a
		# different position, so keep them separately.
		head -c 12289 "$RESUME" >/dev/null || return 1
		local kept=$RESUME.damaged n=1
		while [ -e "$kept" ] || [ -L "$kept" ]; do
			(( ++n <= 99 )) || return 1
			kept=$RESUME.damaged$n
		done
		mv -n "$RESUME" "$kept" && [ ! -e "$RESUME" ]
		return
	fi
	# A missing folder or an incomplete listing says nothing about a trade.
	# Check the command itself, since a glob can silently drop a file.
	local aside=$copy.resume newer= old=0 current=0
	local -a names parts=() points=()
	mapfile -d '' -t names < <(find "$state/." "$copy/." "$save/." -maxdepth 1 \
		\( -name '*.state.auto' -o -name '*.srm' \) -print0) || return 1
	wait "$!" || return 1
	for file in "${names[@]}"; do
		[ -f "$file" ] || return 1
		case $file in
			"$state/."/*.state.auto) newer=yes ;;
			"$copy/."/*.srm)
				[ -f "$save/${file##*/}" ] || return 1
				(( ++old ))
				cmp -s "$file" "$save/${file##*/}" || {
					[ "$?" = 1 ] || return 1
					newer=yes
				} ;;
			"$save/."/*.srm) (( ++current )) ;;
		esac
	done
	(( current >= old )) || return 1
	# A first save also takes the place of the old resume point.
	(( current == old )) || newer=yes
	if [ -n "$newer" ]; then
		# Losing this mark only keeps an extra copy.
		if [ -d "$aside" ] && [ ! -L "$aside" ]; then mkdir "$aside/.settled" 2>/dev/null || :; fi
		rm -f "$RESUME"
		return
	fi
	[ ! -L "$aside" ] || return 1
	mapfile -d '' -t names < <(find "$aside/." -maxdepth 1 -name '*.state.auto*' -print0) || return 1
	wait "$!" || return 1
	for file in "${names[@]}"; do
		[ -f "$file" ] || return 1
		case $file in
			*.state.auto) points+=("$file") ;;
			*) parts+=("$file") ;;
		esac
	done
	# Copies, put in place whole: a cut can lose a file that is only renamed on exFAT.
	# The state itself comes last, as a state that is there counts as newer.
	for file in "${parts[@]}" "${points[@]}"; do
		cp -p "$file" "$state/.bird-link" && sync &&
			mv -f "$state/.bird-link" "$state/${file##*/}" && sync || return 1
	done
	rm -f "$state/.bird-link"
	rm -f "$RESUME" || return 1
	if (( ${#names[@]} )); then rm -- "${names[@]}" || return 1; fi
	rmdir "$aside" 2>/dev/null || :
}

forget() { "$IWCTL" known-networks "$SSID" forget >/dev/null 2>&1 || :; }

stop() {
	local pid=
	if [ -r "$RUN/guard.pid" ] && read -r pid <"$RUN/guard.pid"; then
		kill "$pid" 2>/dev/null || :
	fi
	resume_back || say resume=not-restored
	psp_restore || say psp=not-restored
	if [ -r "$RUN/btlink.pid" ] && read -r pid <"$RUN/btlink.pid"; then
		kill "$pid" 2>/dev/null || :
	fi
	bt_down || say bluetooth=left-on
	pid=
	if [ -r "$RUN/udhcpd.pid" ] && read -r pid <"$RUN/udhcpd.pid"; then
		kill "$pid" 2>/dev/null || :
	fi
	# A shared network is NetworkManager's: its stop below is all it needs.
	if [ -e "$FLAG" ] && [ ! -e "$RUN/lan" ]; then
		# The guest must not rejoin this by itself later in the same start.
		forget
		"$IWCTL" device "$DEV" set-property Mode station 2>/dev/null || :
		"$IP" addr flush dev "$DEV" 2>/dev/null || :
	fi
	if [ -e "$RUN/lan" ] || [ ! -e "$WANTED" ]; then
		rm -rf "$RUN"
		"$NETWORK" stop
		return
	fi
	rm -rf "$RUN"
	"$NETWORK" stop force || return
	# Back to the network Wi-Fi was on, without making the menu wait.
	"$NETWORK" wifi-start kept </dev/null >/dev/null 2>&1 &
}

case "${1:-}" in
	host|join|bt-host|bt-join) [[ ${2:-} =~ ^[0-9]{4}$ ]] || exit 2 ;;
	session) [ $# -eq 4 ] || [ $# -eq 5 ] || exit 2 ;;
	lan|wait|stop|tidy) ;;
	bt-wait) [ $# -eq 2 ] || exit 2 ;;
	*) exit 2 ;;
esac
mkdir -p "${LOG%/*}" 2>/dev/null || LOG=/dev/null
exec >>"$LOG" 2>&1
case "$1" in
	host) host "$2" ;;
	join) join "$2" ;;
	lan) lan ;;
	bt-host) bt_up && relay host "$2" up none ;;
	bt-join) bt_up && relay guest "$2" up none refused ;;
	bt-wait) bt_wait "$2" ;;
	wait) wait_host "${2:-$HOST_ADDRESS}" ;;
	session) session "$2" "$3" "$4" "${5:-$HOST_ADDRESS}" ;;
	# Before any session of this start, so no relay of ours holds the radio.
	tidy) resume_back; psp_restore; bt_down ;;
	stop) stop ;;
esac
