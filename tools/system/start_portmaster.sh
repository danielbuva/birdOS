#!/bin/bash
# run-content has already prepared the verified provider, its adapters
# and network policy. Never reinstall or remove files from a launch.
. /etc/profile
. /etc/os-release
cd /storage/roms/ports/PortMaster || exit 1
[ -s /run/bird/ports-ready ] && cmp -s /run/bird/ports-ready .bird-release-complete || exit 1
[ -f pugwash ] && [ -x PortMaster.sh ] || exit 1
set_kill set PortMaster
exec ./PortMaster.sh
