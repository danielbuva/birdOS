#!/bin/bash
# Install missing defaults only on first use. A failed copy is retryable.
set -eu
[ ! -e /storage/.configured ] || exit 0
mkdir -p /storage/.config/{modprobe.d,profile.d,system.d}
rsync -a --ignore-existing --exclude=/PortMaster/release --exclude=/ppsspp/assets /usr/config/ /storage/.config/
touch /storage/.configured
sync
