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
mount --bind "$bonds" /var/lib/bluetooth
for m in af_alg algif_hash algif_skcipher ecb cmac bluetooth hid hid-generic hidp hci_vhci; do
    [ ! -e "/usr/lib/modules/$m.ko" ] || insmod "/usr/lib/modules/$m.ko"
done
# Stands in for bird-init's table and its systemctl.
cat >/run/bin/systemctl <<'SHIM'
#!/usr/bin/bash
echo "$1 $2" >>/run/units
[ "$2" = bluetooth ] || exit 0
if [ "$1" = start ]; then
    pidof bluetoothd >/dev/null && exit 0
    setsid /usr/libexec/bluetooth/bluetoothd -n >>/run/bluetoothd.log 2>&1 &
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
