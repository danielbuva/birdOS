#!/bin/bash
# Install missing defaults only on first use. A failed copy is retryable.
set -eu
[ ! -e /storage/.configured ] || exit 0
mkdir -p /storage/.config/{modprobe.d,profile.d,system.d}
rsync -a --ignore-existing --exclude=/PortMaster/release --exclude=/ppsspp/assets \
    --exclude=/drastic/drastic /usr/config/ /storage/.config/
# Keep prior executables. Older DS starters expect the program name inside
# the profile.
item=drastic/drastic
if [ -e "/usr/config/$item" ] && [ ! -e "/storage/.config/$item" ] && [ ! -L "/storage/.config/$item" ]; then
    ln -s "/usr/config/$item" "/storage/.config/$item"
fi
touch /storage/.configured
sync
