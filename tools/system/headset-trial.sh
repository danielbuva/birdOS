#!/bin/sh
# Bluetooth sound over the real radio with nobody there: one unit plays, a second
# one is the headset (docs/PIPEWIRE_UPDATE.md). Both run this from a copied
# "pipewire-trial.sh build" folder. SBC only.
#
#   sh headset-trial.sh ear            on the headset: prints its address, listens for
#                                      ten minutes, then undoes everything
#   sh headset-trial.sh play ADDRESS   on the unit under test: pair, play, print, undo
#
# Neither changes a setting: the bond is removed and Bluetooth goes back off.
set -u
here=$(cd "$(dirname "$0")" && pwd)
export XDG_RUNTIME_DIR=/var/run/0-runtime-dir PIPEWIRE_RUNTIME_DIR=/var/run/0-runtime-dir
conf=/usr/share/wireplumber/wireplumber.conf.d
was=$(sed -n 's/^controllers.bluetooth.enabled=//p' /storage/.config/system/configs/system.cfg | tail -n 1)
wait_for() { n=$1; shift; while [ "$n" -gt 0 ]; do "$@" >/dev/null 2>&1 && return 0; n=$((n - 1)); sleep 1; done; return 1; }
find_in() { pactl list short "$1" | awk -v n="$2" 'index($2, n){print $2; exit}'; }
have() { [ -n "$(find_in "$1" "$2")" ]; }
bluetooth_back() { [ "$was" = 1 ] || bird-bluetooth off; }

case ${1:-} in
ear)
    speaker=$(find_in sinks alsa_output)
    muted=$(pactl get-sink-mute "$speaker" | awk '{print $2}')
    undo() {
        trap - EXIT INT TERM
        [ -z "${agent:-}" ] || kill "$agent"
        for d in $(bluetoothctl devices Paired | awk '{print $2}'); do
            case " $before " in *" $d "*) ;; *) bird-bluetooth remove "$d" ;; esac
        done
        umount -l "$conf"
        [ "$muted" = yes ] || pactl set-sink-mute "$speaker" 0
        systemctl stop wireplumber-bluetooth
        bluetooth_back
    }
    # Its Bluetooth instance becomes a headset, in memory only.
    rm -rf /run/bird-ear
    cp -r "$conf" /run/bird-ear
    sed -i '/metadata.sm-settings/d; s/^    support.settings = required$/    metadata.sm-settings = required\n&/' /run/bird-ear/90-bird.conf
    echo 'monitor.bluez.properties = { bluez5.roles = [ a2dp_sink ] bluez5.codecs = [ sbc ] }' >/run/bird-ear/99-ear.conf
    mount --bind /run/bird-ear "$conf"
    before=
    trap undo EXIT INT TERM
    pactl set-sink-mute "$speaker" 1        # the recording is taken before the mute
    bird-bluetooth on || exit 1
    before=$(bluetoothctl devices Paired | awk '{print $2}' | tr '\n' ' ')
    systemctl stop wireplumber-bluetooth; systemctl start wireplumber-bluetooth
    wait_for 20 sh -c 'bluetoothctl show | grep -q "Audio Sink"' || { echo "FAIL no headset profile"; exit 1; }
    { echo "power on"; echo "discoverable-timeout 0"; echo "discoverable on"; echo "pairable on"; sleep 600; } |
        bluetoothctl --agent=NoInputNoOutput >/run/bird-ear.log 2>&1 & agent=$!
    bluetoothctl list | awk 'NR == 1{print "headset address " $2}'
    n=0
    while [ $n -lt 600 ]; do
        n=$((n + 1)); sleep 1
        for d in $(bluetoothctl devices Connected | awk '{print $2}'); do bluetoothctl trust "$d" >/dev/null; done
        card=$(find_in cards bluez_card)
        [ -z "$card" ] || pactl set-card-profile "$card" audio-gateway 2>/dev/null
        ear=$(pactl list sink-inputs | awk '/^Sink Input/{id = substr($3, 2)} /node.name = "bluez_input/{print id; exit}')
        [ -n "$ear" ] || continue
        sleep 3
        "$here/check-tone" record "$speaker.monitor" 60
        break
    done
    ;;
play)
    [ $# = 2 ] || { echo "usage: $0 play ADDRESS" >&2; exit 2; }
    undo() { trap - EXIT INT TERM; bird-bluetooth remove "$2"; bluetooth_back; }
    trap 'undo "$@"' EXIT INT TERM
    bird-bluetooth on || exit 1
    # A unit does not look like headphones, which would start this by themselves.
    systemctl start wireplumber-bluetooth
    wait_for 20 sh -c 'bluetoothctl show | grep -q "Audio Source"' || { echo "FAIL no audio profile"; exit 1; }
    bird-bluetooth pair "$2" || { echo "FAIL pairing"; exit 1; }
    wait_for 20 have sinks bluez_output || { echo "FAIL no output for the headset"; pactl list short cards; exit 1; }
    sink=$(find_in sinks bluez_output)
    sleep 1
    echo "output: $(pactl get-default-sink)"
    echo "headset $(pactl get-sink-volume "$sink" | head -n 1)"
    echo "speaker $(pactl get-sink-volume "$(find_in sinks alsa_output)" | head -n 1)"
    pactl list sinks | grep 'api.bluez5.codec'
    # The second minute runs beside a load on every core.
    "$here/check-tone" play "$sink" 75 & tone=$!
    sleep 40
    for c in 1 2 3 4; do timeout 30 sh -c 'while :; do :; done' & done
    wait $tone
    bird-bluetooth disconnect "$2"
    sleep 2
    echo "after leaving: $(pactl get-default-sink)"
    ;;
*)  sed -n '2,11s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
