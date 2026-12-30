#!/bin/bash
# The network stack and the radio (docs/WIFI.md). While Wi-Fi is switched on
# they stay up; otherwise they exist only around the screen or app that asked,
# or the temporary scoped stock ROCKNIX diagnostic session.

set -u

FLAG=${BIRD_NETWORK_FLAG:-/run/bird/network-request}
LOG=${BIRD_NETWORK_LOG:-/storage/bird-data/Bird/log/network-latest.log}
SYS_CLASS_NET=${BIRD_SYS_CLASS_NET:-/sys/class/net}
SDIO_BUS=${BIRD_SDIO_BUS:-/sys/bus/sdio}
WIFI_SDIO=$SDIO_BUS/devices/mmc2:0001:1
# The controller the radio is soldered to, and nothing else is on it.
CHIP_HOST=4021000.mmc
MMC_DRIVER=${BIRD_MMC_DRIVER:-/sys/bus/platform/drivers/sunxi-mmc}
SYSTEMCTL_PROGRAM=${BIRD_SYSTEMCTL_PROGRAM:-/usr/bin/systemctl}
TIMEOUT_PROGRAM=${BIRD_TIMEOUT_PROGRAM:-/usr/bin/timeout}
NMCLI_PROGRAM=${BIRD_NMCLI_PROGRAM:-/usr/bin/nmcli}
NM_ONLINE_PROGRAM=${BIRD_NM_ONLINE_PROGRAM:-/usr/bin/nm-online}
IWCTL_PROGRAM=${BIRD_IWCTL_PROGRAM:-/usr/bin/iwctl}
RFKILL_PROGRAM=${BIRD_RFKILL_PROGRAM:-/usr/sbin/rfkill}
IP_PROGRAM=${BIRD_IP_PROGRAM:-/usr/sbin/ip}
JOURNALCTL_PROGRAM=${BIRD_JOURNALCTL_PROGRAM:-/usr/bin/journalctl}
LS_PROGRAM=${BIRD_LS_PROGRAM:-/bin/ls}
HEAD_PROGRAM=${BIRD_HEAD_PROGRAM:-/usr/bin/head}
USLEEP_PROGRAM=${BIRD_USLEEP_PROGRAM:-/usr/bin/usleep}
UPTIME_PATH=${BIRD_UPTIME_PATH:-/proc/uptime}
IPV6_PATH=${BIRD_IPV6_PATH:-/proc/net/if_inet6}
IPV6_STATE=${BIRD_IPV6_STATE:-/sys/module/ipv6/initstate}
MODPROBE_PROGRAM=${BIRD_MODPROBE_PROGRAM:-/usr/sbin/modprobe}
NM_POLICY_DIR=${BIRD_NM_POLICY_DIR:-/run/NetworkManager/conf.d}
# ROCKNIX's NetworkManager.conf [keyfile] path. Profiles live on STORAGE.
NM_CONNECTIONS_DIR=${BIRD_NM_CONNECTIONS_DIR:-/storage/.config/NetworkManager/system-connections}
UUID_PATH=${BIRD_UUID_PATH:-/proc/sys/kernel/random/uuid}
SYNC_PROGRAM=${BIRD_SYNC_PROGRAM:-/usr/bin/sync}
# NetworkManager's note of when each saved network last connected.
NM_TIMESTAMPS=${BIRD_NM_TIMESTAMPS:-/var/lib/NetworkManager/timestamps}
# IWD's own copies of passwords that worked, in RAM until the next restart.
IWD_STATE_DIR=${BIRD_IWD_STATE_DIR:-/var/lib/iwd}
IWD_ASIDE_DIR=${BIRD_IWD_ASIDE_DIR:-/run/bird/wifi-aside}
# The channels IWD found the saved networks on, kept over a restart. It is in
# NetworkManager's folder, so whatever treats that folder treats it too. It
# holds network names and channels, and no password.
IWD_CHANNELS=${BIRD_IWD_CHANNELS:-${NM_CONNECTIONS_DIR%/*}/bird-wifi-channels}
SCOPE_PROGRAM=${BIRD_SCOPE_PROGRAM:-/usr/bin/bird-scope}
# The switch. There: Wi-Fi stays on, and comes back at the next start.
WANTED=${BIRD_WIFI_WANTED:-/storage/bird-data/Bird/state/wifi-on}

# Fixed production audit anchors; host fixtures override only the executable:
# /usr/bin/nmcli -w 30 connection up
# /usr/bin/nm-online -q --timeout=10

mkdir -p "${FLAG%/*}" "${LOG%/*}"
# Tools > Wi-Fi reads its one answer on fd 3. Everything else goes to the log.
case "${1:-}" in
	wifi-*) exec 3>&1 ;;
esac
exec >>"$LOG" 2>&1
printf 'Bird network log shareability=private-raw path=%s\n' "$LOG"

# --foreground: a command stays in its caller's process group, so what ends this
# whole run ends it too. Without it a "connection up" outlived a PortMaster that
# was left while Wi-Fi connected, held the network lock it had inherited, and
# the menu waited up to 30 s for that lock (A, 2026-12-27).
bounded_command() {
	BOUND=$1
	shift
	"$TIMEOUT_PROGRAM" --foreground --signal=TERM --kill-after=1s "$BOUND" "$@"
}

find_wifi_device() {
	WIFI_DEV=
	NET_LIST_STATUS=0
	if [ -d "$SYS_CLASS_NET/wlan0" ]; then
		WIFI_DEV=wlan0
		return 0
	fi
	NET_LIST=$(bounded_command 0.5s "$LS_PROGRAM" "$SYS_CLASS_NET" 2>/dev/null) || \
		NET_LIST_STATUS=$?
	while IFS= read -r NET_DEVICE; do
		case "$NET_DEVICE" in
			wlan*)
				NET_DEVICE_SUFFIX=${NET_DEVICE#wlan}
				case "$NET_DEVICE_SUFFIX" in
					''|*[!0-9]*) ;;
					*) WIFI_DEV=$NET_DEVICE; break ;;
				esac
				;;
		esac
	done <<<"$NET_LIST"
}

# Boot 4f31f6b3 timed out downloading RTL8821CS firmware over SDIO. The
# function and driver stayed registered but unbound. Never reset a card
# controller or disturb a working radio to recover that case.
# (A chip that is missing altogether is the other case, further down.)
wifi_driver_unbound() {
	local alias
	[ ! -d "$SYS_CLASS_NET/wlan0" ] &&
		[ -d "$SDIO_BUS/drivers/rtw88_8821cs" ] &&
		[ ! -e "$WIFI_SDIO/driver" ] && [ ! -L "$WIFI_SDIO/driver" ] &&
		IFS= read -r alias <"$WIFI_SDIO/modalias" &&
		[ "$alias" = sdio:c07v024CdC821 ]
}

retry_wifi_driver() {
	local status=0
	# A successful sysfs write need not mean a driver actually bound.
	printf '%s\n' mmc2:0001:1 >"$SDIO_BUS/drivers_probe" || status=$?
	if [ "$WIFI_SDIO/driver" -ef "$SDIO_BUS/drivers/rtw88_8821cs" ] &&
		[ -d "$SYS_CLASS_NET/wlan0" ]; then
		printf 'Bird network step=sdio-retry status=%s wlan0=ready\n' "$status"
		return 0
	fi
	printf 'Bird network step=sdio-retry status=%s wlan0=unavailable\n' "$status"
	return 1
}

# Linux asks a soldered-in chip for itself once, at start. If that one time
# goes unanswered ("mmc2: Failed to initialize a non-removable card") there is
# no Wi-Fi until the next start, and the failed try has switched the chip's
# supply off, so Bluetooth has no chip either. muOS met this and power cycles
# the chip (MustardOS/internal 31453974, Aleksei Reuk; idea only, no code).
# Here, binding the controller again runs the power sequence and the scan again.
wifi_chip_missing() {
	[ -e "$MMC_DRIVER/$CHIP_HOST" ] && [ ! -e "$WIFI_SDIO" ]
}

# Costs a test of two paths while the chip is there. One try for each request.
recover_wifi_chip() {
	local round found=0 wlan=0
	wifi_chip_missing || return 0
	printf '%s\n' "$CHIP_HOST" >"$MMC_DRIVER/unbind" || :
	printf '%s\n' "$CHIP_HOST" >"$MMC_DRIVER/bind" || :
	for ((round = 0; round < 60; round++)); do
		[ ! -e "$WIFI_SDIO" ] || { found=1; break; }
		"$USLEEP_PROGRAM" 50000
	done
	# Its driver is a module that loads now, with firmware to send.
	if [ "$found" = 1 ]; then
		for ((round = 0; round < 100; round++)); do
			find_wifi_device
			[ -z "$WIFI_DEV" ] || { wlan=1; break; }
			"$USLEEP_PROGRAM" 50000
		done
	fi
	# Kept apart from the network log: this is how a unit tells that it happens.
	printf 'Bird network step=chip-rescan found=%s wlan0=%s at=%(%F_%T)T\n' "$found" "$wlan" -1 |
		tee -a "${LOG%/*}/wifi-chip.log"
	[ "$found" = 1 ]
}

network_unit_summary() {
	NETWORK_MANAGER_STATE=unknown
	IWD_STATE=unknown
	RESOLVED_STATE=unknown
	TIMESYNC_STATE=unknown
	RFKILL_SERVICE_STATE=unknown
	UNIT_QUERY_STATUS=0
	UNIT_OUTPUT=$(bounded_command 0.5s "$SYSTEMCTL_PROGRAM" is-active \
		NetworkManager.service iwd.service systemd-resolved.service \
		systemd-timesyncd.service systemd-rfkill.service 2>/dev/null) || \
		UNIT_QUERY_STATUS=$?
	UNIT_INDEX=0
	while IFS= read -r UNIT_LINE; do
		UNIT_INDEX=$((UNIT_INDEX + 1))
		case "$UNIT_INDEX" in
			1) NETWORK_MANAGER_STATE=$UNIT_LINE ;;
			2) IWD_STATE=$UNIT_LINE ;;
			3) RESOLVED_STATE=$UNIT_LINE ;;
			4) TIMESYNC_STATE=$UNIT_LINE ;;
			5) RFKILL_SERVICE_STATE=$UNIT_LINE ;;
		esac
	done <<<"$UNIT_OUTPUT"
	printf 'Bird network services active=%s/%s/%s/%s/%s query_status=%s flag=%s\n' \
		"$NETWORK_MANAGER_STATE" "$IWD_STATE" "$RESOLVED_STATE" \
		"$TIMESYNC_STATE" "$RFKILL_SERVICE_STATE" "$UNIT_QUERY_STATUS" \
		"$([ -e "$FLAG" ] && printf present || printf absent)"
}

raw_diagnostic_probe() {
	PROBE_NAME=$1
	shift
	PROBE_STATUS=0
	bounded_command 2s "$@" 2>&1 | "$HEAD_PROGRAM" -c 131072
	PROBE_PIPE_STATUS=("${PIPESTATUS[@]}")
	PROBE_STATUS=${PROBE_PIPE_STATUS[0]}
	printf '\nBird network diagnostic probe=%s status=%s bound=2s bytes=131072\n' \
		"$PROBE_NAME" "$PROBE_STATUS"
}

units_stopped_confirmed() {
	NETWORK_MANAGER_STATE=unknown
	IWD_STATE=unknown
	RESOLVED_STATE=unknown
	TIMESYNC_STATE=unknown
	RFKILL_SERVICE_STATE=unknown
	STOP_UNIT_QUERY_STATUS=0
	STOP_UNIT_OUTPUT=$(bounded_command 0.5s "$SYSTEMCTL_PROGRAM" is-active \
		NetworkManager.service iwd.service systemd-resolved.service \
		systemd-timesyncd.service systemd-rfkill.service 2>/dev/null) || \
		STOP_UNIT_QUERY_STATUS=$?
	STOP_UNIT_INDEX=0
	while IFS= read -r STOP_UNIT_LINE; do
		STOP_UNIT_INDEX=$((STOP_UNIT_INDEX + 1))
		case "$STOP_UNIT_INDEX" in
			1) NETWORK_MANAGER_STATE=$STOP_UNIT_LINE ;;
			2) IWD_STATE=$STOP_UNIT_LINE ;;
			3) RESOLVED_STATE=$STOP_UNIT_LINE ;;
			4) TIMESYNC_STATE=$STOP_UNIT_LINE ;;
			5) RFKILL_SERVICE_STATE=$STOP_UNIT_LINE ;;
		esac
	done <<<"$STOP_UNIT_OUTPUT"
	for UNIT_STATE in "$NETWORK_MANAGER_STATE" "$IWD_STATE" \
		"$RESOLVED_STATE" "$TIMESYNC_STATE" "$RFKILL_SERVICE_STATE"; do
		case "$UNIT_STATE" in
			inactive|failed) ;;
			*) return 1 ;;
		esac
	done
	return 0
}

radio_stopped_confirmed() {
	RADIO_QUERY_STATUS=0
	RADIO_OUTPUT=$(bounded_command 0.5s "$RFKILL_PROGRAM" list wifi 2>/dev/null) || \
		RADIO_QUERY_STATUS=$?
	[ "$RADIO_QUERY_STATUS" -eq 0 ] || return 1
	# A failed probe never creates an rfkill entry. Require independent
	# proof of the exact unbound function before accepting an empty list.
	if [ -z "$RADIO_OUTPUT" ] && [ "$NET_LIST_STATUS" = 0 ] &&
		[ -z "$WIFI_DEV" ] && { wifi_driver_unbound || wifi_chip_missing; }; then
		return 0
	fi
	RADIO_SOFT_BLOCK_SEEN=0
	RADIO_ALL_SOFT_BLOCKED=1
	while IFS= read -r RADIO_LINE; do
		case "$RADIO_LINE" in
			*"Soft blocked: yes"*) RADIO_SOFT_BLOCK_SEEN=1 ;;
			*"Soft blocked:"*)
				RADIO_SOFT_BLOCK_SEEN=1
				RADIO_ALL_SOFT_BLOCKED=0
				;;
		esac
	done <<<"$RADIO_OUTPUT"
	[ "$RADIO_SOFT_BLOCK_SEEN" -eq 1 ] && \
		[ "$RADIO_ALL_SOFT_BLOCKED" -eq 1 ]
}

network_stopped_confirmed() {
	UNITS_STOPPED=0
	RADIO_STOPPED=0
	units_stopped_confirmed && UNITS_STOPPED=1
	radio_stopped_confirmed && RADIO_STOPPED=1
	[ "$UNITS_STOPPED" -eq 1 ] && [ "$RADIO_STOPPED" -eq 1 ]
}

wait_for_wifi() {
	NM_ONLINE_STATUS=0
	if bounded_command "$ONLINE_BOUND" "$NM_ONLINE_PROGRAM" \
		-q "--timeout=$ONLINE_TIMEOUT"; then
		LINK=ready
	else
		NM_ONLINE_STATUS=$?
		LINK=timeout
	fi
	printf 'Bird network step=nm-online status=%s\n' "$NM_ONLINE_STATUS"
	# Global nm-online success can describe another interface. Confirm
	# wlan0 after either automatic or explicit activation. This also
	# retains recovery when an explicit command fails but Wi-Fi connects.
	if [ "$LINK" = ready ] && [ -n "$WIFI_DEV" ]; then
		WIFI_STATE_STATUS=0
		WIFI_STATE=$(bounded_command 4s "$NMCLI_PROGRAM" \
			-g GENERAL.STATE device show "$WIFI_DEV" 2>/dev/null) || \
			WIFI_STATE_STATUS=$?
		if [ "$WIFI_STATE_STATUS" -eq 0 ] && \
			[ "${WIFI_STATE%% *}" = 100 ]; then
			[ "$ACTIVATION" = ready ] || printf '%s\n' \
				'Bird network step=nmcli-activation-reconciled device_state=100'
			ACTIVATION=ready
		else
			ACTIVATION=failed
		fi
	fi
}

# One failed login leaves "=0" there, and NetworkManager then never joins that
# network by itself again, and asks for its password although one is saved
# (NetworkManager 1.50.2, nm-device-iwd.c; seen on C, 2026-12-26). It holds the
# notes in memory, so this is for just before it starts.
forget_failed_logins() {
	[ -f "$NM_TIMESTAMPS" ] && grep -q '=0$' "$NM_TIMESTAMPS" || return 0
	sed -i '/=0$/d' "$NM_TIMESTAMPS" &&
		printf 'Bird network step=forget-failed-logins status=0\n' ||
		printf 'Bird network step=forget-failed-logins status=1\n'
}

wifi_still_asked() {
	[ -e "$FLAG" ] && [ ! -e "$UNWANTED" ] && ! link_alone
}

recover_automatic_wifi() {
	# IWD association timeout is reported as no-secrets by NM, which blocks
	# further automatic attempts (boot de2f75bd). Restart NM once after the
	# automatic deadline. Its exit clears both the block and any pending
	# activation callbacks; a state snapshot cannot prove those are absent.
	# Keep IWD and the radio running, and let only the new NM schedule a
	# connection. Never race its automatic attempt with an explicit "up".
	# Under the lock, so that "off" and this never cross.
	network_turn
	recover_restart_manager || { network_turn_over; return 1; }
	network_turn_over
}

recover_restart_manager() {
	wifi_still_asked || return 1
	RECOVERY_STOP_STATUS=0
	# The unit allows five seconds for shutdown; let systemd enforce that
	# deadline before the outer client bound expires.
	bounded_command 7s "$SYSTEMCTL_PROGRAM" stop \
		NetworkManager.service || RECOVERY_STOP_STATUS=$?
	printf 'Bird network step=recovery-stop-networkmanager status=%s\n' "$RECOVERY_STOP_STATUS"
	[ "$RECOVERY_STOP_STATUS" -eq 0 ] || return 1
	RECOVERY_QUERY_STATUS=0
	RECOVERY_STATE=$(bounded_command 0.5s "$SYSTEMCTL_PROGRAM" is-active \
		NetworkManager.service 2>/dev/null) || RECOVERY_QUERY_STATUS=$?
	printf 'Bird network step=recovery-networkmanager-stopped state=%s status=%s\n' \
		"${RECOVERY_STATE:-unknown}" "$RECOVERY_QUERY_STATUS"
	case "$RECOVERY_QUERY_STATUS:$RECOVERY_STATE" in
		3:inactive|3:failed) ;;
		*) return 1 ;;
	esac
	forget_failed_logins
	# The wait for the stop was long enough for Wi-Fi to be turned off.
	wifi_still_asked || return 1
	RECOVERY_START_STATUS=0
	bounded_command "${COMMAND_BOUND:-4s}" "$SYSTEMCTL_PROGRAM" start \
		NetworkManager.service || RECOVERY_START_STATUS=$?
	printf 'Bird network step=recovery-start-networkmanager status=%s attempt=1\n' "$RECOVERY_START_STATUS"
	[ "$RECOVERY_START_STATUS" -eq 0 ]
}

# Tools > Wi-Fi (docs/WIFI.md). The screen asks for one list, then for one
# join, while the stack this script started is up. Its exit stops the stack
# again, so the radio is on only while the screen is open. Answers go to
# fd 3. The log never gets a network name or a password.
wifi_stack_ready() {
	local state status=1 automatic=${1:-}
	for _ in $(seq 1 300); do
		status=0
		state=$(bounded_command 0.5s "$SYSTEMCTL_PROGRAM" is-active \
			NetworkManager.service 2>/dev/null) || status=$?
		[ "$status" -eq 0 ] && [ "$state" = active ] && break
		status=1
		"$USLEEP_PROGRAM" 50000
	done
	printf 'Bird network step=wifi-networkmanager-ready status=%s\n' "$status"
	[ "$status" -eq 0 ] || return 1
	if wifi_driver_unbound; then
		retry_wifi_driver || :
	fi
	# IWD removes the kernel's wlan0 when it starts and creates it again.
	for _ in $(seq 1 60); do
		find_wifi_device
		[ -z "$WIFI_DEV" ] || break
		"$USLEEP_PROGRAM" 50000
	done
	printf 'Bird network step=wifi-device found=%s\n' "$([ -n "$WIFI_DEV" ] && printf 1 || printf 0)"
	[ -n "$WIFI_DEV" ] || return 69
	status=0
	bounded_command 4s "$NMCLI_PROGRAM" radio wifi on || status=$?
	printf 'Bird network step=wifi-radio-on status=%s\n' "$status"
	[ "$status" -eq 0 ] || return 1
	status=0
	bounded_command 4s "$NMCLI_PROGRAM" device set "$WIFI_DEV" \
		${automatic:+autoconnect "$automatic"} managed yes || status=$?
	printf 'Bird network step=wifi-device-managed status=%s\n' "$status"
	[ "$status" -eq 0 ]
}

# The screen lists networks itself, then has this bring up what a join needs.
# "picked" says that a network was chosen already: a saved one must not connect
# first then, or IWD stops looking and never sees the chosen one.
# Wi-Fi left on, at a start or after playing together: give the saved networks
# time to connect, without the lock, then recover once, as "start" does. Never
# while a login is under way: cancelling one jams the radio.
wifi_settle_kept() {
	local profile round state=
	for profile in "$NM_CONNECTIONS_DIR"/bird-wifi-*.nmconnection; do
		[ -f "$profile" ] && break
		return 0
	done
	find_wifi_device
	[ -n "$WIFI_DEV" ] || return 0
	for ((round = 0; round < 180; round++)); do
		[ -e "$WANTED" ] && wifi_still_asked || return 0
		state=$(bounded_command 0.5s "$NMCLI_PROGRAM" -g GENERAL.STATE \
			device show "$WIFI_DEV" 2>/dev/null) || state=
		case "${state%% *}" in
			100) iwd_channels_save; return 0 ;;
			4?|5?|6?|7?|8?|9?) ;;
			*) [ "$round" -lt 60 ] || break ;;
		esac
		"$USLEEP_PROGRAM" 500000
	done
	case "${state%% *}" in 4?|5?|6?|7?|8?|9?) return 0 ;; esac
	"${1:-recover_automatic_wifi}" || printf '%s\n' 'Bird network step=wifi-kept-recovery status=1'
}

# A game's runner has its file for as long as the game does.
content_runs() {
	set -- "${FLAG%/*}"/content-runner-*.state
	[ -e "$1" ]
}

# One more try for a network that would not join while the Wi-Fi page was open:
# NetworkManager won't try again by itself until it starts over. Once, until a
# connection or the switch, so a wrong password isn't tried again and again.
# Not while a game runs or anyone else uses the radio.
wifi_retry_join() {
	local status=0
	network_turn 60
	if [ ! -e "$RETRIED" ] && wifi_kept && wifi_still_asked && [ ! -e "$HELD" ] &&
		! job_runs && ! content_runs && [ ! -e "${FLAG%/*}/wifi-resting" ] &&
		! wifi_connected; then
		printf '%s\n' 'Bird network step=retry-join'
		: >"$RETRIED" && recover_restart_manager || status=1
		# "off" waits 3 s for its turn and may have run past us.
		[ ! -e "$UNWANTED" ] || BIRD_NETWORK_TURN=held "$BASH" "$0" stop force
	fi
	network_turn_over
	return "$status"
}

# "kept" is nobody's press: Wi-Fi that was left on coming back. It does nothing
# once Wi-Fi is off, also when that happens while it is at work.
wifi_start() {
	local automatic= status=0
	network_turn
	if [ "${1:-}" = kept ] && { ! wifi_kept || link_alone; }; then
		network_turn_over
		return 0
	fi
	# On a network already, nothing is to be held back: picking another must not
	# drop this one before its password is typed. A join makes way by itself.
	if [ "${1:-}" = picked ] && ! { [ -e "$FLAG" ] && wifi_connected; }; then
		automatic=no
		iwd_copies_aside "$IWD_STATE_DIR"/*.psk "$IWD_STATE_DIR"/*.open || :
	fi
	BIRD_NETWORK_TURN=held "$BASH" "$0" start-interactive 3>&- || \
		printf 'Bird network step=wifi-start-interactive status=%s\n' "$?"
	wifi_stack_ready "$automatic" || status=$?
	network_turn_over
	! wifi_kept || wifi_apps wifi
	# A stop that would not wait any longer has run past us.
	if [ "${1:-}" = kept ] && ! wifi_kept; then
		"$BASH" "$0" stop force
	elif [ "${1:-}" = kept ] && [ "$status" -eq 0 ]; then
		wifi_settle_kept
	fi
	return "$status"
}

# NetworkManager joins only what IWD has seen, and IWD just started. A saved
# network may also be connecting; cancelling that jams the radio (wifi_join).
# A hidden name is in no list, so for that any network heard will do.
# B on the Wi-Fi page while it joins: the page runs "wifi-stop-join" beside the
# join, which sees this file at its next step and ends the way a refused one
# does. The page takes the file away before a join.
JOIN_STOP=${FLAG%/*}/wifi-join-stop
join_stopped() { [ -e "$JOIN_STOP" ]; }

wait_until_joinable() {
	local hex=$1 state result=timeout round rounds=50 want=(-Fqix "$1")
	[ -z "${2:-}" ] || { rounds=25; want=(-q .); }
	for ((round = 1; round <= rounds; round++)); do
		! join_stopped || { result=stopped; break; }
		state=$(bounded_command 0.5s "$NMCLI_PROGRAM" -g GENERAL.STATE \
			device show "$WIFI_DEV" 2>/dev/null) || state=
		case "${state%% *}" in
			4?|5?|6?|7?|8?|9?) ;;
			*)
				if bounded_command 1s "$NMCLI_PROGRAM" -t -f SSID-HEX device wifi list \
					ifname "$WIFI_DEV" --rescan no 2>/dev/null | grep "${want[@]}"; then
					result=seen
					break
				fi
				# Refused while a scan runs, so ask now and then.
				[ "$((round % 5))" -ne 1 ] || bounded_command 6s "$NMCLI_PROGRAM" -w 5 \
					device wifi rescan ifname "$WIFI_DEV" >/dev/null 2>&1 || :
				;;
		esac
		"$USLEEP_PROGRAM" 200000
	done
	printf 'Bird network step=wifi-joinable result=%s rounds=%s\n' "$result" "$round"
	[ "$result" = seen ]
}

# IWD joins a network it knows with its own copy of the password and never asks
# for the new one. A mistyped password then "worked" and replaced the right one
# in the saved profile (C, 2026-12-23). It also connects to a known network by
# itself as it starts, and then no longer looks for the one that was picked. So
# its copies step aside once a network is picked, and "stop" brings back all
# but the one a join replaced.
iwd_copies_aside() {
	local file moved=0
	for file in "$@"; do
		[ -f "$file" ] || continue
		(umask 077; mkdir -p "$IWD_ASIDE_DIR") && mv -f "$file" "$IWD_ASIDE_DIR/" || {
			printf '%s\n' 'Bird network step=wifi-iwd-aside status=1'
			return 1
		}
		moved=1
	done
	# A running IWD follows its directory by itself, in a moment.
	[ "$moved" = 0 ] || "$USLEEP_PROGRAM" 300000
}

iwd_copies_back() {
	local file
	[ -d "$IWD_ASIDE_DIR" ] || return 0
	for file in "$IWD_ASIDE_DIR"/*; do
		[ -f "$file" ] && [ ! -e "$IWD_STATE_DIR/${file##*/}" ] || continue
		mv "$file" "$IWD_STATE_DIR/" || return 1
	done
	rm -rf "$IWD_ASIDE_DIR"
}

# IWD names its file after the network, or "=" and hex for other characters.
iwd_copy_name() {
	local hex=${1,,} byte character
	IWD_COPY=
	for ((byte = 0; byte < ${#hex}; byte += 2)); do
		printf -v character '%b' "\\x${hex:byte:2}"
		IWD_COPY+=$character
	done
	[[ $IWD_COPY =~ ^[A-Za-z0-9\ _-]+$ ]] || IWD_COPY="=$hex"
}

# "nmcli device wifi rescan" only asks for a scan and returns at once. The
# list is complete when IWD's scan, which starts up to 5 s later while the
# radio is new and lasts about 5 s, has ended. "wifi list --rescan yes" is no
# substitute: on C it answered empty when cold and then hit its own 15 s limit.
# Bounded to about 8 s without a scan and 16 s in all.
wait_for_scan() {
	local state seen=0 result=timeout round
	for ((round = 1; round <= 60; round++)); do
		state=$(bounded_command 0.5s "$IWCTL_PROGRAM" station "$WIFI_DEV" show 2>/dev/null) || state=
		if [[ $state =~ Scanning[[:space:]]+yes ]]; then
			seen=1
		elif [ "$seen" = 1 ] && [[ $state =~ Scanning[[:space:]]+no ]]; then
			result=finished
			break
		elif [ "$seen" = 0 ] && [ "$round" -ge 30 ]; then
			result=not-started
			break
		fi
		"$USLEEP_PROGRAM" 200000
	done
	printf 'Bird network step=wifi-scan-wait result=%s rounds=%s\n' "$result" "$round"
}

# One line per network: in-use (0/1), signal, open|psk|sae|other, SSID hex.
# The strongest entry per name wins; hidden networks have no name to list.
wifi_scan() {
	local status=0 found=0 line inuse signal security hex kind LC_ALL=C
	local -A best_signal=() best_kind=() best_inuse=()
	# Nothing started from here may hold the screen's answer pipe open.
	"$BASH" "$0" start-interactive 3>&- || \
		printf 'Bird network step=wifi-start-interactive status=%s\n' "$?"
	wifi_stack_ready || status=$?
	if [ "$status" -ne 0 ]; then
		printf 'Bird network wifi-scan result=unavailable status=%s\n' "$status"
		return "$status"
	fi
	for _ in $(seq 1 20); do
		case "$(bounded_command 0.5s "$IWCTL_PROGRAM" device list 2>/dev/null)" in
			*"$WIFI_DEV"*) break ;;
		esac
		"$USLEEP_PROGRAM" 50000
	done
	status=1
	for _ in 1 2 3; do
		if bounded_command 6s "$NMCLI_PROGRAM" -w 5 device wifi rescan \
			ifname "$WIFI_DEV" 2>/dev/null; then
			status=0
			break
		fi
		"$USLEEP_PROGRAM" 500000
	done
	printf 'Bird network step=wifi-rescan status=%s\n' "$status"
	wait_for_scan
	status=0
	line=$(bounded_command 4s "$NMCLI_PROGRAM" -t -f IN-USE,SIGNAL,SECURITY,SSID-HEX \
		device wifi list ifname "$WIFI_DEV" --rescan no 2>/dev/null) || status=$?
	if [ "$status" -ne 0 ]; then
		printf 'Bird network wifi-scan result=list-failed status=%s\n' "$status"
		return 1
	fi
	while IFS=: read -r inuse signal security hex; do
		[[ $hex =~ ^([0-9A-Fa-f]{2}){1,32}$ ]] || continue
		[[ $signal =~ ^[0-9]{1,3}$ ]] || continue
		hex=${hex^^}
		case " $security " in
			*802.1X*|*WEP*|*OWE*) kind=other ;;
			*WPA1*|*WPA2*) kind=psk ;;
			*WPA3*) kind=sae ;;
			"  "|" -- ") kind=open ;;
			*) kind=other ;;
		esac
		[ "$inuse" = '*' ] && inuse=1 || inuse=0
		if [ -z "${best_signal[$hex]+set}" ] || [ "$signal" -gt "${best_signal[$hex]}" ]; then
			best_signal[$hex]=$signal
			best_kind[$hex]=$kind
		fi
		[ "$inuse" = 1 ] && best_inuse[$hex]=1
	done <<<"$line"
	for hex in "${!best_signal[@]}"; do
		printf '%s\t%s\t%s\t%s\n' "${best_inuse[$hex]:-0}" \
			"${best_signal[$hex]}" "${best_kind[$hex]}" "$hex"
	done | sort -t "$(printf '\t')" -k1,1nr -k2,2nr -k4,4 | head -n 32 >&3
	found=${#best_signal[@]}
	[ "$found" -le 32 ] || found=32
	printf 'Bird network wifi-scan result=listed networks=%s\n' "$found"
	return 0
}

# GKeyFile string escaping, as NetworkManager's own keyfile writer does.
wifi_keyfile_string() {
	local value=${1//\\/\\\\}
	[ "${value:0:1}" != ' ' ] || value="\\s${value:1}"
	printf '%s' "$value"
}

# Remove birdOS's profiles for one name, but not the file KEEP. Profiles that
# something else wrote are not ours.
remove_profiles() {
	local ssid=$1 keep=${2:-} old uuid
	for old in "$NM_CONNECTIONS_DIR"/bird-wifi-*.nmconnection; do
		[ "$old" != "$keep" ] && [ -f "$old" ] || continue
		grep -Fxq "ssid=$ssid" "$old" || continue
		uuid=$(sed -n 's/^uuid=//p' "$old")
		# Asking a stopped NetworkManager could start it, and the radio.
		if [ -n "$uuid" ] && { [ -n "$keep" ] || [ -e "$FLAG" ]; }; then
			bounded_command 4s "$NMCLI_PROGRAM" connection delete uuid "$uuid" \
				>/dev/null 2>&1 || :
		fi
		rm -f "$old" || return 1
		printf '%s\n' 'Bird network step=wifi-removed-profile'
	done
}

# The networks birdOS has saved, as wifi_scan prints them. Reads files, starts
# nothing.
wifi_saved() {
	local file line byte hex
	for file in "$NM_CONNECTIONS_DIR"/bird-wifi-*.nmconnection; do
		[ -f "$file" ] || continue
		while IFS= read -r line; do
			[[ $line =~ ^ssid=([0-9]{1,3}\;){1,32}$ ]] || continue
			hex=
			line=${line#ssid=}
			while [ -n "$line" ]; do
				byte=${line%%;*}
				line=${line#*;}
				[ "$((10#$byte))" -le 255 ] || continue 2
				printf -v hex '%s%02X' "$hex" "$((10#$byte))"
			done
			printf '0\t0\tpsk\t%s\n' "$hex" >&3
			break
		done <"$file"
	done
}

# IWD's file names for the saved networks, one per line, into IWD_SAVED.
saved_iwd_names() {
	local kind signal hex
	IWD_SAVED=$'\n'
	while IFS=$'\t' read -r kind signal signal hex; do
		iwd_copy_name "$hex"
		IWD_SAVED+=$IWD_COPY$'\n'
	done < <(wifi_saved 3>&1)
}

# Is this the path of IWD's file for a saved network?
saved_iwd_file() {
	local name=${1#"$IWD_STATE_DIR"/}
	[[ $1 == "$IWD_STATE_DIR"/*.@(psk|open) && $name != */* ]] &&
		[[ $IWD_SAVED == *$'\n'"${name%.*}"$'\n'* ]]
}

# IWD writes its list of channels at every scan, so the list stays in RAM and
# is copied to the card after a connection, only when it changed, and only for
# the saved networks. Never logged: it names networks.
iwd_channels_save() {
	local live=$IWD_STATE_DIR/.known_network.freq line group= name= kept=
	[ -f "$live" ] || return 0
	saved_iwd_names
	while IFS= read -r line; do
		case $line in
			'['*']') group=$line name= ;;
			name=*) name=${line#name=} ;;
			list=*)
				[ -z "$group" ] || ! saved_iwd_file "$name" ||
					kept+=$group$'\n'name=$name$'\n'$line$'\n'
				;;
		esac
	done <"$live"
	[ -n "$kept" ] || return 0
	[ "$kept" != "$(cat "$IWD_CHANNELS" 2>/dev/null)"$'\n' ] || return 0
	(umask 077; printf '%s' "$kept" >"$IWD_CHANNELS.new") &&
		mv -f "$IWD_CHANNELS.new" "$IWD_CHANNELS" &&
		bounded_command 4s "$SYNC_PROGRAM" "$IWD_CHANNELS" "${IWD_CHANNELS%/*}" ||
		printf '%s\n' 'Bird network step=wifi-channels-save status=1'
}

# Before IWD starts. It drops a network's channels unless it has its own file
# for the network, so one is made. Empty, it has no password, and IWD asks
# NetworkManager, as for a network it has never seen. An open network needs no
# password, so its file says not to join it by itself: that is
# NetworkManager's to do. A file cut short by a power loss only loses the
# shortcut.
iwd_channels_restore() {
	local live=$IWD_STATE_DIR/.known_network.freq line name
	[ -f "$IWD_CHANNELS" ] && [ ! -e "$live" ] || return 0
	(umask 077; mkdir -p "$IWD_STATE_DIR" && head -c 8192 "$IWD_CHANNELS" >"$live") ||
		return 1
	saved_iwd_names
	while IFS= read -r line; do
		case $line in name=*) name=${line#name=} ;; *) continue ;; esac
		saved_iwd_file "$name" && [ ! -e "$name" ] || continue
		case $name in
			*.open) (umask 077; printf '[Settings]\nAutoConnect=false\n' >"$name") ;;
			*) (umask 077; : >"$name") ;;
		esac || return 1
	done <"$live"
}

# Forget one network: the profiles and IWD's copies of its password.
wifi_forget() {
	local hex=${1:-} ssid= byte status=0
	if ! [[ $hex =~ ^([0-9A-Fa-f]{2}){1,32}$ ]]; then
		printf 'Bird network wifi-forget result=invalid reason=ssid\n'
		return 2
	fi
	for ((byte = 0; byte < ${#hex}; byte += 2)); do
		ssid+="$((16#${hex:byte:2}));"
	done
	remove_profiles "$ssid" || status=1
	iwd_copy_name "$hex"
	rm -f "$IWD_STATE_DIR/$IWD_COPY".{psk,open} "$IWD_ASIDE_DIR/$IWD_COPY".{psk,open} || status=1
	# Written again from what is in RAM, without the forgotten name.
	rm -f "$IWD_CHANNELS" || status=1
	iwd_channels_save
	[ ! -d "$NM_CONNECTIONS_DIR" ] || bounded_command 4s "$SYNC_PROGRAM" "$NM_CONNECTIONS_DIR" || status=1
	printf 'Bird network wifi-forget status=%s\n' "$status"
	return "$status"
}

# There: a screen, PortMaster or Playing together asked for the radio and will
# stop it itself. Background jobs (BIRD_NETWORK_FOR=keeper) leave no mark, and
# their "stop job" leaves a marked radio alone.
HELD=${FLAG%/*}/wifi-jobs/held
# The one more try after the Wi-Fi page was left unconnected has been spent.
RETRIED=${FLAG%/*}/wifi-retried
mark_held() {
	[ "${BIRD_NETWORK_FOR:-}" != keeper ] || return 0
	mkdir -p -m 700 "${HELD%/*}" && : >"$HELD" ||
		printf '%s\n' 'Bird network step=held-mark status=1'
}

# A background job still uses the radio. "stop job" takes its state away.
job_runs() {
	[ -e "${HELD%/*}/state" ] && ! flock -n "${HELD%/*}/watch" true
}

# Apps that run as long as Wi-Fi is on, such as SSH (docs/APPS.md#hooks). What an
# app or a job brings up, its keeper (bird-phone) starts them for; here it is for
# Wi-Fi that is switched on. Returns at once; one that runs is left alone.
wifi_apps() {
	[ "${BIRD_NETWORK_FOR:-}" != keeper ] && [ -x "$SCOPE_PROGRAM" ] || return 0
	"$SCOPE_PROGRAM" hook "$@" </dev/null >/dev/null 2>&1 3>&- || :
}

# Turned off by hand. Then leaving the page does not switch Wi-Fi back on.
UNWANTED=${WANTED%-on}-off
# A power cut while it is turned off can leave both files: that is off.
wifi_kept() { [ -e "$WANTED" ] && [ ! -e "$UNWANTED" ]; }

# Two handhelds are linked directly (bird-link.sh), and NetworkManager would
# take the radio from them. Its "lan" is an ordinary network.
link_alone() { [ -d "${FLAG%/*}/netplay" ] && [ ! -e "${FLAG%/*}/netplay/lan" ]; }

# A start that ends while the handheld sleeps leaves the radio blocked. The
# files are bird-wifi-rest.h's.
rest_radio() {
	(
		flock 9
		[ ! -e "${FLAG%/*}/wifi-resting" ] || "$RFKILL_PROGRAM" block wifi
	) 9>"${FLAG%/*}/wifi-rest.lock"
}

# The network services look for IPv6 once, as they start, and one that misses it
# goes without until it starts again. It is a module with on_demand=1
# (tools/system/kernel.sh). The Wi-Fi driver brings it (console.sh), but that
# driver may be missing or late. The first module of a start is read from the card
# with its loader and may take longer than the half second that the Wi-Fi page
# gives other commands. Nobody waits for this one: the page asks while the person
# types. Its file is there before all of it is, so a module has to say "live".
load_ipv6() {
	local state=live status=0
	[ ! -e "$IPV6_STATE" ] || read -r state <"$IPV6_STATE" || :
	[ ! -e "$IPV6_PATH" ] || [ "$state" != live ] || return 0
	bounded_command 4s "$MODPROBE_PROGRAM" -q ipv6 || status=$?
	printf 'Bird network step=ipv6 status=%s\n' "$status"
}

# Where the time goes between a press and the services (C, 2026-12-26: 5.9 s).
mark() {
	local up=
	read -r up _ 2>/dev/null <"$UPTIME_PATH" || :
	printf 'Bird network mark=%s uptime=%s\n' "$1" "$up"
}

# One at a time: whoever brings the radio up, takes it down or power cycles
# the chip holds this until it has asked for the last service. bird-link.sh
# takes the same lock. BIRD_NETWORK_TURN=held: the caller has it already.
TURN_LOCK=${FLAG%/*}/network.lock
TURN=
network_turn() {
	[ "${BIRD_NETWORK_TURN:-}" != held ] && [ -z "$TURN" ] || return 0
	exec {TURN}>"$TURN_LOCK" && flock -w "${1:-10}" "$TURN" ||
		printf '%s\n' 'Bird network step=turn status=1'
}
network_turn_over() {
	[ -n "$TURN" ] || return 0
	exec {TURN}>&-
	TURN=
}

wifi_want() {
	rm -f "$UNWANTED"
	[ -e "$WANTED" ] && return 0
	mkdir -p "${WANTED%/*}" && : >"$WANTED" &&
		bounded_command 4s "$SYNC_PROGRAM" "$WANTED" "${WANTED%/*}"
}

wifi_unwant() {
	mkdir -p "${WANTED%/*}" && : >"$UNWANTED" || return 1
	[ -e "$WANTED" ] || { bounded_command 4s "$SYNC_PROGRAM" "${WANTED%/*}"; return; }
	rm -f "$WANTED" && bounded_command 4s "$SYNC_PROGRAM" "${WANTED%/*}"
}

wifi_connected() {
	local state
	find_wifi_device
	[ -n "$WIFI_DEV" ] || return 1
	state=$(bounded_command 4s "$NMCLI_PROGRAM" -g GENERAL.STATE \
		device show "$WIFI_DEV" 2>/dev/null) || return 1
	[ "${state%% *}" = 100 ]
}

# Whoever asked for the network is done, and Wi-Fi is switched on: it stays.
# What a join or a scan changed goes back, so it reconnects by itself.
wifi_release_kept() {
	iwd_copies_back || printf '%s\n' 'Bird network step=wifi-iwd-back status=1'
	find_wifi_device
	[ -z "$WIFI_DEV" ] || bounded_command 4s "$NMCLI_PROGRAM" device set \
		"$WIFI_DEV" autoconnect yes >/dev/null 2>&1 ||
		printf '%s\n' 'Bird network step=wifi-autoconnect-on status=1'
	printf '%s\n' 'Bird network release kept=wifi-on'
	iwd_channels_save
}

# Connect one profile. A refused password takes IWD's 5 s handshake limit. A
# quicker failure never got that far (seen once in about 12 joins on C), so ask
# again instead of blaming the password.
connection_up() {
	local uuid=$1 try began status state
	for try in 1 2 3; do
		! join_stopped || return 1
		status=0
		began=$SECONDS
		bounded_command 31s "$NMCLI_PROGRAM" -w 30 connection up \
			uuid "$uuid" ifname "$WIFI_DEV" || status=$?
		printf 'Bird network step=wifi-connection-up status=%s try=%s seconds=%s\n' \
			"$status" "$try" "$((SECONDS - began))"
		[ "$status" -ne 0 ] && [ "$((SECONDS - began))" -lt 4 ] || break
		"$USLEEP_PROGRAM" 500000
	done
	[ "$status" -eq 0 ] || return "$status"
	# Stopped as it got there: the disconnect can come before there was
	# anything to disconnect.
	if join_stopped; then
		bounded_command 4s "$NMCLI_PROGRAM" device disconnect "$WIFI_DEV" >/dev/null 2>&1 || :
		return 1
	fi
	# Generous: a slow answer here would throw away a join that worked.
	state=$(bounded_command 4s "$NMCLI_PROGRAM" -g GENERAL.STATE,GENERAL.CON-UUID \
		device show "$WIFI_DEV" 2>/dev/null) || state=
	[ "${state%% *}" = 100 ] && [ "${state##*$'\n'}" = "$uuid" ]
}

# The profile birdOS saved for one network, as PROFILE_FILE and PROFILE_UUID.
saved_profile() {
	local ssid=$1 file
	PROFILE_FILE= PROFILE_UUID=
	for file in "$NM_CONNECTIONS_DIR"/bird-wifi-*.nmconnection; do
		[ -f "$file" ] && grep -Fxq "ssid=$ssid" "$file" || continue
		PROFILE_FILE=$file
		PROFILE_UUID=$(sed -n 's/^uuid=//p' "$file")
		[ -n "$PROFILE_UUID" ] && return 0
	done
	return 1
}

# A login can fail although the password is right (seen on C, 2026-12-26; why is
# not known). NetworkManager then holds it against the network, so it starts over
# without that note before one more try. The radio and IWD stay as they are.
wifi_start_over() {
	local status=0
	network_turn
	bounded_command 7s "$SYSTEMCTL_PROGRAM" stop NetworkManager.service || status=1
	[ "$status" -ne 0 ] ||
		BIRD_NETWORK_TURN=held "$BASH" "$0" start-interactive 3>&- || status=1
	[ "$status" -ne 0 ] || wifi_stack_ready no || status=1
	network_turn_over
	printf 'Bird network step=wifi-start-over status=%s\n' "$status"
	return "$status"
}

# The network the handheld is on, or on its way to as it is while it goes back
# after a failed try, before it tries another: the one to go back to.
wifi_note_current() {
	local state
	PREVIOUS=
	state=$(bounded_command 4s "$NMCLI_PROGRAM" -g GENERAL.STATE,GENERAL.CON-UUID \
		device show "$WIFI_DEV" 2>/dev/null) || return 0
	case "${state%% *}" in 4?|5?|6?|7?|8?|9?|100) PREVIOUS=${state##*$'\n'} ;; esac
}

# The other network didn't work, or B stopped it: back to the one from before.
# Nobody waits here for it to get there.
wifi_go_back() {
	local state status=0
	[ -n "$PREVIOUS" ] && [ ! -e "$UNWANTED" ] || return 0
	state=$(bounded_command 4s "$NMCLI_PROGRAM" -g GENERAL.STATE,GENERAL.CON-UUID \
		device show "$WIFI_DEV" 2>/dev/null) || state=
	# There, or still on its way: a second "up" would cancel that one.
	case "${state%% *}" in
		4?|5?|6?|7?|8?|9?|100) [ "${state##*$'\n'}" != "$PREVIOUS" ] || return 0 ;;
	esac
	bounded_command 4s "$NMCLI_PROGRAM" -w 0 connection up uuid "$PREVIOUS" \
		ifname "$WIFI_DEV" || status=$?
	printf 'Bird network step=wifi-go-back status=%s\n' "$status"
}

# Connect a saved network, with no password to type: wifi-connect SSID_HEX.
wifi_connect() {
	local hex=${1:-} ssid= byte status=0
	if ! [[ $hex =~ ^([0-9A-Fa-f]{2}){1,32}$ ]]; then
		printf 'Bird network wifi-connect result=invalid reason=ssid\n'
		return 2
	fi
	for ((byte = 0; byte < ${#hex}; byte += 2)); do
		ssid+="$((16#${hex:byte:2}));"
	done
	saved_profile "$ssid" || {
		printf 'Bird network wifi-connect result=failed reason=not-saved\n'
		return 1
	}
	find_wifi_device
	if [ -z "$WIFI_DEV" ]; then
		printf 'Bird network wifi-connect result=unavailable reason=no-device\n'
		return 69
	fi
	wifi_note_current
	bounded_command 4s "$NMCLI_PROGRAM" device set "$WIFI_DEV" autoconnect no || :
	if ! wait_until_joinable "$hex" && ! join_stopped; then
		printf 'Bird network wifi-connect result=failed reason=not-seen\n'
		return 70
	fi
	bounded_command 4s "$NMCLI_PROGRAM" connection load "$PROFILE_FILE" || :
	if ! connection_up "$PROFILE_UUID" && ! {
		! join_stopped && wifi_start_over && wait_until_joinable "$hex" && {
			bounded_command 4s "$NMCLI_PROGRAM" connection load "$PROFILE_FILE" || :
			connection_up "$PROFILE_UUID"
		}
	}; then
		printf 'Bird network wifi-connect result=failed reason=no-connection\n'
		wifi_go_back
		return 1
	fi
	rm -f "$RETRIED"
	iwd_channels_save
	wifi_want || printf '%s\n' 'Bird network step=wifi-switch-save status=1'
	wifi_apps wifi
	printf 'Bird network wifi-connect result=connected\n'
	printf '%s\n' connected >&3
}

# Join one network: wifi-join SSID_HEX open|psk|sae [hidden], password on stdin.
# A new profile is tried under its own name and replaces older birdOS
# profiles for the same network only once it connected, so a mistyped
# password never costs the network that already worked.
wifi_join() {
	local hex=${1:-} kind=${2:-} hidden=${3:-} password= uuid ssid= byte file temp status=0
	local state connected LC_ALL=C
	if ! [[ $hex =~ ^([0-9A-Fa-f]{2}){1,32}$ ]]; then
		printf 'Bird network wifi-join result=invalid reason=ssid\n'
		return 2
	fi
	case "$kind" in
		open) ;;
		psk|sae) IFS= read -r password || [ -n "$password" ] ;;
		*) printf 'Bird network wifi-join result=invalid reason=security\n'; return 2 ;;
	esac
	exec 0</dev/null
	if [ -n "$hidden" ] && [ "$hidden" != hidden ]; then
		printf 'Bird network wifi-join result=invalid reason=hidden\n'
		return 2
	fi
	if [ "$kind" != open ]; then
		if ! [[ $password =~ ^[\ -~]{1,64}$ ]]; then
			printf 'Bird network wifi-join result=invalid reason=password\n'
			return 2
		fi
		# iwd takes no shorter passphrase, for WPA2 or WPA3.
		if [ "${#password}" -lt 8 ]; then
			printf 'Bird network wifi-join result=invalid reason=password\n'
			return 2
		fi
		if [ "${#password}" -eq 64 ] && \
			{ [ "$kind" = sae ] || ! [[ $password =~ ^[0-9A-Fa-f]{64}$ ]]; }; then
			printf 'Bird network wifi-join result=invalid reason=password\n'
			return 2
		fi
	fi
	find_wifi_device
	if [ -z "$WIFI_DEV" ]; then
		printf 'Bird network wifi-join result=unavailable reason=no-device\n'
		return 69
	fi
	IFS= read -r uuid <"$UUID_PATH" || uuid=
	if ! [[ $uuid =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]; then
		printf 'Bird network wifi-join result=failed reason=uuid\n'
		return 1
	fi
	for ((byte = 0; byte < ${#hex}; byte += 2)); do
		ssid+="$((16#${hex:byte:2}));"
	done
	file=$NM_CONNECTIONS_DIR/bird-wifi-$uuid.nmconnection
	temp=$NM_CONNECTIONS_DIR/.bird-wifi-$uuid.tmp
	if ! mkdir -p "$NM_CONNECTIONS_DIR" || ! (
		umask 077
		{
			printf '%s\n' '[connection]' "id=bird-wifi-${uuid%%-*}" "uuid=$uuid" \
				'type=wifi' 'autoconnect=true' '' '[wifi]' 'mode=infrastructure' \
				"ssid=$ssid"
			[ -z "$hidden" ] || printf '%s\n' 'hidden=true'
			printf '\n'
			if [ "$kind" != open ]; then
				# Also for WPA3 alone: with iwd behind it, NetworkManager
				# fails a "sae" profile before a frame is sent, and iwd uses
				# SAE by itself where the network asks for it.
				printf '%s\n' '[wifi-security]' \
					'key-mgmt=wpa-psk' \
					"psk=$(wifi_keyfile_string "$password")" ''
			fi
			printf '%s\n' '[ipv4]' 'method=auto' '' '[ipv6]' 'method=auto'
		} >"$temp" && chmod 0600 "$temp" && mv -f "$temp" "$file"
	); then
		rm -f "$temp"
		printf 'Bird network wifi-join result=failed reason=profile-write\n'
		return 1
	fi
	password=
	wifi_note_current
	# Loading an autoconnect profile makes NetworkManager connect at once, and
	# our "up" then cancelled that attempt. Cancelled in the middle of the
	# radio's authentication, every later attempt failed too until the stack
	# restarted, before the password was ever checked (C, 2026-12-23). Only
	# "up" may connect here. This lasts until the stack stops; the profile
	# keeps autoconnect for PortMaster.
	bounded_command 4s "$NMCLI_PROGRAM" device set "$WIFI_DEV" autoconnect no || status=$?
	printf 'Bird network step=wifi-autoconnect-off status=%s\n' "$status"
	local seen=1
	wait_until_joinable "$hex" "$hidden" || seen=0
	state=$(bounded_command 0.5s "$NMCLI_PROGRAM" -g GENERAL.STATE \
		device show "$WIFI_DEV" 2>/dev/null) || state=
	if [ "${state%% *}" = 100 ] && ! join_stopped; then
		bounded_command 4s "$NMCLI_PROGRAM" device disconnect "$WIFI_DEV" >/dev/null 2>&1 || :
	fi
	iwd_copy_name "$hex"
	iwd_copies_aside "$IWD_STATE_DIR/$IWD_COPY.psk" "$IWD_STATE_DIR/$IWD_COPY.open" || :
	status=0
	bounded_command 4s "$NMCLI_PROGRAM" connection load "$file" || status=$?
	printf 'Bird network step=wifi-profile-load status=%s\n' "$status"
	# NetworkManager also writes a loaded profile into IWD's store. A hidden
	# network IWD then "knows" but has not seen, and NetworkManager fails the
	# join before a frame is sent. Take that copy away again.
	if [ -n "$hidden" ] && [ "$status" -eq 0 ]; then
		"$USLEEP_PROGRAM" 500000
		rm -f "$IWD_STATE_DIR/$IWD_COPY.psk" "$IWD_STATE_DIR/$IWD_COPY.open"
		"$USLEEP_PROGRAM" 300000
	fi
	connected=0
	if [ "$status" -eq 0 ]; then
		connection_up "$uuid" && connected=1 || status=$?
	fi
	if [ "$connected" -ne 1 ]; then
		bounded_command 4s "$NMCLI_PROGRAM" connection delete uuid "$uuid" \
			>/dev/null 2>&1 || :
		rm -f "$file"
		wifi_go_back
		# Out of range is not a wrong password, and the screen says so.
		if [ "$seen" = 0 ] && [ -z "$hidden" ] && ! join_stopped; then
			printf 'Bird network wifi-join result=failed reason=not-seen status=%s\n' "$status"
			return 70
		fi
		printf 'Bird network wifi-join result=failed reason=no-connection status=%s\n' "$status"
		return 1
	fi
	rm -f "$IWD_ASIDE_DIR/$IWD_COPY.psk" "$IWD_ASIDE_DIR/$IWD_COPY.open"
	remove_profiles "$ssid" "$file"
	status=0
	bounded_command 4s "$SYNC_PROGRAM" "$file" "$NM_CONNECTIONS_DIR" || status=$?
	wifi_apps wifi
	printf 'Bird network wifi-join result=connected sync=%s\n' "$status"
	rm -f "$RETRIED"
	iwd_channels_save
	wifi_want || printf '%s\n' 'Bird network step=wifi-switch-save status=1'
	printf '%s\n' connected >&3
	return 0
}

case "${1:-}" in
	start|start-interactive)
		START_MODE=$1
		if [ "$START_MODE" = start-interactive ]; then
			COMMAND_BOUND=0.5s
			SYSTEMD_START_OPTION=--no-block
		else
			COMMAND_BOUND=4s
			SYSTEMD_START_OPTION=
		fi
		printf 'Bird network request start mode=%s uptime=' "$START_MODE"
		cut -d ' ' -f 1 "$UPTIME_PATH"
		mark request
		network_turn
		mark turn
		# Off is off: an app, PortMaster or a job gets no radio until someone
		# turns Wi-Fi on.
		if [ "$START_MODE" = start ] && [ -e "$UNWANTED" ]; then
			printf 'Bird network request readiness=offline mode=start status=69 reason=off\n'
			exit 69
		fi
		if [ "$START_MODE" = start ] && link_alone; then
			printf 'Bird network request readiness=offline mode=start status=69 reason=link\n'
			exit 69
		fi
		mark_held
		# A job's keeper takes the radio down itself. One that is killed can't.
		# Without its pipe on fd 3, and in a session of its own, so that ending the
		# keeper's programs leaves this one.
		if [ "${BIRD_NETWORK_FOR:-}" = keeper ]; then
			(
				[ -z "$TURN" ] || exec {TURN}>&-
				exec setsid "$BASH" "$0" keeper-watch
			) </dev/null >/dev/null 2>&1 3>&- &
		fi
		# Wi-Fi left on and connected: nothing to start, nobody waits.
		if [ "$START_MODE" = start ] && [ -e "$FLAG" ] && wifi_connected; then
			printf 'Bird network request readiness=ready mode=start already=connected uptime='
			cut -d ' ' -f 1 "$UPTIME_PATH"
			exit 0
		fi
		if ! touch "$FLAG"; then
			printf '%s\n' 'Bird network request failed stage=request-flag'
			exit 1
		fi
		# The stock IWD backend delegates autoconnect to IWD. After a full
		# shutdown that races our explicit NetworkManager activation (boot
		# 8bcaa046), which fails before the later DHCP transaction completes.
		# Give NetworkManager sole activation ownership before it starts.
		# /run keeps this request-only policy off both the boot path and SD.
		if ! mkdir -p "$NM_POLICY_DIR" || ! printf '%s\n' \
			'[device-bird-wifi]' 'match-device=interface-name:wlan*' \
			'wifi.iwd.autoconnect=false' >"$NM_POLICY_DIR/90-bird-wifi.conf"; then
			printf '%s\n' 'Bird network request failed stage=activation-policy'
			exit 1
		fi
		mark policy
		recover_wifi_chip || :
		mark chip
		network_unit_summary
		mark units

		if [ "$START_MODE" = start ] && { wifi_driver_unbound || wifi_chip_missing; }; then
			if wifi_chip_missing || { ! retry_wifi_driver && wifi_driver_unbound; }; then
				# No radio to enable. The runner still requires a verified
				# stop before opening PortMaster in offline mode.
				printf 'Bird network request readiness=offline mode=start profile=not-probed activation=failed link=no-radio status=69 uptime='
				cut -d ' ' -f 1 "$UPTIME_PATH"
				exit 69
			fi
		fi

		load_ipv6
		mark ipv6
		RFKILL_SERVICE_STATUS=0
		bounded_command "$COMMAND_BOUND" "$SYSTEMCTL_PROGRAM" start \
			${SYSTEMD_START_OPTION:+"$SYSTEMD_START_OPTION"} \
			systemd-rfkill.service || RFKILL_SERVICE_STATUS=$?
		printf 'Bird network step=systemctl-start-systemd-rfkill status=%s\n' \
			"$RFKILL_SERVICE_STATUS"
		mark rfkill
		SYSTEM_SERVICES_STATUS=0
		bounded_command "$COMMAND_BOUND" "$SYSTEMCTL_PROGRAM" start \
			${SYSTEMD_START_OPTION:+"$SYSTEMD_START_OPTION"} dbus.service \
			systemd-resolved.service systemd-timesyncd.service || \
			SYSTEM_SERVICES_STATUS=$?
		printf 'Bird network step=systemctl-start-system-services status=%s\n' \
			"$SYSTEM_SERVICES_STATUS"
		mark system-services
		RFKILL_UNBLOCK_STATUS=0
		bounded_command "$COMMAND_BOUND" "$RFKILL_PROGRAM" unblock wifi || \
			RFKILL_UNBLOCK_STATUS=$?
		printf 'Bird network step=rfkill-unblock status=%s\n' \
			"$RFKILL_UNBLOCK_STATUS"
		iwd_channels_restore ||
			printf '%s\n' 'Bird network step=wifi-channels-restore status=1'
		mark iwd-start
		IWD_SERVICE_STATUS=0
		bounded_command "$COMMAND_BOUND" "$SYSTEMCTL_PROGRAM" start \
			${SYSTEMD_START_OPTION:+"$SYSTEMD_START_OPTION"} iwd.service || \
			IWD_SERVICE_STATUS=$?
		printf 'Bird network step=systemctl-start-iwd status=%s\n' \
			"$IWD_SERVICE_STATUS"
		mark iwd-started
		forget_failed_logins
		NM_SERVICE_STATUS=0
		bounded_command "$COMMAND_BOUND" "$SYSTEMCTL_PROGRAM" start \
			${SYSTEMD_START_OPTION:+"$SYSTEMD_START_OPTION"} \
			NetworkManager.service || NM_SERVICE_STATUS=$?
		printf 'Bird network step=systemctl-start-networkmanager status=%s\n' \
			"$NM_SERVICE_STATUS"

		if [ "$START_MODE" = start ]; then
			for _ in $(seq 1 100); do
				NM_ACTIVE_STATUS=0
				NM_ACTIVE=$(bounded_command 0.5s "$SYSTEMCTL_PROGRAM" is-active \
					NetworkManager.service 2>/dev/null) || NM_ACTIVE_STATUS=$?
				[ "$NM_ACTIVE_STATUS" -eq 0 ] && [ "$NM_ACTIVE" = active ] && break
				"$USLEEP_PROGRAM" 50000
			done
		fi

		find_wifi_device
		NM_RADIO_STATUS=not-requested
		NM_MANAGED_STATUS=not-requested
		if [ -n "$WIFI_DEV" ]; then
			NM_RADIO_STATUS=0
			bounded_command "$COMMAND_BOUND" "$NMCLI_PROGRAM" radio wifi on || \
				NM_RADIO_STATUS=$?
			printf 'Bird network step=nmcli-radio-wifi-on status=%s\n' \
				"$NM_RADIO_STATUS"
			NM_MANAGED_STATUS=0
			bounded_command "$COMMAND_BOUND" "$NMCLI_PROGRAM" device set \
				"$WIFI_DEV" managed yes || NM_MANAGED_STATUS=$?
			printf 'Bird network step=nmcli-device-managed status=%s\n' \
				"$NM_MANAGED_STATUS"
		fi
		rest_radio
		# "off" waits 3 s for its turn and may have run past us.
		if [ "$START_MODE" = start ] && [ -e "$UNWANTED" ]; then
			BIRD_NETWORK_TURN=held "$BASH" "$0" stop force
			printf 'Bird network request readiness=offline mode=start status=69 reason=off\n'
			exit 69
		fi
		# All asked for. Waiting for the network holds nobody up.
		network_turn_over

		PROFILE=not-probed
		NM_RESCAN_STATUS=not-requested
		NM_RELOAD_STATUS=not-requested
		NM_CONNECT_STATUS=not-requested
		NM_ONLINE_STATUS=not-requested
		NETWORK_RECOVERY_STATUS=0
		if [ "$START_MODE" = start ]; then
			IWCTL_FOUND=0
			if [ -n "$WIFI_DEV" ]; then
				for _ in $(seq 1 20); do
					IWCTL_STATUS=0
					IWCTL_OUTPUT=$(bounded_command 0.5s "$IWCTL_PROGRAM" \
						device list 2>/dev/null) || IWCTL_STATUS=$?
					case "$IWCTL_OUTPUT" in
						*"$WIFI_DEV"*) IWCTL_FOUND=1; break ;;
					esac
					"$USLEEP_PROGRAM" 50000
				done
			fi
			printf 'Bird network step=iwctl-device-list found=%s\n' "$IWCTL_FOUND"
			NM_RESCAN_STATUS=1
			if [ -n "$WIFI_DEV" ]; then
				for _ in 1 2 3; do
					if bounded_command 6s "$NMCLI_PROGRAM" -w 5 \
						device wifi rescan ifname "$WIFI_DEV" 2>/dev/null; then
						NM_RESCAN_STATUS=0
						break
					fi
					"$USLEEP_PROGRAM" 500000
				done
			fi
			printf 'Bird network step=nmcli-wifi-rescan status=%s\n' \
				"$NM_RESCAN_STATUS"
			NM_RELOAD_STATUS=0
			bounded_command 2s "$NMCLI_PROGRAM" connection reload || \
				NM_RELOAD_STATUS=$?
			printf 'Bird network step=nmcli-connection-reload status=%s\n' \
				"$NM_RELOAD_STATUS"
			PROFILE_STATUS=0
			PROFILE_OUTPUT=$(bounded_command 2s "$NMCLI_PROGRAM" -t -f \
				UUID,TYPE,AUTOCONNECT connection show 2>/dev/null) || PROFILE_STATUS=$?
			PROFILE=
			PROFILE_AUTO=no
			while IFS=: read -r PROFILE_UUID PROFILE_TYPE PROFILE_AUTOCONNECT; do
				case "$PROFILE_TYPE" in
					wifi|802-11-wireless)
						[ -n "$PROFILE" ] || PROFILE=$PROFILE_UUID
						if [ "$PROFILE_AUTOCONNECT" = yes ]; then
							PROFILE=$PROFILE_UUID
							PROFILE_AUTO=yes
							break
						fi
						;;
				esac
			done <<<"$PROFILE_OUTPUT"
			NM_CONNECT_STATUS=1
			ACTIVATION=failed
			ONLINE_TIMEOUT=10
			ONLINE_BOUND=11s
			if [ "$PROFILE_STATUS" -eq 0 ] && [ -n "$PROFILE" ] && \
				[ -n "$WIFI_DEV" ]; then
				if [ "$PROFILE_AUTO" = yes ]; then
					# NM already schedules automatic profiles after discovery.
					# A second "up" aborted that transaction on boot eef8a811.
					# Observe it using the existing 30s activation budget. Prefer
					# any automatic Wi-Fi profile over an explicit fallback so
					# that the fallback cannot interrupt another saved profile.
					NM_CONNECT_STATUS=not-requested
					ACTIVATION=pending
					ONLINE_TIMEOUT=30
					ONLINE_BOUND=31s
				elif bounded_command 31s "$NMCLI_PROGRAM" \
					-w 30 connection up uuid "$PROFILE" ifname "$WIFI_DEV"; then
					NM_CONNECT_STATUS=0
					ACTIVATION=ready
				fi
			fi
			printf 'Bird network step=nmcli-connection-up status=%s profile=%s autoconnect=%s\n' \
				"$NM_CONNECT_STATUS" "${PROFILE:-missing}" "$PROFILE_AUTO"
			# With no saved Wi-Fi profile there is no association to wait for.
			# Don't mistake a live USB link for a usable PortMaster connection.
			if [ "$PROFILE_STATUS" = 0 ] && [ "$NM_RELOAD_STATUS" = 0 ] &&
				[ -z "$PROFILE" ]; then
				LINK=no-profile
			else
				wait_for_wifi
			fi
			if { [ "$ACTIVATION" != ready ] || [ "$LINK" != ready ]; } && \
				[ "$PROFILE_AUTO" = yes ] && [ "$PROFILE_STATUS" -eq 0 ] && \
				[ -n "$PROFILE" ] && [ -n "$WIFI_DEV" ]; then
				recover_automatic_wifi || NETWORK_RECOVERY_STATUS=$?
				if [ "$NETWORK_RECOVERY_STATUS" -eq 0 ]; then
					ONLINE_TIMEOUT=30
					ONLINE_BOUND=31s
					wait_for_wifi
				fi
			fi
		else
			ACTIVATION=interactive
			LINK=awaiting-user
			printf 'Bird network step=interactive-connection profile=%s link=%s\n' \
				"$PROFILE" "$LINK"
		fi

		network_unit_summary
		START_STATUS=0
		READINESS=ready
		for STEP_STATUS in "$RFKILL_SERVICE_STATUS" "$SYSTEM_SERVICES_STATUS" \
			"$RFKILL_UNBLOCK_STATUS" "$IWD_SERVICE_STATUS" "$NM_SERVICE_STATUS"; do
			[ "$STEP_STATUS" = 0 ] || START_STATUS=1
		done
		case "$NETWORK_MANAGER_STATE:$IWD_STATE" in
			active:active) ;;
			*) START_STATUS=1 ;;
		esac
		if [ -z "$WIFI_DEV" ] || [ "$NM_RADIO_STATUS" != 0 ] || \
			[ "$NM_MANAGED_STATUS" != 0 ]; then
			START_STATUS=1
		fi
		if [ "$START_MODE" = start ] && { [ "$ACTIVATION" != ready ] || \
			[ "$LINK" != ready ] || [ "$NETWORK_RECOVERY_STATUS" -ne 0 ]; }; then
			# 69 is only for a healthy stack without connectivity. nm-online
			# returns 1 when offline. A failed command, outer deadline or
			# unresolved recovery must never authorize the offline frontend.
			if [ "$START_STATUS" = 0 ] && [ "$NETWORK_RECOVERY_STATUS" = 0 ] &&
				[ "$PROFILE_STATUS" = 0 ] && [ "$NM_RELOAD_STATUS" = 0 ]; then
				case "$LINK:$NM_ONLINE_STATUS:$NM_CONNECT_STATUS" in
					no-profile:*|timeout:1:0|timeout:1:not-requested) START_STATUS=69 ;;
					*) START_STATUS=1 ;;
				esac
			else
				START_STATUS=1
			fi
		fi
		[ "$START_STATUS" -eq 0 ] || READINESS=degraded
		[ "$START_STATUS" -ne 69 ] || READINESS=offline
		printf 'Bird network request readiness=%s mode=%s profile=%s activation=%s link=%s status=%s uptime=' \
			"$READINESS" "$START_MODE" "${PROFILE:-missing}" "$ACTIVATION" \
			"$LINK" "$START_STATUS"
		cut -d ' ' -f 1 "$UPTIME_PATH"

		# The caller waits for this process before showing PortMaster. Keep
		# the private connection dump off both successful launch paths.
		if [ "$START_MODE" = start ] && [ "$READINESS" = degraded ]; then
			printf '%s\n' '--- NetworkManager connections (private raw, bounded) ---'
			raw_diagnostic_probe nmcli-connections "$NMCLI_PROGRAM" -t -f \
				NAME,TYPE,AUTOCONNECT connection show || :
			printf '%s\n' '--- Wi-Fi device (private raw, bounded) ---'
			raw_diagnostic_probe nmcli-device "$NMCLI_PROGRAM" -t -f \
				GENERAL.DEVICE,GENERAL.STATE,GENERAL.REASON,GENERAL.CONNECTION,IP4.ADDRESS,IP4.GATEWAY \
				device show || :
			printf '%s\n' '--- Wi-Fi radio and scan (private raw, bounded) ---'
			raw_diagnostic_probe rfkill "$RFKILL_PROGRAM" list wifi || :
			if [ -n "$WIFI_DEV" ]; then
				raw_diagnostic_probe nmcli-wifi-list "$NMCLI_PROGRAM" -t -f \
					IN-USE,SSID,SIGNAL,SECURITY device wifi list \
					ifname "$WIFI_DEV" || :
			fi
			printf '%s\n' '--- routes (private raw, bounded) ---'
			raw_diagnostic_probe ip-route "$IP_PROGRAM" route || :
			printf '%s\n' '--- failed activation journal (private raw, bounded) ---'
			raw_diagnostic_probe journal "$JOURNALCTL_PROGRAM" -b \
				-u iwd.service -u NetworkManager.service --no-pager -n 120 || :
			printf '%s\n' '--- failed activation kernel journal (private raw, bounded) ---'
			raw_diagnostic_probe kernel-journal "$JOURNALCTL_PROGRAM" -b \
				-k --no-pager -n 80 || :
		fi
		exit "$START_STATUS"
		;;
	stop)
		printf 'Bird network release start uptime='
		cut -d ' ' -f 1 "$UPTIME_PATH"
		# One deadline for all of it, well inside the 12 s run-content.sh allows.
		STOP_BEGAN=$SECONDS
		network_turn 3
		if [ "${2:-}" != job ]; then
			rm -f "$HELD"
		elif [ -e "$HELD" ]; then
			rm -f "${HELD%/*}/state"
			printf '%s\n' 'Bird network release kept=held'
			exit 0
		fi
		# "stop" is "I am done with it"; "stop force" takes it down.
		# What keeps Wi-Fi on is a person on the Wi-Fi page: a join, "on", or
		# leaving it while connected ("stop page"). An app, PortMaster or a job
		# never does.
		if [ "${2:-}" = page ] && [ -e "$FLAG" ] && [ ! -e "$UNWANTED" ] &&
			[ ! -e "$WANTED" ] && wifi_connected; then
			wifi_want || printf '%s\n' 'Bird network step=wifi-switch-save status=1'
			wifi_apps wifi
		fi
		if [ "${2:-}" != force ] && [ -e "$FLAG" ] &&
			{ [ -e "$WANTED" ] || { [ "${2:-}" != job ] && job_runs; }; }; then
			wifi_release_kept
			if [ "${2:-}" != page ]; then
				:
			elif wifi_connected; then
				rm -f "$RETRIED"
			elif [ -e "$WANTED" ]; then
				(
					[ -z "$TURN" ] || exec {TURN}>&-
					exec setsid "$BASH" "$0" retry-join
				) </dev/null >/dev/null 2>&1 3>&- &
			fi
			exit 0
		fi
		network_unit_summary
		find_wifi_device
		NM_DISCONNECT_STATUS=0
		if [ -n "$WIFI_DEV" ]; then
			bounded_command 2s "$NMCLI_PROGRAM" device disconnect "$WIFI_DEV" || \
				NM_DISCONNECT_STATUS=$?
		fi
		printf 'Bird network step=nmcli-device-disconnect status=%s\n' \
			"$NM_DISCONNECT_STATUS"
		RFKILL_BLOCK_STATUS=0
		bounded_command 2s "$RFKILL_PROGRAM" block wifi || \
			RFKILL_BLOCK_STATUS=$?
		printf 'Bird network step=rfkill-block status=%s\n' "$RFKILL_BLOCK_STATUS"
		NM_STOP_STATUS=0
		bounded_command 2s "$SYSTEMCTL_PROGRAM" stop --no-block \
			NetworkManager.service iwd.service systemd-resolved.service \
			systemd-timesyncd.service systemd-rfkill.service || \
			NM_STOP_STATUS=$?
		printf 'Bird network step=systemctl-stop-network-stack status=%s\n' \
			"$NM_STOP_STATUS"
		STOP_CONFIRMED=0
		CONFIRM_BEGAN=$SECONDS
		for _ in $(seq 1 10); do
			if network_stopped_confirmed; then
				STOP_CONFIRMED=1
				break
			fi
			# By the clock too: a slow answer makes a round take a second.
			[ "$((SECONDS - CONFIRM_BEGAN))" -lt 3 ] && [ "$((SECONDS - STOP_BEGAN))" -lt 8 ] || break
			"$USLEEP_PROGRAM" 50000
		done
		printf 'Bird network stop confirmation units=%s radio=%s nm=%s iwd=%s resolved=%s timesync=%s rfkill=%s unit_query=%s radio_query=%s\n' \
			"$UNITS_STOPPED" "$RADIO_STOPPED" "$NETWORK_MANAGER_STATE" \
			"$IWD_STATE" "$RESOLVED_STATE" "$TIMESYNC_STATE" \
			"$RFKILL_SERVICE_STATE" "${STOP_UNIT_QUERY_STATUS:-unknown}" \
			"${RADIO_QUERY_STATUS:-unknown}"
		iwd_copies_back || printf '%s\n' 'Bird network step=wifi-iwd-back status=1'
		if [ "$STOP_CONFIRMED" -ne 1 ]; then
			printf '%s\n' 'Bird network release unresolved request=retained'
			exit 1
		fi
		if ! rm -f "$FLAG"; then
			printf '%s\n' 'Bird network release unresolved request=retained reason=flag-remove'
			exit 1
		fi
		network_unit_summary
		printf 'Bird network release ready request=removed uptime='
		cut -d ' ' -f 1 "$UPTIME_PATH"
		# Only now: a slow card must not keep the radio on past the time
		# run-content.sh allows.
		iwd_channels_save
		;;
	off)
		# The switch. "stop" then takes everything down.
		wifi_unwant || printf '%s\n' 'Bird network step=wifi-switch-save status=1'
		rm -f "$RETRIED"
		wifi_apps stop wifi
		exec "$BASH" "$0" stop force
		;;
	keeper-watch)
		# Sleeps until the keeper lets its watch lock go, however it ended. A
		# keeper that ended well has taken everything down by then. Never the
		# "keeper" lock: held even briefly, no new keeper would be started.
		mkdir -p -m 700 "${HELD%/*}" && flock "${HELD%/*}/watch" true || exit 1
		"$USLEEP_PROGRAM" 2000000
		# In a turn of its own: the killed keeper's start may still be at work,
		# and a new keeper's could begin between the look and the stop.
		network_turn 60
		# Another keeper has its own watcher.
		flock -n "${HELD%/*}/watch" true && [ -e "$FLAG" ] || exit 0
		printf '%s\n' 'Bird network step=keeper-gone'
		BIRD_NETWORK_TURN=held "$BASH" "$0" stop job
		;;
	retry-join)
		# Behind the menu: the same wait as after a start, then at most one
		# new start of NetworkManager.
		wifi_settle_kept wifi_retry_join
		exit $?
		;;
	want)
		# The switch alone, for an app's "Turn on": the app brings Wi-Fi up.
		wifi_want
		exit $?
		;;
	on)
		wifi_want || exit 1
		wifi_start
		exit $?
		;;
	wifi-stop-join)
		: >"$JOIN_STOP" || exit 1
		find_wifi_device
		# Only a login under way is cut. Connected means the join has not left
		# the old network yet, or has just arrived, which it sees itself.
		[ -z "$WIFI_DEV" ] || wifi_connected || bounded_command 4s "$NMCLI_PROGRAM" \
			device disconnect "$WIFI_DEV" >/dev/null 2>&1 || :
		printf 'Bird network wifi-stop-join\n'
		exit 0
		;;
	wifi-connect)
		printf 'Bird network wifi-connect start uptime='
		cut -d ' ' -f 1 "$UPTIME_PATH"
		wifi_connect "${2:-}"
		exit $?
		;;
	chip)
		# bird-bluetooth, before it loads its driver on a chip that is not there.
		network_turn
		recover_wifi_chip
		exit $?
		;;
	wifi-scan)
		printf 'Bird network wifi-scan start uptime='
		cut -d ' ' -f 1 "$UPTIME_PATH"
		wifi_scan
		exit $?
		;;
	wifi-start)
		printf 'Bird network wifi-start start uptime='
		cut -d ' ' -f 1 "$UPTIME_PATH"
		# From the Wi-Fi page: what it did before this.
		[ -z "${3:-}" ] || printf 'Bird network page %s\n' "$3"
		wifi_start "${2:-}"
		exit $?
		;;
	wifi-join)
		printf 'Bird network wifi-join start uptime='
		cut -d ' ' -f 1 "$UPTIME_PATH"
		wifi_join "${2:-}" "${3:-}" "${4:-}"
		exit $?
		;;
	wifi-saved)
		wifi_saved
		exit $?
		;;
	wifi-forget)
		wifi_forget "${2:-}"
		exit $?
		;;
	*)
		printf 'usage: %s {start|start-interactive|stop [force|page|job]|on|want|off|wifi-connect SSID_HEX|wifi-scan|wifi-start [picked]|wifi-join SSID_HEX open|psk|sae [hidden]|wifi-stop-join|wifi-saved|wifi-forget SSID_HEX|chip}\n' "$0" >&2
		exit 2
		;;
esac
