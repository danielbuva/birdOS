#!/bin/sh
# Fit audio to this device. One process carries all sound: the PipeWire
# daemon runs bird.conf with the birdOS session and the Pulse server inside
# it (docs/AUDIO_SESSION.md), so the stock daemon, Pulse and WirePlumber
# main configs are never read. What is left: the codec's ACP profile and
# paths, which the session selects, and the WirePlumber instance that
# bluetoothd starts for headsets.
# Usage: audio.sh UNITS WIREPLUMBER_CONF_D PROFILE_SETS
set -eu
units=$1 conf=$2 sets=$3

# Bluetooth audio costs a quarter of a session manager's start and a third
# of its memory, so it runs in its own instance for as long as bluetoothd
# runs. The audio session still owns routing, volume and every default.
# That instance needs Bluetooth and nothing else: no cameras, portals,
# snap, sequencer bridge or device reservation. It also has to publish its
# own settings: it waits for them for ever, and no other instance runs.
cat >"$conf/90-bird.conf" <<'EOF'
wireplumber.profiles = {
  bluetooth = {
    metadata.sm-settings = required
    support.settings = required
    support.log-settings = required
    hardware.bluetooth = required
    monitor.bluez.seat-monitoring = disabled
  }
}
EOF

# The speaker codec only has one stereo output. The default set tries every
# surround, digital and capture layout first and opens the device for each.
# The session gives the built-in codec this set (bird-audio.h).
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
