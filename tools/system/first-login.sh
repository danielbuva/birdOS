#!/bin/bash
# One first login to Wi-Fi or one first pairing, on a handheld that just started
# (docs/WIFI.md#twenty-first-logins). tools/system/unit-logins.py sends it there and
# restarts the handheld before each one.
#
#   first-login.sh ready wifi|pad          can it start? Then Wi-Fi and Bluetooth stay off
#   first-login.sh wifi UUID early|late    join the network that profile UUID is for
#   first-login.sh pad [ADDRESS]           pair the first controller in pairing mode
#   first-login.sh partner                 on a second handheld: be there to be paired
#   first-login.sh undo                    Wi-Fi and Bluetooth as they were
#
# The saved networks and the pairings are never changed: while a try runs, an empty
# folder in RAM lies over theirs, and a restart takes it away at any moment. The
# password is read from the saved profile here and goes to the network script on its
# standard input. It is in no argument, no log and no answer, and neither is a
# network's name or anybody's address. The answer is one line of JSON.
set -u
umask 077
RUN=/run/bird-logins
NETWORK=/flash/bird/bird-network.sh
NETWORKS=/storage/.config/NetworkManager
BONDS=/storage/.cache/bluetooth
STATE=/storage/bird-data/Bird/state
NOTE=/storage/.cache/bird-logins
SETTINGS=/storage/.config/system/configs/system.cfg
LOGS=/run/bird/log
IWD=/var/lib/iwd
MODULES=/usr/lib/modules/$(uname -r)

no() { printf '{"error": "%s"}\n' "$*"; exit 1; }
now() { local up _; read -r up _ </proc/uptime; echo "${up/./}0"; } # milliseconds
busy() { set -- /run/bird/content-runner-*.state; [ -e "$1" ]; }
bluetooth_on() { [ "$(sed -n 's/^controllers.bluetooth.enabled=//p' "$SETTINGS" 2>/dev/null | tail -n 1)" = 1 ]; }
until_ok() { local end=$(($(now) + $1)); shift; until "$@"; do [ "$(now)" -lt "$end" ] || return 1; sleep 0.05; done; }
# on_demand=1 makes IPv6 a module, and nothing else tells the two kernels apart from here.
way() { if grep -q '/ipv6\.ko' "$MODULES/modules.dep"; then echo on; else echo off; fi; }
ipv6_there() { [ -e /proc/net/if_inet6 ]; }
ours() { grep -q "^bird-logins $1 " /proc/mounts; }
# A profile with 802.1X or without a password isn't one a person types.
usable() { grep -q '^ssid=' "$1" && { grep -q '^psk=' "$1" || ! grep -q '^\[wifi-security\]' "$1"; }; }

# Linux asks for a driver through one program. In a try that is this one, which
# passes the question on and notes how it went.
listen_start() {
    ASKED=$(cat /proc/sys/kernel/modprobe)
    printf '#!/bin/sh\n%s "$@"\ns=$?\nfor a; do case $a in -*) ;; *) echo "$s $a" >>%s/asked ;; esac; done\nexit $s\n' \
        "$ASKED" "$RUN" >"$RUN/modprobe"
    chmod 700 "$RUN/modprobe"
    : >"$RUN/asked"
    : >"$RUN/network.log"
    echo "$RUN/modprobe" >/proc/sys/kernel/modprobe
    { echo none; cut -d ' ' -f 1 /proc/modules; } >"$RUN/modules"
}
listen_end() { [ -z "${ASKED:-}" ] || echo "$ASKED" >/proc/sys/kernel/modprobe; ASKED=; }
# "a", "b" out of lines. Whatever isn't a plain word stays out.
list() { awk '/^[A-Za-z0-9 _.:=()*+-]+$/ && length($0) <= 60 && !seen[$0]++ {printf "%s\"%s\"", n++ ? ", " : "", $0}'; }
# A question about wlan0 before it is there also asks for a driver of that name. There is none.
refused() { sed -n '/^0 /!s/^[0-9]* //p' "$RUN/asked" | grep -vxE '(netdev-)?wlan0' | list; }
loaded() { cut -d ' ' -f 1 /proc/modules | awk 'NR == FNR {had[$1] = 1; next} !($1 in had)' "$RUN/modules" - | list; }
# The addresses and names in Linux's own lines stay here. Only the known kinds go out.
kernel_said() {
    dmesg | grep -oE "Reason: [0-9]+=[A-Z0-9_]+|Unknown symbol|disagrees about version|timed out|failed to (load|download) firmware" | list
}
common() { printf '"way": "%s", "build": "%s", "when": "%s"' "$(way)" "$(sed -nE 's/^(.* )?bird_release=([A-Za-z0-9._-]+).*/\2/p' /proc/cmdline)" "$1"; }

ready() {
    [ -x /usr/bin/systemctl ] && [ -r "$NETWORK" ] || no "this is not birdOS"
    ! busy || no "a game or an app is running: leave it first"
    [ ! -e /run/bird/wifi-resting ] || no "the handheld is asleep: open it first"
    [ ! -e /run/bird/wifi-jobs/held ] && [ ! -d /run/bird/netplay ] || no "something uses the radio: leave it first"
    local level state
    level=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null || echo 100)
    state=$(cat /sys/class/power_supply/battery/status 2>/dev/null || echo Charging)
    [ "$level" -ge 20 ] || no "the battery is at $level %: charge it to 20 first"
    undo quiet
    local uuid= file count=0 now_on=
    if [ "$1" = wifi ]; then
        now_on=$(timeout 4 nmcli -g GENERAL.CON-UUID device show wlan0 2>/dev/null)
        for file in "$NETWORKS"/system-connections/bird-wifi-*.nmconnection; do
            [ -f "$file" ] && usable "$file" || continue
            count=$((count + 1))
            file=${file##*/bird-wifi-}; file=${file%.nmconnection}
            [ -n "$uuid" ] && [ "$file" != "$now_on" ] || uuid=$file
        done
        [ "$count" -gt 0 ] || no "no network is saved: join one on the Wi-Fi page first"
        [ "$count" = 1 ] || [ "$uuid" = "$now_on" ] ||
            no "$count networks are saved: connect to the one to try on the Wi-Fi page, then start again"
    fi
    # Wi-Fi that was left on would join by itself at each start, and the try would come
    # second. With this file it stays off (bird-network.sh, wifi_kept). The switch itself,
    # wifi-on, isn't touched.
    mkdir -p "$STATE" "${NOTE%/*}"
    [ -e "$STATE/wifi-off" ] || echo logins >"$STATE/wifi-off"
    if bluetooth_on; then
        echo bluetooth >"$NOTE"
        sync "$NOTE" "${NOTE%/*}"
        bird-bluetooth off >/dev/null 2>&1
    fi
    sync "$STATE/wifi-off" "$STATE"
    printf '{"ready": "%s", %s, "battery": %s, "power": "%s"}\n' "$uuid" "$(common ready)" "$level" "${state//[^A-Za-z ]/}"
}

undo() {
    ! ours "$NETWORKS" || umount -l "$NETWORKS"
    ! ours "$BONDS" || umount -l "$BONDS"
    if [ "$(cat "$STATE/wifi-off" 2>/dev/null)" = logins ]; then
        rm -f "$STATE/wifi-off"
        sync "$STATE"
        # As after a start.
        [ "$1" = quiet ] || [ ! -e "$STATE/wifi-on" ] ||
            setsid "$NETWORK_SHELL" "$NETWORK" wifi-start kept </dev/null >/dev/null 2>&1 &
    fi
    if [ -e "$NOTE" ]; then
        ! grep -qx bluetooth "$NOTE" || bird-bluetooth on >/dev/null 2>&1
        rm -f "$NOTE"
    fi
    [ "$1" = quiet ] || echo '{"undone": true}'
}
NETWORK_SHELL=/bin/bash

# NetworkManager's way to write a password (bird-network.sh, wifi_keyfile_string).
unescape() {
    local in=$1 out= c
    while [ -n "$in" ]; do
        c=${in:0:1} in=${in:1}
        if [ "$c" = '\' ]; then
            c=${in:0:1} in=${in:1}
            case $c in s) c=' ' ;; t) c=$'\t' ;; esac
        fi
        out+=$c
    done
    PASSWORD=$out
}

network() { # as the Wi-Fi page runs it, but with its log and its switch in RAM
    BIRD_NETWORK_LOG=$RUN/network.log BIRD_WIFI_WANTED=$RUN/wifi-on "$NETWORK_SHELL" "$NETWORK" "$@"
}

wifi_end() {
    trap - EXIT; trap '' INT TERM HUP
    network stop force
    listen_end
    # IWD's own copies are in RAM. Those of this try go.
    local file
    for file in "$IWD"/*; do
        [ ! -f "$file" ] || grep -Fxq "${file##*/}" "$RUN/copies" || rm -f "$file"
    done
    umount "$NETWORKS" || umount -l "$NETWORKS"
    rm -rf "$RUN"
}

wifi() {
    local file=$NETWORKS/system-connections/bird-wifi-$1.nmconnection when=$2 line hex= kind=open hidden= PASSWORD= bytes
    [[ $1 =~ ^[0-9a-f-]{36}$ ]] && [ -f "$file" ] || no "that network isn't saved any more"
    ! ours "$NETWORKS" || no "another try is still running"
    ! systemctl is-active NetworkManager.service >/dev/null 2>&1 || no "Wi-Fi is already on, so this is not a first login"
    while IFS= read -r line; do
        case $line in
            ssid=*)
                IFS=';' read -ra bytes <<<"${line#ssid=}"
                for line in "${bytes[@]}"; do printf -v hex '%s%02X' "$hex" "$((10#$line))"; done ;;
            psk=*) kind=psk; unescape "${line#psk=}" ;;
            hidden=true) hidden=hidden ;;
        esac
    done <"$file"
    local begin before=0 radio_ms ipv6_ms=null status=0 joined=0 four=0 six=0 link=0 services
    ! ipv6_there || before=1
    mkdir -p "$RUN" "$IWD"; (cd "$IWD" && ls -A) >"$RUN/copies"
    trap wifi_end EXIT; trap 'exit 1' INT TERM HUP
    mount -t tmpfs -o size=1m,mode=700 bird-logins "$NETWORKS" && mkdir -p "$NETWORKS/system-connections" ||
        no "no folder in RAM over the saved networks"
    listen_start
    begin=$(now)
    # The page waits for the radio too. Its driver loads behind the menu.
    until_ok 20000 test -d /sys/class/net/wlan0
    radio_ms=$(($(now) - begin))
    ! ipv6_there || ipv6_ms=$(now)
    begin=$(now)
    network wifi-start picked >/dev/null || status=$?
    services=$(($(now) - begin))
    if [ "$status" = 0 ]; then
        printf '%s\n' "$PASSWORD" | network wifi-join "$hex" "$kind" $hidden >"$RUN/answer" || status=$?
        [ "$(cat "$RUN/answer")" != connected ] || joined=1
    fi
    PASSWORD=
    local login=$(($(now) - begin))
    [ "$ipv6_ms" != null ] || ! ipv6_there || ipv6_ms=$(now)
    if [ "$joined" = 1 ]; then
        until_ok 10000 sh -c 'ip -4 -o address show dev wlan0 scope global | grep -q .' && four=1
        until_ok 10000 grep -q 'wlan0$' /proc/net/if_inet6 2>/dev/null && six=1
        [ "$(timeout 4 nmcli -g GENERAL.STATE device show wlan0 2>/dev/null | cut -c 1-3)" != 100 ] || link=1
    fi
    local reason
    reason=$(sed -nE 's/^Bird network wifi-(join|start).* reason=([a-z-]+).*/\2/p' "$RUN/network.log" | tail -n 1)
    [ "$joined" = 1 ] || [ -n "$reason" ] || [ -d /sys/class/net/wlan0 ] || reason=no-radio
    printf '{%s, "ok": %s, "status": %s, "reason": "%s", "radio_ms": %s, "services_ms": %s, "login_ms": %s, ' "$(common "$when")" \
        "$([ "$joined$four$link" = 111 ] && echo true || echo false)" "$status" "$reason" "$radio_ms" "$services" "$login"
    printf '"tries": %s, "ipv4": %s, "ipv6": %s, "ipv6_before": %s, "ipv6_step": "%s", ' \
        "$(grep -c 'step=wifi-connection-up' "$RUN/network.log")" "$four" "$six" "$before" \
        "$(sed -nE 's/^Bird network step=ipv6 (status=[0-9]+).*/\1/p' "$RUN/network.log" | tail -n 1)"
    printf '"manager": [%s], "kernel": [%s], ' \
        "$(grep -ohE "reason '[a-z0-9-]+'" "$LOGS/NetworkManager" 2>/dev/null | tr -d "'" | list)" "$(kernel_said)"
    printf '"asked": [%s], "refused": [%s], "loaded": [%s]}\n' "$(sed -n 's/^0 //p' "$RUN/asked" | list)" \
        "$(refused)" "$(loaded)"
}

pad_end() {
    trap - EXIT; trap '' INT TERM HUP
    bird-bluetooth off >/dev/null 2>&1
    listen_end
    umount "$BONDS" || umount -l "$BONDS"
    rm -rf "$RUN"
}

pad() {
    local begin on_ms pair_ms status=0 bonded=0 events=0
    [[ ${1:-} =~ ^(([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})?$ ]] || no "that is no Bluetooth address"
    ! ours "$BONDS" || no "another try is still running"
    ! systemctl is-active bluetooth.service >/dev/null 2>&1 || no "Bluetooth is already on, so this is not a first pairing"
    # bird-bluetooth says there that it is off, the chip's pin included.
    until_ok 30000 test -e /sys/class/misc/rfkill || :
    trap pad_end EXIT; trap 'exit 1' INT TERM HUP
    mkdir -p "$RUN" "$BONDS"
    mount -t tmpfs -o size=1m,mode=700 bird-logins "$BONDS" || no "no folder in RAM over the pairings"
    listen_start
    begin=$(now)
    bird-bluetooth on >"$RUN/on" 2>&1 || status=$?
    until_ok 10000 test -e /sys/class/bluetooth/hci0 || :
    on_ms=$(($(now) - begin))
    echo "searching" >&2
    begin=$(now)
    [ "$status" != 0 ] || bird-bluetooth pair ${1:+"$1"} >"$RUN/pair" 2>&1 || status=$?
    pair_ms=$(($(now) - begin))
    # A second handheld has no buttons to offer: paired is all there is to reach.
    [ "$(bird-bluetooth list 2>/dev/null | grep -c .)" = 0 ] || bonded=1
    # Linux's driver for a paired controller names its bus: 0005 is Bluetooth.
    ! until_ok 5000 grep -q '^I: Bus=0005' /proc/bus/input/devices || events=1
    printf '{%s, "ok": %s, "status": %s, "reason": "%s", "radio_ms": %s, "login_ms": %s, "paired": %s, "buttons": %s, ' "$(common pad)" \
        "$([ "$bonded" = 1 ] && { [ -n "${1:-}" ] || [ "$events" = 1 ]; } && echo true || echo false)" "$status" \
        "$(cat "$RUN/on" "$RUN/pair" 2>/dev/null | grep -oE 'org\.bluez\.Error\.[A-Za-z]+|nothing to pair with was found|BLUETOOTH IS NOT READY' | tail -n 1)" \
        "$on_ms" "$pair_ms" "$bonded" "$events"
    printf '"kernel": [%s], "asked": [%s], "refused": [%s], "loaded": [%s]}\n' "$(kernel_said)" "$(sed -n 's/^0 //p' "$RUN/asked" | list)" \
        "$(refused)" "$(loaded)"
}

partner_end() {
    trap - EXIT; trap '' INT TERM HUP
    kill "${AGENT:-}" 2>/dev/null
    bird-bluetooth off >/dev/null 2>&1
    umount "$BONDS" || umount -l "$BONDS"
    rm -rf "$RUN"
    undo quiet
}

partner() {
    ! ours "$BONDS" || no "another try is still running"
    trap partner_end EXIT; trap 'exit 1' INT TERM HUP
    mkdir -p "$RUN" "$BONDS"
    echo $$ >"$RUN/partner"
    mount -t tmpfs -o size=1m,mode=700 bird-logins "$BONDS" || no "no folder in RAM over the pairings"
    bird-bluetooth on >/dev/null 2>&1 || no "Bluetooth does not come on"
    # It answers for as long as its input is open, which is as long as this runs.
    mkfifo "$RUN/agent" && exec 8<>"$RUN/agent" || no "no pipe"
    bluetoothctl --agent=NoInputNoOutput <"$RUN/agent" >/dev/null 2>&1 8>&- & AGENT=$!
    printf '%s\n' "power on" "discoverable-timeout 0" "discoverable on" "pairable on" >&8
    until_ok 10000 sh -c 'bluetoothctl show | grep -q "Discoverable: yes"' || no "it can't be found"
    printf '{"partner": "%s"}\n' "$(bluetoothctl list | awk 'NR == 1 {print $2}')"
    # The other side forgets the pairing with each try. BlueZ here would then refuse
    # the next one, so it forgets too, as soon as the link is gone.
    while sleep 1; do
        for device in $(bluetoothctl devices Paired | awk '{print $2}'); do
            bluetoothctl info "$device" | grep -q 'Connected: yes' || bluetoothctl remove "$device" >/dev/null
        done
    done
}

case "${1:-} $#" in
    'ready 2') case $2 in wifi|pad) ready "$2" ;; *) exit 2 ;; esac ;;
    'wifi 3') [ "$3" != late ] || until_ok 40000 sh -c 'read -r up _ </proc/uptime; [ "${up%%.*}" -ge 30 ]'; wifi "$2" "$3" ;;
    'pad 1'|'pad 2') pad "${2:-}" ;;
    'partner 1') partner ;;
    'undo 1') undo aloud ;;
    *) sed -n '2,11s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac
