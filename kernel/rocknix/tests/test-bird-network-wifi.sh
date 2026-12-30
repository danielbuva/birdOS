#!/bin/bash
# Tools > Wi-Fi in bird-network.sh: list nearby networks, then join one and
# keep its profile for PortMaster (docs/WIFI.md). Host fixtures only.
set -eu
[ "${BASH_VERSINFO[0]}" -ge 4 ] || { echo "SKIP: needs bash 4 or newer"; exit 77; }

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
SCRIPT=$ROOT/kernel/rocknix/stock-root/bird-network.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-network-wifi.XXXXXX")
trap '[ -n "${KEEP:-}" ] || rm -rf "$TMP"' EXIT INT TERM HUP
TIMEOUT_PROGRAM=$(command -v timeout || command -v gtimeout)

mkdir -p "$TMP/bin"
printf '%s\n' '#!/bin/bash' 'printf "%s\n" "$*" >>"$BIRD_WIFI_TEST_STATE/scope"' >"$TMP/bin/scope"
chmod +x "$TMP/bin/scope"
cat >"$TMP/bin/systemctl" <<'EOF'
#!/bin/bash
printf '%s\n' "$*" >>"$BIRD_WIFI_TEST_STATE/systemctl"
# Hold a script at its "start" or "stop" of NetworkManager, while the file says.
hold=$BIRD_WIFI_TEST_STATE/hold
if [ -f "$hold" ] && [ "$1" = "$(cat "$hold")" ]; then
	case "$*" in *NetworkManager*)
		: >"$BIRD_WIFI_TEST_STATE/held"
		while [ -f "$hold" ]; do sleep 0.02; done ;;
	esac
fi
case "$*" in
	'stop NetworkManager.service') : >"$BIRD_WIFI_TEST_STATE/nm-stopped" ;;
	start*NetworkManager.service) rm -f "$BIRD_WIFI_TEST_STATE/nm-stopped" ;;
esac
case "$1" in
	is-active)
		# The one unit that a recovery asks about on its own, once stopped.
		[ "$*" != 'is-active NetworkManager.service' ] || [ ! -e "$BIRD_WIFI_TEST_STATE/nm-stopped" ] ||
			{ echo inactive; exit 3; }
		shift
		for unit; do
			case "$unit" in --*|-q) continue ;; esac
			if [ "$BIRD_WIFI_TEST_MODE" = nm-down ]; then echo inactive; else echo active; fi
		done
		[ "$BIRD_WIFI_TEST_MODE" != nm-down ]
		;;
	*) exit 0 ;;
esac
EOF
cat >"$TMP/bin/nmcli" <<'EOF'
#!/bin/bash
STATE=$BIRD_WIFI_TEST_STATE
printf '%s\n' "$*" >>"$STATE/nmcli"
case "$*" in
	'radio wifi on'|'device set wlan0 managed yes'|'device set wlan0 autoconnect no managed yes') exit 0 ;;
	'-w 5 device wifi rescan ifname wlan0') exit 0 ;;
	'-t -f SSID-HEX device wifi list ifname wlan0 --rescan no')
		[ ! -e "$STATE/visible" ] || cat "$STATE/visible"
		;;
	'-t -f IN-USE,SIGNAL,SECURITY,SSID-HEX device wifi list ifname wlan0 --rescan no')
		# As on the handheld: nothing to list until the scan has ended.
		[ "$BIRD_WIFI_TEST_MODE" = no-scan ] || [ -e "$STATE/scan-ended" ] || exit 0
		cat "$STATE/scan"
		;;
	'device set wlan0 autoconnect no') : >"$STATE/autoconnect-off" ;;
	'connection load '*)
		[ -f "$3" ] || exit 10
		cp "$3" "$STATE/loaded"
		# As NetworkManager does: a copy for IWD. IWD takes a hidden
		# network it has one of for known and never looks for it.
		! grep -Fxq 'hidden=true' "$3" || { mkdir -p "$BIRD_IWD_STATE_DIR"; : >"$BIRD_IWD_STATE_DIR/Hi.psk"; }
		;;
	'-w 30 connection up uuid '*' ifname wlan0')
		# IWD would use its own copy and never look at the new password.
		[ -z "$(ls -A "$BIRD_IWD_STATE_DIR" 2>/dev/null)" ] || printf 'iwd copy\n' >>"$STATE/ups-with-copy"
		# A login under way has left the network from before.
		case "$BIRD_WIFI_TEST_MODE" in join-fail|gone) rm -f "$STATE/active"; exit 4 ;; esac
		# As on the handheld: a profile that also connects by itself is
		# cancelled by this "up", and the join fails.
		[ -e "$STATE/autoconnect-off" ] || exit 4
		printf 'up\n' >>"$STATE/ups"
		[ "$BIRD_WIFI_TEST_MODE" != join-quick-fail ] || [ "$(wc -l <"$STATE/ups")" -ge 2 ] || exit 4
		printf '%s\n' "$6" >"$STATE/active"
		;;
	'-g GENERAL.STATE device show wlan0')
		if [ -s "$STATE/active" ]; then echo '100 (connected)'; else echo '30 (disconnected)'; fi
		;;
	'-g GENERAL.STATE,GENERAL.CON-UUID device show wlan0')
		if [ -s "$STATE/active" ]; then
			if [ -e "$STATE/connecting" ]; then echo '70 (connecting)'; else echo '100 (connected)'; fi
			cat "$STATE/active"
		else
			printf '%s\n' '30 (disconnected)' ''
		fi
		;;
	'device disconnect wlan0') rm -f "$STATE/active" ;;
	'-w 0 connection up uuid '*' ifname wlan0')
		printf '%s\n' "$6" >>"$STATE/went-back"
		printf '%s\n' "$6" >"$STATE/active"
		;;
	'connection delete uuid '*)
		printf '%s\n' "$4" >>"$STATE/deleted"
		;;
	-t\ -f\ UUID,TYPE,AUTOCONNECT\ connection\ show) exit 0 ;;
	*) exit 0 ;;
esac
EOF
cat >"$TMP/bin/iwctl" <<'EOF'
#!/bin/bash
# The scan starts a few looks after it was asked for, then takes some more.
STATE=$BIRD_WIFI_TEST_STATE
case "$*" in
	'station wlan0 show')
		printf 'look\n' >>"$STATE/looks"
		looks=$(wc -l <"$STATE/looks")
		scanning=no
		if [ "$BIRD_WIFI_TEST_MODE" != no-scan ]; then
			[ "$looks" -le 3 ] || scanning=yes
			[ "$looks" -le 6 ] || { scanning=no; : >"$STATE/scan-ended"; }
		fi
		printf '            Scanning              %s   \n' "$scanning"
		;;
	*) printf '%s\n' '  wlan0  station' ;;
esac
EOF
cat >"$TMP/bin/rfkill" <<'EOF'
#!/bin/sh
exit 0
EOF
cat >"$TMP/bin/sync" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >>"$BIRD_WIFI_TEST_STATE/sync"
EOF
# A chip that answers only when its controller is bound again: the card and
# wlan0 appear then, if the case says the chip answers.
cat >"$TMP/bin/usleep" <<'EOF'
#!/bin/sh
case_dir=${BIRD_WIFI_TEST_STATE%/state}
[ -e "$case_dir/state/chip-answers" ] && [ -s "$case_dir/mmc-driver/bind" ] || exit 0
mkdir -p "$case_dir/sdio/devices/mmc2:0001:1" "$case_dir/sys-net/wlan0"
EOF
chmod 0755 "$TMP/bin"/*

# run CASE MODE EXPECTED_STATUS ARGS... (stdin passes through). A network being
# joined is in range unless the mode is "gone".
run() {
	CASE=$TMP/$1
	MODE=$2
	EXPECTED=$3
	shift 3
	mkdir -p "$CASE/state" "$CASE/sys-net" "$CASE/conn"
	[ "$MODE" = no-device ] || mkdir -p "$CASE/sys-net/wlan0"
	printf '1.00 0.00\n' >"$CASE/uptime"
	[ -e "$CASE/state/scan" ] || : >"$CASE/state/scan"
	if [ "${1:-}" = wifi-join ] && [ "$MODE" != gone ]; then
		printf '%s\n' "$2" >"$CASE/state/visible"
	fi
	[ -e "$CASE/uuid" ] || printf '%s\n' 0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e >"$CASE/uuid"
	STATUS=0
	"$TIMEOUT_PROGRAM" 20s env \
		BIRD_WIFI_TEST_MODE="$MODE" BIRD_WIFI_TEST_STATE="$CASE/state" \
		BIRD_NETWORK_FLAG="$CASE/network-request" \
		BIRD_NETWORK_LOG="$CASE/network.log" \
		BIRD_NM_POLICY_DIR="$CASE/nm-conf.d" \
		BIRD_NM_CONNECTIONS_DIR="$CASE/conn" \
		BIRD_UUID_PATH="$CASE/uuid" \
		BIRD_IWD_STATE_DIR="$CASE/iwd" BIRD_IWD_ASIDE_DIR="$CASE/aside" \
		BIRD_UPTIME_PATH="$CASE/uptime" \
		BIRD_WIFI_WANTED="$CASE/wifi-on" \
		BIRD_SYS_CLASS_NET="$CASE/sys-net" \
		BIRD_IPV6_PATH=/dev/null \
		BIRD_SDIO_BUS="$CASE/sdio" \
		BIRD_MMC_DRIVER="$CASE/mmc-driver" \
		BIRD_TIMEOUT_PROGRAM="$TIMEOUT_PROGRAM" \
		BIRD_SYSTEMCTL_PROGRAM="$TMP/bin/systemctl" \
		BIRD_NMCLI_PROGRAM="$TMP/bin/nmcli" \
		BIRD_NM_ONLINE_PROGRAM=/bin/false \
		BIRD_IWCTL_PROGRAM="$TMP/bin/iwctl" \
		BIRD_RFKILL_PROGRAM="$TMP/bin/rfkill" \
		BIRD_SYNC_PROGRAM="$TMP/bin/sync" \
		BIRD_NM_TIMESTAMPS="$CASE/timestamps" \
		BIRD_LS_PROGRAM=/bin/ls BIRD_HEAD_PROGRAM=head \
		BIRD_USLEEP_PROGRAM="$TMP/bin/usleep" \
		BIRD_SCOPE_PROGRAM="$TMP/bin/scope" \
		"$BASH" "$SCRIPT" "$@" >"$CASE/out" || STATUS=$?
	if [ "$STATUS" -ne "$EXPECTED" ]; then
		printf 'case %s: status %s, expected %s\n' "${CASE##*/}" "$STATUS" "$EXPECTED" >&2
		cat "$CASE/network.log" >&2
		exit 1
	fi
}

fail() {
	printf 'bird-network wifi: %s\n' "$1" >&2
	exit 1
}

hex() { printf '%s' "$1" | od -An -tx1 -v | tr -d ' \n' | tr a-f A-F; }

# Scan: strongest entry per name, connected one first, hidden and enterprise
# networks handled, nothing else in the answer.
mkdir -p "$TMP/scan/state"
{
	printf ' :40:WPA2:%s\n' "$(hex Home)"
	printf ' :71:WPA2:%s\n' "$(hex Home)"
	printf '*:52:WPA1 WPA2:%s\n' "$(hex Cafe)"
	printf ' :90::%s\n' "$(hex 'Free Wi:Fi')"
	printf ' :80:WPA3:%s\n' "$(hex Sae)"
	printf ' :85:WPA2 WPA3:%s\n' "$(hex Mixed)"
	printf ' :60:WPA2 802.1X:%s\n' "$(hex Office)"
	printf ' :99:WPA2:\n'
	printf ' :70:WEP:%s\n' "$(hex Old)"
	printf ' :bad:WPA2:%s\n' "$(hex Bogus)"
} >"$TMP/scan/state/scan"
run scan ready 0 wifi-scan
expected=$(printf '1\t52\tpsk\t%s\n0\t90\topen\t%s\n0\t85\tpsk\t%s\n0\t80\tsae\t%s\n0\t71\tpsk\t%s\n0\t70\tother\t%s\n0\t60\tother\t%s' \
	"$(hex Cafe)" "$(hex 'Free Wi:Fi')" "$(hex Mixed)" "$(hex Sae)" "$(hex Home)" "$(hex Old)" "$(hex Office)")
[ "$(cat "$TMP/scan/out")" = "$expected" ] || {
	cat "$TMP/scan/out" >&2
	fail 'scan answer'
}
[ -e "$TMP/scan/network-request" ] || fail 'scan must hold the network request'
grep -Fq 'radio wifi on' "$TMP/scan/state/nmcli" || fail 'scan turns the radio on'
grep -Fq 'result=listed networks=7' "$TMP/scan/network.log" || fail 'scan log'
for name in Home Cafe Free Office; do
	! grep -Fq "$name" "$TMP/scan/network.log" || fail 'network names stay out of the log'
done

grep -Fq 'step=wifi-scan-wait result=finished' "$TMP/scan/network.log" || fail 'scan waits for the end'

# A scan that never shows is not waited for forever; what is known is listed.
mkdir -p "$TMP/scan-unseen/state"
printf ' :40:WPA2:%s\n' "$(hex Home)" >"$TMP/scan-unseen/state/scan"
run scan-unseen no-scan 0 wifi-scan
[ "$(cat "$TMP/scan-unseen/out")" = "$(printf '0\t40\tpsk\t%s' "$(hex Home)")" ] || fail 'unseen scan answer'
grep -Fq 'step=wifi-scan-wait result=not-started' "$TMP/scan-unseen/network.log" || fail 'unseen scan gives up'

# No NetworkManager and no radio are different answers, and print nothing.
run scan-nm-down nm-down 1 wifi-scan
[ ! -s "$TMP/scan-nm-down/out" ] || fail 'failed scan prints nothing'
run scan-no-device no-device 69 wifi-scan
[ ! -s "$TMP/scan-no-device/out" ] || fail 'no radio prints nothing'

# Join with a password that needs escaping. The profile is private, loaded,
# connected, synced and reported.
PASSWORD=' p@ss\word;#= end '
printf '%s\n' "$PASSWORD" | run join ready 0 wifi-join "$(hex 'Hi ;\')" psk
PROFILE=$TMP/join/conn/bird-wifi-0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e.nmconnection
[ -f "$PROFILE" ] || fail 'profile written'
[ "$(cat "$TMP/join/out")" = connected ] || fail 'join answer'
[ "$(stat -c %a "$PROFILE" 2>/dev/null || stat -f %Lp "$PROFILE")" = 600 ] || fail 'profile mode 0600'
grep -Fxq 'ssid=72;105;32;59;92;' "$PROFILE" || fail 'ssid as bytes'
grep -Fxq 'key-mgmt=wpa-psk' "$PROFILE" || fail 'wpa-psk'
grep -Fxq 'psk=\sp@ss\\word;#= end ' "$PROFILE" || fail 'psk escaped like NetworkManager'
grep -Fxq 'autoconnect=true' "$PROFILE" || fail 'PortMaster reuses it automatically'
cmp -s "$PROFILE" "$TMP/join/state/loaded" || fail 'profile loaded'
grep -Fq "$PROFILE" "$TMP/join/state/sync" || fail 'profile synced'
! grep -Fq 'p@ss' "$TMP/join/network.log" || fail 'password stays out of the log'
! ls -A "$TMP/join/conn" | grep -q '^\.' || fail 'no temporary file left'

# NetworkManager itself reads the profile the way we meant it.
if command -v nmcli >/dev/null 2>&1 && nmcli --offline connection modify connection.id x \
	<"$PROFILE" >"$TMP/nm-ours" 2>/dev/null; then
	nmcli --offline connection modify wifi.ssid 'Hi ;\' wifi-sec.psk "$PASSWORD" \
		connection.id x <"$PROFILE" >"$TMP/nm-theirs"
	cmp -s "$TMP/nm-ours" "$TMP/nm-theirs" || {
		diff "$TMP/nm-ours" "$TMP/nm-theirs" >&2 || :
		fail 'NetworkManager reads another name or password'
	}
	printf '%s\n' 'ok - NetworkManager parses the profile'
else
	printf '%s\n' 'skip - nmcli --offline is not on this host'
fi

# A failed join removes its own profile and keeps the older one.
mkdir -p "$TMP/join-fail/conn"
OLD=$TMP/join-fail/conn/bird-wifi-11111111-2222-4333-8444-555555555555.nmconnection
printf '%s\n' '[connection]' 'uuid=11111111-2222-4333-8444-555555555555' '[wifi]' 'ssid=72;105;' >"$OLD"
printf '%s\n' 'wrongpass' | run join-fail join-fail 1 wifi-join "$(hex Hi)" psk
[ -f "$OLD" ] || fail 'failed join keeps the network that worked'
[ ! -e "$TMP/join-fail/conn/bird-wifi-0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e.nmconnection" ] || \
	fail 'failed profile removed'
grep -Fxq 0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e "$TMP/join-fail/state/deleted" || fail 'failed profile unloaded'
[ ! -s "$TMP/join-fail/out" ] || fail 'failed join prints nothing'

# IWD's copy of an older password steps aside while the new one is tried, and
# stop brings it back only when the new one failed. Other networks' copies
# always come back. Names are plain or "=" and hex.
for name in Hi 'Hi ;\'; do
	case "$name" in Hi) copy=Hi.psk ;; *) copy="=$(hex "$name" | tr A-F a-f).psk" ;; esac
	for mode in join-fail ready; do
		dir=aside-$mode-$(hex "$name")
		mkdir -p "$TMP/$dir/iwd"
		printf 'old\n' >"$TMP/$dir/iwd/$copy"
		printf 'other\n' >"$TMP/$dir/iwd/Other.psk"
		run "$dir" "$mode" 0 wifi-start picked
		[ -z "$(ls -A "$TMP/$dir/iwd")" ] || fail 'a pick moves every copy aside'
		if [ "$mode" = ready ]; then want=0; else want=1; fi
		printf '%s\n' 'newpassword' | run "$dir" "$mode" "$want" wifi-join "$(hex "$name")" psk
		[ ! -e "$TMP/$dir/state/ups-with-copy" ] || fail "IWD's copy in the way: $dir"
		# A join switches Wi-Fi on, and then "stop" leaves it up. Without one the
		# fake services never report a stop, so that ends unresolved.
		if [ "$mode" = ready ]; then want=0; else want=1; fi
		run "$dir" "$mode" "$want" stop
		[ ! -e "$TMP/$dir/aside" ] || fail "copy left aside: $dir"
		grep -Fxq other "$TMP/$dir/iwd/Other.psk" || fail 'another copy is back'
		if [ "$mode" = ready ]; then
			[ ! -e "$TMP/$dir/iwd/$copy" ] || fail 'the old copy is gone after a join'
		else
			grep -Fxq old "$TMP/$dir/iwd/$copy" || fail 'the old copy is back after a failure'
		fi
	done
done

# The channels IWD learned stay over a restart: saved networks only, and no
# password. IWD gets an empty file for each, so that it keeps them.
C=$TMP/channels
mkdir -p "$C/iwd" "$C/conn"
: >"$C/wifi-on"
printf '%s\n' '[wifi]' 'ssid=72;105;' >"$C/conn/bird-wifi-1.nmconnection"
printf '%s\n' '[aaaa]' "name=$C/iwd/Hi.psk" 'list=2412 5180' '' \
	'[bbbb]' "name=$C/iwd/Other.psk" 'list=2437' >"$C/iwd/.known_network.freq"
printf 'Passphrase=secret\n' >"$C/iwd/Hi.psk"
run channels ready 0 wifi-start
run channels ready 0 stop
[ "$(cat "$C/bird-wifi-channels")" = "$(printf '%s\n' '[aaaa]' "name=$C/iwd/Hi.psk" 'list=2412 5180')" ] ||
	fail 'the card keeps the channels of saved networks only'
rm -rf "$C/iwd"
run channels ready 0 wifi-start
[ -f "$C/iwd/Hi.psk" ] && [ ! -s "$C/iwd/Hi.psk" ] || fail 'IWD gets an empty file for a saved network'
grep -Fxq 'list=2412 5180' "$C/iwd/.known_network.freq" || fail 'IWD gets the channels back'
# Forgetting takes the name off the card too.
run channels ready 0 wifi-forget "$(hex Hi)"
[ ! -e "$C/bird-wifi-channels" ] && [ ! -e "$C/iwd/Hi.psk" ] || fail 'a forgotten network is gone'
# An open network's file says that IWD must not join it by itself.
rm -rf "$C/iwd"
printf '%s\n' '[wifi]' 'ssid=72;105;' >"$C/conn/bird-wifi-1.nmconnection"
printf '%s\n' '[cccc]' "name=$C/iwd/Hi.open" 'list=2412' >"$C/bird-wifi-channels"
run channels ready 0 wifi-start
[ "$(cat "$C/iwd/Hi.open")" = "$(printf '[Settings]\nAutoConnect=false')" ] ||
	fail 'IWD would join an open network before NetworkManager is up'
# A file cut short or ruined never stops Wi-Fi from starting.
rm -rf "$C/iwd"
printf '[aaaa]\nname=/etc/x\0\377garbage' >"$C/bird-wifi-channels"
run channels ready 0 wifi-start
[ -z "$(ls "$C/iwd")" ] || fail 'a ruined file makes no network'

# Without a wifi-start before it, a join moves only its own network's copy.
mkdir -p "$TMP/aside-one/iwd"
printf 'old\n' >"$TMP/aside-one/iwd/Hi.psk"
printf 'other\n' >"$TMP/aside-one/iwd/Other.psk"
printf '%s\n' 'newpassword' | run aside-one join-fail 1 wifi-join "$(hex Hi)" psk
[ "$(ls "$TMP/aside-one/iwd")" = Other.psk ] || fail 'only the joined copy steps aside'

# wifi-start brings the services up and prints nothing.
run start-only ready 0 wifi-start
[ ! -s "$TMP/start-only/out" ] || fail 'wifi-start prints nothing'
grep -Fxq 'device set wlan0 managed yes' "$TMP/start-only/state/nmcli" || fail 'a saved network may connect'
run start-picked ready 0 wifi-start picked
grep -Fxq 'device set wlan0 autoconnect no managed yes' "$TMP/start-picked/state/nmcli" || \
	fail 'a picked network comes first'
[ -e "$TMP/start-only/network-request" ] || fail 'wifi-start holds the network request'

# Picking another network while on one leaves it alone: nothing is held back
# until a join, so canceling at the password keeps the connection.
mkdir -p "$TMP/pick-on/state" "$TMP/pick-on/iwd"
printf '%s\n' old-uuid >"$TMP/pick-on/state/active"
printf 'old\n' >"$TMP/pick-on/iwd/Home.psk"
: >"$TMP/pick-on/network-request"
run pick-on ready 0 wifi-start picked
[ -f "$TMP/pick-on/iwd/Home.psk" ] || fail 'a pick moved the connected copy aside'
! grep -q 'autoconnect no\|disconnect' "$TMP/pick-on/state/nmcli" || fail 'a pick held back the connection'

# A join or a connect that fails goes back to the network from before, and so
# does one that B stopped after it had left. One that works does not.
for case in back-join back-connect; do
	mkdir -p "$TMP/$case/state" "$TMP/$case/conn"
	printf '%s\n' old-uuid >"$TMP/$case/state/active"
done
printf '%s\n' 'wrongpass' | run back-join join-fail 1 wifi-join "$(hex Hi)" psk
[ "$(cat "$TMP/back-join/state/went-back")" = old-uuid ] || fail 'a failed join goes back'
printf '%s\n' '[connection]' 'uuid=other-uuid' '[wifi]' 'ssid=79;116;104;101;114;' \
	>"$TMP/back-connect/conn/bird-wifi-1.nmconnection"
hex Other >"$TMP/back-connect/state/visible"
run back-connect join-fail 1 wifi-connect "$(hex Other)" </dev/null
[ "$(tail -n 1 "$TMP/back-connect/state/went-back")" = old-uuid ] || fail 'a failed connect goes back'
[ ! -e "$TMP/join/state/went-back" ] || fail 'a join that worked went back'

# The same while it is still on its way back from the try before.
mkdir -p "$TMP/back-again/state"
printf '%s\n' old-uuid >"$TMP/back-again/state/active"
: >"$TMP/back-again/state/connecting"
printf '%s\n' 'wrongpass' | run back-again join-fail 1 wifi-join "$(hex Hi)" psk
[ "$(cat "$TMP/back-again/state/went-back")" = old-uuid ] || fail 'a second failed join goes back'
# Still on its way and not left: it is not asked for twice.
mkdir -p "$TMP/on-way/state"
printf '%s\n' old-uuid >"$TMP/on-way/state/active"
: >"$TMP/on-way/state/connecting"
: >"$TMP/on-way/wifi-join-stop"
printf '%s\n' 'rightpass' | run on-way ready 1 wifi-join "$(hex Hi)" psk
[ ! -e "$TMP/on-way/state/went-back" ] || fail 'a network on its way was asked for again'

# B before the join has left the old network does not cut it.
mkdir -p "$TMP/stop-early/state"
printf '%s\n' old-uuid >"$TMP/stop-early/state/active"
run stop-early ready 0 wifi-stop-join </dev/null
! grep -q disconnect "$TMP/stop-early/state/nmcli" || fail 'B cut the old network'
printf '%s\n' 'rightpass' | run stop-early ready 1 wifi-join "$(hex Hi)" psk
! grep -q disconnect "$TMP/stop-early/state/nmcli" || fail 'a stopped join cut the old network'

# One quick failure is not the password's: the join asks again by itself.
printf '%s\n' 'rightpass' | run join-quick-fail join-quick-fail 0 wifi-join "$(hex Hi)" psk
[ "$(cat "$TMP/join-quick-fail/out")" = connected ] || fail 'quick failure retried'
[ "$(wc -l <"$TMP/join-quick-fail/state/ups")" -eq 2 ] || fail 'retried once'

# A successful join replaces only older birdOS profiles for the same name.
mkdir -p "$TMP/replace/conn"
SAME=$TMP/replace/conn/bird-wifi-11111111-2222-4333-8444-555555555555.nmconnection
OTHER=$TMP/replace/conn/bird-wifi-66666666-7777-4888-8999-aaaaaaaaaaaa.nmconnection
MINE=$TMP/replace/conn/home.nmconnection
printf '%s\n' '[connection]' 'uuid=11111111-2222-4333-8444-555555555555' '[wifi]' 'ssid=72;105;' >"$SAME"
printf '%s\n' '[connection]' 'uuid=66666666-7777-4888-8999-aaaaaaaaaaaa' '[wifi]' 'ssid=72;106;' >"$OTHER"
printf '%s\n' '[wifi]' 'ssid=72;105;' >"$MINE"
run replace ready 0 wifi-join "$(hex Hi)" open </dev/null
[ ! -e "$SAME" ] || fail 'older profile for the same name replaced'
[ -f "$OTHER" ] && [ -f "$MINE" ] || fail 'other profiles untouched'
grep -Fxq 11111111-2222-4333-8444-555555555555 "$TMP/replace/state/deleted" || fail 'older profile unloaded'
! grep -Fq '[wifi-security]' "$TMP/replace/conn/bird-wifi-0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e.nmconnection" || \
	fail 'open network has no security section'

# WPA3 alone is written as wpa-psk too: NetworkManager fails "sae" with iwd.
printf '%s\n' 'sae-password' | run sae ready 0 wifi-join "$(hex Sae)" sae
grep -Fxq 'key-mgmt=wpa-psk' "$TMP/sae/conn/bird-wifi-0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e.nmconnection" || fail 'sae'
printf '%s\n' 'sevench' | run sae-short ready 2 wifi-join "$(hex Sae)" sae

# A network that went away is not a wrong password.
printf '%s\n' 'rightpass' | run gone gone 70 wifi-join "$(hex Hi)" psk
: # gone never connects
[ -z "$(ls -A "$TMP/gone/conn")" ] || fail 'a network out of range leaves no profile'


# Refused before anything is written.
for input in 'short:psk' "$(printf 'tab\there!'):psk" ':sae' \
	"$(printf '%065d' 0):psk" "$(printf '%064d' 0 | tr 0 g):psk"; do
	printf '%s\n' "${input%:*}" | run refused ready 2 wifi-join "$(hex Hi)" "${input##*:}"
	[ -z "$(ls -A "$TMP/refused/conn")" ] || fail "refused password wrote a profile: ${input##*:}"
done
printf '%s\n' "$(printf '%064d' 7)" | run hex64 ready 0 wifi-join "$(hex Hi)" psk
run bad-ssid ready 2 wifi-join 'Z1' open </dev/null
run bad-kind ready 2 wifi-join "$(hex Hi)" wep </dev/null
run join-no-device no-device 69 wifi-join "$(hex Hi)" open </dev/null

# A hidden network: said so in the profile, and not waited for in the list.
printf '%s\n' 'rightpass' | run hidden ready 0 wifi-join "$(hex Hi)" psk hidden
grep -Fq 'result=connected' "$TMP/hidden/network.log" || fail 'hidden joins'
grep -Fxq 'hidden=true' "$TMP/hidden/conn/bird-wifi-0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e.nmconnection" || fail 'hidden profile'
! grep -Fq hidden "$PROFILE" || fail 'a visible one is not marked hidden'
run bad-hidden ready 2 wifi-join "$(hex Hi)" open maybe </dev/null

# Saved names come from the files alone. Forgetting takes our profile and
# IWD's copy, and nothing else, with and without the services.
for up in no yes; do
	dir=$TMP/forget-$up
	mkdir -p "$dir/conn" "$dir/iwd" "$dir/aside"
	run "forget-$up" ready 0 wifi-saved
	[ ! -s "$dir/out" ] || fail 'nothing saved'
	printf '%s\n' '[connection]' 'uuid=11111111-2222-4333-8444-555555555555' '[wifi]' 'ssid=72;105;' >"$dir/conn/bird-wifi-1.nmconnection"
	printf '%s\n' '[wifi]' 'ssid=0;255;59;' >"$dir/conn/bird-wifi-2.nmconnection"
	printf '%s\n' '[wifi]' 'ssid=72;999;' >"$dir/conn/bird-wifi-3.nmconnection"
	printf '%s\n' '[wifi]' 'ssid=72;105;' >"$dir/conn/home.nmconnection"
	printf 'x\n' | tee "$dir/iwd/Hi.psk" "$dir/aside/Hi.psk" >"$dir/iwd/Other.psk"
	run "forget-$up" ready 0 wifi-saved
	[ "$(cat "$dir/out")" = "$(printf '0\t0\tpsk\t4869\n0\t0\tpsk\t00FF3B')" ] || fail 'saved names'
	[ "$up" = no ] || : >"$dir/network-request"
	run "forget-$up" ready 0 wifi-forget 4869
	[ "$(ls "$dir/conn" | tr '\n' ' ')" = 'bird-wifi-2.nmconnection bird-wifi-3.nmconnection home.nmconnection ' ] || fail 'forgot one'
	[ "$(ls "$dir/iwd")" = Other.psk ] && [ -z "$(ls -A "$dir/aside")" ] || fail "IWD's copy is gone too"
	if [ "$up" = yes ]; then
		grep -Fxq 11111111-2222-4333-8444-555555555555 "$dir/state/deleted" || fail 'forgotten profile unloaded'
	else
		[ ! -e "$dir/state/nmcli" ] || fail 'forgetting starts no service'
	fi
done
run forget-bad ready 2 wifi-forget 'x*'

# A radio that did not answer at start: its controller, which has nothing else,
# is bound again. Never while the card is there.
mkdir -p "$TMP/chip-there/mmc-driver/4021000.mmc" "$TMP/chip-there/sdio/devices/mmc2:0001:1"
run chip-there ready 0 chip
[ ! -e "$TMP/chip-there/mmc-driver/unbind" ] && [ ! -e "$TMP/chip-there/mmc-driver/bind" ] &&
	[ ! -e "$TMP/chip-there/wifi-chip.log" ] || fail 'a chip that is there is left alone'
mkdir -p "$TMP/chip-late/mmc-driver/4021000.mmc" "$TMP/chip-late/state"
: >"$TMP/chip-late/state/chip-answers"
run chip-late no-device 0 chip
[ "$(cat "$TMP/chip-late/mmc-driver/unbind")" = 4021000.mmc ] &&
	[ "$(cat "$TMP/chip-late/mmc-driver/bind")" = 4021000.mmc ] || fail 'the controller is bound again'
grep -q 'chip-rescan found=1 wlan0=1 at=' "$TMP/chip-late/wifi-chip.log" || fail 'a late chip is noted'
mkdir -p "$TMP/chip-gone/mmc-driver/4021000.mmc"
run chip-gone no-device 1 chip
grep -q 'chip-rescan found=0 wlan0=0 at=' "$TMP/chip-gone/wifi-chip.log" || fail 'a missing chip is noted'
# Without a chip the screen gets "no radio".
mkdir -p "$TMP/scan-no-chip/mmc-driver/4021000.mmc"
run scan-no-chip no-device 69 wifi-scan
[ ! -s "$TMP/scan-no-chip/out" ] || fail 'no chip prints nothing'

# The switch: a join turns it on. While on, "stop" only lets go, and Wi-Fi
# connects by itself again. A failed join turns nothing on.
printf '%s\n' 'rightpass' | run switch ready 0 wifi-join "$(hex Hi)" psk
[ -e "$TMP/switch/wifi-on" ] || fail 'a join switches Wi-Fi on'
[ ! -e "$TMP/join-fail/wifi-on" ] || fail 'a failed join switches nothing on'
: >"$TMP/switch/network-request" # the screen brought the services up
: >"$TMP/switch/state/nmcli"
run switch ready 0 stop
[ -e "$TMP/switch/network-request" ] || fail 'a kept network holds its request'
grep -Fxq 'device set wlan0 autoconnect yes' "$TMP/switch/state/nmcli" || fail 'reconnects by itself again'
! grep -q 'disconnect\|radio wifi off' "$TMP/switch/state/nmcli" || fail 'a kept network is not cut'
# Whoever asks for the network while it is connected does not wait.
printf '%s\n' 0d4c9a5e-7b1f-4c2a-9e3d-5f6a7b8c9d0e >"$TMP/switch/state/active"
: >"$TMP/switch/state/nmcli"
run switch ready 0 start
grep -q 'already=connected' "$TMP/switch/network.log" || fail 'connected means done'
! grep -q 'rescan\|connection' "$TMP/switch/state/nmcli" || fail 'a connected network is left alone'
# "stop force" and "off" take it down; only "off" forgets the switch. The fake
# services never report a stop.
run switch ready 1 stop force
[ -e "$TMP/switch/wifi-on" ] || fail 'force keeps the switch'
run switch ready 1 off
[ ! -e "$TMP/switch/wifi-on" ] || fail 'off switches Wi-Fi off'
run switch-on ready 0 on
[ -e "$TMP/switch-on/wifi-on" ] || fail 'on switches Wi-Fi on'

# Leaving the Wi-Fi page while connected keeps the network, unless Wi-Fi was
# turned off by hand. An app's or a job's "stop" never switches Wi-Fi on.
mkdir -p "$TMP/left/state"
: >"$TMP/left/network-request"
echo 11111111-2222-4333-8444-555555555555 >"$TMP/left/state/active"
run left ready 0 stop page
[ -e "$TMP/left/wifi-on" ] && [ -e "$TMP/left/network-request" ] || fail 'a connected network stays'
run left ready 1 off
[ -e "$TMP/left/wifi-off" ] && [ ! -e "$TMP/left/wifi-on" ] || fail 'off is remembered'
: >"$TMP/left/network-request"
run left ready 1 stop page
[ ! -e "$TMP/left/wifi-on" ] || fail 'off stays off'

# A screen's start leaves its mark, and a job's "stop" then leaves the radio up.
mkdir -p "$TMP/job/state"
echo 11111111-2222-4333-8444-555555555555 >"$TMP/job/state/active"
run job ready 0 start-interactive
[ -e "$TMP/job/wifi-jobs/held" ] || fail 'a start leaves a mark'
run job ready 0 stop job
[ -e "$TMP/job/network-request" ] && grep -q 'kept=held' "$TMP/job/network.log" ||
	fail 'a held radio stays up'
run job ready 1 stop
[ ! -e "$TMP/job/wifi-jobs/held" ] || fail 'a plain stop takes the mark'
# A job alone: it leaves no mark, and its stop switches nothing on.
: >"$TMP/job/network-request"
BIRD_NETWORK_FOR=keeper run job ready 0 start-interactive
[ ! -e "$TMP/job/wifi-jobs/held" ] || fail 'a job leaves no mark'
run job ready 1 stop job
[ ! -e "$TMP/job/wifi-on" ] || fail 'a job switches nothing on'

# Turned off: an app, PortMaster or a job gets no radio.
mkdir -p "$TMP/off-start/state"
: >"$TMP/off-start/wifi-off"
run off-start ready 69 start
[ ! -s "$TMP/off-start/state/systemctl" ] && [ ! -e "$TMP/off-start/network-request" ] ||
	fail 'off starts nothing'

# A saved network connects with no password: by its profile.
mkdir -p "$TMP/connect/conn" "$TMP/connect/state"
printf '%s\n' '[connection]' 'uuid=11111111-2222-4333-8444-555555555555' '[wifi]' 'ssid=72;105;' \
	>"$TMP/connect/conn/bird-wifi-1.nmconnection"
printf '%s\n' "$(hex Hi)" >"$TMP/connect/state/visible"
: >"$TMP/connect/state/autoconnect-off"
run connect ready 0 wifi-connect "$(hex Hi)" </dev/null
[ "$(cat "$TMP/connect/out")" = connected ] || fail 'saved network connects'
[ -e "$TMP/connect/wifi-on" ] || fail 'connecting switches Wi-Fi on'
[ -f "$TMP/connect/conn/bird-wifi-1.nmconnection" ] || fail 'the profile stays'
run connect ready 1 wifi-connect "$(hex Other)" </dev/null
run connect-fail join-fail 1 wifi-connect "$(hex Other)" </dev/null
# Refused although in range: NetworkManager starts over once, without the notes
# of failed logins it holds against a network, then one more try.
mkdir -p "$TMP/connect-stuck/conn" "$TMP/connect-stuck/state"
cp "$TMP/connect/conn/bird-wifi-1.nmconnection" "$TMP/connect-stuck/conn/"
printf '%s\n' "$(hex Hi)" >"$TMP/connect-stuck/state/visible"
printf '[timestamps]\naaa=0\nbbb=1700000000\nccc=0\n' >"$TMP/connect-stuck/timestamps"
run connect-stuck join-fail 1 wifi-connect "$(hex Hi)" </dev/null
[ "$(cat "$TMP/connect-stuck/timestamps")" = '[timestamps]
bbb=1700000000' ] || fail 'the notes of failed logins are forgotten, the others stay'
# Quick failures are tried three times, before starting over and after it.
[ "$(grep -c 'connection up' "$TMP/connect-stuck/state/nmcli")" = 6 ] || fail 'and tries once more'
grep -q 'step=wifi-start-over status=0' "$TMP/connect-stuck/network.log" || fail 'starting over is noted'
grep -Fxq 'match-device=interface-name:wlan*' "$TMP/connect-stuck/nm-conf.d/90-bird-wifi.conf" ||
	fail 'the rule holds for a radio of any number'
# Wi-Fi left on: a start waits for the saved network and, with none connected,
# starts NetworkManager over once. Both marks left by a power cut mean off.
mkdir -p "$TMP/kept-stuck/conn" "$TMP/kept-stuck/state"
cp "$TMP/connect/conn/bird-wifi-1.nmconnection" "$TMP/kept-stuck/conn/"
: >"$TMP/kept-stuck/wifi-on"
printf '[timestamps]\naaa=0\n' >"$TMP/kept-stuck/timestamps"
run kept-stuck ready 0 wifi-start kept
grep -q 'step=recovery-start-networkmanager status=0' "$TMP/kept-stuck/network.log" ||
	fail 'a kept Wi-Fi that did not connect is recovered'
mkdir -p "$TMP/kept-off/conn" "$TMP/kept-off/state"
cp "$TMP/connect/conn/bird-wifi-1.nmconnection" "$TMP/kept-off/conn/"
: >"$TMP/kept-off/wifi-on"
printf 'stop\n' >"$TMP/kept-off/state/hold"
(
	while [ ! -e "$TMP/kept-off/state/held" ]; do sleep 0.02; done
	: >"$TMP/kept-off/wifi-off"
	rm -f "$TMP/kept-off/state/hold"
) &
run kept-off ready 0 wifi-start kept
wait
! grep -q 'step=recovery-start-networkmanager' "$TMP/kept-off/network.log" ||
	fail 'off during the recovery stays off'
mkdir -p "$TMP/kept-both/state"
: >"$TMP/kept-both/wifi-on"
: >"$TMP/kept-both/wifi-off"
run kept-both ready 0 wifi-start kept
[ ! -s "$TMP/kept-both/state/systemctl" ] || fail 'off wins over a left switch'

mkdir -p "$TMP/want/state"
: >"$TMP/want/wifi-off"
run want ready 0 want
[ -e "$TMP/want/wifi-on" ] && [ ! -e "$TMP/want/wifi-off" ] && [ ! -s "$TMP/want/state/systemctl" ] ||
	fail 'want switches Wi-Fi on and starts nothing'

# A job's keeper is killed and never says "stop job": the radio still goes down.
mkdir -p "$TMP/keeper-dies/state" "$TMP/keeper-dies/wifi-jobs"
flock "$TMP/keeper-dies/wifi-jobs/watch" sleep 30 &
KEEPER=$!
until ! flock -n "$TMP/keeper-dies/wifi-jobs/watch" true; do sleep 0.02; done
BIRD_NETWORK_FOR=keeper run keeper-dies ready 69 start
! grep -q '^stop ' "$TMP/keeper-dies/state/systemctl" || fail 'the radio stays while the keeper lives'
pkill -P "$KEEPER" || :
kill "$KEEPER" 2>/dev/null || :
for _ in $(seq 1 200); do
	! grep -q '^stop .*NetworkManager' "$TMP/keeper-dies/state/systemctl" || break
	sleep 0.05
done
grep -q '^stop .*NetworkManager' "$TMP/keeper-dies/state/systemctl" ||
	{ tail -30 "$TMP/keeper-dies/network.log" >&2; fail 'a killed keeper leaves no radio on'; }
! grep -q 'step=turn status=1' "$TMP/keeper-dies/network.log" || fail 'the watcher holds no lock'
# Its stop, against services that never stop here, ends in its own time.
for _ in $(seq 1 200); do
	! grep -q 'Bird network release unresolved\|Bird network release kept' "$TMP/keeper-dies/network.log" || break
	sleep 0.05
done

mkdir -p "$TMP/connect-gone/conn"
cp "$TMP/connect/conn/bird-wifi-1.nmconnection" "$TMP/connect-gone/conn/"
run connect-gone gone 70 wifi-connect "$(hex Hi)" </dev/null
[ -f "$TMP/connect-gone/conn/bird-wifi-1.nmconnection" ] || fail 'out of range keeps the network'

# B on the page while it connects: wifi-stop-join runs beside the join and
# leaves a file that the join sees at its next step. No password is tried, no
# profile is kept and the network stack is not restarted.
run stop ready 0 wifi-stop-join </dev/null
[ -e "$TMP/stop/wifi-join-stop" ] || fail 'the stop file is not there'
grep -Fxq 'device disconnect wlan0' "$TMP/stop/state/nmcli" || fail 'stopping did not disconnect'
printf '%s\n' 'rightpass' | run stop ready 1 wifi-join "$(hex Hi)" psk
[ ! -e "$TMP/stop/state/ups" ] || fail 'a stopped join still connected'
[ -z "$(ls -A "$TMP/stop/conn")" ] || fail 'a stopped join left a profile'
rm "$TMP/stop/wifi-join-stop"
printf '%s\n' 'rightpass' | run stop ready 0 wifi-join "$(hex Hi)" psk
: >"$TMP/stop/wifi-join-stop"
: >"$TMP/stop/state/systemctl"
rm "$TMP/stop/state/ups" "$TMP/stop/state/active"
run stop ready 1 wifi-connect "$(hex Hi)" </dev/null
[ ! -e "$TMP/stop/state/ups" ] || fail 'a stopped connect still connected'
! grep -Fq 'stop NetworkManager.service' "$TMP/stop/state/systemctl" ||
	fail 'a stopped connect restarted the stack'

# Apps that run while Wi-Fi is on, such as SSH (docs/APPS.md#hooks): told when
# the switched-on Wi-Fi comes up and when it is switched off, and at no other time.
printf '%s\n' 'rightpass' | run apps ready 0 wifi-join "$(hex Hi)" psk
grep -Fxq 'hook wifi' "$TMP/apps/state/scope" || fail 'a join tells the apps'
: >"$TMP/apps/state/scope"
run apps ready 0 wifi-start kept
grep -Fxq 'hook wifi' "$TMP/apps/state/scope" || fail 'a start with Wi-Fi on tells the apps'
: >"$TMP/apps/state/scope"
run apps ready 1 off  # the fake services never stop
grep -Fxq 'hook stop wifi' "$TMP/apps/state/scope" || fail 'switching off tells the apps'
: >"$TMP/apps/state/scope"
run apps ready 0 wifi-start
[ ! -s "$TMP/apps/state/scope" ] || fail 'a screen with the switch off tells no app'
printf '%s\n' 'wrongpass' | run apps-failed join-fail 1 wifi-join "$(hex Hi)" psk
[ ! -s "$TMP/apps-failed/state/scope" ] || fail 'a failed join told the apps'

printf '%s\n' 'bird-network wifi: ok'
