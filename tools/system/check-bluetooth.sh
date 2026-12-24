#!/bin/bash
# Runs as PID 1's only job in the Bluetooth guest (tools/cloud/bluetooth_guest.py).
set -u
here=$(cd "$(dirname "$0")" && pwd)
export PATH=/run/bin:$PATH
bonds=/storage/.cache/bluetooth
settings=/storage/.config/system/configs/system.cfg
failed=0
ok() { local name=$1; shift; if "$@"; then echo "ok   $name"; else echo "FAIL $name"; failed=$((failed + 1)); fi; }
no() { ! "$@"; }
until_ok() { local i; for ((i = 0; i < $1; i++)); do "${@:2}" >/dev/null 2>&1 && return 0; sleep .05; done; return 1; }
ms() { local t=${EPOCHREALTIME/./}; echo $((t / 1000)); }

mkdir -p /run/bin /run/dbus /run/udev/data "$bonds" "${settings%/*}" /var/lib/bluetooth
cp "$here/bird-bluetooth" /run/bin/
printf 'audio.volume=70\n' >"$settings"
/usr/bin/busybox mount -o bind "$bonds" /var/lib/bluetooth || exit 1
for m in af_alg algif_hash algif_skcipher ecb cmac bluetooth hid hid-generic hidp uhid hci_vhci; do
    [ ! -e "/usr/lib/modules/$m.ko" ] || insmod "/usr/lib/modules/$m.ko"
done
# Stands in for bird-init's table and its systemctl.
cat >/run/bin/systemctl <<'SHIM'
#!/usr/bin/bash
echo "$1 $2" >>/run/units
[ "$2" = bluetooth ] || exit 0
if [ "$1" = start ]; then
    pidof bluetoothd >/dev/null && exit 0
    setsid /usr/libexec/bluetooth/bluetoothd -n ${BIRD_BT_DEBUG:-} >>/run/bluetoothd.log 2>&1 &
    for ((i = 0; i < 400; i++)); do
        dbus-send --system --print-reply --dest=org.freedesktop.DBus / org.freedesktop.DBus.NameHasOwner \
            string:org.bluez 2>/dev/null | grep -q true && exit 0
        sleep .02
    done
    exit 1
fi
kill "$(pidof bluetoothd)"; while pidof bluetoothd >/dev/null; do sleep .02; done
SHIM
chmod +x /run/bin/systemctl
printf '#!/usr/bin/bash\necho "load $*" >>/run/units\n' >/run/bin/modprobe
chmod +x /run/bin/modprobe

dbus-daemon --config-file=/etc/dbus-check.conf --fork --nopidfile
if [ "${1:-}" = link ]; then
    # Two handhelds in one machine: the joining one is hci0, the hosting one
    # hci1. A file echoed back through both halves of the relay is the game.
    export BIRD_BLUETOOTH_PROGRAM=/run/bin/bird-bluetooth
    /usr/bin/busybox ip link set lo up
    "$here/check-bluetooth-air" >/run/air.log 2>&1 &
    powered() { dbus-send --system --print-reply --dest=org.bluez "/org/bluez/$1" \
        org.freedesktop.DBus.Properties.Get string:org.bluez.Adapter1 string:Powered 2>/dev/null |
        grep -q 'boolean true'; }
    power() { dbus-send --system --print-reply --dest=org.bluez "/org/bluez/$1" \
        org.freedesktop.DBus.Properties.Set string:org.bluez.Adapter1 string:Powered variant:boolean:true >/dev/null; }
    ok "daemon starts" bird-bluetooth on
    ok "two adapters" until_ok 100 test -e /sys/class/bluetooth/hci1
    for a in hci0 hci1; do until_ok 100 power $a; ok "$a powered" until_ok 100 powered $a; done

    mkdir -p /run/host /run/guest
    /usr/bin/busybox nc -ll -p 7000 -e /usr/bin/cat & echo_server=$!
    export BIRD_BTLINK_GAME=7000,7001 BIRD_BTLINK_LOCAL=7002,7003
    BIRD_BT_DEVICE=1 "$here/bird-linkd" host 4821 /run/host >/run/host.log 2>&1 & host=$!
    sleep 1
    t=$(ms)
    "$here/bird-linkd" guest 4821 /run/guest >/run/guest.log 2>&1 & guest=$!
    ok "guest finds the host and gets in" until_ok 400 test -e /run/guest/up
    echo "     after $(($(ms) - t)) ms"
    ok "the host hears that the guest is in" until_ok 100 test -e /run/host/linked
    # Not the name: the daemon keeps saying its own, whatever the adapter answers.
    findable() { dbus-send --system --print-reply --dest=org.bluez /org/bluez/hci1 \
        org.freedesktop.DBus.Properties.Get string:org.bluez.Adapter1 string:Discoverable | grep -q 'boolean true'; }
    sleep 1
    ok "and can not be found any more" no findable
    # Lost before the game: the host opens up again, the same code gets in again.
    kill -9 $guest
    ok "the host hears that the guest is gone" until_ok 100 eval '! test -e /run/host/linked'
    ok "and can be found again" until_ok 100 findable
    rm -f /run/guest/up
    "$here/bird-linkd" guest 4821 /run/guest >/run/guest.log 2>&1 & guest=$!
    ok "the guest gets in again" until_ok 400 test -e /run/guest/up
    ok "the host hears it again" until_ok 100 test -e /run/host/linked
    ok "and hides again" until_ok 40 no findable
    ls /run/host /run/guest
    head -c 200000 /dev/urandom >/run/sent
    # The sender stays open: the relay ends a connection when the game does.
    { cat /run/sent; sleep 25; } | timeout 30 /usr/bin/busybox nc 127.0.0.1 7002 >/run/back &
    t=$(ms)
    for i in 1 2 3 4 5 6 7 8 9 10; do sleep 2; echo "     $(($(ms) - t)) ms $(wc -c </run/back) bytes"; [ "$(wc -c </run/back)" -ge 200000 ] && break; done
    ok "200 KB there and back" /usr/bin/busybox cmp /run/sent /run/back
    kill $guest $host $echo_server 2>/dev/null
    cat /run/host.log /run/guest.log
    # The measuring probe, as the units run it. Last: run first, it left the
    # relay's connect timing out in two runs of three in this emulator.
    "$here/bird-linkprobe" serve bt >/run/probe.log 2>&1 & probe=$!
    sleep 2
    cat /run/probe.log
    ok "probe: reachable and findable" grep -q "page_scan=1 inquiry_scan=1" /run/probe.log
    address=$(sed -n 's/.*this handheld: \([0-9A-F:]*\) .*/\1/p' /run/probe.log)
    ok "probe: round trips" "$here/bird-linkprobe" ping bt "$address" 100
    kill $probe 2>/dev/null

    [ "$failed" = 0 ] && echo 'PASS bluetooth link' || tail -40 /run/bluetoothd.log
    exit "$failed"
fi
if [ "${1:-}" = le ]; then
    [ "$#" = 2 ] || exit 2
    export BIRD_BT_DEBUG=-d
    btmon -w /run/le.btsnoop >/run/btmon-start.log 2>&1 & monitor=$!
    sleep .2
    kill -0 "$monitor" || { cat /run/btmon-start.log; exit 1; }
    "$here/check-bluetooth-pad" le "$2" >/run/pad.log 2>&1 & pad=$!
    le_joystick() { grep -qs 'Bird LE pad' /sys/class/input/event*/device/name; }
    le_paired() {
        path=$(dbus-send --system --print-reply --dest=org.bluez / \
            org.freedesktop.DBus.ObjectManager.GetManagedObjects |
            sed -n 's/.*object path "\(\/org\/bluez\/hci[0-9]*\/dev_[^"]*\)".*/\1/p' | head -1)
        [ -n "$path" ] &&
            dbus-send --system --print-reply --dest=org.bluez "$path" \
                org.freedesktop.DBus.Properties.Get string:org.bluez.Device1 string:Paired |
            grep -q 'boolean true'
    }
    le_map() { grep -q 'LE report map requested' /run/pad.log; }
    ok "LE controller started advertising" until_ok 100 grep -q "LE advertising" /run/pad.log
    ok "LE daemon starts" bird-bluetooth on
    # BlueZ btdev reports on scan transitions rather than on a real radio's
    # continuous advertising interval. Prime discovery, then test Pair.
    timeout 15 bird-bluetooth scan 6 >/run/scan 2>&1
    t=$(ms)
    timeout 50 bird-bluetooth pair >/run/pair.log 2>&1 & pairing=$!
    ok "LE report map requested" until_ok 300 le_map
    if [ "$2" = 4000 ] || [ "$2" = silent ]; then
        ok "LE gamepad not registered at stalled read" no le_joystick
    fi
    ok "LE Paired property" until_ok 80 le_paired
    if [ "$2" = silent ]; then
        # Userspace ATT times out after 30 s. Do not manufacture a
        # controller disconnect to get a successful test.
        sleep 31
        ok "LE gamepad still absent after timeout" no le_joystick
        ok "LE ATT timeout observed" grep -q 'Operation timed out' /run/bluetoothd.log
    else
        ok "LE gamepad registered" until_ok 260 le_joystick
        node=$(grep -ls 'Bird LE pad' /sys/class/input/event*/device/name | head -1)
        if [ -n "$node" ]; then
            node=${node#*/input/}
            ok "LE button events" timeout 5 "$here/check-bluetooth-pad" watch "/dev/input/${node%%/*}" 4
        fi
    fi
    if wait "$pairing"; then rc=0; else rc=$?; fi
    echo "LE pair exit=$rc after $(($(ms) - t)) ms including observation"
    cat /run/pair.log /run/pad.log
    if grep -qsE '^\[(Peripheral|Slave)?LongTermKey\]$' "$bonds"/*/*/info; then
        echo "LE persistent bond section present"
    else
        echo "LE persistent bond not observed"
    fi
    kill "$monitor" "$pad" 2>/dev/null
    wait "$monitor" 2>/dev/null
    ok "LE HCI trace captured" test -s /run/le.btsnoop
    # Keep the decoded milestones, not packet payloads or pairing keys.
    btmon -t -r /run/le.btsnoop | awk '
        /^[<>@]/ { detail = /HCI.*(Disconnect|Encryption Change)/; if (detail) print; next }
        /ATT: .* (Request|Response)/ { detail = 1; print; next }
        detail && /^[[:space:]]+(Reason:|Status:|Handle:|Handle range:|Error:)/ { print }
    ' | tail -120
    grep -iE 'hog|report_map|timed out|disconnect|auto.connect' /run/bluetoothd.log | tail -80
    [ "$failed" = 0 ] && echo 'PASS bluetooth LE'
    exit "$failed"
fi
"$here/check-bluetooth-pad" >/run/pad.log 2>&1 & pad=$!

joystick() { grep -qs 'Bird test pad' /sys/class/input/*/device/name; }
event() { local n; n=$(grep -ls 'Bird test pad' /sys/class/input/event*/device/name) && n=${n#*/input/} && echo "/dev/input/${n%%/*}"; }
bonded() { ls "$bonds"/*/*/info >/dev/null 2>&1; }
count() { grep -c "$1" /run/pad.log; }

ok "off by default" no pidof bluetoothd
bird-bluetooth start
ok "stays off when it was never switched on" no pidof bluetoothd
ok "pairing needs it on" no bird-bluetooth pair

t=$(ms); bird-bluetooth on; echo "     on in $(($(ms) - t)) ms"
ok "on starts it" pidof bluetoothd
ok "on is remembered" grep -qx controllers.bluetooth.enabled=1 "$settings"
ok "other settings kept" grep -qx audio.volume=70 "$settings"
ok "on loads the drivers first" [ "$(head -2 /run/units | tr '\n' ' ')" = "load uhid load hci_uart " ]
ok "no audio service for controllers" no grep -q wireplumber-bluetooth /run/units
ok "nothing is paired" [ -z "$(bird-bluetooth list)" ]

bird-bluetooth scan 6 >/run/scan 2>&1; cat -A /run/scan
ok "a scan prints the pad" grep -q "$(printf '\tcontroller\tnew\t')" /run/scan
ok "its name is kept to one column" [ "$(awk -F'\t' '{print NF}' /run/scan | sort -u)" = 4 ]
ok "escapes in a name are removed" no grep -q "$(printf '\033')" /run/scan
address=$(cut -f1 /run/scan)

t=$(ms)
ok "it pairs" bird-bluetooth pair
echo "     paired and connected in $(($(ms) - t)) ms"
ok "the kernel has a gamepad" until_ok 100 joystick
ok "nothing of ours stays behind" no pidof bird-bluetooth
ok "the bond is on the card" bonded
ok "it is trusted" grep -q Trusted=true "$bonds"/*/"$address"/info
bird-bluetooth list
ok "it is listed as connected" grep -q "$(printf '\tcontroller\tconnected\t')" <(bird-bluetooth list)

latency() {
    "$here/check-bluetooth-pad" watch "$(event)" 100 >/run/got
    # Match each kernel event with the last report sent before it.
    { grep '^SENT' /run/pad.log; cat /run/got; } | sort -n -k2 | awk '
        $1 == "SENT" { t = $2; v = $3; next }
        $3 == v { print $2 - t }' | sort -n | awk '{ a[NR] = $1 } END {
        printf "     button to kernel event: median %d us, 90%% %d us, n=%d\n", a[int((NR + 1) / 2)], a[int(NR * .9)], NR; exit NR < 90 }'
}
t0=$(awk '{print $14 + $15}' "/proc/$(pidof bluetoothd)/stat")
s0=$(awk '/ctxt_switches/{n += $2} END{print n}' "/proc/$(pidof bluetoothd)/status")
ok "buttons arrive" latency
echo "     bluetoothd meanwhile: $(($(awk '{print $14 + $15}' "/proc/$(pidof bluetoothd)/stat") - t0)) ticks," \
    "$(($(awk '/ctxt_switches/{n += $2} END{print n}' "/proc/$(pidof bluetoothd)/status") - s0)) switches"

kill -USR2 $pad
ok "the pad can leave" until_ok 100 no joystick
kill -USR1 $pad
ok "and come back by itself" until_ok 200 joystick
ok "with working buttons" latency

bird-bluetooth off
ok "off stops it" no pidof bluetoothd
ok "off is remembered" grep -qx controllers.bluetooth.enabled=0 "$settings"
ok "the pad is gone" until_ok 100 no joystick
bird-bluetooth start
ok "still off after a restart" no pidof bluetoothd
bird-bluetooth on; bird-bluetooth off; bird-bluetooth on
ok "the bond survives" grep -q "$address" <(bird-bluetooth list)
kill -USR1 $pad
ok "the pad reconnects without pairing" until_ok 200 joystick

pid=$(pidof bluetoothd)
echo "     bluetoothd $(awk '/^Pss:/{print $2}' "/proc/$pid/smaps_rollup") KiB PSS," \
    "$(awk '/^Private_/{n += $2} END{print n}' "/proc/$pid/smaps_rollup") KiB private"

ok "disconnect" bird-bluetooth disconnect "$address"
ok "it leaves" until_ok 100 no joystick
ok "connect" bird-bluetooth connect "$address"
ok "it is back" until_ok 100 joystick
ok "remove" bird-bluetooth remove "$address"
ok "its bond is deleted" no bonded
ok "and it is not listed" [ -z "$(bird-bluetooth list)" ]
ok "a stranger cannot pair or connect" no eval 'kill -USR1 $pad; until_ok 60 joystick'
kill -USR2 $pad
ok "it pairs again by address" bird-bluetooth pair "$address"
ok "and works" until_ok 100 joystick
# The card moved, or the bond is damaged on this side only.
ok "bad addresses are refused" no bird-bluetooth remove ../../etc

# A bonded headset asks for the audio service, whatever else is paired.
bird-bluetooth off; : >/run/units
info=$(ls "$bonds"/*/*/info)
sed -i 's/^Services=/Services=0000110b-0000-1000-8000-00805f9b34fb;/' "$info"
bird-bluetooth on
ok "headphones bring the audio service" grep -qx 'start wireplumber-bluetooth' /run/units

[ $failed = 0 ] && echo "PASS bluetooth" || { echo "FAILED $failed"; tail -40 /run/bluetoothd.log; grep -v SENT /run/pad.log | tail -40; dmesg | grep -i blue | tail; }
