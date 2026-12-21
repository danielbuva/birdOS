#!/bin/sh
# Fit the audio session manager to this device.
# Usage: audio.sh UNITS WIREPLUMBER_CONF_D PROFILE_SETS STATE_ROUTES PIPEWIRE_DIR
set -eu
units=$1 conf=$2 sets=$3 routes=$4 server=$5/pipewire.conf pulse=$5/pipewire-pulse.conf

# Server modules nothing here uses. The portal and JACK detection only look
# for a session bus that never runs at boot, the profiler feeds pw-top, the
# bell needs X11 and WirePlumber creates every device itself. Each one is
# read from the card and stays resident. Fail if upstream renames a block.
for module in portal jackdbus-detect x11-bell profiler spa-device-factory; do
    awk -v name="libpipewire-module-$module" '
        !skip && $1 == "{" && $2 == "name" && $4 == name { skip = 1; found++; depth = 0 }
        skip {
            line = $0; sub(/#.*/, "", line)
            depth += gsub(/[{[]/, "", line) - gsub(/[]}]/, "", line)
            if (depth <= 0) skip = 0
            next
        }
        { print }
        END { if (skip || found != 1) exit 1 }
    ' "$server" >"$server.bird" || { echo "check $module in $server" >&2; exit 1; }
    cat "$server.bird" >"$server"
    rm "$server.bird"
done
# Neither server owns a bus name or asks a bus for priority: both run as
# root. WirePlumber's Bluetooth instance keeps its own connection.
for file in "$server" "$pulse"; do
    [ "$(grep -Fxc 'context.properties = {' "$file")" = 1 ]
    awk '{ print } $0 == "context.properties = {" { print "    support.dbus = false" }' "$file" >"$file.bird"
    cat "$file.bird" >"$file"
    rm "$file.bird"
done

# Standby records the audible sink before muting it. Keep the existing
# preference across a reboot while the lid is closed. Never force unmute.
anchor='function saveRouteProps (dev_info, route)'
[ "$(grep -Fxc "$anchor" "$routes")" = 1 ]
awk -v anchor="$anchor" '
    { print }
    $0 == anchor {
        print "  if route.props.properties.mute and"
        print "      (route.name == \"bird-speaker\" or route.name == \"bird-headphones\") and"
        print "      GLib.access (\"/run/bird/standby.state\", \"r\") then"
        print "    return"
        print "  end"
    }
' "$routes" >"$routes.bird"
cat "$routes.bird" >"$routes"
rm "$routes.bird"

# Bluetooth audio costs a quarter of the session manager's start and a third
# of its memory. Run it in its own instance for as long as bluetoothd runs.
# The main instance still owns routing, volume and every default.
# Also drop what cannot work here: cameras, sandbox portals, snap and the
# sequencer bridge. PipeWire has no JACK or sequencer client in birdOS.
# Device reservation is only for sharing cards with a PulseAudio or JACK
# server over D-Bus. Neither exists, so the main instance needs no bus.
cat >"$conf/90-bird.conf" <<'EOF'
wireplumber.profiles = {
  main = {
    hardware.bluetooth = disabled
    hardware.video-capture = disabled
    monitor.alsa-midi = disabled
    node.software-dsp = disabled
    script.client.access-portal = disabled
    script.client.access-snap = disabled
    support.dbus = disabled
    support.reserve-device = disabled
    monitor.alsa.reserve-device = disabled
  }
  bluetooth = {
    support.settings = required
    support.log-settings = required
    hardware.bluetooth = required
    monitor.bluez.seat-monitoring = disabled
  }
}

# The speaker codec only has one stereo output. The default set tries every
# surround, digital and capture layout first and opens the device for each.
monitor.alsa.rules = [
  {
    matches = [ { device.name = "alsa_card.platform-5096000.codec" } ]
    actions = { update-props = { device.profile-set = "bird-codec.conf" } }
  }
]
EOF
# H616's DAC switch gates the sample clock. The generic speaker path
# finds the amplifier but leaves DMA stalled on a fresh codec. Keep the
# stereo sink and assign these two paths only to the built-in codec.
cat >"$sets/bird-codec.conf" <<'PROFILE'
[General]
auto-profiles = yes

[Mapping stereo-fallback]
device-strings = hw:%f
channel-map = front-left,front-right
paths-output = bird-speaker bird-headphones
priority = 1
direction = output
PROFILE

for route in speaker headphones; do
    if [ "$route" = speaker ]; then
        priority=100 icon=audio-speakers amp=on plugged=no unplugged=unknown
    else
        priority=99 icon=audio-headphones amp=off plugged=yes unplugged=no
    fi
    cat >"$sets/../paths/bird-$route.conf" <<PATHFILE
[General]
priority = $priority
description-key = analog-output-$route

[Properties]
device.icon_name = $icon

[Jack Headphone]
state.plugged = $plugged
state.unplugged = $unplugged

[Element DAC]
required = switch
switch = on
volume = zero

[Element Line Out]
required = volume
switch = mute
volume = merge

[Element Speaker]
switch = $amp
PATHFILE
done

mkdir -p "$units/wireplumber@bluetooth.service.d" "$units/bluetooth.service.wants"
printf '[Unit]\nBindsTo=bluetooth.service\nAfter=bluetooth.service wireplumber.service\n' \
    >"$units/wireplumber@bluetooth.service.d/bird.conf"
ln -sfn ../wireplumber@.service "$units/bluetooth.service.wants/wireplumber@bluetooth.service"
