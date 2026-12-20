#!/bin/sh
# Write the two-step device replay into a systemd unit directory.
# udev replays every device the kernel found before it started, about 830 on
# this board, and a game uses some twenty. Replay what the menu, a game, audio,
# the battery and an attached USB accessory need. Replay the rest after the
# application contract, when nobody is waiting. Nothing is dropped.
set -eu
units=$1
first='input drm sound graphics power_supply'
only='' rest=''
for name in $first; do
    only="$only --subsystem-match=$name"
    # A second add for the pad would look like a reconnect to a game.
    rest="$rest --subsystem-nomatch=$name"
done
# The two USB host controllers load their drivers from this event.
usb='/sys/devices/platform/soc/5101000.usb /sys/devices/platform/soc/5101400.usb'
mkdir -p "$units/systemd-udev-trigger.service.d" "$units/rocknix.target.wants"
cat >"$units/systemd-udev-trigger.service.d/bird.conf" <<EOF
[Service]
ExecStart=
ExecStart=-/usr/bin/udevadm trigger --type=all --action=add$only
ExecStart=-/usr/bin/udevadm trigger --action=add $usb
EOF
cat >"$units/bird-coldplug.service" <<EOF
[Unit]
Description=Replay the remaining devices
DefaultDependencies=no
After=systemd-udevd.service systemd-udev-trigger.service
Conflicts=shutdown.target
Before=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=-/usr/bin/udevadm trigger --settle --type=all --action=add --prioritized-subsystem=module,block,tpmrm,net,tty$rest
EOF
# The radios load their drivers from the second step. Join it when asked.
for unit in systemd-rfkill NetworkManager iwd bluetooth; do
    mkdir -p "$units/$unit.service.d"
    printf '[Unit]\nWants=bird-coldplug.service\nAfter=bird-coldplug.service\n' >"$units/$unit.service.d/coldplug.conf"
done
# A game queued during boot gets the processor until it is on screen.
cat >"$units/bird-coldplug-idle.service" <<'EOF'
[Unit]
Description=Wait for a quiet moment to replay the remaining devices
After=rocknix-autostart.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'set -- /run/bird/content-runner-*.state; [ ! -e "$$1" ] || sleep 4; exec systemctl start --no-block bird-coldplug.service'
EOF
ln -sfn ../bird-coldplug-idle.service "$units/rocknix.target.wants/bird-coldplug-idle.service"
# The second replay loads ramoops. Save what the previous boot left in RAM
# then, never on the way to the menu (docs/CRASH_LOG.md).
mkdir -p "$units/bird-coldplug.service.wants"
cat >"$units/bird-crashlog.service" <<'EOF'
[Unit]
Description=Keep the record of how the previous boot ended
DefaultDependencies=no
After=bird-coldplug.service
ConditionPathIsDirectory=/storage/bird-data/Bird
Conflicts=shutdown.target
Before=shutdown.target

[Service]
Type=oneshot
Nice=19
IOSchedulingClass=idle
ExecStart=/usr/bin/bird-crashlog
EOF
ln -sfn ../bird-crashlog.service "$units/bird-coldplug.service.wants/bird-crashlog.service"
