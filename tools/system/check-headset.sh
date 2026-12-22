#!/bin/bash
# Runs as PID 1's only job in the headset guest (tools/cloud/headset_guest.py).
# hci0 is the handheld. hci1 plays the headset: BlueZ, WirePlumber and PipeWire
# serve both ends, so the tone is encoded, sent, received and decoded.
set -u
here=$(cd "$(dirname "$0")" && pwd)
failed=0
ok() { local name=$1; shift; if "$@"; then echo "ok   $name"; else echo "FAIL $name"; failed=$((failed + 1)); fi; }
until_ok() { local i; for ((i = 0; i < $1; i++)); do "${@:2}" >/dev/null 2>&1 && return 0; sleep .05; done; return 1; }
export XDG_RUNTIME_DIR=/run/0-runtime-dir PIPEWIRE_RUNTIME_DIR=/run/0-runtime-dir
settings=/storage/.config/system/configs/system.cfg
sink() { pactl list short sinks | awk -v n="$1" 'index($2, n){print $2; exit}'; }
default_is() { [[ $(pactl get-default-sink) == "$1"* ]]; }
volume_is() { [[ $(pactl get-sink-volume "$1") == *" $2%"* ]]; }
device() { dbus-send --system --print-reply --reply-timeout=20000 --dest=org.bluez "$far" "org.bluez.Device1.$@"; }

mkdir -p "$XDG_RUNTIME_DIR" /run/dbus /run/udev /var/lib/bluetooth "${settings%/*}" /storage/.config/wireplumber/wireplumber.conf.d
chmod 700 "$XDG_RUNTIME_DIR"
echo audio.volume=70 >"$settings"
for m in $(cat /usr/lib/modules/order); do insmod "/usr/lib/modules/$m.ko"; done
/usr/lib/systemd/systemd-udevd --daemon 2>/dev/null; udevadm trigger; udevadm settle
dbus-daemon --config-file=/etc/dbus-check.conf --fork --nopidfile
"$here/check-headset-radio" & sleep 1
/usr/libexec/bluetooth/bluetoothd -n >/run/bluetoothd.log 2>&1 & sleep 1
pipewire -c "$here/pipewire.conf" >/run/audio.log 2>&1 & pw=$!; sleep 1
# birdOS's own instance, which here also has to be the headset.
echo 'monitor.bluez.properties = { bluez5.roles = [ a2dp_sink a2dp_source ] bluez5.codecs = [ sbc ] }' \
    >/storage/.config/wireplumber/wireplumber.conf.d/99-check.conf
wireplumber -p bluetooth >/run/bluetooth.log 2>&1 & bt=$!
ok "BlueZ is offered an audio profile" until_ok 200 eval 'bluetoothctl show | grep -q "Audio Sink"'
mapfile -t radio < <(bluetoothctl list | awk '{print $2}')
far=/org/bluez/hci0/dev_${radio[1]//:/_}
{
    sleep .3; echo "select ${radio[1]}"; sleep .2; echo "power on"; sleep 1; echo "discoverable on"; echo "pairable on"
    sleep .3; echo "select ${radio[0]}"; sleep .2; echo "power on"; sleep 1; echo "scan bredr"; sleep 4; echo "scan off"
    sleep .3; echo "pair ${radio[1]}"; sleep 4; echo "trust ${radio[1]}"
    sleep .3; echo "select ${radio[1]}"; sleep .2; echo "trust ${radio[0]}"; sleep .5; echo quit
} | bluetoothctl --agent=NoInputNoOutput >/run/pair.log 2>&1
ok "the headset pairs" grep -aq "Pairing successful" /run/pair.log

connect() { device ConnectProfile string:0000110b-0000-1000-8000-00805f9b34fb >/dev/null; }
ok "it connects" connect
ok "it becomes the output" until_ok 100 default_is bluez_output
headset=$(sink bluez_output) speaker=$(sink alsa_output)
ok "at the saved volume" until_ok 40 volume_is "$headset" 70
"$here/check-tone" play "$headset" 14 & sleep 2
ok "at the first sound too" volume_is "$headset" 70
# What the headset end hears goes to the dummy card, and is recorded there.
ear=$(pactl list sink-inputs | awk '/^Sink Input/{id = substr($3, 2)} /node.name = "bluez_input/{print id; exit}')
pactl move-sink-input "$ear" "$speaker"; sleep 1
busy() { cat /proc/"$1"/task/*/schedstat | awk '{n += $1} END{print int(n / 1000)}'; }     # microseconds
for p in "$pw" "$bt"; do busy "$p"; done >/run/before
heard=$("$here/check-tone" record "$speaker.monitor" 8)
mapfile -t used < <(for p in "$pw" "$bt"; do busy "$p"; done | paste /run/before - | awk '{print int(($2 - $1) / 8000) / 10}')
echo "     $heard"
echo "     percent of a core, both ends: pipewire ${used[0]}, its Bluetooth part ${used[1]}"
ok "the tone arrives whole" grep -Eq 'gaps=0 jumps=0 hz=44[0-3]$' <<<"$heard"
peak=${heard%% *} peak=${peak#peak=}
ok "and at that volume" test "$peak" -gt 3900 -a "$peak" -lt 4300      # 12000 * .7^3
device Disconnect >/dev/null
ok "the speaker takes over when it leaves" until_ok 100 default_is alsa_output
sleep 1
ok "it connects again" connect
ok "and is the output again" until_ok 100 default_is bluez_output
ok "WirePlumber is still up" kill -0 $bt
if [ $failed = 0 ]; then echo "PASS headset"; else
    echo "$failed failed"; for f in bluetooth audio bluetoothd; do tail -n 20 /run/$f.log; done; fi
