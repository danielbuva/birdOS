#!/bin/sh
# Fit the audio session manager to this device.
# Usage: audio.sh UNITS WIREPLUMBER_CONF_D PROFILE_SETS
set -eu
units=$1 conf=$2 sets=$3

# Bluetooth audio costs a quarter of the session manager's start and a third
# of its memory. Run it in its own instance for as long as bluetoothd runs.
# The main instance still owns routing, volume and every default.
# Also drop what cannot work here: cameras, sandbox portals, snap and the
# sequencer bridge. PipeWire has no JACK or sequencer client in birdOS.
cat >"$conf/90-bird.conf" <<'EOF'
wireplumber.profiles = {
  main = {
    hardware.bluetooth = disabled
    hardware.video-capture = disabled
    monitor.alsa-midi = disabled
    node.software-dsp = disabled
    script.client.access-portal = disabled
    script.client.access-snap = disabled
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
# The entry the default set ends up with, so names, ports and saved volumes
# stay the same.
{
    printf '[General]\nauto-profiles = yes\n\n'
    sed -n '/^\[Mapping stereo-fallback\]$/,/^$/{/^fallback =/d;/^paths-input =/d;p;}' "$sets/default.conf"
    echo 'direction = output'
} >"$sets/bird-codec.conf"
grep -qx 'device-strings = hw:%f' "$sets/bird-codec.conf"
grep -q '^paths-output = .*analog-output-speaker analog-output-headphones' "$sets/bird-codec.conf"

mkdir -p "$units/wireplumber@bluetooth.service.d" "$units/bluetooth.service.wants"
printf '[Unit]\nBindsTo=bluetooth.service\nAfter=bluetooth.service wireplumber.service\n' \
    >"$units/wireplumber@bluetooth.service.d/bird.conf"
ln -sfn ../wireplumber@.service "$units/bluetooth.service.wants/wireplumber@bluetooth.service"
