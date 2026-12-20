#!/bin/bash
# Install missing defaults only on first use. A failed copy is retryable.
set -eu
[ ! -e /storage/.configured ] || exit 0
mkdir -p /storage/.config/{modprobe.d,profile.d,system.d}
rsync -a --ignore-existing --exclude=/PortMaster/release --exclude=/ppsspp/assets/lang \
    --exclude=/drastic/drastic /usr/config/ /storage/.config/
# Keep custom translations and prior executables. Older DS starters
# expect the program name inside the profile.
for item in ppsspp/assets/lang drastic/drastic; do
    if [ -e "/usr/config/$item" ] && [ ! -e "/storage/.config/$item" ] && [ ! -L "/storage/.config/$item" ]; then
        ln -s "/usr/config/$item" "/storage/.config/$item"
    fi
done
touch /storage/.configured
sync
