#!/bin/bash
# Install missing defaults only on first use. A failed copy is retryable.
set -eu
[ ! -e /storage/.configured ] || exit 0
mkdir -p /storage/.config/{modprobe.d,profile.d,system.d}
rsync -a --ignore-existing --exclude=/PortMaster/release --exclude=/ppsspp/assets/lang /usr/config/ /storage/.config/
# Existing profiles can own custom translations. Link only missing defaults.
lang=ppsspp/assets/lang
if [ -d "/usr/config/$lang" ] && [ ! -e "/storage/.config/$lang" ] && [ ! -L "/storage/.config/$lang" ]; then
    ln -s "/usr/config/$lang" "/storage/.config/$lang"
fi
touch /storage/.configured
sync
